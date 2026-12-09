# MMD の GPU 描き手: 最後の合成をシェーダーに移す Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `GpuRenderer.render` の読み戻し後の numpy の合成を WGSL の計算シェーダー 1 回に移し、1 コマを 0.47 秒から 0.1 秒前後にする。

**Architecture:** `render` を「描く (`_render` の前半、今の 1〜3 のパス)」と「合成する (`cs_mix`)」に分ける。`cs_mix` は出力の 1 画素を 1 スレッドで受け持ち、s×s の点の合成・平均・アルファを戻す・丸めをして u32 に詰め、storage buffer に書く。読み戻しはその buffer 1 回。

**Tech Stack:** Python 3、numpy、wgpu-py 0.33 (WGSL)、pytest。

**Spec:** `docs/superpowers/specs/2026-12-09-gpu-stage2-mix-design.md`

## Global Constraints

- venv: `W:/bvp_work/venv/Scripts/python.exe` (wgpu 0.33.0)。GPU は AMD RX 9070 XT (Vulkan)。
- 返す絵は今と同じ形・型: (settings.height, settings.width, 4) の uint8 RGBA。
- 今の numpy の合成との差は各チャンネル 1 以内。CPU との一致は今のテストの基準 (SSIM ≥ 0.95 など) のまま。
- 丸めは `round(clamp(x, 0, 1) * 255)` (WGSL の round は偶数への丸めで np.round と同じ)。アルファを戻すのは `a > 1e-6` のときだけ (それ以外 rgb = 0)。
- 共有コードで int64 の添字を `np.bincount` などへ渡さない (ウェブ版 Pyodide が 32 ビット)。
- コミットはユーザーが頼んだときだけ。各タスクのコミットの手順は、許可が出るまで飛ばす。

## Review Focus

1. 2 倍描きなしの (s = 1) 描画 — 平均のループが 1 点だけでも同じ絵になる。→ Task 1 の参照テストを s = 1 と 2 で回す。
2. 透明な背景 (background a = 0) で地面の影だけがある画素 — アルファを戻す割り算と a の式が今と同じ。→ Task 1 の参照テストに入れる (既存の `test_gpu_ground_shadow_on_a_transparent_background` も守る)。
3. 半透明の合計が rgba16float の PC (float32-blendable が無い) — シェーダーは accum の形式によらず読む。→ Task 1 で accum を f16 にした renderer でも参照テストを回す (`accum_format` を差し替え)。
4. 幅が 64 の倍数でない大きさ (例 160×120、s = 3) — 仕事の割り当ての端を超えた画素を書かない。→ 参照テストの大きさを 150×90・s = 3 にも。
5. 背景画像のある描画を何コマも続ける — 背景のテクスチャは 1 回だけ作り、毎コマ同じ。→ 既存の `test_gpu_renderer_draws_many_frames_with_one_setup` に加えて、Task 1 で背景画像の 2 コマが同じ bytes になることを確かめる。

---

### Task 1: 合成を計算シェーダーに移す

**Files:**
- Modify: `mvcodec/mmd_render_gpu.py` (`GpuRenderer.__init__`・`_build_pipelines`・`render` (641〜756 行)・`_background_pixels`、新しい `_MIX_SHADER`)
- Test: `tests/test_mmd_render_gpu.py`

**Interfaces:**
- Produces: `GpuRenderer._render(posed, camera, read_layers: bool = False) -> tuple[np.ndarray, dict | None]`。1 つ目は render と同じ uint8 の絵。read_layers が真なら 2 つ目は `{"colour": (H*s*W*s, 4) float32, "ground": (N,) bool | None, "accum": (N, 4) float32 | None, "background": (N, 4) float32}` (合成の前の中間の値。テスト用)、偽なら None。`render(posed, camera)` は `_render(posed, camera)[0]`。
- Produces: `GpuRenderer._mix_view(...)` などの内部の名前は自由。

- [ ] **Step 1: 参照テストを書く**

`tests/test_mmd_render_gpu.py` に、今の numpy の合成 (render の 735〜756 行) をそのまま写した `_reference_mix(layers, settings, s) -> np.ndarray` と、次のテストを足す。

