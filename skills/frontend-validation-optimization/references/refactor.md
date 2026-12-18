# 优化方法

1. 先定位 owner：页面、组件、hook、model、共享类型或工具。
2. 用 `rg` 做定向候选搜索，再人工读上下文；不要只因为“只用一次”就删除。
3. 保持行为不变，除非用户明确要求功能变化；保留错误文案、异步顺序、hook 依赖、提交 payload 和状态时机。

优先移除：

- 只把值转交一跳的别名、无快照语义的 `const next = value`。
- 只调用另一个 parser/formatter、只读取单字段、只做空值兜底且没有独立业务语义的一跳 helper。
- 仅在使用点语义完全等价时移除单次使用的 `Boolean(x)`、`!!x`。例如 JSX 的 `count && <Item />` 可能渲染数字 0，此时应保留布尔判断。
- `rawX -> x.filter(...)` 这类无意义中间变量；需要类型收窄时用显式 type guard。
- 只为下一句 `if` 服务的临时 validation/result 变量，前提是内联后失败路径仍清晰。
- 同一函数内多个条件分支（`if`/三元/`&&`）各自完整返回、且外层包着**同一个标签 + 同一个 className** 的 wrapper：改成先按分支算出内部该渲染的内容，最后只包一次外层 wrapper。命中条件必须是"同一函数内、多个互斥分支各自独立返回同一 wrapper"，不能包括：`.map()` 循环内的重复（本来就该重复）、同一层级并列渲染的多个 sibling 区块（不是互斥分支）、以及分布在不同函数/组件里的同名 className（各自独立维护，不算重复）。

必须保留：

- 命名业务规则、权限、流程状态、用户可见条件的变量。
- 多处用于 JSX、依赖数组、className、payload 构造或昂贵计算缓存的变量。
- 保留 mutation 前快照、避免旧闭包、缩窄 TypeScript 类型或稳定对象/函数身份的变量。

重复 wrapper 收敛的常见反例：

- `renderTrialCandidateCardActions` 类函数：多个 `if` 分支各自 `return (<div className="...">...</div>)`，收敛成先算内部内容（三元链或变量）、最后 `return content ? <div className="...">{content}</div> : null`。
- 三元两个分支都包一层同样的 wrapper 但内部字段数量不同：收敛成一层 wrapper，内部按条件多渲染/少渲染某个子节点，不用两份完整 wrapper。
- 两个分支内部结构差异很大（不同字段、不同操作区）时不必强行合并内部子结构，只需把外层 wrapper 提出来包一次，内部两段各自保留为清晰的 `<>...</>` 分支，避免为了"消灭重复"把两种本就不同的布局强行拆碎交织。
- 三段式分支（如"报错态 / 真实列表 / 空态"）中报错态和空态共用同一个 wrapper，真实列表走 `.map()` 完全不同：把报错态和空态合并成一个分支（如 `error || list.length === 0`）后再包一次 wrapper，`.map()` 分支保持独立，不要为了对齐三个分支的形状而改动列表渲染逻辑。

## Props 与回调

- 父级传真实源数据、稳定 domain 对象、必要外部选中态和必要业务动作；组件内部派生展示选项、摘要、数量、标签、禁用态和局部文案。
- 列表、筛选、排序组件优先接收源集合；能从源集合稳定计算的 `options` 不从父级传入。若选中态影响父级过滤结果、路由、请求参数或跨组件协作，则状态与变更回调仍由父级持有。
- 列表卡片优先接收 item，由卡片内部绑定 `onOpen(item)`、`onUse(item)`、`onDelete(item)` 等 item 级事件，减少 `.map` 中 callback wrapper。
- 字段组件可接收 `draft`、`field` 和通用 `onChange(field, value)`，由字段内部读值并绑定 DOM 事件。
- 不要把父级路由、条件渲染、React Query 失效、API payload 归属、业务流程编排移动进子组件。
- `className`、`variant`、`children`、slot 和 render props 是共享组件的合理扩展点；不要因为当前只有一个调用点就硬删。

### Props 同名检查

- 修改字段、Provider、hook 或组件 Props 后，从真实数据源到最终消费方逐层核对名称；直接透传链中的数据源字段、Prop、解构形参、hook 返回字段和下一层 Prop 必须同名，重点排查 `propA={source.propB}`、解构 `propA: propB`、返回对象 `propA: propB` 和只为改名存在的一跳变量。
- 名称不同先作为候选，按 `frontend-development` 的「Props 命名一致性」核对。通用组件可保留 value、items 等稳定契约，外部契约有真实结构、类型、单位、粒度或语义转换时只保留一个适配点，其余直接透传保持同名。
- 收尾时用 `rg` 搜旧名、别名和组件定义/调用点，运行 typecheck、lint 和相关契约测试；测试至少固定公开 hook/Context/组件契约中的关键字段，并确认旧别名不再暴露。

## Provider 边界验证

