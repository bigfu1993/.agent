"""查看 Git 仓库的工作树和已提交变更范围。"""

import argparse
from collections import deque
import io
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import stat
import subprocess
import sys


def git_bytes(repo, *arguments, data=None):
    """按指定目录读取 Git 输出，保持索引只读。"""
    # Git hook 可能设置这些变量并覆盖调用者指定的仓库。
    environment = os.environ.copy()
    environment["GIT_NO_LAZY_FETCH"] = "1"
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
        environment.pop(name, None)
    return subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *arguments],
        cwd=repo,
        env=environment,
        check=True,
        capture_output=True,
        input=data,
    ).stdout


def git(repo, *arguments):
    return git_bytes(repo, *arguments).decode("utf-8", "surrogateescape").removesuffix("\n")


def print_section(title, contents):
    """展示当前 scope 内的结果，并标明空项。"""
    print(f"\n{title}")
    print(contents or "没有匹配的改动。")


# 分类仅用于复核。从路径无法区分业务实现与静态声明时，由调用方校正。
JS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
SOURCE = JS + (".py", ".java", ".go", ".rs", ".cs", ".kt", ".swift", ".vue",
               ".c", ".cc", ".cpp", ".h", ".hpp", ".rb", ".php", ".sql", ".sh")
LIMIT = 1024 * 1024


def category(name):
    path = PurePosixPath(name.lower())
    dirs = set(path.parts[:-1])
    if dirs & {"generated", "__generated__", "dist", "vendor", "node_modules"} or ".generated." in path.name:
        return "generated"
    if dirs & {"tests", "test", "__tests__", "fixtures", "spec"} or re.search(
            r"(^test_|[._](test|spec)\.)", path.name):
        return "tests"
    if dirs & {"mock", "mocks", "__mocks__", "admin-mock"} or ".mock." in path.name:
        return "mock"
    if dirs & {"migrations", "migration"}:
        return "migration"
    if path.suffix in {".md", ".rst", ".adoc"}:
        return "docs"
    if dirs & {"scripts", "tools"}:
        return "tools"
    if path.suffix in {".json", ".csv", ".tsv", ".svg", ".css", ".scss"} or dirs & {"assets", "static"}:
        return "static"
    return "code" if path.suffix in SOURCE else "other"


def inventory(root, revision):
    """相对路径 → (字节数，历史对象 ID)。不跟随链接或进入子模块。"""
    files, skipped = {}, []
    if revision:
        output = git(root, "ls-tree", "-rlz", revision, "--")
        for entry in output.split("\0")[:-1]:
            meta, name = entry.split("\t", 1)
            mode, _, oid, size = meta.split()
            if mode.startswith("100"):
                files[name] = (int(size), oid)
            else:
                skipped.append(name)
    else:
        if git(root, "ls-files", "-u", "-z"):
            raise ValueError("存在未合并文件，不能可靠汇总。")
        names = git(root, "ls-files", "-vz", "--cached", "--others", "--exclude-standard")
        for entry in names.split("\0")[:-1]:
            if entry[0] == "S" or entry[0].islower():
                raise ValueError("存在稀疏检出或忽略变动的索引项，请改用提交区间审计。")
            name = entry[2:]
            path = Path(root, name)
            if path.parent.resolve() != path.parent:
                skipped.append(name)
                continue
            try:
                info = path.lstat()
            except (FileNotFoundError, NotADirectoryError):
                continue  # 索引中存在，工作树已删
            if stat.S_ISREG(info.st_mode):
                files[name] = (info.st_size, None)
            else:
                skipped.append(name)
    return files, skipped


def read_files(root, files, names):
    """历史内容批量按对象读取，工作树只读普通文件。"""
    batch = []
    size = 0
    for name in names:
        length, oid = files[name]
        if not oid:
            with open(Path(root, name), "rb") as stream:
                data = stream.read(LIMIT + 1)
            if len(data) != length:
                raise ValueError("工作树正在变化，请重查。")
            yield name, data
        else:
            batch.append(name)
            size += length
            if size >= 4 * LIMIT or len(batch) >= 512:
                yield from blobs(root, files, batch)
                batch, size = [], 0
    if batch:
        yield from blobs(root, files, batch)


