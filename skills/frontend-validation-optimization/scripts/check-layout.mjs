/** 同一帧读取三个目标的文档坐标。避免页面滚动被当成布局跳动。 */
function measure(selectors) {
  const viewport = [innerWidth, innerHeight, devicePixelRatio];
  if (viewport.some(n => !Number.isFinite(n) || n <= 0)) throw Error("视口无效");
  const boxes = {};
  const seen = new Set();
  for (const [name, selector] of Object.entries(selectors)) {
    const matches = document.querySelectorAll(selector);
    if (matches.length !== 1) throw Error(`${name} 匹配 ${matches.length} 个元素`);
    const el = matches[0];
    if (seen.has(el)) throw Error(`${name} 与其他目标重复`);
    seen.add(el);
    const {left, top, width, height} = el.getBoundingClientRect();
    const box = {x: left + scrollX, y: top + scrollY, width, height};
    if (!Object.values(box).every(Number.isFinite) || width <= 0 || height <= 0 ||
        getComputedStyle(el).visibility !== "visible") {
      throw Error(`${name} 隐藏或尺寸无效`);
    }
    boxes[name] = box;
  }
  return {viewport, boxes};
}

/**
 * 每个视口独立检查。调用方完成操作、确认状态并等待稳定后依次采样。
 * @param {object} page Playwright Page
 * @param {{control:string,row:string,next:string}} selectors 三个唯一 CSS 选择器
 * @param {string[]} states 要求覆盖的状态名，首项为基线
 * @param {number} tolerance 项目允许的最大偏差，单位 CSS px
 */
export function layoutCheck(page, selectors, states, tolerance = 0) {
  const targets = ["control", "row", "next"];
  const valid = value => typeof value === "string" && value.trim() !== "";
  if (!targets.every(name => valid(selectors?.[name]))) throw Error("缺少 control、row 或 next 选择器");
  if (!Array.isArray(states) || states.length < 2 || !Array.from(states).every(valid) ||
      new Set(states).size !== states.length) throw Error("至少需要两个不重复的状态");
  if (!Number.isFinite(tolerance) || tolerance < 0) throw Error("容差须为非负有限数");
  const css = Object.fromEntries(targets.map(name => [name, selectors[name]]));
  const expected = [...states];
  const samples = new Map();

  return {
    /** 只读测量。截图由项目按需保存，这里只登记索引。 */
    async sample(state, screenshot) {
      if (!expected.includes(state) || samples.has(state)) throw Error(`未知或重复状态 ${state}`);
      if (screenshot !== undefined && !valid(screenshot)) throw Error("截图索引无效");
      try {
        const data = await page.evaluate(measure, css);
        samples.set(state, {...data, screenshot});
      } catch (error) {
        throw Error(`${state} 未验，${error.message}`);
      }
    },

    /** 拒绝漏测和跨视口比较。只输出偏差，抛错让项目测试失败。 */
    verify() {
      const missing = expected.filter(state => !samples.has(state));
      if (missing.length) throw Error(`未验状态 ${missing.join("、")}`);
      const baseline = samples.get(expected[0]);
      const report = {viewport: baseline.viewport, checked: samples.size, baseline: expected[0], tolerance};
      const screenshots = [...samples].filter(([, s]) => s.screenshot);
      if (screenshots.length) report.screenshots = Object.fromEntries(screenshots.map(([k, s]) => [k, s.screenshot]));
      const differences = [];
      for (const [state, sample] of samples) {
        if (sample.viewport.some((n, i) => n !== baseline.viewport[i])) {
          throw Error(`${state} 未验，视口变化 ${baseline.viewport} → ${sample.viewport}`);
        }
        for (const name of targets) {
          for (const [field, actual] of Object.entries(sample.boxes[name])) {
            const before = baseline.boxes[name][field];
            const delta = actual - before;
            if (Math.abs(delta) > tolerance) differences.push({state, name, field, before, actual, delta});
          }
        }
      }
      if (differences.length) throw Error(`布局偏差 ${JSON.stringify({...report, differences})}`);
      return report;
    },
  };
}
