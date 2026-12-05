# 三角形の人物 (なめらか) 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 水槽の人物 (画像モード) を、ボクセルではなく PMX の三角形から作れるようにする。書き出しは回した板 (既定) と poly_mesh (実験)。

**Architecture:** 新しい `image_mode/rig_mesh.py` が、三角形をボーンに分け (関節は中間のボーン)、三角形ごとのテクスチャのシートを作る。
板の幾何は `image_mode/mesh_geom.py`。アニメーション・物理・カメラは今の `rig_anim` (Motion・build_animation) をそのまま使う。
選んだときだけ動く (既定はボクセルのまま)。

**Tech Stack:** Python 3.13、numpy、Pillow、pytest。Minecraft 統合版の geometry 1.12.0 (cube の rotation と poly_mesh)。

**Spec:** `docs/superpowers/specs/2026-12-05-mmd-mesh-figure-design.md` (分析は `docs/research/mmd_mesh_competitor_2026-12.md`)

## Global Constraints

- 既定は変えない: `--figure-shape` の既定は `voxels`、Windows 版の細かさの既定は `high`。今のボクセルの人物の出力を変えない (今のテストが全部そのまま通る)。
- 書き出しの既定は `plates`。`polymesh` は選んだときだけで、ログと画面に廃止予定の注意を出す。
- シートは 1 枚。大きさは 1024・2048・4096 から選び、既定 2048。細かさを下げきっても入らなければ止める (勝手に大きくしない・ボクセルに戻さない)。
- 細かさ (1 MMD 単位あたりのテクセル) は、三角形ごとに元のテクスチャの細かさを上限にする。三角形 1 つに最低 1×1 テクセル、すき間 1 テクセル。
- 光が `bright` なら明るさを焼き込む (材質の色・トゥーン、光の向き `mmd_render.LIGHT_DIRECTION`。スフィアとスペキュラーは入れない)。`world` なら焼き込まない。
- 新しいライブラリを足さない (numpy と Pillow)。PyTorch を使わない。
- 画面の文言は 10 言語 (`locales/*.json`)。`tests/test_i18n.py` がキーのそろいを確かめる。
- 数字は実測か出典つき。測っていない機種は「未確認」と書く。
- push・PR・タグはしない。コミットだけ (タスクごと)。

## Review Focus

1. PMX の UV が 0〜1 の外 (繰り返し) や、テクスチャが読めない材質 → 落ちずに、繰り返して引く・材質の色で塗る。読めない名前をログに出す。(Task 5 のテスト)
2. 面積 0 の三角形・同じ頂点を 2 回使う三角形 → 飛ばして数をログに出す。geometry の JSON に NaN が入らない。(Task 1・Task 4・Task 7 のテスト)
3. 材質のアルファが 0 の三角形 (隠しの材質) → シートの場所を取らない・cube を作らない。(Task 4 のテスト)
4. 踊り (VMD) の無い PMX → 全部のボーンを根にまとめた、動かない人物になる。(Task 4 のテスト)
5. `--figure-shape mesh` と `--figure-detail` などを一緒に渡す・Windows 版の古い行 (detail が `mesh` でない) → mesh では使わない旨をログに出す / ボクセルとして読む。(Task 8 のテスト)

---

### Task 1: 板の幾何 (`image_mode/mesh_geom.py`)

三角形 1 つを、面 1 つ (north) だけに UV を貼った厚さ 0 の回した cube にする計算。cube の rotation の向きはまだ分からないので、候補を名前で選べるようにする (Task 2 で実機で決め、Task 9 で既定を直す)。

**Files:**
- Create: `image_mode/mesh_geom.py`
- Test: `tests/test_mesh_geom.py`

