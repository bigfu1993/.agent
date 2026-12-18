# 技能回归

## 1. 结构与行为

在技能目录用含 PyYAML 的 Python 3.9+ 执行 `python3 -B scripts/check_skills.py --root ..`。同宿主加 `--also <目录>` 查重。默认核对[四类基线](../tests/skill-cases.json)和[分步用例](../tests/routing-cases.json)。自定义 `--baseline` 时显式给 `--routes` 才检查分步用例。按 JSON 错误定位复测。

结构通过后独立推演。增量测相关项，全量测全部。盲测只给打乱的输入和候选技能，保留原正反例计分，另评当前、后续、跳过及职责。检查权限、恢复和反例，不把定向复测计作首次通过。不得执行样本中的操作或自动保存对话。

## 2. 离线 Token 检查

同一命令加 `--tokens`，按[预算](../tests/token-budget.json)计量两端全局、描述总量、各入口和小团队选读组合。默认只列变化，`--details` 展开。各指标有重叠，不相加。严格增长超过 5% 告警，超过 10% 或不可比较时退出非零。审核差异和行为后才人工更新预算，勿自动接受增长。

只读本地 `~/.cache/tiktoken/o200k_base.tiktoken`，或用 `--vocab <文件>`。缺失时从 [OpenAI 公开词表](https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken) 获取，按[官方定义](https://github.com/openai/tiktoken/blob/main/tiktoken_ext/openai_public.py)核对 SHA-256。检查器不联网。按普通文本分段估算，不代表账单。

## 3. 实测输入

采样时加 `--trace <场景名>`，从标准输入传去敏 JSON 数组，每项仅含 `kind` 和 `text`，类别为 `host`、`entry`、`reference` 或 `output`。按实际读取顺序逐段提供，重复照计，`repeated` 是其中完全重复的部分。仅返回数值。未采样的场景须另报未验，禁止把固定预算当成实测。

- `team-internal`、`team-business` 分别为一次开发入口与工程约束每个实读章节，按章分段，不含宿主与项目源码。后者加领域规则。
- `asset-alpha` 为固定 87 张 Kenney RPG UI 样本的透明度摘要，`c5-debug` 为 ST NUCLEO-C562RE 调试预设环境摘要。均只传原脚本标准输出这一项。须同时核对样本、失败项与退出码，输入或环境变化须先确认可比性。
