import {test} from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import {layoutCheck} from "../scripts/check-layout.mjs";

const selectors = {control: "#value", row: ".row", next: ".next"};
const states = ["默认", "聚焦"];

/** 用最小 DOM 运行传给 page.evaluate 的原函数，独立测试序列化与边界。 */
function setup(tolerance) {
  const rects = Object.fromEntries(Object.values(selectors).map((css, i) => [
    css, [{getBoundingClientRect() { return this.rect; }, rect: {left: 0, top: i * 20, width: 200, height: 20}}],
  ]));
  const env = {
    innerWidth: 390, innerHeight: 844, devicePixelRatio: 2, scrollX: 0, scrollY: 0,
    getComputedStyle: () => ({visibility: "visible"}),
    document: {querySelectorAll: css => rects[css]},
  };
  const page = {evaluate: (fn, css) => vm.runInNewContext(`(${fn})(css)`, {...env, css})};
  return {env, rects, ...layoutCheck(page, selectors, states, tolerance)};
}

test("扣除整页滚动，容差边界通过，附截图索引", async () => {
  const c = setup(0.5);
  await c.sample("默认");
  c.env.scrollY = 100;
  for (const [el] of Object.values(c.rects)) el.rect.top -= 100;
  c.rects[".row"][0].rect.height += 0.5;
  await c.sample("聚焦", "focus.png");
  const result = c.verify();
  assert.equal(result.checked, 2);
  assert.equal(result.screenshots["聚焦"], "focus.png");
  assert.equal(result.viewport[0], 390);
});

test("报告控件、行和邻项偏差，保留方向", async () => {
  const c = setup(0.25);
  await c.sample("默认");
  c.rects["#value"][0].rect.width -= 2;
  c.rects[".row"][0].rect.height += 1;
  c.rects[".next"][0].rect.top += 1;
  await c.sample("聚焦");
  assert.throws(c.verify, error => {
    const d = JSON.parse(error.message.slice("布局偏差 ".length)).differences;
    assert.deepEqual(d.map(x => [x.state, x.name, x.field, x.delta]), [
      ["聚焦", "control", "width", -2], ["聚焦", "row", "height", 1], ["聚焦", "next", "y", 1],
    ]);
    return true;
  });
});

test("拒绝漏测、重复和未知状态", async () => {
  const c = setup();
  await c.sample("默认");
  assert.throws(c.verify, /未验状态 聚焦/);
  await assert.rejects(c.sample("默认"), /重复/);
  await assert.rejects(c.sample("启用"), /未知/);
});

test("缺失、歧义、重叠目标和无效几何均不能计入已测", async () => {
  const c = setup();
  const el = c.rects["#value"][0];
  for (const nodes of [[], [el, el], c.rects[".next"]]) {
    c.rects["#value"] = nodes;
    await assert.rejects(c.sample("默认"), /匹配|重复/);
  }
  c.rects["#value"] = [el];
  for (const width of [0, -1, Infinity, NaN]) {
    el.rect.width = width;
    await assert.rejects(c.sample("默认"), /无效/);
  }
  el.rect.width = 20;
  c.env.getComputedStyle = () => ({visibility: "hidden"});
  await assert.rejects(c.sample("默认"), /隐藏/);
  assert.throws(c.verify, /未验状态 默认、聚焦/);
});

test("缺视口、不同视口及 DPR 不可混比", async () => {
  for (const key of ["innerWidth", "innerHeight", "devicePixelRatio"]) {
    const c = setup();
    await c.sample("默认");
    c.env[key] = 0;
    await assert.rejects(c.sample("聚焦"), /视口无效/);
    c.env[key] = 1;
    await c.sample("聚焦");
    assert.throws(c.verify, /视口变化/);
  }
});

test("拒绝无效选择器参数、容差和状态表", () => {
  for (const tolerance of [-1, NaN, Infinity, "1"]) assert.throws(() => setup(tolerance), /容差/);
  for (const list of [[], ["一"], ["一", "一"], ["一", " "], ["一", 1]]) {
    assert.throws(() => layoutCheck({}, selectors, list), /状态/);
  }
  assert.throws(() => layoutCheck({}, {}, states), /选择器/);
});
