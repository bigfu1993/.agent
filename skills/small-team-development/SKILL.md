---
name: small-team-development
description: 软件实现、修复与重构。只读评审、咨询除外。
---

# 小团队开发

1. 入口复现或举例，用角色、前提、动作、结果及反例核现状、目标和不变量。
2. 沿调用找规则与写入方。按可演示结果拆分，单项一人负责至验收。并行先定输入、输出和失败语义。未知先定判据限时试验。赶工缩场景，保留完整行为。
3. 尽早用获准数据联调成功、拒绝、恢复与持久化回读。交接列环境、断言、跳过、证据与未验项。业务确认看反馈。

按[工程约束](references/engineering.md)选段，例 `python3 ../bigfu-working-style/scripts/check_skills.py --root .. --sections 1 3 6`。代码读 1、3、6。业务、原型、页面、接口、组件或数据结构加 2，依赖、资源或规模加 4，增拆、移动、改名或归属变化加 5，后端加 7（含 REST）。复杂分支按标题追加。

Git 首改前用 [change_scope.py](scripts/change_scope.py) 查全仓，增量可限 `--path`。交接、留证或追加失败查[交接与留证](references/tools.md)。
