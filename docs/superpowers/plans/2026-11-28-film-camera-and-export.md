# 撮影用のカメラと、プレビュー動画の書き出し 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `/<接頭辞>:film` で決まったカメラワークを撮れるようにし (ブロックモードと画像モード)、Windows 版からプレビューを横 16:9・縦 9:16 の MP4 に書き出せるようにする。

**Architecture:** ショットの計算は Minecraft の API を使わない `film_shots.js` (screen_system.js と同じ形) にまとめ、両方のパックに入れる。各パックのスクリプトは、撮るものの箱を作って毎 tick `filmPose` を呼び、`player.camera.setCamera` する。書き出しは `mvcodec/preview_video.py` が、`preview.render_preview` のコマか描いた MP4 を 1920×1080 / 1080×1920 の枠に入れて ffmpeg で MP4 にする。

**Tech Stack:** JavaScript (Script API 2.6.0, node --test)、Python 3.13・Pillow・numpy・ffmpeg・pytest・tkinter。

**Spec:** `docs/superpowers/specs/2026-11-28-film-camera-and-export-design.md`

## Global Constraints

- 枝 `feat/roadmap-film` (worktree `D:\bvp_work\wt_film`)。push・PR・リリースは利用者が言ったときだけ。
- 安定版の `@minecraft/server` 2.6.0 だけ。カメラは `player.camera.setCamera("minecraft:free", { location, facingLocation, easeOptions: { easeTime } })` と `player.camera.clear()`。
- コマンド名は `film`。引数は 2 語まで (`速さ` 0.25〜4・既定 1、`秒` 5〜300)。既定の全体の長さは 20 秒 ÷ 速さ。打った人だけ。もう一度打つと止まる。
- 流れ: 正面で 15 % 寄る (全体の 15 %) → 360° 回り込む (45 %) → 上から 1/4 の高さへ寄って距離 45 % (20 %) → 引いて全体 (20 %)。つなぎ目は smoothstep。
- 距離: 箱の一番大きい辺 ÷ (2 × tan 35°) × 1.2。だまし絵 (ブロックモードの `isAnamorphic`) は回り込まない。水槽の人物はケースの外の箱。
- `film` と `mmdcamera` は同じ人で同時に動かない (画像モード)。
- 書き出し: 横 1920×1080、縦 1080×1920。ブロックの絵は入る最大の整数倍で最近傍に拡大し真ん中、まわりは `#101218`。描いた MP4 は縦横比を保って縮める。クレジットは Pillow で描く (縦は下の余白の真ん中、横は右下)。音があれば入れる。エンコーダーは `mmd_video._choose_encoder` と同じ選び方。
- 文言は 10 言語 (main.js と image_main.js の中の表、locales/*.json)。
- テストは PowerShell から `python -m pytest` (PYTHONIOENCODING を外す)。

## Review Focus

1. 画面が無い (setup 前・stop の後) で `film` → 断りの文を出し、カメラは動かさない (Task 2・3 にテスト)。
2. 撮っている人が世界を出た・別のディメンションへ行った → その人の分を止め、エラーを出し続けない (Task 2・3 にテスト)。
3. 撮っている途中で画面を stop → カメラを戻す (Task 2・3 にテスト)。
4. 引数がおかしい (`film abc`・`film 10`・`film 1 9999`) → 範囲に丸めるか既定にし、止まらない (Task 1 にテスト)。
5. 書き出しで、音の無い動画・とても小さいプレビュー (1 ブロック 1 画素で 16×9) → 音なしで作る・整数倍で 1920 に近づける (Task 4 にテスト)。

---

### Task 1: ショットの計算 (film_shots.js)

**Files:**
- Create: `film_shots.js` (リポジトリの直下。Minecraft の import をしない)
- Create: `tests/js/film_shots_test.mjs`
- Create: `tests/test_film.py` (node --test を走らせる。`tests/test_screen_system.py` の `test_screen_system_unit_tests` と同じ形。node が無ければ skip)

**Interfaces:**
- Produces: `export const FILM_DEFAULT_SECONDS = 20`
- Produces: `export function filmDuration(words: string[]): number` (速さと秒の語から全体の秒。おかしい語は無視して既定)
- Produces: `export function filmPose(box, t: number, total: number, options = { orbit: true }): { location: {x,y,z}, facingLocation: {x,y,z} } | null`。`box = { center: {x,y,z}, size: {x,y,z}, front: {x,y,z} }` (`front` は箱から見る人への単位ベクトル)。`t >= total` なら null。回り込みは `front` を y 軸のまわりに回す。

- [ ] **Step 1: 失敗するテストを書く** (`node:test` と `node:assert`):
  - `filmDuration([])` は 20、`["2"]` は 10、`["0.5", "30"]` は 30、`["abc"]` は 20、`["10"]` は 5 (速さ 4 に丸め → 20/4)、`["1", "9999"]` は 300。
  - 正面: `t=0` で `(location − center)·front > 0`、`facingLocation` は `center`。
  - 回り込み: 回り込みの真ん中 (`t = total × (0.15 + 0.225)`) では `(location − center)·front < 0`。`orbit: false` なら `> 0`。
  - 距離: 最初の距離が `fit × (1 − 0.15 × s)` の範囲 (`fit = max(size) / (2 tan 35°) × 1.2`)。寄りの終わりで `fit × 0.45` (±5 %)、高さは `center.y + size.y / 4` (±0.5)。
  - なめらか: 0.05 秒ごとの位置の差が `fit × 0.2` より小さい (つなぎ目で飛ばない)。
  - 終わり: `filmPose(box, total, total)` は null。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_film.py -q` / Expected: FAIL (ファイルが無い)
- [ ] **Step 3: 実装する**
- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest tests/test_film.py -q` / Expected: PASS
- [ ] **Step 5: コミット** `feat(film): shot math for the filming camera`

---

### Task 2: ブロックモードの `film` (main.js とパック)

**Files:**
- Modify: `main.js` (`CUSTOM_COMMANDS`・`runAction`・tick の処理・文言の表)
- Modify: `pack_builder.py` (`ADDON_SCRIPTS` と `put`)、`build_standalone.py`、`scripts/build_web.py`、`.github/workflows/pages.yml` の path filter
- Modify: `tests/js/minecraft_mock/server.js` (player に `camera` を足す: `setCamera(preset, options)` と `clear()` を `player.cameraCalls` に記録)
- Test: `tests/test_main_js.py` (今の run_main.mjs の流れで)、ファイルの一覧を数える `tests/test_playback_control.py`・`tests/test_screen_system.py` の期待を直す

**Interfaces:**
- Consumes: Task 1 の `filmDuration`・`filmPose`。
- Produces: `main.js` の `filmBoxOf(vp)` (`commandScreenBox` から `center`・`size`・`front` を作る。床の画面は `front` を上向きに 60° 起こす、天井は下向き、壁・立体・だまし絵は `anchor.facing` の水平の向き)。`toggleFilm(player, words)`。撮っている人は `filmViewers: Map<playerId, { key, startMs, total, orbit }>`。

- [ ] **Step 1: 失敗するテストを書く** (`tests/test_main_js.py` に、今の node の駆動の形で):
  - setup → play → `film` → 数 tick 進める → `cameraCalls` に `setCamera` があり `"minecraft:free"`。
  - もう一度 `film` → `clear` が記録される。
  - 画面が無いとき `film` → 断りの文 (`film_none`) が出て、`setCamera` は無い。
  - 撮っている途中で `stop` → `clear`。
  - プレイヤーが消えた (mock から外す) → 次の tick で例外を出さず、その人を外す。
  - 全体の秒が過ぎる → `clear` と `film_done`。
  - パックの中身: `BP/scripts/film_shots.js` が入る (pack_builder の作るアドオン)。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_main_js.py -k film -q` / Expected: FAIL
- [ ] **Step 3: 実装する** — `import { filmDuration, filmPose } from "./film_shots.js"`。毎 tick (今の runInterval の中) で撮っている人ごとに `filmPose` → `setCamera` (ease は 0.08 秒、画像モードの `CAMERA_EASE_SECONDS` と同じ)。撮るのは、打った人に一番近い同じディメンションの `activePlayers` の画面。文言 `film_on`・`film_off`・`film_none`・`film_done` を 10 言語で。
- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest tests/test_main_js.py tests/test_playback_control.py tests/test_screen_system.py tests/test_film.py -q` / Expected: PASS
- [ ] **Step 5: コミット** `feat(film): /<prefix>:film in block mode`

---

### Task 3: 画像モードの `film` (image_main.js とパック)

**Files:**
- Modify: `image_mode/image_main.js` (`COMMANDS`・`runAction`・毎 tick の処理・`tr` の表)
- Modify: `convert_image_mode.py` (`film_shots.js` を `BP/scripts` に `put`)、`build_standalone.py`、`scripts/build_web.py`
- Test: 画像モードの JS を動かしている今のテスト (`tests/test_image_clock.py` の駆動の形) に film の場合を足す。`merge_image_files` でまとめたアドオンにも `film_shots.js` が入るテスト。

**Interfaces:**
- Consumes: Task 1。
- Produces: `filmBoxOfScreen()` (画面のエンティティの位置・向きと、動画の大きさ。水槽ならケースの外の箱)。`toggleFilm(player, words)`。`film` を始めたら、その人の `mmdcamera` を止める (逆も)。

- [ ] **Step 1: 失敗するテストを書く** — Task 2 と同じ 6 つの場合 (画像モードの文言のキーで) と、`mmdcamera` 中に `film` → `cameraViewers` から外れる、まとめたアドオンに `BP_image/scripts/film_shots.js` がある。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_image_clock.py tests/test_film.py -q` / Expected: FAIL
- [ ] **Step 3: 実装する** (Task 2 と同じ。文言は image_main.js の `tr` の表に 10 言語)
- [ ] **Step 4: 通ることを確かめる** — Run: 上と同じ / Expected: PASS
- [ ] **Step 5: コミット** `feat(film): /<prefix>_img:film in image mode`

---

### Task 4: プレビュー動画の書き出し

**Files:**
- Create: `mvcodec/preview_video.py`
- Modify: `video_player_gui.py` (作り終わった後のボタン「プレビュー動画を書き出す」と、小さな画面: 動画・横か縦・クレジット)、`locales/*.json`
- Test: `tests/test_preview_video.py`

**Interfaces:**
- Consumes: `mvcodec.preview.render_preview` (Preview: `frames`・`width`・`height`・`fps`)、`mvcodec.mmd_video._choose_encoder` の選び方。
- Produces: `place_frame(rgb: np.ndarray, aspect: str, credit: str | None) -> np.ndarray` (1920×1080 か 1080×1920 の RGB)、`write_preview_video(preview, output, aspect="16:9", credit=None, audio=None, ffmpeg="ffmpeg") -> Path`、`reframe_video(source, output, aspect="9:16", credit=None, ffmpeg="ffmpeg") -> Path`。
- Produces: `ASPECTS = {"16:9": (1920, 1080), "9:16": (1080, 1920)}`、`BACKGROUND = (16, 18, 24)`。

- [ ] **Step 1: 失敗するテストを書く**
  - `place_frame` (16×9 の絵、"9:16") → (1920, 1080, 3) の配列、絵は整数倍 (67 倍 = 1072×603) で真ん中、まわりは `BACKGROUND`。"16:9" なら 120 倍で 1920×1080 いっぱい。
  - クレジットあり → 縦では下の余白に、背景と違う画素がある。無しなら下の余白は全部 `BACKGROUND`。
  - `write_preview_video` (合成の Preview 5 コマ・5 fps、音なし) → MP4 ができ、ffprobe か ffmpeg で 1080×1920・5 コマ・音声なし。
  - 音あり (1 秒の wav) → 音声のトラックがある。
  - `reframe_video` (ffmpeg の合成 1280×720 の 1 秒) → 1080×1920、長さ 1 秒 (±0.1)。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_preview_video.py -q` / Expected: FAIL
- [ ] **Step 3: 実装する** — コマは ffmpeg に rawvideo で流す。クレジットの文字は Pillow の既定のフォント (`ImageFont.load_default(size=36)`)。GUI のボタンは、作り終わった後の他のボタンと同じ所に置き、書き出しは別のスレッドで行ってログに出す。
- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest tests/test_preview_video.py tests/test_preview.py tests/test_i18n.py tests/test_gui_app.py -q` / Expected: PASS
- [ ] **Step 5: 全部のテスト** — Run (PowerShell): `python -m pytest -q -p no:cacheprovider` / Expected: 失敗 0
- [ ] **Step 6: コミット** `feat(preview): export the preview as a 16:9 or 9:16 MP4`
