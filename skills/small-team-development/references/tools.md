# 开发工具

Python 3.9+，路径相对技能目录。沿用原记录，证据去敏。[Windows](../../bigfu-working-style/references/platforms.md) 按 PATH 找命令，相对路径按 `--cwd` 解析。

## 模块边界

- 先查项目依赖测试。`scripts/change_scope.py --repo <仓库> --audit` 查 HEAD 至工作树含未跟踪。历史用 `--since <起点> --until <终点>`。核分类、移动、混合差异。相似片段与相对导入环从改动文件查起。`--old <符号或路径>` 跨目录查终点，零命中不准删，见[退出条件](development-safety.md#旧实现退出)。
- JS/TS 加 `--boundaries <规则.json>` 查终点声明模块，规则和覆盖见 `--help`。按同规则复查基线。区分静态、类型、懒加载，追反向调用、动态解析和真实写权。同名或同表不证明同一状态。

## 交接与留证

- [task_card.py](../scripts/task_card.py) `new <文件> --title … --goal … --item …`。受阻项及依赖项写顶层 `- [ ] **阻塞** 事项（原因）`。`next <文件> --decisions` 读决定、阻塞和候选，重复章节或示例未闭合报错。旧卡缺项回查原话，人工核依赖、授权和重评条件。
- [run_check.py](../scripts/run_check.py) `--label <检查> --cwd <目录> --evidence <记录.jsonl> -- <命令及参数>`。记录相对调用目录。末行缺换行阻止启动。追加失败先回读，只补记录。passed 仅指零退出。
- 可在 `--` 前加 `--junit <独立报告.xml>`，相对命令目录。核本次新建或更新的 UTF-8 报告。缺失、陈旧、格式或计数异常、零执行、全跳过或失败均非零。复核筛选、跳过与断言。

方法依据见 [DORA 小批量交付](https://dora.dev/capabilities/working-in-small-batches/)、[架构决策记录](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html) 与 [Example Mapping](https://cucumber.io/blog/bdd/example-mapping-introduction/)。
