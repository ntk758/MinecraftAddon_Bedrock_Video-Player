# ボーンを MMD の頂点に合わせる Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** blend 2・4 の三角形の人物で、三角形の載ったボーンの変形を、コマごとに MMD のスキニングの頂点へ一番よく重なる回転と位置にする。

**Architecture:** `rig_mesh.extend_skins(skins, mesh, model=None)` の最後で、model があり `mesh.blend > 0` なら、ボーンごとの頂点の組を Kabsch の方法で合わせた変形に置き換える。呼ぶ側 (`rig_anim.mesh_figure`・`benchmark/mmd_mesh_tearing.py`) が model を渡す。

**Tech Stack:** Python 3.12、numpy (一括の `np.linalg.svd`)、pytest

**Spec:** docs/superpowers/specs/2026-12-07-mmd-mesh-fitted-bones-design.md

## Global Constraints

- `--figure-mesh-blend 0` の出力は v6.45.0 とバイト単位で同じ (blend 0 では合わせない)
- 新しい設定は足さない。ボーンの数・物理は変えない
- 作る時間は 1 段目の 1.5 倍以内
- 数字は測ったものだけ。推測は推測と書く
- コミットはユーザーが頼んだときだけ。push・PR はしない

## Review Focus

1. 頂点がほぼ 1 つの平面にある組 (スカートの帯): 回転が鏡写しにならない (行列式 +1)。テストで確かめる
2. 1 本のボーンにだけ重みのある組 (頭・腕): 合わせた変形がボーンの変形と同じ (1e-6)
3. 三角形の載っていないボーン (親だけ): 変形は今のまま
4. 表情の差し替えの三角形 (mesh.patches): 合わせに使わない (元の三角形 mesh.faces だけ)
5. float32 の skins (pose_song): 出力も同じ型

---

### Task 1: 合わせた変形 (rig_mesh)

**Files:**
- Modify: `image_mode/rig_mesh.py` (`MeshRig.blend`、`build_mesh_rig` が blend を入れる、`extend_skins`、新しい `_fit_bones`)
- Test: `tests/test_rig_mesh.py`

**Interfaces:**
- Produces:
  - `MeshRig.blend: int = 0` (最後の項目、既定 0。`build_mesh_rig` は joints が真なら引数の blend、偽なら 0 を入れる)
  - `extend_skins(skins, mesh, model=None) -> np.ndarray`: model が None か `mesh.blend == 0` なら今と同じ。
    そうでなければ、`np.unique(mesh.owner)` のボーンごとに、その三角形の頂点 (`np.unique(mesh.face_vertices[owner == bone])`)
    の初期の位置 P (`mesh.vertices`) から、`mmd.skin_vertices(model, skins[f])` の位置 Q へ合わせた回転 R・移動 t を、
    出力のそのボーンの変形 [[R, t], [0, 1]] にする。行列式が負なら 3 本目の軸を反転。出力の型は skins と同じ
  - `_fit_bones(model, skins, mesh) -> tuple[np.ndarray, np.ndarray]` (ボーンの番号 (G,)、変形 (F, G, 4, 4) float64)

- [ ] **Step 1: テストを書く**
  - `test_fitting_a_one_bone_part_keeps_the_bone` (Review Focus 2): `doll` を blend=4 で作り、`extend_skins(skin, built, model)` の
    `INDEX["左腕"]` の変形が `skin` の同じボーンと 1e-6 で同じ
  - `test_fitting_cuts_the_strip_error`: `_strip_doll(tmp_path, 1)`、`_strip_errors` に model を渡す引数 `fit` を足し、
    fit=True の 95% 点が fit=False の 95% 点以下、かつ最大も以下
  - `test_fitted_rotations_are_not_mirrors` (Review Focus 1): 帯の混ぜたボーンの合わせた回転の行列式が 1 (1e-6)
  - `test_bones_without_triangles_keep_their_skin` (Review Focus 3): 三角形の載っていない残したボーン (センター など、
    owner に無いもの) の変形が、model あり・なしで同じ
  - `test_blend_zero_ignores_the_model`: knee_doll を blend=0 で作り、model あり・なしの出力がバイト単位で同じ
  - `test_fitted_skins_keep_the_dtype` (Review Focus 5): float32 の skins で出力も float32
- [ ] **Step 2: 落ちるのを見る** — `pytest tests/test_rig_mesh.py -q` で新しいテストが落ちる (TypeError など)
- [ ] **Step 3: 作る** — `_fit_bones` は、全部の組の頂点をつないだ配列と組の番号を先に作り、コマごとに重心・
  共分散 (np.add.at) → 一括の svd で全部の組を一度に解く
- [ ] **Step 4: 通るのを見る** — `pytest tests/test_rig_mesh.py tests/test_mmd_face_physics.py -q`

### Task 2: つなぐ・測る・文書

**Files:**
- Modify: `image_mode/rig_anim.py` (`mesh_figure` の `extend_skins(dance.skins, mesh, dance.model)`)
- Modify: `benchmark/mmd_mesh_tearing.py` (`tearing` で `extend_skins(skins, mesh, model)`)
- Modify: `CHANGELOG.md` (未リリースの 2 つ目の項目に足す)、`docs/superpowers/specs/2026-12-07-mmd-mesh-fitted-bones-design.md` (結果の章)
- Test: `tests/test_image_rig_anim.py`

- [ ] **Step 1: テストを書く** — `test_mesh_figure_fits_the_bones`: `rig_mesh.extend_skins` を、受け取った model を記録して元を呼ぶ
  偽物にし、`rig_anim.mesh_figure` (人形、blend 4) で model が渡ること
- [ ] **Step 2: 落ちるのを見る**
- [ ] **Step 3: つなぐ**
- [ ] **Step 4: 通るのを見る**。`pytest tests -q` 全部
- [ ] **Step 5: 実機のモデルで測る** — blend 4 の悪い三角形・材質ごと・時間 (最初の 20 秒の mesh_figure、1 段目の 199.7 秒と比べる)・
  アニメーションの大きさ。設計書に表で書く。CHANGELOG を直す (humanizer)
- [ ] **Step 6: 実機の確認用のアドオンを作り直す** (`D:\MinecraftAddon_Bedrock_Video-Player\dist\test\mesh_tear_cafe.mcaddon`、ケースなし)
