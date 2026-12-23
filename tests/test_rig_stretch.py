"""三角形の人物の「伸び縮みするまとまり」(image_mode/rig_stretch.py。docs/superpowers/specs/2026-12-23-mmd-mesh-stretch-design.md) のテスト。"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mmd_fixture import INDEX, write_doll  # noqa: E402
from image_mode import planes, rig, rig_anim, rig_mesh, rig_stretch  # noqa: E402
from mvcodec import mmd  # noqa: E402

# 左足ＩＫ を前へ、右足ＩＫ を後ろへ (左足と右足が逆向きに回り、間の帯が伸びてねじれる)
SPLIT = [("左足ＩＫ", 0, (0, 0, 0), (0, 0, 0, 1)), ("左足ＩＫ", 30, (0, 2, -4), (0, 0, 0, 1)),
         ("右足ＩＫ", 0, (0, 0, 0), (0, 0, 0, 1)), ("右足ＩＫ", 30, (0, 2, 4), (0, 0, 0, 1)),
         ("センター", 0, (0, 0, 0), (0, 0, 0, 1)), ("センター", 30, (0, 0, 0), (0, 0, 0, 1))]
STRIP = 8       # 帯 1 本の側面の三角形


def _dance(tmp_path, strips=1):
    pmx, vmd = write_doll(tmp_path, SPLIT, hip_strip=strips)
    model, _materials = rig.load_model(pmx)
    poser = mmd.Poser(model)
    skins = np.array([poser.pose(mmd.read_vmd(vmd), f) for f in range(31)], np.float32)
    return model, poser, skins


def _worst(model, skins, mesh) -> np.ndarray:
    """三角形ごとの、MMD の頂点とのずれの最大 (全部のコマ)。"""
    posed, scales = rig_mesh.pose_parts(skins, mesh, model)
    out = np.zeros(len(mesh.faces))
    for f in range(len(skins)):
        true = mmd.skin_vertices(model, skins[f].astype(np.float64))[mesh.face_vertices]
        moved = rig_mesh.posed_vertices(mesh, posed[f], None if scales is None else scales[f])
        out = np.maximum(out, np.linalg.norm(moved - true, axis=2).max(axis=1))
    return out


def _on_strip(model, mesh, strips=1):
    return mesh.faces >= len(model.faces) - STRIP * strips


def test_pieces_close_the_strip_between_the_legs(tmp_path):
    model, _poser, skins = _dance(tmp_path)
    stiff = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32, pieces=0)
    loose = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32)
    before = _worst(model, skins, stiff)[_on_strip(model, stiff)]
    after = _worst(model, skins, loose)[_on_strip(model, loose)]
    height = float(np.ptp(np.asarray(model.positions)[:, 1]))
    assert before.max() > 0.02 * height
    assert after.max() < 1.5 * rig_stretch.PIECE_TOLERANCE * height      # 見本のコマの外でも、決めたずれの近くまで


def test_triangles_that_follow_one_bone_stay_on_it(tmp_path):
    model, _poser, skins = _dance(tmp_path)
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32)
    first = mesh.pieces[0].bone
    assert (mesh.owner[~_on_strip(model, mesh)] < first).all()
    assert (mesh.owner[_on_strip(model, mesh)] >= first).any()
    assert INDEX["左足"] in mesh.owner


def test_the_search_only_holds_the_triangles_that_come_off(tmp_path, monkeypatch):
    """まとまりを探す計算に、ずれない三角形の動きも全部渡していた (10 万面で約 0.7 GB。#257)。"""
    model, _poser, skins = _dance(tmp_path)
    sizes = []

    class Watched(rig_stretch._Search):
        def __init__(self, points, moved, near, owner):
            sizes.append((len(points), len(moved), len(owner)))
            super().__init__(points, moved, near, owner)

    monkeypatch.setattr(rig_stretch, "_Search", Watched)
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32)
    assert mesh.pieces and len(sizes) == 1
    assert set(sizes[0]) == {sizes[0][0]} and sizes[0][0] <= STRIP < len(model.faces)


def test_pieces_hang_from_a_kept_bone_and_come_last(tmp_path):
    model, _poser, skins = _dance(tmp_path, 2)
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32)
    count = len(mesh.pieces)
    assert count and mesh.joints == ()
    assert mesh.bones[-count:] == [piece.bone for piece in mesh.pieces] == list(
        range(len(model.bones), len(model.bones) + count))
    for piece in mesh.pieces:
        assert piece.parent in mesh.bones[:-count] and mesh.parents[piece.bone] == piece.parent
        assert np.allclose(piece.axes @ piece.axes.T, np.eye(3), atol=1e-9)
        assert np.linalg.det(piece.axes) == pytest.approx(1.0)
        assert (mesh.owner == piece.bone).any()
        assert np.allclose(mesh.rest_positions[piece.bone], piece.pivot)


