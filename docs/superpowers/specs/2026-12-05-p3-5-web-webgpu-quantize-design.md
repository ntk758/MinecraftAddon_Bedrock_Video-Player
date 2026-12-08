# P3-5 ブラウザ版の GPU の減色 (WebGPU): 設計 (将来の構想)

- 日付: 2026-12-05
- 種類: 将来の構想。条件がそろうまで着手しない。
- TODO: [TODO.md の P3 の表](../../../TODO.md)

## 着手の条件 (TODO)

- CPU と同じ結果にできる見込みが立つこと。
- 速さを測って、効くと分かること。

## 今分かっていること

- ブラウザ版は、Windows 版と同じ Python の減色を Pyodide (WebAssembly) で動かす。GPU は使わない。
- Windows 版の GPU の減色は PyTorch (`knoll_dither_torch`、`mvcodec/color.py:621`) で、CPU の `knoll_dither_indices` と同じ方式。ブラウザ版は Windows 版の CPU と同じ Python のコード (`convert.py`) を動かすので、同じ設定なら同じ減色になる。設定 (プリセット・パレット・ディザの選択肢) が両方で同じことは `tests/test_web_parity.py` が確かめる。
- ブラウザ版の変換のどこに時間がかかっているかの内訳は、`benchmark/pyodide_speed.mjs` の `--profile` で測れる。v6.23.0 (Phase 11.2) で、1 コマの変換が 128 × 72 で 62 → 49 ms、256 × 144 で 225 → 126 ms になった (CHANGELOG.md)。減色が何割かの記録は見つからなかった (未確認)。

## 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 先に測る: `pyodide_speed.mjs` で、128×72 と 256×144 の変換の内訳 (減色・区間符号・そのほか) を出す。減色が半分を超えるときだけ B に進む | 手間が小さい。P3-6 (区間符号) とどちらが効くかも分かる | 速くはならない |
| B | Knoll の減色を WGSL の計算シェーダーにし、WebGPU があれば使う。無ければ今の Python | 速くなる見込み (推測) | 同じ結果にするのが難しい。浮動小数の計算の順と丸めが CPU と違うと、パレットの選択が 1 つでも変わり、出力がずれる |
| C | 結果が少し違ってよいことにする (ブラウザ版だけ別の出力) | 作りやすい | 同じコードを動かすので同じ結果になる、今の作りを崩す |

A を勧めます。B に進むときは、CPU と同じ結果にするために、色の距離を整数で計算する形に直せるかを先に確かめる。

## 決め手になる最初の一歩

- `benchmark/pyodide_speed.mjs` の冒頭の使い方 (`python scripts/build_web.py --out web_dist`、ffmpeg でコマを書き出し、`node benchmark/pyodide_speed.mjs web_dist frames --profile`) で、128 × 72 と 256 × 144 の内訳を測り、docs/research に書く。

## 守ること

- WebGPU が無いブラウザでは今と同じ動き。
- 結果が CPU と違うなら出さない (C は採らない)。

## 未確認

- ブラウザの変換時間のうち、減色の割合。
- WebGPU が使えるブラウザと端末の範囲 (着手するときに MDN などの一次の情報で確かめる)。
