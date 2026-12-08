# P2-1 `--flat-areas` を既定にするか決める: 設計

- 日付: 2026-12-05
- 種類: 画面の選択肢は実装済み (2026-11-15、既定は切る)。残りは「評価用の 40 本で測って、既定にするか決める」こと。
- TODO: [TODO.md の P2-1](../../../TODO.md)、[docs/research/flat_areas.md](../../research/flat_areas.md)

## 目的と理由

空や壁のまだらは、ブロックモードの見た目の一番の不満 (TODO.md の P2-1)。`--flat-areas smooth` は合成映像と PC の実機では効いた。手元の 18 本では効かなかった (ムラ ±0%、遠目の色差 +3.4%、flat_areas.md の最後の章)。

効かなかった理由は、flat_areas.md によれば「この 18 本では、元の映像で色が一定の面がほとんど無く」。つまり 18 本は、この機能が効くかを測る集まりになっていなかった。40 本で測る前に、どの動画をどう数えるかを先に決めておかないと、選んだ動画しだいで結論が変わる。

## ゴール・やらないこと・失敗とみなすこと

- ゴール: 決めておいた 40 本と決めておいた基準で 1 回測り、「既定にする」か「選択肢のまま」かを flat_areas.md と DECISIONS.md に書く。
- やらないこと: smooth・balance の作り直し (色のくすみの改善は別の課題)。CLI の既定 (`legacy` のプロファイル) を変えること。
- 失敗とみなすこと: 測った後に動画や基準を入れ替えて結論を変えること。

## 制約

- 動画はリポジトリに入れない。今の `benchmark/datasets/real_videos.json` と同じく、配布元の URL・SHA-256・区間だけを書き、手元で取得する (`benchmark/real_video_bench.py:58` の `fetch`)。
- 取得 (ダウンロード) は、あなたが許可してから行う。
- ライセンスは CC BY・CC0・パブリックドメイン・自作に限る。CC BY-NC-ND の Dancers (phase7x.md で以前使った) は入れない (あなたが決めること)。
- 新しい振る舞いは選んだときだけにする決まりがある。基準を満たしても、既定を変えるのはあなたの承認のあと。変えるのは画面 (Windows 版とブラウザ版) の既定だけで、CLI の引数なしの出力は変えない。

## 今の実装

| 部分 | 場所 |
|---|---|
| 比較の道具 | `benchmark/flat_bench.py`。`--clips` (合成) と `--videos` (動画のパス)、`--modes off smooth balance`。結果は `results_flat.json` と `.md` |
| ムラ・平らな面の判定 | `benchmark/metrics/mura.py` の `mura`・`flat_region`・`blurred_color_error` |
| 取得の仕組み | `benchmark/real_video_bench.py:58` `fetch(entry, cache)`。区間だけを ffmpeg で読む (`segment`) か、全体を取って SHA-256 を確かめる |
| 画面の選択肢 | Windows 版 `video_player_gui.py:534` `FLAT_AREAS_CHOICE = "smooth"`、チェックボックス `:722` (既定は切る)。ブラウザ版 `web/index.html:374` の `flatAreas`、`web/worker.js:83` |

## 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 40 本の一覧 (`benchmark/datasets/flat_eval.json`) と判定の関数を先に作り、1 回だけ測る。平らな面がある動画だけでムラを平均し、全部の動画で色差を平均する | 結論が動画の選び方で動かない。次の改善 (色のくすみ) でも同じ物差しで測れる | 40 本を集める手間。自作の動画を撮る手間 |
| B | 18 本の結果で決める。完了条件の「満たさなければ選択肢のまま」に従い、P2-1 を閉じる | 手間が無い | 18 本は平らな面が少なく、効くかどうかを測れていない |
| C | 空や壁の多い動画だけで測る | 効く場面がはっきり分かる | 既定を決めるには偏る (既定はすべての動画に効く) |

A を勧めます。B は、40 本を集める時間が取れないときの終わらせ方として残します。

## 勧める案の設計

### 40 本の一覧

`benchmark/datasets/flat_eval.json`。形は `real_videos.json` と同じで、`category` (`genre` / `real`) と `kind` を足す。自作の動画は URL の代わりに `"local": "<ファイル名>"` と SHA-256 を書き、`--local-dir` で置き場所を渡す。

| 分類 | 本数 | 出どころ (どれも決まりに合うもの) | 平らな面 |
|---|---|---|---|
| genre: CG のオープンムービー | 6 | Blender Foundation の作品 (CC BY。今の `real_videos.json` の 3 本と同じ出どころ) | 空・壁あり |
| genre: ゲームの画面 | 6 | 自作 (Minecraft を自分で遊んだ録画。空・水・雪原を含める) | 多い |
| genre: スライド・UI・歌詞風 | 6 | 自作 (phase7x.md の「自作の 3 本」と同じ作り方) | 多い |
| genre: アニメ風 | 6 | 自作 (平塗りのイラストを動かしたもの) と、合成の `anime` | 多い |
| real: 試験用の実写 | 8 | Xiph の試験用の映像 (今までの評価で使った 9 本から) | 少ない |
| real: パブリックドメイン | 3 | NASA の映像 (今までの 3 本) | 宇宙の黒 |
| real: 自作の実写 | 5 | 空・白い壁・室内・夕方・曇り (スマートフォンで撮る) | 多い |

