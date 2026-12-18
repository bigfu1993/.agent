# 技能回归

## 1. 结构与行为

用带 PyYAML 的 Python 3.9+ 跑 `python3 -B scripts/check_skills.py --root .. --tokens --summary`。查重加 `--also <目录>`。异常保留诊断，`--details` 看全表。

保留[历史四类](../tests/skill-cases.json)评分。另用[分步题](../tests/routing-cases.json)核当前、后续、跳过和职责。自定 `--baseline` 需另传 `--routes`。打乱后只给题和候选，独立推演，不执行题中操作。增量查受影响项，全量查全部，权限、恢复和复测分报。

## 2. 计量

[分段预算](../tests/token-budget.json)不可累加。增长超 5% 告警，超 10% 或不可比返回非零。审核行为再调基线，不自动放宽。

离线用 `~/.cache/tiktoken/o200k_base.tiktoken` 或 `--vocab <文件>`，缺失时核[词表](https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken)与[指纹](https://github.com/openai/tiktoken/blob/main/tiktoken_ext/openai_public.py)。

- 实测加 `--session last` 或 `current`，仅从标准输入传获准的单个 Codex 会话 JSONL，不贴原文。取最近完成轮或当前轮的累计差值，缺起点不估。工具文本另估，largest 为轮内返回序号和估值，完全重复仍计入，非文本不估。勿重复相加。
- 回放加 `--trace <场景>`，标准输入传去敏数组，每项仅含 kind（host、entry、reference、output）与 text。按序每入口、节或输出一项。

## 3. 场景

- team-internal 读小团队入口和 1、3、6。team-business 加 2，team-async 再加时序。其后加 7 和授权为 team-batch，加 7 和切换为 team-migration，迁移再加版本为 team-history。
- web-state 接 team-async，读前端开发入口、状态通则、验证入口、页面通则。resume-team 先读续接再读 team-internal。
- asset-alpha 用 Kenney RPG UI 87 张透明度摘要，c5-debug 用 ST NUCLEO-C562RE 调试摘要，另核样本、失败项和退出码。
