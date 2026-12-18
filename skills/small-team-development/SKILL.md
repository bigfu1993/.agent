---
name: small-team-development
description: 实现功能、修复、重构，含跨模块行为。
---

# 小团队开发

1. 举例或复现，核角色、前提、动作、结果与反例。沿调用找规则和写入方。按可演示结果拆分，一人负责一项至验收。并行先定契约与失败语义，未知限时验证，赶工缩场景。
2. 保留失败用例，最小修改后复测原例与相邻边界。尽早用获准数据联调成功、拒绝、恢复与回读。交接列环境、断言、跳过、证据和未验项，业务确认看反馈。

[工程约束](references/engineering.md)用 `python3 ../bigfu-working-style/scripts/check_skills.py --root .. --sections 1 3 6`。业务、原型、页面、接口、组件或数据加 2，规模或依赖加 4，增拆、移动、改名或归属变化加 5，后端加 7。复杂分支按标题追加。多次选段加 `--seen` 并沿用首行，正文丢失时重读。

Git 首改前用 [change_scope.py](scripts/change_scope.py) 查全仓，增量可限 `--path`。[交接与留证](references/tools.md)按需查。
