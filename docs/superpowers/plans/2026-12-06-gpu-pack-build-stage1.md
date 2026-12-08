# GPU でアドオンを速く作る (案 C の 1 段目: MMD の姿勢と描き手) 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> このプロジェクトではサブエージェントを使わない決まりなので、**superpowers:executing-plans** で 1 つずつ進める。

**Goal:** MMD の描いた動画 (Rendered Mode) と骨で動かす人物を作る時間を、選んだときだけ働く「姿勢のまとめ計算」と「GPU の描き手」で縮める。

**Architecture:** (1) `mmd.Poser` に、全コマの同じ骨を一度に計算する `pose_many` を足す (numpy、GPU ではない)。物理があるときは、物理の前の骨をまとめて計算し、物理と物理の後の骨は今までどおり 1 コマずつ解く。(2) `mvcodec/mmd_render_gpu.py` に、wgpu-py で今の `mmd_render.render` と同じ規則を描く `GpuRenderer` を作る。(3) `VideoJob`・`render_mmd.py`・`convert_image_mode.py`・GUI の MMD の画面に、選んだときだけ (1)(2) を使う設定を足す。既定は今のまま。

**Tech Stack:** Python 3.12 (DirectML と同じ venv)、numpy、wgpu-py 0.33.0 (BSD-2、選べる追加の依存)、WGSL、pytest。

**Spec:** [docs/superpowers/specs/2026-12-06-gpu-pack-build-design.md](../specs/2026-12-06-gpu-pack-build-design.md) (5 章の G1・G3、6 章の案 C、8 章の決定)

> **追加 (設計書 8 章の 6、ユーザーが 2026-12-06 に「足す」と決めた)**: 出力が同じ CPU の工夫 H1〜H4 を Task 0 として最初に行う。H5 (Rendered Mode で姿勢と描くのを重ねる) は Task 6 に入れた。

## Global Constraints

- 新しい動きは選んだときだけ働く。既定 (`--renderer cpu`・`--pose sequential`・GUI のチェックなし) の出力は今とバイト単位で同じ。
- PyTorch を必須にしない。wgpu-py も必須にしない: `requirements.txt` には入れず、`requirements-gpu-render.txt` に `wgpu==0.33.0` だけを書く。import は GPU の描き手を選んだときだけ。
- AGPL・GPL・非商用のライブラリやモデルを足さない。
- GPU が無い・wgpu-py が無い・アダプターが取れない・描く大きさが GPU の上限を超えるときは、今の CPU の描き手に戻り、理由を 1 行ログに出す (止まらない)。
- 作業フォルダーのコマの使い回し (`job_fingerprint`) は、描き手と姿勢の計算の仕方が違えば使い回さない。
- GUI の文言は 10 言語 (`locales/*.json`) すべてに足す。返事・文書・コメントは日本語。
- 数字は測ったものだけを文書に書く。push・merge・PR・タグはユーザーの許可なしにしない。コミットはユーザーが許可したときだけ (各タスクの「Commit」は許可が出ている場合に行う)。
- テストは `W:/bvp_work/venv/Scripts/python.exe -m pytest` (2026-12-08 に Dev Drive の W: に移した。下の手順の `D:/bvp_work/venv` も同じ) で動かす。GPU が要るテストは `pytest.mark.skipif(mmd_render_gpu.unavailable_reason() is not None, ...)` で、GPU の無い CI では skip。
- 1 段目の作業は worktree `W:\bvp_work\wt_gpu_stage1` (ブランチ `feat/gpu-pack-build`、origin/main d12a129 = v6.46.0 から。2026-12-08)。

## Review Focus

1. **wgpu-py が入っていない・GPU が無い PC で `--renderer gpu` を選ぶ** → CPU の描き手で最後まで描き、ログに「GPU の描き手を使えないので CPU で描きます: <理由>」が出る。Task 6 のテスト `test_gpu_renderer_falls_back_when_unavailable` で押さえる。
2. **縦横 2 倍の 1440p や 4K で、テクスチャの一辺が GPU の上限 (`device.limits["max-texture-dimension-2d"]`) を超える** → 描き始める前に CPU に戻る。Task 6 の `test_gpu_renderer_falls_back_when_too_large`。
3. **前に CPU で描いた作業フォルダーのコマを、GPU を選んで描き直すとき** → 使い回さない (逆も)。Task 6 の `test_renderer_is_part_of_the_fingerprint`。
4. **テクスチャの無い材質・読めないテクスチャ・半透明が 8 枚より多く重なる画素** → 落ちない。重なりが 8 枚までは CPU と同じ順で重なる。Task 4 の `test_gpu_transparency_matches_cpu_up_to_eight_layers` と `test_gpu_draws_materials_without_textures`。
5. **IK の無いモデル・踊りの最後のキーより後のコマ・ボーンモーフのある表情** → `pose_many` が `pose` と同じ結果。Task 1 の `test_pose_many_matches_pose_after_the_last_key` と `test_pose_many_applies_bone_morph_offsets`。

---

## File Structure

