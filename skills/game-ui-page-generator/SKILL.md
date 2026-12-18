---
name: game-ui-page-generator
description: 按游戏 UI 契约生成单页方案、提示词与图稿，含基准页原型。
---

# 游戏 UI 单页

每次处理一个页面。已批准页面的组件拆解交 `game-ui-component-breakdown`。

## 前置检查

1. 读 `gdd.md`、`prd.md`、`interaction.md`。三稿的 `文档状态.status` 均须为 `approved`。缺稿、缺状态或未获批时转 `game-ui-product-design`。仅在用户明确跳过且已记入 `quickstart.md` 的范围内例外。
2. 核对 `spec.md`、`research.md`、`contracts/style-contract.yaml`、`contracts/screen-contract.yaml` 目标条目、`contracts/asset-manifest.yaml` 和已有批准基准页。
3. 首张基准页不需要前序基准页，先交未批准探索稿。样式为 `draft` 时也只允许探索稿。

## 提示文件

保存 `prompts/pages/<screen-id>.md`。以页面名称为标题，依次写页面定位、视觉约束、布局与组件、状态、图像生成提示词、反向限制、验收记录。

- 对齐页面 ID、目的、交互主流程、主操作与关键状态。写明游戏类型、平台、比例、参考尺寸、角色或玩法焦点、顶中底和悬浮区的具体内容，区分主次、导航、资源与可点击元素。
- 正向提示继承契约与基准页的色值、材质、光向、圆角、描边、图标、字体及中文排版策略。
- 排除乱码、错误文字、商标、未授权角色、按钮变形、透视错误、粘连、遮挡、层级混乱、过度复杂、低清晰度及契约外风格。

## 生成与验收

获准生图且工具可用时按最接近的比例生成，保存到 `assets/pages/<screen-id>-v<数字>.<ext>`。保留批准版本，更新页面契约及清单中的实际路径、尺寸、状态和版本来源。工具离线时保存提示并回读路径，登记 `status: pending-generation` 与 `approved: false`，不造图。

核对主操作、比例、安全区、导航、风格和状态方案。乱码不签收，改用无字底板并明确后期排字区域。仅当文字可读或后期方案明确、其余条件均满足且用户确认或项目验收规则通过，才设 `approved: true`。交付方案、提示、实际图稿或待生成状态、契约更新及拆解建议。
