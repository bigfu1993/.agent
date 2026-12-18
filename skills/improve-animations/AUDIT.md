# 动效审计清单

参考 [Emil Kowalski](https://emilkowal.ski/) 的设计工程方法。先查项目变量与实际调用。使用下列参考值时保留原数值和单位，注明有据例外。

## 1. 目的与频率

确认动作提供反馈、说明状态与空间关系、减少突变或用于讲解。键盘、命令面板和每天 100 次以上的操作移除动画。每天数十次优先移除或大幅减弱。偶发窗口可用常规动效，装饰留给首次引导等少见场景。

## 2. 缓动与时长

进出场默认 ease-out，屏内移动或变形用 ease-in-out，悬停或变色用 ease，匀速用 linear。排查 UI 的 ease-in、入场慢启动及工具栏相邻提示反复等待。首个提示出现后，相邻提示应跳过延迟与动画。

```css
:root {
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --ease-in-out: cubic-bezier(0.77, 0, 0.175, 1);
  --ease-drawer: cubic-bezier(0.32, 0.72, 0, 1);
}
```

按压 100–160ms，提示与小浮层 125–200ms，下拉选择 150–250ms，模态与抽屉 200–500ms。常规 UI 优先短于 300ms。核实更长时长是否服务大面积、刻意操作或讲解。

## 3. 起点与形态

从触发点展开菜单和提示（Base UI 可用 `transform-origin: var(--transform-origin)`），模态居中。检查 `scale(0)` 与缺乏空间关系的纯淡入。可从 0.9–0.97 倍、透明度 0 入场。按下立即反馈，如 `:active` 缩至 0.97（范围 0.95–0.98），过渡 `transform 160ms ease-out`。

## 4. 中断与手势

- 快速开关、叠加通知、展开收起应从当前状态改向。检查重播关键帧导致的跳变。入场可用 `@starting-style`，旧环境可由 `useEffect` 切换 `data-mounted`。
- 手势重定向衔接速度，越界时渐增阻力。检查反向误关与快滑无响应。关闭距离和速度沿允许方向取值，双向关闭才用绝对值。耗时非正或非有限时只查距离。
- 弹簧示例 `{ type: "spring", duration: 0.5, bounce: 0.2 }`。反弹限动量或轻松场景，参考 0.1–0.3。按住确认可慢，释放响应要快。

## 5. 性能

检查 `transition: all` 扩大过渡范围、逐帧布局、父级 CSS 变量导致的后代样式重算。优先在目标上直接设置 `transform` 和 `opacity`。繁忙时可对比 Motion 简写与 `animate={{ transform: "translateX(100px)" }}`、CSS 或 WAAPI。在目标设备测布局、绘制、合成和帧间隔，未经实测只能标风险。过渡模糊建议小于 20px，尤其注意 Safari。

## 6. 无障碍

`prefers-reduced-motion: reduce` 或 `useReducedMotion()` 下移除大幅位移，保留有用的静态、颜色或透明度反馈（如 0.2s ease）。仅在 `@media (hover: hover) and (pointer: fine)` 内加悬停动效（如放大至 1.05）。

## 7. 一致性与复用

检查近似参数能否复用已有变量，仪表盘是否过度弹跳。偶用列表可错开 30–80ms，不能阻塞操作。淡化重影可试 `filter: blur(2px)`，再核实成本。

## 8. 遗漏

只列少量已观察到的突变、空间关系断裂或首次体验缺少反馈。可用 `translateY(100%)` 按自身高度位移，或以 `clip-path: inset()` 揭示内容，避免硬编码位移。