**Interfaces:**
- Produces:
  - `RotationConvention` (frozen dataclass): `order: str` (`"xyz"` か `"zyx"`。行列 = 後の軸の回転 @ … @ 先の軸の回転、`"xyz"` は Rz·Ry·Rx)、`signs: tuple[int, int, int]` (各軸の角度に掛ける符号)。
  - `CONVENTIONS: list[RotationConvention]` (order 2 通り × signs 8 通り = 16。番号はこの並び)、`DEFAULT_CONVENTION = RotationConvention("xyz", (1, 1, 1))` (推測。Task 9 で直す)。
  - `rotation_matrix(values_deg, convention) -> np.ndarray (3, 3)`、`rotation_values(matrix, convention) -> np.ndarray (3,)` (度)。
  - `TriangleFrame` (frozen dataclass): `origin (3,)`、`axes (3, 3)` (列が u・v・n。右手系)、`length: float` (一番長い辺)、`height: float`、`apex: float` (頂点の u 座標)、`order: tuple[int, int, int]` (元の 3 点のどれが p0・p1・頂点か)。
  - `triangle_frame(points: np.ndarray (3, 3)) -> TriangleFrame | None` (面積 0 なら None)。
  - `plate_cube(frame: TriangleFrame, texel: float, size_px: tuple[int, int], place: planes.Placement, convention=DEFAULT_CONVENTION) -> dict` (texel = geometry の 1 単位あたりのテクセル)。
  - `plate_corners(cube: dict, convention=DEFAULT_CONVENTION) -> np.ndarray (4, 3)` (north の面の 4 隅: 左下・右下・右上・左上。テストと Task 7 の確かめに使う)。
  - `triangle_pixels(frame: TriangleFrame, texel: float) -> tuple[np.ndarray (3, 2), tuple[int, int]]` (三角形の 3 点の画像の中の画素の座標 (x 右、y 下) と、画像の大きさ (幅, 高さ) = (ceil(length·texel), ceil(height·texel))、どちらも最低 1)。

- [ ] **Step 1: テストを書く** (`tests/test_mesh_geom.py`)

```python
@pytest.mark.parametrize("convention", mesh_geom.CONVENTIONS)
def test_rotation_values_round_trip(convention):
    rng = np.random.default_rng(1)
    for values in rng.uniform(-170, 170, (20, 3)):
        m = mesh_geom.rotation_matrix(values, convention)
        assert np.allclose(mesh_geom.rotation_matrix(mesh_geom.rotation_values(m, convention), convention), m, atol=1e-9)

def test_triangle_frame_puts_the_longest_edge_on_u_and_the_apex_inside():
    f = mesh_geom.triangle_frame(np.array([[0, 0, 0], [4, 0, 0], [1, 2, 0]], float))   # 辺は 4・√13・√5
    assert (f.length, f.apex, f.height) == pytest.approx((4.0, 1.0, 2.0))
    assert f.order == (0, 1, 2)
    assert np.allclose(f.axes.T @ f.axes, np.eye(3)) and np.linalg.det(f.axes) == pytest.approx(1.0)

def test_degenerate_triangle_has_no_frame():
    assert mesh_geom.triangle_frame(np.array([[0, 0, 0], [1, 1, 1], [2, 2, 2]], float)) is None

@pytest.mark.parametrize("convention", mesh_geom.CONVENTIONS[:4])
def test_plate_corners_hold_the_triangle(convention):
    # 任意の向きの三角形で: 左下 = p0、右下へ length 進んだ所 = p1、左下 + apex·u + height·v = 頂点
    ...
```

最後のテストの中身: 乱数で 3 点を作り、`triangle_frame` → `triangle_pixels(frame, texel=2.0)` → `plate_cube(frame, 2.0, size, Placement(0, 0))` → `plate_corners(cube, convention)`。
`corners[0]` が元の点 `order[0]`、`corners[0] + (corners[1]-corners[0]) * length / (size[0]/texel)` が `order[1]`、頂点も同じように合う (atol 1e-6)。

- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_mesh_geom.py -q` / Expected: `ModuleNotFoundError: image_mode.mesh_geom`
- [ ] **Step 3: 実装する** — cube は `origin` = frame.origin、`size` = [幅/texel, 高さ/texel, 0] (画素で丸めた大きさ。三角形は左下に入り、右と上は透明)、`pivot` = origin、`rotation` = `rotation_values(frame.axes, convention)`、`uv` = `{"north": {"uv": [place.x, place.y], "uv_size": [幅, 高さ]}}`。north の面は u が +x、v が −y (planes.FaceMapping の north_u = 1) なので、画像の上の行が cube の上の辺 (y が大きい方)。数は `planes._num` で丸める。
- [ ] **Step 4: 通るのを確かめる** — Run: `python -m pytest tests/test_mesh_geom.py -q` / Expected: all passed
- [ ] **Step 5: コミット** — `git add image_mode/mesh_geom.py tests/test_mesh_geom.py` → `git commit -m "feat(mesh): plate geometry for one triangle with candidate cube rotation conventions"`

### Task 2: 実機で向きを決める試験用のアドオン (`scripts/make_mesh_test_pack.py`)

**Files:**
- Create: `scripts/make_mesh_test_pack.py`
- Test: `tests/test_mesh_test_pack.py`

**Interfaces:**
- Consumes: Task 1 の `CONVENTIONS`・`triangle_frame`・`triangle_pixels`・`plate_cube`。`convert_image_mode.build_glass_files(entries, namespace="bvpimg", pack_name=...)` と `zip_bytes` (`scripts/make_planes_test_pack.py` と同じ使い方)。
- Produces: `main(argv) -> int`、`POLY_VARIANTS: list[tuple[str, str]]` (positions の空間 `"model"`/`"bone"` × UV の v の向き `"down"`/`"up"` の 4 通り。番号はこの並び)。

中身 (`/bvpimg:setup <ID>` → `/bvpimg:start`。番号は板の柱で読めるようにする。`make_planes_test_pack.py` の柱の決まりと同じ):
- `rot_test`: 正八面体 (8 つの三角形、面ごとに違う色) を、rotation の候補 16 通りで 4×4 に並べたもの。正しい候補だけ、八面体が閉じて見える。
- `poly_test`: 文字 `F` を描いた三角形 2 枚 (正方形) を poly_mesh で 4 通り (`POLY_VARIANTS`) に並べ、それぞれの隣に、同じ絵の軸にそろった板 (`planes.quad_cube`。実機で確かめ済み) を置く。poly_mesh のボーンは pivot を (0, 16, 0) にする (positions がボーンから見た座標なら 1 ブロック上にずれる)。正しい候補だけ、隣の板と同じ高さ・同じ向きの `F` になる。
- `poly_light`: 法線つきの球 (poly_mesh) を `"lighting": "world"` で 1 つ。上が明るく下が暗ければ、法線の向きが合っている。
- 出力の最後に、番号 → 候補の表を出す。

- [ ] **Step 1: テストを書く** — `test_test_pack_has_the_three_figures(tmp_path)`: `main([str(tmp_path / "t.mcaddon")])` が 0 を返し、zip の中に `rot_test`・`poly_test`・`poly_light` の geo.json があり、`rot_test` の geo の cube が 16 × 8 = 128 個、`poly_test` の geo に `poly_mesh` を持つボーンが 4 本、`poly_light` の render controller に `ignore_lighting` が無いこと。
- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_mesh_test_pack.py -q` / Expected: FAIL (スクリプトが無い)
- [ ] **Step 3: 実装する** (上の中身。build_glass_files に渡す entry は make_planes_test_pack.py の `grid_figure()` と同じ形の dict)
- [ ] **Step 4: 通るのを確かめる** — Run: `python -m pytest tests/test_mesh_test_pack.py -q` / Expected: passed
- [ ] **Step 5: アドオンを作って利用者に渡す** — Run: `python scripts/make_mesh_test_pack.py dist/test/BlockVideoPlayer-test-mesh-probe.mcaddon`。利用者に、3 つを実機で見て「八面体が閉じた番号」「F が合った番号」「球の明るい側」を教えてもらう。**待たずに Task 3 へ進む** (結果は Task 9 で使う)。
- [ ] **Step 6: コミット** — `git add scripts/make_mesh_test_pack.py tests/test_mesh_test_pack.py` → `git commit -m "test(mesh): in-game probe pack for cube rotation and poly_mesh conventions"`

### Task 3: 部品の点を Rig から取る形にする (今の動きは変えない)

`rig_anim._part_hulls`・`_part_boxes` と `rig.needed_bones`・`subtree_boxes` はボクセル (`RestVoxels`) を直接読む。三角形の人物も同じ関数を使えるよう、点の集まりを受け取る形に分ける。

**Files:**
- Modify: `image_mode/rig.py` (`needed_bones`・`subtree_boxes`・`Rig`)
- Modify: `image_mode/rig_anim.py:223-255` (`_part_hulls`・`_part_boxes`)
- Test: `tests/test_image_rig.py`

**Interfaces:**
- Produces:
  - `rig.needed_bones_of(parents, owners: np.ndarray) -> list[int]` (部品のあるボーンの番号の配列から。`needed_bones(parents, rest)` はこれを呼ぶだけにする)。
  - `rig.subtree_boxes_of(parents, owner: np.ndarray (N,), points_mmd: np.ndarray (N, 3), bones) -> dict` (`subtree_boxes` はボクセルの角の点でこれを呼ぶ)。
  - `Rig.part_points(bone: int) -> np.ndarray (M, 3)`: そのボーンの部品の外側の点 (ボクセルの座標)。Rig では表面のボクセルの 8 つの角 (表面が無ければ全部のボクセル)。`_part_hulls` と `_part_boxes` はこれだけを使う。

