# 映像ブロックの新しい形・モニター・画像モードの会場 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 投影台・プロジェクター・モニターを立体の形にし、モニターと会場を画像モードで使えるようにする。

**Architecture:** 形は `block_models.py` の箱の一覧から geometry と絵を作る。画像モードの画面はエンティティのプロパティ `scale` で大きさを変え、モニター (縮める) と会場 (広げる) の両方に使う。会場を建てる処理は `main.js` から `stage_runner.js` へ移し、両方のモードが同じものを使う。

**Tech Stack:** Python 標準ライブラリ (Pyodide でも動く)、`@minecraft/server` 2.6.0、Node のモック、pytest

**Spec:** docs/superpowers/specs/2026-12-23-screen-blocks-3d-design.md

## Global Constraints

- 実装はこのセッションで行う (サブエージェントは使わない)。コミットは全部のテストが通ってから。
- ブロックの id (`<接頭辞>:video_screen`・`<接頭辞>:projector`) と保存の形は変えない。モニターは `<接頭辞>_img:monitor`。
- geometry は 1 ブロックにつき 30×30×30 (1/16 ブロック) まで、原点から ±30 の中、元の 16×16×16 に 1 以上かかる。
- 1 つのブロックの `material_instances` の `render_method` は 1 種類。
- min_engine_version は 1.26.10、`@minecraft/server` は 2.6.0 のまま。
- 新しい文は 10 言語 (locales/*.json)。旧版向け (legacy_target.py) の出力に新しいファイルを混ぜない。
- 変換の既定の出力 (コマ・シート・音) は変えない。

## Review Focus

- 前の版で作った画像パック (エンティティに `scale` が無い) を今のスクリプトで動かしたとき、画面が出なくなる → 1 倍で出続ける。
- 縦長 (9:16) や正方形の動画をモニターで流す → 枠からはみ出さず、真ん中に出る。
- 幅が 64 ブロックを超える画面 (`--screen-width 128`) の会場 → 1 倍で建つ。高さに入らなければ理由を知らせる。
- 画像モードのパックに MMD の人物しか無い会場つきワールド → 何も壊さず、理由を知らせる / ブロックモードが建てる。
- モニターを壊す・爆発で消える・隣に 2 台並べる → 絵が残らない・別々に動く。

---

### Task 1: 形と絵 (`block_models.py`)

**Files:** Create `block_models.py`, `tests/test_block_models.py`

**Interfaces:** Produces
- `KINDS: dict[str, BlockModel]` (`"video_screen"`・`"projector"`・`"monitor"`)。`BlockModel(boxes, render_method, map_color, light, selection, collision, turn)`、`turn` は north のときの y 回転 (手前 = -z を、置いた人の方へ向けるなら 180、見ていた方へ向けるなら 0)
- `geometry(kind, identifier) -> dict`、`texture(kind) -> tuple[int, int, list[list[tuple]]]` (幅・高さ・RGBA の行)
- `MONITOR_SCREEN = {"width": 28.8, "height": 16.2, "bottom": 7.6, "front": 1.0}` (1/16 ブロック)

- [x] 失敗するテスト: 上限・面の絵が重ならない・絵の大きさが 16 の倍数・全部の面に不透明な色がある (投影台の光を除く)・同じ入力で同じ出力・3D Builds の設計と同じ箱の数
- [x] 実装、テスト

### Task 2: ブロックの定義 (`pack_builder.py`)

**Files:** Modify `pack_builder.py`, `locales/*.json`; Test `tests/test_screen_system.py`, `tests/test_image_screen_block_pack.py`

**Interfaces:** `screen_block_files(namespace, pack_name, kinds=("video_screen", "projector"))`、`screen_block_lang_line(namespace, language, kinds=…)`。画像モードは `("video_screen", "monitor")`

- [x] 失敗するテスト: geometry の識別子が一致・`RP/models/blocks/*.geo.json`・4 方向の `minecraft:transformation`・レシピ (IPI/IRI/_I_)・10 言語の `addon.screen.monitor_name`
- [x] 実装、テスト

### Task 3: 画面の大きさ (画像モード)

**Files:** Modify `convert_image_mode.py` (`entity_json`・`refresh_image_files`), `image_mode/rp.py` (`client_entity_json`), `image_mode/image_screens.js`

**Interfaces:** プロパティ `<ns>:scale` (float 0.001〜16、既定 1)、`scripts.scale`。`ImageScreenRenderer.layout(video, scale) -> {location, yaw, factor, width, height, box}`。box は絵のかかるマス全部 (幅が偶数なら +1)

- [x] 失敗するテスト: 2 倍を選ぶと scale 2・箱・保存、動画を替えても同じ大きさ、`scale` の無いパックでも出る、前の版のパックの直し
- [x] 実装、テスト

### Task 4: モニター

**Files:** Modify `screen_system.js` (`MOUNT_TYPES.MONITOR = "monitor"`), `image_mode/image_screens.js`

- [x] 失敗するテスト: 置く → 選ぶ → 絵の位置・factor (16:9・9:16)、大きさの選択が出ない、壊す・爆発・見回り、開き直し、ビデオスクリーンと並べて別々に動く
- [x] 実装、テスト

### Task 5: 会場の共通化と画像モード

**Files:** Create `world_area.js`, `stage_runner.js`; Modify `main.js`, `image_mode/image_screens.js`, `image_mode/image_main.js`, `convert_image_mode.py`, `pack_builder.py`, `scripts/build_web.py`, `.github/workflows/pages.yml`, `mcworld.py`; Test `tests/test_stage_block.py`, `tests/test_image_stage.py`, `tests/test_mcworld.py`

**Interfaces:**
- `world_area.js`: `boxIsLoaded(dimension, box)`、`scanArea(dimension, box, isOwn = null)`、`scanVenueArea(dimension, bounds)`、`addTickingAreas(dimension, box, y0, y1, name)`、`removeTickingAreasNamed(prefix)`
- `stage_runner.js`: `new StageRunner(host)`、`.command(message, player)`、`.firstVisit(player)`。host = `{ namespace, screenBlockId, manager, worldStage, notify, tell, pick(mediaId, player) -> { id, width, scale } | null, boxOf({ facing, position }, choice) -> { box } | { error, detail }, otherBoxes(), screenNumber }`

- [x] 失敗するテスト: ブロックモードの会場のテストがそのまま通る・画像モードで cinema / live が建って 4 倍で再生・客席へ移る・じゃまなブロック・平面の動画なし・`mcworld` は両方入りなら画像だけ
- [x] 実装、テスト

### Task 6: 実機・文書・リリース

- [x] `minecraft:debug-addon` の検査、実機 (3 つの形 × 4 方向、モニターの絵、会場 2 つ、前の版のワールド)
- [x] 文書 (WORLD_EXPORT・SCREEN_SYSTEM・IMAGE_MODE・TESTING・CHANGELOG・README の機能の行)
- [x] 外部の監査 (Muse) の #252〜#264 を直す
- [x] 全部のテスト、コミット、push、CI、`v6.48.0-beta.2`