| ファイル | 役目 |
|---|---|
| `mvcodec/mmd.py` (変更) | `Poser.pose_many` (物理なし) と、物理ありの前半 `Poser.pose_many_before_physics`・後半 `Poser.finish_pose` |
| `mvcodec/mmd_physics.py` (変更) | `cross3` (Task 0 の H2)、`simulate(..., batched=False, on_frame=None)`: True なら前半をまとめて計算する。`on_frame` は H5 (Task 6) |
| `image_mode/rig_anim.py` (変更) | `pose_song(..., batched=False)`・`PosedDance(..., batched=False)`・`mmd_figure`/`mesh_figure` へ通す |
| `mvcodec/mmd_render_gpu.py` (新規) | `unavailable_reason()`・`GpuRenderer`。WGSL はこのファイルの文字列に持つ |
| `mvcodec/mmd_video.py` (変更) | `VideoJob.renderer`・`VideoJob.pose`、GPU のときは 1 プロセスで描く、戻る処理、指紋 |
| `scripts/render_mmd.py` (変更) | `--renderer {cpu,gpu}`・`--pose {sequential,batched}` |
| `convert_image_mode.py` (変更) | `--pose {sequential,batched}` を人物 (`mmd_glass_entry`) に通す |
| `gui_mmd.py`・`video_player_gui.py`・`locales/*.json` (変更) | 「GPU で速く作る」のチェック (glass の `gpu_fast`) |
| `requirements-gpu-render.txt` (新規) | `wgpu==0.33.0` |
| `convert_image_mode.py`・`convert.py`・`image_mode/rig.py` (変更) | Task 0 の H1・H4・H3 (出力は同じ) |
| `tests/test_speedups_identical.py` (新規) | Task 0 の、今の出力と同じことのテスト |
| `tests/test_mmd_pose_many.py`・`tests/test_mmd_render_gpu.py` (新規) | 下の各タスクのテスト |
| `docs/PERFORMANCE.md`・`CHANGELOG.md`・`docs/research/` (変更) | 測った結果 (Task 8) |

---

### Task 0: 出力を変えずに CPU で速くする (H1〜H4)

設計書 5 章の H1〜H4 (8 章の 6 でユーザーが「足す」と決めた)。どれも **今の出力とバイト列 (値) が同じ** ことを先にテストで押さえてから書き換える。選ぶ設定は足さない (既定のまま速くなる)。H は互いに独立なので、1 つずつ Step 1〜5 を回し、H ごとにコミットする。

**Files:**
- Modify: `convert_image_mode.py` (H1: `build_files` の「4. パックを組む」のシートのループ、`build_glass_files` のシートのループ 2 か所)、`mvcodec/mmd_physics.py` (H2)、`image_mode/rig_anim.py`・`image_mode/rig.py` (H3)、`convert.py` (H4: `scene_score`・`analyze_gops`)
- Test: `tests/test_speedups_identical.py` (新規)

**Interfaces:**
- Produces:
  - H1: `convert_image_mode.encode_sheets(sheets: list[Image.Image], sheet_format: str, png_optimize: bool, jpeg_quality: int, workers: int = SHEET_WORKERS) -> list[tuple[str, bytes]]` — `sheet_file` を `ThreadPoolExecutor` で並べ、**入力と同じ順** で返す。`SHEET_WORKERS = min(8, os.cpu_count() or 1)`。シートのループは「`encode_sheets` で作ってから、今と同じ順で `put`」に変える。
  - H2: `mmd_physics.cross3(a: np.ndarray, b: np.ndarray) -> np.ndarray` — `np.cross(a, b)` (最後の軸が 3) と同じ式・同じ項の順 (`a1*b2 - a2*b1`, `a2*b0 - a0*b2`, `a0*b1 - a1*b0`)。`mmd_physics.py` の `np.cross` を全部これに替える (`rotation_between`・`ChainPhysics` の中も)。
  - H3: `rig.build_rig` はそのまま。`rig.with_texels(rig: Rig, model, materials, texels: int) -> Rig` — `fine` だけを `fine_surface(model, materials, grid, texels)` で作り直した `dataclasses.replace(rig, fine=...)`。`figure_from_dance(..., built: rigmod.Rig | None = None)` — 渡されたらボクセル数が同じとき `build_rig` を呼ばず `with_texels` を使う。`mmd_figure` の作り直しのループは、ボクセル数が前の試行と同じときだけ前の `Rig` を渡す。`rig_face.build_patches` は今のまま毎回呼ぶ (`Rig` を書き換えないことをテストで確かめる)。
  - H4: `convert.SceneFeatures` (NamedTuple: `pixels: np.ndarray (float32)`, `hist: np.ndarray (int64, 32)`, `edges: np.ndarray | None`) と `convert.scene_features(frame) -> SceneFeatures`・`convert.scene_score_features(a: SceneFeatures, b: SceneFeatures) -> float`。ヒストグラムは `np.bincount((pixels // 8).astype(np.int64).ravel(), minlength=32)`。`scene_score(a, b)` は `scene_score_features(scene_features(a), scene_features(b))` にして残す。`analyze_gops` は前のコマの `SceneFeatures` を持ち回り、1 コマにつき 1 回だけ作る。

- [ ] **Step 1: テストを書く** (今のコードの結果を、書き換える前に関数の中で作って比べる。古い実装はテストの中に写す)

```python
def test_encode_sheets_matches_sheet_file_in_order():        # 色の違う 1280×1441 のシート 12 枚、png と jpeg の両方
    assert cim.encode_sheets(sheets, fmt, False, 90) == [cim.sheet_file(s, fmt, False, 90) for s in sheets]

def test_image_mode_pack_bytes_do_not_change():               # build_files の files を、encode_sheets を 1 本 (workers=1) にしたものと 8 本で比べる
    assert files_workers_1 == files_workers_8

def test_cross3_is_bit_identical_to_np_cross():               # 乱数 (1000, 3)、(3,) と (N, 3) の組、0 や -0.0・大きい値を含む
    assert cross3(a, b).tobytes() == np.cross(a, b).tobytes()

def test_physics_pose_is_bit_identical_with_cross3(tmp_path):  # mmd_fixture の人形 (剛体あり)、standard、60 コマ
    # mmd_physics.np.cross に戻した版 (monkeypatch で cross3 を np.cross にする) と比べる
    assert new.tobytes() == old.tobytes()

def test_with_texels_equals_build_rig_with_those_texels(tmp_path):  # 人形で texels=2 を作り、with_texels(…, 1) と build_rig(texels=1) を比べる
    assert rigs_equal(rig.with_texels(r2, model, materials, 1), rig.build_rig(..., texels=1))

def test_mmd_figure_retry_output_does_not_change(tmp_path, monkeypatch):  # max_sheet を小さくして 1 回目を SheetOverflow にする
    # built を使い回さない版 (figure_from_dance の built を常に None にする) と同じ figure (animation の文字列・シートのバイト列)
    assert figure_new == figure_old

def test_scene_score_features_match_the_old_scene_score():   # 乱数のコマ 50 枚 (8×8・128×72・1×5)、古い式をテストに写して比べる
    assert [scene_score_features(...)] == [old_scene_score(...)]   # == で比べる (許容差なし)

def test_analyze_gops_boundaries_do_not_change():             # testsrc2 を使わず、乱数の場面を 3 つつないだコマ列
    assert convert.analyze_gops(frames) == old_analyze_gops(frames)
```