@pytest.mark.parametrize("limit", [1, 2, 3])
def test_the_number_of_pieces_is_limited(tmp_path, limit):
    model, _poser, skins = _dance(tmp_path, 2)
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32, pieces=limit)
    assert 1 <= len(mesh.pieces) <= limit
    assert set(mesh.owner.tolist()) <= set(mesh.bones)


def _with_physics(model, bones):
    """モデルの、bones (名前) を物理で揺れるボーンにしたもの。"""
    model.rigid_bodies = [{"bone": INDEX[name], "mode": mmd.RIGID_PHYSICS} for name in bones]
    return model


def test_pieces_hang_from_a_bone_that_does_not_swing(tmp_path):
    model, _poser, skins = _dance(tmp_path)
    mesh = rig_mesh.build_mesh_rig(_with_physics(model, ["左足", "右足"]), posed=[skins], voxels=32)
    legs = {INDEX["左足"], INDEX["右足"]}
    assert mesh.pieces
    for piece in mesh.pieces:
        assert piece.near in legs and piece.parent not in legs
        assert piece.parent in rig.ancestors(mmd.Poser(model).parent, piece.near)


def test_bones_that_hold_nothing_are_left_out(tmp_path):
    """三角形が全部まとまりに移ったボーンは、geometry に入れない (動きのキーが無駄になる)。"""
    model, _poser, skins = _dance(tmp_path)
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32)
    used = set(mesh.owner.tolist()) | {piece.parent for piece in mesh.pieces}
    for bone in list(used):
        while bone >= 0:
            used.add(bone)
            bone = mesh.parents[bone]
    assert set(mesh.bones) == used == set(mesh.parents)


@pytest.mark.parametrize("emptied", [0, 1, None])
def test_a_face_that_changes_takes_its_triangles_out_of_the_pieces(tmp_path, monkeypatch, emptied):
    # 表情で差し替える三角形は部品から抜ける。まとまりの三角形が全部抜けると、人物を作れずに止まっていた
    from image_mode import rig_face

    pmx, vmd = write_doll(tmp_path, SPLIT, hip_strip=1, extras=True, morphs=[("あ", 0, 0.0), ("あ", 10, 1.0)])
    model, _materials = rig.load_model(pmx)
    poser = mmd.Poser(model)
    skins = np.array([poser.pose(mmd.read_vmd(vmd), f) for f in range(31)], np.float32)
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32)
    first, count = mesh.pieces[0].bone, len(mesh.pieces)
    assert count > 2
    gone = mesh.owner >= first if emptied is None else mesh.owner == first + emptied
    region = np.zeros(len(model.faces), bool)
    region[mesh.faces[gone]] = True
    monkeypatch.setattr(rig_face, "_region_faces", lambda *_args: region)
    patched = rig_mesh.build_mesh_patches(mesh, model, rig_face.merged_morph_tracks(vmd), np.arange(31), log=lambda _t: None)
    left = count - (count if emptied is None else 1)
    assert len(patched.patches) == 1 and len(patched.pieces) == left
    assert patched.bones[len(patched.bones) - left:] == [piece.bone for piece in patched.pieces] == list(range(first, first + left))
    assert len(patched.rest_positions) == len(patched.names) == first + left and set(patched.parents) == set(patched.bones)
    # 残った三角形は、抜く前と同じように動く
    assert np.allclose(_worst(model, skins, patched), _worst(model, skins, mesh)[~gone], atol=1e-5)
    assert np.allclose(rig_mesh.rest_corners(patched), rig_mesh.rest_corners(mesh)[~gone])
    assert rig_mesh.seam_growth(patched).shape == (len(patched.faces), 3, 3)
    posed, scales = rig_mesh.pose_parts(skins, patched, model)
    assert np.isfinite(rig_anim.Motion(patched, posed, poser, scales=scales).move).all()


def test_no_dance_makes_no_pieces(tmp_path):
    model, _poser, _skins = _dance(tmp_path)
    mesh = rig_mesh.build_mesh_rig(model, [], voxels=32)
    assert mesh.pieces == () and len(mesh.bones) == 1


def test_a_dance_without_poses_is_sampled(tmp_path):
    pmx, vmd = write_doll(tmp_path, SPLIT, hip_strip=1)
    model, _materials = rig.load_model(pmx)
    mesh = rig_mesh.build_mesh_rig(model, [mmd.read_vmd(vmd)], voxels=32)
    assert mesh.pieces


