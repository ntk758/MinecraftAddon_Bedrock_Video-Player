# P2-5 Windows 10・NVIDIA・Intel の変換ツール: 設計

- 日付: 2026-12-05
- 種類: 仕組みは実装済み (CI の Windows のジョブ、報告のテンプレート)。報告が来ていない。
- TODO: [TODO.md の P2-5](../../../TODO.md)

## 目的と理由

確かめたのは Windows 11 + AMD (DirectML) と CPU だけ。多くの人が使う NVIDIA・Intel の GPU と Windows 10 で、GPU の変換が動くかが分からない。

## ゴール・やらないこと

- ゴール: NVIDIA か Intel の 1 台の結果が COMPATIBILITY.md に載る。
- やらないこと: GPU を買うこと。CUDA など、DirectML 以外の経路を足すこと。

## 今の状態

| 部分 | 場所 |
|---|---|
| CI の Windows のジョブ (`windows-latest`、CPU で 1 本変換・画像モードも 1 本・全部のテスト) | `.github/workflows/` (TODO.md の P2-5) |
| 端末・GPU の報告のテンプレート (GPU とドライバの版の欄) | `.github/ISSUE_TEMPLATE/device_report.yml:40-42` |
| EXE の自己診断 `--self-check` | リリースのワークフロー (TESTING.md の 4 章) |
| EXE に FFmpeg を同梱 | PR #228 (未 merge) |

## 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 報告を楽にする: EXE の `--self-check` の結果に、GPU の名前・ドライバの版・DirectML で 1 回の推論が通ったか・かかった時間を足し、`device_report.yml` に貼れる形 (文字だけ、個人の情報なし) で出す。README とリリースノートに「NVIDIA・Intel の方の報告を募集」と書く | 報告する人の手間が「EXE を起動してボタンを押し、貼る」だけになる | 報告が来るかは分からない |
| B | 知り合いの PC で作者が試す | 結果が確実 | 頼める人がいるかしだい |
| C | 今のまま待つ | 手間が無い | 来ていない |

A を勧めます。B ができるなら一緒に行います。

## 勧める案の設計

- `video_player_gui.py:2378` の `self_check` (今は同梱のファイルが揃っているかを確かめ、`self-check ok (v…)` を出す) に、次の項目を足す。既定の出力の最後の行は今のままにし、足す項目はその前に出す (リリースのワークフローが最後の行を見ているかもしれないため。実装のときに確かめる)。
  - Windows の版 (`platform.version()`)。
  - GPU の名前とドライバの版 (`Get-CimInstance Win32_VideoController` を PowerShell で 1 回呼ぶ。新しい依存を足さない)。
  - onnxruntime の提供者の一覧 (`onnxruntime.get_available_providers()`)。
  - 小さな ONNX のモデル (同梱の人物の切り抜きのモデルがあればそれ、無ければ飛ばす) で、DirectML の 1 回の推論が通るか・かかった ms。
- 出力の最後に「報告に貼る」部分を、Markdown の表で出す。メールアドレス・ユーザー名・パスは入れない (パスはファイル名だけにする)。
- 画面: 設定かヘルプの所に「動作の報告を作る」ボタンを置き、同じ文をクリップボードに写す。文言 `help.device_report` / `help.device_report_copied` (10 言語)。
- テスト: `--self-check` の出力に新しい項目が入ること。`Get-CimInstance` が失敗しても、ほかの項目は出て、終了コードが今までと同じこと。出力にユーザーのホームのパスが入らないこと。

## 手順

1. 上の変更を入れた版をリリースする。
2. リリースノートと README の「動作の報告」の所で募集する。
3. 来た報告を COMPATIBILITY.md の表に写す (端末・GPU・ドライバ・結果)。

## 記録表 (COMPATIBILITY.md に足す形)

| OS | GPU | ドライバ | DirectML の推論 | 変換 (ブロック) | 変換 (画像) | 人物の切り抜き | 報告 |
|---|---|---|---|---|---|---|---|
| Windows 11 | AMD RX 9070 XT | | 通る | 通る | 通る | 通る | 作者 |
| Windows 10 | | | | | | | |
| Windows 11 | NVIDIA … | | | | | | |
| Windows 11 | Intel … | | | | | | |

## 完了条件 (TODO)

- NVIDIA か Intel の 1 台の結果が COMPATIBILITY.md に載る。

## あなたが決めること

- `--self-check` の拡張と「動作の報告を作る」ボタンを作るか。
- 知り合いの PC で試せるか (案 B)。

## 未確認

- NVIDIA・Intel・Windows 10 での動き全部。
