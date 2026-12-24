# Project Status — Block & Image Video Player for Minecraft Bedrock Edition

今の実装と、確かめた範囲をまとめたものです。2026-11-15 に、v6.37.1 (`3234c68`) のコードと照らし合わせて書き直し、2026-12-24 に、画像モードの時計と音、v6.48.0 の機能の行を今のコードと実機の記録に合わせました。

- 版ごとの変更は [CHANGELOG.md](CHANGELOG.md)、今後の計画は [TODO.md](TODO.md) にあります。
- 端末ごとの状況は [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md)、既知の問題は [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) にあります。

## 1. 概要

動画を Minecraft 統合版のアドオン (`.mcaddon`、ビヘイビアーパックとリソースパック) に変換して、ゲーム内で再生するツールとアドオンです。

- **最新バージョン**: `v6.48.1` (版の唯一の管理場所は `pack_metadata.py` の `PACK_VERSION`)
- **アドオン**:
  - `@minecraft/server` 2.6.0 / `@minecraft/server-ui` 2.0.0 (安定版の API だけ)
  - `min_engine_version` 1.26.10
  - ブラウザ版だけは、1.21.80〜1.26.0 向けに Script API 1.x のアドオンも作れる (`legacy_target.py`。実機では未確認)
- **変換ツール**: 3 種類
  - Windows の EXE (Python 不要、FFmpeg 9.1 を同梱。v6.44.0 までは FFmpeg が別に必要)
  - Python 3.12+ の GUI・CLI (PyTorch があれば CUDA / ROCm / DirectML)
  - ブラウザ版 (Pyodide。同じ `convert.py`・`mvcodec` を動かす。CPU だけ)

状態の記号: ✅ 実機で確認 (端末と Minecraft の版つき) / 🧪 自動テストだけ / ⚠️ 未検証 / ❌ 未実装。

## 2. 再生 (アドオン)

### ブロックモード (`main.js`・`codec.js`)

| 機能 | 状態 | メモ |
|---|---|---|
| 平面のスクリーン (床置き・`setup wall`・`setup face`・`setup align`) | ✅ | Windows 11。v6.36.0 で床から壁への置き直しを確認 |
| 立体 (relief / extrude / inflate / MagicaVoxel `.vox`)・2.5D | ✅ | Windows 11 (v6.0.0・v6.18.0 の録画) |
| 視点に合わせただまし絵・背景の映像・MMD | ✅ | Windows 11 (利用者、v6.20〜v6.27)。正しく見えるのは 1 人だけ |
| 音声 (10 秒のチャンク、プレイヤーごとに `playSound`) | ✅ | Windows 11。ふつうの再生の音と映像のずれは約 0.1 秒以内 (2026-12-24、1.26.71、音量計で測った)。途中で入った人には、チャンクの頭から 1 秒以内なら鳴らす |
| 一時停止・停止・シーク・再開・音量の変更のときの音 | ✅ ⚠️ | 実機で見つかった不具合 (止めても鳴り続ける・遅れて鳴る) を v6.48.1 で直し、PC の実機で確かめた (2026-12-24、docs/TESTING.md の 13.8〜13.13)。同じ動画を 2 つの画面で流して片方を止めたときの遅れと、ビデオスクリーンの始まりの約 0.3 秒の遅れが残る。再開は区切りの頭へ最大 10 秒戻り、シークの後は次の区切りまで無音 |
| 一時停止・再開・シーク・動画の切り替え・停止とクリア | ✅ 🧪 | モックで毎回確認。実機は v6.5.0・v6.32.1 の修正時 |
| リモコン (コンパス、`ActionFormData` / `ModalFormData`) | ✅ | 音量・シーク・動画リスト・目の前に置く |
| チート無しの独自のコマンド (`/<接頭辞>:setup` など) | ✅ | 2026-11-01 に利用者が確認。`/scriptevent` も使える |
| 常時読み込み (TickingAreaManager、このパックの枠) | ✅ | ワールドを開き直したら、再生の前に登録し直す |
| 描画方式の自動選択 (`fillBlocks` の箱・`ListBlockVolume`・1 個ずつ) と `bench`・`stats` | ✅ | 1 tick の上限は 4000 ブロック・30 ms (`MAX_BLOCKS_PER_TICK`・`TICK_TIME_BUDGET_MS`) |
| ゲーム内の表示の 10 言語 | ✅ 🧪 | プレイヤーごとのゲームの言語で表示 |
| 複数のスクリーンの同時再生 | ✅ | スクリーンブロック (v6.41.0) は 16 個まで置けて、4 個まで同時に再生。PC で 3 つの同時再生を確かめた (TESTING.md の 7.4)。コマンドの `setup` は前の画面を片付けて 1 つにする (`activePlayers.clear()`。例外は、だまし絵の背景の映像だけ) |
| 複数人 | 🧪 ⚠️ | ブロックは全員に同じに見える。音は人ごと。実機の複数人は未検証 |
| 長時間の再生 (メモリ・TPS) | ⚠️ | 未計測 |

