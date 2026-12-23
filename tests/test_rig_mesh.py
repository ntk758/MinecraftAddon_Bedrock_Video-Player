"""三角形の人物 (image_mode/rig_mesh.py。docs/superpowers/specs/2026-12-05-mmd-mesh-figure-design.md) のテスト。

モデルと踊りは tests/mmd_fixture.py の箱の人形 (実在のモデルは使わない)。
"""
import dataclasses
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mmd_fixture import INDEX, write_doll  # noqa: E402
from image_mode import mesh_geom, planes, rig, rig_mesh, rig_stretch  # noqa: E402
from mvcodec import mmd  # noqa: E402

S45, C45 = math.sin(math.pi / 4), math.cos(math.pi / 4)
# test_image_rig.py と同じ踊り: 左腕を 90 度上げ、左足を IK で持ち上げる (ひざが曲がる)
DANCE = [("左腕", 0, (0, 0, 0), (0, 0, 0, 1)), ("左腕", 30, (0, 0, 0), (0, 0, S45, C45)),
         ("左足ＩＫ", 0, (0, 0, 0), (0, 0, 0, 1)), ("左足ＩＫ", 30, (0, 3, -1), (0, 0, 0, 1)),
         ("センター", 0, (0, 0, 0), (0, 0, 0, 1)), ("センター", 30, (0, 0, 0), (0, 0, 0, 1))]
BONE_NAMES = {i: name for name, i in INDEX.items()}


@pytest.fixture
def doll(tmp_path):
    pmx, vmd = write_doll(tmp_path, DANCE)
    model, materials = rig.load_model(pmx)
    return model, materials, mmd.read_vmd(vmd)


RING_TRIANGLES = 8     # mmd_fixture の knee_ring (左ひざの周りの、ウェイトを 左足 と 左ひざD に分けた輪の側面)


@pytest.fixture
def knee_doll(tmp_path):
    """人形はほかの頂点が全部 1 つのボーンなので、関節をまたぐ三角形はこの輪だけ。(モデル, 材質, 踊り, 輪の三角形の番号)"""
    pmx, vmd = write_doll(tmp_path, DANCE, knee_ring=True)
    model, materials = rig.load_model(pmx)
    return model, materials, mmd.read_vmd(vmd), np.arange(len(model.faces) - RING_TRIANGLES, len(model.faces))


def _area(points):
    return 0.5 * np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1)


# --- 骨組み (Task 4) ---

def test_every_used_triangle_sits_on_a_kept_or_joint_bone(doll):
    model, _materials, tracks = doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    assert set(built.owner.tolist()) <= set(built.bones)
    assert len(built.faces) == len(built.owner) > 0
    assert (_area(built.vertices[np.asarray(model.faces)[built.faces]]) > 0).all()
    # 親が先の順
    seen = set()
    for bone in built.bones:
        assert built.parents[bone] < 0 or built.parents[bone] in seen
        seen.add(bone)


def test_bones_that_never_move_are_merged_like_the_voxel_rig(doll):
    model, materials, tracks = doll
    mesh = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    voxel = rig.build_rig(model, materials, [tracks], voxels=32)
    pmx_bones = [b for b in mesh.bones if b < len(model.bones)]
    assert {BONE_NAMES[b] for b in pmx_bones} == {BONE_NAMES[b] for b in voxel.bones}
    assert mesh.poses_checked > 1


def test_a_model_without_a_dance_keeps_only_the_root(doll):
    model, _materials, _tracks = doll
    built = rig_mesh.build_mesh_rig(model, [], voxels=32)
    assert [BONE_NAMES[b] for b in built.bones] == ["センター"]
    assert built.joints == ()


