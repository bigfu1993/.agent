---
name: 3d-model-generation-cellcog
description: 仅指定 CellCog 时，将文字或图片转为 3D 模型，支持批量 GLB。
metadata:
  openclaw:
    emoji: "💎"
    os: [darwin, linux, windows]
    requires:
      bins: [python3]
      env: [CELLCOG_API_KEY]
  author: CellCog
  homepage: https://cellcog.ai
  dependencies: [cellcog]
---
# CellCog 生成 GLB

按文字、草图、产品照片、概念图或清单生成单件或批量模型。本地编辑既有模型沿用项目工具，成套跨媒体游戏素材交 `game-asset-generation-cellcog`。

- 明确对象与变体、目标平台、比例、面数预算、风格、材质和输出 GLB。需要 PBR 时列明金属度、粗糙度、法线贴图。参考图按 SDK 实际要求附加，不假定本地路径可见。
- 批量时共享风格和预算，逐件列出 ID、外形与差异，区分模型数和计费任务数。示例提示“为移动端生成浅橡木椅与胡桃木圆桌，各约一万面。保持统一尺度和哑光木纹，每件独立输出带 PBR 材质的 GLB。”
- 受理后核查真实文件数量、对应关系、可解析的二进制 glTF、纹理与材质、尺度及目标引擎导入情况。未验项单列，不能凭渲染图或受理回执宣称可交付。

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
