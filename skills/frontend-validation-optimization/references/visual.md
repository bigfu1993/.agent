# 视觉还原与布局核验

## 页面与控件

- 桌面和移动视口检查溢出、遮挡、竖排、错位、滚动陷阱、文本可读性、层叠与动态跳动。对照参考核实比例、文案、颜色、密度、层级、交互与响应式表现，偏差先修再交付。
- 滑块、进度条、分段轨道等查空值、最短有效值、普通值、两端、聚焦和禁用，可拖动时实拖至两端。核对轨道、填充、拖拽点与描边的圆角和端点。状态切换时实测控件高度、所在行高和周边位置不变。
- Tailwind 失效先查计算样式、Less 嵌套、优先级、加载顺序与 `!important`。在样式归属处修复，复验受影响状态。

### 检查布局跳动

优先用项目断言。需复用时从[只读模块](../scripts/check-layout.mjs)导入 `layoutCheck`。每个视口单独创建，传入现有 Playwright 页面、主文档内三个唯一 CSS 选择器、状态名数组和项目容差（默认 0 CSS px）。

```js
const check = layoutCheck(page, {control, row, next}, states)
for (const state of states) {
  await enterAndConfirm(state)
  await check.sample(state)
}
const report = check.verify()
```

由项目实现 `enterAndConfirm`，完成操作、确认状态并等待稳定。可向 `sample` 传第二个参数登记已存截图路径。按首个状态对比控件、行和邻项的文档坐标及宽高。超差抛出明细，缺状态、目标不唯一或视口改变时按未验处理。无适用脚本时用浏览器实测或同视口截图比对。几何稳定不能证明无遮挡或交互正确。

## 运行时异常

- 对照[异常反馈](../../frontend-development/references/layout.md#运行时异常)逐入口核分流。后台刷新失败可重新登录用弹窗，手动导出失败无处理动作用 `message`。关闭和复制不改变分类。核同一失败只提示一次，弹窗操作可用，关闭不提交或重试。
- 两类均核错误信息、键盘和触屏可达的“复制日志”按钮，实核剪贴板内容。用隔离样本交错触发两次失败，逐条对照日志与追踪 ID，确认不串单、不泄密。拒绝剪贴板权限时核原浮层可手动复制、无假成功或连环提示。复制不触发业务请求。
- 桌面、移动分别检查提示前、显示中、复制失败和关闭后。查 DOM 无新增占位或行内报错节点，按“检查布局跳动”测控件、所在行和相邻内容无位移。核长文不溢出、消息有足够操作时间、输入和滚动保留、焦点恢复。

## 动效与时序

动画、渐变、拖拽、加载及异步切换先定触发、顺序、终态和中断行为。开启“减少动态效果”后验证内容可见、控件可直接操作。

获准后用录屏核对触发前、变化中、结束、中断与再次触发，记录时段与可复现异常，避开敏感内容。无录屏可用获准的事件时间戳、动画时间线或逐帧观测。截图只证当帧，时长、顺序或流畅度缺证据时标未验。

## 设计稿逐项验收

要求按设计稿、截图或原型 1:1 还原时，以原件为验收规格。固定目标视口、画布比例、浏览器缩放和设备像素比，缺条件时注明假设。全页与局部截图须同视口，精确对照用 `getBoundingClientRect()` 与 `getComputedStyle()`。

1. 全页核对主分区比例、宽高、边界、跨模块对齐与滚动范围。
2. 同级间距统一用 margin 或父级 gap，不叠加。容器留白用父级 padding，避免首尾子项模拟。
3. 同行查 flex 居中，异字号查基线，表头与数据列查列宽、内边距与对齐边，数字默认末位右齐。排查以顶部间距或 translateY 掩盖错位的情况。
4. 局部比较字号、字重、行高、颜色、背景、边框、分割线、圆角、伪元素、阴影、素材清晰度及模型与图表渲染。
5. 实测背景动画、悬停、选择、拖拽、切页、加载、空态和数据变化。
6. 只复用获准技术层。获准复用图表计算或 Three.js 不自动授权沿用 DOM、样式、镜头、背景及交互。

差异逐条标记已消除、用户确认接受或尚未完成。仍有未接受差异或未验动效、交互和状态时不得宣称还原完成。

## 栅格对齐检查

按 `frontend-development` 的“多行栅格的列节奏一致性”核对全页。查相邻行是否共用列节奏、纵缝同轴，卡片是否等高、底边对齐，脚注、图例和操作区是否沉底，指标行是否以 min-height 占位。将 `scope` 设为相关模块或样式目录，排查不同 fr 比例及非预期的起始对齐。

```bash
rg -I --no-line-number 'grid-template-columns' -- "$scope" | sort | uniq -c | sort -rn
rg -n "align-items:\s*(start|flex-start)" "$scope"
```

Windows PowerShell 7 用原生分组，避免按冒号切分路径。无匹配时 `rg` 返回 1。

```powershell
$columns = rg -I --no-line-number 'grid-template-columns' -- $scope
if ($LASTEXITCODE -gt 1) { throw '栅格扫描失败' }
$columns | Group-Object -CaseSensitive | Sort-Object Count -Descending
rg -n 'align-items:\s*(start|flex-start)' -- $scope
if ($LASTEXITCODE -gt 1) { throw '对齐扫描失败' }
```
