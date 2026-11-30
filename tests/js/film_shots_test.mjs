// film_shots.js の単体テスト (Minecraft の API を使わないので Node だけで動く)。tests/test_film.py から `node --test` で実行する。
import { test } from "node:test";
import assert from "node:assert/strict";
import { FILM_DEFAULT_SECONDS, filmDuration, filmPose } from "../../film_shots.js";

const BOX = { center: { x: 10, y: 5, z: -3 }, size: { x: 16, y: 9, z: 1 }, front: { x: 0, y: 0, z: 1 } };
const FIT = (16 / (2 * Math.tan((35 * Math.PI) / 180))) * 1.2;
const TOTAL = 20;

const sub = (a, b) => ({ x: a.x - b.x, y: a.y - b.y, z: a.z - b.z });
const dot = (a, b) => a.x * b.x + a.y * b.y + a.z * b.z;
const len = (a) => Math.sqrt(dot(a, a));

test("duration: default, speed, seconds and bad words", () => {
  assert.equal(FILM_DEFAULT_SECONDS, 20);
  assert.equal(filmDuration([]), 20);
  assert.equal(filmDuration(["2"]), 10);
  assert.equal(filmDuration(["0.5", "30"]), 30);
  assert.equal(filmDuration(["abc"]), 20);
  assert.equal(filmDuration(["10"]), 5);
  assert.equal(filmDuration(["1", "9999"]), 300);
});

test("starts in front and looks at the centre", () => {
  const pose = filmPose(BOX, 0, TOTAL);
  assert.ok(dot(sub(pose.location, BOX.center), BOX.front) > 0);
  assert.deepEqual(pose.facingLocation, BOX.center);
});

test("goes behind in the middle of the orbit, unless the orbit is off", () => {
  const t = TOTAL * (0.15 + 0.225);
  assert.ok(dot(sub(filmPose(BOX, t, TOTAL).location, BOX.center), BOX.front) < 0);
  assert.ok(dot(sub(filmPose(BOX, t, TOTAL, { orbit: false }).location, BOX.center), BOX.front) > 0);
});

test("fits the box, then comes close to the upper quarter", () => {
  const start = len(sub(filmPose(BOX, 0, TOTAL).location, BOX.center));
  assert.ok(start <= FIT * 1.001 && start >= FIT * 0.85, `${start} vs ${FIT}`);
  const close = filmPose(BOX, TOTAL * 0.8 - 1e-6, TOTAL);
  const aim = close.facingLocation;
  assert.ok(Math.abs(aim.y - (BOX.center.y + BOX.size.y / 4)) < 0.5, `aim ${aim.y}`);
  const distance = len(sub(close.location, aim));
  assert.ok(Math.abs(distance - FIT * 0.45) < FIT * 0.05, `${distance} vs ${FIT * 0.45}`);
});

test("moves smoothly (no jumps at the joins)", () => {
  let last = filmPose(BOX, 0, TOTAL).location;
  for (let t = 0.05; t < TOTAL; t += 0.05) {
    const now = filmPose(BOX, t, TOTAL).location;
    assert.ok(len(sub(now, last)) < FIT * 0.2, `jump at ${t}`);
    last = now;
  }
});

test("ends after the total time", () => {
  assert.equal(filmPose(BOX, TOTAL, TOTAL), null);
});
