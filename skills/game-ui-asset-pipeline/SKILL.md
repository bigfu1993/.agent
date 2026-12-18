---
name: game-ui-asset-pipeline
description: 将获批切片打包为 Atlas，保留状态与 9-slice，导出引擎 JSON。
---

# 游戏 UI Atlas 与引擎交付

只处理已批准、语义名称唯一的透明 PNG。合图先交 `game-ui-sprite-sheet-splitter`，不猜像素语义。核对 `contracts/sprite-contract.yaml` 为 `approved`、`review.text_free: true`，每项含 `component_id`、`state`、`slice`。按[切图规则](../game-ui-sprite-sheet-splitter/references/slice-rules.md)检查 `full`、`1:1`、`tile` 与 `9-slice`，九宫格边距按 `[left, right, top, bottom]` 排列，须在目标尺寸人工预览。

以下命令依赖项目脚本。核对参数和输出位置后从仓库根分步执行，`specs/<project-id>` 整体替换为实际权威目录。优先生成新版本，未经授权不覆盖。缺脚本时找项目等效流程，否则列明未生成或未校验的文件。

## 打包

按 `contracts/atlas-contract.yaml` 运行 `python3 scripts/build_sprite_atlas.py specs/<project-id>`。禁止旋转，按需补齐到 2 的幂。核对 Atlas PNG 与 JSON，保留 region、pivot、state、组件 ID 和 slice，契约记 `packed`。人工确认区域尺寸匹配源图、无重叠裁断或透明污染、九宫格中心可拉伸后改为 `approved`。

## 导出

按 `contracts/export-contract.yaml` 运行 `python3 scripts/export_engine_manifest.py specs/<project-id>`。逐个解析目标 JSON，确认同一 Atlas 及以下引擎字段。

- Godot 用 texture、region、patch margins。
- Unity 用 Sprite Multiple rect、pivot、border、pixels per unit。
- Cocos 用 frame rect、original size、cap insets。
- Generic 用 Atlas 与 sprite metadata。

导出契约获批且项目严格校验通过后交付。JSON 不含原生 `.tres`、`.tscn`、Unity SpriteAtlas 或 Cocos 工程导入器。
