---
name: small-team-development
description: 功能实现、修复、重构、自验及代码复用与封装评估。
---

# 小团队开发

- 明确要开发就先核目标、正反例与保留项，追入口、裁决、写入与回读。规则冲突只暂停相关改动。独立状态双向验互不改写。核快照或重算、回执对象、操作和版本。并行先定契约、失败语义及各项负责人。工期紧先提取舍。
- 按第 3 节选读“设计边界”。共享状态、权限、契约及持久化核写权、兼容与恢复。限时验假设，定通过与停止条件。
- [安全改动](references/development-safety.md)先定基线和预期，小步改。逐入口验原例、边界、成功、拒绝、恢复和禁止副作用。核发现、执行、跳过及断言，报结果与缺口。业务确认看反馈。
- [复用与封装](references/componentization.md)核契约差异与收益，纯评估不改。替换先对照，定回退条件再切换。核旧依赖、架构、净增与维护点。

[工程约束](references/engineering.md)用 `python3 ../bigfu-working-style/scripts/check_skills.py --root .. --sections 业务`。内部等价用常规。可合选场景、取舍、异步、批次、审批、迁移、历史、跨系统、模型。规模依赖加 4，增拆移动、改名归属加 5，后端或 REST 加 7。正文可见才复用 `--seen`。

[change_scope.py](scripts/change_scope.py) 改前后查全仓。[审计与留证](references/tools.md)。