```python
@gpu
@pytest.mark.parametrize("size,supersample", [((160, 120), 1), ((160, 120), 2), ((150, 90), 3)])
@pytest.mark.parametrize("case", ["colour", "clear", "image"])
@pytest.mark.parametrize("half_float", [False, True])
def test_gpu_mix_matches_the_numpy_mix(tmp_path, size, supersample, case, half_float):
    # 人形を半透明 (diffuse a = 0.5、may_be_transparent) にし、地面の影・輪郭線あり、セルフシャドウあり。
    # case: colour = BACKGROUND、clear = background (0, 0, 0, 0)、image = 30×40 の色の段階の background_image
    # half_float なら renderer.accum_format を rgba16float にしてから描く
    image, layers = renderer._render([(v, n)], camera, read_layers=True)
    assert layers["ground"] is not None and layers["ground"].any()
    assert layers["accum"] is not None
    expected = _reference_mix(layers, renderer.settings, renderer.s)
    assert image.shape == expected.shape and image.dtype == np.uint8
    assert np.abs(image.astype(int) - expected.astype(int)).max() <= 1
```

と、Review Focus 5 の

```python
@gpu
def test_gpu_background_image_is_the_same_on_every_frame(tmp_path):
    # background_image ありの renderer で同じ姿勢を 2 回描き、bytes が等しい
    assert first.tobytes() == second.tobytes()
```

- [ ] **Step 2: 失敗を確かめる**

Run: `W:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py -k "mix_matches or same_on_every" -q -p no:cacheprovider`
Expected: `test_gpu_mix_matches_the_numpy_mix` が `AttributeError: ... '_render'` で FAIL。

- [ ] **Step 3: `_MIX_SHADER` と計算パイプラインを足す**

別の shader module `_MIX_SHADER` (`@compute @workgroup_size(8, 8) fn cs_mix`)。bind group (group 0) は: uniform (出力の幅・高さ、s、地面の影の濃さ `mr.GROUND_SHADOW_OPACITY`、印 (地面の影あり・半透明あり・背景画像あり)、背景の色 (アルファを掛けた rgb と a))、colour (rgba32float)、ground (r8unorm、無ければ 1×1)、accum (accum_format、無ければ 1×1)、背景画像 (rgba32float、無ければ 1×1)、出力 `array<u32>` (read_write storage)。テクスチャはすべて `textureLoad` (unfilterable float)。1 点の合成の順番:

```
c = 背景 (画像なら textureLoad、そうでなければ uniform の色)
o = colour;  if o.a > 0.5 { c = vec4(o.rgb, 1) }
if 地面の影 && ground.r > 0 { c.rgb *= 1 - op;  c.a = c.a + op * (1 - c.a) }
if 半透明 { t = acc.a;  c.rgb = c.rgb * t + acc.rgb;  c.a = c.a * t + (1 - t) }
```

s×s の点を足して `s*s` で割り、`a > 1e-6` なら rgb /= a (そうでなければ 0)、`u32(round(clamp(x, 0, 1) * 255))` を r | g<<8 | b<<16 | a<<24 で書く。`gid.x >= 幅 || gid.y >= 高さ` は何もしない。パイプラインは `_build_pipelines` で作る。

- [ ] **Step 4: `render` を `_render` に分け、合成をシェーダーにする**

- 背景画像は `_background_pixels` と同じ値 (PIL BILINEAR で s 倍の大きさ、a = 1) を rgba32float のテクスチャにして持ち、大きさが変わらない間は使い回す (`self._background` をテクスチャと値の組にする)。
- 描く 1〜3 のパスの後、同じ encoder に計算パスを積み、`dispatch_workgroups(ceil(W/8), ceil(H/8))`、出力 buffer を `MAP_READ | COPY_DST` の buffer に `copy_buffer_to_buffer`、`submit` は 1 回。読み戻しは `device.queue.read_buffer` か map で、`np.frombuffer(..., np.uint8).reshape(height, width, 4)`。
- 出力 buffer と読み戻し用 buffer は大きさが同じ間は使い回す。
- read_layers が真のときだけ、今の `_read` で colour・ground・accum を読み、`background` は `_background_pixels` の値か、背景の色を全画素に並べた値を入れる。
- 735〜756 行の numpy の合成は消す。
- colour・ground・accum のテクスチャは計算パスで読むので、usage に TEXTURE_BINDING があることを確かめる (`_target` は付けている)。

- [ ] **Step 5: 新しいテストと既存の GPU テストを通す**

Run: `W:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py tests/test_mmd_render.py -q -p no:cacheprovider`
Expected: すべて PASS。

- [ ] **Step 6: 参照テストが効くことを確かめる (一時的に壊して戻す)**

シェーダーの地面の影の `1 - op` を `1 - 0.5 * op` に変えて Step 5 のコマンドが FAIL すること、元に戻して PASS することを確かめる。

- [ ] **Step 7: Commit** (許可が出るまで飛ばす)

