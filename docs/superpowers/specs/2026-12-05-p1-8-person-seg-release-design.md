# P1-8 AI の人物の切り抜き: 測って分かった改善をリリースに入れる: 設計

- 日付: 2026-12-05
- 種類: 測定は済み。実装の一部はブランチにある。リリースに入れる順番と、残りの直し方を決める。
- TODO: ブランチ `exp/person-seg-phase0` の TODO.md の P1-8 (main の TODO.md にはまだ無い)
- 根拠: 同じブランチの `docs/research/person_seg_2026-12.md` (worktree `D:\bvp_work\wt_person_seg`)

## 今どこにあるか

| コミット | 中身 | 既定 |
|---|---|---|
| 0d8191c | 測る道具 (`benchmark/person_bench.py` の区間・繰り返し・見比べのシート) | — |
| a798f59 | `--photo-model resnet50` | `mobilenet` |
| db2a847 | `benchmark/birefnet_memory.py` | — |
| 168fc0d | `--salient-fusion off` (BiRefNet_lite の DirectML のグラフ融合を切る) | `on` |
| 1bf2ca9 | `--person-judge rtmdet-m` / `rtmdet-s` | `photo` |
| 8ddf0d8 | 測定の記録と TODO の P1-8 | — |

ブランチは `origin/main` 62e9599 から切ってあり、push していない。どれも選んだときだけ効く。

## 目的と理由

person_seg_2026-12.md の実測 (RX 9070 XT 16 GB、RAM 32 GB、10 fps、長辺 640) から:

- **メモリ**: full の段階は VRAM の山が 12,022 MB。`--salient-fusion off` で 6,066 MB になり、4 本の動画で切り抜きのブロックの統計は同じだった。今の `PROFILE_NEEDS` の full は (RAM 12 GiB、VRAM 12 GiB) なので (`mvcodec/person.py:603`)、VRAM 16 GB 未満の PC では full が選ばれない。
- **人物が消えるフレーム**: 予備の判定役 (DeepLabV3 MobileNet、CPU) が実写・3DCG の人物を見落とす。RTMDet-Ins m に替えると、full の段階で実写のダンス 8 → 0、3DCG 53 → 40、判定役の時間は CPU の約 120 ms から DirectML の 10〜11.5 ms になった。
- **アニメ**: 同じ RTMDet-Ins m で、2D アニメの消えたフレームが 8 → 21 に増えた (full)。

## ゴール・やらないこと・失敗とみなすこと

ゴール (この順に、別々のリリースに入れてよい):
1. `--salient-fusion` の既定を決め、決めたら `PROFILE_NEEDS` を合わせる。
2. `--person-judge rtmdet-m` を EXE で「モデルの取得から」動くようにする (ONNX の置き場所・ライセンスの表示・レビューの 2 つ)。
3. Windows 版の設定に判定役の選択肢を出す (10 言語)。

やらないこと:
- 判定役の既定を `rtmdet-m` にすること (アニメの問題の切り分けが済むまで)。
- 輪郭の点滅 (RTMDet でも減らない。別の課題)。
- SAM 2.1 (2026-12-03 に止めると決めた)。
- PyTorch を要るものにすること。RTMDet は onnxruntime だけで動く。書き出し (`benchmark/rtmdet_ins_export.py`) だけが PyTorch を使い、これは作者の手元の作業。

失敗とみなすこと:
- 既定の設定 (`--salient-fusion` を決める前の `on`、`--person-judge photo`) で、切り抜きの結果が今と変わる。
- RTMDet の取得に失敗したとき、変換が止まる (写真向けの判定役に戻って続けるのが正しい)。

## 1. `--salient-fusion` の既定

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 既定を `off` (融合を切る) にし、`PROFILE_NEEDS` の full を (RAM 8 GiB、VRAM 7 GiB) に下げる | VRAM 8〜12 GB の PC でも full が選ばれる。16 GB の PC では VRAM の山が半分になり、ほかのアプリと並べやすい | 8〜12 GB の PC では選ばれる段階が gpu から full に変わり、切り抜きの結果が変わる (良くなる見込み。推測)。1 機種の測定 |
| B | 既定は `on` のまま。`PROFILE_NEEDS` だけ環境変数で下げられることを README に書く | 何も変わらない | 誰も使わない |
| C | 既定を `off` にするが、`PROFILE_NEEDS` は変えない | 16 GB の PC の山だけ下がる | 8〜12 GB の PC には届かない |

A を勧めます。新しい振る舞いを既定にする話なので、あなたの承認が要ります。承認したら DECISIONS.md に、実測 (12,022 → 6,066 MB、統計が同じ) と、VRAM 7 GiB の根拠 (6,066 MB に約 1 GB の余裕。推測を含む) を書きます。

