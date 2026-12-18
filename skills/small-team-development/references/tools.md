# 开发工具

Python 3.9+，路径相对技能目录。沿用已有记录，证据去敏。

- `scripts/change_scope.py --repo <仓库>` 查暂存、未暂存和未跟踪项。用 `--since <提交>` 加查至 HEAD 的差异，`--path <仓库根相对路径>` 可重复。局部结果仅代表选定范围，交接前复核全仓。
- 多项交付、交接或跨会话且无记录，用 [task_card.py](../scripts/task_card.py) `new <文件> --title … --goal … --item …` 在获准位置创建。首次选项、验收或受阻后用 `next <文件> --decisions`，对照原话复核已确认与依据、被替代判断、待决与复验项。旧卡沿用原记录。交付顺序用顶层复选框，受阻写 `- [ ] **阻塞** 事项（原因）`。
- 需留证时首次就用 [run_check.py](../scripts/run_check.py) `--label <检查> --cwd <执行目录> --evidence <记录.jsonl> -- <命令及参数>`。证据路径相对调用目录，`--cwd` 只影响被测命令。末行缺换行会阻止启动，确认记录完整后修复。命令已运行而追加失败，先回读业务结果再补记，勿重复写入。`passed` 仅代表退出码为零，断言和跳过数查项目报告。
- 有 JUnit XML 时在 `--` 前加 `--junit <本次报告.xml>`，相对命令工作目录。使用独立报告路径。只读本次命令新建或更新的 UTF-8 报告，核用例、失败、错误和跳过。缺失、陈旧、格式或计数不符、零执行、全跳过和失败返回非零。JSONL 分列命令 `status` 和 `tests`。部分跳过、筛选范围和断言有效性仍须人工核实。

方法依据见 [DORA 小批量交付](https://dora.dev/capabilities/working-in-small-batches/)、[架构决策记录](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html) 与 [Example Mapping](https://cucumber.io/blog/bdd/example-mapping-introduction/)。
