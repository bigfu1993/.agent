---
name: stm32c5-build
description: 构建 STM32C5 固件，排查编译链接错误，核对预设、ELF、map 和内存占用。
license: MIT
---

# STM32C5 构建

核对工程根目录、完整型号、工具链及依赖。仅查产物或仅修源码时核对目标、引用和差异，不重新配置、编译或打包。仅在明确要求构建、交付相应产物或获准烧录且必须生成新产物时构建。禁止编译时也跳过可能触发试编译的配置。

- [CMake/Ninja/GCC](references/build.md) 按实际预设选工具、配置、构建。只查现有 ELF 或转换格式时直接看产物章节。
- [Makefile、IAR、Keil](references/other-toolchains.md) 沿用原生工具。AC6 编译目标不代表已导出 Keil 工程。主机不支持时保留配置并说明限制。
- [编译或链接失败](references/errors.md) 从首条有效错误定位，勿靠删代码或关告警掩盖根因。

凭退出码、日志和产物时间确认本次构建。报告实际配置、ELF、Flash/RAM 占用及未验项，不交付旧 ELF。[烧录](../stm32c5-flash/SKILL.md)与板测分别核对授权。
