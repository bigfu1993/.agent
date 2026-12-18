---
name: dexpilot-plugin-development
description: 新建或迁移 DexPilot 前端插件，处理 Vue、SDK、私有依赖、可视化、CI 与制品发布。
---

# DexPilot 前端设备插件

规划只交设计，局部修复保留工程，要求实施时完成授权范围内的实现与验证。按目标仓库实现独立构建与 Desktop 加载，[基线](references/baseline.md)只作版本对照。

## 先核契约

查目标仓库规范、Git 状态、README、`package.json`、锁文件、Vite、`plugin.yaml`、CI 与打包脚本。核对 Desktop/Plugin API、插件与前端包 ID、组件/Adapter ID、registry 型号、实例、状态、流 kind/subkind、帧协议、命令终态和文件权限。保留原身份。缺协议时先做空态、已授权状态页或标明模拟的测试，列出缺口，勿套用 F20 协议。

## 按任务选入口

- [架构](references/architecture.md) 确定职责、目录、数据流、权限、依赖、验收与发布边界。
- [新建](references/new-plugin.md) 先接通真实状态页，按需加控制、流与几何。[迁移 Vue](references/vue-migration.md) 复用页面，隔离宿主会话，按要求保留网页入口。
- [依赖](references/dependencies.md) 核对源码路径、实际 exports 与 Vue/ECharts/Three peer 范围。`package.json` 和锁文件固定 npm 依赖的精确版本。仅显式 `local-source` 用本地别名，CI 和生产打包拒绝本地依赖，不复制邻仓源码。按需用[切换模板](assets/local-dependencies.mjs)和[配套测试](scripts/dependency-mode.test.mjs)。
- [Plugin SDK](references/sdk-api.md) 管通信、公共契约与已公开控制。[visualization](references/visualization-api.md) 仅用公开入口做通用显示。型号协议、单位、阈值、映射和流程留在插件。后端只读，另拆包或 vendor 副本须获授权。
- [高频数据](references/device-data-processing.md) 经 Worker、transferable 和有界缓冲传递，避免深度响应式数组。
- [CI 与发布](references/ci-release.md) 核对 Runner、组件 ZIP、制品源、签名及[流水线模板](assets/gitlab-ci.example.yml)。标签仅 `x.x.x` 或 `x.x.x-test.N`，不带 v，与清单一致。普通提交/MR 仅验证和 dry-run。

## 运行与交付

- `dxp-plugin://` 沙箱 iframe 只经 SDK 访问设备。禁读 token、调用 Electron/Node/原始 IPC 或直连设备 HTTP/WS。允许同源打包资源和获授权几何 URL。
- 首个有效快照前显示等待或缺失，勿写默认值。区分命令受理、终态与真实数据。切换设备、暂停、恢复、离开或卸载时按会话归属释放资源，按实例和代次丢弃迟到事件。切换验 A→B→A，旧 A 不得回写。
- 新建时提供可执行的构建、打包与 CI 配置。仅在明确要求构建或相应产物时执行必要步骤。只交源码时查清单、权限、入口和依赖，跑可独立的测试，不构建。CI 配置不授权本机执行、Git push、npm 发布、上传制品或替换在用插件。
- [验收](references/verification.md) 列入口、身份与权限、依赖来源、开发/生产/打包命令、CI 变量和待接入项。分别报告静态检查、registry 构建、Desktop 加载、Electron 模拟、真机、远端 CI 与发布回读。分享见 [README](README.md)。