- [ ] **Step 1: テストを書く** — `test_point_helpers_match_the_voxel_helpers(doll)`: build_rig した Rig で、`needed_bones_of(parents, rest.bone)` == `needed_bones(parents, rest)`、`subtree_boxes_of(...)` が `subtree_boxes(...)` と同じ箱、各ボーンの `part_points` の最小・最大が、今の `_part_boxes` の箱と同じ。
- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_image_rig.py -q -k point_helpers` / Expected: FAIL (AttributeError)
- [ ] **Step 3: 実装する** (中身を移すだけ。`_part_boxes` の箱はボクセルの最小と最大 + 1 で、角の点の最小・最大と同じになる)
- [ ] **Step 4: 通るのを確かめる** — Run: `python -m pytest tests/test_image_rig.py tests/test_image_rig_anim.py tests/test_mmd_face_physics.py -q` / Expected: all passed (今のテストも)
- [ ] **Step 5: コミット** — `git commit -am "refactor(rig): part points and bone helpers take plain points"`

### Task 4: 三角形の人物の骨組み (`image_mode/rig_mesh.py`)

**Files:**
- Create: `image_mode/rig_mesh.py`
- Test: `tests/test_rig_mesh.py`

**Interfaces:**
- Consumes: `rig.triangle_bones`・`rig.rest_grid`・`rig.MotionCheck`・`rig.choose_bones`・`rig.resolve_targets`・`rig.kept_parents`・Task 3 の `needed_bones_of`・`subtree_boxes_of`。
- Produces:
  - `@dataclass(frozen=True) class Joint: bone: int (仮想の番号 = PMX のボーンの数 + k), parent: int, child: int (どちらも残したボーン)`。
  - `@dataclass(frozen=True) class MeshRig`: `grid: RestGrid`、`bones: list[int]` (残したボーン + 仮想のボーン、親が先)、`parents: dict[int, int]`、`target: dict[int, int]`、`faces: np.ndarray (T,)` (使う三角形の PMX の番号)、`owner: np.ndarray (T,)` (三角形を載せる geometry のボーン)、`rest_positions: np.ndarray (B + J, 3)` (仮想のボーンは子の位置)、`joints: tuple[Joint, ...]`、`vertices: np.ndarray (V, 3)` (初期姿勢の頂点。MMD)、`names: list[str]`、`poses_checked: int`、`skipped: dict[str, int]` (`"degenerate"`・`"hidden"` の数)、`patches: tuple = ()`。
    メソッド `part_points(bone) -> np.ndarray` (その部品の三角形の頂点、ボクセルの座標)。プロパティ `rest` は持たない (Motion は Task 3 で part_points だけを使う)。
  - `build_mesh_rig(model, motions=(), *, voxels: int = rig.DEFAULT_VOXELS, tolerance=rig.DEFAULT_TOLERANCE, posed=None, joints: bool = True, progress=None) -> MeshRig` (voxels は座標の枠の細かさだけ。ボクセルは作らない)。
  - `extend_skins(skins: np.ndarray (F, B, 4, 4), rig: MeshRig) -> np.ndarray (F, B + J, 4, 4)`。
  - `posed_vertices(rig: MeshRig, skin_ext: np.ndarray (B + J, 4, 4)) -> np.ndarray (T, 3, 3)` (部品の剛体の変形で動かした三角形の 3 点。MMD)。

使わない三角形: 面積 0 (3 点のどれか 2 つが同じ位置を含む) と、材質の diffuse のアルファが 0 の三角形は `faces` に入れず、`skipped` に数える (ログにも出す)。

関節の三角形の決め方: `triangle_bones` の (一番強い d, 相手 s) を受け持ち `target` に直し (td, ts)。td と ts が親子 (`parents[td] == ts` か `parents[ts] == td`) なら、その組の Joint のボーンに載せる。そうでなければ td に載せる。
同じ親子の組は 1 つの Joint を共有する。

`extend_skins` の中間の変形 (シグネチャとテストでは決まらないので式を書く):

```python
# 親 p・子 c の組。R = inv(S_p) @ S_c は、親から見た子の変形 (初期姿勢の空間)。
# R x = Q (x - c0) + c0 + t  (c0 は子の初期姿勢の位置) と分け、Q を半分 (単位との slerp 0.5)、t を半分にする。
H = translate(c0 + t / 2) @ rotate(slerp(I, Q, 0.5)) @ translate(-c0)
S_joint = S_p @ H
```

- [ ] **Step 1: テストを書く** (`tests/test_rig_mesh.py`、人形は `tests/test_image_rig.py` と同じ `write_doll` と DANCE)

```python
def test_every_used_triangle_sits_on_a_kept_or_joint_bone(doll): ...
    # owner の値は全部 rig.bones にあり、rig.faces は面積 0 の三角形を含まない