- [ ] **Step 2: 落ちるのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_speedups_identical.py -q`
Expected: FAIL (`encode_sheets`・`cross3`・`with_texels`・`scene_features` が無い)

- [ ] **Step 3: 書く** (上の Interfaces のとおり。H ごとに Step 4 を通してから次へ)

- [ ] **Step 4: 通るのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_speedups_identical.py tests/test_image_mode_convert.py tests/test_image_rig.py tests/test_image_rig_anim.py tests/test_mmd.py tests/test_mmd_face_physics.py tests/test_palette_weight.py -q`
Expected: PASS

- [ ] **Step 5: 時間を測って記録する** (設計書 3.7 節と同じ道具・同じ入力。出来た物は消す)

Run: `png_par.py`・`phys_cross.py`・`fig_retry.py`・`scene_cache.py` (bench フォルダー)。`plain_runs.sh` の 128×72 CPU を 2 回。
Expected: 3.7 節と同じ向きに縮み、`phys_cross.py` の `identical bytes: True`。数字は Task 8 で `docs/PERFORMANCE.md` に書く。

- [ ] **Step 6: Commit** (許可があれば。H ごとに 1 つ)

```bash
git add convert_image_mode.py tests/test_speedups_identical.py
git commit -m "perf(image): encode sheets on threads, same bytes"
```

### Task 0b: 自動パレットの計算を「大きさ重視 / 速さ重視」から選べるようにする

設計書 8 章の 7 の決定 (ユーザー、2026-12-08)。**既定は size** で、出力は今と同じ。

**Files:**
- Modify: `mvcodec/auto_palette.py` (`generate_auto_palette(..., priority="size")`)、`convert.py` (`--palette-priority`、`generate_auto_palette` に渡す所、`analyze_gops`)、`convert_image_mode.py` (自動パレットを使う所があれば同じ引数)、`video_player_gui.py`・`gui_options.py` (設定の行)、`locales/*.json` (10 言語)
- Test: `tests/test_palette_priority.py` (新規)

**Interfaces:**
- Produces: `auto_palette.PALETTE_PRIORITIES = ("size", "speed")`。`generate_auto_palette(..., priority: str = "size")` — `"speed"` なら `import torch` をせず `_kmeans_select_numpy` (GPU の device は使わない)。`"size"` は今の動き (torch があれば torch、無ければ numpy)。`convert.py --palette-priority {size,speed}` (既定 size)。GUI の設定キー `palette_priority` (既定 "size")、翻訳キー `options.palette_priority`・`options.palette_priority_size`・`options.palette_priority_speed` (名前は既存の GUI の決まりに合わせてよい)。

- [ ] **Step 1: テストを書く**

```python
def test_size_priority_is_the_default_and_keeps_the_output():   # 乱数のコマ、priority を渡さない版と "size" が同じブロックの列
def test_speed_priority_does_not_import_torch(monkeypatch):     # sys.modules["torch"] を壊れた物にしても "speed" は動く
def test_speed_priority_matches_the_numpy_kmeans():             # torch を読めなくした "size" (ブラウザ版の経路) と同じブロックの列
def test_convert_cli_palette_priority_defaults_to_size():       # convert.parse_args の既定と選択、不正な値は弾く
def test_gui_passes_the_palette_priority():                     # GUI の設定から convert の引数に --palette-priority speed が渡る
```

- [ ] **Step 2: 落ちるのを確かめる** → **Step 3: 書く** → **Step 4: 通るのを確かめる** (`tests/test_palette_priority.py tests/test_i18n.py tests/test_gui_options.py tests/test_palette_weight.py`)
- [ ] **Step 5: 時間とサイズを測る** (設計書 3.7 節と同じ 128×72・30 秒。size と speed の合計時間と `frames.js` の大きさ)

### Task 1: 物理なしの姿勢をまとめて計算する (`Poser.pose_many`)

**Files:**
- Modify: `mvcodec/mmd.py` (`Poser` クラス、`pose` の後)
- Test: `tests/test_mmd_pose_many.py`

**Interfaces:**
- Produces: `Poser.pose_many(self, tracks: dict, frames: np.ndarray, bone_offsets: list[dict | None] | None = None, use_ik: bool = True) -> np.ndarray` — 形 (F, B, 4, 4)、float64。`bone_offsets` はコマごとの `morph_bone_offsets` の結果 (無いコマは None)。`pose(tracks, f, bone_offsets=o)` を各コマで呼んだのと同じ値。

- [ ] **Step 1: テストを書く** (`tests/mmd_fixture.write_doll` の人形。IK のあるキーは `tests/test_mmd.py::test_leg_ik_reaches_the_target_and_bends_the_knee_forward` と同じ作り方)

