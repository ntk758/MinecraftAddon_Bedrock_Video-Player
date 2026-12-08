# TODO の残りの設計の一覧 (2026-12-05)

TODO.md に残っている課題の設計を、1 課題 1 ファイルで書きました。どれもまだ実装していません。進めるときは、各ファイルの「あなたが決めること」を決めてから、`superpowers:writing-plans` で実装の計画にします。

- ブランチ: `docs/todo-designs` (`origin/main` 62e9599 から、worktree `D:\bvp_work\wt_todo_designs`)
- 対象外: 済んだ課題 (P0-1・P0-4・P0-7・P0-8・P0-9・P2-6) と「定期的な運用」
- 書き方: 数字は実測か公式の説明 (出典つき) だけ。見積もりには「推測」と書いた。Minecraft・onnxruntime・yt-dlp の API とライセンスは Context7 で確かめた

## 種類

| 種類 | 中身 |
|---|---|
| 確認 | 実装は済み。実機での確かめ方 (記録の表・合否・結果ごとの次の手) |
| 設計 | これから作るもの。案と勧める案・変わるファイルと関数・テスト |
| 構想 | P3 (条件がそろうまで着手しない)。着手の条件・大まかな案・最初の一歩 |

## 画像モード

| TODO | 設計 | 種類 | 勧める案 | あなたが決めること |
|---|---|---|---|---|
| P0-2 画像モードの再生位置を実時間で数える | [p0-2](2026-12-05-p0-2-image-clock-device-check-design.md) | 確認 | 試験用の動画 (毎秒の光とクリック音・コマの番号の符号) と `analyze_recording.py` の `--flash`・`--frame-code` で、ずれを数字で測る | 道具を足すか。合格しても案 C を入れるか |
| P0-3 一時停止・シークの後の無音 | [p0-3](2026-12-05-p0-3-image-seek-silence-device-check-design.md) | 確認 | P0-2 の道具で、操作から最初の音までを測る | 再開で最大 4 秒戻る今の動きでよいか |
| P1-4 重なったコマを 1 マスに | [p1-4](2026-12-05-p1-4-image-dedup-device-check-design.md) | 確認 | `--hold 2` の試験用の動画を `--dedup near` で変換し、コマの番号の列を確かめる。既定は `off` のまま、画面に選択肢を出す | 既定の案 (A/B/C)。測るアニメの動画 |
| P1-5 ブラウザ版の画像モードを専用の大きさで | [p1-5](2026-12-05-p1-5-web-image-mode-size-design.md) | 設計 | 予算を先に計算し、画像モード用にコマを取り直して PNG で MEMFS に置き、`build_files` に渡す | 切り替えの既定 (オフで始める)。A か B か |
| P2-3 端末ごとの予算 (Tier 別のサブパック) | [p2-3](2026-12-05-p2-3-image-tier-subpacks-design.md) | 確認 | 画面の Tier に「両方 (端末が選ぶ)」を足す (`--subpack-tiers 2,5`) | 画面に出すか。TODO.md を直すか |
| P2-4 JPEG のシート | [p2-4](2026-12-05-p2-4-image-jpeg-sheets-device-check-design.md) | 確認 | 画面に「パックを小さくする (JPEG、実写向け)」を既定オフで出す | 画面に出すか |
| 画像モードのスクリーンブロック | [screen-image-mode-block](2026-12-05-screen-image-mode-block-design.md) | 設計 | 足すだけ: `image_mode/image_screens.js` の `ImageScreenRenderer`、`<接頭辞>_img:video_screen` | A か B か。同時再生の数え方。レシピ |

## 実機の確認と運用

