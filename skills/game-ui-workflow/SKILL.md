---
name: game-ui-workflow
description: 编排游戏 UI 多阶段交付与审批，从策划到引擎资源。单项任务选专项技能。
---

# 游戏 UI 总控

咨询、审阅、估算只读。估算先盘点已有材料，再分阶段列工作量、依赖、前提和风险。单项用专项，跨阶段沿权威目录和项目 ID 续接。只问影响题材、平台、比例或范围的阻断项，标明可逆假设，关键事项未决不冻结契约。

## 七步与批准条件

1. [策划](../game-ui-product-design/SKILL.md)　`gdd.md`、`prd.md`、`interaction.md` 实质完整并获批。仅用户明确跳过时在 `quickstart.md` 记原因与范围，保留原批准状态。
2. 基准页　补规格、研究、样式草案、首屏契约和资源清单。用[单页技能](../game-ui-page-generator/SKILL.md)只做一张未批准探索稿，确认构图与层级。首次无需已有基准页。
3. 风格　结构确认后固定布局，用 `game-ui-specification` 比较候选。用户选定且验收通过后批准样式与基准页。
4. 延展　用 `game-ui-extension` 在 `plan.md` 排玩家旅程、依赖和批次。范围未定只交屏幕地图。范围、样式和基准页均获批后按批逐页生成。
5. 拆解　`game-ui-component-breakdown` 只拆清单中 `approved: true` 的页面。先登记组件契约，再逐状态交付可追溯无字素材，非背景默认透明。
6. 切片　有实际合图才用 `game-ui-sprite-sheet-splitter` 导出透明无字 PNG、坐标清单和 ZIP。人工查裁断、粘连、阴影与边缘，误切先调阈值或重做合图。
7. 引擎　语义映射、状态及适用的 9-slice 审核后，用 `game-ui-asset-pipeline` 交不旋转 Atlas PNG 与 JSON。核对区域、边距及目标引擎清单，原生工程另验。

每步先列目标、输入、改动和停止条件，结束给状态、产物、待验项、选项、下一步条件与可复制调用。缺批准即停，指引不授权。

## 一致性与校验

- `spec.md` 记玩法、平台、比例、语言、故事、范围、首屏、交付物、参考来源及视觉、功能、版权验收。研究记入 `research.md`，不复刻受保护内容。风格变更先改规格与样式契约，关联资源标 `stale`。改结构先更页面契约，不覆盖获批版本。
- 按页或组件存提示词。无工具标 `pending-generation`，不虚构图片。核对尺寸、比例、版本来源与中文排版，乱码改无字底板。
- 优先在仓库根核实并运行项目 `python3 scripts/validate_project.py <文档目录>`。交付前可在技能目录用 Python 3.9+ 和 PyYAML 做[只读预检](scripts/check_contracts.py) `python3 -B scripts/check_contracts.py <文档目录>`。仅适用三稿首节为“文档状态”、`contracts/` 下 v1 样式、页面、组件及资源清单齐备的整批复核。查 ID、引用、批准和过期。错误、待处理或未验返回 1。通过不代表授权，另查真实切片包与引擎文件。
- 按范围复核六类 Spec-Kit 产物、三稿、任务和切片包。缺脚本或格式不符时手核文件、ID、状态与引用。只读时仅报证据与缺口。获准修改后修错，警告在 `quickstart.md` 解释或解决，缺口记入 `tasks.md`。项目强制校验未过仍未完成。