def _turn(axis, angle):
    x, y, z = np.asarray(axis, np.float64) / np.linalg.norm(axis)
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(angle) * cross + (1 - np.cos(angle)) * cross @ cross


def test_a_stretch_along_a_slanted_axis_is_exact():
    rng = np.random.default_rng(3)
    p = rng.normal(size=(12, 3))
    p -= p.mean(axis=0)
    slant = _turn((1, 2, 3), 0.7)
    turns = np.array([_turn((3, -1, 2), 0.05 * f) for f in range(20)])
    grows = np.stack([1 + 0.05 * np.arange(20), 1 - 0.02 * np.arange(20), np.ones(20)], axis=1)
    moves = np.einsum("fij,jk,fk,lk->fil", turns, slant, grows, slant)
    moment = np.einsum("fij,jk->fik", moves, p.T @ p)
    turned, scale, axes = rig_stretch.solve(moment, p.T @ p, turns)
    assert np.allclose(np.einsum("fij,fj,kj->fik", turned, scale, axes), moves, atol=5e-3)
    assert np.allclose(np.linalg.det(turned), 1.0)
    assert (scale > 0).all()


def test_collapsed_points_keep_the_turn_of_the_bone():
    # 三角形が 1 点に潰れたコマでは、頂点から回転が決まらない。載せたボーンの回転のまま (そうしないと 1 コマで裏返る)
    near = np.array([_turn((0, 1, 0), 0.4), _turn((0, 1, 0), 0.5)])
    p = np.array([[1.0, 0, 0], [-0.5, 0.8, 0], [-0.5, -0.8, 0]])
    turned, scale, axes = rig_stretch.solve(np.zeros((2, 3, 3)), p.T @ p, near, np.eye(3))
    assert np.allclose(turned @ axes.T, near, atol=1e-6)
    assert np.isfinite(scale).all()


def test_the_game_animation_follows_the_dance(tmp_path):
    """アニメーションの JSON (回転・移動・倍率のキー) をゲームと同じ計算で戻した位置が、MMD の頂点と合う。キーの間の時刻も。"""
    model, poser, skins = _dance(tmp_path)
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32)
    posed, scales = rig_mesh.pose_parts(skins, mesh, model)
    motion = rig_anim.Motion(mesh, posed, poser, False, scales)
    placing = rig_mesh.mesh_placing(mesh, 3, motion.extent)
    animation, stats = rig_anim.build_animation(motion, placing, "animation.x.dance", piece_tolerance=0.05)
    assert stats["scale_keys"] > 0
    row = {bone: k for k, bone in enumerate(mesh.bones)}
    corners = mesh.grid.to_voxel(rig_mesh.rest_corners(mesh))
    for frame in (0, 7, 7.5, 20, 30):
        game = rig_anim.evaluate(animation, "animation.x.dance", motion, placing, frame / 30)[
            [row[bone] for bone in mesh.owner.tolist()]]
        moved = np.einsum("tij,tkj->tki", game[:, :3, :3], corners) + game[:, None, :3, 3]
        low, high = int(np.floor(frame)), int(np.ceil(frame))
        true = sum(mmd.skin_vertices(model, skins[f].astype(np.float64))[mesh.face_vertices] for f in (low, high)) / 2
        assert np.abs(moved - mesh.grid.to_voxel(true)).max() < 0.6       # ボクセル (1/32 の高さ)


@pytest.mark.parametrize("writer", rig_mesh.WRITERS)
def test_the_triangles_of_a_piece_sit_on_its_scale_bone(tmp_path, writer):
    model, poser, skins = _dance(tmp_path)
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32)
    posed, scales = rig_mesh.pose_parts(skins, mesh, model)
    motion = rig_anim.Motion(mesh, posed, poser, False, scales)
    placing = rig_mesh.mesh_placing(mesh, 3, motion.extent)
    sheet = rig_mesh.mesh_sheet(mesh, model, tmp_path, rig_mesh.triangle_points_geo(mesh, placing),
                                placing.scale * mesh.grid.scale, sheet=1024, log=None)
    figure = rig_mesh.mesh_figure_dict(mesh, sheet, writer=writer, placing=placing, movers=motion.movers(),
                                       extent=motion.extent)
    bones = {bone["name"]: bone for bone in figure["bones"]}
    names = [bone["name"] for bone in figure["bones"]]
    shape = "cubes" if writer == "plates" else "poly_mesh"
    for piece in mesh.pieces:
        turned, scaled = bones[f"b{piece.bone}"], bones[f"s{piece.bone}"]
        assert scaled["parent"] == turned["name"] and scaled["pivot"] == turned["pivot"]
        assert shape in scaled and shape not in turned
        assert names.index(turned["name"]) < names.index(scaled["name"])


