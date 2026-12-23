# 変換画面の進捗バー・％・残り時間 Implementation Plan

**Goal:** Windows 版・ウィザード・ブラウザ版の変換画面に、戻らない％と残り時間を出す。変換の出力は変えない。

**Architecture:** 計算は純粋な部品 (`build_progress.py` と `web/build_progress.js`、同じ手順・同じテストデータ)。変換は段階と数だけを
知らせ (`convert.STAGE_HOOK`、Windows は機械用の行)、画面が 1 秒ごとに計算して描く。

**Spec:** `docs/superpowers/specs/2026-12-23-build-progress-eta-design.md`。実行はこのセッションで直接 (サブエージェントなし)。

## Global Constraints

- `frames_*.js` は変更前と同じバイト列。変換時間の増加は 1% 以内。
- ％は戻らない。完成まで 99% まで。計算材料が足りない間は数字を出さない。
- 履歴に動画名・パスを入れない。履歴が壊れていても変換は続ける。
- `convert.py` を単体で使うときの出力は 1 文字も変えない。tkinter はメインスレッドだけ。
- 新しい文は 10 言語。`web/` は premium-vanilla-ui に従う。

## Tasks

- [x] 1. `build_progress.py`: `BuildProgress(stages, history, now)` (`begin/report/end/update/drop_video/device/finish/stop/tick/records`)、
      `clean_history`・`add_records`・`shown_minutes`。`tests/data/build_progress_cases.json`、`tests/test_build_progress.py`
- [x] 2. `web/build_progress.js`: 同じ計算。`tests/js/build_progress.mjs` で同じデータ + 乱数で作った長い列を Python と比べる
- [x] 3. `convert.py` の `STAGE_HOOK`・機械用の行 (解析・変換)、`mmd_to_vox` の `voxel_progress`、`convert_image_mode` の `progress`、
      `mmd_video.render_video` の `progress`、`write_preview_gifs` の `progress`
- [x] 4. Windows: `gui_progress.py` (段階の一覧・初期値・`ProgressEvent`・`Reporter`)、`video_player_gui.py` の表示と通知、ウィザード
- [x] 5. Web: 段階の一覧・初期値、`worker.js` の通知、`app.js`・`ui.js`・`index.html`・`style.css`
- [x] 6. 翻訳 10 言語、SKILL.md、CHANGELOG・docs
- [x] 7. 計測: 出力の一致、時間の増加、9 つの場面、残り時間の誤差 → 初期値と定数の調整 → 記録
- [x] 8. 全部のテスト、見直し、画面の撮影、コミット、PR

## Review Focus

- 作っている途中に閉じる・中止した直後に作り直す: 前の作成の出来事が新しいバーに混ざらない
- 履歴の壊れた値 (文字列・負・NaN・巨大)、`localStorage` が使えない (プライベートブラウズ)
- 動画の長さが分からない・思ったより短い (途中で切れた動画): 量を実際の数で直す
- ブラウザのタブが裏に回って 1 秒の時計が間引かれる
- 1 コマだけ (画像) の動画、とても短い変換
