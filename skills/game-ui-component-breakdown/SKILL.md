---
name: game-ui-component-breakdown
description: 从获批游戏页面拆出透明组件、图标和状态素材。已有合图转切片流程。
---

# 游戏 UI 组件拆解

读取源页与 `contracts/` 中的 `style-contract.yaml`、`screen-contract.yaml`、`component-contract.yaml`、`asset-manifest.yaml`。清单中源页未标 `approved: true` 时暂停并先验收。仅切现成合图直接用 `game-ui-sprite-sheet-splitter`。

按指定范围先登记组件 ID、分类、用途、共享或页面专属、尺寸、状态和源页。各状态共享同一 `component_id`，轮廓稳定，保留原主次关系。

## 单件与状态

在 `prompts/components/<component-id>.md` 按组件名称、来源与用途、尺寸和状态、继承字段、图像生成提示词、反向限制、验收记录编写独立提示。明确只做单个游戏 UI 素材，中心构图、留安全边距，继承色调、材质、光向、描边、厚度与圆角。

- `background` 保留完整场景，去掉前景角色、文字与所有 UI，延展边缘自然连续。
- `control` 与 `container` 保持完整边框、文字留白及点击质感。按钮、面板、弹窗、进度条登记 `slice`，九宫格边距须人工预览。
- `icon` 统一透视与光照，缩小仍可辨认，无要求不加底板。
- `character` 轮廓完整、姿态适合原布局，不复刻未授权角色。`decoration` 可叠加，无矩形底。

## 生成与验收

默认逐件、逐状态生成无字原稿，除背景外透明。用 `<component-id>-<state>-v<数字>.<ext>` 保留版本，逐件登记清单并更新组件契约。核对路径、源页、尺寸、比例、状态差异、光向、透明边缘，无乱码、脏边、残底或裁断。工具不可用时只交契约与提示，标 `pending-generation`。

需批量切片交付时可用合图作中间产物。选透明或纯色底，状态顺序固定，元素完整且留足间隔，阴影和发光不跨件，禁文字、编号、网格、水印与箭头。转 `game-ui-sprite-sheet-splitter` 输出独立 PNG 并逐件验收。切片包遵循[语义命名规范](references/naming-conventions.md)，通过清单追溯原稿版本，不能批准检测序号名。
