---
name: game-ui-asset-pipeline
description: 将已批准并具备语义命名的游戏 UI 素材打包为 Atlas，保留状态与 9-slice 数据，导出 Godot、Unity 或 Cocos 等引擎交接用 JSON。
---

# 游戏 UI Atlas 与引擎交付

把已经批准的语义 PNG 转换成 Atlas 与引擎 JSON。此技能不执行像素识别，不自动猜测语义，也不声称生成原生引擎工程文件。

## 前置条件

- `sprite-contract.yaml` 状态为 `approved`
- 所有 PNG 使用语义名称
- 每个 item 关联 `component_id`、`state` 和 `slice`
- `review.text_free: true`
- 9-slice margins 已人工预览

## 切图方式

- `9-slice`：按钮、面板、弹窗、进度条
- `full`：卡片、角色、徽章、背景
- `1:1`：图标、货币
- `tile`：可重复纹理

9-slice margins 格式：

```yaml
slice:
  type: 9-slice
  margins: [left, right, top, bottom]
```

## Atlas

以下两个命令是目标项目的脚本示例，技能未附带打包器或导出器。分别确认项目根目录下有对应脚本、参数和输出路径符合契约后，从仓库根执行。示例用新项目默认目录，已有项目将 `specs/<project-id>` 整体替换为已确认的实际文档目录。已有输出优先生成新版本，未经授权不覆盖。工具缺失时使用项目已有的等效流程，否则保留待处理状态，列明未生成或未校验的文件。

读取 `contracts/atlas-contract.yaml` 后打包：

```bash
python3 scripts/build_sprite_atlas.py specs/<project-id>
```

对照契约核实打包结果：

- 使用透明 PNG
- 不旋转素材
- 可补齐到 2 的幂尺寸
- 保存 region、pivot、state、component ID 和 slice
- 生成 Atlas PNG 与 JSON
- 更新 atlas contract 为 `packed`

打包完成后人工检查，再将状态改为 `approved`。

## 引擎 JSON

读取 `contracts/export-contract.yaml`，执行：

```bash
python3 scripts/export_engine_manifest.py specs/<project-id>
```

支持：

- Godot JSON：texture、region、patch margins
- Unity JSON：Sprite Multiple rect、pivot、border、pixels per unit
- Cocos JSON：frame rect、original size、cap insets
- Generic JSON：Atlas 与 sprite metadata

这些文件是确定性交付清单。原生 `.tres`、`.tscn`、Unity SpriteAtlas 和 Cocos 工程导入器不属于本次 JSON 交付。

## 人工验收

- Atlas 无重叠、裁断和透明污染
- region 与源 PNG 尺寸一致
- 9-slice 留有可拉伸中心
- 所有语义名称唯一
- 引擎 JSON 引用同一 Atlas
- 禁止把 native project files 标记为已生成

## 完成定义

- `atlas-contract.yaml` 状态为 `approved`
- Atlas PNG 与 JSON 存在
- `export-contract.yaml` 状态为 `approved`
- 每个目标引擎 JSON 存在并可解析
- 项目严格校验通过
