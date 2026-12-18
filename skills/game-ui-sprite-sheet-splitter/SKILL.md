---
name: game-ui-sprite-sheet-splitter
description: 将游戏 UI 合图或雪碧图切为独立透明 PNG，校验并打包清单和 ZIP。
---

# 游戏 UI 雪碧图拆分

核对已批准的组件拆解结果、真实源图、`contracts/` 下的 `style-contract.yaml`、`component-contract.yaml`、`asset-manifest.yaml` 和已有 `sprite-contract.yaml`。只有提示或清单时先取得原图。

元素须完整、不接触、四周留白，阴影不跨件，状态顺序固定。复杂背景、粘连、遮挡或碎片分离严重时，先找完整原稿或重新生成有间距的合图。切图无法恢复遮挡像素。文字、数字、网格、水印或说明线应先重新生成无字版，或在获准编辑范围内蒙版修复底纹，检查无空洞和残影。

## 拆分

技能不附打包工具。核对仓库脚本、参数、模式、输入和输出路径后，从仓库根执行，替换示例占位符。缺失时用项目等效工具，否则列明未生成和待验项。

```bash
python3 scripts/split_sprite_sheet.py <source.png> \
  --output-dir <project>/assets/sprites/<pack-id>/items \
  --zip <project>/packages/<pack-id>-png.zip \
  --mode auto --prefix <pack-id>
```

有有效透明底时按 Alpha 检测，纯色或近纯色不透明底采样边缘。核对近邻合并、噪点过滤和安全边距。参数按脚本实际支持调整。

| 现象 | 示例参数 |
| --- | --- |
| 拆碎 / 粘连 | `--connect-gap 6` / `--connect-gap 0` |
| 背景残留 / 浅色被删 | `--mode background --background-tolerance 16` / `--background-tolerance 8` |
| 小图标被滤 / 需要留白 | `--min-area 16` / `--padding 8` |

误切先调整阈值，仍失败则记录人工裁切框。重切用新目录与新 ZIP。只有脚本支持且用户指定覆盖未批准产物时可用 `--force`，不覆盖已批准包。

## 语义 mapping

按检测顺序准备 YAML。脚本支持时传入 `--mapping mappings/shop-components.yaml`。

```yaml
items:
  - semantic_name: shop-buy-button-normal
    component_id: shop-buy-button
    category: button
    state: normal
    slice: {type: 9-slice, margins: [36, 36, 28, 28]}
```

`semantic_name` 为不含扩展名的文件名，按[组件命名规范](../game-ui-component-breakdown/references/naming-conventions.md)保留作用域和状态，静态项也写 `default`。按[切图规则](references/slice-rules.md)记录 slice。检测时可用 `<pack-id>-001.png` 等临时名。

以上序号仅用于检测中间产物。正式文件名按以下示例核对。

```text
shop-button-primary-default.png
shop-nav-home-selected.png
shop-currency-gold-default.png
shop-effect-crescent-glow-default.png
```

## 交付与复核

1. 在 `contracts/sprite-contract.yaml` 记录源页与合图、模式阈值、输出目录、ZIP 路径、人工检查。逐项核对元素 ID、组件 ID、分类、状态、slice、路径、原图坐标、尺寸及透明状态与 `sprite-manifest.yaml` 一致。全局清单至少登记 `kind: sprite-sheet` 与 `kind: package`。
2. 人工逐张确认单元素透明 PNG 完整，无裁断、粘连、文字残影、白边或脏点，阴影及半透明边缘完好。无字核实后才记 `review.text_free: true`，误切或带字不批准。
3. 重命名同步 mapping、清单、契约与引用，重打包并试解压，核对全部 PNG 和清单。通过项目严格校验，在 `quickstart.md` 记录解压用法。需 Atlas 或引擎 JSON 时转 `game-ui-asset-pipeline`。