def test_scale_values_go_to_the_geometry_axes():
    # ボクセルの軸 (x 右・y 奥・z 上) → geometry の軸 (x・y 上・z 奥)
    assert rig_anim.scale_values(np.array([2.0, 3.0, 4.0]), planes.DEFAULT_MAPPING).tolist() == [2.0, 4.0, 3.0]


def _square():
    """(0,0)-(1,1) の正方形を 2 つの三角形に分けたもの。対角線の 2 頂点は、三角形ごとに別の番号 (UV の境目と同じ)。"""
    positions = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], np.float64)
    return positions, np.array([[0, 1, 2], [3, 4, 5]])


def test_only_the_seam_between_two_bones_grows():
    positions, corners = _square()
    grown = rig_stretch.seam_growth(corners, positions, np.array([7, 8]), 0.05) @ positions[corners]
    # 対角線 x + y = 1 だけが、それぞれの外へ 0.05 動く。正方形の外の辺は同じ直線の上のまま
    first, second = grown
    assert np.allclose(first[1:, :2].sum(axis=1), 1 + 0.05 * np.sqrt(2))
    assert np.allclose(second[[0, 2], :2].sum(axis=1), 1 - 0.05 * np.sqrt(2))
    assert np.allclose(first[0], [0, 0, 0]) and np.allclose(second[1], [1, 1, 0])
    assert first[1, 1] == pytest.approx(0) and first[2, 0] == pytest.approx(0)


def test_triangles_on_the_same_bone_do_not_grow():
    positions, corners = _square()
    assert np.allclose(rig_stretch.seam_growth(corners, positions, np.array([7, 7]), 0.05), np.eye(3))


def test_thin_triangles_grow_only_a_share_of_their_height():
    positions = np.array([[0, 0, 0], [1, 0, 0], [0.5, 0.01, 0], [0, 0, 0], [1, 0, 0], [0.5, -1, 0]], np.float64)
    grown = rig_stretch.seam_growth(np.array([[0, 1, 2], [3, 4, 5]]), positions, np.array([1, 2]), 0.05) @ positions[
        np.array([[0, 1, 2], [3, 4, 5]])]
    assert grown[0, 0, 1] == pytest.approx(-0.01 * rig_stretch.GROW_LIMIT)
    assert grown[1, 0, 1] == pytest.approx(0.05)


def _tube(sides=12):
    """縦の筒の側面 (外向き) と、同じ場所の裏地 (内向き)。(頂点, 三角形, 材質, 法線)。"""
    angle = np.arange(sides) * 2 * np.pi / sides
    ring = np.stack([np.cos(angle), np.zeros(sides), np.sin(angle)], axis=1)
    side = np.concatenate([ring, ring + [0, 2, 0]])
    i, j = np.arange(sides), (np.arange(sides) + 1) % sides
    outer = np.concatenate([np.stack([i, i + sides, j], 1), np.stack([j, i + sides, j + sides], 1)])
    out = np.concatenate([ring, ring])
    return (np.concatenate([side, side]), np.concatenate([outer, outer[:, ::-1] + 2 * sides]),
            np.repeat([0, 1], len(outer)), np.concatenate([out, -out]))


@pytest.mark.parametrize("flip", [False, True])
def test_the_lining_is_the_sheet_that_faces_inwards(flip):
    positions, corners, material, normals = _tube()
    if flip:        # 三角形の頂点の回り方が逆のモデル
        corners = corners[:, ::-1]
    assert rig_stretch.lining(corners, positions, material, normals).tolist() == (material == 1).tolist()


def test_a_flat_sheet_is_not_a_lining():
    positions, corners = _square()
    normals = np.tile([0.0, 0.0, 1.0], (len(positions), 1))
    assert not rig_stretch.lining(corners, positions, np.zeros(2, int), normals).any()


