# TODO の設計をまとめて作る (2026-12-07)

ユーザーの「前まとめて作成した設計に基づいてまとめて開発して」(2026-12-07) による。設計は `docs/superpowers/specs/2026-12-05-*.md`
(一覧は `2026-12-05-todo-designs-index.md`)。各設計の「あなたが決めること」は、一覧の「勧める案」で決めた (下の「Claude の判断」)。

- ブランチ: `feat/todo-batch` (worktree `D:\bvp_work\wt_sync_tools`、origin/main 59d0adf から)。コミット・push はユーザーが頼んだときだけ
- やり方: 課題ごとにテストを先に書く (pytest は `tests/`、JS は `tests/js` か既存の模擬)。最後に全部のテスト
- 新しい動きは選んだときだけ (既定は今と同じ)。依存を足さない

## 作るもの (この順)

| # | 課題 | 作るもの | Claude の判断 |
|---|---|---|---|
| 1 | P0-2 | `scripts/make_sync_test_video.py`、`analyze_recording.py --flash/--frame-code` | 済み。案 C は入れない |
| 2 | P0-5 | `scripts/release_check_kit.py`、RELEASING.md の 6 | 案 A。ワークフローの警告 (案 B) は足さない |
| 3 | P0-6 | 画像モードの `stats` に TPS の行、30 秒ごとの `trace("stats")` (両モード)、`scripts/sample_process.py`、`scripts/analyze_content_log.py` | 案 A。BDS 用の試験パック (案 B) は作らない (trace は BDS の出力にも出るので) |
| 4 | P1-7 | `traffic_report.py --usage-row` | 作る |
| 5 | P2-2 | `benchmark/dither_view_bench.py --rank-only` | 作る |
| 6 | P1-1 | `scripts/bds_smoke.py` | 作る。ブロックの更新の数の `stats` は足さない |
| 7 | P1-4・P2-3・P2-4 | Windows 版の画面に、重なったコマ (既定オフ)・Tier の「両方」・JPEG のシート (既定オフ) | 画面に出す。既定は今と同じ |
| 8 | P2-5 | `--self-check` に OS・GPU・DirectML、「動作の報告を作る」 | 作る |
| 9 | Phase 6 | TESTING.md の 7 章に 7.4b・7.8b・7.8c・7.10・7.11 | 足す |
| 10 | Phase 3 | 距離の減衰 (8 ブロックまで 1、48 で 0)、`/<接頭辞>:myvolume` | 勧める案 |
| 11 | Phase 4 | プロジェクター (置いた向きに壁を探す、下見のパーティクル) | 勧める案 (API は Context7 で確かめる) |
| 12 | Phase 5 | URL からの取り込み (ファイルを直接指す URL だけ、毎回権利の確認) | 案 A。yt-dlp は使わない |
| 13 | 画像モードのスクリーンブロック | `image_mode/image_screens.js` | 勧める案 |
| 14 | P1-5 | ブラウザ版の画像モードを専用の大きさで | 既定オフ、勧める案 |

## 作らないもの

- 実機の確認だけの課題: P0-3・P0-10・P1-2・P1-3・P1-6 (道具は 1〜6 で足りる)
- 外の準備が要る課題: P1-8 (ONNX を Hugging Face に置く・未 push のブランチ)、P2-1 (40 本の動画を集める)
- P3 (条件がそろうまで着手しない): P3-1〜P3-10

## 記録

各課題の終わりに、ここに「済み (テスト)」と、設計から変えた所を書く。

ゲームの中・実機・スマートフォン・BDS では、まだ 1 つも確かめていない (2026-12-08)。

| # | 課題 | 状態 (テスト) | 設計から変えた所・残り |
|---|---|---|---|
| 1 | P0-2 | 済み (`tests/test_analyze_recording.py`) | なし |
| 2 | P0-5 | 済み (`tests/test_release_check_kit.py`) | なし |
| 3 | P0-6 | 済み (`tests/test_long_playback_tools.py`・`tests/test_block_stats_trace.py`・`tests/test_image_main.py`) | なし |
| 4 | P1-7 | 済み (`tests/test_traffic_report.py`) | なし |
| 5 | P2-2 | 済み (`tests/test_dither_view_metric.py`) | なし |
| 6 | P1-1 | 済み (`tests/test_bds_smoke.py`) | BDS では動かしていない |
| 7 | P1-4・P2-3・P2-4 | 済み (`tests/test_gui_image_mode.py`) | Tier の「両方」は、MMD の人物 (ガラスケース) があると作るときに断り、Tier 2 で作って知らせる (サブパックが作れないため) |
| 8 | P2-5 | 済み (`tests/test_device_report.py`) | なし |
| 9 | Phase 6 | 済み (TESTING.md) | 文書だけ |
| 10 | Phase 3 | 済み (`tests/test_screen_system.py`・`tests/test_screen_block.py`) | 距離は画面の中心ではなく、画面の範囲 (箱) までの距離で測る (大きな画面の端で急に小さくならない) |
| 11 | Phase 4 | 済み (`tests/test_screen_block.py`・`tests/test_screen_system.py`) | 壁を探し直すのは、動画を選ぶたび (別の「向け直す」ボタンは作らない)。確かめる画面に壁の位置と大きさを出す。やめたときの知らせは `screen.projector.canceled` |
| 12 | Phase 5 | 済み (`tests/test_url_import.py`・`tests/test_gui_app.py`・`tests/test_web_url_fetch.py`) | 取り込んだファイルは作り終えた直後ではなく、アプリを閉じるときに消す (作り直しで使えるように)。拡張子は Content-Type が無ければ URL の末尾から。ブラウザ版にも 2 GiB の上限を付けた。Windows 版の画面のテストは `test_gui_options.py` ではなく `test_gui_app.py` |
| 13 | 画像モードのスクリーンブロック | 済み (`tests/test_image_screens.py` 11 件・`tests/test_image_screen_block_pack.py`) | 画面はブロックの上 (y + 1) に、置いた人の方を向けて立てる (推測。ゲームで確かめる)。画像モードのパックにはプロジェクターを入れない。コマンドの画面 (image_main.js) の音の止め方はワールド全体に効くので、同じ動画を両方で流すと、ブロックの画面の音がチャンクの境目で止まることがある。本体を先に書き、テストを後に書いた (テストは配線の前に失敗するのを確かめた) |
| 14 | P1-5 | 済み (`tests/test_web_image_frames.py` 13 件・`tests/js/pyodide_smoke.mjs` の高画質の画像モード) | 切り替えの説明は段落ではなく、ほかの切り替えと同じ「i」の吹き出し。取り直さない項目 (画像・音声だけ) のコマは、予算の大きさに BICUBIC でそろえる。PSNR を比べる道具 (`benchmark/web_image_parity.mjs`) は作っていない (ブラウザの canvas が要るので、スマートフォンの日に手で測る)。記録表の数字は未測定 |

