---
name: pick-ui-library
description: 仅点名时按项目约束推荐 Web 交互库，选型不含安装。
disable-model-invocation: true
---

# Web 交互选库

仅在用户点名时调用。指定库的问题优先围绕该库回答。仅推荐时不安装、不接线、不更换依赖。

1. 核对需求、框架、`package.json`、兼容性与成本，优先复用已安装且合适的依赖。已有同类方案时说明差异，不擅自替换。
2. 需要选型时从下表选一个（同一行多项按顺序对应），简述理由。用户要求替代或表中无适用项时可给表外建议，注明范围，按当前资料核实。安装或接入只按明确授权执行。

| 需求 | 候选 |
| --- | --- |
| 无样式且有无障碍支持的弹窗、菜单、焦点管理 | [base-ui](https://base-ui.com) |
| 命令面板、通知、验证码输入 | [cmdk](https://cmdk.paco.me)、[Sonner](https://sonner.emilkowal.ski)、[input-otp](https://input-otp.rodz.dev) |
| 调参面板 | [Leva](https://github.com/pmndrs/leva)，备选 [dialkit](https://joshpuckett.me/dialkit) |
| 弹簧、布局、进退场或手势 | [motion](https://motion.dev)（Framer Motion）。简单悬停或淡化用 CSS |
| 数字、文字动画 | [NumberFlow](https://number-flow.barvian.me)、[torph](https://torph.lochie.me/) |
| 3D 地球、动态 OG 图、语法高亮 | [Cobe](https://cobe.vercel.app)、[Satori](https://github.com/vercel/satori)、[shiki](https://shiki.style) |
| 实时滚动图表、常规仪表盘图表 | [Liveline](https://github.com/benjitaylor/liveline)、[recharts](https://recharts.org) |
| 拖放、长列表或大表格虚拟化 | [dnd kit](https://dndkit.com)、[Virtuoso](https://virtuoso.dev) |
| 共享状态、明暗主题切换 | [zustand](https://zustand.docs.pmnd.rs)、[next-themes](https://github.com/pacocoursey/next-themes) |
| 条件类名、类型化样式变体 | [clsx](https://github.com/lukeed/clsx)、[cva](https://cva.style)，两者可组合 |
