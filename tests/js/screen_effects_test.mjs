// screen_effects.js の単体テスト。tests/test_screen_modules.py から実行する。
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  MAX_LIGHTS, PARTICLE_KINDS, averageColor, boxCenter, colorFromHex, frontOf, glowPositions, lightPositions, particlePositions, soundPoint,
} from "../../screen_effects.js";

const COLORS = [0xff0000, 0x0000ff, 0xffffff, 0x000000];
const colorOf = (level) => (level === 9 ? null : COLORS[level] ?? null);
const box = (x0, y0, z0, x1, y1, z1) => ({ x0, y0, z0, x1, y1, z1 });

test("a white picture is full light and a black one is none", () => {
  assert.deepEqual(averageColor([2, 2, 2, 2], colorOf), { r: 255, g: 255, b: 255, light: 15 });
  assert.deepEqual(averageColor([3, 3, 3, 3], colorOf), { r: 0, g: 0, b: 0, light: 0 });
});

test("air and unknown cells are not part of the picture", () => {
  assert.deepEqual(averageColor([9, 9, 0, -1], colorOf), averageColor([0], colorOf));
  assert.equal(averageColor([9, -1], colorOf), null);
  assert.equal(averageColor([], colorOf), null);
});

test("a vivid area sets the colour more than the grey around it", () => {
  const c = averageColor([0, 3, 2, 3], colorOf);
  assert.ok(c.r > c.g + 40 && c.r > c.b + 40, JSON.stringify(c));
  assert.ok(c.light > 0 && c.light < 15);
});

test("a large board is sampled and still gives the same colour", () => {
  const board = new Int16Array(256 * 256).map((_, i) => (i % 2 ? 0 : 1));
  const c = averageColor(board, colorOf);
  assert.ok(Math.abs(c.r - c.b) < 12, JSON.stringify(c));
});

test("the ambient track is a colour and a light level per half second", () => {
  const track = "ff00003" + "fffffff";
  assert.deepEqual(colorFromHex(track, 0), { r: 255, g: 0, b: 0, light: 3 });
  assert.deepEqual(colorFromHex(track, 0.6), { r: 255, g: 255, b: 255, light: 15 });
  // 終わりを過ぎたら最後の色
  assert.deepEqual(colorFromHex(track, 99), { r: 255, g: 255, b: 255, light: 15 });
  for (const bad of ["", undefined, null, "xyz", "123456", "gggggg3"]) assert.equal(colorFromHex(bad, 0), null, String(bad));
});

test("the lights stand one block in front of the picture, for every direction", () => {
  // 0 北・1 東・2 南・3 西 は置いた人が見ていた方向。画面はその逆 (見る人) を向く
  assert.deepEqual(frontOf(0), { x: 0, z: 1 });
  assert.deepEqual(frontOf(1), { x: -1, z: 0 });
  for (const p of lightPositions(box(0, 65, 5, 31, 82, 5), 0)) assert.equal(p.z, 6);
  for (const p of lightPositions(box(0, 65, 5, 31, 82, 5), 2)) assert.equal(p.z, 4);
  for (const p of lightPositions(box(5, 65, 0, 5, 82, 31), 1)) assert.equal(p.x, 4);
  for (const p of lightPositions(box(5, 65, 0, 5, 82, 31), 3)) assert.equal(p.x, 6);
  // 立体は、見る人の側の面の前
  for (const p of lightPositions(box(0, 65, 0, 31, 82, 15), 0)) assert.equal(p.z, 16);
});

test("the lights stay inside the width and height, apart from each other and few", () => {
  for (const [w, h] of [[1, 1], [16, 9], [64, 36], [256, 144]]) {
    const b = box(0, 65, 5, w - 1, 64 + h, 5);
    const lights = lightPositions(b, 0);
    assert.ok(lights.length >= 1 && lights.length <= MAX_LIGHTS, `${w}x${h}: ${lights.length}`);
    assert.equal(new Set(lights.map((p) => `${p.x},${p.y},${p.z}`)).size, lights.length);
    for (const p of lights) {
      assert.ok(p.x >= b.x0 && p.x <= b.x1 && p.y >= b.y0 && p.y <= b.y1 && [p.x, p.y, p.z].every(Number.isInteger));
    }
  }
});

test("particles of a flat picture rise along its lower edge", () => {
  const spots = particlePositions(box(0, 65, 5, 31, 82, 5), 0, 1, () => 0.5);
  assert.ok(spots.length >= 2 && spots.length <= 8);
  for (const p of spots) {
    assert.ok(p.z > 6 && p.z < 8 && p.x >= 0 && p.x <= 32 && p.y >= 65 && p.y < 66, JSON.stringify(p));
  }
});

test("particles of a figure go around its feet", () => {
  let seed = 0;
  const random = () => (seed = (seed + 0.37) % 1);
  const b = box(0, 65, 0, 15, 96, 15);
  const all = Array.from({ length: 40 }, () => particlePositions(b, 0, 1, random)).flat();
  const outside = all.filter((p) => p.x < 0 || p.x > 16 || p.z < 0 || p.z > 16);
  assert.equal(outside.length, all.length, "立体の中には出さない");
  // 4 つの面のどれにも出る
  assert.ok(all.some((p) => p.x < 0) && all.some((p) => p.x > 16) && all.some((p) => p.z < 0) && all.some((p) => p.z > 16));
});

test("fewer particles on slow devices, but at least one", () => {
  const b = box(0, 65, 5, 255, 82, 5);
  assert.equal(particlePositions(b, 0, 1, Math.random).length, 8);
  assert.equal(particlePositions(b, 0, 0.5, Math.random).length, 4);
  assert.ok(particlePositions(box(0, 65, 5, 0, 65, 5), 0, 0.5, Math.random).length >= 1);
  assert.deepEqual([...PARTICLE_KINDS], ["none", "sparkle", "smoke", "bubble"]);
});

test("the glow lies on the floor in front of the picture", () => {
  const spots = glowPositions(box(0, 65, 5, 31, 82, 5), 0);
  assert.ok(spots.length >= 2 && spots.length <= 8);
  for (const p of spots) assert.ok(p.z > 6 && p.y >= 65 && p.y <= 66 && p.x > 0 && p.x < 32);
});

test("the centre of the picture is the middle of its box", () => {
  assert.deepEqual(boxCenter(box(0, 65, 5, 15, 73, 5)), { x: 8, y: 69.5, z: 5.5 });
});

test("the sound comes from the middle of a small screen, and from the near part of a huge one", () => {
  const small = box(0, 65, 5, 15, 73, 5);
  assert.deepEqual(soundPoint(small, { x: 8, y: 65, z: 12 }), boxCenter(small));
  // 16 ブロックより遠くの音をゲームは鳴らさないので、離れた人には、画面の向きのまま 15 ブロック先で鳴らす
  const far = soundPoint(small, { x: 8, y: 69.5, z: 45.5 });
  assert.deepEqual([far.x, far.y, Math.round(far.z * 1000) / 1000], [8, 69.5, 30.5]);
  // 幅 256 の画面の端に立つ人: 真ん中 (128 ブロック先) からだと聞こえない
  const huge = box(0, 65, 0, 255, 208, 0);
  const listener = { x: 2, y: 66, z: 6 };
  const p = soundPoint(huge, listener);
  assert.ok(Math.hypot(p.x - listener.x, p.y - listener.y, p.z - listener.z) <= 15.001);
  // 画面の真ん中の側へ寄っている
  assert.ok(p.x > listener.x && p.y > listener.y);
});