def test_degenerate_and_hidden_triangles_are_skipped(doll):
    model, _materials, tracks = doll
    faces = np.array(model.faces, copy=True)
    faces[0] = [faces[0][0], faces[0][0], faces[0][1]]          # 同じ点を 2 回使う三角形
    model.faces = faces
    hidden = len(model.materials) - 1
    model.materials[hidden] = dict(model.materials[hidden], diffuse=(1.0, 1.0, 1.0, 0.0))
    hidden_count = model.materials[hidden]["face_count"] // 3
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    assert built.skipped == {"degenerate": 1, "hidden": hidden_count}
    assert 0 not in built.faces.tolist()
    assert built.faces.max() < len(faces) - hidden_count


def test_the_doll_without_the_ring_has_no_joint_bones(doll):
    model, _materials, tracks = doll
    assert rig_mesh.build_mesh_rig(model, [tracks], voxels=32).joints == ()


def test_joint_bones_get_numbers_after_the_pmx_bones(knee_doll):
    model, _materials, tracks, ring = knee_doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32, pieces=0)
    assert [(BONE_NAMES[j.parent], BONE_NAMES[j.child]) for j in built.joints] == [("左足", "左ひざD")]
    assert set(built.owner[np.isin(built.faces, ring)].tolist()) == {built.joints[0].bone}
    for k, joint in enumerate(built.joints):
        assert joint.bone == len(model.bones) + k
        assert built.parents[joint.bone] == joint.parent
        assert built.parents[joint.child] == joint.parent
        assert np.allclose(built.rest_positions[joint.bone], built.rest_positions[joint.child])


def test_joint_skin_is_half_way(knee_doll):
    model, _materials, tracks, _ring = knee_doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32, pieces=0)
    joint = built.joints[0]
    c0 = built.rest_positions[joint.child]
    skins = np.tile(np.eye(4), (1, len(model.bones), 1, 1))
    turn = np.eye(4)
    turn[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]      # x 軸の周りに 90 度
    move = np.eye(4)
    move[:3, 3] = c0
    back = np.eye(4)
    back[:3, 3] = -c0
    skins[0, joint.child] = move @ turn @ back
    out = rig_mesh.extend_skins(skins, built)
    assert out.shape == (1, len(model.bones) + len(built.joints), 4, 4)
    half = out[0, joint.bone]
    angle = math.degrees(math.acos((np.trace(half[:3, :3]) - 1) / 2))
    assert angle == pytest.approx(45.0, abs=1e-6)
    assert np.allclose(half[:3, :3] @ c0 + half[:3, 3], c0)


def test_joint_bones_shrink_the_error_at_the_knee(knee_doll):
    # 30 フレームでひざが曲がる。輪の頂点の、部品の変形で動かした位置と PMX のスキニングの位置のずれ (95 パーセンタイル)
    model, _materials, tracks, ring = knee_doll
    poser = mmd.Poser(model)
    skin = poser.pose(tracks, 30.0)
    truth = mmd.skin_vertices(model, skin)

    def error(joints):
        built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32, joints=joints, pieces=0)
        posed = rig_mesh.posed_vertices(built, rig_mesh.extend_skins(skin[None], built)[0])
        on_ring = np.isin(built.faces, ring)
        true = truth[np.asarray(model.faces)[built.faces[on_ring]]]
        return np.percentile(np.linalg.norm(posed[on_ring] - true, axis=2), 95)

    with_joints, without = error(True), error(False)
    assert without > 0.05
    assert with_joints < 0.5 * without


def test_part_points_are_the_vertices_of_the_part_in_voxels(doll):
    model, _materials, tracks = doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    bone = built.bones[0]
    points = built.part_points(bone)
    expected = built.grid.to_voxel(built.vertices[np.asarray(model.faces)[built.faces[built.owner == bone]]].reshape(-1, 3))
    assert np.allclose(np.sort(points, axis=0), np.sort(expected, axis=0))


# --- テクスチャのシート (Task 5) ---

UNIT = 4.0   # テストでは geometry の座標 = MMD の座標 × UNIT