変わるコード:
- `mvcodec/person.py`: `SALIENT_FUSION_DEFAULT` を足し、`AnimeSegmenter` と `main` の引数の既定をそれにする。`PROFILE_NEEDS["full"]` を `(8 * (1 << 30), 7 * (1 << 30))`。
- 10 言語の README の人物の切り抜きの段落: 「空きの RAM 12 GiB と空きの VRAM 12 GiB が要ります」「VRAM を約 11 GB 使いました」と、環境変数の例 `full=12:12` を新しい値に直す (`README.ja.md:405`)。
- `video_player_gui.py` の `_split_person` は段階を `profile_ladder` で選ぶので、変えなくてよい。

テスト:
- `tests/test_person_memory.py`: `profile_ladder("anime", ram_free=9 GiB, vram_free=8 GiB)` の先頭が `full` になる (今は `gpu`)。12 GiB / 12 GiB の既存のテストは数を合わせて直す。
- 既定で `SalientPersonSegmenter` に `fusion=False` が渡る (偽のセッションで、onnxruntime の設定に融合を切る項目が入ることを見る)。
- `--salient-fusion on` を明示すれば今と同じ設定になる。

## 2. `--person-judge rtmdet-m` を出す

### ONNX の置き場所

今の `INSTANCE_MODELS` は `url` が `None` で、`model_dir()` に手で置いたものしか使えない (ブランチの `mvcodec/person.py:215`)。ほかの 2 つのモデルは Hugging Face から取っている (`ANIME_MODEL_URL`・`SALIENT_MODEL_URL`)。

| 案 | 置き場所 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | Hugging Face に作者のモデルのリポジトリを作り、`rtmdet-ins_m.onnx` と LICENSE (Apache-2.0 の写し)・出典を置く | ほかの 2 つのモデルと同じ取り方 (`download_model` がそのまま使える)。リリースのタグと別に直せる | アカウントの作業が要る (あなたの作業) |
| B | このリポジトリの GitHub のリリースに添付する | 置き場所が 1 か所 | モデルのためにタグかリリースが要る。リリースの決まり (main の CI の後にタグ) と絡む |
| C | 配らない。使う人が書き出す | 置く手間が無い | 書き出しに PyTorch が要る。決まりに反する |

A を勧めます。置いたら `url` を入れ、`sha256` (m: `963f48d7…2895`、115,761,080 バイト) で確かめる。

### ライセンスの表示

- 重みは OpenMMLab の Apache-2.0 (person_seg_2026-12.md)。モデルのリポジトリに LICENSE の写しと出典 (重みの URL、`benchmark/rtmdet_ins_export.py` の冒頭) を置く。
- EXE とアドオンには重みを入れない (取得するだけ)。リポジトリには第三者の表示のファイルが無く、取得するモデルの名前・ライセンス・大きさは README の人物の切り抜きの段落に書いてある (`README.ja.md:405` の「skytnt/anime-seg、Apache-2.0、初回に約 176 MB」「BiRefNet_lite、MIT、初回に約 115 MB」)。同じ書き方で「RTMDet-Ins m (OpenMMLab、Apache-2.0、初回に約 116 MB)」を、10 言語の README に足す。

### レビューで残った 2 つ

**(a) salient の中で判定役が GPU で失敗すると止まる。** `AnimeSegmenter.fallback_prob` (ブランチの `mvcodec/person.py:402-412`) は、目立つ物の切り抜きの失敗は外して続けるが、判定役 (`stage` が `salient` でない) の失敗はそのまま上げる。CLI はここで止まり、GUI は「落ちた」として軽い段階でやり直す (`video_player_gui.py` の `_split_person`、終了コードが 3・4・5 以外)。軽い段階でも判定役は GPU なので、cpu の段階まで落ちる。

直し方: 判定役が `InstancePersonJudge` で GPU の実行プロバイダーを使っていて、メモリ不足でない失敗をしたら、判定役を CPU (`providers=["CPUExecutionProvider"]`) で作り直して同じフレームをもう 1 回推論する。1 回だけ。CPU でも失敗したら今までどおり上げる。統計に `judge_fallback: {"frame": n, "why": "..."}` を書く。

テスト (`tests/test_person_instance_judge.py`): 偽の判定役が GPU で 1 回例外を出す → CPU で作り直され、変換が続き、統計に `judge_fallback` が入る。CPU でも例外 → 上がる。メモリ不足の例外は今までどおり目立つ物の切り抜きを外す側に行く。