| TODO | 設計 | 種類 | 勧める案 | あなたが決めること |
|---|---|---|---|---|
| P0-5 リリースごとの実機チェック | [p0-5](2026-12-05-p0-5-release-device-check-design.md) | 確認 | `scripts/release_check_kit.py` で、サンプルの 2 つのパックと記録の下書きを 1 回で作る | 道具を作るか。ワークフローの警告 |
| P0-6 長時間の再生 | [p0-6](2026-12-05-p0-6-long-playback-device-check-design.md) | 確認 | 画像モードの `stats` に TPS を足し、`scripts/sample_process.py` でメモリを 30 分記録 | `stats` に TPS を足すか |
| P1-1 BDS | [p1-1](2026-12-05-p1-1-bds-design.md) | 確認 | `scripts/bds_smoke.py` (起動して読み込みのエラーを見る) と、手での計測 | 道具を作るか。RELEASING.md に入れるか。`stats` にブロックの更新の数 |
| P1-2 複数人 | [p1-2](2026-12-05-p1-2-multiplayer-device-check-design.md) | 確認 | 同じ家の 2 台で LAN | LAN か BDS か |
| P1-3 スマートフォン | [p1-3](2026-12-05-p1-3-phone-device-check-design.md) | 確認 | 手元の端末で 1 回 (P2-3・P2-4・P1-5 と同じ日に) | 端末があるか。無ければ募集を書くか |
| P1-7 利用状況 | [p1-7](2026-12-05-p1-7-usage-review-design.md) | 設計 | `traffic_report.py --usage-row` で表の 1 行を作り、残りの 4 欄を手で埋める | 道具を作るか。間隔 |
| P2-2 ディザの物差しを実機で | [p2-2](2026-12-05-p2-2-dither-metric-device-check-design.md) | 確認 | 2 つの設定を並べて撮り、物差しの答えを見ずに選ぶ。`--rank-only` を足す | 比べる組 |
| P2-5 Windows 10・NVIDIA・Intel | [p2-5](2026-12-05-p2-5-windows10-nvidia-intel-design.md) | 設計 | `--self-check` に OS・GPU・DirectML の 1 回の推論を足し、「動作の報告を作る」ボタン | 作るか。知り合いの PC で試せるか |
| P3-9 ゲーム機・Realms | [p3-9](2026-12-05-p3-9-consoles-realms-design.md) | 構想 | 報告を待つ | — |
| P3-10 コマンドの入力候補 | [p3-10](2026-12-05-p3-10-command-suggestions-design.md) | 構想 | 新しい版で P0-5 のチェックの 1 項目として見る | — |

## 変換ツールと AI

| TODO | 設計 | 種類 | 勧める案 | あなたが決めること |
|---|---|---|---|---|
| P0-10 人物の切り抜きを実際のモデルで (GPU) | [p0-10](2026-12-05-p0-10-person-cutout-real-models-gpu-design.md) | 確認 | DirectML で `--profile full` と `gpu` を明示して 5 本ずつ、統計で GPU を通ったことを確かめ、EXE で Minecraft まで | 入力の動画。6 本目を足すか。自動テスト (案 C) |
| P1-6 モードの勧めと失敗の原因 | [p1-6](2026-12-05-p1-6-converter-advice-device-check-design.md) | 確認 | EXE を ja・en・fr で起動し、4 本の動画と 5 つの失敗で画面を見る | 確かめる言語。崩れたら撮影の道具を作るか |
| P1-8 人物の切り抜きの改善をリリースに | [p1-8](2026-12-05-p1-8-person-seg-release-design.md) | 設計 | (1) `--salient-fusion off` を既定に、`PROFILE_NEEDS` の full を 8 GiB / 7 GiB に。(2) RTMDet の ONNX を Hugging Face に置き、レビューの 2 つを直す。(3) 画面に選択肢 (既定は `photo` のまま) | fusion の既定。ONNX の置き場所。自己参照の直し方の目安。リリースの分け方 |
| P2-1 `--flat-areas` を既定にするか | [p2-1](2026-12-05-p2-1-flat-areas-default-design.md) | 設計 | 40 本の一覧と判定の関数を先に固めてから 1 回だけ測る | 40 本を集めるか、18 本で閉じるか。NC・ND の素材。基準を満たしたら既定を変えるか |
| P3-3 ディザの改善 | [p3-3](2026-12-05-p3-3-dither-improvements-design.md) | 構想 | P2-2 の後に 13.2 (明るさの罰) から | — |
| P3-4 色選びを AI に | [p3-4](2026-12-05-p3-4-ai-palette-design.md) | 構想 | マスごとの探索にちらつきの罰を足して、学習の前に上限を測る | — |
| P3-5 ブラウザ版の WebGPU の減色 | [p3-5](2026-12-05-p3-5-web-webgpu-quantize-design.md) | 構想 | 先に `pyodide_speed.mjs --profile` で内訳を測る | — |
| P3-6 区間符号を WebAssembly に | [p3-6](2026-12-05-p3-6-wasm-range-coder-design.md) | 構想 | 不満の報告を待つ。来たら P3-5 と同じ測定から | — |
| P3-7 ブラウザ版の人物の切り抜き | [p3-7](2026-12-05-p3-7-web-person-cutout-design.md) | 構想 | 軽いモデルを待つ。来たら `person_bench.py` で比べる | — |
| P3-8 `cloneBlocks` | [p3-8](2026-12-05-p3-8-cloneblocks-design.md) | 構想 | 依存を 2.10.0 に上げる機会に `bench` で測る | — |

