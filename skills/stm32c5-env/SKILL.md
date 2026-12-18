---
name: stm32c5-env
description: 定位或修复 STM32C5 工具路径、依赖和版本，含 cube、CubeMX2、Pack 和编译器。
license: MIT
---

# STM32C5 环境

限 [C5](references/c5-basics.md) CubeMX2、HAL2/LL，排除 F1 和传统 `.ioc`。

1. 核对订货号和工程改动。按[工具与依赖](references/tools.md)做[只读预检](scripts/inspect_environment.py)，批查用 `--summary`。复用已有工具，核实生效路径、版本与 Pack，获准才按锁补缺。
2. 只修路径按[平台](references/platforms.md)改会话 PATH，复核程序与版本即停，不配置或构建。查版本不查设备。验 CubeMX2 后端须用[真实型号](references/mx-session.md)。

分列已验命令、工具、配置、构建与板测。按授权转[新建](../stm32c5-project/SKILL.md)或[构建](../stm32c5-build/SKILL.md)。
