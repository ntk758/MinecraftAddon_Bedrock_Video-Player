# P3-7 ブラウザ版の AI の人物の切り抜き: 設計 (将来の構想)

- 日付: 2026-12-05
- 種類: 将来の構想。見送り中。
- TODO: [TODO.md の P3 の表](../../../TODO.md)

## 着手の条件 (TODO)

- 軽いモデルが出たとき。

## 今分かっていること

- Windows 版の人物の切り抜きのモデルは、写真向け (DeepLabV3 MobileNetV3-Large、PyTorch、約 42 MB)・アニメ向け (skytnt/anime-seg、ONNX、約 176 MB)・目立つ物 (BiRefNet_lite、ONNX、約 115 MB) (`README.ja.md:405`)。ブラウザ版には無い (PyTorch が使えないため)。
- 判定役の RTMDet-Ins m (ONNX、約 116 MB、Apache-2.0) は onnxruntime だけで動く (P1-8、ブランチ `exp/person-seg-phase0`)。
- onnxruntime のブラウザ版 (onnxruntime-web) は、実行プロバイダーに `wasm` (CPU)・`webgpu`・`webnn`・`webgl` を選べる (公式の説明、[Env flags and session options](https://onnxruntime.ai/docs/tutorials/web/env-flags-and-session-options.html)、Context7 で 2026-12-05 に確認)。
- スマートフォンでは、100 MB を超えるモデルの取得と推論が重い (TODO の見送りの理由)。

## 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 待つ。軽いモデル (目安: 20 MB 以下、ライセンスが Apache-2.0・MIT・BSD のどれか) が出たら、Windows 版の `benchmark/person_bench.py` の 4 本で今のモデルと比べ、近ければブラウザ版に入れる | 手間が無い。比べる物差しは既にある | いつになるか分からない |
| B | RTMDet-Ins s (ONNX、約 43 MB、P1-8 の測定で m に近い) を onnxruntime-web で動かす。PC のブラウザ (WebGPU) だけで出し、スマートフォンでは出さない | 今あるモデルで作れる | 43 MB の取得。アニメで見落としが増える (P1-8 の測定、RTMDet s で 2D アニメの消えたフレーム 25) |
| C | アニメ向けのモデル (約 176 MB) をそのまま使う | アニメに強い | 大きすぎる |

A を勧めます。B は、PC のブラウザで切り抜きを使いたいという要望が来たときに考えます。

## 決め手になる最初の一歩

- 候補のモデルが出たら、ONNX の大きさとライセンスを確かめ、`benchmark/person_bench.py --model <候補>` で 4 本を測る (onnxruntime の Python で、ブラウザの前に)。

## 変わるコード (B のとき)

- `web/worker.js` に onnxruntime-web を読み込み、フレームごとにマスクを作って、`convert.py --mask-video` と同じ形の入力にする。
- モデルの取得は、使う人が選んだときだけ (大きさを先に見せる)。

## 未確認

- onnxruntime-web での RTMDet の速さと、スマートフォンのブラウザでの動き。
- ブラウザ版で WebGPU が使える範囲。