def test_bones_that_never_move_are_merged_like_the_voxel_rig(doll): ...
    # build_mesh_rig と rig.build_rig の残すボーンが同じ (仮想のボーンを除く)
def test_degenerate_and_hidden_triangles_are_skipped(tmp_path): ...
    # SimpleNamespace の小さなモデル: 面積 0 の三角形 1 つとアルファ 0 の材質の三角形 1 つが faces に無く、skipped が 1 ずつ
def test_a_model_without_a_dance_keeps_only_the_root(doll): ...
    # motions=() で、PMX のボーンで残るのは根だけ、joints は空
def test_joint_skin_is_half_way(doll): ...
    # 子だけを 90 度回した姿勢で、extend_skins の Joint の回転は親から見て 45 度、子の位置は動かない
def test_joint_bones_shrink_the_error_at_the_knee(doll): ...
    # DANCE の 30 フレーム (ひざが曲がる) で、posed_vertices と mmd.skin_vertices のずれ (MMD 単位) の 95 パーセンタイルが、
    # joints=True の方が joints=False より小さい
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_rig_mesh.py -q` / Expected: `ModuleNotFoundError`
- [ ] **Step 3: 実装する**
- [ ] **Step 4: 通るのを確かめる** — Run: `python -m pytest tests/test_rig_mesh.py -q` / Expected: all passed
- [ ] **Step 5: コミット** — `git add image_mode/rig_mesh.py tests/test_rig_mesh.py` → `git commit -m "feat(mesh): triangle rig with merged bones and half-way joint bones"`

### Task 5: 三角形のテクスチャのシート

**Files:**
- Modify: `image_mode/rig_mesh.py`
- Modify: `mvcodec/mmd_render.py` (焼き込みの色の関数を足す)
- Test: `tests/test_rig_mesh.py`、`tests/test_mmd_render.py`

**Interfaces:**
- Consumes: Task 1 の `triangle_frame`・`triangle_pixels`、`planes.pack_frames`・`planes._shelf_pack`・`planes.SheetOverflow`、`mmd_render.Scene`。
- Produces:
  - `mmd_render.bake_colours(scene: Scene, faces: np.ndarray (N,), bary: np.ndarray (N, 3), normals: np.ndarray (N, 3), *, shade: bool, light_direction=LIGHT_DIRECTION, light_colour=LIGHT_COLOUR) -> tuple[np.ndarray (N, 3), np.ndarray (N,)]` (0〜1 の色とアルファ。shade が偽なら clip(diffuse·light + ambient) × テクスチャだけ。真ならトゥーンも。スフィア・スペキュラー・影は無し。`_shade` と同じ式を使い回す)。
  - `MESH_SHEETS = (1024, 2048, 4096)`、`DEFAULT_MESH_SHEET = 2048`。
  - `@dataclass class MeshSheet: image: Image.Image (RGBA), size: tuple[int, int], density: float (1 MMD 単位あたりのテクセル), frames: list[TriangleFrame], texels: np.ndarray (T,) (三角形ごとの geometry 1 単位あたりのテクセル), pixels: list[np.ndarray (3, 2)], places: list[planes.Placement]` (どれも `rig.faces` と同じ順)。
  - `mesh_sheet(rig: MeshRig, model, base_dir, points_geo: np.ndarray (T, 3, 3), unit: float, *, sheet: int = DEFAULT_MESH_SHEET, shade: bool = True, gutter: int = 1, log=print) -> MeshSheet`。points_geo は geometry の座標の三角形 (Task 7 が `planes.model_point` で作る)。unit は MMD 1 単位あたりの geometry の単位 (= placing.scale × grid.scale)。

細かさの探し方: 三角形ごとの上限 `cap_i` (元の UV の細かさ = sqrt(UV の面積 (画素) / 面の面積)、テクスチャが無ければ上限なし) と全体の候補 d で、三角形の画像の大きさを `triangle_pixels(frame, min(d, cap_i) / unit)` で出し、`_shelf_pack` が入る一番大きな d を二分探索 (20 回)。
d の下限は全部 1×1。それでも入らなければ `planes.SheetOverflow` (メッセージに三角形の数とシートの大きさ)。決まった d と、人物の高さのテクセル (= d × 初期姿勢の高さ (MMD 単位)) をログに出す。

- [ ] **Step 1: テストを書く**

```python
def test_bake_colours_without_shade_is_the_base_colour(tmp_path): ...      # test_mmd_render.py。2×2 の色のテクスチャの PMX 相当
def test_cell_pixels_inside_the_triangle_are_opaque_and_outside_clear(doll): ...
def test_texture_colour_is_sampled_with_wrapping_uvs(tmp_path): ...        # UV 1.25 が 0.25 と同じ色
def test_unreadable_texture_falls_back_to_the_material_colour(tmp_path): ...  # ログにテクスチャの名前
def test_density_is_capped_by_the_source_texture(tmp_path): ...            # 16×16 のテクスチャの三角形は、4096 でも元の画素より細かくならない
def test_too_many_triangles_for_the_sheet_stops(doll): ...                 # sheet=8 で SheetOverflow、メッセージに三角形の数
```

(テクスチャつきのテストは、`types.SimpleNamespace` で positions・uvs・faces・materials・textures を持つ小さなモデルを作り、tmp_path に PNG を書いて `mmd_render.Scene(model, tmp_path)` を使う。)

- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_rig_mesh.py tests/test_mmd_render.py -q` / Expected: 新しいテストが FAIL
- [ ] **Step 3: 実装する** (三角形の画像は、画素の中心ごとに重心座標を計算し、外は アルファ 0。中は `bake_colours`。法線は初期姿勢の頂点の法線の補間)
- [ ] **Step 4: 通るのを確かめる** — Run: `python -m pytest tests/test_rig_mesh.py tests/test_mmd_render.py -q` / Expected: all passed
- [ ] **Step 5: コミット** — `git commit -am "feat(mesh): per-triangle texture sheet with auto density and baked MMD shading"` (新しいファイルが無ければ -am で足りる)

