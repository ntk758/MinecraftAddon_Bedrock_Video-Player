# P0-10 人物の切り抜きの修正を、実際の AI のモデルで確かめる: GPU (DirectML) の残り (設計、2026-12-05)

TODO.md の P0-10。CPU の分は 2026-11-15 に済んでいる ([docs/TESTING.md の 2.3](../../TESTING.md))。この文書は、残りの
GPU (onnxruntime-directml) の確認と、Minecraft での再生の確認の手順を決める。コードは変えない (確認で失敗が出たときだけ直す)。

## 目的と理由

- P0-4 (音声が映像より短いと背景の動画が切れる) と P0-9 (書き出しの ffmpeg の失敗を見落とす) の修正は、偽の切り抜きの自動テスト
  (`tests/test_person_audio_length.py`) と、CPU で動かした実際のモデルで確かめた。
- 2026-11-15 の記録の環境は「CPU (torch 2.4.1+cpu、onnxruntime 1.24.4)」(TESTING.md 2.3 の記録)。onnxruntime は CPU 版なので、
  アニメ向けのモデルは CPU で動き、段階 `full` (BiRefNet を予備に使う) と `gpu` は通っていない。
- 主な対象は Windows + onnxruntime-directml (RX 9070 XT 16 GB、RAM 32 GB)。GPU の経路は、推論の時間・目立つ物の切り抜き (BiRefNet) の
  途中での取り外し (`salient dropped at frame N`)・メモリ不足のやり直しが CPU と違う。書き出しは切り抜きと別の処理だが、フレームの
  届き方が変わっても背景の動画のフレーム数と音声の長さが正しいことを、GPU の経路でも見ておく。
- GUI のだまし絵の 5 本は、パックの中身までは確かめたが、Minecraft で再生して音声が最後まで鳴るかは未実施 (TESTING.md 2.3 の表)。

## ゴール・やらないこと・失敗とみなすこと

ゴール:
- アニメ向けのモデルの段階 `full` と `gpu` を、DirectML で 5 本の入力に通し、TESTING.md 2.3 と同じ「見るもの」をすべて満たす。
- GUI (EXE) で作っただまし絵の 5 本を Minecraft (PC) で再生し、後ろの壁の映像が最後まで流れ、音声が途中で切れないことを確かめる。
- 結果を TESTING.md 2.3 の表と記録に書く。

やらないこと:
- 切り抜きの品質の改善 (P1-8 の範囲)。
- 新しいモデル・新しい設定の追加。
- 写真向け (photo) の列の取り直し。写真向けは `PersonSegmenter(device="cpu")` (`mvcodec/person.py:107`) で、GPU を使わない作り
  なので、CPU の記録がそのまま GPU 環境の結果でもある (onnxruntime の版が違うだけ。気になるなら下の「あなたが決めること」)。

失敗とみなすこと:
- 終了コードが 0 以外、`input error` の行が出る、フレーム数が「元の映像の長さ × 10 fps」と合わない、背景の音声が映像の長さ ± 0.05 秒に
  入らない、`*.video-only.mp4`・`*.muxing.mp4` が残る、のどれか 1 つ。
- 統計の `models.anime.providers` の先頭が `DmlExecutionProvider` でない (GPU を通っていない。確認にならない)。
- Minecraft で、背景の映像が途中で止まる、または音声が映像より先に切れる (音声が映像より長い入力で、映像の長さで音が止まるのは正しい)。

## 制約

- モデルの取得は初回だけ: アニメ向け約 176 MB (`mvcodec/person.py` の冒頭の説明)、目立つ物の切り抜き約 115 MB
  (`locales/ja.json` の `build.person_anime` の文)。取得は利用者の PC で行う。
- 第三者の動画は使わない (TODO の P0-10 のリスク)。前回は「手元にある自由に使える試験用の映像 (Xiph の Kristen & Sara、
  Tears of Steel (CC BY))」をつないだ `person.mp4` を使った。比べやすいので同じ入力を勧める (あなたが決めること)。
- 既存の段階 (full / gpu / cpu / photo) とメモリ不足のやり直しは変えない。

## 今の実装

