---
name: architecture-design
description: 软件架构选型、模块划分、数据归属与接口评审。
---

# 架构设计

- 核裁决、读写、生效与恢复。唯一或限额验跨记录并发，另验在途扩权和非法转移，见[设计边界](../small-team-development/references/decisions.md#设计边界)。
- 同负载与故障下比较现状、复用、小改和拆分的一致性、延迟、规模与维护成本。基准未定分列。抽取按[复用评估](../small-team-development/references/componentization.md)核授权与保守 B/C > 2。给推荐、代价、反例与最小试验。
- 区分长期边界和本次验收，定契约、顺序与证据。迁移核双向兼容、暂停、旧实现退出及新写后回退。已定只核关键假设。评审不实施。

查[工程约束](../small-team-development/references/engineering.md)第 3 节，REST 加 7。