```bash
git add mvcodec/mmd_render_gpu.py tests/test_mmd_render_gpu.py
git commit -m "perf: mix MMD GPU frames in a compute shader"
```

### Task 2: `fits()` が出力の buffer の上限も見る

**Files:**
- Modify: `mvcodec/mmd_render_gpu.py` (`GpuRenderer.fits`)
- Test: `tests/test_mmd_render_gpu.py`

**Interfaces:**
- Consumes: Task 1 の出力 buffer の大きさ = `settings.width * settings.height * 4` バイト。
- Produces: `fits() -> bool` は `max(W*s, H*s) <= max-texture-dimension-2d` かつ `settings.width * settings.height * 4 <= max-storage-buffer-binding-size`。

- [ ] **Step 1: テストを書く**

```python
@gpu
def test_gpu_fits_checks_the_output_buffer_limit(tmp_path):
    # 小さな renderer を作り、renderer.adapter を limits だけ差し替えた代わりのもの
    # (max-texture-dimension-2d は大きいまま、max-storage-buffer-binding-size = 幅*高さ*4 - 4) にすると False、
    # ちょうど幅*高さ*4 なら True
```

- [ ] **Step 2: 失敗を確かめる**

Run: `W:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py -k fits_checks -q -p no:cacheprovider`
Expected: FAIL (今の fits は buffer を見ないので True)。

- [ ] **Step 3: `fits` を直す** (上の式)

- [ ] **Step 4: 通す**

Run: `W:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py tests/test_render_modes.py -q -p no:cacheprovider`
Expected: PASS。

- [ ] **Step 5: Commit** (許可が出るまで飛ばす)

### Task 3: 速さを測り、残りの重い所を見て、文書に書く

**Files:**
- Modify: `docs/PERFORMANCE.md` (7 章)、`docs/research/mmd_gpu_render_2026-12.md`
- Modify (測った結果しだい): `mvcodec/mmd_render_gpu.py` (中間テクスチャの使い回し)

- [ ] **Step 1: 1 コマを測る**

Run: `W:/bvp_work/venv/Scripts/python.exe benchmark/mmd_speed.py --pmx "<Tda式初音ミクV4X_Ver1.00.pmx>" --motion "<[A]ddiction_Tda式.vmd>" --seconds 5 --pose batched --renderer gpu --skip pose --skip figure --skip mesh`
Expected: `render_frame_720p_ss2` の値 (1 段目 0.490 秒) を記録。モデルは `D:\3rd test mmd\Tda式初音ミクV4X_Ver1.00\Tda式初音ミクV4X_Ver1.00\Tda式初音ミクV4X_Ver1.00.pmx`、踊りは `D:\3rd test mmd\[A]ddiction_モーション\[A]ddiction_モーション\[A]ddiction_Tda式.vmd`。

- [ ] **Step 2: cProfile で 1 コマの内訳を見る**

スクラッチパッドの prof.py (GpuRenderer で 5 コマ、tottime 順)。wgpu のテクスチャ作り (`create_texture` などの proxy) が 1 コマの 1 割以上なら、剥がしの層・zbuf・depth・colour などの中間テクスチャを、大きさが同じ間は使い回すよう直し、Task 1 の Step 5 のテストを通してから Step 1 を測り直す。1 割未満なら直さない (台帳に理由を書く)。

- [ ] **Step 3: 5 秒 720p の合計を測る**

Run: `W:/bvp_work/venv/Scripts/python.exe scripts/render_mmd.py --pmx <Tda> --motion <Addiction> --seconds 5 --preset standard --renderer gpu --pose batched -o <scratchpad>/gpu.mp4 --report <scratchpad>/gpu.json`
Expected: report の `renderer_used: "gpu"`、timings の姿勢・描く・書き出し・合計を記録 (1 段目 15.1 / 63.0 / 0.7 / 78.7 秒)。mp4 は測った後に消す。

- [ ] **Step 4: 文書に書く**

`docs/PERFORMANCE.md` 7.1 の表に「GPU・合成もシェーダー」の行、7.2 の表に描く 1 コマの値と、7.1 の「内訳」の段落を新しい内訳に直す。`docs/research/mmd_gpu_render_2026-12.md` の「次にすること」の 1 を済みにして、測った値と残りの重い所を書く。

- [ ] **Step 5: 全部のテスト**

Run: `W:/bvp_work/venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`
Expected: 失敗 0 (1 段目は 2551 passed, 4 skipped, 3 xfailed)。

- [ ] **Step 6: Commit** (許可が出るまで飛ばす)
