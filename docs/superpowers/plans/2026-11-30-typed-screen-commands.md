# 数を数として受けるコマンド (film・screen) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `/<ns>:film`・`/<ns>_img:film` の数を Float で受け、`/<ns>:screen` を値の種類で 4 つのコマンドに分けて、数を Integer・Float で受ける。

**Architecture:** 新しいコマンドは引数を今の文字の形 (`3 list play 2`) に組み立て、今の `runScreenCommand(message, player, sourceBlock)` に渡す。モックの Minecraft はゲームと同じく引数の型を確かめ、型にした値を callback に渡す。

**Tech Stack:** Script API の custom commands (`@minecraft/server` 2.x)、Node のモック (tests/js/minecraft_mock)、pytest。

**Spec:** docs/superpowers/specs/2026-11-30-typed-screen-commands-design.md

## Global Constraints

- コマンド名: `<ns>:screen`・`<ns>:screennear`・`<ns>:screenall`・`<ns>:screenset`。操作の名前: play pause stop info next prev loop seek volume list listplay listremove listclear (数の側)、select listadd onend loop (screenset)。
- 番号・操作は mandatoryParameters。数は optional の Float。screenset の値は mandatory の String。
- `/scriptevent <ns>:screen …` の書き方と処理は変えない。
- 権限は今と同じ GameDirectors、cheatsRequired: false。

## Review Focus

- `listplay 2.5`・`screen 0 play`・`screen 99 play`: 今と同じ使い方の知らせ・「スクリーンが無い」の知らせ (Task 2 のテストに入れる)。
- `screenset 1 onend "say 10"` (値に数を含む引用符の文字): そのまま登録される (Task 2)。
- `volume 50.0`: 50 として受ける (Task 2)。
- コマンドブロックからの `screennear` (sourceBlock が origin): 今の near と同じスクリーンを選ぶ (Task 2)。
- `film 1` (秒を省く): 今と同じ既定の秒 (Task 1)。

---

### Task 1: モックで引数の型を確かめ、film を Float にする

**Files:**
- Modify: `tests/js/minecraft_mock/server.js` (`checkArguments` を、型にした値を返す `parseArguments(entry, name, args)` にする。runCustomCommand・runCustomCommandFrom はその値を callback に渡す)
- Modify: `main.js` (CUSTOM_COMMANDS の film を "numbers" に。`[速さ, 秒]` の 2 つの Float)
- Modify: `image_mode/image_main.js` (COMMANDS の film を "numbers" に。`parametersFor` に "numbers")
- Test: `tests/test_custom_commands.py`・`tests/test_film_block.py`・`tests/test_film_image.py`

- [ ] **Step 1: 失敗するテスト**: モックが `/badapple:screen 1 info` (String に `1`) を構文エラーにする (`test_a_bare_number_in_a_text_argument_is_a_syntax_error`)。`/badapple:film 1 5` が通り、film の登録の引数が `[Float, Float]` (`test_film_takes_numbers`)。画像モードの film の登録が Float 2 つ。
- [ ] **Step 2: 走らせて失敗を確かめる** (`python -m pytest -q tests/test_custom_commands.py tests/test_film_block.py tests/test_film_image.py`)
- [ ] **Step 3: 実装**: parseArguments の規則 — mandatory を省けば構文エラー。Integer は `/^-?\d+$/`、Float は `/^-?\d+(\.\d+)?$/` で Number にする。Enum は登録した語だけ。String は `/^[-+#%]/`・`/^\d+(\.\d+)?$/`・数字で始まって英字が続かない語を構文エラー (空白を含む語は引用符で囲んだものとして通す)。
- [ ] **Step 4: 通るのを確かめる** (同じコマンド)
- [ ] **Step 5: Commit**

### Task 2: screen を 4 つのコマンドに分ける

**Interfaces:** Consumes Task 1 の型にした値。Produces `screenCommandText(target: string, action: string, value?: number|string) -> string` (main.js、例 `("3","listplay",2) -> "3 list play 2"`)。

**Files:**
- Modify: `main.js` (`registerCustomCommands` の screen の登録を 4 つに。enum `<ns>:screen_action` (数の側の操作)・`<ns>:screen_set_action` (select listadd onend loop))
- Modify: `locales/*.json` の `addon.screen.command_usage` (10 言語。新しい 4 つの書き方)
- Test: `tests/test_screen_commands.py` (cmd を新しいコマンドに書き換える)・`tests/test_custom_commands.py`

- [ ] **Step 1: 失敗するテスト**: test_screen_commands の cmd() を新しいコマンドの呼び方に書き換え (`cmd("1","seek","1.5")` → `{"command":"badapple:screen","args":["1","seek","1.5"]}`、`list add b` → `screenset 1 listadd b`、near → screennear、all → screenall)。Review Focus の 5 件を足す。
- [ ] **Step 2: 走らせて失敗を確かめる** (`python -m pytest -q tests/test_screen_commands.py tests/test_custom_commands.py`)
- [ ] **Step 3: 実装** (screenCommandText で組み立てて runScreenCommand へ。screennear・screenall は target に "near"・"all")
- [ ] **Step 4: 通るのを確かめる** + `python -m pytest -q tests/test_i18n.py tests/test_screen_block.py`
- [ ] **Step 5: Commit**

### Task 3: 文書と全体のテスト

**Files:** `docs/SCREEN_COMMANDS.md`・`README.md` (コマンドの表)・`CHANGELOG.md` (未リリースのスクリーンのコマンドの書き方、直したこと)・`docs/KNOWN_ISSUES.md` (数だけの動画 ID は未確認)

- [ ] **Step 1: 文書を直す** (`rg -n "screen <|:screen " docs README.md CHANGELOG.md` に古い書き方が残らない)
- [ ] **Step 2: 全体のテスト** (`python -m pytest -q --deselect tests/test_converter_inputs.py::test_a_damaged_video_fails_quickly_instead_of_hanging`、失敗 0)
- [ ] **Step 3: Commit、push**
- [ ] **Step 4: 実機 (1.26.65)**: film 1 3・screen 1 seek 30・screen 1 volume 50・screenset 1 select qa_a・screennear play・screenall stop
