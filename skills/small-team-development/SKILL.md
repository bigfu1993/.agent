---
name: small-team-development
description: 实现功能、修复、重构及开发自验，含跨模块行为。
---

# 小团队开发

- 核最新目标、反例和保留项。按可演示结果贯通真实入口、裁决、写入与回读。独立状态双向验互不改写。核快照或重算，回执核对象、操作和版本。并行先定契约和失败语义，每项一人负责至验收。工期不足先提出取舍。
- 改共享状态、权限、契约或持久数据，核各层写权限、兼容与恢复。限时验证关键假设，定通过与停止条件。只重开冲突项。
- [安全改动](references/development-safety.md)先留基线，按需求推预期。小步改，逐入口验原例、相邻边界、成功、拒绝、恢复与禁止副作用。核发现、执行、跳过和断言。报环境、步骤、预期状态及次数、实测与缺口。业务确认看反馈。
- [组件化与封装](references/componentization.md)核语义契约回退再算 B/C。B/C > 2（投入:收益优于 1:2）不越权执行。计确认复用，高风险先定范围。

[工程约束](references/engineering.md)用 `python3 ../bigfu-working-style/scripts/check_skills.py --root .. --sections 业务`。纯内部等价改动用常规。按风险可合选场景、取舍、异步、批次、审批、迁移、历史、跨系统、模型。规模依赖加 4，增拆移动、改名归属加 5，后端或 REST 加 7。正文可见才复用首行 `--seen`。

[change_scope.py](scripts/change_scope.py) 改前后查全仓。[留证](references/tools.md)追加失败按调用目录核路径，查因后只补记录。
