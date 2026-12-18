# Apple 风格的 Web 视觉与无障碍

## 层级与材质

- 导航、工具栏、抽屉可悬浮在滚动内容上。侧栏等结构区材质厚，按钮更轻。避免叠加浅色半透明层。大面积或复杂背景加强模糊与阴影，检查文字对比，必要时加重字重、微增字距。彩色放在实色层。
- 模态用遮罩，层叠时逐层压暗、后移父级。非阻塞并行面板用错位和半透明区分。只在悬浮控件覆盖内容处加渐变或柔化边缘。玻璃出入场可试缩放配合模糊，先验证渲染成本。
- 检查深浅主题和不支持模糊时的可读性。以下为示例值。

```css
.toolbar {
  background: rgba(255, 255, 255, 0.6);
  backdrop-filter: blur(20px) saturate(180%);
  border-top: 1px solid rgba(255, 255, 255, 0.4);
}
@media (prefers-reduced-transparency: reduce) {
  .toolbar { background: white; backdrop-filter: none; }
}
@media (prefers-contrast: more) {
  .toolbar { background: Canvas; color: CanvasText; border-color: currentColor; }
}
```

## 动态与多感官反馈

- 用 `requestAnimationFrame` 对齐显示刷新，优先 `transform`、`opacity`。只在即将运动时短暂提示 `will-change`。检查相邻帧位移，过快时可试轻微拖影或拉伸。大物体长距离移动可先淡出、就位后淡入。
- `prefers-reduced-motion: reduce` 时去掉弹跳、滑移和视差，保留状态差异，如 200ms 透明度过渡或静态切换。避免全屏移动背景、约 0.2Hz（5s 一次）慢振荡和明暗突变。
- 按 Apple《Designing Audio-Haptic Experiences》的因果、同步和实用原则，仅为成功、错误、提交、吸附等关键事件配声或触觉。与视觉事件争取同帧，核对设备支持、用户偏好及实际延迟。

## 排版

参照 Apple《The Details of UI Typography》（WWDC 2020）。优先系统字体和光学尺寸，字号、字重、行高共同建立层级。大标题略收字距与行高，正文近零字距，小字视字体微增。按文字系统的上下延伸与密度调整行高。用 rem/em 让间距随用户字号缩放。

```css
:root { font: 100%/1.5 system-ui, sans-serif; }
.display {
  font-size: clamp(2rem, 5vw, 4rem);
  line-height: 1.05;
  letter-spacing: -0.02em;
  font-optical-sizing: auto;
}
```

## 设计评审

围绕可预测性、理解、达成目标与愉悦感，对照 Apple《Principles of Great Design》（WWDC 2026）检查以下方面。

- **目的与简洁**。先呈现常用途径，进阶选项按需展示。用具体导航名、分组、间距与对比明确当前位置、可达目标和退出方式。
- **自主与责任**。误触可撤销。对不可逆破坏操作按需确认，说明最小权限与风险，必要时提供预览、警示或取消高风险功能。
- **熟悉与灵活**。外观相似的控件保持一致行为，靠近受影响对象。兼顾触屏、桌面、字号、语言、经验和个性化需求。
- **工艺与愉悦**。区分状态、完成、警告和错误反馈，及时就地校验。检查图标、对齐、配色、旋转适配和滑动流畅度。结合目标情绪做交互原型，与真实使用者验证。