### Task 6: 表情の差し替え (三角形)

**Files:**
- Modify: `image_mode/rig_mesh.py`
- Test: `tests/test_rig_mesh.py`

**Interfaces:**
- Consumes: `rig_face.frame_weights`・`vertex_morph_weights`・`face_regions`・`quantize`・`_region_faces`・`_morph_box`・`MARGIN`・`DEFAULT_STATES`。
- Produces:
  - `@dataclass(frozen=True) class MeshFacePatch: bone: int, morphs: list[str], weights: np.ndarray, states: list[np.ndarray] (状態ごとの頂点 (V, 3)), faces: np.ndarray (この場所の三角形の PMX の番号), labels: np.ndarray`。`build_animation` が使う `states` (長さ)・`labels` を持つ。
  - `build_mesh_patches(rig: MeshRig, model, morph_tracks: dict, frames, *, states: int = rig_face.DEFAULT_STATES, log=print) -> MeshRig` (patches を入れ、部品からその場所の三角形を抜いた MeshRig)。

- [ ] **Step 1: テストを書く** — 人形 (`write_doll(..., extras=True)`、表情「あ」のキー) で: patches が 1 つ以上、その場所の三角形が `rig.faces` から抜けている、状態 0 は初期姿勢の頂点、ほかの状態の口の頂点が下がっている、`labels` の長さがフレームの数。
- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_rig_mesh.py -q -k patch` / Expected: FAIL
- [ ] **Step 3: 実装する** (載せるボーンは、その場所の三角形の owner の多数決。rig_face.build_patches と同じ考え方)
- [ ] **Step 4: 通るのを確かめる** — Run: `python -m pytest tests/test_rig_mesh.py -q` / Expected: all passed
- [ ] **Step 5: コミット** — `git commit -am "feat(mesh): expression patches as swapped triangle sets"`

### Task 7: 書き出し (板と poly_mesh) と、踊りからの人物

**Files:**
- Modify: `image_mode/rig_mesh.py`
- Modify: `image_mode/rig_anim.py` (`mesh_figure` を足す。`figure_from_dance` と `mmd_figure` は触らない)
- Test: `tests/test_rig_mesh.py`、`tests/test_image_rig_anim.py`

**Interfaces:**
- Consumes: Task 1〜6 の全部、`rig.rig_placing` 相当の置き方 (MeshRig の頂点の範囲で中心を決める)、`rig.bone_pivot` と同じ式、`rig_anim.Motion`・`build_animation`・`camera_track`・`PosedDance`。
- Produces:
  - `WRITERS = ("plates", "polymesh")`、`POLY_SPACE = "model"`・`POLY_UV_DOWN = True` (推測。Task 9 で直す)。
  - `mesh_placing(rig: MeshRig, figure_blocks: float, extent=None) -> planes.Placing` (`rig.rig_placing` と同じ決め方。初期姿勢の範囲は頂点のボクセルの座標の最小・最大)。
  - `mesh_figure_dict(rig: MeshRig, sheet: MeshSheet, *, writer: str, placing: planes.Placing, movers=(), extent=None, mapping=planes.DEFAULT_MAPPING, convention=mesh_geom.DEFAULT_CONVENTION) -> dict` (`rig.rig_figure` と同じキー: frames・per_sheet・sheet_width・sheet_height・sheets・bones・quads・size_blocks・rig。`quads` は三角形の数。差し替えは `e<場所>s<状態>` のボーン)。
  - `rig_anim.mesh_figure(pmx_path, vmd_path=None, *, identifier, figure_blocks, writer="plates", sheet=2048, shade=True, seconds=None, rate=ANIMATION_RATE, log=print, face_vmds=(), expressions=True, physics=None, camera_vmd=None, loop=False, in_place=True, mapping=planes.DEFAULT_MAPPING, expression_states=None) -> dict` (`mmd_figure` と同じ形の dict に `"resolution": {"shape": "mesh", "writer", "sheet", "density"}` を入れる)。中で `extend_skins` した姿勢で `Motion` を作る。

poly_mesh のボーン 1 本: `{"name", "parent", "pivot", "poly_mesh": {"normalized_uvs": false, "positions": [...], "normals": [...], "uvs": [...], "polys": [[[i, i, i], [j, j, j], [k, k, k]], ...]}}`。
positions は POLY_SPACE が `"model"` なら全体の座標、`"bone"` なら pivot を引いた座標。uvs は三角形の画素の座標 + place (POLY_UV_DOWN が偽なら v をシートの高さから引く)。normals は PMX の法線を `mapping.model_axis` で geometry の軸に直し、長さ 1。

- [ ] **Step 1: テストを書く**

```python
def test_plate_corners_land_on_the_rest_triangles(doll): ...
    # plates の各 cube の plate_corners が、placing で geometry に置いた三角形の 3 点に合う (atol 1e-4)