**(b) 位置の検査が自己参照になる。** `TemporalGuard` (ブランチの `mvcodec/person.py:1100`) は、判定役が人物を見つけたフレームで、その箱 (`fallback_boxes`) を予備の結果の位置の検査 (`rejects_fallback`) に使う。gpu の段階では予備の結果は判定役自身のマスクなので、自分の箱で自分を確かめることになり、検査が必ず通る。

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 位置の検査 (`rejects_fallback`) には、前後のフレームの箱 (今の `near`・`reference`) だけを使う。判定役の箱は、合わせる範囲 (`match_to_found`) にだけ使う | 検査が独立した手がかりに戻る。直しが小さい | 人物が大きく動いた場面で、前後の箱から外れた正しい結果を捨てることがある (判定役の箱を足す前の動き) |
| B | 判定役の箱が、前後のフレームの箱を広げた範囲と重なるときだけ、判定役の箱を検査に使う | 動いた人物も通る | しきい値が 1 つ増える |

A を勧めます。4 本 (`benchmark/person_bench.py`) で A を測り、消えたフレームが person_seg_2026-12.md の RTMDet m の列より 2 割以上増えたら B にする (2 割は、案を選ぶための目安。あなたが決めること)。

テスト (`tests/test_person_instance_judge.py` か `tests/test_anime_person.py`): 前後のフレームの箱から遠い所にある予備の塊を、判定役の箱がちょうど囲んでいるとき、A では `rejected` になる (今は `matched`)。前後のフレームの箱が無い場面では、面積の上限だけで判定する (今と同じ)。

### 4 本での測り直し

`benchmark/person_bench.py` の 4 本 (実写のダンス・2D アニメ・3DCG・小さい全身) を、full と gpu で、(a)(b) を直した後に測る。動画はリポジトリに入れない (person_seg_2026-12.md の表の URL と区間)。結果を person_seg_2026-12.md に足す。

## 3. Windows 版の設定に判定役を出す

- 人物の切り抜きの設定の所に、選択肢「人物の見つけ方」: 「標準 (写真向け、CPU)」= `photo`、「実写・3DCG 向け (GPU、初回に約 116 MB を取得)」= `rtmdet-m`。既定は `photo`。
- 文言 `build.person_judge`・`build.person_judge.photo`・`build.person_judge.rtmdet_m`・`build.person_judge_hint` (10 言語)。ヒントに「2D アニメでは人物を見落とすことが増えます」と書く (実測 8 → 21)。
- `--model anime` のときだけ選べる (判定役は、アニメ向けのモデルの予備でだけ使う)。
- テスト: `tests/test_gui_options.py` で、選んだときだけ `--person-judge rtmdet-m` が引数に入る。選ばなければ今と同じ引数。すべての言語に文言がある。

## アニメで悪くなる問題 (既定を変える前に要ること)

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める、今回) | 既定は `photo` のまま。選択肢の説明で向き不向きを書く | 誰の結果も変わらない | 使う人が選ぶ必要がある |
| B (次に測る) | 両方の判定役を動かし、どちらかが人物を見つけたら採る (和) | アニメの見落としが今より増えない見込み (推測) | 予備のフレームだけ CPU の約 120 ms が足される |
| C | 動画の中身 (アニメか実写か) を自動で見分けて切り替える | 選ばなくてよい | 見分ける仕組みがまた要る。外れたときの害が大きい |

今回は A。B は 4 本で測ってから、既定を変えるかと一緒に決める。

## 手順

1. 最新の main から `feat/person-seg-release` を切り、`exp/person-seg-phase0` の 6 つのコミットを載せる (cherry-pick。衝突は main 側の変更を優先して直す)。`superpowers:using-git-worktrees` で `D:\bvp_work\wt_person_release` に置く。
2. 1 (fusion の既定) をテストから入れる (承認のあと)。
3. 2 の (a)(b) をテストから直し、4 本で測り直す。
4. ONNX を置き (あなたの作業)、`url` を入れて、EXE で `--person-judge rtmdet-m` がモデルの取得から動くことを確かめる (`--run-person-split`)。
5. 3 の画面を入れる。
6. P0-10 の手順で、GPU の段階を実機で通す。

## 完了条件 (TODO)

- 1 は既定が決まり反映されている。
- 2〜3 は EXE で `--person-judge rtmdet-m` がモデルの取得から動く。

## あなたが決めること

1. `--salient-fusion` の既定を `off` にし、`PROFILE_NEEDS` の full を (8 GiB、7 GiB) に下げるか。
2. RTMDet の ONNX を置く場所 (Hugging Face か、GitHub のリリースか)。Hugging Face ならアカウントの作業はあなた。
3. 自己参照の直し方の切り替えの目安 (消えたフレームが 2 割増えたら案 B)。
4. 1 と 2〜3 を同じリリースに入れるか、分けるか。

## 未確認

- 8〜12 GB の GPU での full の段階 (VRAM 6,066 MB は 16 GB の機種での山。ほかの機種では測っていない)。
- RTMDet の DirectML での動き (AMD の 1 機種だけ)。NVIDIA・Intel は P2-5 の報告しだい。
- 判定役の作り直し (CPU) にかかる時間。
