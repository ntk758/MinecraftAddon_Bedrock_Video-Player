// playback_tuning.js の単体テスト (Minecraft の API を使わないので Node だけで動く)。tests/test_screen_modules.py から実行する。
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  PlaybackClock, QUALITY_MODES, TickGovernor, lowestTier, lowestTierOf, minFrameTicks, profileFor,
} from "../../playback_tuning.js";

test("the lowest memory tier near the screen decides, and unknown tiers are ignored", () => {
  assert.equal(lowestTier([3, 1, 4]), 1);
  assert.equal(lowestTier([undefined, 2, null, NaN]), 2);
  assert.equal(lowestTier([0]), 0);
  assert.equal(lowestTier([]), null);
  assert.equal(lowestTier([undefined]), null);
});

test("only the devices of the people near the screen count, and people who left do not", () => {
  const person = (memoryTier, x) => ({ x, clientSystemInfo: { memoryTier } });
  const gone = { get x() { throw new Error("left"); } };
  const people = [person(3, 0), person(0, 100), { x: 0 }, gone];
  assert.equal(lowestTierOf(people, (p) => p.x < 64), 3);
  assert.equal(lowestTierOf([], () => true), null);
});

test("auto only slows the picture down for devices with little memory", () => {
  assert.equal(profileFor("auto", 0).maxFps, 5);
  assert.equal(profileFor("auto", 1).maxFps, 10);
  for (const tier of [2, 3, 4, null]) assert.equal(profileFor("auto", tier).maxFps, null, String(tier));
  assert.equal(profileFor("auto", 1).particleScale, 0.5);
  assert.equal(profileFor("auto", 3).particleScale, 1);
});

test("a fixed mode ignores the device, and off switches every adjustment off", () => {
  assert.equal(profileFor("low", 4).maxFps, 5);
  assert.equal(profileFor("medium", 4).maxFps, 10);
  assert.equal(profileFor("high", 0).maxFps, null);
  assert.deepEqual(profileFor("off", 0), { maxFps: null, particleScale: 1, governor: false, resync: false });
  for (const mode of ["auto", "low", "medium", "high"]) {
    assert.equal(profileFor(mode, 3).governor, true);
    assert.equal(profileFor(mode, 3).resync, true);
  }
  // 知らない値は auto と同じ (保存が壊れていても再生できる)
  assert.deepEqual(profileFor("??", 1), profileFor("auto", 1));
  assert.deepEqual([...QUALITY_MODES], ["auto", "low", "medium", "high", "off"]);
});

test("the shortest time between two drawn frames follows the cap", () => {
  assert.equal(minFrameTicks(null), 0);
  assert.equal(minFrameTicks(10), 2);
  assert.equal(minFrameTicks(5), 4);
});

/** ms ごとに 1 tick を n 回。返すのは最後の tick の時計。 */
function run(clock, start, ms, n, ticks = 0, stats = { last: 0 }) {
  let now = start;
  for (let i = 0; i < n; i++) {
    now += ms;
    ticks = clock.advance(now, ticks + 1);
  }
  stats.last = now;
  return ticks;
}

test("at 20 TPS the clock only counts ticks", () => {
  const clock = new PlaybackClock();
  clock.reset(1000, 0);
  assert.equal(run(clock, 1000, 50, 200), 200);
  assert.equal(clock.resyncs, 0);
  assert.equal(clock.driftMs, 0);
});

test("a small lag is left alone and a larger one is caught up", () => {
  const clock = new PlaybackClock();
  clock.reset(0, 0);
  // 190 ms の遅れ (1 tick だけ 240 ms)
  let ticks = clock.advance(240, 1);
  assert.equal(ticks, 1);
  assert.equal(clock.resyncs, 0);
  assert.equal(Math.round(clock.driftMs), 190);
  // もう 1 回遅れて 200 ms を超えたら、実時間 (340 ms = 6 tick) に合わせる
  ticks = clock.advance(340, 2);
  assert.equal(ticks, 6);
  assert.equal(clock.resyncs, 1);
});

test("at 10 TPS the picture keeps up with the sound", () => {
  const clock = new PlaybackClock();
  clock.reset(0, 0);
  const ticks = run(clock, 0, 100, 100); // 10 秒
  assert.ok(Math.abs(ticks * 50 - 10000) <= 200, String(ticks));
  assert.ok(clock.resyncs > 0);
});

test("pausing the game does not make the video jump", () => {
  const clock = new PlaybackClock();
  clock.reset(0, 0);
  let ticks = run(clock, 0, 50, 20);
  ticks = clock.advance(1000 + 600000, ticks + 1); // 10 分止まっていた
  assert.ok(ticks <= 26, String(ticks));
});

test("a clock that runs ahead or goes backwards is never pulled back", () => {
  const clock = new PlaybackClock();
  clock.reset(5000, 40);
  assert.equal(clock.advance(5001, 41), 41);
  assert.equal(clock.advance(4000, 42), 42); // 端末の時計が戻った
  assert.equal(clock.advance(4050, 43), 43);
  assert.equal(clock.resyncs, 0);
});

test("the governor lowers the budget while the server is slow and gives it back slowly", () => {
  const governor = new TickGovernor();
  assert.equal(governor.budgetMs(30), 30);
  let now = 0;
  for (let i = 0; i < 100; i++) governor.sample(now += 50);
  assert.equal(governor.budgetMs(30), 30);
  assert.ok(Math.abs(governor.tps - 20) < 0.01);
  for (let i = 0; i < 200; i++) governor.sample(now += 100);
  assert.ok(governor.tps < 11);
  assert.equal(governor.budgetMs(30), 8);
  for (let i = 0; i < 20; i++) governor.sample(now += 50);
  assert.ok(governor.budgetMs(30) < 30, "すぐには戻さない");
  for (let i = 0; i < 1000; i++) governor.sample(now += 50);
  assert.equal(governor.budgetMs(30), 30);
});

test("one long pause is not a slow server", () => {
  const governor = new TickGovernor();
  let now = 0;
  for (let i = 0; i < 100; i++) governor.sample(now += 50);
  governor.sample(now += 600000);
  for (let i = 0; i < 5; i++) governor.sample(now += 50);
  assert.equal(governor.budgetMs(30), 30);
});