| 場所 | 中身 |
|---|---|
| `mvcodec/person.py:595` `PROFILES` | `full` (GPU + BiRefNet、長辺 640)・`gpu` (GPU、予備は写真向け)・`cpu` (長辺 480)・`photo` |
| `mvcodec/person.py:603` `PROFILE_NEEDS` | 空きの (RAM, VRAM): full 12 GiB / 12 GiB、gpu 2 / 1、cpu 2 / 0、photo 1 / 0 |
| `mvcodec/person.py:653` `profile_ladder` | 空きメモリに入る一番重い段階から並べる。環境変数 `BVP_PROFILE_NEEDS_GB` で上書きできる |
| `mvcodec/person.py:682` `make_segmenter` | `full`・`gpu` は `AnimeSegmenter(providers=None)` で、使える GPU の実行プロバイダー (`DmlExecutionProvider` / `CUDAExecutionProvider`) を先に並べる (`:280-284`) |
| `mvcodec/person.py` `AnimeSegmenter._make_fallback` | 予備は、アニメ向けが人物を見つけない最初のフレームで作る。GPU があり段階が full なら BiRefNet を作って試しの推論をする。BiRefNet が一度も要らない動画では、BiRefNet は読み込まれない |
| `mvcodec/person.py:1112` `_AudioAfterWriter`、`:1175` `_writer` | 長さの指定が無いときの 2 段の書き出し (P0-4)。終了コードと置き換え (P0-9) |
| `mvcodec/person.py:1382` `main` | `scripts/make_person_videos.py` と EXE の `--run-person-split`。`--profile`・`--stats` |
| `video_player_gui.py:1525` `_split_person` | GUI は別のプロセスで切り抜き、終了コード 3 (メモリ不足) と落ちたときは軽い段階でやり直す (`:1582-1586`)。4・5 はやり直さない |
| `build_standalone.py:71-75` | EXE は、ビルドする環境に onnxruntime があれば同梱する (DirectML 版なら GPU も使える) |

## 案

| 案 | 中身 | 良い点 | 悪い点 |
|---|---|---|---|
| A (勧める) | DirectML の Python 環境で `--profile full` と `--profile gpu` を明示して 5 本ずつ動かし、統計で GPU を通ったことを確かめる。そのあと EXE の GUI でだまし絵の 5 本を作り、Minecraft で再生する | 段階ごとに確実に通せる。前回の記録と同じ形の表になる | 手作業が 1〜2 時間 (推測) |
| B | GUI (EXE) だけで、自動で選ばれる段階に任せる | 利用者と同じ道筋 | 空きメモリしだいで full か gpu の片方しか通らない。どちらを通ったかは統計を読まないと分からない |
| C | 実物のモデルを使う pytest (`gpu_real` の印、環境変数で有効にしたときだけ動く) を足す | 次の版からも繰り返せる | GPU とモデルが要るので CI では動かない。今回の確認そのものは手作業と同じ |

勧める案は A。理由: 足りないのは「GPU の 2 つの段階を通したか」の記録で、A はそれを確実に満たす。C は A の後に、繰り返す価値があると分かったら足す (あなたが決めること)。

## 勧める案の手順

### 1. 環境の確認

```
python -c "import onnxruntime as o; print(o.__version__, o.get_available_providers())"
```
- 出力に `DmlExecutionProvider` が入っていること。入っていなければ `pip install -r requirements-directml.txt` の環境に切り替える。
- `python -c "from mvcodec.resources import gpu_memory, system_memory; print(system_memory(), gpu_memory())"` で空きを記録する
  (full は空きの RAM・VRAM が 12 GiB ずつ要る。足りないときは `--profile full` を明示しても動くが、遅くなるか BiRefNet が外れる)。

### 2. 入力 (前回と同じ作り方。TESTING.md 2.3)

前回の 5 本 (`short_audio.mp4`・`long_audio.mp4`・`base.mp4`・`sub_second.mp4`・`normal.mp4`) をそのまま使う。BiRefNet の経路を確実に通すために、
人物のいない 2 秒を頭に足した 6 本目を作る (表の 15 マスの外の追加):

