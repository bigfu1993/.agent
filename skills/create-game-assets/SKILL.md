---
name: create-game-assets
description: 规划、生成与验收游戏精灵、场景、纹理、模型等美术素材。
---

# 游戏美术素材

游戏 UI 跨阶段用 `game-ui-workflow`。沿用项目风格、字体、相机、命名与导入设置，改版按用户要求。

## 样张与制作

1. 用[简报](assets/art-direction-brief.md)定平台、引擎、视角、原生尺寸、比例、透明、色板、帧数和纹理预算。按[风格](references/art-direction.md)在实际背景与尺寸确认样张，受托选择时记理由。小批复用获批样张，保持轮廓、比例、视角、材质、光向、线条、配色与密度。
2. 按[清单](assets/asset-manifest.json)记 ID、状态、变体、尺寸、锚点、碰撞、审批及来源。区分占位与成品，保留工具、编辑记录和元数据。向原作者或供应商分别[核实许可](references/provenance.md)，游戏内使用与源文件分发分开判断，不明不公开。
3. 生图或编辑优先按宿主 `imagegen` 要求。说明用途、主体动作、视角、风格、尺寸、背景、帧数、缩小可辨细节、改动与不变量。原生透明，避免文字、签名、样机边框、裁断或以在世画家姓名代替描述。无工具交简报和清单，按授权找许可素材或标占位。

[栅格与导入](references/raster-pipeline.md)覆盖精灵、场景、UI、像素网格与切帧。无缝图块先定相邻规则，3×3 拼接查原尺寸、缩小及引擎接缝。UI 文字和交互用代码，简单图标优先矢量。模型材质查[三维管线](references/three-d-pipeline.md)，缺工具标未验。

## 栅格验收

在技能目录用 Python 3.10+ 与 [Pillow 10–13](scripts/requirements.txt)（13 需 Python 3.11+），安装须获准。两脚本支持带引号的文件名通配符，未匹配报错。

```sh
python3 -B scripts/asset_report.py 'sprites/*.png' --require-content --require-transparent-pixel --summary
```

[批检](scripts/asset_report.py)核总数和失败项，非零查因。允许部分透明时用 `--require-alpha` 替换全透明像素条件，仍须 `--require-content` 拒空图。按需加 `--expect-size 64x64 --max-colors 48`。明细用 `--json` 替换摘要，核 `problems` 为空、`alpha_max > 0`、`content_bounds` 宽高均正，缺字段标未验。

用 `python3 scripts/build_preview_sheet.py 'sprites/*.png' --out preview.png` 预览。原尺寸及引擎复核边缘、背景、状态、帧序、朝向、基线、节奏、视差、压缩与内存。技术和视觉都通过再交付。
