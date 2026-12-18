---
name: game-ui-asset-pipeline
description: 将获批切片打包为 Atlas 或导出引擎 JSON，不生成原生资产。
---

# 游戏 UI Atlas 与引擎交付

合图先转 `game-ui-sprite-sheet-splitter`。只打包获批透明 PNG，人工逐张核对唯一语义名与组件、状态的映射。确认 `contracts/sprite-contract.yaml` 为 `approved`、`review.text_free: true`，每项含 `component_id`、`state`、`slice`。按[切图规则](../game-ui-sprite-sheet-splitter/references/slice-rules.md)检查 `full`、`1:1`、`tile` 与 `9-slice`，九宫格边距按 `[left, right, top, bottom]` 排列，须在目标尺寸人工预览。

核对项目脚本、参数与输出，从仓库根分步执行，`specs/<project-id>` 换为实际文档目录。优先新版本，未经授权不覆盖。缺脚本先找等效流程，否则列明缺件与未验项。

## 打包

按 `contracts/atlas-contract.yaml` 运行 `python3 scripts/build_sprite_atlas.py specs/<project-id>`。禁止旋转，按需补齐到 2 的幂。核对 Atlas PNG 与 JSON，保留 region、pivot、state、组件 ID 和 slice，契约记 `packed`。人工确认区域尺寸匹配源图、无重叠裁断或透明污染、九宫格中心可拉伸后改为 `approved`。

## 导出

按 `contracts/export-contract.yaml` 运行 `python3 scripts/export_engine_manifest.py specs/<project-id>`。逐个解析目标 JSON，确认同一 Atlas 及以下引擎字段。

- Godot 用 texture、region、patch margins。
- Unity 用 Sprite Multiple rect、pivot、border、pixels per unit。
- Cocos 用 frame rect、original size、cap insets。
- Generic 用 Atlas 与 sprite metadata。

导出契约获批且项目严格校验通过后交付。JSON 不含原生 `.tres`、`.tscn`、Unity SpriteAtlas 或 Cocos 工程导入器。
