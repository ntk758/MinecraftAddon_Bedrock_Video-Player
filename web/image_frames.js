// Block & Image Video Player Web Converter: 画像モードを専用の大きさで作る (TODO の P1-5、設計の案 A)
// 「画像モードを高画質で作る」をオンにしたときだけ使う (既定はオフ。オフなら画像モードはブロックモードと同じコマ)。
// 大きさ・fps・長さは Windows 版と同じ image_mode.budget.plan を worker の Pyodide で計算し (planRequest の引数)、
// その大きさ (元の動画が 2 倍以上あれば 2 倍) でコマを取り直して、1 コマずつ PNG にして worker に送る。
// worker は 2 倍のコマを Pillow の reduce(2) (箱の平均) で縮めてから、Windows 版と同じ build_files に渡す。
// 設計: docs/superpowers/specs/2026-12-05-p1-5-web-image-mode-size-design.md
"use strict";

(() => {
  // Windows 版 (video_player_gui.py) の画像モードの既定: 優先 DEFAULT_IMAGE_PRIORITY・Tier DEFAULT_IMAGE_TIER・
  // 横 IMAGE_MODE_WIDTH・IMAGE_MODE_FPS・--snap (tests/test_web_image_frames.py が同じ値か確かめる)
  const PRIORITY = "quality";
  const TIER = 2;
  // 「小さい端末用も入れる」(Windows 版の「両方」): 2 つの予算で大きさだけを変え、サブパックに分ける
  const BOTH_PRIORITY = "smooth";
  const BOTH_TIERS = [2, 5];
  const WIDTH = 512;
  const FPS = 30;
  const SNAP = true;

  /** 頼む大きさ (video_player_gui.image_mode_size と同じ): 横 512、縦はブロックの画面の縦横比 (偶数、2 以上、横の 4 倍まで)。 */
  function requestSize(blockWidth, blockHeight) {
    const height = Math.max(2, Math.round(WIDTH * blockHeight / Math.max(1, blockWidth) / 2) * 2);
    return { width: WIDTH, height: Math.min(height, WIDTH * 4) };
  }

  /** worker に送る予算の計算の引数 (durations は動画ごとの長さ (秒)、sourceSize は最初の動画の [横, 縦])。 */
  function planRequest(durations, s, sourceSize) {
    const size = requestSize(s.width, s.height);
    const both = Boolean(s.imageBothTiers);
    return { durations: durations.map(Number), width: size.width, height: size.height, fps: FPS,
             priority: both ? BOTH_PRIORITY : PRIORITY, tier: TIER, ...(both ? { tiers: BOTH_TIERS } : {}),
             snap: SNAP, sourceSize: sourceSize ? [Number(sourceSize[0]), Number(sourceSize[1])] : null };
  }

  /** 描く倍率: 元の動画が予算の大きさの 2 倍以上あれば 2 (縮めるときの面積平均に近づける)、なければ 1。 */
  function scaleFor(plan, sourceWidth, sourceHeight) {
    return sourceWidth >= plan.width * 2 && sourceHeight >= plan.height * 2 ? 2 : 1;
  }

  /**
   * index 番目の動画のコマを取り直して、1 コマずつ send(番号, PNG の Uint8Array) で送る。{count, scale} を返す。
   * 画面の関数は渡してもらう (app.js の seek・drawLetterboxed など。テストではモック):
   * { length (読める長さ、秒), start (切り出した所の始まり、秒。無ければ 0), seek(video, 秒), draw(canvas, video), makeCanvas(横, 縦),
   *   toPng(canvas), send, onProgress, checkCancel }
   */
  async function extract(video, plan, index, io) {
    const seconds = Math.min(Number(plan.seconds?.[index] ?? io.length), io.length);
    const count = Math.max(1, Math.floor(seconds * plan.fps + 1e-6));
    const scale = scaleFor(plan, video.videoWidth, video.videoHeight);
    const canvas = io.makeCanvas(plan.width * scale, plan.height * scale);
    for (let i = 0; i < count; i++) {
      io.checkCancel();
      await io.seek(video, Math.min(video.duration - 0.001, (io.start ?? 0) + i / plan.fps + 0.001));
      io.draw(canvas, video);
      io.send(i, await io.toPng(canvas));
      if (i % 10 === 0 || i === count - 1) io.onProgress((i + 1) / count);
    }
    return { count, scale };
  }

  globalThis.ImageFrames = { PRIORITY, TIER, WIDTH, FPS, SNAP, requestSize, planRequest, scaleFor, extract };
})();
