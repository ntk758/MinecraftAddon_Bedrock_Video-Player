# スクリーンをコマンドで操作する Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `/<接頭辞>:screen <対象> <操作> [値]` でスクリーンブロックを動かし、動画の終わりをスコアボードと登録したコマンドで地図に知らせる。

**Architecture:** 終わったときのコマンド (`onEnd`) はスクリーンの保存 (`screen_system.js` の ScreenSession) に足す。`ScreenManager` は終わり・状態の変化を 1 つの通知 (`onChange`) で外へ知らせる。`main.js` がコマンドを受け、リモコンと同じ入口 (`screenUi.act`) で操作し、通知を受けてスコアボードを書き `onEnd` を実行する。

**Tech Stack:** Bedrock Script API 2.6.0 (安定版)、Node のテスト (tests/js)、pytest で包む。

**Spec:** `docs/superpowers/specs/2026-11-29-screen-commands-design.md`

## Global Constraints

- 安定版の `@minecraft/server` 2.6.0 だけ。スコアボードは `world.scoreboard.getObjective` / `addObjective(id, id)` / `objective.setScore("screen<番号>", 値)` / `objective.removeParticipant("screen<番号>")`。restricted-execution mode では呼べないので `system.run` の中で。
- 権限は `CommandPermissionLevel.GameDirectors`、`cheatsRequired: false` (今のコマンドと同じ)。
- 状態の値: 0 idle・1 playing・2 paused・3 stopped。目的の ID は `<接頭辞>_screen` と `<接頭辞>_ends`。
- `onEnd` は 256 文字まで。
- 文言は 10 言語 (locales/*.json の `addon.*`)。英語と同じ置き換え (`%1`…) を持つ。
- push・PR・リリースはしない。

## Review Focus

1. 対象の番号が無い・`near` で近くにスクリーンが無い → 断りの文 (プレイヤー) / `console.warn` (コマンドブロック)。例外を出さない (Task 2 にテスト)。
2. `onEnd` のコマンドが失敗する (知らないコマンド) → 再生は続き、ループの次の周も動く。知らせはその人に 1 回だけ (Task 3 にテスト)。
3. 古い保存 (`onEnd` の無いスクリーン) を読み込む → そのまま読める (Task 1 にテスト)。
4. `onend` の値が長すぎる (257 文字) → 断る (Task 1・2 にテスト)。
5. 旧版向けの出力 (独自のコマンドが無い) でも `/scriptevent <接頭辞>:screen 1 play` が使える (Task 2 にテスト)。

---

### Task 1: ScreenSession の onEnd と、ScreenManager の通知

**Files:**
- Modify: `screen_system.js` (ScreenSession のフィールド・toJSON/fromJSON、ScreenManager の `setOnEnd` と `onChange`)
- Test: `tests/js/screen_system_test.mjs`

**Interfaces:**
- Produces: `session.onEnd: string | null` (保存の鍵 `onend`、無ければ null)。`MAX_ON_END_LENGTH = 256`。
- Produces: `ScreenManager.setOnEnd(screenId, command: string | null) -> {ok, session} | {ok:false, reason:"on_end_too_long"|"no_screen"}`。
- Produces: `ScreenManager.onChange = null | (event) => void`。event は `{ type: "state", session }` (play・pause・stop・setMedia・handleFinished・restore の後) と `{ type: "ended", session }` (handleFinished のたび、ループでも)、`{ type: "removed", screenId }`。

- [ ] **Step 1: 失敗するテストを書く** (`screen_system_test.mjs`):
  - `onEnd` を付けて toJSON → fromJSON で戻る。`onend` の無い古い値も読め、`onEnd === null`。257 文字は fromJSON で null。
  - `setOnEnd` で保存され、257 文字は `on_end_too_long`。null で消える。
  - `handleFinished` で `ended` が 1 回、ループでも 1 周ごとに来る。play/pause/stop で `state` が来る。remove で `removed`。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_screen_system.py -q` / Expected: FAIL
- [ ] **Step 3: 実装する**
- [ ] **Step 4: 通ることを確かめる** — 同じ / Expected: PASS
- [ ] **Step 5: コミット** `feat(screen): onEnd and change events in the screen manager`

### Task 2: `/<接頭辞>:screen` のコマンド

**Files:**
- Modify: `main.js` (CUSTOM_COMMANDS とは別に `screen` を登録: 引数は 対象 String・操作 Enum `<接頭辞>:screen_action`・値 String。`runAction` の `"screen"`。`/scriptevent` でも同じ)
- Modify: `tests/js/minecraft_mock/server.js` (`runCustomCommand` に origin を渡せるようにする: `runCustomCommandFrom({ sourceBlock: { location, dimension } , sourceType: "Block" }, name, ...args)`)、`tests/js/drive_main.mjs` (`{"command": ..., "fromBlock": {x,y,z}}`)
- Test: `tests/test_screen_commands.py` (`test_playback_control.drive` と `test_screen_block` の `choose_video`・`BLOCK` を使う)、`tests/test_custom_commands.py` の ACTIONS と登録の形

**Interfaces:**
- Consumes: Task 1 の `setOnEnd`。`screenUi.act(screenId, action, ...args)` (今あるもの: play・pause・stop・seek(秒)・volume(0〜1)・loop(bool)・select(動画 ID))。
- Produces: `screenTargets(target: string, origin: {dimensionId, location}) -> string[]` (スクリーン ID の並び。番号・`near`・`all`)。`runScreenCommand(words: string[], origin, player | null)`。

- [ ] **Step 1: 失敗するテストを書く**:
  - スクリーンを置いて動画を選ぶ → `/badapple:screen 1 pause` → 状態が paused (保存の `state`)。`play` で再生、`stop` で stopped。
  - `screen near stop` をコマンドブロック (`fromBlock` をスクリーンの近く) から → そのスクリーンが止まる。2 つのうち近いほうだけ。
  - `screen all stop` → 全部。
  - `screen 9 play` (無い番号) → `bvp.screen.error.no_screen` (プレイヤー)、例外なし。コマンドブロックからは `console.warn` だけ (メッセージは出ない)。
  - `screen 1 seek 2`・`volume 50`・`loop on`・`loop` (切り替え)・`select <ID>` が保存に出る。
  - `screen 1 onend "say done"` → 保存の `onend`。257 文字 → 断り。`onend clear` → null。
  - `screen 1 info` → `bvp.screen.info` が打った人に。
  - `/scriptevent badapple:screen 1 pause` でも同じ。
  - 登録: `badapple:screen` があり、`cheatsRequired` false、引数の型 `[String, Enum, String]`、enum `badapple:screen_action` の値の一覧。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_screen_commands.py tests/test_custom_commands.py -q` / Expected: FAIL
- [ ] **Step 3: 実装する** (コマンドの処理の中は読み取り専用なので `system.run` の中で行う。`near` は origin の位置からスクリーンの `position` までの距離。値の `on`/`off`/無し、volume は 0〜100 → 0〜1)
- [ ] **Step 4: 通ることを確かめる** — 同じ / Expected: PASS
- [ ] **Step 5: コミット** `feat(screen): /<prefix>:screen commands for command blocks`

### Task 3: スコアボードと、終わったときのコマンド

**Files:**
- Modify: `main.js` (`screenManager.onChange` で: 状態を `<ns>_screen` に、`ended` で `<ns>_ends` を +1 して `onEnd` を `system.run` の中でディメンションの `runCommand`。`removed` でその名前を消す)
- Modify: `tests/js/minecraft_mock/server.js` (`world.scoreboard`: objectives の Map、`getObjective`・`addObjective`・`setScore`・`getScore`・`removeParticipant`。`dimension.runCommand` が知らないコマンドで例外を出せるように `options.failCommands`)
- Test: `tests/test_screen_commands.py`

**Interfaces:**
- Consumes: Task 1 の `onChange`、Task 2 のコマンド。
- Produces: drive の結果に `scores: { [objective]: { [participant]: value } }`。

- [ ] **Step 1: 失敗するテストを書く**:
  - 選んで再生 → `badapple_screen` の `screen1` が 1。pause で 2、stop で 3。
  - 最後まで再生 → `badapple_ends` の `screen1` が 1。ループで 2 周 → 2。
  - `onend "setblock 5 64 95 minecraft:redstone_block"` → 終わったら commands にそのコマンドがある (ディメンションの runCommand)。ループなら 1 周ごと。
  - `onEnd` が失敗する (`failCommands`) → 再生は次の周も続き、`bvp.screen.onend_failed` は登録した人に 1 回だけ。
  - スクリーンを壊す → `screen1` のスコアが消える。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_screen_commands.py -q` / Expected: FAIL
- [ ] **Step 3: 実装する**
- [ ] **Step 4: 通ることを確かめる** — 同じ / Expected: PASS
- [ ] **Step 5: コミット** `feat(screen): scoreboard state and on-end commands`

### Task 4: 文言・説明・全体のテスト

**Files:**
- Modify: `locales/*.json` (10 言語: `addon.screen.info`・`addon.screen.onend_set`・`addon.screen.onend_cleared`・`addon.screen.onend_failed`・`addon.screen.error.on_end_too_long`・`addon.screen.command_usage`)
- Modify: `README.md` (スクリーンの節にコマンドの表と地図の例)、`docs/` に `screen_commands.md` (地図を作る人向け)
- Test: `tests/test_screen_system.py` の翻訳の検査 (main.js が使う `screen.*` が翻訳にある) がそのまま守る

- [ ] **Step 1: 失敗するテストを確かめる** — Task 2・3 で足した文の鍵が翻訳に無いと `tests/test_screen_system.py` の翻訳の検査が落ちる (Run: `python -m pytest tests/test_screen_system.py -q` / Expected: FAIL)
- [ ] **Step 2: 10 言語の文と説明を書く**
- [ ] **Step 3: 全部のテスト** — Run: `python -m pytest -q -p no:cacheprovider` / Expected: 失敗は元の枝でも落ちる `test_a_damaged_video_fails_quickly_instead_of_hanging` だけ
- [ ] **Step 4: コミット** `docs(screen): screen commands for map makers`
