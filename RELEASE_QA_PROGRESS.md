# リリース準備 QA — 進み具合 (再開用)

作業場所: `D:\bvp_work\wt_rcqa` (ブランチ `qa/release-readiness-2026-11`、`main` a55c3b8 から)
報告書: `RELEASE_QA_REPORT.md` (このフォルダ)。RC: `D:\bvp_work\rc_2026-11-30\` (公開していない)
スクラッチ (消えることがある): `C:\Users\nakat\AppData\Local\Temp\claude\b70d0e96dfc39538\9e8fa101-121b-4052-a04b-98c0a2f15412\scratchpad\qa`

## 決まりごと (守ること)
- push・merge・PR・tag・GitHub への投稿や issue を閉じるのは、ユーザーに聞いてから。
- `git reset --hard` / `git clean` / stash は使わない。メインのチェックアウトの未追跡ファイル (`.dsh-docs/`、`docs/research/*_design_2026-11.md` 3 つ、`wp1_listen/`) には触らない。
- 全体テストでは `tests/test_converter_inputs.py::test_a_damaged_video_fails_quickly_instead_of_hanging` を外す (前からの失敗)。
- ファイルのダウンロード (前のリリースのサンプルなど) は、ユーザーの許可を取ってから。

## フェーズ
| # | フェーズ | 状態 | メモ |
|---|---|---|---|
| 0 | Git の基準 | 完了 | main a55c3b8、origin/main dc5abcc より 63 コミット先 |
| 1 | issue の監査 | 完了 | 全 64 件 (open 5)。#221 #222 #193 #186 を直した (ローカル)。#3 は測り直して開いたまま |
| 2 | 構成の地図 | 完了 | 報告書 3 章 |
| 3 | 機能の一覧 | 完了 | 報告書 3 章 |
| 4 | EXE の QA | 完了 | venv_rel (Py 3.12 + DirectML) でクリーンビルド、CLI・DirectML (RX 9070 XT)・GUI の起動。GUI の全部のボタンは未 |
| 5 | Web の QA | 完了 | Chromium 156 で実変換。画像モードの回帰 (D1) を見つけて直した。Firefox・Safari・スマートフォンは未 |
| 6 | 組み合わせの表 | 完了 | 報告書 3・5・7 章 |
| 7 | 実機 Minecraft | 未実行 | ユーザーの実機テストに回した |
| 8 | 性能 | 完了 | 報告書 9 章 (測った数字だけ) |
| 9 | テストと CI | 完了 | 1850 passed / 11 skipped / 3 xfailed、失敗 0 (164df58)。GitHub の CI は未 (push していない) |
| 10 | 文書の同期 | 完了 | CHANGELOG・README・TESTING・KNOWN_ISSUES・COMPATIBILITY・PROJECT_STATUS・palette_space |
| 11 | セキュリティ・配布 | 完了 | 報告書 12 章 |
| 12 | ローカルの RC | 一部 | EXE zip・web zip・SHA256SUMS。サンプル 3 つはダウンロードの許可待ち |
| 13 | 最終の監査 | 完了 | 指摘 1 件 (D9、.vox と FFmpeg) を直した (0bdf772) |
| 14 | 判定 | 完了 | NOT RELEASE READY (実機・CI・版・サンプル) |

## 直したもの (コミット)
- eb10eaf #221・#222 GUI のできたときの文と案内を、作ったパックに合わせる
- b74f852 #186 画像モードの名前空間 36 文字まで、#193 --stage-background
- 10247d2 CHANGELOG
- d62043c FFmpeg が無いときに名前を出す (QA で見つけた)
- 137ac7b ブラウザ版の画像モードが動画から必ず失敗していた (v6.41.1〜v6.42.0 の回帰。QA で見つけた)
- 5a9e032 Windows 版で画像があると画像モードが作れなかった (QA で見つけた)
- e602b41 CHANGELOG に抜けていた 5 つの新機能、README のロードマップ
- 164df58 TESTING・KNOWN_ISSUES・COMPATIBILITY・PROJECT_STATUS・palette_space
- 4afc1d7 報告書
- 0bdf772 .vox だけの画像モードに FFmpeg を求めない (最終の見直しで見つけた)

## 次にやること (ユーザーの判断が要る)
- 実機テスト (報告書 8 章の項目)
- ブランチを push して CI、main への merge
- v6.42.0 のサンプル 3 つ (2.5 MB) を取ってきて `repack_addon.py` で作り直す
- 版を上げる (例: 6.43.0)
- 公開中のブラウザ版の画像モードの不具合を issue にするか
