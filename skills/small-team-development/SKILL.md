---
name: small-team-development
description: 开发、修复或重构时拆分交付、权衡工期并验收。纯咨询或只读评审除外。
---

# 小团队开发与验收

用现有任务记录或对话确认用户结果、边界、负责人和证据。改代码前读[工程约束](references/engineering.md)第 1、3–6 节。产品、原型、页面、接口、组件和数据结构加读第 2 节，后端和 REST 加读第 7 节。遵守项目更具体的约定。

## 从目标到验收

1. 明确谁从哪里进入、做什么、怎样看到成功。给出一个可复现的成功例，关键限制补失败或拒绝例。
2. 按角色、场景或范围拆可独立演示的结果，每项包含必要界面、接口与存储。标明依赖和取舍。只有影响承诺、业务规则、关键契约或授权的未决选择才集中确认。受阻时推进其他已授权工作。
3. 从真实入口追到业务规则与权威数据，复用现有模块。跨模块时核对接口、状态、权限、持久化、兼容与恢复。关键未知用有时间上限、判据和停止条件的小实验验证。
4. 先复现缺陷或锁定易回归边界，再接通最小完整链路。逐项运行相关测试并尽早联调。失败先回读状态，换安全方式复验，避免重复有副作用的操作。
5. 用获准的代表性数据从正常入口验收，覆盖关键失败和恢复。持久化后刷新或回读权威结果。核实断言确实执行，记录环境、操作、结果、证据和缺口。需业务确认时给出交接材料，收到反馈才记录结论。

范围明确可逆时合并计划与设计。多人协作每项由一人负责到验收，先在任务记录中约定共享接口的输入、输出和失败行为，再并行接入。高风险操作先核对授权、影响范围、业务规则与恢复措施，按项目约定复核，在获准的隔离环境验证拒绝、部分失败和重试。工期不足时缩小场景，保留已承诺的完整行为。对外联系、发送或更新远端任务须有授权。

## 现有工具优先

以下路径相对技能目录，需 Python 3.9+。已有等效记录或检查时复用，证据去敏。单项短任务可沿用对话。

| 何时用 | 操作 |
| --- | --- |
| 多个独立交付项、交接或跨会话续作，且没有可复用记录 | [task_card.py](scripts/task_card.py) `new <文件> --title … --goal … --item …`，只在授权位置新建。已有任务卡用原件 |
| 有该格式的交付顺序 | 首次选项、验收或受阻后用 `next <文件>`，复核真实依赖。阻塞项用 `- [ ] **阻塞** 事项（原因）` |
| Git 工作树首次修改前、每次增量验收前 | [change_scope.py](scripts/change_scope.py) `--repo <仓库>`。按需加 `--path <范围>` 或 `--since <基线>` |
| 需结构化执行证据且项目未提供 | 首次运行就用 [run_check.py](scripts/run_check.py) `--label <检查> --cwd <执行目录> --evidence <记录.jsonl> -- <命令及参数>`。普通验证直接运行 |

证据相对路径从调用目录解析。`--cwd` 只改变被测命令的工作目录。证据末行缺换行时命令未启动，确认记录完整后修复重试。命令已运行而追加失败时核实并补记原结果，不为日志重复执行。

方法参考 [Shape Up](https://basecamp.com/shapeup/4.1-appendix-02#small-enough-to-wing-it)、[INVEST](https://xp123.com/invest-in-good-stories-and-smart-tasks/)、[DORA](https://dora.dev/capabilities/working-in-small-batches/)、[YAGNI](https://martinfowler.com/bliki/Yagni.html)、[Tracer Bullets](https://www.artima.com/articles/tracer-bullets-and-prototypes)、[Example Mapping](https://cucumber.io/blog/bdd/example-mapping-introduction/)。