```
ffmpeg -f lavfi -i "color=c=gray:s=1280x720:r=10:d=2" -i base.mp4 -filter_complex "[0:v]setsar=1[a];[1:v]scale=1280:720,fps=10,setsar=1[b];[a][b]concat=n=2:v=1:a=0[v]" -map "[v]" -c:v libx264 -pix_fmt yuv420p gap_base.mp4
ffmpeg -i gap_base.mp4 -f lavfi -i "sine=f=440:d=2" -map 0:v -map 1:a -c:v copy -c:a aac gap_short_audio.mp4
```

### 3. 実行 (入力ごとに 2 回)

```
python scripts/make_person_videos.py <入力> mask.mp4 background.mp4 --fps 10 --model anime --profile full --stats stats_full
python scripts/make_person_videos.py <入力> mask.mp4 background.mp4 --fps 10 --model anime --profile gpu --stats stats_gpu
ffprobe -v error -count_frames -show_entries stream=codec_type,duration,nb_read_frames -of csv=p=0 mask.mp4 background.mp4
```
- 入力ごとに別のフォルダで動かす (残った一時ファイルを見分けるため)。
- 見るもの (TESTING.md 2.3 と同じ) に加えて、統計の JSON で次を見る:
  - `models.anime.providers[0] == "DmlExecutionProvider"`
  - full: `fallback.model` が `salient` か。`salient` でなければ「BiRefNet は使われなかった」と書く (人物を毎フレーム見つけた動画では正常)。
    `gap_short_audio.mp4` では `salient` になるはず (推測。ならなければ理由の `fallback.why` を書く)。
  - `salient_dropped` が `null` か。外れたら、フレームと理由 (`oom` / `slow` / `error`) を書く。外れても書き出しが正しければ成功。
  - `error` が `null`。

### 4. GUI (EXE) と Minecraft

1. main から EXE を作る (`python build_standalone.py`、onnxruntime-directml の入った環境で)。
2. EXE の画面で 5 本を「アニメの人物を切り抜いて立体に (AI)」+ だまし絵にしてパックを作る。前回は写真向けで作ったので、今回はアニメ向け
   (GPU の経路) にする。処理ログの「切り抜きの設定」(`build.person_profile`) と、やり直しの行 (`build.person_retry_*`) の有無を書く。
3. パックの中の `<ID>_bg` のフレーム数と音声の長さを、前回と同じく確かめる (80・80・80・6・300 フレーム、音声 8.0・8.0・なし・0.6・30.0 秒が期待値)。
4. Minecraft (PC) に読み込み、5 本を最後まで再生する。見るもの: 後ろの壁の映像が最後のコマまで進む・音声が映像の終わりまで鳴る
   (`short_audio` は 2 秒の後は無音が正しい。`long_audio` は 8 秒で音が止まるのが正しい)・`sub_second` が止まらずに終わる。
5. Minecraft の版と端末を書く。

## 測り方 (記録の表)

DirectML の CLI (6 本 × 2 段階):

| 入力 | full: 終了コード / フレーム (人物・背景) / 背景の音声 (秒) / BiRefNet を使ったか / 外れたか | gpu: 終了コード / フレーム / 背景の音声 (秒) | 一時ファイル | 日付・環境 |
|---|---|---|---|---|
| `short_audio.mp4` | | | | |
| `long_audio.mp4` | | | | |
| `base.mp4` (音声なし) | | | | |
| `sub_second.mp4` | | | | |
| `normal.mp4` | | | | |
| `gap_short_audio.mp4` (追加) | | | | |

推論の速さ (統計の `models.*.ms.median`。参考の記録で、判定には使わない):

| 入力 | full: anime ms / salient ms | gpu: anime ms / photo ms |
|---|---|---|
| `normal.mp4` | | |
| `gap_short_audio.mp4` | | |

GUI (EXE) と Minecraft:

| 入力 | 選ばれた段階 / やり直し | `<ID>_bg` フレーム / 音声 (秒) | Minecraft: 映像が最後まで | Minecraft: 音声 | 端末 / Minecraft の版 |
|---|---|---|---|---|---|
| `short_audio.mp4` | | | | | |
| `long_audio.mp4` | | | | | |
| `base.mp4` | | | | | |
| `sub_second.mp4` | | | | | |
| `normal.mp4` | | | | | |

