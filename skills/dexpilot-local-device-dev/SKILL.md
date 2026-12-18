---
name: dexpilot-local-device-dev
description: DexPilot 本地联调，预检或装配插件、Adapter 和设备 SDK，管理 Desktop 与 Host 启停。
---

# DexPilot 本地设备联调

仅需说明或预检时保持只读。构建、打包、安装、激活、启动、连接设备和采集分别按已有授权执行。仅在明确要求构建或相应产物时才生成。仅启动时复用匹配实例或兼容产物，缺失则报告阻塞。组合命令含越权步骤且无法拆开时跳过。

## 按需执行

1. [预检](references/preflight.md) 按实际仓库规范、Git 状态、脚本、清单和[版本基线](references/baseline.md)核对 OS/架构、目录、组件来源、进程与端口。逐项确认选择器、registry 型号及大小写、插件 ID、Adapter 名、实例 ID 与 SN。区分前端 `@dexpilot/plugin-sdk`、Go `adaptersdk` 和设备运行 SDK。
2. [Host](references/backend.md) 查 `docs/BUILD.md`、实际二进制 `--help` 及 Adapter。外接时先检查已有 Host 健康状态，托管时由 Desktop 拉起，勿重复启动。
3. [本地装配](references/components.md) 前端与 geometry 可用开发链接。`pnpm dev:plugins --plugin <selector>` 只准备已登记的前端与几何，勿覆盖完整方案。原生 Adapter/设备 SDK 拒绝 `link:`，使用不可变 `file:` 归档。Adapter 用 `.dxc` 或 `component-zip`，设备 SDK Manager 用 `component-zip`。省略外置 SDK 须有内嵌或免 SDK 依据，不能绕过 `runtime.sdk_required`。
4. [方案预检](scripts/verify-local-solution.mjs) 的 dry-run 会执行目标 Desktop 的 JS 和依赖。仅在可信仓运行，否则只静态核对并标明未验。校验通过且安装与新增权限均已获准，才用安装器写入指定开发库。
5. [启动 Desktop](references/desktop.md) 绑定同一插件库与隔离 userData，核对 Host 状态和录制目录。托管继承 Desktop 用户权限，核实设备、相机权限及供应商支持，不提权或绕过安全检查。
6. [验证与退出](references/verify-recover.md) 分列安装、激活、SDK 准备与原生组件准入、Host 注册、窗口会话、设备挂载和真实数据。记录身份、版本、平台、路径、命令、PID、端口和恢复、停启方法。HTTP 200、目录、active.json 或模拟帧不能证明真机可用。

## 保护现有环境

- 只动指定型号与目录，保留用户改动、标定和其他会话。不执行 reset/clean/stash 或全局 kill。后端源码、原配置、账号、鉴权与 License 不动。配置差异用独立副本，保留未知字段。
- 托管候选与准入由 Desktop 生成。勿改 active.json、复制文件进 modules 或覆盖 admission/current 绕过校验。
- 未签名方案仅限明确的开发进程，不放宽安装版信任。本地操作不授权 Git push、发布或替换正式版。
