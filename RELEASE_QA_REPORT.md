# リリース準備 QA の報告 (2026-11-30)

対象: Block & Image Video Player、ローカルの `main` a55c3b8 (公開中の v6.42.0 = `origin/main` dc5abcc より 63 コミット先、何も push していない)。
作業: `D:\bvp_work\wt_rcqa`、ブランチ `qa/release-readiness-2026-11` (a55c3b8 から)。push・merge・PR・タグ・GitHub への投稿はしていない。

記号: **自動で確認** = 自動テストかスクリプトで実際に動かした / **手で確認** = 組み立てた EXE・サイトを実際に操作した / **モック** = モックの Minecraft / **未確認** = 動かしていない。

---

## 1. まとめ

- **判定: NOT RELEASE READY** (14 章)。コードは RC として作れたが、(1) v6.42.0 の後の新しい機能 (撮影用のカメラ・スクリーンのコマンド・プレイリスト・字幕・MMD の見せ方) を**実機の Minecraft で 1 度も動かしていない**、(2) 63 + 11 コミットが GitHub の CI を通っていない (push していない)、(3) 版が 6.42.0 のまま、の 3 つが残る。サンプル 3 つは作り直し、モックで全部の動画を再生した。
- **直した不具合 8 件 + 文書 1 件** (うち 5 件はこの QA で新しく見つけた。D9 は最終の見直しで見つけた):
  - 🔴 **ブラウザ版の画像モードが動画から必ず失敗する** (v6.41.1〜v6.42.0 の公開中のサイトにもある回帰)。`web/worker.js`。
  - 🟠 Windows 版で、止まった画像を入れると画像モードのアドオン全体が作れない。
  - 🟠 FFmpeg が無いと、`convert.py`・EXE の `--run-converter`・`convert_image_mode.py` が FFmpeg の名前を出さずに traceback で止まる。
  - 🟡 CHANGELOG の「Unreleased」に 5 つの新機能が書かれていない (リリースノートから抜ける)。
  - open issue の #221・#222 (GUI の案内)、#186 (画像モードの名前空間の長さ)、#193 (`--stage-background`) の残り。
- **テスト**: 全体のテストは修正前 1837 件成功、修正後 **1850 件成功・失敗 0** (11 章)。新しいテスト 12 件。
- **EXE**: リリースと同じ構成 (Python 3.12 + torch-directml + onnxruntime-directml) でクリーンビルド。CLI の終了コード、日本語のパス、**AMD Radeon RX 9070 XT の DirectML で実際に変換**、GUI の起動を確かめた。
- **Web**: 組み立てたサイトを Chromium 156 で開き、平面・立体・画像モード・MMD・古い版向け・中止・壊れた入力・設定の保存を実際に変換して確かめた。外への通信は 0 件。

## 2. issue の一覧

全 64 件 (PR を除く。`gh issue list --state all --limit 1000`)。open 5 件、closed 59 件。

### open の issue

| # | 種類 | 重さ | 部分 | 再現 (今のコード) | 今の状態 | すること | 受け入れの条件 |
|---|---|---|---|---|---|---|---|
| 222 | 表示の不具合 | Low | Windows GUI | ✅ 再現 (テストで) | **直した** (eb10eaf、ローカル) | 案内をパックに入れた動画から作る | 作れずに外した動画が「再生のしかた」の `play` に出ない (`test_the_play_guide_lists_only_videos_in_the_pack`) |
| 221 | 表示の不具合 | Low | Windows GUI | ✅ 再現 | **直した** (eb10eaf、ローカル) | 画像モードだけなら `_img` の接頭辞 | できたときの文と案内が `/badapple_img:` (`test_an_image_only_build_tells_the_image_mode_commands`) |
| 193 | 入力の確かめ | Low | convert.py | ✅ 再現 (exit 0、`"stage_background": "nonexistent"`) | **直した** (b74f852、ローカル) | 変換だけではパックの中身が分からない (設計の限界)。`--view anamorphic` 無しは止め、だまし絵では「組み立てで確かめる」と知らせる。組み立て (build_addon) は前から無い ID を断る | 3 つのテスト (11 章) |
| 186 | 入力の確かめ | Medium | 画像モードの CLI | ✅ 再現 (250 文字の名前空間が通る) | **直した** (b74f852、ローカル) | 上限 36 文字 (= ブロックモードの 32 + `_img`) | 37 文字で exit 2、32 + `_img` は通る |
| 3 | 改善 | — | 自動パレット | 測り直した (下) | 開いたまま | 既定は RGB のまま。実写のベンチで決める | 実写で色差が下がり、データが増えないこと |

