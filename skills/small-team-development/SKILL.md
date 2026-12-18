---
name: small-team-development
description: 实现功能、修复、重构，含跨模块行为。
---

# 小团队开发

- 举例核目标和反例，从入口追到权威读写。规则未明补业务分析，选型未定补架构设计。按可演示结果拆分，每项一人负责至验收。并行先定契约与失败语义。未知限时验证，赶工缩场景。
- 留失败例，最小修改后验原例和相邻边界。交接写清环境、复现步骤、预期状态与次数、断言证据、跳过和未验项。业务确认看反馈。

[工程约束](references/engineering.md)用 `python3 ../bigfu-working-style/scripts/check_skills.py --root .. --sections 1 3 6`。业务、原型、页面、接口、组件或数据加 2，规模或依赖加 4，增拆、移动、改名或归属变化加 5，后端加 7。按标题选分支。正文可见才复用首行 `--seen`。

Git 首改用 [change_scope.py](scripts/change_scope.py) 查全仓，增量可限 `--path`。[留证](references/tools.md)追加失败按调用目录核相对路径。
