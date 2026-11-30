# 数を数として受けるコマンド (film・screen) — 設計

日付: 2026-11-30。実機テスト (Minecraft 1.26.65) で見つけた不具合の直し方。

## 何が起きたか・なぜ直すか

独自のコマンドの引数を `CustomCommandParamType.String` で受けていたので、数だけの語が構文エラーになった。
実機で確かめた語: `1`・`50`・`1.5`・`-5`・`#1`・`50%` は構文エラー、`10s`・`s1`・`near`・`"1"` (引用符) は通る。
このため、ドキュメントどおりの `/<ns>:film 1 3`・`/<ns>:screen 1 info`・`seek 10`・`volume 50`・`list play 2` が使えなかった。
モックの Minecraft は引数をただの文字として渡していたので、自動のテストでは見つからなかった。

Minecraft の引数の型は 1 つの位置に 1 つ (String・Integer・Float・Enum など。文字と数のどちらでもよい型は無い)。
地図を作る人がコマンドブロックに打つものなので、数は数の型で受け、打ち間違いは Minecraft の入力の段階で分かるようにする。

## 方針 (ユーザーが選んだ案 1: 値の種類でコマンドを分け、数は数の型にする)

考えた案:
1. **値の種類でコマンドを分ける** (選んだ): 数は Integer・Float で受ける。入力の候補が出て、打ち間違いはその場でエラー。覚えるコマンドが 4 つになる。
2. 1 つのコマンドのまま、数の前後に文字を付ける (`s3`・`30s`・`50v`): 変更は小さいが、書き方の決まりを覚える必要があり、型は付かない。
3. 数を引用符で囲む (`"10"`): コードはほぼそのままだが、打つのが面倒。

## コマンド

| コマンド | 引数 | 操作 |
|---|---|---|
| `/<ns>:film` | `[速さ: Float] [秒: Float]` | (今までどおり) |
| `/<ns>_img:film` | `[速さ: Float] [秒: Float]` | (画像モード。今までどおり) |
| `/<ns>:screen` | `<番号: Integer> <操作: Enum> [数: Float]` | play・pause・stop・info・next・prev・loop (切り替え)・seek 秒・volume 0-100・list (見せる)・listplay [番号]・listremove 番号・listclear |
| `/<ns>:screennear` | `<操作: Enum> [数: Float]` | screen と同じ操作を、打った所 (コマンドブロック) に一番近いスクリーンへ |
| `/<ns>:screenall` | `<操作: Enum> [数: Float]` | screen と同じ操作を、すべてのスクリーンへ |
| `/<ns>:screenset` | `<番号: Integer> <操作: Enum> <値: String>` | select 動画ID・listadd 動画ID・onend "コマンド" / clear・loop on / off |

- `/scriptevent <ns>:screen <番号|near|all> <操作> [値]` は今までどおり (文字で受けるので、すべての操作が使える。チートが要る)。
- 番号は 1 から。小数の番号 (`listplay 2.5`) や範囲の外は、今と同じ「使い方」の知らせ。
- near・all で文字の値の操作 (select など) は使えない (番号で `screenset` を使う)。`screennear loop` は切り替え。

## 作り

- 新しいコマンドは、引数を今の文字の形 (`3 list play 2`・`near seek 30`・`3 onend "say hi"`) に組み立てて、今の `runScreenCommand` に渡す。処理の道は 1 本のまま (scriptevent と同じ)。
- 操作の名前 listplay・listremove・listclear・listadd は、今の `list play`・`list remove`・`list clear`・`list add` に置き換える。
- 番号・操作は mandatoryParameters (省けない)。

## テスト (先に書く)

- モックの Minecraft で、ゲームと同じように引数の型を確かめる: String は数だけの語 (`1`・`1.5`・`-5`) と `#`・`%` の付いた語を構文エラーにし、`10s` は通す。Integer・Float は数でなければ構文エラーで、数にして渡す。Enum は登録した語だけ。mandatoryParameters は省けば構文エラー。
- これで今の不具合 (film 1 3・screen 1 info) がテストで再現することを先に確かめ、新しいコマンドで通ることを確かめる。
- 画像モードのテスト (test_image_main のモック) の film も同じ。

## 文書

docs/SCREEN_COMMANDS.md・README のコマンドの表・CHANGELOG (未リリースの機能なので書き方を直す)・使い方の知らせ (`screen.command_usage`、10 言語)。

## しないこと

- ほかの String の引数 (setup の向き、`play` の動画 ID の Enum) は変えない。数だけの動画 ID が Enum で使えるかは未確認 (KNOWN_ISSUES に書く)。
- リモコン (画面の UI) は変えない。

## 確かめ方

テストを通したうえで、実機 (1.26.65) で film 1 3・screen 1 seek 30・screen 1 volume 50・screenset 1 select・screennear play・screenall stop を打つ。
