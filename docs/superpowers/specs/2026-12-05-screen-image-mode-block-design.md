# 画像モードのスクリーンブロック: 設計

- 日付: 2026-12-05
- 種類: これから作る。
- TODO: [TODO.md の「スクリーンシステムの次の段階」](../../../TODO.md) の「画像モードのスクリーンブロック」、P3-1 の画像モードの部分

## 目的と理由

ブロックモードには、スクリーンブロック (`<接頭辞>:video_screen`) で最大 16 画面・同時再生 4 画面がある (v6.41.0)。画像モードは、画面が 1 つだけで、置くのもコマンド (`setup`) だけ。画像モードは見た目がきれいで軽いので、複数の画面と置きやすさを画像モードにも広げたい。

## ゴール・やらないこと・失敗とみなすこと

- ゴール: 画像モードのパックに `<接頭辞>_img:video_screen` を足す。置くと画面ができ、リモコンの画面 (`screen_ui.js`) で動画を選び、再生・一時停止・シーク・音量・削除ができる。画面ごとに別の動画・別の再生位置。
- やらないこと:
  - 今のコマンドの画面 (`setup` で置く 1 つの画面) の動きは変えない。
  - 複数人での権限や距離の減衰の作り込み (Phase 3) はしない。ブロックモードと同じ範囲 (画面から 48 ブロック以内の人に音) にそろえるだけ。
  - プロジェクター (Phase 4) はしない。
  - MMD の人物・ガラスケース・立体 (.vox) は、この段階ではスクリーンブロックに出さない。
- 失敗とみなすこと: 今のワールド (コマンドの画面) が、更新の後に再生できなくなる。スクリーンブロックの画面を、コマンドの画面の片付け (`removeStrayScreens`) が消す。

## 制約

- 画像モードの状態は、今は 1 画面ぶんのグローバル変数 (`image_mode/image_main.js:56` の `state`) で、保存も 1 つ (`STATE_KEY`、`:28`)。
- `removeStrayScreens` (`image_mode/image_main.js:226`) は、今の画面以外のスクリーンのエンティティ (family `SCREEN_FAMILY`) をすべて消す。
- 画面は、動画と方式ごとのエンティティ (`entityType(video, method)`、`:133`) で、絵はエンティティのプロパティ (`state`・`frame`・`seq`、`:32`) をクライアントの Molang が読んで決める。エンティティごとにプロパティを持てるので、画面が複数でも絵は独立する。
- テクスチャのメモリは、動画ごとに 1 回だけ使う (同じ動画を 2 つの画面で流しても、シートは同じ)。違う動画を同時に流すと、その分メモリを使う。
- 保存は足すだけにする (古い版のワールドでも開ける)。

## 今の実装

| 部分 | 場所 |
|---|---|
| スクリーンの土台 (`ScreenSession`・`ScreenRegistry`・`PlaybackScheduler`・`ScreenManager`、レンダラーの約束 `RENDERER_CONTRACT`、`RENDERER_TYPES.IMAGE` は定義だけある) | `screen_system.js:26`、`:46`、`:111`、`:404` |
| ブロックモードのレンダラーと組み立て | `main.js:3794` の `BlockScreenRenderer`、`:4228` の `new ScreenManager` |
| 画面から 48 ブロック以内の人に音 | `main.js:3518` の `SCREEN_AUDIO_RANGE`、`:3858` |
| スクリーンブロックの定義とテクスチャ | `pack_builder.py:216` の `screen_block_files(namespace, pack_name)` |
| リモコンの画面 | `screen_ui.js` |
| 画像モードのパックに入れるスクリプト | `convert_image_mode.py:223` (entry)、`:425` (`image_main.js` を入れる) |

## 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 足すだけ: 新しい `image_mode/image_screens.js` に `ImageScreenRenderer` (画面ごとの時計・エンティティ・音) を作り、`ScreenManager` で動かす。コマンドの画面は今のまま `image_main.js` が動かす。`removeStrayScreens` は、スクリーンブロックの印 (タグ) の付いたエンティティを消さない | 今のコマンドの画面に触れる所が 1 か所だけ。古いワールドはそのまま | 時計と音の処理が、`image_main.js` と `image_screens.js` の 2 か所になる (共通の関数を切り出して減らす) |
| B | 作り直し: `image_main.js` の `state` をなくし、コマンドの画面も 1 つのセッション (`ScreenSession`) として扱う | 処理が 1 か所になる | 変更が大きい。保存の形が変わり、古いワールドの読み込みの変換が要る。P0-2・P0-3 の実機の確認をやり直すことになる |
| C | コマンドの画面だけ増やす (`setup` を何度も使えるように) | ブロックを足さない | ブロックモードと操作がそろわない。リモコンの画面が使えない |

A を勧めます。今の画面の動きを変えずに足せます。B は、A が実機で動いた後に、2 か所の処理をまとめる段階として考えます。

## 勧める案 (A) の設計

### 時計と音の共通化 (先に行う、動作は変えない)

`image_mode/image_main.js` から、状態に依らない計算を `image_mode/image_clock.js` (新規) に移す。`image_main.js` はそれを import する。
- `advancePlayMs(playMs, lastNow, now, maxTickMs) -> { playMs, uncountedMs }`
- `frameAt(video, playMs) -> number` (`currentFrame` の計算)
- `alignToChunk(video, frame, how)` (今の `:151` のまま)
- `chunkToPlay(video, playMs, playedChunk, startWindow) -> number | -1` (`updateAudio` の判定)

`tests/test_image_clock.py` と `tests/test_image_main.py` が、移した後もそのまま通ることを確かめる。

### `ImageScreenRenderer` (新規 `image_mode/image_screens.js`)

