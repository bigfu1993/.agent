---
name: architecture-design
description: 软件架构选型、模块划分、数据归属与接口评审。
---

# 架构设计

- 核裁决、读写、生效、恢复。验唯一或限额跨记录并发、在途扩权和非法转移，见[设计边界](../small-team-development/references/decisions.md#设计边界)。
- 定预算，同负载与故障比较现状、复用、小改和拆分的一致性、延迟、规模与维护成本。缺基准单列。抽取按[复用评估](../small-team-development/references/componentization.md)核授权与保守 B/C > 2。给推荐、代价、反例与最小试验。
- 分列长期边界、本次验收、契约、顺序与证据。迁移核双向兼容、暂停、旧实现退出及新写后回退。已定只核关键假设。评审不实施。

查[工程约束](../small-team-development/references/engineering.md)3，性能加 4，REST 加 7。