```python
def per_frame(poser, tracks, frames, offsets=None):
    return np.stack([poser.pose(tracks, float(f), bone_offsets=None if offsets is None else offsets[i])
                     for i, f in enumerate(frames)])

def test_pose_many_matches_pose_with_ik(tmp_path):        # 足 IK を動かすキー、frames = np.arange(0, 61, 1.5)
    assert np.abs(poser.pose_many(tracks, frames) - per_frame(poser, tracks, frames)).max() < 1e-5

def test_pose_many_matches_pose_after_the_last_key(tmp_path):  # frames = [0, 30, 45, 90] (最後のキーは 30)
    ...同じ比較 < 1e-5

def test_pose_many_applies_bone_morph_offsets(tmp_path):  # extras=True の人形、モーフ「うなずき」を 0〜1 で
    offsets = [mmd.morph_bone_offsets(model, {"うなずき": w}) for w in np.linspace(0, 1, len(frames))]
    ...同じ比較 < 1e-5

def test_pose_many_without_tracks_is_the_rest_pose(tmp_path):
    out = poser.pose_many({}, np.array([0.0, 10.0]))
    assert np.allclose(out, np.broadcast_to(np.eye(4), out.shape))

def test_pose_many_without_ik_matches_pose_without_ik(tmp_path):  # use_ik=False
    ...同じ比較 < 1e-5
```

- [ ] **Step 2: 落ちるのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_pose_many.py -q`
Expected: FAIL (`AttributeError: 'Poser' object has no attribute 'pose_many'`)

- [ ] **Step 3: `Poser.pose_many` を書く**

`pose` と同じ順 (`self.order`) で骨をたどり、各骨の値をコマ方向の配列 (F, 4) / (F, 3) で持つ。`sample_track` はコマごとに呼んでよい (キーの補間は今の関数を使い、値だけ配列にする)。`_quat_mul`・`_quat_matrix`・`_slerp` のコマ方向版 (`_quat_mul_many(a: (F,4), b: (F,4)) -> (F,4)` など) を同じ式・同じ項の順で書く。IK (`_solve_ik`) は前のコマを使わない (毎コマ踊りの値から始める) ので、コマ方向にまとめられる: 繰り返しのループと links のループは残し、`continue`・`break` の条件はコマごとのマスクにする (マスクが偽のコマは値を変えない)。`_update_subtree` はマスクの立ったコマだけ更新する。

- [ ] **Step 4: 通るのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_pose_many.py tests/test_mmd.py -q`
Expected: PASS

- [ ] **Step 5: Commit** (許可があれば)

```bash
git add mvcodec/mmd.py tests/test_mmd_pose_many.py
git commit -m "feat(mmd): pose_many computes every frame of a bone at once"
```

### Task 2: 物理ありの姿勢の前半をまとめる (`simulate(batched=True)`)

**Files:**
- Modify: `mvcodec/mmd.py` (`Poser.pose` を前半と後半に分ける)、`mvcodec/mmd_physics.py:861` (`simulate`)
- Test: `tests/test_mmd_pose_many.py`
- Create: `tests/data/pose_doll_reference.npy` (書き直す前の `Poser.pose` の結果。Step 1 で作る)

**Interfaces:**
- Consumes: Task 1 の `pose_many` の中の、コマ方向の骨の計算。
- Produces:
  - `Poser.pose_many_before_physics(tracks, frames, bone_offsets=None) -> PoseState` — `PoseState` は `@dataclass` で `motion_rot (F,B,4)`・`motion_pos (F,B,3)`・`local_rot (F,B,4)`・`local_pos (F,B,3)`・`g_rot (F,B,4)`・`g_pos (F,B,3)`・`stop: int` (最初の「物理後」の骨の `self.order` の中の位置。無ければ `len(order)`)。
  - `Poser.finish_pose(state: PoseState, number: int, physics=None) -> np.ndarray` — コマ `number` の (B, 4, 4)。`pose` の「物理を呼ぶ所から後」と同じ処理。
  - `Poser.pose` は、この 2 つを 1 コマで呼ぶ形に書き直してよい。ただし既定の経路の結果はバイト単位で今と同じであること (Step 1 の最後のテスト)。
  - `simulate(model, poser, tracks, frames, preset=..., morph_bones=None, progress=None, frame_rate=..., batched: bool = False) -> np.ndarray` (F, B, 4, 4) float32。

- [ ] **Step 1: テストを書く**

```python
def test_simulate_batched_matches_sequential(tmp_path):   # extras=True の人形 (髪の剛体 3 つ)、preset "standard"、60 コマ
    a = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, "standard")
    b = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, "standard", batched=True)
    assert np.abs(a - b).max() < 1e-4        # 物理は前のコマの結果に積み重なるので、Task 1 より緩い

def test_simulate_batched_light_preset_matches(tmp_path):  # preset "light" (鎖) で同じ比較 < 1e-4

def test_simulate_batched_with_bone_morphs_matches(tmp_path):  # morph_bones を渡して同じ比較 < 1e-4

def test_sequential_pose_is_unchanged(tmp_path):
    # 書き直す前の Poser.pose の結果を、このテストを書いた時点で tests/data/pose_doll_reference.npy に保存しておき、
    # 書き直した後の pose がバイト単位で同じことを確かめる (既定の経路を変えない約束)
    assert np.array_equal(per_frame(poser, tracks, frames), np.load(REFERENCE))
```

- [ ] **Step 2: 落ちるのを確かめる** (`test_sequential_pose_is_unchanged` は参照を作った直後なので通る。ほかは `TypeError: unexpected keyword 'batched'`)

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_pose_many.py -q`

- [ ] **Step 3: `PoseState`・`pose_many_before_physics`・`finish_pose` を書き、`simulate` の `batched` を足す**

`batched=True` のとき: `morph_bones` があれば全コマ分の offsets を先に作り、`pose_many_before_physics` を 1 回。その後コマの順に `finish_pose(state, number, callback)` (callback は今と同じ `physics.callback(settle=number == 0)`)。progress は今と同じ間隔で呼ぶ。

- [ ] **Step 4: 通るのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_pose_many.py tests/test_mmd.py tests/test_mmd_face_physics.py tests/test_mmd_hair_layers.py -q`
Expected: PASS

