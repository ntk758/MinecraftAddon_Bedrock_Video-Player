// web/clip_edit.js (切り出し・縦横比・字幕の並びの計算) の単体テスト。tests/test_web_clip_edit.py から実行する。
import { test } from "node:test";
import assert from "node:assert/strict";
import "../../web/audio_only.js";
import "../../web/clip_edit.js";

const { ClipEdit, AudioOnly } = globalThis;
const video = (extra = {}) => ({ duration: 30, width: 1920, height: 1080, file: {}, ...extra });

test("直していない動画は、最初から長さの上限まで", () => {
  assert.deepEqual(ClipEdit.range(video()), { start: 0, length: 30 });
  assert.deepEqual(ClipEdit.range(video(), 12), { start: 0, length: 12 });
  assert.equal(ClipEdit.isTrimmed(video()), false);
  assert.equal(ClipEdit.fitOf(video()), "contain");
  assert.equal(ClipEdit.subtitleJob(video(), { start: 0, length: 12 }), null);
});

test("切り出した範囲。端を越えず、順番が逆にならず、短くなりすぎない", () => {
  const v = video();
  ClipEdit.setRange(v, 5, 12.5);
  assert.deepEqual(ClipEdit.range(v), { start: 5, length: 7.5 });
  assert.deepEqual(ClipEdit.range(v, 3), { start: 5, length: 3 });
  assert.equal(ClipEdit.isTrimmed(v), true);
  ClipEdit.setRange(v, -4, 99);
  assert.equal(ClipEdit.isTrimmed(v), false, "全部を選んだら、直していないのと同じ");
  ClipEdit.setRange(v, 29.99, 30);
  for (const [from, to, expected] of [[29.99, 30, 30 - ClipEdit.MIN_SECONDS], [20, 10, 20]]) {
    ClipEdit.setRange(v, from, to);
    const { start, length } = ClipEdit.range(v);
    assert.equal(start, expected);
    assert.ok(Math.abs(length - ClipEdit.MIN_SECONDS) < 1e-9, `${length}`);
  }
  ClipEdit.setRange(v, NaN, NaN);
  assert.equal(ClipEdit.isTrimmed(v), false);
});

test("とても短い動画でも範囲が壊れない", () => {
  const v = video({ duration: 0.1 });
  ClipEdit.setRange(v, 0.05, 0.06);
  assert.deepEqual(ClipEdit.range(v), { start: 0, length: 0.1 });
});

test("メモリの目安は、切り出した長さで数える", () => {
  const v = video();
  const s = { fps: 10, duration: 0 };
  assert.equal(AudioOnly.frameCount([v], s), 300);
  ClipEdit.setRange(v, 10, 15);
  assert.equal(AudioOnly.frameCount([v], s), 50);
  assert.equal(AudioOnly.frameCount([v], { fps: 10, duration: 2 }), 20);
});

test("縦横比から画面の大きさ。長い辺をそのままに、偶数で、欄の範囲に入れる", () => {
  assert.deepEqual(ClipEdit.sizeFor("16:9", 128), [128, 72]);
  assert.deepEqual(ClipEdit.sizeFor("9:16", 128), [72, 128]);
  assert.deepEqual(ClipEdit.sizeFor("4:3", 128), [128, 96]);
  assert.deepEqual(ClipEdit.sizeFor("1:1", 100), [100, 100]);
  assert.deepEqual(ClipEdit.sizeFor("16:9", 9), [9, 8], "短い辺も 8 より小さくしない");
  assert.equal(ClipEdit.aspectOf(128, 72), "16:9");
  assert.equal(ClipEdit.aspectOf(72, 128), "9:16");
  assert.equal(ClipEdit.aspectOf(128, 54), "");
});

test("絵の入れ方: 全体を入れる・画面いっぱいにする", () => {
  assert.deepEqual(ClipEdit.placement(1920, 1080, 64, 64, "contain"), { x: 0, y: 14, width: 64, height: 36 });
  assert.deepEqual(ClipEdit.placement(1920, 1080, 64, 64, "cover"), { x: -25, y: 0, width: 114, height: 64 });
});