**#3 (OkLab の自動パレット) の見直し**: 2026-10 の結論は「候補が 39 色で、既定の 64 色だと全部が選ばれ、色空間で差が出ない」でした。今は候補が **214 色** (自動の色数は 24〜127) なので差が出ます。`benchmark/palette_bench.py` (128×72・60 コマ・CPU、合成映像 5 本 × ディザ 2 種) で測りました: 64 色では OkLab が mandelbrot・testsrc2 の ΔE2000 を **1.0〜1.5% 下げ**、ほかは同じか ±0.02 以内、MS-SSIM の差は 0.005 以内、データは −0.9〜+0.8%。127 色ではほぼ同じ。差が小さく合成映像だけなので、既定は変えていません (表は `docs/research/palette_space.md` の追記)。

### 閉じた issue の回帰の確認

59 件のうち 51 件は、番号を名指す回帰テストが `tests/` にあり、全体のテストで通った (11 章)。番号のテストが無い 8 件は、ブラウザで実際に確かめた:

| # | 内容 | 結果 |
|---|---|---|
| 170・179 | 切れた動画・止まる mp4 | ⚠️ 細工した mp4 は「この動画はブラウザで開けません」と知らせて一覧に入れない (手で確認)。途中で切れた mp4 は試していない |
| 172 | 細工した .vox で worker が止まる | ✅ 理由 (「.vox が壊れています (チャンク 'MAIN' の大きさ 0 / -1 …)」) を出して飛ばし、ほかは作る (手で確認) |
| 174 | メモリ | ⚠️ 画面側のヒープは 16.2 → 17.6 MB (1 本の作成と中止)。worker と Pyodide のメモリは測れていない。**#174 の修正が画像モードを壊していた** (4 章の D1) |
| 188 | 作っている間の追加・中止 | ✅ 作っている間はファイル欄が使えず、中止で「作る」が戻り、ダウンロードは出ない |
| 204 | 1 本の失敗で全部止まる | ✅ 壊れた .vox を飛ばし、「1 本は作れなかったので入れていません: evil」 |
| 205 | 設定が残らない | ✅ 再読み込みで、モード・画像モード・幅・高さが残った |
| 214 | 「チートを有効に」の文 | 🧪 `test_static_howto_text_does_not_ask_for_cheats` が通った |

