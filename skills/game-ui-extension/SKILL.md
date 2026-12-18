---
name: game-ui-extension
description: 梳理游戏玩家路径、缺失页面、状态与优先级，形成屏幕地图和契约。
---

# 游戏 UI 延展

仅评估截图或查缺页时保持只读。区分可见入口、推断与待实测跳转，不创建项目。单页绘制交 `game-ui-page-generator`。

正式延展先查 `gdd.md`、`prd.md`、`interaction.md`。缺失时转 `game-ui-product-design`，三稿获批或已记录用户明确跳过后再推进。读取 `spec.md`、`research.md`、`plan.md` 和 `contracts/` 内的样式及页面契约。

## 从玩家路径找缺口

1. 将已有页面放入首次进入、核心循环、结算、成长或下一局及日常回流路径，排查无入口、无出口和状态断点。全面审计再查[页面分类表](references/screen-taxonomy.md)。
2. 合并重复入口。标记 `must-have`（核心循环或安全交付必需）、`genre-specific`（玩法要求）、`optional`（增强留存或表现），不为凑齐分类扩展首版。
3. 大厅突出高频操作，次级活动归入活动中心。支持批量、筛选、预设、领取或跳转来源。明确价格、概率、结算时间及规则。HUD 适配输入方式，不遮挡玩法。沿用样式契约，让主操作三秒内可识别。

## 页面契约与批次

在 `contracts/screen-contract.yaml` 逐页登记以下字段。

- 稳定小写连字符 `id`、`purpose`、`entry_points`、1–3 个 `primary_actions` 及 `dependencies`。
- 顶中底和悬浮区 `layout`、共享及专属 `components`、货币/计时/库存等 `data_needs`。
- `states` 覆盖默认、加载、空、锁定、可领、冷却及错误。`edge_cases` 覆盖容量、过期、断网和资源不足。

在 `plan.md` 按依赖和价值排列屏幕地图与批次（基准页 → 高复用系统页 → 运营页）。在 `tasks.md` 按 `[extension]`、`[page]` 分类，说明缺口、合并理由与风险。范围未确认时只交地图，样式与基准页也须获批才批量生图。
