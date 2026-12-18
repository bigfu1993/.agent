---
name: emil-design-eng
description: 按 Emil Kowalski 原则实现或改进 Web 组件反馈、弹层、缓动与手势。
---

# Emil Kowalski 的 Web 组件动效

仅点名且目标不明时询问具体组件。只问效果名称时查动效术语。审阅按需列出原实现、建议、依据和文件位置。实现前核对项目变量、依赖、浏览器与目标设备。

## 先决定是否需要

- 键盘触发或每天 100 次以上的操作直接反馈，去掉动画。每天数十次尽量取消或大幅减弱。偶发弹层可用常规动效，趣味表达留给少见或首次体验。
- 只为反馈、状态变化、空间关系、功能讲解或消除突变添加动效。进退保持同侧。首次悬停提示可延迟，提示已打开时扫过相邻按钮应立即切换，跳过延迟和动画。

## 按任务选参数

优先复用已有变量。需要自定义时可参考 [easing.dev](https://easing.dev/) 或 [easings.co](https://easings.co/)。

| 用途 | 参考值 |
| --- | --- |
| 进出场、即时响应 | `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)`，避免 UI 用 `ease-in` 慢启动 |
| 屏内移动、变形 | `--ease-in-out: cubic-bezier(0.77, 0, 0.175, 1)` |
| iOS 风抽屉（Ionic Framework） | `--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1)` |
| 悬停、变色或匀速循环 | 前两者用 `ease`，匀速用 `linear` |

按压 100–160ms，提示或小浮层 125–200ms，下拉选择 150–250ms，模态或抽屉 200–500ms。常规 UI 优先短于 300ms，超出时说明面积或操作原因。讲解可更长，长按等刻意动作完成后的响应要快。

## 实现与复核

按主题查[实现示例](references/patterns.md)。

- 手势、弹簧和中断查 Spring Animations、Gesture and Drag Interactions。频繁重触发时从当前状态改向。单向关闭时距离与速度都须朝关闭方向。
- 按钮、提示与弹层查 Component Building Principles。用 `scale(0.95)` 配合透明度入场，避免 `scale(0)`。触发式弹层从按钮展开，模态可居中。
- 变换、遮罩与列表查 CSS Transform Mastery、clip-path for Animation、Stagger Animations。低频成组入场可错开 30–80ms。
- 渲染、减弱动态和整体一致性查 Performance Rules、Accessibility、The Sonner Principles。明确过渡属性，优先 `transform`、`opacity`。悬停用 `@media (hover: hover) and (pointer: fine)`，减弱模式保留颜色、透明度或静态反馈。

实测时可减速至原时长的 2–5 倍，逐帧核对起点、缓动、颜色重叠及属性同步，触控优先真机。仅在录屏来源和处理方式均获授权、工具可用时核对时间点与相邻帧，仅限本地时不上传。性能结论须有测量，单帧不能判断时长或掉帧，未验项单列。
