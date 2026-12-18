---
name: stm32c5-debug
description: 用 ST-Link、GDB 或日志诊断 STM32C5 启动、HardFault、中断、DMA 和任务异常。
license: MIT
---

# STM32C5 调试

核对完整型号、运行固件对应的带符号 ELF、源码与构建配置。缺项先查现有证据，必要时询问，不套用示例参数。

- **离线**　从日志、向量、反汇编、链接和源码定位，不启动服务或连板。
- **板端**　分别核实连接、暂停、复位和下载授权。有硬件且需现场证据时才开 [GDB 会话](references/gdb.md)。先保留 PC/LR/SP、异常状态和调用栈，勿提前复位或下载。
- **定位**　按症状查[启动、HSE 与 HardFault](references/startup-faults.md)、[中断、DMA 与外设](references/peripherals.md)或[任务、栈与堆](references/freertos.md)。

按事实逐项验证假设。修配置同步 `.ioc2`。仅在明确要求构建、交付相应产物或获准烧录且必须生成新固件时构建 ELF。获准写入后才下载。用对应版本复现原条件，报告根因证据、改动和验证缺口。旧固件或离线检查不能证明板端修复。