- 检查所属领域的 `provider.tsx`：私有 Context、Provider 与对应消费 hook 应在同一文件，领域内不得残留仅为拆分而存在的并列 `context.ts` 或 `provider/` 目录；独立 reducer/model 等支撑文件必须能说明自己的单一职责。
- 用 `rg` 检查全部消费者统一从 Provider 文件导入；Context 实例、setter、查询对象和内部状态不得导出。合并或删除 Context 文件后必须单独检查自动导入声明不再引用旧路径；生成器的 append 模式会保留失效声明时，应改为可清理旧项的覆盖生成，不手改生成文件。
- 运行 typecheck 与 lint，确认 Context 类型、Provider 覆盖范围和消费 hook 均有效；若 `react-refresh/only-export-components` 对 Provider 文件设有例外，检查例外仅覆盖 Provider 命名文件且没有全局关闭。消费 hook 在 Provider 外调用必须明确失败，不能静默返回空实现。
- 结构验证通过后仍要运行包含真实 Provider 的入口，覆盖至少一个消费者读取和一次关键动作；可接受 Provider 编辑触发开发时模块完整刷新，但页面不得出现挂载失败、状态残留或 console error。

## 全局浮层迁移验证

- 先验证 Provider 覆盖范围：所有触发入口与全局 Host 都必须位于对应 Provider 内；Context hook 在 Provider 外调用应有明确错误，不能静默返回空实现。
- 检查订阅边界：触发入口只消费稳定 Actions Context，不订阅草稿、查询结果或提交状态；Host 数据 Context 的变化不应导致底部导航、快捷按钮或列表卡片无意义重渲染。
- 检查最小契约：用 `rg` 搜打开/关闭回调、setter 和 Props，确认调用方只传 ID 或必要命令；删除根组件和中间组件中的一跳 handler、完整业务对象传递及庞大聚合 props。
- 检查单一状态源：迁移后搜索旧布尔开关、旧 controller/hook/组合组件、本地补丁列表和重复 mutation；服务端数据必须由查询缓存、失效或可回滚的乐观更新闭环。
- 为 lane 替换、按类型关闭、批量关闭、草稿确认到表单等关键转换补 reducer/state-machine 测试；至少覆盖同 lane 互斥、跨 lane 不误关和关闭后无残留状态。
- 删除或移动旧模块后，检查显式 import、JSX、类型文件和 auto-import 生成声明；带 `@ts-nocheck` 的声明文件必须单独搜索旧路径，不能用 `tsc` 通过替代。
- 运行态重复请求根组件、Provider、Host 和触发入口的完整导入链；浏览器可用时真实验证打开、关闭、切换、成功、失败和路由/会话清理，浏览器不可用时说明降级验证没有覆盖 UI 交互。

## 共享组件插槽化与批量迁移

给共享组件新增能力（插槽、可选 prop）并把散落在多个调用方的重复手写结构收敛进去时：

1. 新增能力做成可选、向后兼容：不传新 prop 时行为和渲染结果与改动前完全一致，未迁移的旧调用方不受影响，允许分批迁移而不是一次性全改。
2. 批量迁移前先逐个调用方读取真实用法，不能只看第一两个就套用统一模板；不同调用方常有细微差异（额外定位样式、多一行说明、嵌在别的插槽里等），要素齐了再定最终的共享组件 API 形状。
3. 删除某个调用方的专属类名前，先 `rg` 一下这个类名有没有自己的 Less/CSS 规则；很多"看起来专属"的类名其实只复用外层通用类、自身没有样式，可以安全删，但要逐个验证，不能凭经验批量假设。
4. 若某个调用方的专属样式（如表单滚动区域的 sticky 头需要 `position/z-index`）没法被新的通用结构覆盖，给共享组件加一个可选的 className 透传点承接差异，不要为了插槽化牺牲这类既有效果。
5. 大批量迁移收尾时，除了对改动文件跑 eslint，必须再跑一次整项目级别的 lint/typecheck；部分文件是显式 `import` 依赖而非走项目 auto-import，只有全量 lint 才能抓出这类文件里迁移后残留的未使用 import。
6. 全部迁移完成后，在项目源码、测试及生成声明中按旧模式定向搜索，核对完整调用范围，逐项排除同名但用途不同的误报。

## 常用扫描

先将 `scope` 设为目标模块目录或文件。按需选择命令，命中项必须人工核对上下文。

```bash
rg -n "const (raw[A-Z]|has[A-Z]|is[A-Z]|can[A-Z]|show[A-Z]|should[A-Z]|current[A-Z]|selected[A-Z]|submitted[A-Z]|.+Summary|.+Config|.+Value)\s*=" "$scope"
rg -n "const .* = Boolean\(|const .* = !!|const .* = [A-Za-z0-9_?.]+;" "$scope"
rg -n "interface [A-Za-z0-9]+Props|type [A-Za-z0-9]+Props|function [A-Z][A-Za-z0-9]+\(" "$scope"
rg -n "on[A-Z][A-Za-z0-9]+=\{\(.*\) =>|[A-Za-z0-9]+=\"[^\"]+\"|[A-Za-z0-9]+=\{(true|false|0)\}" "$scope"
```

排查"同一函数内多分支重复 wrapper"时，先按**同一文件内**找同一个 className 字符串出现 ≥2 次的候选（跨文件的同名 className 是正常复用，不算），再人工确认是否命中（排除 `.map()` 循环、并列 sibling）：

```bash
rg -H -o 'className="[^"]{12,}"' -n -g '*.tsx' "$scope" | awk -F: '{key=$1"\t"$3; count[key]++} END {for (k in count) if (count[k]>1) print count[k], k}' | sort -rn
```
