---
name: apple-design
description: 设计、实现或评审 Apple 风格 Web 手势、抽屉、弹簧与材质。
---

# Apple 风格的 Web 交互

将 Apple《Designing Fluid Interfaces》（WWDC 2018）的直接操控原则用于 Web。原生 SwiftUI 任务走对应平台流程。只评审时不改实现、不实际申请权限。

## 1. 响应与识别

- 按下立即高亮（如 `:active` 缩至 0.97、100ms ease-out），松开才提交。保留约 10px 容错，移出可取消，移回可恢复。排查不必要的防抖、等待动画及约 300ms 点击延迟。
- 初动并行判断可能的手势，移动约 10px 再锁定方向并取消其他识别。仅支持双击的操作才等待第二击。

## 2. 跟手与越界

Pointer Events 按下时执行 `el.setPointerCapture(e.pointerId)`，记录触点与元素边缘的差值，按该偏移 1:1 跟随。用最近几次移动的位置与时间戳估算释放速度。越界后逐渐增加阻力。

```js
// overshoot 为有符号越界距离，dimension 为正的可拖动范围。
function rubberband(overshoot, dimension, constant = 0.55) {
  return (overshoot * dimension * constant) / (dimension + constant * Math.abs(overshoot));
}
```

## 3. 中断与反向

不锁输入。重新抓取时先读屏幕当前变换，再从该位置接手。用可重定向的弹簧衔接速度，X、Y 分轴处理。避免手势重触发时从关键帧起点或旧目标跳回。弹层以触发点为 `transform-origin`，进退路径对称，可逆过渡镜像缓动曲线，中间帧提示落点。

## 4. 弹簧参数

阻尼比 1 为临界阻尼，低于 1 会振荡。response 越小响应越快，实际稳定时间取决于弹簧参数。普通界面默认阻尼比 1、response 0.3–0.4s。示例建模时，移动取 1/0.4s，旋转 0.8/0.4s，动量抽屉 0.8/0.3s。Motion 的 `bounce` 和 `duration` 含义不同，不能直接照抄阻尼比。可从 `{ type: 'spring', bounce: 0, duration: 0.4 }` 起调，惯性甩动可试 `bounce: 0.2`。

## 5. 速度交接

以释放速度启动后续运动。先核对库的单位和弹簧模式。接受 px/s 时传有符号速度，要求相对速度时用 `remaining === 0 ? 0 : velocity / remaining`，其中 `remaining = target - current`。向前还剩 100px、速度 50px/s 时为 0.5/s。

## 6. Momentum projection

两档或更多档均选离**预测终点**最近的允许档位。速度符号只表示瞬时方向。取衰减率 0.998（更快停下可试 0.99）时，从 95 以 −5px/s 释放，终点为 92.505，在 0/100 两档中应选 100。

```js
// 速度用 px/s，衰减率取 0 到 1 之间的值。
function project(initialVelocity, decelerationRate = 0.998) {
  return (initialVelocity / 1000) * decelerationRate / (1 - decelerationRate);
}

const projectedEndpoint = currentPosition + project(releaseVelocity);
const target = nearestSnapPoint(projectedEndpoint);
animateSpringTo(target, { velocity: releaseVelocity });
```

## 视觉、权限与验收

需要材质、排版、多感官反馈、设计评审或无障碍细节时读[对应主题](references/visual-design.md)。仅在用户实际使用功能时说明用途并按需申请最小权限。减弱动态效果时改用静态或短淡化反馈。

在真实入口验证按下、滑出取消、拖至边界、反向重抓、快慢松手和减弱模式。检查连续帧或获准的录屏，标明时点和缺口。单帧无法确认跟手程度。