def blobs(root, files, names):
    request = "".join(files[name][1] + "\n" for name in names).encode()
    stream = io.BytesIO(git_bytes(root, "cat-file", "--batch", data=request))
    for name in names:
        length, oid = files[name]
        if stream.readline() != f"{oid} blob {length}\n".encode():
            raise ValueError("历史对象不完整。")
        yield name, stream.read(length)
        if stream.read(1) != b"\n":
            raise ValueError("历史对象长度异常。")


def numstat(output):
    entries = iter(output.split("\0")[:-1])
    for entry in entries:
        plus, minus, name = entry.split("\t", 2)
        old, new = (name, name) if name else (next(entries), next(entries))
        counts = (None, None) if plus == "-" else (int(plus), int(minus))
        yield new, (old, *counts)


def changes(root, base, end, paths, before, after):
    """首尾比较，历史模式锁定 Git 属性来源。附加空白差异候选。"""
    revs = [base, end] if end else [base]
    options = [f"--attr-source={end}"] if end else []
    options.extend(["diff", "--no-ext-diff", "--no-textconv", "--find-renames", "-z"])
    scope = [*revs, "--", *paths]
    result = dict(numstat(git(root, *options, "--numstat", *scope)))
    non_space = dict(numstat(git(root, *options, "--numstat", "-w", *scope)))
    whitespace = [n for n, (old, a, d) in result.items()
                  if old == n and n not in non_space and a and d]
    pure = set()
    if any(old != name for name, (old, _, _) in result.items()):
        names = iter(git(root, *options, "--name-status", *scope).split("\0")[:-1])
        for status in names:
            next(names)
            if status.startswith("R"):
                new = next(names)
                if status == "R100":
                    pure.add(new)
    if not end:
        include_untracked(root, result, paths, before, after, pure)
    return result, pure, whitespace


def include_untracked(root, result, paths, before, after, pure):
    """未暂存移动仅配对唯一同内容对象。重名或多份副本不能据此认定迁移。"""
    others = git(root, "ls-files", "-z", "--others", "--exclude-standard", "--", *paths)
    removed = {}
    for name in result:
        if name in before and name not in after:
            removed.setdefault(before[name][1], []).append(name)
    added = {}
    for name in others.split("\0")[:-1]:
        if name in result:
            raise ValueError("同一路径同时删除和重建，请先核对索引与工作树。")
        if name not in after:
            continue
        if removed:
            oid = git(root, "hash-object", "--no-filters", "--", name)
            added.setdefault(oid, []).append(name)
        try:
            git(root, "diff", "--no-index", "--no-ext-diff", "--no-textconv",
                "--numstat", "-z", "--", os.devnull, "./" + name)
        except subprocess.CalledProcessError as exc:
            if exc.returncode != 1:
                raise
            plus, minus, _ = exc.stdout.split(b"\t", 2)
            result[name] = (name, None, None) if plus == b"-" else (name, int(plus), int(minus))
        else:
            result[name] = (name, 0, 0)
    for oid in removed.keys() & added.keys():
        if len(removed[oid]) == len(added[oid]) == 1:
            old, new = removed[oid][0], added[oid][0]
            del result[old]
            result[new] = (old, 0, 0)
            pure.add(new)


def summarize(delta, before, after, pure):
    totals, moves, removed, touched = {}, [], [], set()
    for new, (old, added, deleted) in delta.items():
        if old != new:
            moves.append([old, new])
        if old in before and old not in after:
            removed.append(old)
        if new in after:
            touched.add(new)
        if new in pure or (old not in before and new not in after):
            continue
        binary = added is None
        if binary:
            added = after.get(new, (0,))[0]
            deleted = before.get(old, (0,))[0]
        key = category(new) + (".bytes" if binary else ".lines")
        row = totals.setdefault(key, dict(added=0, deleted=0, net=0))
        row["added"] += added
        row["deleted"] += deleted
        row["net"] += added - deleted
    return totals, moves, removed, touched


def sample(items):
    return {"count": len(items), "sample": sorted(items)[:12]}


