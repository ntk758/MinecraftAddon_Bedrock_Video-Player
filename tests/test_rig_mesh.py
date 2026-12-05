"""三角形の人物 (image_mode/rig_mesh.py。docs/superpowers/specs/2026-12-05-mmd-mesh-figure-design.md) のテスト。

モデルと踊りは tests/mmd_fixture.py の箱の人形 (実在のモデルは使わない)。
"""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mmd_fixture import INDEX, write_doll  # noqa: E402
from image_mode import planes, rig, rig_mesh  # noqa: E402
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


KNEE = INDEX["左ひざD"]
THIGH = INDEX["左足"]


def add_knee_ring(model):
    """左ひざの周りに、ウェイトを 左足 と 左ひざD に分けた細い輪 (箱の側面 8 つの三角形) を足す。人形は全部の頂点が
    1 つのボーンなので、関節をまたぐ三角形はこの輪だけ。足した三角形の PMX の番号を返す。"""
    corners = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], np.float64)
    ring = np.array([1.0, 5.0, 0.0]) + corners * np.array([0.46, 0.25, 0.46])
    low = corners[:, 1] < 0          # 下の 4 つはひざ寄り、上の 4 つは腿寄り
    indices = np.zeros((8, 4), np.int64)
    weights = np.zeros((8, 4), np.float32)
    indices[:, 0] = np.where(low, KNEE, THIGH)
    indices[:, 1] = np.where(low, THIGH, KNEE)
    weights[:, 0], weights[:, 1] = 0.75, 0.25
    base = len(model.positions)
    quads = [(0, 4, 5, 1), (2, 3, 7, 6), (0, 1, 3, 2), (4, 6, 7, 5)]   # 側面 4 つ (上下の面は無し)
    tris = np.array([[base + a, base + b, base + c] for a, b, c, d in quads for a, b, c in ((a, b, c), (a, c, d))])
    model.positions = np.concatenate([model.positions, ring.astype(model.positions.dtype)])
    for name, fill in (("normals", 0.0), ("uvs", 0.5), ("edge_scales", 1.0)):
        array = getattr(model, name)
        if array is not None:
            model.__dict__[name] = np.concatenate([array, np.full((8,) + array.shape[1:], fill, array.dtype)])
    model.bone_indices = np.concatenate([model.bone_indices, indices.astype(model.bone_indices.dtype)])
    model.bone_weights = np.concatenate([model.bone_weights, weights.astype(model.bone_weights.dtype)])
    first = len(model.faces)
    model.faces = np.concatenate([model.faces, tris.astype(model.faces.dtype)])
    model.materials.append(dict(model.materials[0], name="knee", face_count=3 * len(tris)))
    return np.arange(first, len(model.faces))


@pytest.fixture
def knee_doll(doll):
    model, materials, tracks = doll
    return model, materials, tracks, add_knee_ring(model)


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
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    assert [(BONE_NAMES[j.parent], BONE_NAMES[j.child]) for j in built.joints] == [("左足", "左ひざD")]
    assert set(built.owner[np.isin(built.faces, ring)].tolist()) == {built.joints[0].bone}
    for k, joint in enumerate(built.joints):
        assert joint.bone == len(model.bones) + k
        assert built.parents[joint.bone] == joint.parent
        assert built.parents[joint.child] == joint.parent
        assert np.allclose(built.rest_positions[joint.bone], built.rest_positions[joint.child])


def test_joint_skin_is_half_way(knee_doll):
    model, _materials, tracks, _ring = knee_doll
    built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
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
        built = rig_mesh.build_mesh_rig(model, [tracks], voxels=32, joints=joints)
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
