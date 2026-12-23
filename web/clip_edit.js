// 動画ごとの編集 (切り出す範囲・絵の入れ方・字幕) の計算。画面は web/timeline.js、使うのは app.js。
// 編集は一覧の項目の v.edit に持つ: { start, end, fit, cues, cueFile }。v.edit が無ければ、今までと同じ変換になる。
// 時刻は元の動画の先頭から。字幕だけはミリ秒の並び [[始まり, 終わり, 文], ...] (subtitles.py と同じ)。
// tests/js/clip_edit_test.mjs が Node で確かめる。
"use strict";
(() => {
  const MIN_SECONDS = 0.2; // 切り出す範囲と字幕の、いちばん短い長さ
  const NEW_CUE_SECONDS = 2;
  const ASPECTS = ["16:9", "4:3", "1:1", "9:16"];
  // 幅・高さの欄の範囲 (index.html の min・max)
  const MIN_SIZE = 8;
  const MAX_SIZE = 512;

  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
  const edit = (v) => (v.edit ??= {});

  /** 変換する範囲 { start, length } (秒)。limit は「変換する長さ」の欄の上限。 */
  function range(v, limit = Infinity) {
    const start = v.edit?.start ?? 0;
    const end = v.edit?.end ?? v.duration;
    return { start, length: Math.min(end - start, limit) };
  }

  /**
   * できあがりのプレビューで、元の動画の再生位置 (seconds) が、変換した範囲 (range の戻り値) のどこか。
   * time はできあがりの時刻、before は範囲より前、ended は範囲の終わり。
   */
  function playback({ start, length }, seconds) {
    return { time: clamp(seconds - start, 0, length), before: seconds < start - 1e-3, ended: seconds >= start + length - 1e-3 };
  }

  function setRange(v, start, end) {
    const shortest = Math.min(MIN_SECONDS, v.duration);
    const from = clamp(Number.isFinite(start) ? start : 0, 0, v.duration - shortest);
    const to = clamp(Number.isFinite(end) ? end : v.duration, from + shortest, v.duration);
    const e = edit(v);
    e.start = from > 0 ? from : undefined;
    e.end = to < v.duration ? to : undefined;
  }

  const isTrimmed = (v) => v.edit?.start !== undefined || v.edit?.end !== undefined;

  /** contain = 全体を入れる (余りは黒)、cover = 画面いっぱいにする (はみ出しは切る)。 */
  const fitOf = (v) => (v.edit?.fit === "cover" ? "cover" : "contain");
  function setFit(v, fit) { edit(v).fit = fit === "cover" ? "cover" : undefined; }

  /** 絵を描く場所と大きさ (整数。描く先は width × height)。 */
  function placement(sourceWidth, sourceHeight, width, height, fit) {
    const ratios = [width / sourceWidth, height / sourceHeight];
    const scale = fit === "cover" ? Math.max(...ratios) : Math.min(...ratios);
    const w = Math.round(sourceWidth * scale);
    const h = Math.round(sourceHeight * scale);
    return { x: Math.floor((width - w) / 2), y: Math.floor((height - h) / 2), width: w, height: h };
  }

  /** 長い辺を longSide にしたときの画面の大きさ [幅, 高さ]。短い辺は偶数。 */
  function sizeFor(aspect, longSide) {
    const [w, h] = aspect.split(":").map(Number);
    const long = clamp(Math.round(longSide), MIN_SIZE, MAX_SIZE);
    if (w === h) return [long, long];
    const short = Math.max(MIN_SIZE, Math.round((long * Math.min(w, h)) / Math.max(w, h) / 2) * 2);
    return w > h ? [long, short] : [short, long];
  }

  /** 大きさに合う縦横比 (無ければ "")。 */
  function aspectOf(width, height) {
    return ASPECTS.find((aspect) => {
      const [w, h] = sizeFor(aspect, Math.max(width, height));
      return w === width && h === height;
    }) ?? "";
  }

  // --- 字幕 ---

  // 時刻の順に並べ、足した・直した字幕 (cue) が何番目になったかも返す
  const placed = (cues, cue) => ({ cues: cues.sort((a, b) => a[0] - b[0]), index: cues.indexOf(cue) });
  const ms = (seconds) => Math.round(seconds * 1000);

  /** at 秒から始まる空の字幕を足した { cues, index }。 */
  function addCue(cues, at, duration) {
    const start = clamp(at, 0, Math.max(0, duration - MIN_SECONDS));
    const cue = [ms(start), ms(Math.min(duration, start + NEW_CUE_SECONDS)), ""];
    return placed([...cues, cue], cue);
  }

  /** index 番目を直した { cues, index } (start・end は秒。数でなければ、そのまま)。 */
  function changeCue(cues, index, change, duration) {
    const [oldStart, oldEnd, oldText] = cues[index];
    const last = ms(duration);
    const shortest = ms(MIN_SECONDS);
    const start = Number.isFinite(change.start) ? clamp(ms(change.start), 0, Math.max(0, last - shortest)) : oldStart;
    const end = clamp(Number.isFinite(change.end) ? ms(change.end) : oldEnd, start + shortest, Math.max(start + shortest, last));
    const changed = [start, end, change.text ?? oldText];
    return placed(cues.map((cue, i) => (i === index ? changed : cue)), changed);
  }

  const removeCue = (cues, index) => cues.filter((_, i) => i !== index);

  /** seconds 秒に出ている字幕の番号 (無ければ -1)。 */
  const cueAt = (cues, seconds) => cues.findIndex(([start, end]) => seconds * 1000 >= start && seconds * 1000 < end);

  /** 直した字幕の並び。直していない・直した後に別の字幕のファイルを選んだときは null。 */
  function cuesOf(v) {
    const e = v.edit;
    return e?.cues && e.cueFile === (v.subtitle ?? null) ? e.cues : null;
  }

  function setCues(v, cues) { Object.assign(edit(v), { cues, cueFile: v.subtitle ?? null }); }

  /** worker に渡す字幕 { file か cues, clip? } (無ければ null)。clip は切り出した範囲 [始まり, 長さ] (ミリ秒)。 */
  function subtitleJob(v, { start, length }) {
    const cues = cuesOf(v)?.filter(([, , text]) => text.trim() !== "");
    if (cues ? cues.length === 0 : !v.subtitle) return null;
    return { ...(cues ? { cues } : { file: v.subtitle }), ...(isTrimmed(v) ? { clip: [ms(start), ms(length)] } : {}) };
  }

  const isEdited = (v) => isTrimmed(v) || fitOf(v) === "cover" || cuesOf(v) !== null;
  function reset(v) { delete v.edit; }

  /** 1:05.3 の形 (分は 60 を越えても分のまま)。 */
  function timeLabel(seconds) {
    const tenths = Math.round(seconds * 10);
    return `${Math.floor(tenths / 600)}:${String(Math.floor((tenths % 600) / 10)).padStart(2, "0")}.${tenths % 10}`;
  }

  globalThis.ClipEdit = { MIN_SECONDS, ASPECTS, range, playback, setRange, isTrimmed, fitOf, setFit, placement, sizeFor, aspectOf, addCue, changeCue,
                          removeCue, cueAt, cuesOf, setCues, subtitleJob, isEdited, reset, timeLabel };
})();
