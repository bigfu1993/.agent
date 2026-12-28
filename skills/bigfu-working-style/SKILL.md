---
name: bigfu-working-style
description: 续接、收口、汇报检查与规则治理。
---

# 协作检查

[文档规范](references/documents.md)读 1–2，流程图加 3。

## 续接与收口

- 核最新修正、授权、版本和现场。长任务交接或压缩恢复按[恢复与迭代](references/recovery.md)。长输出先取断言、失败和定位，缺证或截断再查原段。必要复验照跑，只回传变化。
- 提交、外发、设备写入或计费中断按操作标识回读。成功不重做，未知先对账，失败安全复测，勿重放整批。
- 接口不证明页面可用，截图不证明流畅，退出码不证明断言执行。漏测列触发条件和反例。获准构建查交叉编译参数与 `NDEBUG`。

## 交回与维护

- 开发收口核架构、序号与结论。按[平台](references/platforms.md)跑 `sh scripts/check-final-report.sh <项目根> <草稿或->`，不可用手核。误报核版本、标题、围栏并复测原稿。
- [检查器](scripts/check_skills.py) 用 `python3 -B scripts/check_skills.py --root .. --tokens --summary`。[用量与触发](references/regression.md)按需查。
- 全量重编先核授权，分别改单源与共享头，比较相关依赖和无关产物。
