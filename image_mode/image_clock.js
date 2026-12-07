/**
 * Block & Image Video Player - 画像モードの時計と音声のチャンクの計算 (Minecraft の API を使わない)
 *
 * コマンドで置いた画面 (image_main.js) とスクリーンブロックの画面 (image_screens.js) が同じ決まりで動くよう、状態に依らない
 * 計算だけをここに置く。どれも引数だけで決まる (設計: docs/superpowers/specs/2026-12-05-screen-image-mode-block-design.md)。
 */

/** 1 tick で進める実時間。now - lastNow を maxTickMs までにする (止まっていた時間は数えない)。lastNow が null なら 1 tick 分。 */
export function advancePlayMs(playMs, lastNow, now, maxTickMs, msPerTick = 50) {
  const passed = lastNow === null || lastNow === undefined ? msPerTick : Math.max(now - lastNow, 0);
  const elapsed = Math.min(passed, maxTickMs);
  return { playMs: playMs + elapsed, uncountedMs: passed - elapsed };
}

/** コマを動画の範囲 (0 〜 frame_count - 1) に収める。 */
export function clampFrame(video, frame) {
  return Math.max(0, Math.min(video.frame_count - 1, Math.floor(frame)));
}

/** 再生した実時間 (ms) のコマ。 */
export function frameAt(video, playMs) {
  return clampFrame(video, Math.floor((playMs / 1000) * video.fps));
}

/**
 * 音声のある動画で、コマを音声のチャンクの頭にそろえる。音声は途中から鳴らせないので、チャンクの頭から再生すれば
 * すぐに音が出る (そろえないと、次の境目まで最大 audio_chunk_seconds 秒無音)。DECISIONS.md の A17。
 * how は "nearest" (シーク: 近いほうの頭) か "floor" (再開: 今のチャンクの頭まで戻る)。
 * シークで近いほうの頭が動画の終わりより後 (最後のチャンクの後ろ半分) なら、そろえずに頼まれた所へ行く。
 * 前の頭へ戻すと頼んだ所から大きくずれる (7 秒の動画の 6 秒 → 4 秒)。終わりまでは無音だが、チャンクの半分より短い。
 */
export function alignToChunk(video, frame, how) {
  if (!video.audio_chunks || !video.audio_chunk_seconds) return frame;
  const chunkFrames = video.audio_chunk_seconds * video.fps;
  const chunk = how === "nearest" ? Math.round(frame / chunkFrames) : Math.floor(frame / chunkFrames);
  if (how === "nearest" && chunk > video.audio_chunks - 1) return frame;
  return clampFrame(video, Math.min(chunk, video.audio_chunks - 1) * chunkFrames);
}

/**
 * 今鳴らし始めるチャンクの番号。鳴らさなくてよい (同じチャンク・範囲の外・頭から startWindow 秒を過ぎた) なら -1。
 * 途中から鳴らす API が無いので、遅れたら次の境目まで待つ。
 */
export function chunkToPlay(video, playMs, playedChunk, startWindow) {
  if (!video.audio_chunks || !video.audio_chunk_seconds) return -1;
  const seconds = playMs / 1000;
  const chunk = Math.floor(seconds / video.audio_chunk_seconds);
  if (chunk === playedChunk || chunk < 0 || chunk >= video.audio_chunks) return -1;
  if (seconds - chunk * video.audio_chunk_seconds > startWindow) return -1;
  return chunk;
}
