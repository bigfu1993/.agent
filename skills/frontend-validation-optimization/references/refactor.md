# 优化方法

锁定真实调用与归属。保持安全的错误文案和处理入口、异步顺序、hook 依赖、提交数据和状态时机。仅查改动对应的小节。

## 规模复验

按[开工验收](../../small-team-development/references/development-safety.md#开工验收)重放同一操作，先核命中对象和权限，再核耗时。列表检查全量、当页和实际挂载数，树检查宽度、深度与路径定位，检索检查首查、复查、清空和数据刷新。按风险记录请求次数、渲染、内存和重开后的回收，保留焦点、滚动与键盘操作。不可用更少结果、漏译、少请求了必要数据或仅测缓存命中换取提速。

## 局部去重

- 可以内联无语义的一跳别名、转发、单字段访问、单次兜底与临时校验结果，前提是失败路径仍清晰。保留权限、业务状态、用户可见条件、多处消费、昂贵计算、快照、类型收窄和稳定引用。布尔转换只有语义相同才删，JSX 中 `count && <Item />` 可能显示 0。
- 只有同一函数的互斥分支返回同标签同类名外壳才合并。保留各分支内部结构和空值返回，加载与空态可共享外壳，真实列表仍独立。运行时错误保留浮层提示，禁止改成行内节点。排除循环、并列项与跨组件复用。

## Props 与回调

- 对照[状态归属](../../frontend-development/references/state.md)对应小节。真实源集合交组件派生展示量，影响路由、过滤、请求或协作的选择与回调留父级。卡片内绑定 `onOpen(item)`，表单可用 `onChange(field, value)`。勿下放路由、查询失效、提交编排或业务策略。
- 保留共享扩展点，如 className、variant、children、slot 与 render。查旧名、解构别名和重映射。逐层追到调用点，测试公开字段、旧别名消失与必要边界转换，跑类型检查和 lint。

## Provider 边界验证

- 核私有 Context、Provider 与 hook 归属及全部消费者导入。不得泄漏内部状态、setter 或查询对象。独立拆分须有职责依据。旧生成声明残留时核生成方式，获准后覆盖生成，不手改。
- 验 Provider 外调用明确失败、内层真实消费者可读且关键动作生效。跑类型检查与 lint，Fast Refresh 豁免只限 Provider 文件。允许开发时完整刷新，查挂载、状态残留与控制台。

## 全局浮层迁移验证

- 验全部入口和 Host 在 Provider 内。草稿与查询变化不应刷新只订阅命令的入口。搜整对象透传、旧开关、一跳回调、旧 controller、重复 mutation 和局部补丁，确认权威回读和回滚。
- 覆盖同 lane 互斥、跨 lane 不误关、按类型与批量关闭、草稿转表单。真实入口验同页关闭重开、切换目标、成功、拒绝和路由或会话清理。迁移后按入口复验完整导入链。

## 共享组件插槽化与批量迁移

- 逐个盘点调用差异再定可选接口，未传新参数时行为与渲染不变。逐一核专属类名与样式，有定位、层级等差异时保留可选 className。
- 分批迁移，完成后全项目 lint 和类型检查。定向搜源码、测试、生成声明中的旧模式和未用导入，排除同名误报。

## 常用扫描

先将 `scope` 设为目标模块目录或文件。按需选择命令，命中项必须人工核对上下文。以下 Bash 正则若在 PowerShell 中执行，使用单引号包裹，并将 `\"` 改为 `"`。

```bash
rg -n "const (raw[A-Z]|has[A-Z]|is[A-Z]|can[A-Z]|show[A-Z]|should[A-Z]|current[A-Z]|selected[A-Z]|submitted[A-Z]|.+Summary|.+Config|.+Value)\s*=" "$scope"
rg -n "const .* = Boolean\(|const .* = !!|const .* = [A-Za-z0-9_?.]+;" "$scope"
rg -n "interface [A-Za-z0-9]+Props|type [A-Za-z0-9]+Props|function [A-Z][A-Za-z0-9]+\(" "$scope"
rg -n "on[A-Z][A-Za-z0-9]+=\{\(.*\) =>|[A-Za-z0-9]+=\"[^\"]+\"|[A-Za-z0-9]+=\{(true|false|0)\}" "$scope"
```

排查"同一函数内多分支重复 wrapper"时，先按**同一文件内**找同一个 className 字符串出现 ≥2 次的候选（跨文件的同名 className 是正常复用，不算），再人工确认是否命中（排除 `.map()` 循环、并列 sibling）：

```bash
rg -H -o 'className="[^"]{12,}"' --no-line-number -g '*.tsx' -- "$scope" | LC_ALL=C sort | uniq -c | awk '$1 > 1' | sort -rn
```

PowerShell 7 使用结构化匹配结果，盘符和类名中的冒号均保留。下列扫描中 `rg` 退出 1 表示无匹配，大于 1 需核对错误。

```powershell
$hits = rg --json -g '*.tsx' 'className="[^"]{12,}"' -- $scope | ConvertFrom-Json
if ($LASTEXITCODE -gt 1) { throw 'rg 扫描失败' }
$hits | Where-Object type -eq 'match' | ForEach-Object {
    $file = $_.data.path.text
    foreach ($part in $_.data.submatches) {
        [pscustomobject]@{ File = $file; ClassName = $part.match.text }
    }
} | Group-Object File,ClassName -CaseSensitive | Where-Object Count -gt 1 | Sort-Object Count -Descending
```
