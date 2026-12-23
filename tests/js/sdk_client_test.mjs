// SDK (packages/minecraft-video-engine) の VideoClient の単体テスト。tests/test_sdk.py から実行する。
import { test } from "node:test";
import assert from "node:assert/strict";
import { EVENT_TYPES, VideoClient, eventMessage } from "../../packages/minecraft-video-engine/index.js";

function fakeSystem() {
  const sent = [];
  let handler = null;
  let filter = null;
  return {
    sent,
    get filter() { return filter; },
    get listening() { return handler !== null; },
    receive(id, message) { handler?.({ id, message }); },
    sendScriptEvent: (id, message) => sent.push([id, message]),
    afterEvents: { scriptEventReceive: {
      subscribe(callback, options) { handler = callback; filter = options; return callback; },
      unsubscribe(callback) { if (callback === handler) handler = null; },
    } },
  };
}

test("スクリーンの操作は、アドオンの受け付ける文にして送る", () => {
  const system = fakeSystem();
  const video = new VideoClient(system, { namespace: "movie" });
  const screen = video.screen(3);
  screen.play();
  screen.seek(12.5);
  screen.volume(0.4);
  screen.select("intro");
  screen.loop(true);
  screen.setPlaylist(["a", "b"]);
  screen.addCue(8, "say hi");
  screen.redstone("toggle");
  video.allScreens().stop();
  assert.deepEqual(system.sent.map(([id, message]) => (assert.equal(id, "movie:screen"), message)), [
    "3 play", "3 seek 12.5", "3 volume 40", "3 select intro", "3 loop on",
    "3 list clear", "3 list add a", "3 list add b", "3 cue 8 say hi", "3 redstone toggle", "all stop",
  ]);
});

test("コマンドで置いた画面 (MMD の踊りも) の操作", () => {
  const system = fakeSystem();
  const video = new VideoClient(system);
  video.main.play("dance");
  video.main.start();
  video.main.pause();
  video.main.seek(3);
  video.main.volume(1);
  assert.deepEqual(system.sent, [["badapple:play", "dance"], ["badapple:start", ""], ["badapple:pause", ""],
                                 ["badapple:seek", "3"], ["badapple:volume", "100"]]);
});

test("おかしな値は送る前に断る", () => {
  const system = fakeSystem();
  const video = new VideoClient(system);
  for (const target of [0, -1, 1.5, "near", "1 stop", null, undefined]) assert.throws(() => video.screen(target), RangeError);
  for (const seconds of [-1, NaN, Infinity, "5"]) assert.throws(() => video.screen(1).seek(seconds), RangeError);
  for (const level of [-0.1, 1.1, NaN]) assert.throws(() => video.screen(1).volume(level), RangeError);
  for (const id of ["", "a b", "a\nb", 5]) assert.throws(() => video.screen(1).select(id), TypeError);
  assert.throws(() => video.screen(1).addCue(1, ""), TypeError);
  assert.throws(() => video.screen(1).redstone("maybe"), RangeError);
  for (const namespace of ["", "Movie", "minecraft", "a:b"]) assert.throws(() => new VideoClient(system, { namespace }), TypeError);
  assert.equal(system.sent.length, 0);
});

test("アドオンからの知らせを、種類ごとに受け取る", () => {
  const system = fakeSystem();
  const video = new VideoClient(system, { namespace: "movie" });
  assert.equal(system.listening, false, "聞く人がいない間は登録しない");
  const seen = [];
  const stop = video.on("ended", (event) => seen.push(["ended", event.screen, event.video, event.at]));
  video.on("*", (event) => seen.push(["*", event.type]));
  assert.deepEqual(system.filter, { namespaces: ["movie"] });
  system.receive("movie:event", eventMessage({ type: "ended", screen: 3, video: "intro", at: 12.3456 }));
  system.receive("movie:event", eventMessage({ type: "play", screen: 3, video: "intro", at: 0 }));
  system.receive("movie:screen", "3 play");
  assert.deepEqual(seen, [["ended", 3, "intro", 12.346], ["*", "ended"], ["*", "play"]]);
  stop();
  system.receive("movie:event", eventMessage({ type: "ended", screen: 3, video: "intro", at: 1 }));
  assert.deepEqual(seen.slice(3), [["*", "ended"]]);
  assert.throws(() => video.on("finished", () => {}), RangeError);
  assert.ok(EVENT_TYPES.includes("subtitle"));
});

test("壊れた知らせと、聞く側の失敗で止まらない", () => {
  const system = fakeSystem();
  const errors = [];
  const video = new VideoClient(system, { onError: (e) => errors.push(String(e)) });
  const seen = [];
  video.on("play", () => { throw new Error("bad listener"); });
  video.on("play", (event) => seen.push(event.screen));
  for (const message of ["", "not json", "null", "[]", '{"v":1}', '{"v":2,"type":"play","screen":1}']) system.receive("badapple:event", message);
  assert.deepEqual([seen, errors], [[], []]);
  system.receive("badapple:event", '{"v":1,"type":"play","screen":1}');
  assert.deepEqual(seen, [1]);
  assert.match(errors[0], /bad listener/);
});

test("close で聞くのをやめる", () => {
  const system = fakeSystem();
  const video = new VideoClient(system);
  video.on("play", () => {});
  video.close();
  assert.equal(system.listening, false);
  assert.throws(() => video.screen(1).play(), /closed/);
});