def test_polymesh_bones_hold_every_triangle_once(doll): ...
    # polymesh の polys の合計 = 三角形の数、positions・normals・uvs の長さ = polys × 3、法線の長さ 1、NaN なし
def test_figure_dict_has_the_same_keys_as_the_voxel_figure(doll): ...
def test_mesh_figure_animates_joint_bones(doll):   # test_image_rig_anim.py
    # rig_anim.mesh_figure(..., writer="plates") の animation の JSON に、仮想のボーンの b<番号> の rotation がある
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_rig_mesh.py tests/test_image_rig_anim.py -q` / Expected: 新しいテストが FAIL
- [ ] **Step 3: 実装する**
- [ ] **Step 4: 通るのを確かめる** — Run: `python -m pytest tests/test_rig_mesh.py tests/test_image_rig_anim.py tests/test_mesh_geom.py -q` / Expected: all passed
- [ ] **Step 5: コミット** — `git commit -am "feat(mesh): plates and poly_mesh writers, mesh_figure from a dance"`

### Task 8: コマンドと Windows 版の画面

**Files:**
- Modify: `convert_image_mode.py` (引数・`mmd_glass_entry`・`_build_with_figures` が figure の `mesh_writer` を渡す)
- Modify: `gui_mmd.py` (細かさ `mesh`・poly_mesh のチェック・目安)
- Modify: `video_player_gui.py:2036-2040` (figures に `mesh_writer`)
- Modify: `locales/*.json` (10 言語)
- Test: `tests/test_mmd_face_physics.py` (コマンドの figure の選び方の今のテストがある所)、`tests/test_gui_mmd_dialog.py`

**Interfaces:**
- Consumes: Task 7 の `rig_anim.mesh_figure`・`rig_mesh.WRITERS`・`MESH_SHEETS`。
- Produces:
  - 引数: `--figure-shape {voxels,mesh}` (既定 voxels)、`--figure-mesh-writer {plates,polymesh}` (既定 plates)、`--figure-mesh-sheet {1024,2048,4096}` (既定 2048。type=int)。
  - `mmd_glass_entry(..., detail=None, mesh_writer=None)`: `detail == "mesh"` か `args.figure_shape == "mesh"` なら `rig_anim.mesh_figure` を呼ぶ。そのとき `--figure-detail`・`--figure-preset`・`--figure-voxels`・`--figure-texels` が既定でなければ「なめらか (三角形) では使いません」をログに出す。polymesh なら `POLYMESH_NOTICE` (下) をログに出す。人物のシートは `max_sheet` に `--figure-mesh-sheet` を使う。焼き込みは `shade = (args.lighting == "bright")`。
  - 新しい 3 つの引数は `GLASS_ONLY_OPTIONS` に入れない (既定の値が空でないので、入れると普通の動画でもガラスケースになる)。
  - `POLYMESH_NOTICE = "注意: poly_mesh は Microsoft が廃止予定としている機能です。PC (Windows) だけで確かめています。ほかの機種では映らないことがあり、コンテンツのログにエラーが出ます"`
  - `gui_mmd.DETAILS = ("standard", "high", "max", "mesh")` (既定 `high` のまま)。設定の dict に `"mesh_writer": "plates"`。`FIGURE_TEXTURE_MIB["mesh"]` = 2048 × 2048 × 4 / 2²⁰ = 16.0。
  - locales のキー: `mmd.detail.mesh` (ja: 「なめらか (三角形・新しい)」)、`mmd.polymesh` (ja: 「poly_mesh を使う (実験。PC だけ)」)、`mmd.polymesh_notice` (ja: 上の注意と同じ中身)。ほかの 9 言語は同じ意味の訳。

- [ ] **Step 1: テストを書く**

```python
def test_mesh_shape_calls_the_mesh_figure(monkeypatch, tmp_path): ...       # rig_anim.mesh_figure を偽物にして、呼ばれた引数を確かめる
def test_voxel_shape_is_still_the_default(monkeypatch, tmp_path): ...       # 何も足さないと rig_anim.mmd_figure が呼ばれる
def test_detail_options_with_mesh_are_reported_unused(monkeypatch, tmp_path): ...  # ログに「なめらか (三角形) では使いません」
def test_polymesh_logs_the_notice(monkeypatch, tmp_path): ...
def test_dialog_offers_mesh_and_the_polymesh_check(root): ...               # test_gui_mmd_dialog.py。mesh を選ぶとチェックが出て、返す設定に mesh_writer
def test_old_rows_without_mesh_writer_read_as_plates(root): ...
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_mmd_face_physics.py tests/test_gui_mmd_dialog.py -q` / Expected: 新しいテストが FAIL
- [ ] **Step 3: 実装する**
- [ ] **Step 4: 通るのを確かめる** — Run: `python -m pytest -q -p no:cacheprovider` (全体、約 5 分) / Expected: 全部 passed (今の 1990 passed・13 skipped・3 xfailed に新しいテストが足される)
- [ ] **Step 5: コミット** — `git commit -am "feat(mesh): --figure-shape mesh and the smooth detail in the Windows app"`

### Task 9: 実機の結果を入れて、Alicia で確かめる

**Files:**
- Modify: `image_mode/mesh_geom.py` (`DEFAULT_CONVENTION`)、`image_mode/rig_mesh.py` (`POLY_SPACE`・`POLY_UV_DOWN`、球の結果で法線の符号が逆なら直す)
- Create: `docs/research/mmd_mesh_runtime_2026-12.md`
- Modify: `CHANGELOG.md` (未リリース)、`DECISIONS.md` (向きの決まりを A の番号で 1 つ)

- [ ] **Step 1: Task 2 の結果を入れる** — 利用者の答え (八面体の番号・F の番号・球) で既定を直し、Task 1 と Task 7 のテストの既定の候補もそれに合わせる。Run: `python -m pytest tests/test_mesh_geom.py tests/test_rig_mesh.py -q` / Expected: all passed
- [ ] **Step 2: Alicia の 2 つのアドオンを作る** — Run (曲と踊りは手元の素材。規約の確かめは `feat/competitive-positioning` の docs/audit/2026-12-03-mmd-asset-terms.md):
  `python convert_image_mode.py <Alicia_solid.pmx> --motion <踊り.vmd> --audio <曲> --figure-shape mesh -o dist/test/BlockVideoPlayer-test-mesh-plates.mcaddon` と、同じものに `--figure-mesh-writer polymesh` を足して `...-mesh-polymesh.mcaddon`。ログの三角形の数・細かさ・シートの大きさ・作る時間と、geo.json の大きさを記録する。
- [ ] **Step 3: 利用者に実機で確かめてもらう** — 両方で setup → 再生 → 最後まで → 止める。そばに立って OBS で録画 (今の「高」の人物の録画と同じ位置から)。関節 (肘・膝) を近くで見る。
- [ ] **Step 4: 録画を測る** — Run: `python scripts/analyze_recording.py <録画>` / fps と、止まり・ちらつきを記録する。
- [ ] **Step 5: 結果を書く** — `docs/research/mmd_mesh_runtime_2026-12.md` に、PC の数字 (実測) と、測っていない機種 (未確認)。正式の基準 (設計の「正式の基準」) を満たしたかを書く。CHANGELOG の未リリースに 1 項目。
- [ ] **Step 6: 全体のテスト** — Run: `python -m pytest -q -p no:cacheprovider` / Expected: 全部 passed
- [ ] **Step 7: コミット** — `git commit -am "docs(mesh): in-game results and default conventions from the probe"`
