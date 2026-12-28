---
name: architecture-design
description: 软件架构取舍、模块边界与接口评审。
---

# 架构设计

- 追读写到裁决、提交、观察方与依赖。交错或局部失败时谁恢复哪些不变量？
- 基准未定分列。同负载故障下比较现状、复用、最小调整与拆分，核一致性、延迟、规模与维护点。抽取按[复用评估](../small-team-development/references/componentization.md)核语义、回退及保守 B/C > 2。给推荐、代价、反例及最小试验。
- 区分长期边界与本次验收，定模块、契约、恢复、顺序与证据。迁移核双向兼容、暂停切换条件、旧实现退出与新写后回退。已定方案只核关键假设。评审不实施。

复杂边界查[工程约束](../small-team-development/references/engineering.md)第 3 节，REST 加 7。