## テスト

- 新しい自動テストは要らない (手作業の確認)。既存の `tests/test_person_audio_length.py` (18 件)、`tests/test_person_memory.py`、
  `tests/test_anime_person.py` が通ることを、確認の前に手元で確かめる。
- 案 C を採るなら `tests/test_person_real_models.py` を足す: `BVP_REAL_MODELS=1` と `DmlExecutionProvider` があるときだけ動き、
  `make_person_videos` を `--profile gpu` で 2 秒の合成映像 (人物は無くてよい) に通して、背景のフレーム数と音声の長さを ffprobe で確かめる。
  - `test_gpu_profile_keeps_the_background_length_with_short_audio`: 音声 1 秒・映像 2 秒で、背景の音声が 2.0 ± 0.05 秒。
  - `test_gpu_profile_reports_directml`: 統計の `models.anime.providers[0]` が `DmlExecutionProvider`。

## 結果ごとに次にすること

| 結果 | 次にすること |
|---|---|
| CLI の 12 マスと Minecraft の 5 本がすべて成功 | TESTING.md 2.3 の表と記録を埋め、TODO の P0-10 を「確認済み」にする |
| CLI は成功、Minecraft で音声か映像が途中で切れる | パックの `<ID>_bg` の音声のチャンクの数と長さを見る。切り抜きでなく、パックの組み立てか再生側の問題として systematic-debugging で原因を探す |
| GPU の段階だけで書き出しが失敗 | 統計の `error` と person のログを KNOWN_ISSUES.md に書き、systematic-debugging。CPU では通るので、フレームの届き方か BiRefNet の取り外しの直後に原因がある見込み (推測) |
| `salient_dropped` が出る (書き出しは成功) | 成功として記録し、理由とフレームを書く。`slow` が出たら、VRAM の空き (始めたときの値) も書く |
| `DmlExecutionProvider` が出ない | 確認にならない。環境を直してやり直す |

## 完了条件

- 上の CLI の表 (少なくとも元の 5 本 × 2 段階の 10 マス) が埋まり、どれも成功。
- Minecraft の 5 本が成功。
- 失敗したマスがあれば、原因を KNOWN_ISSUES.md に書いてある。

## 依存

P0-4・P0-9 (どちらも v6.38.0 でリリース済み)。

## リスク

- アニメ向けのモデルは実行ごとに少し変わる (前回の記録で平均 0.24/255)。マスクを v6.37.1 と画素で比べる確認は、GPU では行わない。
- ほかのアプリが VRAM を使っていると、full で BiRefNet が `slow` で外れる。確認は他の重いアプリを閉じて行う。
- EXE をビルドした環境に onnxruntime-directml が無いと、EXE は CPU でしか切り抜かない (`build_standalone.py:71-75`)。

## あなたが決めること

1. 入力は前回と同じ試験用の映像 (Xiph・Tears of Steel) でよいか、自作の動画を撮り直すか (TODO の文は「自作の人物の動画」)。
2. 6 本目 (`gap_short_audio.mp4`、BiRefNet の経路を通すための追加) を入れるか。
3. 写真向けの列を GPU 環境の onnxruntime でも取り直すか (勧めない。写真向けは PyTorch の CPU で動き、onnxruntime を使わない)。
4. 案 C の自動テストを足すか。

## 未確認

- CI の Ubuntu の ffmpeg の版。TODO は「ffmpeg 6.1、未確認、push が要る」と書くが、`.github/workflows/ci.yml` は Ubuntu で `pytest -q` を
  動かし (ffmpeg は apt)、main の最近の CI (2026-12-02 の #229 のマージ、run 46873335474) は成功している (`gh run list` で確かめた)。
  つまり `tests/test_person_audio_length.py` は CI で通っている。版の 6.1 は確かめていない。
- GPU のメモリ不足を実際に起こしたときのやり直し (偽のセッションの自動テストだけ。TODO のテスト戦略の「実物の GPU のメモリ不足は未検証」)。
- `gap_short_audio.mp4` で BiRefNet が必ず使われるか (推測)。
