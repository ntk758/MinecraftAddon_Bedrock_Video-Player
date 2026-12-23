// 「音声だけ」の項目 (音声ファイルと、「動画は音声だけ入れる」をオンにした動画) の決まり。
// 音声だけの項目は、タイトルカードの止まった絵が音声の長さだけ続く STILL_FPS のスクリーンの動画にして、今の変換
// (convert.py)・組み立て (pack_builder.py)・再生 (main.js の /<接頭辞>:play など) にそのまま渡す。
// 画面 (app.js) と worker (worker.js が importScripts で読む) の両方が使う。tests/test_web_audio_only.py が Node で確かめる。
"use strict";
(() => {
  // 止まった絵なので 1 秒に 1 コマで足りる (ゲームでの再生の長さは コマ数 / fps。main.js の frameToSeconds)
  const STILL_FPS = 1;
  const AUDIO_EXTENSIONS = /\.(mp3|wav|ogg|oga|opus|m4a|aac|flac|weba)$/i;

  /** 音声のファイルか (MIME の型が audio/ か、拡張子が音声のもの)。 */
  function isAudio(file) {
    return /^audio\//.test(file.type || "") || AUDIO_EXTENSIONS.test(file.name || "");
  }

  /** 一覧の項目を音声だけで作るか。音声ファイルはいつも。動画はスイッチ (s.audioOnly) がオンのときだけ。 */
  function isAudioOnlyItem(v, s) {
    if (v.audio) return true;
    return Boolean(s.audioOnly) && !v.vox && !v.image && !v.mmd;
  }

  /**
   * 音声の長さ (秒) を最後まで覆うコマ数。ゲームの再生は最後のコマを出したところで終わって音も止める (main.js の
   * stopPlayback) ので、N コマの再生は (N - 1) / STILL_FPS 秒。切り上げたコマ数に 1 コマ足す。
   */
  function stillFrameCount(seconds) {
    return Math.max(0, Math.ceil((Number(seconds) || 0) * STILL_FPS - 1e-9)) + 1;
  }

  /** メモリの目安に使う、取り出すコマの数。音声だけの項目は STILL_FPS で数える (.vox・MMD・画像は数えない)。 */
  function frameCount(items, s) {
    const limit = s.duration > 0 ? s.duration : Infinity;
    let frames = 0;
    for (const v of items) {
      if (v.vox || v.image || !Number.isFinite(v.duration)) continue;
      const seconds = v.edit ? ClipEdit.range(v, limit).length : Math.min(v.duration, limit); // 切り出した動画 (web/clip_edit.js)
      frames += isAudioOnlyItem(v, s) ? stillFrameCount(seconds) : seconds * s.fps;
    }
    return frames;
  }

  /** ジョブを変換するときの設定。音声だけのジョブ (job.still) は、立体・だまし絵・セットにせず job.fps のスクリーンにする。 */
  function jobSettings(s, job) {
    if (!job.still) return s;
    return { ...s, fps: job.fps || STILL_FPS, mode: "screen", anamorphic: false, pairFlat: false };
  }

  /** 音声だけのジョブの 1 枚の絵 (job.still.ppm) を、コマ数 (job.still.count) だけ並べる。 */
  function expandStill(job) {
    if (job.still) job.frames = Array.from({ length: job.still.count }, () => job.still.ppm);
    return job;
  }

  globalThis.AudioOnly = { STILL_FPS, isAudio, isAudioOnlyItem, stillFrameCount, frameCount, jobSettings, expandStill };
})();
