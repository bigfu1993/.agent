# 技能回归

## 1. 检查

本目录用 PyYAML、Python 3.9+ 跑 `python3 -B scripts/check_skills.py --root .. --tokens --summary`。查重加 `--also <目录>`，全表改用 `--details`。

保留[历史题](../tests/skill-cases.json)原分。[分步题](../tests/routing-cases.json)按当前、后续、跳过及职责评。仅给打乱的题、候选及必要样本，独立推演，不实际操作。增量测相关项，全量测全部，权限、恢复与复测分报。自定基线另传 `--routes`。

## 2. 用量

[离线预算](../tests/token-budget.json)不可累加。超 5% 告警、超 10% 或不可比失败。审核后再调，不自动放宽。用 `~/.cache/tiktoken/o200k_base.tiktoken` 或 `--vocab`，核[词表](https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken)与[指纹](https://github.com/openai/tiktoken/blob/main/tiktoken_ext/openai_public.py)。

- 标准输入限获准的单会话 JSONL。先按任务与验收范围选同类，`--completed 3 2 1` 从旧到新，1 为最近完成轮，可跳号。单轮 `--session last` 或 `current`。逐次合计核对轮次累计，旧快照仅限未压缩轮。工具文本另估，重复计入，非文本不估。勿贴原文、混算或推断因果。
- `--trace 场景名` 从标准输入读去敏数组。按序每入口、节或输出一项，仅含 kind（host、entry、reference、output）与 text。见[组合定义](../scripts/token_budget.py) TEAM_PATHS，独立提取实测输入。web-state 加开发、状态、验证和页面通则，resume-team 先续接。素材和预设用原摘要，另核失败与退出码。
