---
name: stm32c5-project
description: 新建、导入或接手 STM32C5 工程，管理型号、依赖和重新生成时的代码保留。
license: MIT
---

# STM32C5 工程

从 `.ioc2`、设备头、启动文件、向量表、链接脚本和构建参数确认[完整型号与封装](../stm32c5-env/references/c5-basics.md)，不凭目录名猜测。型号未明时先询问，同时继续只读检查。

- [新建](references/create.md) 默认 CubeMX2、HAL2、CMake/Ninja/GCC、裸机。仅按需添加外设或 RTOS。
- [接手或导入例程](references/existing-and-examples.md) 保留工具链、布局和 RTOS API，除非要求迁移。仅识别时报告工程事实，不改文件。
- [配置引脚与外设](../stm32c5-configure/SKILL.md) 用 `cube mx` 读写复合容器 `.ioc2`，勿当 JSON 整体重写。
- [生成或更新](references/regenerate.md) 导出到全新空目录，比较全树再合并。核实配置已保存、依赖可恢复、应用仍保留。

仅在明确要求构建验证或相应产物时按[构建步骤](../stm32c5-build/references/build.md)核验 ELF。说明未验项。建工程不授权连板或烧录。
