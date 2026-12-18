---
name: create-game-assets
description: 规划、生成与验收游戏精灵、场景、纹理、模型等美术素材。
---

# 游戏美术素材

完整游戏 UI 流程用 `game-ui-workflow`。本技能处理素材族、规格与验收。按任务读取相应参考，仅用当前可定位的工具与技能。

## 先定样张

1. 看现有原画、截图、精灵、模型、字体、相机、命名及导入设置。除非要求改版，沿用现有方向。用[美术简报](assets/art-direction-brief.md)明确平台、引擎、视角、原生尺寸、比例、透明、色板、帧数与纹理预算。定风格时查[视觉一致性](references/art-direction.md)。
2. 按[清单模板](assets/asset-manifest.json)登记 ID、状态、变体、尺寸、锚点、碰撞、来源、授权与审批。占位与成品分开。按[来源核验](references/provenance.md)查原作者或供应商条款，分别核实游戏内使用和源文件再分发。保留来源、工具、编辑记录与可用元数据，授权不清不公开。
3. 在实际背景和游戏尺寸下评估一张代表样图。用户委托选择时记录理由后推进。复用获批样张，小批量保持轮廓、视角、比例、材质、光向、线条、色彩角色和细节密度。

## 制作与导入

- 生图或编辑时用可用图像工具，宿主提供 `imagegen` 则先遵循该技能。提示写明用途、主体与动作、视角、视觉属性、缩小后须可辨的细节、尺寸、背景、帧数、修改项与不变量。避免用在世画家姓名替代描述，排除文字、签名、样机边框和裁断。透明底用工具原生选项。无工具时交付简报与清单，按授权找许可素材或明确标注占位。
- 精灵、图块、背景、UI 和导入查[栅格管线](references/raster-pipeline.md)。像素画校正网格、色板、像素簇与帧。无缝图块按相邻规则做 3×3 拼接，在原尺寸、缩小视角及引擎中查缝。UI 文字与交互用原生代码，简单图标优先矢量。
- 模型与材质查[三维管线](references/three-d-pipeline.md)，在 DCC 中核对变换、尺度、轴心、法线、拓扑、UV、材质、绑定、碰撞、LOD 和导出。声音与混音可用 `audio-design`。
- 按项目和引擎流程处理裁切、切帧、锚点、命名、过滤、mipmap、色彩空间、压缩与碰撞。缺工具时列出未验项，不假定已完成导入。

## 栅格实测

在技能目录用目标环境运行，示例素材换成项目真实路径。需 Python 3.10+ 和 Pillow 10–13（Pillow 13 需 Python 3.11+）。先查现有环境，仅获准安装后用 `scripts/requirements.txt`。

```bash
python scripts/asset_report.py assets/player-idle.png \
  --expect-size 64x64 --require-alpha --max-colors 48 --json
python scripts/build_preview_sheet.py output/player/*.png \
  --out output/player-preview.png --columns 4 --cell-size 192
```

仅需透明度时用 `--require-alpha`，它只检查有 Alpha 且 `alpha_min < 255`，全透明空图也会通过。逐项检查 JSON 的 `assets`。预期有内容的精灵须 `problems` 为空、`alpha_max > 0`、`content_bounds` 宽高为正。要求全透明底还须 `transparent_pixels > 0`。拒收空图，缺字段待验。

检查预览表及原尺寸或引擎实景。核对轮廓、边缘、状态辨识、帧数、体积、朝向、基线、动作节奏、接缝、视差、内存与压缩。技术检查与视觉验收均满足后才交付，偏差先修源素材。
