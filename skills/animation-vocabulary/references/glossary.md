# Web 动效术语表

## 出入场

- **Fade in / Fade out** — 透明度渐显或渐隐。
- **Slide in** — 从画面外滑入。
- **Scale in** — 由小放大至原尺寸。
- **Pop in** — 入场略过冲再停稳。
- **Reveal** — 逐步揭开，常用裁切或遮罩。
- **Enter / Exit** — 元素加入或离开画面的过渡。

## 时序

- **Keyframes** — 定义关键时点与属性值，如 0%、50%、100%。
- **Interpolation / Tween** — 在给定值之间计算中间帧。
- **Stagger** — 多个元素间隔一小段时间依次启动。
- **Orchestration** — 多段动作按统一节奏编排。
- **Delay** — 启动前等待时间。
- **Duration** — 从开始到结束的时长。
- **Fill mode** — 动画前后是否保留首帧或末帧样式，如 forwards。
- **Stepped animation** — 按离散步进跳变。

## 变换与锚点

- **Translate** — 沿轴平移。
- **Scale** — 放大或缩小。
- **Rotate** — 绕锚点旋转。
- **Skew** — 沿轴倾斜错切。
- **3D tilt / Flip** — 绕 X/Y 轴倾斜或翻转。
- **Perspective** — 透视距离，越小纵深感越强。
- **Transform origin** — 缩放或旋转的锚点。
- **Origin-aware animation** — 以触发物为起点，如弹层从按钮展开。

## 状态衔接

- **Crossfade** — 原位置一方淡出、另一方淡入。
- **Continuity transition** — 通过连续变化保持前后关系可辨。
- **Morph** — 轮廓或形状连续变成另一种。
- **Shared element transition** — 同一视觉对象跨视图衔接，如缩略图展开成卡片。
- **Layout animation** — 布局变化时位置或尺寸平滑过渡。
- **Accordion / Collapse** — 折叠区展开或收起。
- **Direction-aware transition** — 前进和返回使用相反方向。

## 滚动与页面

- **Scroll reveal** — 进入可视区域时显现。
- **Scroll-driven animation** — 进度跟随滚动位置。
- **Parallax** — 前后层滚动速率不同。
- **Page transition** — 页面或路由切换过渡。
- **View transition** — 浏览器在视图状态间做过渡，可衔接共享元素。

## 交互反馈

- **Hover effect** — 指针悬停时变化。
- **Press / Tap feedback** — 按下或轻触时即时反馈，如轻微缩小。
- **Hold to confirm** — 持续按住，进度填满后确认。
- **Drag** — 抓取并移动元素。
- **Drag to reorder** — 拖动调整顺序，其余项让位。
- **Swipe to dismiss** — 滑动移出以关闭。
- **Rubber-banding** — 越界时阻力渐增，松手回弹。
- **Shake / Wiggle** — 短促左右晃动，常表示拒绝或错误。
- **Ripple** — 从接触点扩散的波纹。

## 缓动

- **Easing** — 描述随时间变化的进度曲线。
- **Ease-out** — 先快后慢。
- **Ease-in** — 先慢后快。
- **Ease-in-out** — 慢、快、慢。
- **Linear** — 匀速。
- **Cubic-bezier** — 由控制点定义的三次贝塞尔曲线。
- **Asymmetric easing** — 加减速节奏不对称。

## 弹簧与惯性

- **Spring** — 质量、刚度与阻尼驱动的运动。
- **Stiffness / Tension** — 恢复力强度，其他条件相同越大越快。
- **Damping** — 抑制振荡，阻尼低通常更易反弹。
- **Mass** — 惯性大小，相同作用力下质量越大加速度越小。
- **Bounce** — 越过目标后回弹停稳。
- **Perceptual duration** — 用户感到已完成的时间，细微运动可能仍持续。
- **Momentum** — 松手或改向后保留运动趋势。
- **Velocity** — 含方向的变化速率。
- **Interruptible animation** — 中途可被接管并平滑改向。

## 循环与环境

- **Marquee** — 内容持续循环滚动。
- **Loop** — 重复指定次数或无限次。
- **Alternate (yoyo)** — 每轮反向播放。
- **Orbit** — 绕另一个对象运行。
- **Pulse** — 重复轻微缩放或改变透明度。
- **Float** — 持续轻微上下漂移。
- **Idle animation** — 等待交互时的细微动作。

## 视觉效果

- **Blur** — 模糊边缘或平滑状态交叠。
- **Clip-path** — 按路径形状裁切显示区域。
- **Mask** — 按透明度或亮度遮罩，可有渐变软边。
- **Before / after slider** — 拖动分界线对比两张叠图。
- **Line drawing** — SVG 路径像被逐段画出。
- **Text morph** — 文字变化时字符逐个变形或替换。
- **Skeleton / Shimmer** — 加载占位骨架及其扫光效果。
- **Number ticker** — 数字滚动或递增至目标值。
- **Tabular numbers** — 等宽数字，防止计数宽度跳变，本身是排版特征。
- **Typewriter** — 像打字一样逐字出现。

## 性能

- **Frame rate (FPS)** — 每秒呈现帧数，常见目标 60 或 120fps，取决于设备。
- **Jank** — 可见卡顿或节奏不均。
- **Dropped frame** — 未赶上显示时限的帧。
- **Compositing** — 合成多个图层，部分变化可跳过布局与重绘。
- **will-change** — CSS 提前优化提示，不保证独立图层。
- **Layout thrashing** — 交错读写布局引发反复同步布局。

## 设计原则

- **Purposeful animation** — 为定位、反馈或关系表达服务。
- **Anticipation** — 主动作前的小幅预备动作。
- **Follow-through** — 主体停止后局部继续运动并收稳。
- **Squash & stretch** — 挤压和拉伸形状以表明重量和弹性。
- **Perceived performance** — 用户感知到的快慢。
- **Frequency of use** — 使用越频繁，动作越应克制。
- **Spatial consistency** — 跨状态保留可辨的空间关系。
- **Hardware acceleration** — 利用硬件加速渲染，如合成可用的 transform 或 opacity。
- **Reduced motion** — 按 prefers-reduced-motion 减少或移除运动，保留反馈。
