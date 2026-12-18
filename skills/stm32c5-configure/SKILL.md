---
name: stm32c5-configure
description: 用 CubeMX2 配置 STM32C5 引脚、时钟、外设、中断与 RTOS，排查 .ioc2 生成问题。
license: MIT
---

# STM32C5 配置

核对完整型号、接线、频率和 `.ioc2` 改动。C5 默认 HAL2。按[配置操作](references/operations.md)用 `cube mx` 选工程 `$p` 和软件工程 `$s`。退出码为零且 `status=success` 才继续。报错即停，查参数路径和父项并回读状态，不保存或生成。

- **查询**　读当前状态后结束。缺参数时查设备能力、资源和父项，勿启用外设或套用其他系列参数。
- **修改**　查可选值，只改需求项及必要依赖。新工程先分配引脚再启用外设。冲突先查占用，不清空或反复启停。回读正确再保存，重载复核。
- **同步代码**　只改配置时不生成代码。需同步固件才[暂存导出与合并](../stm32c5-project/references/regenerate.md)。分列配置回读、代码生成、构建和实际信号的验证结果。

按需查阅 [GPIO/EXTI](references/gpio-exti.md)、[时钟与晶振](references/clocks.md)、[UART](references/uart.md)、[I2C/SPI](references/i2c-spi.md)、[TIM/PWM/ADC](references/tim-adc.md)、[DMA/NVIC](references/dma-irq.md)、[FreeRTOS 与 HAL 时基](references/freertos.md)。
