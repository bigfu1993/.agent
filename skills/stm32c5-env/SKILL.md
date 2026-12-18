---
name: stm32c5-env
description: 定位或修复 STM32C5 工具路径、依赖和版本，含 cube、CubeMX2、Pack 和编译器。
license: MIT
---

# STM32C5 环境

仅适用 [C5](references/c5-basics.md)（Cortex-M33、HAL2/LL、CubeMX2）。不套用 F1 的传统 CubeMX、HAL1 或 `.ioc` 脚本。

1. 只读核对工作目录、已有修改、完整订货号和锁定依赖。查 `.ioc2`、`cube-dcm.json`、`*.csolution.yml`、`CMakePresets.json` 和工具链文件。
2. 按[工具与依赖](references/tools.md)定位实际程序，区分主机 Bundle 与固件 Pack。`cube --list` 只列可转发命令。优先复用已有安装，获准后按锁定版本补缺。安装、PATH 与权限见[平台差异](references/platforms.md)。
3. 只修编译器路径时，仅改当前会话 PATH，核对实际路径和版本后停止，不配置或构建。需配置 C5 时用 [CubeMX2 会话](references/mx-session.md)查询实际型号，不能只看 `--help`。

报告路径、版本、Pack 状态和已验证命令，区分工具、配置、构建与板测。按授权转[创建工程](../stm32c5-project/SKILL.md)或[构建](../stm32c5-build/SKILL.md)。
