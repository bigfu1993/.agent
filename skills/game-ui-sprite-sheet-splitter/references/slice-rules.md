# 切图方式与 9-slice

项目 `config/slice-rules.yaml` 优先，否则按下表。

| 组件 | 方式 |
| --- | --- |
| Button、Frame、Popup、Panel、Progress | `9-slice` |
| Card、Badge、Character、NPC、Decoration、Background | `full` |
| Icon、Currency | `"1:1"` |
| 可重复纹理 | `tile` |

```yaml
slice:
  type: 9-slice
  margins: [left, right, top, bottom]
```

边距非负，左右之和小于宽，上下之和小于高。核实工具能保存并校验边距。在目标尺寸预览，文字不烘焙，四角和描边不拉伸。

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

按[命名规范](../../game-ui-component-breakdown/references/naming-conventions.md)填 `semantic_name`，不含扩展名，静态状态用 `default`。`shop-001.png` 等序号名仅限检测。正式文件名示例

```text
shop-button-primary-default.png
shop-nav-home-selected.png
shop-currency-gold-default.png
shop-effect-crescent-glow-default.png
```

## 项目拆分示例

仅示意项目工具，先核实参数和输出。Windows 按[平台](../../bigfu-working-style/references/platforms.md)选择解释器，PowerShell 用单行命令。

```powershell
& $py -X utf8 -B scripts/split_sprite_sheet.py $source --output-dir (Join-Path $project "assets/sprites/$id/items") --zip (Join-Path $project "packages/$id-png.zip") --mode auto --prefix $id
```

```bash
python3 scripts/split_sprite_sheet.py "$source" \
  --output-dir "$project/assets/sprites/$id/items" \
  --zip "$project/packages/$id-png.zip" --mode auto --prefix "$id"
```

| 现象 | 示例参数 |
| --- | --- |
| 拆碎 / 粘连 | `--connect-gap 6` / `--connect-gap 0` |
| 背景残留 / 浅色被删 | `--mode background --background-tolerance 16` / `--background-tolerance 8` |
| 小图标被滤 / 需要留白 | `--min-area 16` / `--padding 8` |

## 单包只读检查

仅适用以下格式。其他结构沿用项目工具，勿改契约迁就检查器。

- 三份 YAML 均用 `items` 数组，每项含映射示例五字段，名称为组件 ID 加可选变体和状态。`"1:1"` 保留引号。
- 契约与清单另含唯一字符串 `element_id`、`path`、整数 `x/y/width/height`、`transparent: true`，可附小写 `sha256`。坐标仅比对记录，不验源图边界。
- 导出目录仅放单层 PNG。ZIP 根放同名清单，PNG 按 `path` 放根或 `items/`。逐件比对 SHA-256，不落盘解压。

在技能目录用含 PyYAML 和 Pillow 的 Python，复用[素材检查](../../create-game-assets/scripts/asset_report.py)。替换示例路径。Windows 先将 `$pack` 设为实际目录。

```powershell
& $py -X utf8 -B scripts/check_package.py --mapping (Join-Path $pack 'mapping.yaml') --contract (Join-Path $pack 'contracts/sprite-contract.yaml') --manifest (Join-Path $pack 'sprite-manifest.yaml') --items (Join-Path $pack 'items') --zip (Join-Path $pack 'shop-png.zip')
```

```sh
pack=/path/to/pack
python3 -B scripts/check_package.py --mapping "$pack/mapping.yaml" \
  --contract "$pack/contracts/sprite-contract.yaml" --manifest "$pack/sprite-manifest.yaml" \
  --items "$pack/items" --zip "$pack/shop-png.zip"
```

默认非空且至少一个像素 Alpha < 255。要求零 Alpha 像素加 `--require-transparent-pixel`。查 JSON 的 `errors`。通过返回 0，失败 1，用法错 2。
