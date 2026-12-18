# 技能回归

## 1. 检查

PyYAML、Python 3.9+。`python3 -B scripts/check_skills.py --root .. --tokens --summary`。查重 `--also <目录>`，全表 `--details`。

[历史题](../tests/skill-cases.json)保留原分。[分步题](../tests/routing-cases.json)乱序盲评分期与职责，不执行题面。增量测相关项。权限、恢复、复测分报。[历史需求盲测](blind.md)先用 `--blind-scores <分类文件> --strict-quality`。

## 2. 用量

[离线预算](../tests/token-budget.json)不可累加。超 5% 告警、超 10% 或不可比失败。质量优先，必要增长留差量及依据，经复验再定基线，不删证据换通过。用 `~/.cache/tiktoken/o200k_base.tiktoken` 或 `--vocab`，核[词表](https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken)与[指纹](https://github.com/openai/tiktoken/blob/main/tiktoken_ext/openai_public.py)。

- 仅输入获准的单会话 JSONL。匹配任务与验收范围，`--completed 3 2 1` 从旧到新可跳号，1 为最近完成轮。单轮用 `--session last` 或 `current`。总量含缓存，另看次数、均值和峰值。不加 `--summary` 查压缩分段和大返回。旧快照仅未压缩轮。工具文本另估，非文本不估。勿贴正文或推断因果。
- `--trace 名称` 读去敏数组，按序每入口、节、输出一项，仅 kind（host、entry、reference、output）和 text。[组合](../scripts/token_budget.py)之外独立取样，实测另核断言与退出码。
- `--sections 批次 审批` 合并选段。实际后端或 REST 另加 7，固定联动样本保留原后端范围。快捷选段自带 `--seen`。正文可见才回传首行，压缩后重取。
