# アルティメット・ロードマップ 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ロードマップ PDF (v6.50〜v10.5) の、コードと文書で実現できる項目をすべて実装する。

**Architecture:** Minecraft の API を使わない計算を 3 つの新しいモジュールに分け、ブロックモードと画像モードの両方から使う。ワールドの
出力と SDK は Python の別のファイルにする。ブラウザ版は、変換の処理を変えずに前と後ろに部品を足す。

**Tech Stack:** `@minecraft/server` 2.6.0 / `server-ui` 2.0.0、Python 3.12 (標準 + numpy + Pillow)、Pyodide 0.26.4、WebGPU (WGSL)、
onnxruntime-web。

**Spec:** `docs/superpowers/specs/2026-12-22-ultimate-roadmap-design.md`

## Global Constraints

- 変換の既定の出力 (`frames_*.js`) は 1 バイトも変えない。
- コミット・プッシュ・PR・タグ・公開・投稿は利用者の許可があるときだけ (この計画のコミットの段はすべて「台帳に書く」に読み替える)。
- サブエージェントを使わない。試しの出力 (サンプルの動画・画像) を作らない。
- ゲーム内の文は `addon.*` のキーで 10 言語に同時に足す。画面の文は `web.*`・`settings.*` で 10 言語。
- 保存の形は足すだけ。おかしい値はその値だけ捨てる。
- 旧版向けの出力に新しいスクリーンの機能を入れない (`// <legacy:X>` の印の中に置く)。
- Script API は安定版だけ (`@minecraft/server` 2.6.0)。

## Review Focus

- 前の版のワールドの保存 (新しい値が無い) を読んでも、スクリーンが消えず、動きが前と同じ。
- 光のブロックを置いたままワールドを閉じても、次に開いたとき片付く。人が置いた光のブロックには触らない。
- レッドストーンの信号が続けて何度も届いても、操作は変化 1 回につき 1 回。
- WebGPU が途中で失敗しても、変換が今の道で最後まで終わる。
- 同じパックを 2 回ビルドした `.mcworld` を取り込んでも、パックの版が食い違わない。

---

### Task 1: ブロックの色の表

**Files:** Create `scripts/make_block_colors_js.py`・`block_colors.js`、Test `tests/test_block_colors.py`

**Interfaces:** Produces `BLOCK_COLORS: { [blockId: string]: number }` (0xRRGGBB、`minecraft:` を付けた ID)

- [ ] 試験: `block_colors.js` が、`mvcodec.color.PALETTES["all"]` の側面の色と一致し、全 ID を含む → 失敗を見る → 作る → 通す

### Task 2: `playback_tuning.js`

**Files:** Create `playback_tuning.js`、Test `tests/js/playback_tuning_test.mjs`・`tests/test_playback_tuning.py`

**Interfaces:** Produces
- `QUALITY_MODES = ["auto","low","medium","high","off"]`
- `lowestTier(tiers: (number|undefined)[]) → number | null`
- `profileFor(mode, tier) → { maxFps: number|null, particleScale: number, governor: boolean }`
- `minFrameTicks(maxFps) → number` (0 = 上限なし)
- `class PlaybackClock { reset(ticks); advance(nowMs, ticks) → ticks; resyncs; driftMs }`
- `class TickGovernor { sample(nowMs); budgetMs(base); tps }`

- [ ] 試験: 段階 0 → 5 fps、1 → 10 fps、2 以上と `off`・`high` → null / 時計は 200 ms 未満のずれを直さず、10 TPS では実時間に
  合い、10 分止まっていても 250 ms しか進まない / 予算は 20 TPS で 30 ms、10 TPS が続くと 8 ms、戻ると 30 ms

### Task 3: `screen_events.js`

**Interfaces:** Produces
- `REDSTONE_MODES = ["off","follow","toggle"]`、`redstoneAction(mode, previous: number|null, level: number, state) → "play"|"pause"|null`
- `MAX_CUES = 32`、`parseCue(text) → { at, command } | null`、`validCues(value) → [at, command][] | null`
- `class CueRunner { reset(at); advance(at) → [at, command][] }` (0 から始まる 1 周ぶんを、飛び越えも含めて 1 回ずつ。`reset` で飛ばす)
- `eventMessage(fields) → string` (2,000 文字まで)

### Task 4: `screen_effects.js`

**Interfaces:** Produces
- `averageColor(board, colorOf: (level) => number|null) → { r, g, b, light } | null` (0〜255、`light` は 0〜15)
- `lightPositions(box, facing) → {x,y,z}[]` (16 個まで、画面の 1 ブロック手前、6 ブロックおき)
- `PARTICLE_KINDS = ["none","sparkle","smoke","bubble"]`、`particlePositions(box, facing, scale, random) → {x,y,z}[]`
- `glowPositions(box, facing) → {x,y,z}[]`
- `spatialVolume(volume, personal) → number`、`boxCenter(box)`

### Task 5: `ScreenSession` と `ScreenManager`

**Interfaces:** Produces セッションの `redstone`・`ambient`・`particles`・`spatial`・`cues`・`lights`、`ScreenManager.setEffect(id, name, value)`・
`addCue(id, at, command)`・`removeCue(id, index|"all")`・`powered(id, level)`

- [ ] 試験: 前の版の JSON → `redstone` は `off`、`create()` → `follow` / おかしい値はその値だけ既定に / `powered` は最初の値で動かない

### Task 6: モックと `drive_main.mjs` の拡張

- 信号 (`{ "power": {x,y,z}, "level": n }`)、`spawnParticle` の色、`sendScriptEvent` の記録、`clientSystemInfo`、時計を進める手順

### Task 7: ブロックモードへのつなぎ (`main.js`)

- `quality`・`sync`・時計・予算 / レッドストーン / 出来事 / 光 / 粒 / 位置のある音 / コマンド / 設定の画面 / 10 言語

### Task 8: パック (`pack_builder.py`)

- 新しいスクリプト、`redstone_consumer` と 1.26.0、粒の定義と絵、`.pos` の音 / EXE・ブラウザ版の一覧

### Task 9: 画像モード (`image_screens.js`・`convert_image_mode.py`)

- Task 7 と同じ設定、色の列 `ambient`

### Task 10: プリセット `mobile`・両方のサブパックの選択 (Windows 版・ブラウザ版)

### Task 11: `stage_builder.js` と `/<ns>:stage`

### Task 12: `mcworld.py` と入口 (コマンド・Windows 版・ブラウザ版)

### Task 13: SDK

### Task 14: ブラウザ版の編集画面

### Task 15: WebGPU の減色 (先に割合を測る)

### Task 16: ブラウザ版の切り抜き (モデルの取り込みは許可の後)

### Task 17: 文書・下書き・全体の試験