- [ ] **Step 5: Commit** (許可があれば)

### Task 3: 姿勢のまとめ計算を選べるようにする (`--pose batched`)

**Files:**
- Modify: `image_mode/rig_anim.py:157` (`pose_song`)、`:487` (`PosedDance.__init__`)、`:596` (`mmd_figure`)、`:626` (`mesh_figure`)、`convert_image_mode.py` (`parse_args`・`mmd_glass_entry`・`_build_with_figures`)
- Test: `tests/test_mmd_pose_many.py`、`tests/test_image_rig_anim.py` に追記

**Interfaces:**
- Consumes: Task 1 `Poser.pose_many`、Task 2 `simulate(batched=...)`。
- Produces: `pose_song(poser, tracks, frames, progress=None, batched: bool = False)`、`PosedDance(..., batched: bool = False)`、`mmd_figure(..., batched: bool = False)`・`mesh_figure(..., batched: bool = False)`。`convert_image_mode.py --pose {sequential,batched}` (既定 sequential)。`mmd_glass_entry(..., pose: str | None = None)` (None なら `args.pose`)。

- [ ] **Step 1: テストを書く**

```python
def test_posed_dance_batched_matches_sequential(tmp_path):     # 人形と踊り、physics None と "standard"
    a = rig_anim.PosedDance(pmx, vmd, seconds=2, log=lambda *_: None, physics=p)
    b = rig_anim.PosedDance(pmx, vmd, seconds=2, log=lambda *_: None, physics=p, batched=True)
    assert np.abs(a.skins - b.skins).max() < 1e-4

def test_convert_image_mode_pose_flag_defaults_to_sequential():
    assert convert_image_mode.parse_args(["x.pmx"]).pose == "sequential"
    assert convert_image_mode.parse_args(["x.pmx", "--pose", "batched"]).pose == "batched"

def test_figure_with_batched_pose_has_the_same_shape(tmp_path):  # mmd_figure を両方で作り、figure["quads"]・
    # ボーンの数・シートの大きさが同じ (アニメーションの値は丸めで違ってよい)
```

- [ ] **Step 2: 落ちるのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_pose_many.py tests/test_image_rig_anim.py -q`

- [ ] **Step 3: 引数を通す** (`PosedDance` は `batched` を `simulate` と `pose_song` に渡すだけ。`--pose` の help は「batched: 全コマの姿勢をまとめて計算する (速い。結果は丸めの差だけ違う)」)

- [ ] **Step 4: 通るのを確かめる** (同じコマンドに `tests/test_image_mode_convert.py` を足して PASS)

- [ ] **Step 5: Commit** (許可があれば)

### Task 4: GPU の描き手 — 不透明な面・テクスチャ・トゥーン・スフィア・鏡面・背景・縦横 N 倍

**Files:**
- Create: `mvcodec/mmd_render_gpu.py`、`requirements-gpu-render.txt`、`tests/test_mmd_render_gpu.py`

**Interfaces:**
- Consumes: `mmd_render.Scene`・`Camera`・`RenderSettings` と、定数 (`LIGHT_*`・`ALPHA_OPAQUE`・`ALPHA_DISCARD`・`SHARED_TOON_SHADOW`・`TOON_SOFTNESS`・`EDGE_PIXELS_AT_720`・`NEAR`・`FLAG_*`・`SPHERE_*`)。式は `mmd_render._shade`・`_toon_shade`・`_sample`・`render` と同じ。
- Produces:
  - `unavailable_reason() -> str | None` — wgpu-py が import できない・アダプターが取れないときの理由 (日本語 1 行)。使えるなら None。結果は 1 回だけ調べて覚える。
  - `RENDERER_VERSION = 1`
  - `class GpuRenderer: __init__(self, scenes: list[mmd_render.Scene], settings: mmd_render.RenderSettings)` — 面・UV・材質・テクスチャを GPU に送る (1 回)。`fits(self) -> bool` (縦横 N 倍の大きさが `max-texture-dimension-2d` 以内か)。`render(self, posed: list[tuple[np.ndarray, np.ndarray]], camera: mmd_render.Camera) -> np.ndarray` — `posed` は scenes と同じ順の (頂点 (V,3), 法線 (V,3))。戻り値は `mmd_render.render` と同じ RGBA (H, W, 4) uint8。材質モーフ・UV モーフは、呼ぶ前に `Scene.posed` が作り直した `Scene` の配列を毎コマ送り直す (変わったときだけ)。

- [ ] **Step 1: テストを書く** (`tests/test_mmd_render.py` の `doll`・`front_camera`・`red`・`background` を import して使う)

```python
gpu = pytest.mark.skipif(mmd_render_gpu.unavailable_reason() is not None, reason="GPU の描き手が使えない")

def draw_gpu(scene, camera, skin=None, weights=None, size=(160, 120), **options): ...  # draw と同じ引数

@gpu
def test_gpu_front_view_shows_the_face_marker_and_the_back_view_hides_it(tmp_path): ...  # CPU 版と同じ assert
@gpu
def test_gpu_model_left_is_on_the_viewers_right(tmp_path): ...
@gpu
def test_gpu_vertex_morph_changes_the_face(tmp_path): ...
@gpu
def test_gpu_supersampling_keeps_the_size_and_smooths_edges(tmp_path): ...
@gpu
def test_gpu_draws_materials_without_textures(tmp_path): ...  # テクスチャ番号 -1 と、読めないファイル名の材質
@gpu
@pytest.mark.parametrize("options", [dict(edges=False, self_shadow=False, ground_shadow=False)])
def test_gpu_matches_cpu(tmp_path, options):
    # 人形を 3 つの姿勢・2 つのカメラで、CPU と GPU で描き、背景でない画素の SSIM >= 0.97、PSNR >= 30 dB
    # (mvcodec.image_metrics.ssim(a, b) と psnr(a, b, mask) を使う。mask は CPU と GPU のどちらかで背景でない画素)