def test_the_lining_does_not_grow_over_the_outside(tmp_path):
    positions, corners, material, _normals = _tube()
    owner = np.tile(np.arange(len(corners) // 2), 2)
    growth = rig_stretch.seam_growth(corners, positions, owner, 0.01, still=material == 1)
    assert np.allclose(growth[material == 1], np.eye(3))
    assert not np.allclose(growth[material == 0], np.eye(3))


# --- キーを落とす計算 (rig_anim) ---

def _slow_keys(count, ok):
    """1 本ずつ進める、分かりやすいほうの計算 (答え合わせ用)。start から倍々に伸ばし、だめなら二分で詰める。"""
    keys = [0]
    while keys[-1] < count - 1:
        start = keys[-1]
        good, step, bad = start + 1, 1, None
        while good < count - 1 and bad is None:
            end = min(count - 1, good + step)
            if ok(start, end):
                good, step = end, step * 2
            else:
                bad = end
        while bad is not None and bad - good > 1:
            middle = (good + bad) // 2
            good, bad = (middle, bad) if ok(start, middle) else (good, middle)
        keys.append(good)
    return keys


@pytest.mark.parametrize("count", [1, 2, 3, 5, 200])
def test_keys_are_the_same_as_reducing_one_bone_at_a_time(count):
    rng = np.random.default_rng(count)
    move = np.cumsum(rng.normal(size=(count, 12, 3)) * np.array([0, .01, .1, 1] * 3)[None, :, None], axis=0)

    def ok(k):
        def fits(i, j):
            t = np.linspace(0, 1, j - i + 1)[:, None]
            line = move[i, k] * (1 - t) + move[j, k] * t
            return np.linalg.norm(line - move[i:j + 1, k], axis=1).max() <= 0.2
        return fits

    expected = [[0] if count > 2 and np.abs(move[:, k] - move[0, k]).max() <= 0.2 else _slow_keys(count, ok(k))
                for k in range(12)]
    assert rig_anim.reduce_positions(move, 0.2) == expected


def test_keys_never_cross_a_switch():
    move = np.zeros((20, 1, 3))
    move[10:] = 5.0
    breaks = np.zeros((20, 1), bool)
    breaks[[10, 15]] = True
    keys = rig_anim.reduce_positions(move, 0.1, breaks)[0]
    assert keys == [0, 9, 10, 14, 15, 19]


def test_a_flip_is_a_switch_and_not_a_turn():
    # 点が x = z の線に並ぶまとまり。x に倍率 1・z に 0 の組と、y の周りに 90 度回して x に 0・z に 1 の組は、同じ形になる。
    # 次のコマで組が替わったら、間の時刻は前の組のまま待つ (直線で補間すると、線が短くなりながら回って見える)
    rotation = np.tile(np.eye(3), (6, 1, 1, 1))
    rotation[3:] = _turn((0, 1, 0), np.pi / 2)
    scale = np.tile([1.0, 1.0, 0.05], (6, 1, 1))
    scale[3:] = [0.05, 1.0, 1.0]
    shape = 5 * np.array([[[1.0, 0, 0], [0, 0, 0], [1.0, 0, 0]]])
    euler = rig_anim.continuous_euler(rotation)
    steps = rig_anim._steps(euler, rotation, scale, shape, 0.25)
    assert steps[:, 0].tolist() == [False, False, False, True, False, False]
    values = rig_anim.to_game_values(euler)[:, 0]
    channel = rig_anim._channel(values, [0, 2, 3, 5], 30, steps[:, 0])
    before, after = rig_anim._channel_value(channel, 2.9 / 30), rig_anim._channel_value(channel, 3.0 / 30)
    assert np.allclose(rig_anim.game_rotation(before), rotation[2, 0], atol=1e-6)
    assert np.allclose(rig_anim.game_rotation(after), rotation[3, 0], atol=1e-6)


def test_pieces_do_not_inherit_the_error_of_their_bones(tmp_path):
    """親のボーンのキーをたくさん落としても、まとまりは正しい位置にいる (親のずれを打ち消す)。"""
    model, poser, skins = _dance(tmp_path)
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], voxels=32)
    posed, scales = rig_mesh.pose_parts(skins, mesh, model)
    motion = rig_anim.Motion(mesh, posed, poser, False, scales)
    placing = rig_mesh.mesh_placing(mesh, 3, motion.extent)
    animation, _stats = rig_anim.build_animation(motion, placing, "animation.x.dance", rotation_tolerance=2.0,
                                                 piece_tolerance=0.01)
    first = len(mesh.bones) - len(mesh.pieces)
    corners = mesh.grid.to_voxel(rig_mesh.rest_corners(mesh))
    on = mesh.owner >= mesh.pieces[0].bone
    rows = mesh.owner[on] - mesh.pieces[0].bone + first
    worst = 0.0
    for frame in range(0, 31, 3):
        game = rig_anim.evaluate(animation, "animation.x.dance", motion, placing, frame / 30)[rows]
        moved = np.einsum("tij,tkj->tki", game[:, :3, :3], corners[on]) + game[:, None, :3, 3]
        true = mesh.grid.to_voxel(rig_mesh.posed_vertices(mesh, posed[frame], scales[frame]))[on]
        worst = max(worst, np.abs(moved - true).max())
    assert worst < 0.1
