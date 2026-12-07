# スクリーンシステム Phase 3 複数人での同期: 設計

- 日付: 2026-12-05
- 種類: 一部は実装済み。残りの設計。
- TODO: [TODO.md の「スクリーンシステムの次の段階」](../../../TODO.md)、[docs/SCREEN_SYSTEM.md の 5・6 章](../../SCREEN_SYSTEM.md)

## TODO の項目と、今の状態

| 項目 | 状態 | 場所 |
|---|---|---|
| 操作の権限 (置いた人・オペレーターだけ) | **済み** (v6.41.x、#198。CHANGELOG.md) | `ScreenSession.ownerId`・`ownerName` (`screen_system.js:128`)、`canControlScreen` (`main.js:4552`) |
| 途中で入った人の音 | **済み** (チャンクの始まりから 1 秒以内なら鳴らし、それ以外は次の境目から) | `playCurrentChunkFor` (`main.js:1673`)、スクリーンは `main.js:4763` |
| 距離での音量の減衰 | 未実装 | 今は 48 ブロック以内の人に、その人の位置で同じ音量で鳴らす (`main.js:3864` `playSoundTo`) |
| 人ごとの音量 | 未実装 | — |

TODO の文は「`ScreenSession` に `owner` を足す」と書くが、これは済んでいる (TODO.md の更新が要る)。

## 目的と理由

- 同じワールドに複数のスクリーンがあると、48 ブロック以内の音がどれも同じ大きさで重なる。近い画面の音が大きく、遠い画面の音が小さい方が自然。
- 操作できない人 (持ち主でない人) は、音量を変えられない。うるさいと感じた人が自分の分だけ下げられるとよい。字幕は人ごとに止められる (`/<接頭辞>:subtitles`、だれでも使える) ので、同じ作りにできる。

## ゴール・やらないこと

- ゴール: 距離で音量が下がる。人ごとに、自分に聞こえるスクリーンの音量を 0〜100% で決められる。
- やらないこと: 再生中のチャンクの音量を途中で変えること (Script API で鳴っている音の音量を変える方法を使わない。下の案 B を参照)。画面ごとの人ごとの音量 (人ごとの音量は全部のスクリーンにかかる 1 つの値)。

## 距離での減衰

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | チャンクを鳴らすときに、人ごとに画面の中心からの距離 d を測り、音量を `volume × falloff(d)` にする。`falloff` は 8 ブロック以内で 1、48 ブロックで 0 へ直線に下がる。その人の位置で鳴らすのは今と同じ | モックのテストで確かめられる。今の作りの小さな変更 | 音量はチャンク (10 秒) の始まりで決まる。チャンクの途中で歩いても変わらない |
| B | 画面の中心の位置で鳴らし、音の定義 (`sound_definitions.json`) の `min_distance`・`max_distance` でゲームに減らさせる | 歩くと続けて変わる。左右の向きも付く | ゲームの中の減り方が実機でしか分からない。音の種類 (`category: "ui"`、`pack_builder.py:363`) で減り方が違うかも未確認。コマンドの画面 (同じ音の ID を、その人の位置で鳴らす) にも定義が効く |

A を勧めます。B は、A を入れた後に「歩いても変わらないのが気になる」という声が出たら、実機で 1 回確かめてから考えます。

音の定義の `min_distance`・`max_distance` の意味は公式の説明で確かめた (Microsoft Learn の [Introduction to Sounds](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/Documents/IntroductionToSound.md)、Context7 で 2026-12-05)。実機の動きは未確認。

### 設計 (案 A)

- `screen_system.js` (Minecraft を import しない所) に純粋な関数を足す: `audioFalloff(distance, inner = 8, outer = SCREEN_AUDIO_RANGE) -> number` (0〜1)。`distance <= inner` で 1、`distance >= outer` で 0、その間は直線。
- `main.js` の `BlockScreenRenderer.playSoundTo(player, trackId, volume)` で、`volume × audioFalloff(距離) × personalVolume(player)` にする。0 なら鳴らさない (今の範囲の外と同じ扱い)。
- 8 ブロックと直線は、置いた画面の大きさに関係なく同じ (目安。実機で聞いて決める。あなたが決めること)。

## 人ごとの音量

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 字幕と同じ作り: コマンド `/<接頭辞>:myvolume <0-100>` (だれでも使える) と、プレイヤーの動的プロパティ `<接頭辞>:screen_volume`。持ち主でない人がスクリーンを使ったときに出る知らせの代わりに、「自分の音量」だけの小さな操作画面を開く | コマンドを知らなくても、ブロックを使えば変えられる | 操作画面が 1 つ増える |
| B | コマンドだけ | 作るものが少ない | 気づかれにくい |

A を勧めます。

### 設計 (案 A)

- `main.js`:
  - `const SCREEN_VOLUME_PROPERTY = \`${EVENT_NAMESPACE}:screen_volume\``、`personalVolume(player) -> number` (0〜1、無ければ 1、不正な値なら 1)。
  - コマンド `myvolume` を `registerCustomCommands` に足す (権限はだれでも。`subtitles` と同じ)。値なしなら今の値を知らせる。
  - スクリーンの使用 (`main.js:4542` の `canControlScreen` が偽のとき): 持ち主の知らせ (`screen.not_yours`) を出したうえで、`screenUi` の「自分の音量」の画面 (スライダー 1 つ) を開く。
  - 変えたときは、次のチャンクから効く (今鳴っているチャンクは変えない) と知らせる。
- `screen_ui.js`: `showPersonalVolume(player, current)` (ModalFormData のスライダー 0〜100)。
- 文言 (10 言語): `screen.my_volume`・`screen.my_volume_set`・`screen.my_volume_next_chunk`・コマンドの使い方。
- コマンドの画面 (`setup` の画面) にも同じ人ごとの音量をかけるか: かける (`VideoPlayer` の `player.playSound` の 2 か所、`main.js:1683`・`:1751`)。字幕の止め方が両方に効くのと合わせる。

## テスト

- `tests/js/screen_system_test.mjs`: `audioFalloff` の境目 (0・8・28・48・60 ブロック)。
- `tests/test_screen_block.py` (モックの Minecraft):
  - 画面から 4・28・47・49 ブロックの 4 人に、チャンクの音量が 1・0.5・約 0.03・鳴らない の順で渡る。
  - `myvolume 50` の人には半分の音量。値なし・範囲外・数でない値の知らせ。
  - 持ち主でない人がブロックを使うと、「自分の音量」の画面が開き、スクリーンの操作画面は開かない。
  - 保存: 動的プロパティが無い人・壊れた値の人は 1。
- 既存の音の範囲のテスト (48 ブロック) はそのまま通る。

## 守ること

- ひとりで遊ぶとき・近くで聞くときの音は今と同じ (8 ブロック以内は 1)。
- 新しいコマンドは、オペレーターでなくても使える (字幕と同じ)。他の人の音量は変えられない。

## 完了条件

- 上のテストが通る。
- 2 人の実機で、距離で音量が変わること・自分の音量が自分にだけ効くことを確かめる ([Phase 6 の設計](2026-12-05-screen-phase6-device-check-design.md) の 7.8 に足す)。

## あなたが決めること

1. 減衰の形 (8 ブロックまで 1、48 で 0 の直線) でよいか。
2. コマンドの名前 (`myvolume`)。
3. コマンドの画面にも人ごとの音量をかけるか (勧める: かける)。

## 未確認

- 実機での聞こえ方 (チャンクの途中で歩いたときの違和感)。
- 案 B のゲームの中の減り方。