def test_unavailable_reason_is_a_sentence_or_none():
    reason = mmd_render_gpu.unavailable_reason()
    assert reason is None or (isinstance(reason, str) and reason)
```

- [ ] **Step 2: wgpu-py を入れて、落ちるのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m ensurepip` (この venv には pip が無い。uv も PATH に無い) → `D:/bvp_work/venv/Scripts/python.exe -m pip install -r requirements-gpu-render.txt` → `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py -q`
Expected: FAIL (`ModuleNotFoundError: mvcodec.mmd_render_gpu`)

- [ ] **Step 3: `mmd_render_gpu.py` を書く**

作り: アダプターは `wgpu.gpu.request_adapter_sync(power_preference="high-performance")`、デバイスは `request_device_sync()`。窓は作らず、描く先は `rgba32float` (色) と `depth32float` のテクスチャ、結果は `copy_texture_to_buffer` → `queue.read_buffer` で読む (wgpu-py の `tests/renderutils.py` の流れ)。
- 頂点の変形 (スキニング) は CPU の `Scene.posed` の結果を毎コマ送る (変形は 1 コマ 0.01 秒で小さい。3.4 節)。
- パス 1 (不透明): 頂点シェーダーで `_project` と同じ投影 (焦点 `focal = (H/2)/tan(fov/2)`、y は下向き、`z > NEAR` でない三角形は捨てる)、表と裏は `area * winding` で決め、両面でない材質の裏は捨てる。フラグメントシェーダーで `_fragment_alpha` のアルファを求め、`alpha < ALPHA_OPAQUE` は捨てる。深さは `1/z` の補間 (CPU と同じ遠近の補正)。色は `_shade` と同じ式 (ベース = clip(diffuse × light + ambient)、テクスチャの双線形の繰り返し、スフィア (乗算・加算)、トゥーン (モデルの画像の縦 1 列か、共有トゥーンの式)、鏡面)。材質の値とモーフの乗算・加算は storage buffer、テクスチャは材質ごとの texture を `texture_2d_array` に詰めず、材質ごとに bind group を替えて描く (描く呼び出しは材質の数だけ)。
- 背景: 色か画像 (`background_image` を縦横 N 倍の大きさに双線形で拡大して送る)。
- 縦横 N 倍の縮小とアルファの割り戻しは、読み戻した後に `render` の最後と同じ numpy の式で行う。

- [ ] **Step 4: 通るのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py tests/test_mmd_render.py -q`
Expected: PASS (GPU の無い環境では GPU のテストが skip)

- [ ] **Step 5: Commit** (許可があれば)

### Task 5: GPU の描き手 — 輪郭線・半透明・セルフシャドウ・地面の影

**Files:**
- Modify: `mvcodec/mmd_render_gpu.py`
- Test: `tests/test_mmd_render_gpu.py`

**Interfaces:**
- Consumes: Task 4 の `GpuRenderer`。`mmd_render.build_shadow_map` と同じ地図の大きさと向き (`SHADOW_QUALITIES`・`SHADOW_MAP_MIN/MAX`・`SHADOW_NORMAL_OFFSET`・`SHADOW_MAX_BIAS`・`SHADOW_BACK_RAMP`・`SHADOW_ALPHA`・PCF の格子)、`_apply_ground_shadow` の式 (`GROUND_SHADOW_OPACITY`・`GROUND_SHADOW_TOLERANCE`・`GROUND_MIN_LIGHT_Y`)。
- Produces: `GpuRenderer.render` が `settings.edges`・`self_shadow`・`ground_shadow` を CPU と同じ意味で描く。`MAX_PEEL_LAYERS = 8`。

- [ ] **Step 1: テストを書く** (`tests/test_mmd_shadow.py` の `build`・`pixel`・`patch`・`brightness` を使う)

```python
@gpu
def test_gpu_edges_draw_an_outline_in_the_edge_colour(tmp_path): ...       # test_mmd_render と同じ assert
@gpu
def test_gpu_transparent_material_blends_with_what_is_behind(tmp_path): ...
@gpu
def test_gpu_transparency_matches_cpu_up_to_eight_layers(tmp_path):
    # 半透明の板を 8 枚と 10 枚重ねた場面。8 枚は CPU との画素の差の最大 <= 2 (0〜255)。10 枚は落ちずに描けて、
    # 手前の 8 枚が CPU と同じ順で重なる (奥の 2 枚は捨ててよい)
@gpu
def test_gpu_box_casts_a_shadow_onto_the_plane(): ...                      # test_mmd_shadow と同じ assert
@gpu
def test_gpu_box_casts_a_shadow_onto_itself(): ...
@gpu
def test_gpu_lit_sides_of_a_box_have_no_acne(): ...
@gpu
def test_gpu_flags_decide_who_casts_and_who_receives(): ...
@gpu
def test_gpu_ground_shadow_on_a_transparent_background(): ...
@gpu
def test_gpu_matches_cpu_with_everything_on(tmp_path):   # Task 4 の比較を edges・影すべて有効で。SSIM >= 0.95、PSNR >= 28 dB
```

- [ ] **Step 2: 落ちるのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py -q`

- [ ] **Step 3: 書く**