test("字幕を足す・直す・消す。時刻の順に並び、動画の外に出ない", () => {
  const { cues, index } = ClipEdit.addCue([[5000, 6000, "b"]], 2, 30);
  assert.deepEqual(cues, [[2000, 4000, ""], [5000, 6000, "b"]]);
  assert.equal(index, 0);
  const changed = (i, change) => { const r = ClipEdit.changeCue(cues, i, change, 30); return r.cues[r.index]; };
  assert.deepEqual(ClipEdit.changeCue(cues, 0, { start: 7, end: 9, text: "a" }, 30), { cues: [[5000, 6000, "b"], [7000, 9000, "a"]], index: 1 });
  assert.deepEqual(changed(1, { start: 29.95 }), [29800, 30000, "b"], "終わりより後ろへ動かすと、終わりも動く");
  assert.deepEqual(changed(1, { end: 4 }), [5000, 5200, "b"]);
  assert.deepEqual(changed(1, { start: NaN, end: NaN }), [5000, 6000, "b"]);
  assert.deepEqual(ClipEdit.removeCue(cues, 0), [[5000, 6000, "b"]]);
  assert.deepEqual(ClipEdit.addCue([], 30, 30), { cues: [[29800, 30000, ""]], index: 0 });
  assert.deepEqual(cues, [[2000, 4000, ""], [5000, 6000, "b"]], "元の並びは変えない");
  assert.equal(ClipEdit.cueAt(cues, 5.5), 1);
  assert.equal(ClipEdit.cueAt(cues, 4.5), -1);
});

test("字幕の渡し方: 直していなければファイルのまま、直したら並び、切り出したら時刻をずらす印", () => {
  const subtitle = { name: "a.srt" };
  const v = video({ subtitle });
  assert.deepEqual(ClipEdit.subtitleJob(v, ClipEdit.range(v)), { file: subtitle });
  ClipEdit.setRange(v, 5, 10);
  assert.deepEqual(ClipEdit.subtitleJob(v, ClipEdit.range(v)), { file: subtitle, clip: [5000, 5000] });
  ClipEdit.setCues(v, [[6000, 7000, "x"], [8000, 9000, "  "]]);
  assert.deepEqual(ClipEdit.subtitleJob(v, ClipEdit.range(v)), { cues: [[6000, 7000, "x"]], clip: [5000, 5000] });
  // 別の字幕のファイルを選び直したら、直したものは使わない
  v.subtitle = { name: "b.srt" };
  assert.equal(ClipEdit.cuesOf(v), null);
  assert.deepEqual(ClipEdit.subtitleJob(v, ClipEdit.range(v)), { file: v.subtitle, clip: [5000, 5000] });
  // 全部消したら、字幕なし
  ClipEdit.setCues(v, []);
  assert.equal(ClipEdit.subtitleJob(v, ClipEdit.range(v)), null);
});

test("元に戻す", () => {
  const v = video({ subtitle: { name: "a.srt" } });
  ClipEdit.setRange(v, 5, 10);
  ClipEdit.setFit(v, "cover");
  ClipEdit.setCues(v, []);
  assert.equal(ClipEdit.isEdited(v), true);
  ClipEdit.reset(v);
  assert.equal(ClipEdit.isEdited(v), false);
  assert.deepEqual(ClipEdit.range(v), { start: 0, length: 30 });
  assert.equal(ClipEdit.fitOf(v), "contain");
});

test("時刻の書き方", () => {
  assert.deepEqual([0, 5.04, 65.25, 3600].map(ClipEdit.timeLabel), ["0:00.0", "0:05.0", "1:05.3", "60:00.0"]);
});

test("プレビューは、元の動画の切り出した所だけを、できあがりの 0 秒から数える", () => {
  const clip = { start: 5, length: 7.5 };
  assert.deepEqual(ClipEdit.playback(clip, 5), { time: 0, before: false, ended: false });
  assert.deepEqual(ClipEdit.playback(clip, 6.25), { time: 1.25, before: false, ended: false });
  assert.deepEqual(ClipEdit.playback(clip, 12.5), { time: 7.5, before: false, ended: true });
  assert.deepEqual(ClipEdit.playback(clip, 20), { time: 7.5, before: false, ended: true });
  assert.deepEqual(ClipEdit.playback(clip, 0), { time: 0, before: true, ended: false });
  // 切り出していない動画は、今までと同じ位置
  assert.deepEqual(ClipEdit.playback({ start: 0, length: 30 }, 12), { time: 12, before: false, ended: false });
});
