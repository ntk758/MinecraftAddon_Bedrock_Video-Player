# P0-6 長時間の再生でメモリと TPS が悪化しないことを確かめる: 設計

- 日付: 2026-12-05
- 種類: モックの分は済み (`tests/test_long_playback.py`)。実機の 30 分の計測は未実施。計測の道具を足して行う。
- TODO: [TODO.md の P0-6](../../../TODO.md)

## 目的と理由

ブロックモードは GOP のキャッシュ (`MAX_CACHED_GOPS`、最大 4)、画像モードは常駐するテクスチャを持つ。30 分以上の再生で、落ちたり重くなったりしないかが分からない。

## ゴール・やらないこと

- ゴール: Windows の PC で、ブロックモードと画像モードをそれぞれ 30 分再生し、Minecraft のメモリ (5 分ごと) と TPS・映像の遅れを記録する。
- やらないこと: スマートフォン・BDS (P1-1・P1-3 で同じ道具を使う)。変換側の長時間の測定 (別の課題)。

## 今の状態

| 部分 | 場所 |
|---|---|
| モックの長時間の再生 (GOP 6 個の動画を 4 回とシーク 10 回、キャッシュは最大 4) | `tests/test_long_playback.py` |
| ブロックモードの `stats` の TPS | `main.js:677` |
| 画像モードの `stats` (TPS は無い。数えなかった秒だけ) | `image_mode/image_main.js:721-741` |
| 画像モードの出来事の記録 `trace()` (Content Log) | `image_mode/image_main.js:122` |

## 計測の道具 (P1-1・P1-3 と共通で使う)

### 1. プロセスのメモリ・CPU を記録する: `scripts/sample_process.py` (新規)

- `sample(process_names: list[str], interval_s: float, duration_s: float, out_csv: Path) -> Path`
- Windows の標準の `Get-Counter` (PowerShell) を、子プロセスで 1 回だけ起動して続けて読む。項目は `Working Set - Private`・`% Processor Time`。新しい依存 (psutil など) を足さない。
- 名前の例: クライアントは `Minecraft.Windows`、BDS は `bedrock_server` (docs/research/roadmap_review_2026-11.md の 3.1 と同じ)。
- テスト: `tests/test_sample_process.py`。`Get-Counter` の出力の解析だけを、固定の文字列で確かめる (実際のプロセスは使わない)。

### 2. 画像モードの TPS: 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 画像モードの `stats` に 3 行目を足す: 直近 5 秒の TPS (`Date.now()` と tick の数から)。文言 `imgaddon.stats_tps` (10 言語) | 配布するアドオンで、そのまま使う人にも見える。P0-2 の確認にも使える | アドオンの変更 (再生の動きは変えない) |
| B | 配布しない試験用のビヘイビアーパック (`scripts/make_tps_probe_pack.py`) が、5 秒ごとに TPS を `console.log` に出す | アドオンを変えない。BDS ではサーバーの出力に出る | パックを 1 つ余分に入れる手間 |

A を勧めます。ただし BDS (P1-1) では、ログを取りやすい B も作ります (どちらも小さい)。

A の設計: `image_mode/image_main.js` の毎 tick の処理で、`tpsWindow` (直近の tick の時刻を最大 100 個) を持ち、`showStats` で `(個数 − 1) / (最後 − 最初) × 1000` を出す。再生していないときも出す。テスト: `tests/test_image_main.py` に、tick を 100 ms ごとに進めると約 10 と出ることを足す。

### 3. ブロックモードと画像モードの定期の記録

- 両モードとも、30 秒ごとに `trace("stats", ...)` の 1 行 (TPS・今のコマ・ブロックモードは遅れ) を Content Log に出す。`console.log` なので、Content Log の「ファイル」を Info 以上にしたときだけ残る (今の `trace` と同じ扱い)。
- `scripts/analyze_content_log.py` (新規): Content Log のファイルから `stats` の行を読み、時刻ごとの表 (CSV) にする。

## 手順 (手でやること)

1. 30 分の動画を用意する (権利に問題の無いもの。例: デモ動画を繰り返して 30 分にしたもの)。
2. ブロックモード (128×72・10 fps) と画像モード (既定) のアドオンを作る。
3. Minecraft を起動し、`python scripts/sample_process.py Minecraft.Windows --interval 5 --duration 2100 --out mem_block.csv` を始める。
4. ワールドで再生を始め、5 分ごとに `stats` を押す (記録は Content Log にも残る)。
5. 30 分の後、`analyze_content_log.py` で TPS と遅れの表を作る。
6. 画像モードも同じように行う。

## 記録表

| モード | 経過 (分) | メモリ (MB) | CPU (%) | TPS | 映像の遅れ (秒、ブロックモード) |
|---|---|---|---|---|---|
| ブロック | 0 | | | | |
| ブロック | 5 | | | | |
| ブロック | 10 | | | | |
| ブロック | 15 | | | | |
| ブロック | 20 | | | | |
| ブロック | 25 | | | | |
| ブロック | 30 | | | | |
| 画像 | 0〜30 (同じ行) | | | | — |

## 合格の基準 (TODO の完了条件)

- 温まった後 (5 分の時点を基準にする)、メモリの増加が 10% 以内で、TPS と遅れが最初の 5 分と同じ程度。
- 結果を docs/PERFORMANCE.md に書く。

## 結果ごとの次の手

| 結果 | 次の手 |
|---|---|
| 合格 | PERFORMANCE.md に書き、TODO を確認済みにする |
| ブロックモードでメモリが増え続ける | GOP のキャッシュの外 (チャンクの読み込み・常時読み込みの範囲) を疑う。モックで同じ並びを 30 分ぶん回し、残っている物を数える |
| 画像モードでメモリが増える | 動画の切り替えでテクスチャが残るか。切り替えずに 30 分と、10 本切り替えるのを比べる |
| TPS が下がり続ける | `trace` の間隔ごとの処理の時間を足して調べる |

## あなたが決めること

- 画像モードの `stats` に TPS を足すか (案 A)。

## 未確認

- 実機のすべての値。Content Log のファイルの場所と形式 (版で変わることがある)。
