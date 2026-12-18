# 工具发现与依赖恢复

## 只读预检

在技能目录使用 Python 3.9+，有 CMSIS 锁时需 PyYAML。例中路径和必需项按任务替换。

```bash
python3 -B scripts/inspect_environment.py --project "<工程>" --tool-root "<工具根>" --pack-root "<Pack根>" --require-tool cube
```

- 不指定工具根时查 PATH 和 CUBE_BUNDLE_PATH。指定后仅查各根、bin 及两层以内的 CubeBundle.json。Pack 默认查 CMSIS_PACK_ROOT。可重复传工具根、工具名、`--bundle Name@版本`、`--pack Vendor::Name@版本`、`--preset 名称`。仅生成器工程按需加 `--require-ioc2`。
- 以单个工程为范围，对照 ST [主机依赖与分平台锁](https://dev.st.com/stm32cube-docs/stm32cubecli/latest/en/docs/markup/STM32CubeCLI_Getting_Started/STM32CubeCLI_Project_Workflow.html)及 [CMSIS Pack 锁](https://open-cmsis-pack.github.io/cmsis-toolbox/YML-CBuild-Format/)。核对精确版本，其他约束、预设继承及工具实际版本另验。JSON 中 `errors` 非空返回 1，`missing` 是未找到的可选工具，`unknown` 待核实。Pack 核对描述、版本和至少一份声明内容，完整性另验。不运行工具。

## 找到实际程序

- PowerShell 用 `Get-Command cube -All`、`where.exe cube`，Linux/macOS 用 `type -a cube`。缺失时查用户目录下 `.local/stm32cube/bin`、ST 安装器位置、用户指定目录及 VS Code 的 `.vscode/extensions/stmicroelectronics.stm32cube-ide-core-*/resources/binaries/` 对应版本与架构。勿扫全盘。
- 用确认过的绝对路径或仅改当前会话 PATH，勿重设 HOME。按需在工程目录运行 `cube --version`、`cube --json --resolve mx`、`cube mx --version`。核对实际 `command`、`bundle` 和注入环境，目录名不能证明版本。
- 找不到 mx 先查 CubeMX2 安装和注册。GUI 从上述安装树定位，勿混用传统 CubeMX。保留 `cube mx` 注入的 Pack 和 Bundle 环境，修复后做[真实后端查询](mx-session.md)。

## 检查或恢复 Bundle 与 Pack

| 对象 | 实际核验 | 获准后按需补缺 |
| --- | --- | --- |
| 主机工具 Bundle | `cube --json bundle list` 对照工程锁和预设 | 依据 `cube bundle install --help` 的仓库与标识参数，不套用 Pack 名 |
| 固件 Pack | `cube --get-current-value cmsis_pack_root`、`cube pack list packs` 对照组件和 `cube-dcm.json`。单有 .pdsc 不足 | 按 `cube pack install --help` 指定精确版本，如工程确需且缺 FreeRTOS 2.2.0 才用 `cube pack install STMicroelectronics.freertos.2.2.0` |

C5 的 DFP、HAL 和无 OS 模板分别核对 `stm32c5xx_dfp`、`stm32c5xx_hal_drivers` 和 `stm32cubemx2_templates_no_os_stm32c5`。版本缺失查索引、网络、代理及工程约束，勿擅自升级。CubeMX2 启用组件可能下载依赖，先核授权，完成后回读 Composer 和 Pack。遵守供应商许可。

## 找到编译器及底层 exe

- `cube --list` 仅列转发命令。GCC 从 Bundle 清单筛选 `details.name == gnu-tools-for-stm32`，按工程选 `details.version`，不取首项。直接使用 `path/bin` 内的 `arm-none-eabi-` 系列 gcc、size、objdump、objcopy。仅修路径时复核会话解析和 `--version` 即停。获准后才按[构建步骤](../../stm32c5-build/references/build.md)验证。
- 仅在烧录或调试前按需用 `cube --json --resolve programmer` 或 `cube --json --resolve stlink-gdbserver`、`cube arm-none-eabi-gdb --version` 定位。升级后复核[官方文档](https://dev.st.com/stm32cube-docs/stm32cubecli/latest/en/index.html)及各子命令 `--help`。