- 輪郭線: `_build_mesh` の殻と同じ (頂点を `size × edge_scale × edge_pixels × z / focal` だけ法線の向きへ広げ、殻の裏の面だけ描く)。不透明なら パス 1 で、半透明ならパス 2 で。
- 半透明: パス 1 の深さより手前の、`ALPHA_DISCARD < alpha < ALPHA_OPAQUE` の画素を、深さの剥がし (depth peeling) で手前から最大 `MAX_PEEL_LAYERS` 層取り出し、奥の層から順に `out = out × (1 − a) + c × a` で重ねる (`_composite` と同じ式・同じ奥から手前の順)。
- セルフシャドウ: ライトから見た深さの地図を、CPU と同じ大きさ・同じ向き・同じ格子の位置 (`test_shadow_map_grid_does_not_swim_when_the_model_moves` の約束) で描き、フラグメントシェーダーで `_ShadowView.occlusion` と同じ PCF・バイアスを引く。
- 地面の影: CPU と同じく、モデルを y=0 へ光の向きに押しつぶした三角形を描き、`GROUND_SHADOW_OPACITY` で暗くする。

- [ ] **Step 4: 通るのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py tests/test_mmd_shadow.py tests/test_mmd_render.py -q`
Expected: PASS

- [ ] **Step 5: Commit** (許可があれば)

### Task 6: 描いた動画で GPU の描き手と姿勢のまとめ計算を選べるようにする

**Files:**
- Modify: `mvcodec/mmd_video.py` (`VideoJob`・`job_fingerprint`・`render_video`)、`scripts/render_mmd.py` (`parse_args`・`main`)
- Test: `tests/test_mmd_render_gpu.py`、`tests/test_mmd_render.py` に追記

**Interfaces:**
- Consumes: Task 3 `PosedDance(batched=...)`、Task 4・5 `unavailable_reason`・`GpuRenderer`。
- Produces:
  - `VideoJob.renderer: str = "cpu"` (`"cpu" | "gpu"`)、`VideoJob.pose: str = "sequential"` (`"sequential" | "batched"`)。`RENDERERS = ("cpu", "gpu")`、`POSES = ("sequential", "batched")`。
  - `job_fingerprint` に `"renderer": "cpu:<mmd_render.RENDERER_VERSION>"` か `"gpu:<mmd_render_gpu.RENDERER_VERSION>"` と `"pose"` を入れる。既定の job の指紋のほかの値は今と同じ (`"renderer"` の値の形だけが変わるので、`"version"` を 1 → 2 に上げ、古い作業フォルダーは描き直す)。
  - `render_video` の report に `"renderer_used": "cpu" | "gpu"` と、戻ったときの `"renderer_fallback": "<理由>"`。
  - `render_mmd.py --renderer {cpu,gpu}` (既定 cpu)・`--pose {sequential,batched}` (既定 sequential)。
  - H5 (設計書 5 章): `mmd_physics.simulate(..., on_frame: Callable[[int, np.ndarray], None] | None = None)` — 各コマの姿勢を `out[number]` に書いた直後に呼ぶ。`rig_anim.PosedDance(..., on_frame=None)` はそれを通す。`render_video` は、**カメラの VMD があるとき** (`dance.camera_keys` が空でない) だけ、描くプロセスを姿勢の計算の前に起こし (PMX の読み込みと `Scene` を重ねる)、`on_frame` で出来たコマから `submit` する。カメラの VMD が無いとき (固定のカメラは全部の姿勢から決める) と、作業フォルダーのコマを使い回すときは今の順のまま。CPU・GPU どちらの描き手でも同じ。

- [ ] **Step 1: テストを書く**

```python
def test_video_job_defaults_keep_the_cpu_renderer():
    job = mmd_video.VideoJob(pmx="m.pmx")
    assert (job.renderer, job.pose) == ("cpu", "sequential")

def test_renderer_is_part_of_the_fingerprint(tmp_path):
    a = mmd_video.job_fingerprint(_job(tmp_path)); b = mmd_video.job_fingerprint(_job(tmp_path, renderer="gpu"))
    assert a != b and a["renderer"].startswith("cpu:") and b["renderer"].startswith("gpu:")

def test_gpu_renderer_falls_back_when_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(mmd_render_gpu, "unavailable_reason", lambda: "テストで GPU を無くした")
    logs = []
    report = mmd_video.render_video(_job(tmp_path, renderer="gpu"), log=logs.append)
    assert report["renderer_used"] == "cpu" and "テストで GPU を無くした" in report["renderer_fallback"]
    assert any("CPU で描きます" in line for line in logs)

def test_gpu_renderer_falls_back_when_too_large(tmp_path, monkeypatch):
    monkeypatch.setattr(mmd_render_gpu.GpuRenderer, "fits", lambda self: False)
    ...report["renderer_used"] == "cpu"   (GPU のある環境だけ。無ければ skip)

@gpu
def test_render_video_with_the_gpu_renderer_makes_a_checked_mp4(tmp_path):  # test_render_video_makes_a_checked_mp4_… と同じ確かめ
    report = mmd_video.render_video(_job(tmp_path, renderer="gpu", pose="batched"))
    assert report["renderer_used"] == "gpu" and report["probe"]["frames"] == report["frames"]

def test_render_mmd_cli_takes_renderer_and_pose(): ...  # parse_args の既定と選択

def test_overlapped_render_makes_the_same_frames(tmp_path):  # H5。カメラの VMD のある人形、物理 standard、CPU の描き手
    # 重ねる版と、重ねない版 (on_frame を使わない) の PNG のバイト列と report の frames が同じ
    assert frames_overlapped == frames_sequential

def test_overlap_is_not_used_without_a_camera_vmd(tmp_path):  # 固定のカメラのときは今の順 (姿勢 → カメラ → 描く)
    assert report["render_overlapped"] is False
```

- [ ] **Step 2: 落ちるのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py tests/test_mmd_render.py -q`

- [ ] **Step 3: 書く**

