# MMD の GPU 描き手: 最後の合成をシェーダーに移す (案 C の 2 段目)

2026-12-09。1 段目 (`docs/superpowers/plans/2026-12-06-gpu-pack-build-stage1.md`、ブランチ feat/gpu-pack-build) の上に積む。

## 何のためか

`GpuRenderer.render` の 1 コマは今 0.47〜0.55 秒 (Tda式ミク・720p・縦横 2 倍、cProfile)。そのうち約 0.37 秒が、GPU から
2 倍の大きさの float のテクスチャを 2〜3 枚読み戻した後の numpy の合成 (真偽値の添字と混ぜ合わせ 0.24 秒、`mean` での縮小
0.10 秒) で、GPU そのものの仕事と読み戻しは約 0.04 秒、三角形の組み立て (CPU) は約 0.05 秒。合成を GPU に移して、
MMD の描いた動画を速く作れるようにする。

## 目標・目標でないこと

- 目標: 合成 (背景・不透明の上書き・地面の影・半透明の層の合計・縮小・アルファを戻す・丸め) を WGSL の計算シェーダー 1 回で
  行い、読み戻しを最終の大きさの 4 バイト/画素 1 回にする。1 コマ 0.1 秒前後 (見込み、推測)。
- 目標: 絵は今と同じ。CPU との一致は今のテストの基準 (SSIM ≥ 0.95 など) のまま通る。今の numpy の合成との差は各チャンネル
  1 段階以内。
- 目標でないこと: 三角形の組み立て (`_build_mesh`・`_camera_draw`・`_shadow_draws`・`_ground_draw`) の GPU 化、コマ同士の
  重ね合わせ (CPU で次のコマを組む間に GPU が前のコマを描く)、物理の速さ、EXE への wgpu の同梱。
- 失敗とみなすこと: 速くなっても絵が変わる (色のずれ・縁の欠け・背景画像のずれ)、GPU が使えない PC で動かなくなる。

## 作り方の案

| 案 | 中身 | 長所 | 短所 |
|---|---|---|---|
| **A (採用)** | 計算シェーダー 1 回。出力の 1 画素を 1 スレッドが受け持ち、s×s の点を合成して平均・アルファを戻す・四捨五入して u32 に詰め、storage buffer に書く。読み戻しはその buffer 1 回 | パス 1 回・中間テクスチャなし。丸めをシェーダーで numpy と同じに決められる | 計算パイプラインと storage buffer の準備が増える |
| B | 描画パス 2 回 (2 倍の大きさで合成 → 縮小して rgba8unorm) | 今の描画パスと同じ書き方 | 中間テクスチャが 1 枚増える。最後の丸めはドライバーの unorm 変換任せで 1 段階ずれうる |
| C | numpy のまま工夫 | 変更が小さい | 0.2 秒前後で頭打ち。シェーダーに移すという狙いに合わない |

ユーザーが A を選んだ (2026-12-09)。

## 決まったこと

1. `render` を 2 つに分ける: 描く所 (今の 1〜3: 不透明・地面の影の印・深さの剥がし) と、合成する所 (`_mix`、新しい計算シェーダー)。
   コマごとに `queue.submit` は 1 回のまま (合成のパスも同じ encoder に積む)。
2. 計算シェーダー `cs_mix` (WGSL、`@workgroup_size(8, 8)`) の入力:
   - 不透明の色 (今の `colour`、rgba32float)。`a > 0.5` の点を不透明とみなし、色を上書き・アルファ 1 (今と同じ)。
   - 地面の影の印 (r8unorm。無いときは 1×1 の空のテクスチャと「無し」の印)。当たる点は `rgb *= 1 - GROUND_SHADOW_OPACITY`、
     `a = a + opacity * (1 - a)`。
   - 半透明の合計 (accum。rgba32float か rgba16float。無いときは「無し」の印)。`rgb = rgb * t + acc.rgb`、`a = a * t + (1 - t)`。
   - 背景: 色なら uniform に「アルファを掛けた色」と a、画像なら 2 倍の大きさに縮めた画像のテクスチャ (今の
     `_background_pixels` と同じ PIL の BILINEAR で作り、大きさが同じ間は使い回す。1 回だけ送る)。
   - uniform: 出力の幅・高さ、s、地面の影の濃さ、上の「有る・無し」の印。
3. 合成した s×s の点を足して s² で割り、`a > 1e-6` なら rgb を a で割る (それ以外は rgb = 0)。`round(clamp(x, 0, 1) * 255)` を
   u32 に詰める (r | g<<8 | b<<16 | a<<24)。WGSL の `round` は numpy の `np.round` と同じく「ちょうど半分は偶数へ」。
4. 出力は storage buffer (幅 × 高さ × 4 バイト)。`MAP_READ` の buffer に copy して読み、`np.frombuffer(..., np.uint8)` を
   (H, W, 4) にする。返す形・型は今と同じ (uint8 の RGBA)。
5. `fits()` は、テクスチャの上限に加えて、出力の buffer が `max-storage-buffer-binding-size` に入るかも見る。入らなければ今の
   仕組みどおり CPU で描く (理由をログと report に出す)。
6. 計算パイプラインは `__init__` (`_build_pipelines`) で作る。シェーダーの組み立てに失敗したときは、1 段目の「準備に失敗したら
   CPU で描く」の仕組みにそのまま乗る。
7. 読み戻し後の numpy の合成 (今の 735〜756 行あたり) は消す。

## テスト (TDD、pytest、GPU が無い PC では今の GPU テストと同じく skip)

- 新: シェーダーの合成と、今の numpy の合成 (テストの中に参照として写す) を同じ中間テクスチャから計算し、各チャンネルの差が
  1 以内。背景は色・透明・画像、地面の影あり・なし、半透明あり・なし、s = 1 と 2 の組み合わせ。
- 新: `fits()` が storage buffer の上限を見る。
- 今の `tests/test_mmd_render_gpu.py` (CPU との SSIM ≥ 0.95 など) と `tests/test_mmd_render.py`・`test_render_modes.py` が
  そのまま通る。
- 最後に全部のテスト。

## 速さを測る

- `benchmark/mmd_speed.py --renderer gpu --pose batched --skip pose --skip figure --skip mesh` で 1 コマ (1 段目 0.490 秒)。
- `scripts/render_mmd.py` で 5 秒 720p の合計 (1 段目 78.7 秒、描く 63.0 秒)。1 段目と同じく、出来た mp4 は測った後に消す。
- 結果は `docs/PERFORMANCE.md` 7 章と `docs/research/mmd_gpu_render_2026-12.md` に書く。

## 制約

- wgpu 0.33 (venv `W:/bvp_work/venv`)、AMD RX 9070 XT (Vulkan) で測る。
- GPU の描き手はウェブ版 (Pyodide) では読まれないが、共有のコードを触るときは int64 の添字を `np.bincount` などへ渡さない。
- コミット・プッシュ・PR はユーザーが頼んだときだけ。

## 作る人に任せること

- 中間テクスチャ (剥がしの層など) を毎コマ作り直している所を使い回すか。合成を移した後に測り、1 コマの 1 割以上を占めていれば
  使い回す。
- シェーダーの中での s×s のループの書き方、bind group の組み方、テストの参照の写し方。