### 画像モード (`image_mode/image_main.js`)

| 機能 | 状態 | メモ |
|---|---|---|
| アトラスのテクスチャを板状のエンティティに表示 (方式 A)、30 fps | ✅ | Windows 11 / Minecraft v26.63 (v6.36.0〜v6.37.1) |
| 夜でも暗くしない (`--lighting bright`、既定) | ✅ | v6.37.0 |
| 再生の最初から正面を向く | ✅ | v6.37.1 で修正 |
| 音声 (4 秒のチャンク) | ✅ 🧪 | シークと再開は 4 秒の区切りの頭にそろえ、すぐに鳴らす (v6.38.0 から。PC の実機でも動いた (2026-12-24)。鳴るまでの時間は測っていない)。途中で入った人は、次の区切りから聞こえる |
| リモコン (時計)・`play`・`volume`・`stats`・`setup face/wall/align`・10 言語 | ✅ | v6.36.0 |
| ブロックモードと 1 つのファイルにまとめる | ✅ | v6.36.0 |
| 再生位置の数え方 | 🧪 | 実時間 (`Date.now()` の差) で数える (v6.38.0 から)。模擬では、TPS 10 のときの映像と音声のずれの最大が 1.17 秒から 0.17 秒に減った。実機では測っていない (TODO P0-2) |
| 方式 C (自作マテリアル、`--method c`) | 🧪 | 既定では入れない。将来の更新で壊れるリスクがある |
| 予算 (Tier 2 = 225 MB / Tier 5 = 800 MB) を超えたときのスマートフォンの動き | ⚠️ | PC では 872 MB でも読み込めた |
| 複数の画面 | ✅ | コマンドの `setup` の画面は 1 つ (状態はワールドで 1 つ)。スクリーンブロック (`<接頭辞>_img:video_screen`、v6.46.0) は 16 個まで置けて、4 個まで同時に再生。PC で 4 つの同時再生の TPS は 20.0 (2026-12-08) |

### v6.43.0 で足したもの

| 機能 | 状態 | メモ |
|---|---|---|
| 撮影用のカメラ (`/<接頭辞>:film`、画像モードは `/<接頭辞>_img:film`) | ✅ | Windows 11 の PC・Minecraft 1.26.65 で確かめた (2026-11-30)。止めると視点が戻る・`film 1 3`・画像モードも |
| スクリーンのコマンド (`/<接頭辞>:screen`・スコアボード・終わったときのコマンド) | ✅ | Windows 11 の PC・Minecraft 1.26.65 で確かめた (2026-11-30)。screen・screennear・screenall・screenset ([docs/SCREEN_COMMANDS.md](docs/SCREEN_COMMANDS.md)) |
| プレイリスト (スクリーンブロック) | ✅ | Windows 11 の PC・Minecraft 1.26.65 で確かめた (2026-11-30) (2 本を続けて再生・`_item`・`_ends`) |
| 字幕 (.srt・.vtt を actionbar に) | ✅ | Windows 11 の PC・Minecraft 1.26.65 で確かめた (2026-11-30) (壁の画面・スクリーンブロック・`subtitles off`) ([docs/SUBTITLES.md](docs/SUBTITLES.md)) |
| MMD の見せ方を選ぶ・描いた見せ場を画像モードに入れる (Windows 版) | 🧪 | 描いた動画のサブパックは PC の実機で確かめた記録がある (docs/TESTING.md の v6.42.0)。Windows 版の画面からの組み立ては自動テストだけ |
| プレビューの動画を書き出す (Windows 版) | 🧪 | 自動テストだけ |

### v6.45.0・v6.46.0 で足したもの

