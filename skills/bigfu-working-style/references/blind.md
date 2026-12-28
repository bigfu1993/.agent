# 项目需求盲测

1. 在授权历史中选未作训练样例的真实任务，按首次提问和当时可见材料截断。去敏，只在隔离目录存最少样本。隔离后续记录、现行实现和答案。原版本缺失时只测可判断项。曾用于调优的题只报回归。
2. 出题人先冻结题号、判据和依据。must 核明示或硬约束，insight 核当时能发现的边界，delivery 核方案与验收。后续新增需求、当时不可能知道的事实不扣分。仅建议不算已决定。
3. 两份独立答卷使用相同题面、材料、预算和工具权限。每题随机交换顺序，阅卷者看不到版本，只按判据逐项记 0 或 1，另数无依据断言、需要用户答复的问题。事先注明哪些事实可查或已定。可从当时材料确定、重复或与决策无关的提问才算可避免。涉及授权和不可逆选择不能靠猜省问。复核分歧，解盲后统一 a 为基线、b 为候选。每轮换留出题。
4. 在技能目录按[平台](platforms.md)选解释器。Bash 用 `python3 -B scripts/check_skills.py --root .. --blind-scores rubric.json < grades.json`。PowerShell 用 `Get-Content -LiteralPath grades.json -Raw -Encoding UTF8 | & $py -X utf8 -B scripts/check_skills.py --root .. --blind-scores rubric.json`。分类文件与标准输入分别如下面两例，仅存代号和数字。新判分在每份答卷中加 `avoidable`（可避免提问数，不能超过 `questions`），旧组全部缺省时不推算。

```json
{"H1":["must","insight","delivery"]}
```

```json
{"H1":{"a":{"checks":[1,0,1],"assumptions":1,"questions":1,"avoidable":0},"b":{"checks":[1,1,1],"assumptions":0,"questions":1,"avoidable":0}}}
```

新一轮比较使用 `--blind-scores rubric.json --strict-quality`。出题前冻结必须交给用户决定的事项，逐答加 `avoidable` 与 `missed`（漏掉的必要澄清数，无则 0）。仅在擅自作主或遗漏会影响结果的分歧时计漏问。列为待决、给出条件方案且暂缓相关动作可满足澄清要求。关键验收列为 must。

候选缺硬约束、丢失基线任一命中项、缺必要澄清或有无依据断言时，`quality_ok=false` 并返回非零。保留原分，先核证据并复测，不能以用量改善放行。通过后再单独核预算。两版共漏项见 `shared_missed`，即使无退步也须逐项判影响、补验并单列结果。可省提问另报，避免惩罚必要追问。旧记录沿用普通模式，仅表明汇总成功。

先复核 `review` 的候选硬约束缺项、逐题新增的无依据断言与可省提问，再查 `a_only` 退步和 `b_only` 改进。缺题、重复键、错位长度、非法值返回非零。脚本不判语义。先核用户目标、授权、关键边界和验收，再比较用量。漏项不能被省量或总分抵消。实际澄清轮次、返工、运行验收及总 token 仅凭已结束任务另报。没有记录标未测，不用回答长度代替用量。
