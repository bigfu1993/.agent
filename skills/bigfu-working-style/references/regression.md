# 技能回归

## 1. 结构与行为

用含 PyYAML 的 Python 3.9+ 在技能目录跑 `python3 -B scripts/check_skills.py --root .. --tokens --summary`。同宿主查重加 `--also <目录>`。去掉 `--summary` 看差量，`--details` 展开全部。告警和失败始终保留诊断。

默认查[历史四类](../tests/skill-cases.json)和[分步题](../tests/routing-cases.json)。自定义 `--baseline` 时另传 `--routes` 才查分步。盲测只给打乱的题和候选技能，原正反例计分不变。另核当前、后续、跳过及职责。增量测相关项，全量测全部，权限与恢复独立评。只推演，不执行题中操作，不自动存对话。定向复测单列。

## 2. 离线预算

按[预算](../tests/token-budget.json)逐段估算，指标有重叠。增长超过 5% 告警，超过 10% 或不可比返回非零。审核范围与行为后才更新预算，禁止自动放宽。

读取 `~/.cache/tiktoken/o200k_base.tiktoken` 或 `--vocab <文件>`。缺失时取 [OpenAI 词表](https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken)，核对[官方指纹](https://github.com/openai/tiktoken/blob/main/tiktoken_ext/openai_public.py)。检查器不联网。

## 3. 分段回放

加 `--trace <场景>`，标准输入传去敏数组，每项仅含 `kind`（host、entry、reference、output）与 `text`。按实际顺序每入口、章节或输出一项。重复仍计入总量，repeated 单列完全相同的部分。固定组合不代表实际采样或账单。

- 小团队入口与工程章节。team-internal 读 1、3、6，team-business 加 2，team-async 再加时序，team-migration 再加 7 和边界切换。
- web-state 在 team-async 后读前端开发入口、状态通则、前端验证入口和页面通则。resume-team 在 team-internal 前读续接入口。
- asset-alpha 取 Kenney RPG UI 87 张透明度摘要，c5-debug 取 ST NUCLEO-C562RE 调试预设摘要。各传一份原输出，另核样本、失败项及退出码。
