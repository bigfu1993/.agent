---
name: bigfu-working-style
description: 续接、收口、汇报检查与规则治理。
---

# 协作检查

[文档规范](references/documents.md)读 1–2，流程图加 3。

## 续接与收口

- 核最新修正、授权、版本与现场。压缩后按[恢复与迭代](references/recovery.md)处理增量，列证据缺口和下一步。
- 提交、外发、设备写入或计费中断，按操作标识回读。成功不重做，未知先对账，失败安全复测，勿重放整批。
- 按真实结果验收。接口不证明页面可用，截图不证明流畅，退出码不证明断言执行。复盘漏测列条件和反例。获准构建时查交叉编译参数与 `NDEBUG`。
- 仅收口、工作区干净、信息可恢复且上下文很长时建议受支持的 `/compact`。

## 交回与维护

- 复核序号指代与阶段结论，跑 `sh scripts/check-final-report.sh <项目根> <草稿或->`，不可用手核。正文编号不切段，误报核版本、标题与围栏，原稿复测。
- [检查器](scripts/check_skills.py) 用 `python3 -B scripts/check_skills.py --root .. --tokens --summary`。计量与触发见[回归说明](references/regression.md)。
- 排查全量重编先核授权，分别改单源与共享头，比较相关依赖和无关产物。
