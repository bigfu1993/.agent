---
name: small-team-development
description: 实现功能、修复、重构，含跨模块行为。
---

# 小团队开发

- 核目标、反例和权威读写。核快照或重算，回执核对象、操作和版本。按可演示结果拆分，每项一人负责至验收。并行先定契约和失败语义，未知限时验证，赶工缩范围。
- 留失败例，最小修改后验原例及相邻边界。业务确认看反馈。交接写环境、复现步骤、预期状态与次数、断言证据、跳过和未验项。

[工程约束](references/engineering.md)用 `python3 ../bigfu-working-style/scripts/check_skills.py --root .. --sections 常规`。只选当前风险，不遍历。可合读业务、场景、取舍、异步、批次、审批、迁移、历史、跨系统、模型。规模依赖加 4，增拆移动、改名归属加 5，后端加 7。正文可见才复用首行 `--seen`。

[change_scope.py](scripts/change_scope.py) 首改和交付前查全仓。[留证](references/tools.md)追加失败按调用目录核路径，查因后只补记录。