| 機能 | 状態 | メモ |
|---|---|---|
| プロジェクター (`<接頭辞>:projector`、v6.46.0) | ✅ | Windows 11 の PC・Minecraft 1.26.65 で確かめた (2026-12-08)。柱の上と地面に置いて、壁に 128 × 128 の画面を作って再生。v6.48.0 の新しい形でも確かめた (2026-12-23、1.26.71)。レンズは映す壁の方を向く。レシピも確かめた (2026-12-24、1.26.71) |
| 画像モードのスクリーンブロック (`<接頭辞>_img:video_screen`、v6.46.0) | ✅ | Windows 11 の PC・Minecraft 1.26.65 で確かめた (2026-12-08)。画面がブロックの上に、置いた人の方を向いて立つ。4 つの同時再生で TPS 20.0、5 つ目は断る |
| スクリーンブロックの音を距離で小さく (8〜48 ブロック)・人ごとの音量 (`myvolume`、v6.46.0) | 🧪 ✅ | `myvolume` の知らせは PC の実機で確かめた (2026-12-08)。音の大きさは耳で確かめていない。2 人は未確認。画像モードには `myvolume` が無い |
| ビデオスクリーンのサバイバルのレシピ (v6.45.0) | ✅ | Windows 11 の PC で確かめた (v6.45.0 のリリースの後、2026-12-06。[TESTING.md](docs/TESTING.md) の 4 の記録)。プロジェクターとモニターのレシピも確かめた (2026-12-24) |
| URL から動画を追加 (Windows 版・ブラウザ版、v6.46.0) | 🧪 | 偽のサーバーと、この PC の手元のサーバーからの取得まで。実際のサイトからは未確認 |

### v6.48.0 で足したもの

実機の ✅ は、Windows 11 の PC・Minecraft 1.26.71 だけ (2026-12-23、[docs/TESTING.md](docs/TESTING.md) の 10〜12 章)。スマートフォン・ゲーム機・2 人以上は未確認。

| 機能 | 状態 | メモ |
|---|---|---|
| レッドストーンで再生・一時停止 (スクリーンブロック、両方のモード) | ✅ | 新しく置いたスクリーンは「信号がある間だけ再生」。ブロックの定義の `format_version` は 1.26.0。リピーター越しは試していない |
| 画面の色に合わせた光・粒・位置のある音 (両方のモード) | ✅ | 既定はオフ。立体の画面の粒は自動テストだけ |
| 時刻のコマンド (`cue`)・スクリプトイベント `<接頭辞>:event` | ✅ | `cue` の登録はブロックモードだけ |
| 重さの調整 (`quality`)・時計の合わせ直し・`sync` (ブロックモード) | ✅ ⚠️ | 既定は `auto`。`off` で前の版と同じ。PC ではコマンドが通ることと、1 人での `sync` だけ。小さい端末で軽くなるかは未確認 |
| 会場 (`stage cinema\|live`)・ワールドのファイル (`.mcworld`) | ✅ | `level.dat` に `NetworkVersion` は書いていない ([docs/WORLD_EXPORT.md](docs/WORLD_EXPORT.md)) |
| 画像モードの会場 (`/<接頭辞>_img:stage`) | ✅ | Windows 11 の PC・Minecraft 1.26.71 で確かめた (2026-12-23、docs/TESTING.md の 12 章)。画面は 4 倍まで自動で大きくする |
| モニターのブロック (`<接頭辞>_img:monitor`)・画像モードの大きさ 1〜4 倍 | ✅ | 同上。レシピも確かめた (2026-12-24) |
| ビデオスクリーンとプロジェクターの新しい形 (`block_models.py`) | ✅ | 同上。4 つの向き、手に持ったとき、持ち物の絵 |
| ほかのアドオン向けの部品 (`packages/minecraft-video-engine`) | ✅ | 0.1.0。ブロックモードのアドオンだけ (画像モードは知らせを送るが、操作は受けない)。npm には未公開 |
| ブラウザ版の編集 (切り出し・画面の形・字幕) | ✅ 🧪 | Windows 11 の Chromium で確かめた。ほかのブラウザは未確認 |
| ブラウザ版の人物の切り抜き | ⚠️ | 部品だけ。モデルをサイトに入れていないので選べない。本物のモデルでは未確認 |

## 3. 変換