重要な領域ごと: 切れた動画 (#155〜#157・#169・#176〜#178)・A/V (#178)・MMD の読み込み (#184・#202)・スクリーンの権限 (#198)・中止 (#196・#188)・EXE の起動と CLI (#195、`--self-check`)・不正な入力 (#158〜#168・#181〜#183・#189〜#191・#211・#212) はテストが通った。シーク・GPU の切り替え (DirectML → CPU) は 6 章の実機の確認だけで、ゲーム内のシークは未確認。

## 3. 監査: 構成の地図と機能の一覧

### 構成 (行数は `git ls-files` の中身)

| 部分 | ファイル | 行 | 役目 |
|---|---|---|---|
| `convert.py`・`convert_image_mode.py` | 2 | 2,823 | ブロックモードの変換 (MVCodec の 2 パス、立体・だまし絵・.vox) と、画像モードのアドオンの組み立て |
| `pack_builder.py`・`pack_metadata.py`・`legacy_target.py`・`subtitles.py`・`conversion_profiles.py` | 5 | 838 | .mcaddon の組み立て、版 (`PACK_VERSION` だけが版の元)、古い版向け、字幕、プリセット |
| `mvcodec/` | 31 | 11,028 | 符号化・復号、パレット、ディザ、GPU (`device.py`)、立体 (`volume.py`)、MMD (`mmd*.py`)、人物の切り抜き (`person.py`)、だまし絵 (`stage.py`)、FFmpeg と切れた動画の確かめ (`truncation.py`) |
| `image_mode/` | 14 | 4,960 | 画像モードのシート・予算・重複・ガラスケース・骨で動かす人物 (`rig*.py`)・中身の確かめ (`pack_check.py`)・ゲーム側 (`image_main.js`) |
| アドオンの JS (`main.js`・`codec.js`・`screen_system.js`・`screen_ui.js`・`film_shots.js`) | 5 | 7,631 | ゲーム内の再生、スクリーンブロック、コマンド、プレイリスト、字幕、撮影用のカメラ |
| GUI (`video_player_gui.py`・`gui_*.py`・`build_standalone.py`) | 6 | 3,533 | Windows 版の画面、はじめてガイド、MMD の画面、書き出し、EXE の組み立て |
| `web/` | 15 | 4,324 | ブラウザ版 (Pyodide で同じ `convert.py`・`pack_builder.py` を動かす) |
| `tests/` (Python)・`tests/js` | 113・19 | 23,242・3,390 | pytest、Node のモックの Minecraft (`tests/js/minecraft_mock`) |
| `.github/workflows` | 4 | 452 | ci (Linux・Windows・web)、pages、release (タグで EXE・サンプル・SHA256SUMS)、real-video-bench |

流れ: 入力 (動画・画像・.vox・.pmx+.vmd) → (MMD は `mvcodec/mmd*.py` で .vox か描いた MP4 に) → `convert.py` (FRAME_DATA の JS) または `convert_image_mode.py` (シートの PNG とエンティティ) → `pack_builder.build_addon` → .mcaddon → ゲームの `main.js` / `image_main.js`。GUI・EXE・web は同じ Python のコードを呼ぶ (web は FFmpeg の代わりにブラウザでコマを取り出す)。

### 機能の一覧と受け入れの確認

| 機能 | 受け入れの確認 | 自動 | 手で (EXE / Web) | 実機 |
|---|---|---|---|---|
| ブロックモード (平面) | 変換・組み立て・モックで最後まで再生、盤面が参照デコーダと一致 | ✅ | ✅ / ✅ | 未確認 (この QA) |
| 画像モード | `pack_check` で問題なし、エンティティと絵がそろう | ✅ | ✅ / ✅ (直した後) | 未確認 |
| ブロック + 画像の両方 | 2 つの .mcaddon (または 1 つにまとめる) | ✅ | ✅ / ✅ | 未確認 |
| 立体・.vox | relief の変換、壊れた .vox は理由を出す | ✅ | — / ✅ | 未確認 |
| MMD: 骨で動かす人物 (画像モード) | 人物が画像モードのパックに入る | ✅ | ✅ (GUI と同じ組み立て) / — | 未確認 (v6.40.0 で PC の記録あり) |
| MMD: 描いた MP4 (Rendered) | 描く・中止・再開・画像モードに入れる | ✅ | 未確認 | 未確認 (v6.42.0 で PC の記録あり) |
| MMD: ブロックモードの立体 | .vox にして変換、モックで再生 | ✅ | ✅ / ✅ | 未確認 |
| AI の切り抜き・だまし絵 | テスト (`test_anamorphic`・`test_person*`) | ✅ | 未確認 | 未確認 |
| スクリーンシステム (スクリーンブロック、権限) | テスト (`test_screen_block`・`test_muse_runtime`) | ✅ | — | 未確認 (v6.41.0 で PC の記録あり) |
| スクリーンのコマンド・プレイリスト・撮影用のカメラ・字幕 | テスト + モック | ✅ | — | **未確認** |
| setup の向き・リモコン・はじめてガイド | テスト | ✅ | 未確認 | 未確認 |
| 古い版向け (ブラウザ版) | manifest が 1.21.80・Script API 1.x | ✅ | — / ✅ | 未確認 |

## 4. 直した不具合

| ID | 重さ | 場所 | 原因 | 直し方 | テスト | コミット |
|---|---|---|---|---|---|---|
| D1 | High | `web/worker.js:228` | #174 の修正 (58eb8da、v6.41.1) で、MEMFS に写したコマをすぐ `null` にした。画像モードは後で同じコマを読む (`buildImageAddon`、worker.js:173 の `frames[0].to_bytes()`) ので、必ず `AttributeError: 'NoneType' object has no attribute 'to_bytes'`。v6.41.0 には手放す処理が無い (git で確認)。`tests/js/pyodide_smoke.mjs` は `build_files` を直接呼ぶので気づかなかった | 画像モードのときだけコマを残す | `test_the_worker_keeps_the_frames_that_image_mode_still_needs` (ソースの確かめ) + 組み立てたサイトで実際に作り、`pack_check` で問題 0 件 | 137ac7b |
| D2 | Medium | `video_player_gui.py:2024` | `_build_image_pack` が画像 (.png など) も画像モードの変換に渡し、`apply_priority` (convert_image_mode.py:662) が長さを読めず「動画の長さを読めませんでした」で全体が失敗 | 画像は画像モードから外して知らせる (10 言語の `build.image_still_skipped`) | `test_a_still_image_is_left_out_of_image_mode_and_the_rest_is_built` | 5a9e032 |
| D3 | Medium | `convert.py:1030`・`convert_image_mode.py:1571`・`mvcodec/resources.py:29` | `--ffmpeg` (既定 `ffmpeg`) を確かめずに `subprocess` で起動していた | 使うときだけ先に探し (PATH と、Windows では起動したプログラムのフォルダ)、無ければ名前とパスを出して終了コード 1 | `test_a_missing_ffmpeg_is_named_in_block_mode`・`..._in_image_mode`・`test_a_still_image_needs_no_ffmpeg`・`test_ffmpeg_is_found_beside_the_running_program` + 作り直した EXE で確認 | d62043c |
| D4 | Low (#221) | `video_player_gui.py:1925` | できたときの文を画面の接頭辞 (ブロックモード) で作っていた | 作ったパックの接頭辞を `building_guide` に入れる | `test_an_image_only_build_tells_the_image_mode_commands` | eb10eaf |
| D5 | Low (#222) | `video_player_gui.py:2193` | 案内を動画の一覧の行から作っていた | パックに入れた動画の ID から作る | `test_the_play_guide_lists_only_videos_in_the_pack` | eb10eaf |
| D6 | Low (#193) | `convert.py:739`・`convert.py:1036` | だまし絵でないと背景の指定を黙って捨てていた。変換だけでは同じパックにあるかは分からない | だまし絵でなければ止める、だまし絵なら「組み立てで確かめる」と知らせる | `test_block_mode_refuses_bad_values[extra16]`・`test_the_cli_says_the_stage_background_is_checked_in_the_pack` | b74f852 |
| D7 | Medium (#186) | `convert_image_mode.py:1378`・`mvcodec/limits.py:20` | 名前空間の長さを確かめていなかった | 36 文字まで | `test_image_mode_refuses_bad_values[extra16]`・`test_the_image_namespace_fits_the_block_prefix_with_img` | b74f852 |
| D9 | Low | `convert_image_mode.py:1571` | D3 の FFmpeg の確かめが `.vox` も動画として扱い、FFmpeg の無い PC で `.vox` だけの画像モード (FFmpeg を使わない `_build_impostor`) を止めていた。**13 章の最終の見直しで見つけた** | `.pmx` と `.vox` は確かめない | `test_a_vox_needs_no_ffmpeg` | 0bdf772 |
| D8 | Medium (文書) | `CHANGELOG.md`・`README.md` | 「Unreleased」に撮影用のカメラ・書き出し・スクリーンのコマンド・プレイリスト・MMD の見せ方が無い。ロードマップの 3 行が「新規」のまま | 書き足し、実機は未確認と書いた | `test_docs_consistency.py` | e602b41 |

調べて不具合ではなかったもの: EXE の隣の `ffmpeg.exe` はコマンドラインでも使われる (Windows は起動したプログラムのフォルダを先に探す。PATH から外して確かめた)。ブラウザ版のログに Python の traceback の全文が出るのは #173 の決まり (利用者への知らせは 1 行)。MMD の人物のシートの一辺 4092 は意図した上限 (`FIGURE_MAX_SHEET = 4096`)。

## 5. 新しい機能の受け入れ (v6.42.0 の後)

| 機能 | 自動のテスト | モック | 手で | 実機 |
|---|---|---|---|---|
| 字幕 (.srt/.vtt、actionbar) | ✅ (`test_subtitles*`・`subtitle_match.mjs`) | ✅ | — | ❌ |
| 撮影用のカメラ (`film`) | ✅ (`film_shots_test.mjs`) | ✅ | — | ❌ |
| スクリーンのコマンド・スコアボード・onend | ✅ (`screen_system_test.mjs` など) | ✅ | — | ❌ |
| プレイリスト | ✅ | ✅ | — | ❌ |
| MMD の見せ方・描いた見せ場を画像モードに | ✅ (`test_gui_mmd_rendered`) | — | ✅ (GUI と同じ組み立てで人物を画像モードへ) | ❌ (描いたサブパックは v6.42.0 で PC の記録あり) |
| プレビューの MP4 書き出し | ✅ | — | ❌ | — |

## 6. EXE

- **作り方**: `D:\bvp_work\venv_rel` (Python 3.12.15、torch 2.4.1+cpu、torch-directml 0.2.5.dev240914、onnxruntime-directml 1.24.4、numpy 2.5.4、Pillow 13.0.0、PyInstaller 6.22.3) で `build_standalone.py`。`build/`・`dist/` を消してからのクリーンビルドで 76 秒 (最初は 143 秒)、487 MB。DirectML と onnxruntime を同梱。
- **CLI** (Start-Process -Wait、手で確認):

| 呼び方 | 終了コード | 結果 |
|---|---|---|
| `--self-check` | 0 | `self-check ok (v6.42.0)` |
| `--run-converter --help`・`--run-person-split --help` | 0 | ヘルプ |
| `--fps nan` | 2 | 「--fps は有限の数にしてください」 |
| 無い入力 | 1 | FFmpeg の「No such file or directory」 |
| 日本語のフォルダとファイル名、`--device cpu` / `directml` / 既定 (auto) | 0 | 3 つの出力の SHA-256 が同じ |
| FFmpeg を PATH から外す (直す前) | 1 | `FileNotFoundError: [WinError 2]` の traceback (D3) |
| 同じ (作り直した EXE) | 1 | 「エラー: ffmpeg が見つかりません: ffmpeg (…--ffmpeg でパスを指定してください)」 |
| FFmpeg を EXE の隣だけに置く | 0 | 変換できる |

- **GPU の実機**: `--device directml` と既定で「減色デバイス: AMD Radeon RX 9070 XT (directml)」。CPU と出力が同じ。
- **GUI**: 引数なしで 3 回起動し、1.9・1.1・1.2 秒でウィンドウ「Block & Image Video Player パックビルダー」、3 秒後の working set 77.3〜77.5 MB (専有 41 MB)、閉じると終了コード 0。**ボタンを 1 つずつ押す確認はしていない** (GUI の処理は Tk を使わないテストと、`_build_pack` を画面なしで呼ぶ確認だけ)。
- **後片付け**: 4 回の変換の後、`%TEMP%` の作業フォルダと `.part` は 0。

## 7. Web

- **組み立て**: `scripts/build_web.py` と `scripts/fetch_pyodide.py --cache D:/bvp_work/pyo/node_modules/pyodide` (手元の Pyodide 0.26.4 を使い、7 ファイルとも決めた SHA-256 と一致。ダウンロードはしていない)。`nocache_server.py` で `127.0.0.1:8771`。
- **ブラウザ**: Claude のデスクトップアプリの中のブラウザ (Chromium 156、Windows 11)。ファイルは OS の選択画面ではなく、ページの中で `DataTransfer` でファイル欄に入れた (それ以外は本当の画面の処理)。

| 確かめたこと | 結果 |
|---|---|
| 平面 (音声付き mp4、64×36・10 fps) | ✅ 32.0 秒 (Pyodide の読み込みを含む)、251 KB・34 ファイル (screen_ui.js・film_shots.js・音声 1 区切り)。manifest と videos.js が読める |
| 立体 (relief) + 画像 1 枚 + 画像モード | ❌ → 直した後 ✅: 画像モード 83 KB・34 ファイル、`pack_check` 問題 0 件、テクスチャ 2 枚 (一辺 1469) |
| MMD (.pmx + .vmd) | ✅ 11 コマの立体 |
| 古い版向け | ✅ min_engine 1.21.80、`@minecraft/server` 1.19.0・`-ui` 1.2.0、スクリーンブロック無し、ファイル名 `-mc1.21.80` |
| 中止 | ✅ (2 章) |
| 壊れた mp4・細工した .vox | ✅ (2 章) |
| 設定の保存 | ✅ (2 章) |
| 通信 | ✅ 117 件の要求はすべて `127.0.0.1:8771` か `localhost:8771`。外の CDN・解析は 0 件 (このサイトは利用数を数えない設定で組み立てた) |
| メモリ | ⚠️ 画面側のヒープだけ (16.2 → 17.6 MB) |

**Windows 版との対応**: 同じ入力 (mp4・png・MMD) を GUI と同じ `_build_pack` で組み立てると、ブロックモードは 3 本とも `play_addon_mock.py` で最後まで再生 (盤面が参照デコーダと一致)。違い: (1) 画像モードに画像を入れるのはブラウザ版だけ (Windows 版は D2 で外して知らせる)、(2) ブラウザ版の MMD は画像モードに入らない (Windows 版は人物を画像モードに入れる)、(3) 描いた見せ場・AI の切り抜き・GPU は Windows 版だけ。

**ブラウザの種類**: Chromium だけ。Firefox・Safari・スマートフォンは未確認 (幅を変えた確認もしていない)。

## 8. Minecraft の実機

**実行していない。** この QA では Minecraft を起動していない (作者のワールドとアドオンの取り込みに触れるため、ユーザーが予定している「全部をまとめて 1 回の実機テスト」に回した)。モックの再生 (`play_addon_mock.py`) は実機の代わりにしない。これまでの実機の記録は `docs/TESTING.md` と `docs/COMPATIBILITY.md` のまま。

実機で見ること (最低限): `film` (視点が戻る)、`/badapple:screen` の各操作と `onend`・スコアボード、プレイリストの次へ・ループ、字幕の時間合わせと `/badapple:subtitles off`、Windows 版で作った MMD の人物 (画像モード、一辺 4092 のシート) と描いた見せ場、ブラウザ版の画像モードのアドオン (D1 の後)。

## 9. 性能 (測った数字だけ)

| 何を | 環境 | 結果 |
|---|---|---|
| EXE の変換 30 秒の動画 (640×360・30 fps → 128×72・10 fps、300 コマ) | Ryzen の PC (32 スレッド)・RX 9070 XT | CPU 4.7 秒・4.6 秒 (87.5・89.1 コマ/秒)、DirectML 7.5 秒・6.2 秒 (80.0・82.1 コマ/秒)。出力は同じ (80.6 KB)。この大きさでは CPU の方が速い |
| EXE の GUI の起動 | 同 | 1.1〜1.9 秒 (3 回) |
| GUI と同じ組み立て (mp4・png・MMD + 画像モード) | 同 | 5.7 秒 |
| ブラウザ版の 1 回の作成 (3 秒の動画、64×36) | Chromium 156 | 31.5〜32.5 秒 (毎回ほぼ同じ。Pyodide の準備を毎回含むように見える。分けて測っていない) |
| 全体のテスト | Python 3.13.14 | 修正前 268.65 秒 |
| #3 のパレット | 2 章 | |

## 10. 文書の変更

| ファイル | 変更 |
|---|---|
| `CHANGELOG.md` | Unreleased に D1〜D7 と、抜けていた 5 つの新機能、「実機では未確認」 |
| `README.md` | ロードマップの 3 行を「実装済み」に (スクリーンのコマンド・書き出し・撮影用のカメラ) |
| `docs/TESTING.md` | 8 章: この QA の確認の表 (✅/🧪/⚠️/❌) |
| `docs/KNOWN_ISSUES.md` | 実機で未確認の新機能、公開中のブラウザ版の画像モード (D1)、Windows 版の画像モードに画像が入らない、人物のシートの一辺 |
| `docs/COMPATIBILITY.md` | ブラウザ版の行 (Chromium ✅、Firefox・Safari・スマートフォン ⚠️) |
| `PROJECT_STATUS.md` | v6.42.0 の後の機能 (すべて 🧪) |
| `docs/research/palette_space.md` | #3 の測り直し |
| 版 | `pack_metadata.py` は 6.42.0 のまま (版は上げていない。リリースの前に上げる。13 章) |

## 10.1 最終の見直し (13 章のフェーズ)

修正の差分 (Python と JS) を、別のレビュー用エージェント (feature-dev:code-reviewer) に見せた。指摘は 1 件 (確度 80%): D9。確かめて正しかったので、テストを先に書いて直した (`tests/test_image_impostor.py` と `tests/test_muse_cli.py` の 77 件、画像モードの 246 件が通った)。ほかに確かめて問題なしとされた点: `needs_ffmpeg` の入力ごとの扱い、`--stage-background` のすべての呼び出し元、worker.js の変更、GUI の案内、10 言語の文。D9 は `convert_image_mode.main` だけの変更で、EXE (GUI は `build` を直接呼ぶ) とブラウザ版 (`build_files`) は通らないので、164df58 で作った RC はそのまま使える。

ARCHITECTURE.md は変えていない (7 章のスクリーンシステムまでで、新しいコマンドの章は無い。13 章)。

## 11. テストの結果

| 実行 | 結果 |
|---|---|
| 全体 (修正前、a55c3b8) | 1837 passed, 12 skipped, 1 deselected, 3 xfailed (268.65 秒) |
| 全体 (修正後、164df58) | **1850 passed, 11 skipped, 1 deselected, 3 xfailed (285.44 秒)、失敗 0** |
| 新しいテスト | 12 件 (`test_muse_cli.py` 9 (パラメータ 2 つを含む)、`test_gui_mmd_rendered.py` 2、`test_muse_web.py` 1)。1837 + 12 + Tk の 1 件 (今回は飛ばされなかった) = 1850 |

外したもの: `tests/test_converter_inputs.py::test_a_damaged_video_fails_quickly_instead_of_hanging` (前からの失敗)。
飛ばされたもの (修正後の 11 件): torch (9)・skimage (2) が Python 3.13 に無い分。修正前は Tk の 1 件 (実行の順番で `init.tcl` を読めない。前から) も飛ばされ、修正後は通った。
CI (GitHub) は動かしていない (push していない)。

## 12. セキュリティと配布

- v6.42.0..HEAD の差分に、鍵・トークン・パスワードの形の文字は無い (grep)。
- ワークフローの権限: pages は `contents: read`、release は `contents: write` (タグの時だけ)。`pull_request_target` は無い。
- 作ったアドオンの zip の名前に、絶対パス・`..`・`:` は無い。`testzip` は問題なし。
- ブラウザ版の Pyodide は同じサイトから読み、7 ファイルの SHA-256 を組み立てのときに確かめる (#175)。外への通信は無かった (7 章)。
- EXE の Pillow は 13.0.0 (requirements の下限どおり)。
- `security-review` スキルと `claude-security` の走査は実行していない (変更は入力の確かめが中心で、ファイルの扱いを広げていない)。

## 13. 残っている問題

| 重さ | 内容 | 次にすること |
|---|---|---|
| 必須 | 新しい機能を実機の Minecraft で動かしていない | 8 章の実機テスト |
| 必須 | GitHub の CI を通していない | ブランチを push して CI (ユーザーの許可が要る) |
| 必須 | 版が 6.42.0 のまま | 例えば 6.43.0 に上げ、CHANGELOG の「Unreleased」を版にする |
| High | 公開中のブラウザ版 (v6.41.1〜v6.42.0) の画像モードが壊れている | 次のリリースで直る。issue を立てるか (ユーザーの判断) |
| Medium | Windows 版の画像モードに画像を入れられない (ブラウザ版はできる) | `convert_image_mode.py` が画像を 1 コマの動画として読む |
| Low | 人物のシートの一辺が 2048 を超える (最大 4096) | 実機 (特にスマートフォン) で読めるかを記録 |
| Low | GUI のボタンを 1 つずつ押す確認をしていない | 実機テストのときに一緒に |
| Low | ARCHITECTURE.md に、スクリーンのコマンド・プレイリスト・字幕・撮影用のカメラの章が無い | 書き足す |
| Low | ブラウザ版は作るたびに約 32 秒 (Pyodide の準備も毎回に見える) | 分けて測る |

## 14. 判定 (Gates A〜F)

| ゲート | 条件 | 結果 |
|---|---|---|
| A. テスト | 全体のテストが通る (前からの 1 件を除く) | ✅ 1850 件成功・失敗 0 (GitHub の CI は未実行で F に入れる) |
| B. 重い不具合 | 直していない High・Critical が無い | ✅ (D1 は直した。公開中の版には残る) |
| C. EXE | クリーンビルド・CLI・DirectML・起動 | ✅ (GUI の全部のボタンは未確認) |
| D. Web | 各モードの実変換・中止・通信 | ✅ (Chromium だけ) |
| E. 実機 | 新しい機能を実機で確かめた | ❌ 実行していない |
| F. 配布 | CI・版・サンプル・SHA-256・文書 | ❌ CI を通していない、版が 6.42.0 (サンプル・文書・SHA-256 は ✅) |

**NOT RELEASE READY**。E と F が通っていません。E はユーザーの予定している実機テスト、F は push と CI・版の上げが要り、どれもユーザーの許可か操作が要ります。コード (A〜D) は RC として使えます。

### ローカルの RC (公開していない)

`D:\bvp_work\rc_2026-11-30\` (164df58 から。EXE は 76 秒のクリーンビルド、`--self-check` が通った)。

| ファイル | 大きさ | SHA-256 |
|---|---|---|
| `BlockVideoPlayer-v6.42.0+rc.164df58-windows-x64.zip` | 177.9 MB | `a079ee5f898f6289b9fb81ed5dc75848edc7d7d5f82a939035e4c71ef59c0600` |
| `BlockVideoPlayer-web-v6.42.0+rc.164df58.zip` (組み立てたサイト、Pyodide 入り) | 10.5 MB | `c18ef617204c5a340df14d6a16ae717b153d9e173f87cd43d5b98d87a334419a` |
| `BlockVideoPlayer-sample-v6.42.0+rc.164df58.mcaddon` | 0.6 MB | `c42e875fdc5f8305692a806188f2c1a5bf5235c2bd5958d5ce5aa4e182d02749` |
| `BlockVideoPlayer-sample-3d-v6.42.0+rc.164df58.mcaddon` | 0.7 MB | `e1bb82c01f46e034d28d07ae88afeb55f2aaa244dbcb2988e9ad530080107d79` |
| `BlockVideoPlayer-v6.42.0+rc.164df58-showcase.mcaddon` | 1.1 MB | `5f6f4715e4c290b9ce1fcae70a91d1daae3afff8af0a84707c25da5ff24269b8` |

サンプルは、ユーザーの許可を得て v6.42.0 のリリースから取ってきた 3 つ (SHA-256 がリリースの digest と一致) を、`scripts/repack_addon.py` で 164df58 のアドオンの部分にして作り直した (リリースのワークフローと同じ)。`play_addon_mock.py` で一覧に出す 10 本を最後まで再生し、すべて OK (モック。実機ではない)。

同じ値を `SHA256SUMS.txt` に書いた。名前の `v6.42.0+rc` は、manifest の版がまだ 6.42.0 だから (リリースの前に版を上げる)。

## 15. git の状態

| 場所 | 状態 |
|---|---|
| メインのチェックアウト `D:\MinecraftAddon_Bedrock_Video-Player` | `main` a55c3b8 のまま。未追跡はユーザーの 5 つ (`.dsh-docs/`、`docs/research/*_design_2026-11.md` 3 つ、`wp1_listen/`) だけで、触っていない |
| QA の worktree `D:\bvp_work\wt_rcqa` | ブランチ `qa/release-readiness-2026-11`、a55c3b8 の上に 10 コミット (修正・文書 9 + 報告 1) (26 ファイル、+321/−12。報告を除く) |
| `origin` | 何も push していない。`origin/main` は dc5abcc (v6.42.0) のまま。タグ・リリース・issue への書き込みも無し |
| そのほか | `D:\claude\.claude\launch.json` に QA 用のサーバーの設定 `web-rcqa` を 1 つ足した (ポート 8771) |

QA のコミット (古い順): eb10eaf (#221・#222)、b74f852 (#186・#193)、10247d2 (CHANGELOG)、d62043c (FFmpeg)、137ac7b (ブラウザ版の画像モード)、5a9e032 (画像と画像モード)、e602b41 (CHANGELOG・README)、164df58 (TESTING・KNOWN_ISSUES など)、4afc1d7 (この報告)、0bdf772 (D9)。

---

## 追記 (2026-11-30 夜、実機テストの後)

- **実機テスト** (Windows 11 の PC・Minecraft 1.26.65): 字幕 (壁の画面・スクリーンブロック・`subtitles off`)、撮影用のカメラ
  (止める・時間切れ・`film 1 3`、画像モードも)、スクリーンのコマンド (`screen`・`screennear`・`screenall`・`screenset`)、
  プレイリスト 2 本・終わったときのコマンド・スコアボード (`_screen`・`_item`・`_ends`)、画像モードの再生を動かした。
- **実機で見つけて直したもの**:
  - 撮影を止めても視点が戻らない (止めた直後の `camera.clear()` が直前のイーズに上書きされた) — e7fdb21
  - 数を渡すと構文エラー (String の引数に数だけの語を入れると Minecraft が受けない) — コマンドを値の種類で分けて数の型で受ける
    (b645b66・7dd80b1・0072528、設計 docs/superpowers/specs/2026-11-30-typed-screen-commands-design.md)
- **判定の更新**: 1 章の阻むもの (実機・CI・版) のうち、実機は PC で確かめ、版は 6.43.0 に上げた。GitHub の CI (PR #224) と
  main の CI が通れば、リリースの流れ (タグ → release.yml) に進む。スマートフォン・コンソールの実機、MMD の見せ方を選ぶ画面と
  動画の書き出しの実機は未確認のまま (リリースノートに書く)。