def _sheet(model, built, base_dir, **options):
    points = built.vertices[built.face_vertices] * UNIT
    return rig_mesh.mesh_sheet(built, model, base_dir, points, UNIT, **options)


def _edge_distances(pixels, xs, ys):
    """画素の中心 (xs + 0.5, ys + 0.5) から三角形 pixels (3, 2) の 3 辺までの、内側を正とする距離 (N, 3)。"""
    centre = np.stack([xs + 0.5, ys + 0.5], axis=1)

    def cross(u, v):
        return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]

    area = cross(pixels[1] - pixels[0], pixels[2] - pixels[0])
    out = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        edge = pixels[b] - pixels[a]
        out.append(np.sign(area) * cross(edge, centre - pixels[a]) / np.linalg.norm(edge))
    return np.stack(out, axis=1)


def test_cell_pixels_inside_the_triangle_are_opaque_and_outside_clear(doll, tmp_path):
    model, _materials, tracks = doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    sheet = _sheet(model, built, tmp_path, sheet=256)
    image = np.asarray(sheet.image)
    assert image.shape[1::-1] == sheet.size
    assert len(sheet.frames) == len(sheet.pixels) == len(sheet.places) == len(sheet.texels) == len(built.faces)
    inside_seen = outside_seen = 0
    for pixels, place in zip(sheet.pixels, sheet.places):
        width, height = int(np.ceil(pixels[:, 0].max() - 1e-9)), int(np.ceil(pixels[:, 1].max() - 1e-9))
        ys, xs = np.mgrid[0:height, 0:width]
        xs, ys = xs.ravel(), ys.ravel()
        alpha = image[place.y + ys, place.x + xs, 3]
        distance = _edge_distances(pixels, xs, ys).min(axis=1)
        assert (alpha[distance >= 0.5] == 255).all()
        assert (alpha[distance < -1.0] == 0).all()
        inside_seen += int((distance >= 0.5).sum())
        outside_seen += int((distance < -1.0).sum())
    assert inside_seen > 0 and outside_seen > 0


def test_the_sheet_takes_the_material_colour_without_a_texture(doll, tmp_path):
    model, _materials, tracks = doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    sheet = _sheet(model, built, tmp_path, sheet=256, shade=False)
    image = np.asarray(sheet.image)
    first = int(np.flatnonzero(built.faces == 0)[0] if 0 in built.faces else 0)
    pixels, place = sheet.pixels[first], sheet.places[first]
    centre = pixels.mean(axis=0).astype(int)
    expected = np.clip(np.asarray(model.materials[0]["diffuse"][:3]) * (154 / 255)
                       + np.asarray(model.materials[0]["ambient"]), 0, 1) * 255
    assert np.allclose(image[place.y + centre[1], place.x + centre[0], :3], expected, atol=1.5)


def _textured_model(tmp_path, texture_name="skin.png", uv_shift=0.0, size=16):
    from types import SimpleNamespace
    from PIL import Image
    texture = np.zeros((size, size, 4), np.uint8)
    texture[..., 3] = 255
    texture[: size // 2, : size // 2, 0] = 255        # 左上の 4 分の 1 が赤、ほかは黒
    Image.fromarray(texture, "RGBA").save(tmp_path / "skin.png")
    uv = np.array([[0.0, 0.0], [0.5, 0.0], [0.0, 0.5]], np.float32) + uv_shift
    model = SimpleNamespace(
        positions=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], np.float32),
        normals=np.array([[0, 0, -1]] * 3, np.float32), uvs=uv, faces=np.array([[0, 1, 2]]),
        textures=[texture_name], bones=[{"name": "root"}],
        materials=[{"diffuse": (1.0, 1.0, 1.0, 1.0), "ambient": (0.0, 0.0, 0.0), "face_count": 3, "texture": 0}])
    built = rig_mesh.MeshRig(None, [0], {0: -1}, {0: 0}, np.array([0]), np.array([0]), np.array([[0, 1, 2]]),
                             np.zeros((1, 3)), (), model.positions.astype(np.float64), ["root"], 0,
                             {"degenerate": 0, "hidden": 0})
    return model, built