| 機能 | 状態 | メモ |
|---|---|---|
| 予測圧縮 (`varint_rle_v6`、動き補償・タイル辞書・区間符号) | 🧪 | Python の参照デコーダと `codec.js` の往復テスト |
| 自動パレット | 🧪 | 光るブロックを除く 214 色の候補から、シーンごとに 24〜127 色。全ブロックは 220 色 |
| パターンディザ (Blue Noise)・条件付き更新・8×8 の最適化 | 🧪 | GUI とブラウザ版の既定は、自動パレット + Blue Noise。CLI の既定は 39 色・ディザなし (`convert.py` の引数の既定) |
| 平らな面のムラを減らす `--flat-areas smooth\|balance` | 🧪 ✅ | v6.37.0。CLI だけで既定は `off`。PC の実機で空と草が一様に見えることを確認。近いブロックの無い色はくすむ |
| GPU の減色 (CUDA / ROCm / DirectML) と CPU への切り替え | ✅ | AMD (DirectML) と CPU だけ確認。NVIDIA・Intel は未検証 |
| 自動パレットを速く計算する (`--palette-priority speed`) | 🧪 | v6.47.0。既定は `size` (今までと同じ出力)。30 秒の動画 (128×72) で変換が 8.4〜8.8 秒から 5.7 秒、frames.js は 21% 大きくなった |
| MMD を GPU で速く作る (試験的。描いた動画を wgpu で描く・姿勢をまとめて計算する) | 🧪 | v6.47.0。CPU との SSIM・PSNR の比べなどの自動テストと、作者の PC (Radeon RX 9070 XT) での 5 秒の 720p の計測だけ ([docs/PERFORMANCE.md](docs/PERFORMANCE.md) の 7 章)。GPU で作ったアドオンのゲームの中での見た目は未確認。GPU の無い PC で CPU に切り替わることは、自動テストと GitHub の Windows (GPU なし) での EXE の自己診断だけ |
| 画像モードの変換 (`convert_image_mode.py`) | ✅ | 予算に合わせた優先 (`--priority`)、area 縮小、`--snap`、`--png-optimize`。ブラウザ版はブロックモードのコマの大きさのまま |
| 立体の入力 (relief など・`.vox`・MMD・AI の人物の切り抜き・深度動画) | ✅ 🧪 | KNOWN_ISSUES に限界を記載。音声が映像より短い動画での切り抜きの不具合は未修正 |
| はじめてガイド・できあがりのプレビュー | ✅ | Windows 版 |
| ブラウザ版 (10 言語、カメラ、MMD、OGG の音声) | ✅ 🧪 | Chromium と Node の Pyodide で CI。iPhone の音声の不具合は v6.29.1 で修正 |
| 利用数の計測 | ✅ | ブラウザ版だけ、GoatCounter で回数と言語 (個人は特定しない) |

## 4. 端末

| 環境 | 状態 |
|---|---|
| Windows 11 (統合版) | ✅ 作者の PC / Minecraft v26.63 (v6.36.0〜v6.37.1) |
| Windows 10・Android・iOS・BDS・Realms・Xbox・PlayStation・Switch | ⚠️ 未検証 (安定版の API だけなので動く想定) |
| 変換ツール: Windows 11 (EXE・Python 3.12、AMD DirectML・CPU) | ✅ |
| 変換ツール: Linux (CLI) | 🧪 CI |
| 変換ツール: macOS・NVIDIA・Intel・Windows 10 | ⚠️ |

## 5. 主な課題

優先度と完了条件は [TODO.md](TODO.md) にあります。

1. 文書の版と色数のずれは CI が見つける (P0-1) が、文の中身が古くなったことは見つけられない。
2. 画像モードの時計 (P0-2) とシークの後の音 (P0-3) は直したが、実機で測っていない。
3. 実機の確認が Windows の 1 台だけ。両方のモードの 10 分のチェック (P0-5) は、まだ一度も記録していない (P1-1〜P1-3 も)。
4. 長時間の再生のメモリが未計測 (P0-6)。

## 6. 主なファイル

```
.
├── convert.py               ブロックモードの変換 CLI (2 パス・ストリーミング、GPU / CPU)
├── convert_image_mode.py    画像モードの変換 CLI
├── mvcodec/                 パレット・減色・符号化・Python の参照デコーダ・AI の切り抜き
├── image_mode/              画像モード (アトラス・予算・リソースパック・image_main.js・SPEC.md)
├── main.js / codec.js       ブロックモードの再生スクリプトと、Minecraft に依存しないデコーダ
├── manifest.json            ビヘイビアーパックのマニフェストのひな形
├── pack_builder.py          .mcaddon の組み立て
├── pack_metadata.py         版と更新履歴の唯一の管理場所
├── video_player_gui.py      Windows 版の GUI (gui_wizard.py ははじめてガイド)
├── web/                     ブラウザ版 (Pyodide)
├── legacy_target.py         Script API 1.x 向けの書き換え (ブラウザ版)
├── build_standalone.py      EXE のビルド (PyInstaller)
├── benchmark/               画質・容量・速さの計測
├── tests/                   pytest と Node のモック (tests/js/minecraft_mock)
├── docs/                    対応環境・既知の問題・テスト・リリース・研究の記録
└── .github/workflows/       CI・リリース・GitHub Pages・週 1 回の実映像の計測
```
