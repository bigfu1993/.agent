# 开发工具

Python 3.9+，路径相对技能目录。沿用已有记录，证据去敏。

- `scripts/change_scope.py --repo <仓库>` 查工作树，`--since <提交>` 加查至 HEAD。`--path <根相对路径>` 可重复，收口查全仓。
- 加 `--audit` 得 JSON，默认 HEAD 到工作树含未跟踪。纯历史用 `--since <起点> --until <终点>`。核分类增删净值、二进制字节、移动与格式线索。混合改动逐块归属。
- 审计可重复加 `--old <符号或路径>`。跨目录查终点字面引用。相似片段、JS/TS 相对导入环仅从变动文件查起，设计前另核依赖与写权。核样例与跳过项，零命中不准删，见[退出条件](development-safety.md#旧实现退出)。
- 多项或交接无记录时用 [task_card.py](../scripts/task_card.py) `new <文件> --title … --goal … --item …`。顶层按序，受阻项及依赖它的事项写 `- [ ] **阻塞** 事项（原因）`。`next <文件> --decisions` 读决定、阻塞和候选，章节重复或未闭合示例报错。旧卡缺项回查原话，人工核依赖、授权和重评条件。
- 首次留证用 [run_check.py](../scripts/run_check.py) `--label <检查> --cwd <目录> --evidence <记录.jsonl> -- <命令及参数>`。记录相对调用目录。末行缺换行会阻止启动。追加失败先回读结果，只补记录。passed 仅指零退出。
- 有 JUnit 时在 `--` 前加 `--junit <独立报告.xml>`，相对命令目录。只验本次新建或更新的 UTF-8 报告。缺失、陈旧、格式或计数异常、零执行、全跳过或失败均非零。分查 status、tests、筛选、部分跳过与断言。

方法依据见 [DORA 小批量交付](https://dora.dev/capabilities/working-in-small-batches/)、[架构决策记录](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html) 与 [Example Mapping](https://cucumber.io/blog/bdd/example-mapping-introduction/)。