ほかに: ブラウザ版の URL の入力欄 (`type="url"`) に、ほかの入力欄と同じ見た目が付いていなかったので、`web/style.css` に足した。

### EXE とブラウザ版のデバッグ (2026-12-08)

作り直した EXE (この PC) とブラウザ版 (Chromium、手元のサーバー) を実際に動かして見つけ、テストを先に書いて直したもの。

| 見つけたこと | 原因 | 直したこと (テスト) |
|---|---|---|
| EXE で画像モードを作ると `image_clock.js` が無いと止まる | `build_standalone.py` が画像モードのスクリプトを `image_main.js` しか入れていなかった。`--self-check` も `image_main.js` しか読まず見つけられなかった | 画像モードの全部のスクリプトを入れる。`--self-check` は画像モードのパックの共通のファイルを組み立てて確かめる (`tests/test_exe_bundle.py`) |
| Tier の「両方」に優先「画質」で作ると失敗する | サブパックは Tier ごとに fps と長さが同じでないと作れないが、「画質」は fps を下げる | 「両方」は「なめらかさ」で作ってログで知らせる (`tests/test_gui_image_mode.py`) |
| 「両方」のログが「Tier both」と出る・サブパックの大きさが出ない | 予算の Tier ではなく画面の選択の値をそのまま出していた | 予算に使った Tier を出し、サブパックごとの大きさを 1 行で出す (`tests/test_gui_image_mode.py`) |
| URL の取得で、chunked の応答が途中で切れると書きかけのファイルが残り、知らない例外が出る。ポート番号の誤り (`:99999`) でも知らない例外が出る | `http.client.IncompleteRead`・`InvalidURL` は `OSError` でも `ValueError` でもない | どちらも `url.failed`・`url.bad_url` にして、書きかけを消す (`tests/test_url_import.py`) |
| ブラウザ版の URL の取得で、読む途中で切れると key の無い例外になる。失敗の知らせが `role="status"` のまま | 読み取りの例外を受けていなかった。知らせの欄の役割を変えていなかった | 途中で切れたら `web.url_failed`、止めたら止めたまま。失敗は `role="alert"`、取得中は `status` (`tests/test_web_url_fetch.py`・`tests/js/url_fetch_ui.mjs`) |
| Windows 版の選ぶ欄の文字が切れる (日本語の「対象」は「…(Tier 2、22」) | 欄の幅を文字数で決めていて、全角や長い翻訳で足りない。前の版から | どの選択肢も入る幅に広げる (`gui_i18n.fit_comboboxes`。ウィンドウの幅は 10 言語とも変わらない。`tests/test_gui_app.py`・`tests/test_gui_mmd_dialog.py`) |
| `pack_check` が、ブロックのテクスチャが欠けたパックを通す | `terrain_texture.json` が名指すテクスチャを見ていなかった | 確かめる (`tests/test_pack_check.py`) |
| `test_exe_bundle.py` がほかのテストと一緒だとまれに `_C` の NameError で落ちる | 偽のビルドが `importlib.util.find_spec` を全部の名前で偽物にしていた | PyInstaller の名前だけ偽物にする |

確かめたこと: EXE の `--self-check`、URL から追加 (誤ったポート・途中で切れる・正しい動画、閉じたら取り込んだファイルが消える)、動作の報告、画像モードの「両方」(4 秒の動画は 1 つのパック、30 秒も足すと Tier 2 は 226×226・Tier 5 は 436×436 のサブパック、`pack_check` で問題なし)。ブラウザ版の URL から追加 (全部の失敗の種類)、高画質の画像モード (動画 2 本・音声だけ・静止画、途中で止めた後の作り直し、`pack_check` で問題なし)、ブロックモードのアドオンのモックでの再生。

残したこと: EXE の画面の文字が高 DPI の画面でぼやける (DPI に合わせていない。前の版から)。`scripts/play_addon_mock.py` は画像モードだけのアドオンを読めない (ブロックモード用の道具)。
