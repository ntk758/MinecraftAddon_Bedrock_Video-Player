// screen_events.js の単体テスト。tests/test_screen_modules.py から実行する。
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  CueRunner, EVENT_MESSAGE_LIMIT, MAX_CUES, MAX_CUE_COMMAND, REDSTONE_MODES, eventMessage, parseCue, redstoneAction, validCues,
} from "../../screen_events.js";

test("follow plays on a rising signal and pauses on a falling one", () => {
  assert.equal(redstoneAction("follow", 0, 15, "stopped"), "play");
  assert.equal(redstoneAction("follow", 0, 1, "paused"), "play");
  assert.equal(redstoneAction("follow", 0, 15, "playing"), null);
  assert.equal(redstoneAction("follow", 15, 0, "playing"), "pause");
  assert.equal(redstoneAction("follow", 15, 0, "paused"), null);
});

test("a change of strength without a change of on/off does nothing", () => {
  assert.equal(redstoneAction("follow", 15, 7, "paused"), null);
  assert.equal(redstoneAction("follow", 0, 0, "playing"), null);
  assert.equal(redstoneAction("toggle", 3, 9, "playing"), null);
});

test("toggle reacts to the rising edge only", () => {
  assert.equal(redstoneAction("toggle", 0, 15, "playing"), "pause");
  assert.equal(redstoneAction("toggle", 0, 15, "paused"), "play");
  assert.equal(redstoneAction("toggle", 15, 0, "playing"), null);
});

test("the first reading is only remembered, and off never acts", () => {
  assert.equal(redstoneAction("follow", null, 15, "stopped"), null);
  assert.equal(redstoneAction("follow", null, 0, "playing"), null);
  assert.equal(redstoneAction("off", 0, 15, "stopped"), null);
  assert.deepEqual([...REDSTONE_MODES], ["off", "follow", "toggle"]);
});

test("a screen without a video ignores the signal", () => {
  assert.equal(redstoneAction("follow", 0, 15, "idle"), null);
  assert.equal(redstoneAction("toggle", 0, 15, "idle"), null);
});

test("a cue is seconds and a command", () => {
  assert.deepEqual(parseCue("12.5 say hi there"), { at: 12.5, command: "say hi there" });
  assert.deepEqual(parseCue("  0   /setblock ~ ~1 ~ air "), { at: 0, command: "setblock ~ ~1 ~ air" });
  for (const bad of ["", "say hi", "12", "12 ", "12 /", "-1 say hi", "1e9 say hi", "x say", null, undefined]) {
    assert.equal(parseCue(bad), null, String(bad));
  }
  assert.equal(parseCue(`1 ${"a".repeat(MAX_CUE_COMMAND + 1)}`), null);
});

test("saved cues are read only when every one of them is well formed", () => {
  assert.deepEqual(validCues([[2, "b"], [1, "a"]]), [[1, "a"], [2, "b"]]);
  assert.deepEqual(validCues([]), []);
  for (const bad of [null, {}, "x", [[1]], [["1", "a"]], [[1, ""]], [[-1, "a"]], [[NaN, "a"]], [[1, 5]],
    Array.from({ length: MAX_CUES + 1 }, (_, i) => [i, "a"])]) {
    assert.equal(validCues(bad), null, JSON.stringify(bad));
  }
});

test("every cue runs once per lap, also when frames are skipped over it", () => {
  const cues = [[0, "start"], [1, "one"], [1.02, "close"], [5, "five"]];
  const runner = new CueRunner();
  runner.reset(0);
  assert.deepEqual(runner.advance(cues, 0), [[0, "start"]]);
  assert.deepEqual(runner.advance(cues, 0), []);
  assert.deepEqual(runner.advance(cues, 0.95), []);
  assert.deepEqual(runner.advance(cues, 1.5), [[1, "one"], [1.02, "close"]]);
  assert.deepEqual(runner.advance(cues, 1.5), []);
  // 最後まで行ったら、残りも動かす
  assert.deepEqual(runner.advance(cues, 6), [[5, "five"]]);
  runner.reset(0);
  assert.deepEqual(runner.advance(cues, 0.05), [[0, "start"]]);
});

test("a seek jumps over the cues in between", () => {
  const cues = [[1, "one"], [5, "five"], [8, "eight"]];
  const runner = new CueRunner();
  runner.reset(0);
  runner.advance(cues, 0.5);
  runner.reset(5);
  assert.deepEqual(runner.advance(cues, 5.05), [[5, "five"]]);
  runner.reset(6);
  assert.deepEqual(runner.advance(cues, 7), []);
  runner.reset(0.9);
  assert.deepEqual(runner.advance(cues, 1), [[1, "one"]]);
});

test("the event message is JSON with a version and stays under the limit", () => {
  assert.deepEqual(JSON.parse(eventMessage({ screen: 2, type: "play", video: "demo", at: 1.23456 })),
    { v: 1, screen: 2, type: "play", video: "demo", at: 1.235 });
  assert.deepEqual(JSON.parse(eventMessage({ screen: 1, type: "removed", video: null, at: undefined })),
    { v: 1, screen: 1, type: "removed", video: null });
  const long = eventMessage({ screen: 1, type: "subtitle", video: "demo", at: 0, text: "\"あ\"".repeat(3000) });
  assert.ok(long.length <= EVENT_MESSAGE_LIMIT);
  assert.ok(JSON.parse(long).text.startsWith("\"あ\""));
});