`RENDERER_CONTRACT` の関数をすべて持つ。画面ごとに持つもの: `entityId`、`videoId`、`playMs`、`lastNow`、`pausedFrame`、`playedChunk`、`volume`。

| 関数 | 中身 |
|---|---|
| `prepare(mediaId, { scale })` | 動画 (`IMAGE_VIDEOS` の id) があるか、置く場所に入るかを調べる。スクリーンのエンティティを、ブロックの前の面に出す (`entityType(video, "a")`)。タグ `<ns>:screen` と `<ns>:screen_<screenId>` を付ける。`box` はエンティティの見える範囲 (`width`・`height` は動画の `screen_width` から) |
| `play({ fromStart })` | `fromStart` なら `playMs = 0`。再開はチャンクの頭にそろえる (P0-3 と同じ) |
| `pause()` / `stop()` / `seek(seconds)` / `setVolume(volume)` | コマンドの画面と同じ決まり |
| `wantsTick()` / `tick(budget)` | 再生中なら、実時間を足し、エンティティのプロパティを書き (`SYNC_INTERVAL` ごと)、チャンクの頭で画面から 48 ブロック以内の人に音を鳴らす |
| `position()` / `duration()` / `isRunning()` | 秒で返す |
| `release({ clearBlocks })` | エンティティを消す。止める |

`ScreenManager` の組み立ては、ブロックモード (`main.js:4228`) と同じ。保存の鍵の先頭は `<ns>_img:` にし、ブロックモードのスクリーンと混ざらないようにする。`rendererType` は `RENDERER_TYPES.IMAGE`。

### コマンドの画面との境目

- `removeStrayScreens` (`image_mode/image_main.js:226`) は、タグ `<ns>:screen` を持つエンティティを消さない。変更はこの 1 行の条件だけ。
- `image_main.js` は `image_screens.js` を import し、`world.afterEvents.worldLoad` で `screenManager.restore()` を呼ぶ。

### 同時再生の上限

- 画像モードの同時再生の上限 `maxPlaying` は、違う動画の数で数える案と、画面の数で数える案がある。最初は画面の数で 4 (ブロックモードと同じ) にする。テクスチャのメモリが足りないかは、実機で確かめてから変える。

### パック

- `convert_image_mode.py`: BP に `screen_system.js`・`screen_ui.js`・`image_screens.js`・`image_clock.js` を入れる。`pack_builder.screen_block_files(namespace=<ns>_img, pack_name)` で、ブロックの定義とテクスチャを足す。ブロックの名前は `addon.screen.block_name` (既存の文言)。
- PR #230 で足したスクリーンブロックのクラフトのレシピは、画像モードのブロックにも同じものを足すかを決める (下の「あなたが決めること」)。

### 文言

- `screen_ui.js` は、翻訳の関数 `ui.tr(key)` を呼び出し側から受け取る (`screen_ui.js:9`。key は `screen.title` のように接頭辞を除いたもの)。ブロックモードでは、`locales/*.json` の `addon.screen.*` (116 個) が `.lang` に入る。
- 画像モードのパックの `.lang` は、今は `imgaddon.*` だけを `bvpimg.*` として入れる (`convert_image_mode.py:73-76`)。`addon.screen.*` も同じ `.lang` に入れ、`image_screens.js` の `ui.tr` はブロックモードと同じ鍵を引く形にする。鍵の接頭辞をどうそろえるかは、`pack_builder.py` の `.lang` の作り方に合わせて実装のときに決める。
- 新しい文言は無い見込み。画像モードで使えない動画 (MMD の人物など) を選んだときの理由が要るなら、`imgaddon.screen_media_unsupported` を足す (10 言語)。

## テスト

- `tests/js/image_screens_test.mjs` (新規、node): `ImageScreenRenderer` が `RENDERER_CONTRACT` の関数をすべて持つ。2 つの画面で別の動画・別の位置で再生し、プロパティと音が混ざらない。一時停止・シークがチャンクの頭にそろう。`release` でエンティティが消える。
- `tests/test_image_main.py` (モック): コマンドの画面を置き直したとき、タグ `<ns>:screen` のエンティティは残る。古い版のワールドの保存で、今までどおり開ける。
- `tests/test_convert_image_mode*.py`: 画像モードのパックに、スクリーンブロックの定義と 4 つのスクリプトが入る。ブロックの識別子が `<ns>_img:video_screen` で、ブロックモードの識別子と重ならない。
- 実機 (手で): PC で、スクリーンブロックを 3 つ置き、別の動画を同時に流す。コマンドの画面を置き直してもスクリーンブロックの画面が残る。保存して開き直す。

## 完了条件

- 画像モードのパックで、スクリーンブロックを置いて再生・一時停止・シーク・削除ができる (PC の実機)。
- 2 つ以上の画面が、別の動画・別の位置で同時に再生できる。
- コマンドの画面の動き (P0-2・P0-3 の確認の結果) が変わらない。
- 既存のテストがすべて通る。

## 依存・着手の条件

- Phase 6 (スクリーンブロックの実機の確認) を、ブロックモードで先に済ませる (TODO の順番)。
- P0-2・P0-3 の実機の確認が先 (時計の共通化で、確かめた動きを変えないため)。

## リスク

- 違う動画を同時に流すと、テクスチャのメモリが足りなくなる (特にスマートフォン)。
- 画面ごとに音を鳴らすので、同じ人に重なって聞こえる。

## あなたが決めること

- 案 A (足すだけ) で始めるか、B (作り直し) にするか。
- 同時再生の上限の数え方 (画面の数か、違う動画の数か)。
- 画像モードのブロックにも、クラフトのレシピを付けるか。

## 未確認

- 画像モードのエンティティを複数出したときの FPS とメモリ (実機)。
- スクリーンブロックの前の面にエンティティを合わせる位置 (実機で見て決める)。