def test_texture_colour_is_sampled_with_wrapping_uvs(tmp_path):
    plain = _sheet(*_textured_model(tmp_path), tmp_path, sheet=64, shade=False)
    wrapped = _sheet(*_textured_model(tmp_path, uv_shift=1.0), tmp_path, sheet=64, shade=False)
    a, b = np.asarray(plain.image), np.asarray(wrapped.image)
    assert a.shape == b.shape
    assert np.abs(a.astype(int) - b.astype(int)).max() <= 1
    assert a[..., 0].max() == 154     # 赤い所が出ている (赤 × 光の色 154/255)


def test_unreadable_texture_falls_back_to_the_material_colour(tmp_path):
    lines = []
    model, built = _textured_model(tmp_path, texture_name="missing.png")
    sheet = _sheet(model, built, tmp_path, sheet=64, shade=False, log=lines.append)
    image = np.asarray(sheet.image)
    assert any("missing.png" in line for line in lines)
    opaque = image[image[..., 3] > 0]
    assert len(opaque) and (opaque[:, :3] == 154).all()     # 白 × 光の色 (154/255)


def test_density_is_capped_by_the_source_texture(tmp_path):
    lines = []
    model, built = _textured_model(tmp_path)
    sheet = _sheet(model, built, tmp_path, sheet=4096, log=lines.append)
    # UV の面積 = 0.5 × 0.5 / 2 × 16² = 32 画素、面の面積 = 0.5 MMD 単位² → 元の細かさ 8 テクセル / MMD 単位
    assert sheet.texels[0] * UNIT == pytest.approx(8.0)
    assert np.asarray(sheet.image).shape[0] <= 8 + 2
    assert any("テクセル" in line for line in lines)


def test_a_coarse_texture_keeps_a_fine_outline(tmp_path):
    """まとまりを使う人物では、粗いテクスチャの三角形も輪郭が階段に見えない細かさにする (実機の確認 2026-12-23: スカートの裏地)。"""
    model, built = _textured_model(tmp_path)
    piece = rig_stretch.Piece(0, 0, 0, (0.0, 0.0, 0.0), np.eye(3))
    sheet = _sheet(model, dataclasses.replace(built, pieces=(piece,)), tmp_path, sheet=4096)
    assert sheet.texels[0] * UNIT * rig.rest_height(model) == pytest.approx(rig_mesh.OUTLINE_TEXELS)


def test_too_many_triangles_for_the_sheet_stops(doll, tmp_path):
    model, _materials, tracks = doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    with pytest.raises(planes.SheetOverflow, match=str(len(built.faces))):
        _sheet(model, built, tmp_path, sheet=8)


# --- 表情の差し替え (Task 6) ---

MOUTH = [("あ", 0, 0.0), ("あ", 10, 1.0), ("あ", 20, 0.0), ("にやり", 25, 0.0), ("にやり", 30, 1.0)]


def test_mouth_patch_swaps_the_mouth_triangles(tmp_path):
    from image_mode import rig_face
    pmx, vmd = write_doll(tmp_path, DANCE, morphs=MOUTH, extras=True)
    model, _materials = rig.load_model(pmx)
    frames = np.arange(0, 31)
    tracks = rig_face.merged_morph_tracks(vmd)
    built = rig_mesh.build_mesh_rig(model, [], voxels=48)
    patched = rig_mesh.build_mesh_patches(built, model, tracks, frames, states=4, log=lambda _t: None)
    [patch] = patched.patches
    assert patch.morphs == ["あ"]
    assert len(patch.states) == 4 and np.allclose(patch.weights[0], 0)
    assert len(patch.labels) == len(frames)
    assert patch.labels[0] == 0 and patch.labels[10] == int(np.argmax(patch.weights[:, 0]))
    # 差し替える三角形は部品から抜けている (残りはそのまま)
    assert len(patch.faces) and not np.isin(patch.faces, patched.faces).any()
    assert len(patched.faces) + len(patch.faces) == len(built.faces)
    assert patch.bone in patched.parents
    # 状態 0 は初期姿勢の頂点、口を一番開けた状態は口の頂点が下がる
    rest = np.asarray(model.positions, np.float64)
    assert np.allclose(patch.states[0], rest)
    opened = patch.states[int(np.argmax(patch.weights[:, 0]))]
    moved = np.abs(opened - rest).max(axis=1) > 1e-6
    assert moved.any() and (opened[moved, 1] < rest[moved, 1]).all()


