'use strict'
// change_scope 的可选 JS/TS 解析器。只处理传入的快照文本，不加载项目配置或源码模块。
const ts = require(process.env.SKILL_TYPESCRIPT)
const { sources, watch = [], tables = [] } = JSON.parse(require('node:fs').readFileSync(0, 'utf8'))
const mutations = new Set(['set', 'add', 'delete', 'clear', 'push', 'pop', 'shift', 'unshift', 'splice', 'sort', 'reverse', 'fill', 'copyWithin'])
const result = []

// 仅匹配显式路径。不靠末段同名猜测别名或对象身份。
function selector(node) {
  if (ts.isIdentifier(node)) return node.text
  if (ts.isParenthesizedExpression(node) || ts.isNonNullExpression(node)) return selector(node.expression)
  if (ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) {
    const key = node.name || node.argumentExpression
    if (!node.name && !ts.isStringLiteralLike(key)) return null
    const parent = selector(node.expression)
    return parent && parent + '.' + key.text
  }
  return null
}

function onlyTypes(clause) {
  const list = clause?.namedBindings || clause
  return clause?.isTypeOnly || (!clause?.name && list?.elements?.length && list.elements.every(e => e.isTypeOnly))
}

function inspect(name, source) {
  const file = ts.createSourceFile(name, source, ts.ScriptTarget.Latest)
  // 同名局部绑定可能遮蔽 CommonJS。未做符号绑定时保守交给人工。
  const shadowed = new Set()
  function collectBindings(node) {
    if (node.name && ts.isIdentifier(node.name) && ['require', 'module'].includes(node.name.text) &&
        (ts.isVariableDeclaration(node) || ts.isParameter(node) || ts.isBindingElement(node) ||
         ts.isImportSpecifier(node) || ts.isImportClause(node) || ts.isNamespaceImport(node) ||
         ts.isImportEqualsDeclaration(node) || ts.isFunctionDeclaration(node) || ts.isFunctionExpression(node) ||
         ts.isClassDeclaration(node) || ts.isClassExpression(node))) shadowed.add(node.name.text)
    ts.forEachChild(node, collectBindings)
  }
  if (source.includes('require')) collectBindings(file)

  function record(kind, node, value, op) {
    const line = file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1
    result.push([kind, name, line, value, op])
  }

  function dependency(node, spec, kind) {
    if (spec && ts.isStringLiteralLike(spec)) record(kind, node, spec.text)
    else record('dynamic', node)
  }

  function write(node, target, op) {
    const path = selector(target)
    if (watch.includes(path)) record('write', node, path, op)
  }

  // 限定 query 首条直接 DML。模板中的动态表、拼接和非字面量必须复核。
  function query(node, arg) {
    const sql = ts.isStringLiteralLike(arg) ? arg.text : ts.isTemplateExpression(arg) ? arg.head.text + '?' : ''
    const match = /^\s*(insert\s+into|update|delete\s+from)\s+(?:only\s+)?(?!only\b)([a-z_]\w*(?:\.[a-z_]\w*)?)(?=\s|\(|;|$)/i.exec(sql)
    if (match) {
      const table = match[2].toLowerCase()
      if (tables.includes(table)) record('write', node, 'sql:' + table, match[1].split(/\s/)[0].toLowerCase())
    } else if (!/^\s*(select|begin|rollback|commit)\b/i.test(sql)) {
      record('sql-review', node)
    }
  }

  function visit(node) {
    if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) {
      const types = node.isTypeOnly || onlyTypes(node.importClause || node.exportClause)
      if (node.moduleSpecifier) dependency(node, node.moduleSpecifier, types ? 'type' : 'static')
    } else if (ts.isImportTypeNode(node)) {
      dependency(node, node.argument.literal, 'type')
    } else if (ts.isImportEqualsDeclaration(node) && ts.isExternalModuleReference(node.moduleReference)) {
      dependency(node, node.moduleReference.expression, node.isTypeOnly ? 'type' : 'static')
    } else if (ts.isCallExpression(node)) {
      let call = node.expression
      while (ts.isParenthesizedExpression(call)) call = call.expression
      const arg = node.arguments[0]
      if (call.kind === ts.SyntaxKind.ImportKeyword) dependency(node, arg, 'lazy')
      else if (ts.isIdentifier(call) && call.text === 'require') {
        if (shadowed.has('require')) record('shadowed-require', node)
        else dependency(node, arg, 'static')
      } else if (ts.isPropertyAccessExpression(call)) {
        if (call.name.text === 'require' && selector(call.expression) === 'module') {
          if (shadowed.has('module')) record('shadowed-require', node)
          else dependency(node, arg, 'static')
        }
        if (watch.length && mutations.has(call.name.text)) write(node, call.expression, call.name.text)
        if (tables.length && call.name.text === 'query' && arg) query(node, arg)
      }
    } else if (watch.length && ts.isBinaryExpression(node)) {
      const op = node.operatorToken.kind
      if (op >= ts.SyntaxKind.FirstAssignment && op <= ts.SyntaxKind.LastAssignment) write(node, node.left, 'assign')
    } else if (watch.length && ts.isDeleteExpression(node)) {
      write(node, node.expression, 'delete')
    } else if (watch.length && (ts.isPrefixUnaryExpression(node) || ts.isPostfixUnaryExpression(node)) &&
        [ts.SyntaxKind.PlusPlusToken, ts.SyntaxKind.MinusMinusToken].includes(node.operator)) {
      write(node, node.operand, 'update')
    }
    ts.forEachChild(node, visit)
  }

  if (file.parseDiagnostics.length) record('syntax', file)
  else visit(file)
}

for (const [name, text] of Object.entries(sources)) inspect(name, text)
process.stdout.write(JSON.stringify(result))
