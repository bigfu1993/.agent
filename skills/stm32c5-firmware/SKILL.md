---
name: stm32c5-firmware
description: 用 HAL2/LL 编写 STM32C5 裸机或 RTOS 应用，移植驱动并处理 DMA、中断与同步。
license: MIT
---

# STM32C5 固件

核对完整型号、驱动版本和运行模型。按工程头文件确认 [HAL2/LL](references/hal2-ll.md) 签名、单位、状态与生命周期，移植 HAL1 不能只换头文件。

- [外设 API](references/peripheral-code.md) 按实际传输模式选用。中断/DMA 核对回调开关、向量、缓冲区寿命、重入和错误恢复。
- [驱动移植](references/porting.md) 保留原许可与协议，隔离 GPIO、总线、时间和并发适配。
- [FreeRTOS](references/freertos.md) 新建默认原生 API，已有 CMSIS-RTOS v1/v2 沿用适配层。

应用写入现有应用区或自维护源文件，新增文件纳入构建目标。修改生成器管理的初始化时同步 `.ioc2` 并[暂存导出与合并](../stm32c5-project/references/regenerate.md)，勿只依赖 `USER CODE` 标记。

验证超时、错误和后续传输。仅在明确要求构建、交付相应产物或获准烧录且必须生成新产物时[构建](../stm32c5-build/SKILL.md)。上板前核对目标、接线与授权。报告实现、错误处理、编译链接和资源占用、烧录与板测，标明未验项。
