# P1-7 利用状況から次の手を決める: 設計

- 日付: 2026-12-05
- 種類: 表は作り、1 回目 (2026-11-15) を記録した。GitHub の DL だけ記入。CurseForge・GoatCounter の数は作者の管理画面でしか見られず、未記入。2 回目 (2026-11-29 ごろの予定) は記録されていない。
- TODO: [TODO.md の P1-7](../../../TODO.md)

## 目的と理由

どの改善が使う人に効いたかが分からない。2 週間ごとの数字を 1 つの表にまとめ、次の優先度を決めるのに使う。

## ゴール・やらないこと

- ゴール: 2 回分の表が docs/USAGE_REVIEW.md にあり、メモの欄に「次に何を優先するか」が書かれている。
- やらないこと: 新しいデータを集めること。個人を特定できる数を書くこと。閲覧数・参照元をリポジトリに入れること (今の決まり)。

## 今の状態

| 部分 | 場所 |
|---|---|
| 表と集め方 | `docs/USAGE_REVIEW.md` |
| GitHub の DL の表 | `scripts/traffic_report.py` |
| ブラウザ版のイベント (`build-start`・`build-done`・`build-error`・種類・言語) | `web/usage.js` (GoatCounter) |
| 閲覧数・参照元の手元の記録 | リポジトリの外 (`docs/USAGE_REVIEW.md` の集め方の表) |

## 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 2 週間ごとに 10 分の作業にする: `traffic_report.py` に `--usage-row` を足し、USAGE_REVIEW.md の表の 1 行を、GitHub の DL だけ埋めた形で出す。作者は CurseForge と GoatCounter の管理画面を開き、残りの 4 欄を手で埋めて貼る | 手で写す所が 4 つだけ。行の形が毎回同じ | 管理画面を開く手間は残る |
| B | CurseForge・GoatCounter の API で自動で取る | 手間が無い | API のキーが要る (秘密の扱い)。GoatCounter は作者だけの数で、取り方を作るほどの量が無い |
| C | 今のまま | 道具を足さない | 2 回目が記録されていない |

A を勧めます。

## 勧める案の設計

- `scripts/traffic_report.py` に `--usage-row` を足す。
  - 関数: `usage_row(releases: list[dict], date: str, latest: int = 3) -> str`。最新 3 版の EXE の zip と `.mcaddon` の DL の累計を、表の書き方 (`v6.37.1: 1 / 3、…`) にして、残りの欄は「未記入」の 1 行を返す。
  - 既定の出力は変えない。
- テスト: `tests/test_traffic_report.py` (無ければ新規) に、固定のリリースの一覧から、期待どおりの 1 行が出ることを足す。ネットワークは使わない。
- 予定: 次の記録の日を、USAGE_REVIEW.md の「次の記録」に書き直す (今は 2026-11-29 のまま)。

## 手順 (2 週間ごと、手でやること)

1. `python scripts/traffic_report.py --usage-row` で行を作る。
2. CurseForge のプロジェクトの管理画面で、DL の累計を写す。
3. GoatCounter のダッシュボードで、`build-done`・`build-error` の割合・言語の上位を写す。
4. 表に貼り、2 回目からはメモの欄に「前回からの変化」と「次に何を優先するか」を 1〜2 行で書く。

## 完了条件 (TODO)

- 2 回分の表が docs/ にあり、次の優先度を決めるのに使われている。

## あなたが決めること

- `--usage-row` を作るか。
- 記録の間隔 (2 週間のままでよいか)。

## 未確認

- CurseForge と GoatCounter の数 (作者の管理画面でしか見られない)。