`renderer == "gpu"` のとき: `unavailable_reason()` が None で、`GpuRenderer(...).fits()` が真なら、子プロセスを使わずこのプロセスで 1 コマずつ `Scene.posed` → `GpuRenderer.render` → PNG (`compress_level=1`) を書く。PNG の書き出しは `ThreadPoolExecutor(max_workers=4)` に渡して描くのと重ねる。中止 (`cancel`) は 1 コマごとに見る。戻るときは「GPU の描き手を使えないので CPU で描きます: <理由>」をログに出し、今の CPU の経路 (プロセスを並べる) で描く。`pose == "batched"` は `PosedDance(..., batched=True)`。 H5: report に `"render_overlapped": bool` を入れる。重ねるときも、中止 (`cancel`) と `frame_is_valid` の使い回しは今と同じに扱い、`timings` の `pose_s` は姿勢の計算そのものの時間のまま。

- [ ] **Step 4: 通るのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_mmd_render_gpu.py tests/test_mmd_render.py tests/test_render_modes.py -q`
Expected: PASS

- [ ] **Step 5: Commit** (許可があれば)

### Task 7: GUI の MMD の画面に「GPU で速く作る」を足す

**Files:**
- Modify: `gui_mmd.py` (`default_settings`・`glass_settings`・`MmdDialog`)、`video_player_gui.py:1962` (`_render_mmd_clip`) と人物を作る所 (`:2039` 付近、figure に渡す dict)、`locales/*.json` (10 言語)
- Test: `tests/test_gui_mmd_dialog.py`・`tests/test_gui_mmd_rendered.py` に追記

**Interfaces:**
- Consumes: Task 3 の `pose`、Task 6 の `VideoJob.renderer`・`pose`。
- Produces: glass の設定 `"gpu_fast": bool` (既定 False)。真なら描いた動画は `renderer="gpu", pose="batched"`、人物 (figure) は `pose="batched"`。翻訳キー `mmd.gpu_fast` (チェックの文言) と `mmd.gpu_fast_note` (「GPU が使えないときは今までどおり CPU で作ります。結果はわずかに違うことがあります」)。

- [ ] **Step 1: テストを書く**

```python
def test_gpu_fast_is_off_by_default():
    assert gui_mmd.default_settings()["gpu_fast"] is False
    assert gui_mmd.glass_settings(gui_mmd.default_settings())["gpu_fast"] is False

def test_gpu_fast_reaches_the_render_job(...):   # test_gui_mmd_rendered の既存の作り方で、gpu_fast=True の行から
    # _render_mmd_clip が作る VideoJob の renderer == "gpu" かつ pose == "batched"。False なら "cpu" と "sequential"

def test_gpu_fast_reaches_the_figure(...):       # 人物を作る呼び出しに pose="batched" が渡る
```

(10 言語のキーがそろっていることは既存の `tests/test_i18n.py` が確かめる。)

- [ ] **Step 2: 落ちるのを確かめる**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest tests/test_gui_mmd_dialog.py tests/test_gui_mmd_rendered.py tests/test_i18n.py -q`

- [ ] **Step 3: 書く** (チェックは「動画に描く」の段の下。訳は各言語で自然な文に。日本語は「GPU で速く作る (試験的)」)

- [ ] **Step 4: 通るのを確かめる** (同じコマンドで PASS)

- [ ] **Step 5: Commit** (許可があれば)

### Task 8: 測って記録し、全体のテストを通す

**Files:**
- Modify: `docs/PERFORMANCE.md` (MMD の節を足す)、`docs/research/` に `mmd_gpu_render_2026-12.md` (新規)、`CHANGELOG.md` (次の版の「追加」)、`README` は変えない (試験的な機能のため)
- Modify: `benchmark/` に [specs の計測の道具](../specs/2026-12-06-gpu-pack-build-bench/) の `prof_mmd.py` を `benchmark/mmd_speed.py` として入れ直す (パスの固定をやめ、`--pmx`・`--motion`・`--seconds`・`--renderer`・`--pose` を取る)

**Interfaces:**
- Consumes: Task 1〜7 のすべて。

- [ ] **Step 1: 測る** (設計書 3.1 節と同じ PC・同じモデルと踊り。測っても出来た物は残さない)

Run (各 1 回、出力は捨てる):
- `scripts/render_mmd.py --pmx <Tda> --motion <Addiction> --seconds 5 --preset standard --renderer cpu --pose sequential -o <temp>.mp4 --report cpu.json`
- 同じで `--renderer gpu --pose batched --report gpu.json`
- `benchmark/mmd_speed.py` で、物理なし・standard の姿勢 (sequential / batched)、ボクセル 256×2 と三角形の人物 (sequential / batched)

Expected: gpu.json の `renderer_used` が `"gpu"`。時間 (姿勢・描く・書き出し・合計) を表にする。設計書の見込み (5 秒の 720p で約 35 秒) と違っても、測った値をそのまま書く。

- [ ] **Step 2: 画質を確かめる** — 同じ 5 秒を CPU と GPU で描いたコマの SSIM・PSNR を `mvcodec.image_metrics` で測り、最小値と平均を記録する (コマは一時フォルダーに置き、記録の後に消す)。

- [ ] **Step 3: 文書を書く** (測った条件・コマンド・結果。推測には「推測」と書く)

- [ ] **Step 4: 全体のテスト**

Run: `D:/bvp_work/venv/Scripts/python.exe -m pytest -q`
Expected: 失敗 0 (GPU のテストは GPU のある PC で PASS)。結果の行 (passed / skipped の数) を報告に引く。

- [ ] **Step 5: Commit** (許可があれば)。その後 superpowers:requesting-code-review → superpowers:finishing-a-development-branch。

---

## 2 段目について

案 C の 2 段目 (G7 → G2 → G4: 減色の GPU 版の送り方、`block_rdo`、動き探索を今の `--device` の経路で GPU に) は、触るファイルが重ならない別の仕組みなので、1 段目が終わってから別の計画 (`docs/superpowers/plans/` に新しいファイル) にする。G5 (ボクセル化・三角形のシートを GPU で) は Task 4・5 の描き手を使い回すので、1 段目の測った結果を見てから 2 段目の後に計画する。
