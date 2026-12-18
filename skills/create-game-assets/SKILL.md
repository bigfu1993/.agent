---
name: create-game-assets
description: 规划、生成与验收游戏精灵、场景、纹理、模型等美术素材。
---

# 游戏美术素材

完整游戏 UI 流程用 `game-ui-workflow`。按需查下列参考，只用已确认可用的工具。

## 先定样张

1. 沿用现有画风、字体、相机、命名和导入设置，除非用户要求改版。用[美术简报](assets/art-direction-brief.md)明确平台、引擎、视角、原生尺寸、比例、透明、色板、帧数与纹理预算。定风格时查[视觉一致性](references/art-direction.md)。
2. 按[清单模板](assets/asset-manifest.json)登记 ID、状态、变体、尺寸、锚点、碰撞、来源、授权与审批。占位与成品分开。按[来源核验](references/provenance.md)分别核实原作者或供应商对游戏内使用、源文件再分发的许可。保留工具、编辑记录与元数据，授权不清不公开。
3. 在实际背景和游戏尺寸下评估一张代表样图。用户委托选择时记录理由后推进。复用获批样张，小批量保持轮廓、视角、比例、材质、光向、线条、色彩角色和细节密度。

## 制作与导入

- 生图或编辑时用可用图像工具，宿主提供 `imagegen` 则先遵循该技能。提示写明用途、主体与动作、视角、视觉属性、缩小后须可辨的细节、尺寸、背景、帧数、修改项与不变量。避免用在世画家姓名替代描述，排除文字、签名、样机边框和裁断。透明底用工具原生选项。无工具时交付简报与清单，按授权找许可素材或明确标注占位。
- 精灵、图块、背景、UI 和导入查[栅格管线](references/raster-pipeline.md)。像素画校正网格、色板、像素簇与帧。无缝图块按相邻规则做 3×3 拼接，在原尺寸、缩小视角及引擎中查缝。UI 文字与交互用原生代码，简单图标优先矢量。
- 模型与材质查[三维管线](references/three-d-pipeline.md)，在 DCC 中核对变换、尺度、轴心、法线、拓扑、UV、材质、绑定、碰撞、LOD 和导出。声音与混音可用 `audio-design`。
- 按项目和引擎流程处理裁切、切帧、锚点、命名、过滤、mipmap、色彩空间、压缩与碰撞。缺工具时列出未验项，不假定已完成导入。

## 栅格验收

在技能目录用 Python 3.10+ 和 Pillow 10–13（13 需 Python 3.11+）。缺依赖仅获准后按 [requirements.txt](scripts/requirements.txt) 安装。

```bash
python scripts/asset_report.py sprite.png --require-content --require-transparent-pixel --json
```

- [素材检查](scripts/asset_report.py)按需加 `--expect-size 64x64`、`--max-colors 48`。精灵用 `--require-content` 拒空图。须有全透明像素时加 `--require-transparent-pixel`，仅需部分透明可换 `--require-alpha`，单用后者会放过空图。逐项确认 `problems` 为空，缺结果待验。
- 用 `python scripts/build_preview_sheet.py sprites/*.png --out preview.png` 做预览。结合原尺寸或引擎实景核对背景、轮廓边缘、状态、帧数、朝向、基线、节奏、接缝、视差及体积、内存、压缩。技术与视觉均通过才交付，偏差先修源素材。