## スクリーンシステム

| TODO | 設計 | 種類 | 勧める案 | あなたが決めること |
|---|---|---|---|---|
| P3-1 複数のスクリーン (残り) | [p3-1](2026-12-05-p3-1-multi-screen-remaining-design.md) | 構想 | Phase 6 の PC の残り (4 つ同時の TPS・2 人) を先に | TPS の目安 |
| P3-2 複数の音声トラック | [p3-2](2026-12-05-p3-2-multiple-audio-tracks-design.md) | 構想 | 要望が来るまでは「別の動画 ID で 2 回変換」を README に書く | — |
| Phase 6 実機の確認 | [screen-phase6](2026-12-05-screen-phase6-device-check-design.md) | 確認 | TESTING.md の 7 章に 7.4b・7.8b・7.8c・7.10・7.11 を足して行う | 2 人目の端末。TPS の目安 |
| Phase 3 複数人での同期 | [screen-phase3](2026-12-05-screen-phase3-multiplayer-sync-design.md) | 設計 | 距離の減衰はチャンクを鳴らすときに人ごとに計算 (8 ブロックまで 1、48 で 0)。人ごとの音量は字幕と同じ作り (`/<接頭辞>:myvolume`) | 減衰の形。コマンドの名前。コマンドの画面にもかけるか |
| Phase 4 プロジェクター | [screen-phase4](2026-12-05-screen-phase4-projector-design.md) | 設計 | 置いた向きに水平に `getBlockFromRay` で壁を探し、その手前に画面。パーティクルで下見 | 決め方。最大の距離。下見 |
| Phase 5 URL からの取り込み | [screen-phase5](2026-12-05-screen-phase5-url-import-design.md) | 設計 | まずファイルを直接指す URL だけ (標準の `urllib`)。毎回、権利の確認 | A から始めるか。yt-dlp をいつ考えるか。上限の大きさ。確認の文 |

## 進める順番の案

依存の関係から:

1. **P0-2 の道具** (試験用の動画と `analyze_recording.py` の拡張) → P0-3・P1-4 の確認が同じ道具で済む。
2. **P0-5 のキット** → P0-6・P1-1・P1-2・Phase 6 の確認の準備が速くなる。
3. **スマートフォンの日** (P1-3) に、P2-3・P2-4・P1-5・Phase 6 の 7.10 をまとめる。
4. **P2-2** (物差しの確認) → P3-3・P3-4 の入口。P2-1 の 40 本の一覧は P3-3 でも使う。
5. **P1-8** は P0-10 (GPU の実機の確認) の後か、一緒に。

## TODO.md と食い違っていた所

| 課題 | TODO.md の文 | 実際 |
|---|---|---|
| P2-3 | 未着手・待ち | CLI の `--subpack-tiers` として実装済み (コミット 4ea82b7、CHANGELOG.md:90)。PC で確かめ済み |
| Phase 3 | `ScreenSession` に `owner` を足す | 済み (`ownerId`・`ownerName`、`canControlScreen`、#198)。途中で入った人の音も済み |
| P1-8 | main の TODO.md に無い | ブランチ `exp/person-seg-phase0` の TODO.md にだけある (push していない) |

TODO.md の直しは、設計を取り込むときに一緒に行うことを勧めます (このブランチでは TODO.md を変えていません)。

## 未確認のまとめ

- 実機 (スマートフォン・ゲーム機・BDS・2 人・NVIDIA・Intel・Windows 10) での動きすべて。
- `getBlockFromRay`・`spawnParticle` が今の `@minecraft/server` 2.6.0 で使えるか (Phase 4)。
- 音の定義の `min_distance`・`max_distance` の実機での効き方 (Phase 3 の案 B)。
- 動画サイトの利用規約 (Phase 5)。
- P3-6 の「変換時間の約 3 割」を測った記録。
