# 字幕 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 変換ツールが `.srt`・`.vtt` を読んでアドオンに入れ、ゲームの中で再生の位置に合わせて actionbar に字幕を出す。

**Architecture:** 字幕の読み込みは新しい `subtitles.py` (Windows 版とブラウザ版の Pyodide で同じ)。`pack_builder.py` が字幕のある動画に `subs_<ID>.js` を書き、`videos.js` に `SUBTITLES` を書き出す。`main.js` の `VideoPlayer` が音と同じところで字幕を合わせ、音の届く人に出す。

**Tech Stack:** Python (pytest)、Bedrock Script API 2.6.0 (安定版)、Node のテスト、ブラウザ版 (web/、Pyodide)。

**Spec:** `docs/superpowers/specs/2026-11-29-subtitles-design.md`

## Global Constraints

- 安定版の `@minecraft/server` 2.6.0 だけ。actionbar は `player.onScreenDisplay.setActionBar(text)`。
- 字幕: 1 つ 200 文字まで (越えたら末尾を「…」)、2 行まで、1 本 5000 個まで。時刻はミリ秒の整数。
- アドオンの中の形: `BP/scripts/subs_<ID>.js` に `export const SUBTITLES = [[start_ms, end_ms, "text"], ...];`。`videos.js` は `export const SUBTITLES = { "<ID>": subs_<ID>, ... };` (無ければ `{}`)。
- main.js は `import * as VIDEO_MODULE from "./videos.js"` で読み、`SUBTITLES` が無い `videos.js` (テストの drive・古いアドオンの作り直し) でも動く。
- 出し直しは 20 tick ごと。消している人の印はプレイヤーの動的プロパティ `<接頭辞>:subtitles` = `"off"`。
- 文言は 10 言語 (locales/*.json の `addon.*`、GUI は gui の翻訳、ブラウザ版は web の翻訳)。
- push・PR・リリースはしない。

## Review Focus

1. Shift_JIS の `.srt` (日本で作られた字幕の多く)・BOM 付き UTF-8・UTF-16 → 同じ字幕として読める (Task 1 にテスト)。
2. 壊れた字幕ファイル (時刻の無い塊・逆の時刻・バイナリ) → アドオンは作れ、字幕だけ無く、理由がログに出る (Task 1・4 にテスト)。
3. シーク・一時停止 → 字幕がその位置に合い、止まっている間は出し直さない (Task 3 にテスト)。
4. スクリーンから 48 ブロックより遠い人・字幕を消した人 → 出ない (Task 3 にテスト)。
5. 字幕の無い時間 → actionbar を書き続けない (入ったときに 1 回だけ空にする) (Task 3 にテスト)。

---

### Task 1: 字幕の読み込み (`subtitles.py`)

**Files:**
- Create: `subtitles.py`
- Test: `tests/test_subtitles.py`

**Interfaces:**
- Produces: `load_subtitles(data: bytes, name: str) -> tuple[list[tuple[int, int, str]], list[str]]` (cues と警告の文。警告は英語と日本語を並べた 1 行ずつ、今のログと同じ形)。name の拡張子 (`.vtt`) か先頭の `WEBVTT` で VTT とみなす。
- Produces: `MAX_CUE_CHARS = 200`、`MAX_CUE_LINES = 2`、`MAX_CUES = 5000`。
- Produces: `find_subtitle_file(video: Path) -> Path | None` (同じフォルダの、同じ名前の `.srt`、なければ `.vtt`。大文字小文字の違う拡張子も)。

- [ ] **Step 1: 失敗するテストを書く** (`tests/test_subtitles.py`):
  - SRT 2 つ (`00:00:01,000 --> 00:00:02,500`) → `[(1000, 2500, "..."), ...]`。番号の行が無くても、`.` 区切りの時刻でも同じ。
  - 同じ文を UTF-8・BOM 付き UTF-8・UTF-16 (BOM)・cp932 で書いたバイト列 → 同じ cues、警告なし。
  - VTT (`WEBVTT`、`NOTE` の塊、`00:01.000 --> 00:02.000 align:start`) → 読める。
  - `<i>こんにちは</i>{\an8}` → `こんにちは`。3 行の字幕 → 2 行 (3 行目は 2 行目に空白でつなぐ)。201 文字 → 200 文字で末尾が「…」。
  - 終わりが始まり以前の字幕は捨てる。順番の違う字幕は始まりの順に並ぶ。5001 個 → 5000 個と警告。
  - 時刻の無いゴミ・`b"\x00\xff\x00"` → cues は空、警告 1 つ以上、例外を出さない。
  - `find_subtitle_file`: `movie.mp4` の横の `movie.srt` / `movie.VTT` を見つける。無ければ None。
- [ ] **Step 2: 失敗を確かめる**: `python -X utf8 -m pytest -q -p no:cacheprovider tests/test_subtitles.py` → モジュールが無くて落ちる。
- [ ] **Step 3: 実装する**。
- [ ] **Step 4: 通るのを確かめる**: 同じコマンド → pass。
- [ ] **Step 5: コミット**: `feat(subtitles): read .srt and .vtt files`

### Task 2: アドオンに入れる (`pack_builder.py`)

**Files:**
- Modify: `pack_builder.py` (動画の `"subtitles"`: cues の並び。あれば `subs_<ID>.js` を書き、`videos_js` に `SUBTITLES`。一覧の動画に `"subtitles": true`)
- Modify: `scripts/build_web.py` (ブラウザ版に `subtitles.py` を置く)
- Test: `tests/test_pack_builder.py` (今のテストのファイル。無ければ近い名前のもの) と `tests/test_build_web.py` (あれば)

**Interfaces:**
- Consumes: Task 1 の cues の形。
- Produces: `videos_js(entries, subtitled_ids=())` が `import { SUBTITLES as subs_<ID> } from "./subs_<ID>.js";` と `export const SUBTITLES = {...};` を書く。`subtitles_js(cues) -> str`。

- [ ] **Step 1: 失敗するテストを書く**:
  - 字幕のある動画とない動画を入れたアドオン → `BP/scripts/subs_<ID>.js` は字幕のある方だけ。中身を JSON として読める (`export const SUBTITLES = ` の後)。`videos.js` に `SUBTITLES` があり、字幕の無いアドオンでも `export const SUBTITLES = {};`。
  - 文に `"`・`\`・改行・`</script>` があっても壊れない (JSON で書く)。
  - ブラウザ版の置くファイルの一覧に `subtitles.py` がある。
- [ ] **Step 2: 失敗を確かめる**。
- [ ] **Step 3: 実装する**。
- [ ] **Step 4: 通るのを確かめる**: `tests/test_pack_builder.py` など、触ったファイルのテスト → pass。
- [ ] **Step 5: コミット**: `feat(subtitles): put subtitles in the add-on`

### Task 3: ゲームの中で出す (`main.js`)

**Files:**
- Modify: `main.js` (`import * as VIDEO_MODULE`、`VideoPlayer` の字幕の合わせ方、見る人、`subtitles` のコマンド (`CUSTOM_COMMANDS` と `/scriptevent`)、知らせ)
- Modify: `tests/js/minecraft_mock/server.js` (`player.onScreenDisplay.setActionBar` を記録する。動的プロパティがプレイヤーに無ければ足す)、`tests/js/drive_main.mjs` (結果に `actionBars: [[tick, playerName, text], ...]`)
- Modify: `tests/test_playback_control.py` の `drive` (引数 `subtitles={動画ID: cues}` で `subs_<ID>.js` と `SUBTITLES` を書く)
- Modify: `locales/*.json`
- Test: `tests/test_subtitles_in_game.py` (新しく)

**Interfaces:**
- Consumes: Task 2 の `SUBTITLES`。今の `VideoPlayer.syncAudioForFrame`・hooks の音の届く人 (スクリーン)。
- Produces: hooks に `audience()` (字幕を見る人の並び。スクリーンは音の届く人)。無ければ `world.getAllPlayers()`。
- Produces: コマンド `/<ns>:subtitles [on|off]`、知らせ `subtitles.on`・`subtitles.off`。
- 最初に Context7 で `ScreenDisplay.setActionBar` が 2.6.0 にあることと、旧版向けの出力の版で使えるかを確かめる (使えなければ try で包み、旧版では出さない)。

- [ ] **Step 1: 失敗するテストを書く** (`tests/test_subtitles_in_game.py`、`setup` の画面とスクリーンの両方):
  - 字幕 `[(500, 2000, "hello"), (3000, 4000, "world")]` で再生 → 1 秒あたりで `hello`、3.5 秒あたりで `world` が actionbar に出る。2〜3 秒の間に入ったとき空の文を 1 回だけ出し、その間はほかに書かない。
  - 同じ字幕の間は 20 tick ごとに出し直す (2 回以上、間が 20 tick)。
  - 一時停止の間は出し直さない。シークで 3.2 秒へ → `world`。
  - `/badapple:subtitles off` の人には出ない。`on` で戻る。値なしで切り替わる。知らせが出る。
  - スクリーンから 48 ブロックより遠い 2 人目には出ない。
  - `SUBTITLES` の無い `videos.js` (今の drive のまま) でも、エラー無く再生できる。
- [ ] **Step 2: 失敗を確かめる**。
- [ ] **Step 3: 実装し、文言を 10 言語に足す**。
- [ ] **Step 4: 通るのを確かめる**: `tests/test_subtitles_in_game.py tests/test_playback_control.py tests/test_custom_commands.py tests/test_screen_block.py tests/test_i18n.py tests/test_legacy_target.py` → pass。
- [ ] **Step 5: コミット**: `feat(subtitles): show subtitles on the actionbar`

### Task 4: Windows 版

**Files:**
- Modify: `video_player_gui.py` (動画の字幕の選び方: 自動 (`find_subtitle_file`)・選んだファイル・外す。「字幕を選ぶ…」「字幕を外す」のボタン。選んだ動画の字幕を表示する。作るときに `load_subtitles` して警告をログに出し、動画 (と平面版) に `"subtitles"` を付ける)
- Modify: gui の翻訳 (`gui_i18n.py` か、その翻訳の置き場所)
- Test: `tests/test_gui_subtitles.py` (新しく。決め方の関数を GUI から切り出してテストする)

**Interfaces:**
- Consumes: Task 1 の `load_subtitles`・`find_subtitle_file`。
- Produces: `subtitle_for(video: Path, choices: dict[str, Path | None]) -> Path | None` (choices に有れば、それ (None は外した)。無ければ `find_subtitle_file`)。`read_subtitles_for(video, choices, log) -> list | None` (読めなければ log に出して None)。

- [ ] **Step 1: 失敗するテストを書く**: 自動で見つける・選んだものが勝つ・外したら None・壊れたファイルはログに出して None (例外を出さない)。
- [ ] **Step 2: 失敗を確かめる**。
- [ ] **Step 3: 実装する** (ボタンと表示も)。
- [ ] **Step 4: 通るのを確かめる**: `tests/test_gui_subtitles.py` と今の GUI のテスト (`tests/test_gui*.py`) → pass。
- [ ] **Step 5: コミット**: `feat(subtitles): choose subtitles in the Windows tool`

### Task 5: ブラウザ版

**Files:**
- Modify: `web/index.html` (`accept` に `.srt,.vtt`)、`web/app.js` (選んだファイルの中の字幕を、同じ名前の動画に付ける。後から字幕だけでも付く。合う動画が無ければログ。一覧に字幕の有無)、`web/worker.js` (字幕のバイト列を Python に渡し、`load_subtitles` の cues を動画に付ける。警告をログへ)、web の翻訳
- Test: 今のブラウザ版のテスト (`tests/test_web*.py` があれば) に、名前合わせの関数のテスト。見た目は `premium-vanilla-ui` の手順で Playwright で確かめる。

**Interfaces:**
- Consumes: Task 1・2。
- `premium-vanilla-ui` の決まり (デザイン・アクセシビリティ・スマートフォン) に従う。

- [ ] **Step 1: 失敗するテストを書く** (名前合わせ: `movie.mp4` と `movie.srt` → 付く、`other.srt` → ログ、後から `movie.vtt` → 付く)。
- [ ] **Step 2: 失敗を確かめる**。
- [ ] **Step 3: 実装する**。
- [ ] **Step 4: 通るのを確かめる**: テストと、Playwright で字幕を付けた一覧の見た目 (デスクトップとスマートフォンの幅)。
- [ ] **Step 5: コミット**: `feat(subtitles): subtitles in the web version`

### Task 6: 説明と全体のテスト

**Files:**
- Modify: `README.md` (構想の表の字幕を「実装済み (ブロック)」、コマンドの表に `/badapple:subtitles`、変換のところに字幕の置き方)、`TODO.md` の P3-2 (字幕は済み、音声トラックは残る)、`docs/` の使い方 (字幕の節)

- [ ] **Step 1: 説明を書く**。
- [ ] **Step 2: 全体のテスト**: `python -X utf8 -m pytest -q -p no:cacheprovider tests` → 落ちるのは前からの `test_converter_inputs.py::test_a_damaged_video_fails_quickly_instead_of_hanging` だけ。
- [ ] **Step 3: コミット**: `docs(subtitles): how to add subtitles`