def test_no_morph_keys_leave_the_rig_unchanged(doll):
    model, _materials, tracks = doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    assert rig_mesh.build_mesh_patches(built, model, {}, np.arange(5), log=lambda _t: None) is built


# --- 書き出し (Task 7) ---

def _figure(model, built, base_dir, writer, **options):
    placing = rig_mesh.mesh_placing(built, 3)
    sheet = rig_mesh.mesh_sheet(built, model, base_dir, rig_mesh.triangle_points_geo(built, placing), placing.scale * built.grid.scale,
                                sheet=512, log=lambda _t: None,
                                patch_points=rig_mesh.patch_points_geo(built, placing))
    return placing, sheet, rig_mesh.mesh_figure_dict(built, sheet, writer=writer, placing=placing, **options)


def _cubes_in_order(figure, built):
    by_name = {b["name"]: b for b in figure["bones"]}
    cubes = []
    for bone in built.bones:
        cubes += by_name.get(rig.scaler_name(bone), by_name[rig.bone_name(bone)]).get("cubes", [])
    order = np.concatenate([np.flatnonzero(built.owner == bone) for bone in built.bones])
    return cubes, order


@pytest.mark.parametrize("pieces", [0, 512])
def test_plate_corners_land_on_the_rest_triangles(knee_doll, tmp_path, pieces):
    model, _materials, tracks, _ring = knee_doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32, pieces=pieces)
    assert bool(built.pieces) == bool(pieces)
    placing, sheet, figure = _figure(model, built, tmp_path, "plates")
    points = rig_mesh.triangle_points_geo(built, placing)
    cubes, order = _cubes_in_order(figure, built)
    assert len(cubes) == len(built.faces) == figure["quads"]
    for cube, i in zip(cubes, order):
        frame, texel = sheet.frames[i], sheet.texels[i]
        corners = mesh_geom.plate_corners(cube)
        width, height = cube["size"][0], cube["size"][1]
        right, up = corners[1] - corners[0], corners[3] - corners[0]
        p0, p1, apex = (points[i][k] for k in frame.order)
        assert np.allclose(corners[0], p0, atol=1e-3)
        assert np.allclose(corners[0] + right * frame.length / width, p1, atol=2e-3)
        assert np.allclose(corners[0] + right * frame.apex / width + up * frame.height / height, apex, atol=2e-3)
        assert cube["uv"]["north"]["uv"] == [sheet.places[i].x, sheet.places[i].y]