def windows(text):
    """连续五行实质代码，保留字面量和内部空格，排除纯标点、注释和导入。"""
    group = deque(maxlen=5)
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line.startswith(("#", "//", "/*", "*", "import ", "from ")) or not re.search(r"\w", line):
            group.clear()
            continue
        group.append((number, line))
        if len(group) == 5:
            block = "\n".join(value for _, value in group)
            if len(block) >= 100:
                yield block, group[0][0]


IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*(?:\(\s*)?|\brequire\s*\(\s*)['"](\.[^'"\n]+)['"]""")


def dependencies(name, text, files):
    # 忽略明确的类型声明和整行注释。混合导入、别名及运行时解析仍须复查。
    text = re.sub(r"(?m)^[ \t]*(?://|/\*|\*).*", "", text)
    text = re.sub(r"\b(?:import|export)\s+type\s+(?:\{[^}]*\}|[\w*]+)\s+from\s*", "", text)
    for spec in IMPORT.findall(text):
        target = posixpath.normpath(posixpath.join(posixpath.dirname(name), spec))
        candidates = [target]
        if target.endswith((".js", ".jsx", ".mjs", ".cjs")):
            candidates.extend(posixpath.splitext(target)[0] + ext for ext in JS)
        for prefix in (target, target + "/index"):
            candidates.extend(prefix + ext for ext in JS)
        for path in candidates:
            if path in files:
                yield path
                break


def resolve_path(target, files, directory):
    """模块规则按 TS 源文件族解析，普通审计保留原有相对路径探测。"""
    stem, ext = posixpath.splitext(target)
    families = {".mjs": (".mts", ".d.mts", ".mjs"), ".cjs": (".cts", ".d.cts", ".cjs"),
                ".js": (".ts", ".tsx", ".d.ts", ".js", ".jsx"),
                ".jsx": (".tsx", ".ts", ".d.ts", ".jsx", ".js")}
    if not directory and ext in families:
        candidates = [stem + suffix for suffix in families[ext]]
    else:
        candidates = [] if directory else [target]
        prefixes = [target + "/index"] if directory else [target, target + "/index"]
        for prefix in prefixes:
            candidates.extend(prefix + suffix for suffix in (".ts", ".tsx", ".d.ts", ".js", ".jsx"))
    for path in candidates:
        if path in files:
            return path


def cycles(graph, touched):
    """每个受影响入口至多报一条可回到自身的路径。"""
    for start in sorted(touched & graph.keys()):
        queue, parent = deque([start]), {start: None}
        while queue:
            node = queue.popleft()
            if start in graph[node]:
                route = [start, node]
                while parent[node] is not None:
                    node = parent[node]
                    route.append(node)
                yield route[::-1]
                break
            for other in sorted(graph[node] & graph.keys()):
                if other not in parent:
                    queue.append(other)
                    parent[other] = node


def cycle_sample(graph, remaining):
    """入口有序遍历，每个入口只计一次，最多保留十二条路径。"""
    paths = []
    count = 0
    for route in cycles(graph, remaining):
        remaining.discard(route[0])
        count += 1
        if count <= 12:
            paths.append(route)
    return {"count": count, "sample": paths}


def boundary_rules(path):
    """只认显式声明的模块和允许面，缺省项不推断为禁止。"""
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("边界规则存在重复键")
        return dict(pairs)

    def relative(value):
        return (isinstance(value, str) and bool(value.strip()) and "\\" not in value
                and not set(value.split("/")) & {"", ".", ".."})

    def strings(items, check):
        return (isinstance(items, list) and all(isinstance(v, str) and check(v) for v in items)
                and len(set(items)) == len(items))

    try:
        rules = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
    except (json.JSONDecodeError, UnicodeError) as error:
        raise ValueError("边界规则须为 UTF-8 JSON") from error
    if not isinstance(rules, dict) or rules.keys() - {"modules", "aliases", "watch", "tables"}:
        raise ValueError("边界规则字段错误")
    modules, aliases = rules.get("modules"), rules.get("aliases", {})
    if not isinstance(modules, dict) or not modules or not all(map(relative, modules)):
        raise ValueError("边界规则须指定模块目录")
    for root, rule in modules.items():
        if (any(root.startswith(other + "/") for other in modules)
                or not isinstance(rule, dict) or rule.keys() - {"allow", "public"}
                or not strings(rule.get("allow", []), modules.__contains__)
                or not strings(rule.get("public", []), relative)):
            raise ValueError("边界规则模块重叠、字段错误或指向未知模块")
    if not isinstance(aliases, dict) or not all(k.endswith("/") and relative(k[:-1]) and relative(v)
                                               for k, v in aliases.items()):
        raise ValueError("边界规则别名须以 / 结尾，目标为仓库相对目录")
    if (not strings(rules.get("watch", []), re.compile(r"[\w$]+(?:\.[\w$]+)*").fullmatch)
            or not strings(rules.get("tables", []), re.compile(r"[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)?").fullmatch)):
        raise ValueError("边界规则写点应为标识符路径或小写表名")
    return rules


def parse_sources(sources, rules):
    """显式选择受信任的本地解析器，不搜索目标仓库依赖或执行其配置。"""
    library = Path(os.environ.get("SKILL_TYPESCRIPT", ""))
    if not library.is_absolute() or library.name != "typescript.js" or not library.is_file():
        raise ValueError("请将 SKILL_TYPESCRIPT 指向可信 typescript.js 绝对路径")
    payload = dict(sources=sources, watch=rules.get("watch", []), tables=rules.get("tables", []))
    env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "NODE_PATH")}
    process = subprocess.run(["node", Path(__file__).with_name("boundary_ast.cjs")],
                             input=json.dumps(payload).encode(), capture_output=True, env=env)
    if process.returncode:
        raise ValueError("JS/TS 解析失败，请核实 Node 与 SKILL_TYPESCRIPT")
    return json.loads(process.stdout)


def boundary_report(rules, sources, files, skipped):
    """仅按终点快照判方向和入口。写入、依赖回路与未解析项单列。"""
    modules = rules["modules"]
    aliases = rules.get("aliases", {})
    owners = {name: root for name in sources for root in modules if name.startswith(root + "/")}
    gaps = [["skipped", p, 0] for p in set(skipped) if in_scope(p, rules)]
    covered = set(owners.values())
    for root, rule in modules.items():
        if root not in covered:
            gaps.append(["empty", root, 0])
        for entry in rule.get("public", []):
            if root + "/" + entry not in sources:
                gaps.append(["missing-public", root + "/" + entry, 0])
    writers = {s: [] for s in rules.get("watch", [])}
    writers.update({"sql:" + s: [] for s in rules.get("tables", [])})
    edges = dict(static=0, type=0, lazy=0)
    graph = {name: set() for name in sources}
    lazy, violations, outside = [], [], []
    packages = 0
    for kind, name, line, value, op in parse_sources(sources, rules):
        if kind == "write":
            writers[value].append([name, line, op])
            continue
        if kind not in edges:
            gaps.append([kind, name, line])
            continue
        if value in (".", "..") or value.startswith(("./", "../")):
            path = posixpath.join(posixpath.dirname(name), value)
        else:
            alias = max((a for a in aliases if value.startswith(a)), key=len, default=None)
            if not alias:
                if value.startswith(("@/", "~/", "#", "/")):
                    gaps.append(["alias", name, line])
                    continue
                packages += 1
                continue
            path = aliases[alias] + "/" + value[len(alias):]
        directory = posixpath.basename(value) in ("", ".", "..")
        target = resolve_path(posixpath.normpath(path), files, directory)
        if target is None:
            gaps.append(["unresolved", name, line])
            continue
        if target not in owners:
            outside.append([name, line, kind, target])
            continue
        edges[kind] += 1
        if kind == "static":
            graph[name].add(target)
        elif kind == "lazy":
            lazy.append((name, target))
        caller, owner = owners[name], owners[target]
        if caller == owner:
            continue
        if "allow" in modules[caller] and owner not in modules[caller]["allow"]:
            violations.append(["direction", name, line, kind, target])
        if "public" in modules[owner] and target[len(owner)+1:] not in modules[owner]["public"]:
            violations.append(["private", name, line, kind, target])

    roots = set(graph)
    static = cycle_sample(graph, roots)
    for name, target in lazy:
        graph[name].add(target)
    # 统计只有计入懒加载后才能回到自身的入口，不重复计算已有静态回路的入口。
    delayed = cycle_sample(graph, roots) if lazy else sample([])
    return dict(files=len(sources), edges=edges, violations=sample(violations), gaps=sample(gaps),
                outside=sample(outside), bare_imports=packages,
                static_cycles=static, lazy_cycles=delayed,
                writers={k: dict(**sample(rows), modules=sorted({owners[r[0]] for r in rows}))
                         for k, rows in writers.items()})


def in_scope(name, rules):
    return name.endswith(JS) and any(name.startswith(root + "/") for root in rules["modules"])


def scan(root, files, touched, terms, skipped, rules, sources):
    """只存变动文件的片段索引。旧引用始终跨目录查找，结果不回显源码。"""
    hits = {term: [] for term in terms}
    graph, index, matches = {}, {}, {}
    for name, content in read_files(root, files, sorted(
            (p for p, (size, _) in files.items() if size <= LIMIT),
            key=lambda p: (p not in touched, p))):
        if b"\0" in content:
            skipped.append(name)
            continue
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            skipped.append(name)
            continue
        if rules and in_scope(name, rules):
            sources[name] = text
        for term, found in hits.items():
            if term in text:
                found.append(name)
        if not name.endswith(SOURCE) or category(name) not in ("code", "tools"):
            continue
        if name.endswith(JS):
            graph[name] = set(dependencies(name, text, files))
        for block, line in windows(text):
            if block in index:
                other, start = index[block]
                if other != name:
                    matches.setdefault((other, name), [other, start, name, line])
            elif name in touched:
                index[block] = (name, line)
    skipped.extend(p for p, (size, _) in files.items() if size > LIMIT)
    return {"references": {k: sample(v) for k, v in sorted(hits.items())},
            "similar": sample(matches.values()), "cycles": cycle_sample(graph, touched.copy())}


def audit(root, base, end, paths, terms, rules=None):
    before, excluded = inventory(root, base)
    files, skipped = inventory(root, end)
    delta, pure, whitespace = changes(root, base, end, paths, before, files)
    totals, moves, removed, touched = summarize(delta, before, files, pure)
    requested = set(terms)
    terms = requested.copy()
    for old in set(removed) | {a for a, _ in moves}:
        terms.add(old)
        path = PurePosixPath(old)
        if path.suffix in SOURCE:
            terms.add(path.parent.name if path.stem == "index" else path.stem)
    terms.discard("")
    report = dict(base=base, end=end or "worktree", paths=paths, files=len(delta),
                  totals=totals, moves=sample(moves), removed=sample(removed),
                  whitespace_candidates=sample(whitespace),
                  manual_review=["范围与分类", "语义与维护点", "动态及外部依赖", "兼容与回退"])
    sources = {}
    report.update(scan(root, files, touched, terms, skipped, rules, sources))
    report["skipped"] = sample(set(skipped + excluded))
    failed = False
    if rules:
        boundary = boundary_report(rules, sources, files, skipped)
        report["boundaries"] = boundary
        failed = bool(boundary["violations"]["count"] or boundary["gaps"]["count"])
    # 大批删除时避免重复列出同一批文件。显式指定的符号始终保留样例。
    if len(terms - requested) > 12:
        refs = report["references"]
        report["auto_reference_counts"] = {k: refs.pop(k)["count"] for k in sorted(terms - requested)}
    output = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    print(output.encode("utf-8", "backslashreplace").decode("utf-8"))
    return int(failed)


def main():
    """从仓库根目录执行同一范围的状态和差异查询。"""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""模块边界（可选）：
  SKILL_TYPESCRIPT 指向可信的本地 typescript.js 绝对路径，使用 Node 解析快照，不运行项目配置。
  --audit --boundaries rules.json 在终点扫描声明模块，含未改动文件。基线可用 --since BASE --until BASE。
  UTF-8 规则示例：
  {"modules":{"src/a":{"allow":["src/b"]},"src/b":{"public":["index.ts"]}},
   "aliases":{"@/":"src"},"watch":["state.status","items"],"tables":["app.orders"]}
  modules 必填，目录相对仓库根且互不嵌套。allow 限本模块可依赖的其他模块，
  public 限外部可导入的本模块文件（相对模块根）。缺省不限，[] 禁止，类型及懒加载同样检查。
  aliases 按最长前缀替换。未映射包名 bare_imports、范围外文件 outside 需人工核对。
  violations 为规则命中，gaps 为缺口（如动态加载、跳过文件或未识别 SQL），任一非空退出 1。
  static_cycles 按入口文件计，lazy_cycles 仅计加入懒加载后新增的入口，均排除显式类型依赖。
  writers 仅列 watch 路径的直接赋值、更新、删除及常见变更方法，tables 只查 .query 首条
  简单 INSERT/UPDATE/DELETE 的小写表名。复核别名、委托、生成代码、事务及实际写权。
  线索不判定并发冲突或越权。零命中不保证业务安全。""")
    parser.add_argument("--repo", required=True, help="Git 工作树内的目录")
    parser.add_argument("--since", metavar="REV", help="对照 HEAD 的基准提交")
    parser.add_argument(
        "--path", action="append", default=[], metavar="PATHSPEC",
        help="从仓库根匹配的 Git 路径，可重复使用",
    )
    parser.add_argument(
        "--audit", action="store_true",
        help="首尾差异及线索。JSON 每项最多列 12 例。跨目录查 UTF-8 文本，跳过非普通、含 NUL "
             "或超过 1 MiB 的文件。比较终点手写源码及工具连续五行至少 100 字符的相同片段，"
             "查 JS/TS 相对导入环。线索含既有问题，须复核归属。二进制增删分别为终点和起点字节数",
    )
    parser.add_argument("--until", metavar="REV", help="审计截止提交（Git 需支持 --attr-source），默认工作树")
    parser.add_argument("--old", action="append", default=[], help="终点查字面量，可重复。自动查删除及改名前路径和源码短名。"
                             "自动项超过 12 个只列文件数，指定 --old 展开样例")
    parser.add_argument("--boundaries", metavar="JSON", help="按显式规则核终点模块内全部 JS/TS，不受 --path 限制。"
                        "需 Node 及 SKILL_TYPESCRIPT。方向、私有入口或解析缺口非零，其他线索人工复核")
    args = parser.parse_args()
    if args.boundaries is not None and not args.audit:
        parser.error("--boundaries 仅适用于 --audit")
    if (args.until is not None or args.old) and not args.audit:
        parser.error("--until 和 --old 仅适用于 --audit")
    if args.until is not None and args.since is None:
        parser.error("历史审计请同时指定 --since 与 --until")
    if any(not term.strip() for term in args.old):
        parser.error("--old 不能为空")
    paths = ["--", *args.path]
    diff = ["diff", "--stat", "--no-ext-diff", "--no-textconv", "--no-color"]

    try:
        root = git(args.repo, "rev-parse", "--show-toplevel")
        baseline = (
            git(root, "rev-parse", "--verify", "--end-of-options", f"{args.since}^{{commit}}")
            if args.since is not None else None
        )
        try:
            head = git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
        except subprocess.CalledProcessError as error:
            if error.returncode != 1:
                raise
            head = None

        if args.audit:
            if not (baseline or head):
                parser.error("审计需要已有基线提交")
            end = (git(root, "rev-parse", "--verify", "--end-of-options", f"{args.until}^{{commit}}")
                   if args.until is not None else None)
            rules = boundary_rules(args.boundaries) if args.boundaries is not None else None
            return audit(root, baseline or head, end, args.path, args.old, rules)

        print(f"仓库：{root}")
        print_section(
            "工作树状态",
            git(root, "status", "--porcelain=v1", "--untracked-files=all", *paths),
        )
        print_section("已暂存差异", git(root, *diff, "--cached", *paths))
        print_section("未暂存差异", git(root, *diff, *paths))
        if head is None:
            print("\n当前分支还没有提交。")
        elif baseline is not None:
            print_section("已提交差异", git(root, *diff, baseline, head, *paths))
    except subprocess.CalledProcessError as error:
        diagnostic = error.stderr.decode("utf-8", "replace").strip()
        if "dubious ownership" in diagnostic:
            diagnostic = ("Git 仓库所有权与当前身份不符。请先核实根目录、所有者与远端，"
                          "确认可信后按平台说明仅为本次进程指定该目录。")
        print(diagnostic or "Git 无法完成变更检查。", file=sys.stderr)
        return error.returncode
    except ValueError as error:
        print(f"无法完成审计：{error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"无法读取仓库：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
