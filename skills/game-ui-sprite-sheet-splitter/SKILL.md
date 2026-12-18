---
name: game-ui-sprite-sheet-splitter
description: 将游戏 UI 合图或雪碧图切为独立透明 PNG，校验并打包清单和 ZIP。
---

# 游戏 UI 雪碧图拆分

核实获批组件、真实合图及 `contracts/` 内的 `style-contract.yaml`、`component-contract.yaml`、`asset-manifest.yaml` 和已有 `sprite-contract.yaml`。仅有提示或清单时先取原图。

## 拆分

1. 元素须完整分离、留白，阴影不跨件，状态顺序固定。背景复杂、粘连或遮挡时先找完整原稿或重生成有间距的合图，裁切无法恢复遮挡像素。文字、网格、水印等须重生成无字版或获准后蒙版修复，核查空洞和残影。
2. 按检测顺序准备[语义映射与切图参数](references/slice-rules.md)。序号名仅用于检测，正式命名保留作用域和状态，如 `shop-currency-gold-default.png`。
3. 从仓库根核对并使用项目 `scripts/split_sprite_sheet.py` 或等效工具。缺工具时列明未生成和待验项。透明底按 Alpha 检测，近纯色不透明底采样边缘。误切先调阈值、近邻合并、噪点和边距，仍失败则记录人工裁切框。
4. 重切用新目录和新 ZIP。仅脚本支持且用户指定覆盖未批准产物时可用 `--force`，不覆盖已批准包。

## 交付与复核

1. 切图契约记录源页与合图、模式参数、输出目录、ZIP 路径和人工检查。全局清单登记 `kind: sprite-sheet` 与 `kind: package`。改名同步映射、清单、契约和引用，重新打包。
2. 优先用项目校验器。缺同类检查时按[适用格式和命令](references/slice-rules.md)运行[只读检查](scripts/check_package.py)，比对映射、契约、清单、单件 PNG 和 ZIP。失败查因复测。仍须试解压、核对清单与全部文件，通过项目要求的严格校验。
3. 人工逐件核实透明、无字、阴影及半透明边缘，无裁断、粘连、白边或脏点。确认无字后才记 `review.text_free: true`，误切或带字不批准。在 `quickstart.md` 记录解压用法。需 Atlas 或引擎 JSON 时转 `game-ui-asset-pipeline`。