本数の内訳は、TODO の「ジャンル 24 本・実写 16 本」に合わせた。各 10 秒、128×72・10 fps (今までの比較と同じ)。

### 判定の関数

`benchmark/flat_bench.py` に足す:

- `decide_default(rows: list[dict], mode: str = "smooth", mura_drop: float = 0.30, blur_worse: float = 0.05, flat_min: float = 0.05) -> dict`
  - ムラ: `flat_region` が画面の `flat_min` (5%) 以上の動画だけで、off からの変化の平均。
  - 遠目の色差: 40 本すべてで、off からの変化の平均。
  - 一番悪い動画の色差の変化も返す (判定には使わず、記録に書く)。
  - 返り値: `{"verdict": "default" | "keep_option", "mura_change": …, "blur_change": …, "worst": {"id": …, "blur_change": …}, "flat_clips": n}`。平らな面のある動画が 10 本未満なら `verdict` は `"not_enough_flat"`。
- `--dataset PATH` と `--local-dir DIR`: 一覧の動画を `fetch` で取って `--videos` と同じように比べる。
- `results_flat.md` の最後に判定の 1 段落を書く。

### 既定を変えるとき (基準を満たし、あなたが承認したとき)

- `video_player_gui.py:722` の `BooleanVar(value=False)` を `True` にし、ブラウザ版の `flatAreas` に `checked` を付ける。
- `conversion_profiles.py` の `recommended` に `--flat-areas smooth` を足す。`legacy` (CLI の引数なし) は変えない。`tests/test_conversion_profiles.py` の「GUI の既定と `recommended` が同じ」で一緒に確かめる。
- DECISIONS.md に、40 本の結果と承認の日付を書く。

## テスト

- `tests/test_flat_bench.py` (新規):
  - `test_decide_default_passes_when_mura_drops_and_blur_holds`: ムラ −35%・色差 +3% → `default`。
  - `test_decide_default_keeps_option_when_blur_worsens`: ムラ −40%・色差 +6% → `keep_option`。
  - `test_mura_average_uses_only_clips_with_flat_areas`: 平らな面が 2% の動画はムラの平均に入らない。
  - `test_not_enough_flat_clips`: 平らな面のある動画が 9 本 → `not_enough_flat`。
- `tests/test_real_video_dataset.py` (既存。`real_videos.json` の形を確かめている) に足す: `flat_eval.json` が 40 本 (genre 24・real 16)、すべてに `license` と (`url` か `local`) と `sha256` か `segment` がある、NC・ND を含まない。
- 既存の `tests/test_flat_areas.py` (off と指定なしが同じ出力) はそのまま。

## 手順

1. 一覧と判定の関数をテストから作る。
2. 自作の動画 (ゲーム 6・スライド等 6・アニメ風 6・実写 5) を撮る。
3. あなたの許可を得て、配布元の動画を取得する (一覧の URL と大きさを先に見せる)。
4. `python benchmark/flat_bench.py --out bench_flat40 --dataset benchmark/datasets/flat_eval.json --local-dir <自作の動画> --dithers blue_noise` を 1 回動かす。
5. 判定を flat_areas.md に写す。`default` なら、PC の実機で空色・紺の場面を見比べてから (下のリスク)、あなたに既定を変えるかを聞く。

## リスク

- 近いブロックの無い色 (空の青・紺) がくすむ (flat_areas.md)。数字が基準を満たしても、見た目で嫌われるおそれがある。既定にする前に、実機で 1 回見比べる (P0-5 の見比べ、P2-2 の物差しの確認)。
- ゲーム内で smooth の土の帯に暗い斑点が出る (TODO.md の P2-1)。原因が分かっていない。既定にする前に直すか、既知の問題として書く。
- 自作の動画が多いと、作者の好みの場面に寄る。先に一覧を固めて (コミットして) から測る。

## 完了条件 (TODO)

- ムラが平均で 30% 以上減り、遠目の色差の悪化が平均 +5% 以内なら、既定を変える (承認のあと)。満たさなければ、選択肢のまま残す。

## あなたが決めること

1. 案 A で 40 本を集めるか、案 B で 18 本の結果で閉じるか。
2. NC・ND のライセンスの動画を、手元の評価だけに使うのを認めるか (勧めない)。
3. 平らな面の下限 (画面の 5%) と、平らな面のある動画の最低本数 (10 本) でよいか。
4. 基準を満たしたときに、画面の既定を変えるか (変えるなら DECISIONS.md に書く)。

## 未確認

- 40 本でのすべての数字。
- smooth の土の帯の暗い斑点の原因。
- Blender の作品の配布元の URL と SHA-256 は、一覧を作るときに確かめる (今の `real_videos.json` の 3 本は確かめ済みの形で入っている)。
