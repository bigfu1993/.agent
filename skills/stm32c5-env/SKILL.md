---
name: stm32c5-env
description: 定位或修复 STM32C5 工具路径、依赖和版本，含 cube、CubeMX2、Pack 和编译器。
license: MIT
---

# STM32C5 环境

仅限 [C5](references/c5-basics.md) 的 CubeMX2、HAL2/LL，不套用 F1 的传统 CubeMX 或 `.ioc`。

1. 核对工程改动与完整订货号。有工程时按[工具与依赖](references/tools.md)运行[只读诊断](scripts/inspect_environment.py)，再核实生效路径、版本与 Pack。优先复用，获准才按锁补缺。
2. 只修编译器路径时按[平台差异](references/platforms.md)仅改当前会话 PATH，复核路径与版本即停，不配置、不构建。只查版本不追加设备查询。验收 CubeMX2 后端用[实际型号查询](references/mx-session.md)，不能只看帮助。

报告路径、版本、Pack 状态和已验命令，区分工具、配置、构建与板测。按授权转[新建](../stm32c5-project/SKILL.md)或[构建](../stm32c5-build/SKILL.md)。