def test_polymesh_bones_hold_every_triangle_once(knee_doll, tmp_path):
    model, _materials, tracks, _ring = knee_doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    _placing, _sheet, figure = _figure(model, built, tmp_path, "polymesh")
    meshes = [b["poly_mesh"] for b in figure["bones"] if "poly_mesh" in b]
    assert sum(len(m["polys"]) for m in meshes) == len(built.faces) == figure["quads"]
    for m in meshes:
        # 実機 (2 回目の試験用アドオン): normalized_uvs が false でも、uvs は 0〜1 として読まれた (画素の値は端に寄って
        # 1 色になった)。0〜1 で、v は上向き (1 - 行 / 高さ) で書く
        assert m["normalized_uvs"] is True
        uvs = np.array(m["uvs"], float)
        assert (uvs >= 0).all() and (uvs <= 1).all()
        assert len(m["positions"]) == len(m["normals"]) == len(m["uvs"]) == 3 * len(m["polys"])
        assert np.isfinite(np.array(m["positions"], float)).all() and np.isfinite(np.array(m["uvs"], float)).all()
        assert np.allclose(np.linalg.norm(np.array(m["normals"], float), axis=1), 1, atol=1e-3)
        # 実機では、3 頂点の poly は描かれず (試験用のアドオンの F)、4 頂点の poly は描かれた (球)。
        # 三角形は、3 つ目の頂点を繰り返した 4 頂点で書く
        assert all(len(poly) == 4 and poly[3] == poly[2] and all(len(set(corner)) == 1 for corner in poly)
                   for poly in m["polys"])
    assert not any("cubes" in b for b in figure["bones"])


def test_figure_dict_has_the_same_keys_as_the_voxel_figure(doll, tmp_path):
    model, materials, tracks = doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    _placing, _sheet, figure = _figure(model, built, tmp_path, "plates")
    voxel = rig.rig_figure(rig.build_rig(model, materials, [tracks], voxels=32), figure_blocks=3)
    assert set(figure) == set(voxel)
    assert set(figure["rig"]) >= {"placing", "bones", "parents"}
    assert figure["frames"] == figure["per_sheet"] == 1 and len(figure["sheets"]) == 1
    assert (figure["sheet_width"], figure["sheet_height"]) == figure["sheets"][0].size
    assert figure["size_blocks"][2] == 3


def test_movers_get_a_moving_parent_bone(doll, tmp_path):
    model, _materials, tracks = doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    root = built.bones[0]
    _placing, _sheet, figure = _figure(model, built, tmp_path, "plates", movers=[root])
    names = {b["name"]: b for b in figure["bones"]}
    assert names[rig.bone_name(root)]["parent"] == f"m{root}"


def test_patch_states_become_switch_bones(tmp_path):
    from image_mode import rig_face
    pmx, vmd = write_doll(tmp_path, DANCE, morphs=MOUTH, extras=True)
    model, _materials = rig.load_model(pmx)
    built = rig_mesh.build_mesh_rig(model, [], voxels=48)
    built = rig_mesh.build_mesh_patches(built, model, rig_face.merged_morph_tracks(vmd), np.arange(31), states=3,
                                        log=lambda _t: None)
    [patch] = built.patches
    for writer in rig_mesh.WRITERS:
        _placing, sheet, figure = _figure(model, built, tmp_path, writer)
        names = {b["name"]: b for b in figure["bones"]}
        assert len(sheet.frames) == len(built.faces) + len(patch.states) * len(patch.faces)
        for state in range(len(patch.states)):
            entry = names[f"e0s{state}"]
            assert entry["parent"] == rig.bone_name(patch.bone)
            count = len(entry["cubes"]) if writer == "plates" else len(entry["poly_mesh"]["polys"])
            assert count == len(patch.faces)


def test_polymesh_uvs_point_at_the_triangle_on_the_sheet(knee_doll, tmp_path):
    model, _materials, tracks, _ring = knee_doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    _placing, sheet, figure = _figure(model, built, tmp_path, "polymesh")
    first = next(b for b in figure["bones"] if "poly_mesh" in b)
    index = int(np.flatnonzero(built.owner == built.bones[[rig.bone_name(b) for b in built.bones].index(first["name"])])[0])
    frame, pixels, place = sheet.frames[index], sheet.pixels[index], sheet.places[index]
    uv = np.array(first["poly_mesh"]["uvs"][:3], float)
    width, height = sheet.size
    for k in range(3):
        expected = pixels[k] + (place.x, place.y)
        got = uv[frame.order[k]]
        assert got[0] * width == pytest.approx(expected[0], abs=1e-3)
        assert (1 - got[1]) * height == pytest.approx(expected[1], abs=1e-3)
