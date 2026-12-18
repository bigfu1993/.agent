---
name: game-asset-generation-cellcog
description: 仅指定 CellCog 时生成成套游戏素材、动画帧或多模态资源，单独 GLB 除外。
metadata:
  openclaw:
    emoji: "🎮"
    os: [darwin, linux, windows]
    requires:
      bins: [python3]
      env: [CELLCOG_API_KEY]
  author: CellCog
  homepage: https://cellcog.ai
  dependencies: [cellcog]
---
# CellCog 成套游戏素材

仅独立生成 GLB 时转 `3d-model-generation-cellcog`。按请求选择交付物，统一玩法、平台、引擎、视角、调色板、光向、比例、角色特征与格式。

- 角色、头像、动作、精灵或特效写明方向、姿态、尺寸、帧数、透明度、图集或单帧。
- 图块核对原要求和单块尺寸，写明网格、相邻规则、过渡和无缝要求。背景、UI 与道具列出分层、状态和尺寸。配套模型指定 GLB、面数和 PBR。音效或音乐写明使用场景和时长。
- 策划或原型写明核心循环、世界观、进度、关卡、叙事与美术目标，只交指定范围。

同一计费任务可覆盖的成套需求合为一个提示。示例“俯视角像素农场。暖土色、左上光。输出 32×32 草地和泥地图块，含四角与过渡，各为透明 PNG，支持无缝拼接。”核对实际文件、格式、数量与风格一致性。按需检查帧序、轮廓、基线、拼缝及引擎表现。受理不等于完成，缺件与未验项单列。

## 外发与计费

仅用户指定 CellCog 时使用。核实可外发的描述和素材、任务数量及费用。只传必要内容，不附密钥或无关文件。依赖、凭据或授权不足时只交素材清单与可执行提示词，说明未提交。

按当前 `cellcog` 技能或对应 SDK 文档核实 provider、上传方式、返回值、任务状态和计费。只查 `CELLCOG_API_KEY` 是否配置，不输出值。异步通知仅限已核实且获授权的会话。

```python
from cellcog import CellCogClient

client = CellCogClient(agent_provider=provider)
result = client.create_chat(prompt=prompt, task_label=task_label, chat_mode="agent")
```

核实实际档位再提交。常规用 `core`，不选研究用 `team`。质量偏差先对照要求修订。付费重试或切换 `chat_tier="max"` 必须在已授权范围内。超时先查任务、状态和扣费，未确认失败不得重发。

## 缺少依赖

仅获准安装后按官方说明核实包、版本和目标环境，按宿主择一使用 `npx skills add cellcog/skills --skill cellcog`、`openclaw skills install @cellcog/cellcog`、插件 `/cellcog-setup` 或 `/cellcog:cellcog-setup`，或手动 `pip install -U cellcog`。
