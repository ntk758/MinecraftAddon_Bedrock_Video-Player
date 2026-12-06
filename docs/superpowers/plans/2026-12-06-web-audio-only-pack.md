# ブラウザ版の音声だけのパック Implementation Plan

> **For agentic workers:** このプロジェクトではサブエージェントを使わない。superpowers:executing-plans で 1 つずつ進める。Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 音声ファイルか動画の音声だけから、今のコマンドで鳴らせる .mcaddon をブラウザ版で作る。

**Architecture:** 音声だけの項目は、タイトルカードの 1 枚の PPM と、そのコマ数 (`still: {ppm, count}`) と `fps: 1` を持つジョブにする。worker はコマを広げ、そのジョブだけ設定を `{fps: 1, mode: "screen", anamorphic: false}` に差し替えて今の convert.py・pack_builder・画像モードに渡す。判定と計算は `web/audio_only.js` (`globalThis.AudioOnly`) に置き、画面 (app.js) と worker (importScripts) の両方が使う。

**Tech Stack:** ブラウザの JS (クラスなし、IIFE で globalThis に出す)、Node で動かす pytest、Playwright。

**Spec:** `docs/superpowers/specs/2026-12-06-web-audio-only-pack-design.md`

## Global Constraints
- 既定の動きは変えない。音声ファイルを選んだときと、`audioOnly` のスイッチがオンのときだけ働く。
- `STILL_FPS = 1`。コマ数は `ceil(長さ × STILL_FPS) + 1` (ゲームの再生は最後のコマを出したところで終わり音も止めるので、N コマの再生は N - 1 秒。実装中に main.js で確かめて足した)。
- 画面の文言は 10 言語 (`locales/*.json` の `web.*`)。

## Review Focus
- 音声の無い動画で「音声だけ」をオンにした → その項目は飛ばし、理由をログに出す (空のパックを黙って作らない)。
- 音声ファイルだけの一覧で「縦横比に合わせる」 → 幅 0 で NaN にならない (音声は縦横比に使わない)。
- 変換する長さ (duration) を音声より短くした → コマ数も音声もその長さで切る。
- 立体のモードのまま音声を入れた → 音声だけの項目はスクリーンで作る (立体版と平面版のセットも作らない)。
- 画像モードをオン → 音声だけの項目も 1 fps で画像モードに入る。

---

### Task 1: `web/audio_only.js` の判定と計算

**Files:** Create `web/audio_only.js`, `tests/js/audio_only.mjs`, `tests/test_web_audio_only.py`

**Interfaces (Produces):**
- `AudioOnly.STILL_FPS` = 1
- `AudioOnly.isAudio(file: {name, type}) -> bool` (type が `audio/` か、拡張子が mp3・wav・ogg・oga・opus・m4a・aac・flac・weba)
- `AudioOnly.isAudioOnlyItem(v, s) -> bool` (`v.audio`、または `s.audioOnly` で、vox・image・mmd でない動画)
- `AudioOnly.stillFrameCount(seconds: number) -> int`
- `AudioOnly.frameCount(items, s) -> number` (メモリの目安に使うコマ数。音声だけは stillFrameCount で数える)
- `AudioOnly.jobSettings(s, job) -> settings` (`job.still` があれば `{...s, fps: job.fps, mode: "screen", anamorphic: false, pairFlat: false}`、無ければ s)
- `AudioOnly.expandStill(job) -> job` (`job.still` があれば `job.frames` を `count` 個の同じ PPM にする)

- [x] テストを書く (上のすべて、Review Focus の 2〜4 を含む) → 失敗を確かめる → 作る → 通す → コミット

### Task 2: worker が音声だけのジョブを作る

**Files:** Modify `web/worker.js`

- [x] `importScripts("audio_only.js")`。ジョブごとに `AudioOnly.expandStill(job)` と `const js = AudioOnly.jobSettings(s, job)` を使い、`convertArgs`・`figureSize`・背景・セットの判定に `js` を渡す。画像モードの `_sources` の fps をジョブの fps にする。
- [x] Node で worker の中身を動かすテストは無いので、Task 5 の Playwright で通しで確かめる。

### Task 3: 画面 (app.js) で音声を受け取りジョブにする

**Files:** Modify `web/app.js`, `web/index.html`

- [x] `accept` に `audio/*` と拡張子を足す。`addFiles` で `AudioOnly.isAudio` のファイルは `<video>` で長さを読み `{file, url, id, title, duration, audio: true}` にする。
- [x] `fitAspect` と `hadVideo` は音声を除く。`frameMemoryMb`・`updateLoadHint` は `AudioOnly.frameCount` を使う。
- [x] `build` で `AudioOnly.isAudioOnlyItem` の項目は、`titleCardPpm(title, w, h)` と `thumbnailPng` のタイトルカード、`extractAudio` の音声で `{still: {ppm, count}, fps: STILL_FPS, frames: []}` のジョブにする。音声が無ければ `web.audio_none` で飛ばす。
- [x] `settings()` に `audioOnly: $("audioOnly").checked`。保存する欄 (SAVED_FIELDS) には入れない。

### Task 4: 画面の見た目と 10 言語

**Files:** Modify `web/index.html`, `web/ui.js`, `locales/*.json`, (アイコン `headphones`。lucide 1.73.0 に `music` は無い) `scripts/vendor_web_libs.mjs`, `web/vendor/lucide/icons.js`, `web/vendor/README.md`

- [x] 設定に「動画は音声だけ入れる」スイッチ (既定オフ) とヒント。ファイルの説明に音声を足す。
- [x] `fileCard` は音声の項目に ♪ のアイコンと「音声」のピル、長さを出す。スイッチがオンなら動画にも「音声だけ」のピル。
- [x] 新しいキー: `web.group_audio`, `web.audio_item`, `web.audio_only`, `web.tip_audio_only`, `web.audio_only_item`, `web.audio_extracting`, `web.audio_none`, `web.audio_card`, `web.audio_hint` (と `web.drop_title` の書き換え)。`tests/test_web_i18n.py` が通る。

### Task 5: 通しの確認

- [x] `pytest tests/test_web_audio_only.py tests/test_web_i18n.py tests/test_web_list_rules.py` と関係する JS テスト。
- [x] `scripts/build_web.py` で組み立てたサイトを Playwright で開き、mp3 (テストの中で作る WAV で代用) を入れてアドオンができること、パックの中に sound と 1 fps の動画があることを確かめる。375 幅と暗い/明るい表示の見た目も見る。
