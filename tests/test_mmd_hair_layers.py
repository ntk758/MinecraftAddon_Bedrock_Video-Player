"""髪の表と裏の層が 1 つのボクセルに入るときの色 (docs/research/mmd_hair_layers_2026-11.md)。

実在のモデルの髪 (と前髪) は、表 (外を向く明るい面) と裏 (頭の側を向く暗い面) の 2 枚の層で、間は 1 ボクセルより狭い。
ボクセルの色を中の点の平均にすると、正面の面に裏の暗い色が混ざる。ここでは 2 枚の平らな層の小さなモデルで確かめる。

座標: MMD は x 右、y 上、z 奥 (正面は -z)。三角形の表は、頂点の順の外積 (p1 - p0) × (p2 - p0) の向き (PMX と同じ)。
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from image_mode import planes, rig  # noqa: E402

OUTER = (0.95, 0.85, 0.55)   # 表の層 (明るい髪)
INNER = (0.40, 0.25, 0.10)   # 裏の層 (暗い髪)
GAP = 0.03                   # 2 枚の層の間 (MMD の単位)。格子 20 ボクセルで 0.3 ボクセル
FRONT_Z = 0.0                # 表の層の z (裏はその奥 +z)
LEAD = 0.06                  # 格子の端を表の層より手前に置く (層がボクセルの境目に乗らないように)


def sheet(z, facing_front):
    """x -0.5〜0.5、y 0〜2 の平らな板 (三角形 2 つ) の頂点 (6, 3)。facing_front なら表は -z (正面)、偽なら +z。"""
    a, b, c, d = (-0.5, 0, z), (-0.5, 2, z), (0.5, 2, z), (0.5, 0, z)
    tris = [a, b, c, a, c, d] if facing_front else [a, c, b, a, d, c]
    return np.array(tris, np.float64)


def layered_model(layers):
    """layers: [(z, 表が正面か, 色)]。層ごとに 1 つの材質。どの頂点もボーン 0 (頭) だけに付く。"""
    points = [sheet(z, front) for z, front, _colour in layers]
    # 使わない頂点を 1 つ、表の層の手前に置く (rest_grid の格子の原点を、層からずらす)
    lead = np.array([[0.0, 1.0, FRONT_Z - LEAD]])
    positions = np.concatenate(points + [lead]).astype(np.float32)
    faces = np.arange(6 * len(layers)).reshape(-1, 3)
    count = len(positions)
    model = SimpleNamespace(
        positions=positions, faces=faces, uvs=np.zeros((count, 2), np.float32),
        bone_indices=np.zeros((count, 4), np.int64), bone_weights=np.tile([1.0, 0, 0, 0], (count, 1)).astype(np.float32),
        bones=[{"name": "頭", "position": np.zeros(3, np.float32), "parent": -1, "flags": 0, "layer": 0}],
        materials=[{"name": f"m{i}"} for i in range(len(layers))])
    materials = SimpleNamespace(ranges=[(2 * i, 2 * i + 2, None, np.array([*colour, 1.0]))
                                        for i, (_z, _front, colour) in enumerate(layers)])
    return model, materials


def hair():
    """表 (正面を向く明るい層) と、その GAP 奥の裏 (頭の側 = 奥を向く暗い層)。"""
    return layered_model([(FRONT_Z, True, OUTER), (FRONT_Z + GAP, False, INNER)])


def y_faces(quads, side):
    """y の軸の板の画素の色 (K, 3)。side は -1 なら正面を向く面、+1 なら奥を向く面。

    層は y が 1 つのボクセルだけなので、一番手前の板が正面の面、一番奥の板が奥の面。"""
    ys = [q for q in quads if q.axis == 1]
    k = min(q.k for q in ys) if side < 0 else max(q.k for q in ys)
    pixels = [q.image[q.image[..., 3] > 0, :3] for q in ys if q.k == k]
    return np.concatenate(pixels).astype(np.float64)


def expected(colour):
    return np.rint(np.array(colour) * 255)


def build(model, materials, texels=1):
    return rig.build_rig(model, materials, [], voxels=20, texels=texels)


def quads_of(built):
    return [q for bone in built.bones for q in rig.part_quads(built, bone, shade=False)]


# --- 2 枚の層が 1 つのボクセルに入る ---

def test_the_two_layers_share_one_voxel_and_the_mean_mixes_them():
    """前提: 2 枚の層は同じボクセルに入り、ボクセルの色 (全部の点の平均) は 2 色の間になる (rest.rgb は今までどおり)。"""
    model, materials = hair()
    built = build(model, materials)
    assert len(np.unique(built.rest.cells[:, 1])) == 1
    mean = built.rest.rgb.mean(axis=0)
    assert (mean < expected(OUTER) - 20).all() and (mean > expected(INNER) + 20).all()


def test_the_front_face_shows_the_outer_layer():
    """正面の面は、正面を向く表の層の色だけ (奥を向く裏の層は、正面からは見えない)。"""
    model, materials = hair()
    front = y_faces(quads_of(build(model, materials)), -1)
    assert np.abs(front - expected(OUTER)).max() <= 1


def test_the_back_face_shows_the_inner_layer():
    """奥の面 (前髪と額の間の隙間から見える側) は、奥を向く裏の層の色。"""
    model, materials = hair()
    back = y_faces(quads_of(build(model, materials)), 1)
    assert np.abs(back - expected(INNER)).max() <= 1


def test_finer_texels_also_show_the_outer_layer_on_the_front():
    """板の画素を細かくしても (細かい格子でも 2 枚が同じ細かいボクセルに入る)、正面は表の層の色。"""
    model, materials = hair()
    built = build(model, materials, texels=2)
    assert built.fine is not None
    front = y_faces(quads_of(built), -1)
    assert np.abs(front - expected(OUTER)).max() <= 1


def test_a_single_sheet_shows_its_colour_from_both_sides():
    """1 枚だけの板 (両面を描く髪の房など) は、裏から見ても同じ色 (その向きの点が無ければ、全部の点の平均)。"""
    model, materials = layered_model([(FRONT_Z, True, OUTER)])
    for texels in (1, 2):
        quads = quads_of(build(model, materials, texels))
        for side in (-1, 1):
            assert np.abs(y_faces(quads, side) - expected(OUTER)).max() <= 1


def test_a_closed_layer_pair_facing_outward_keeps_the_mean():
    """2 枚とも正面を向く (重ねた模様など) ときは、どちらも正面から見えるので今までどおり平均 (この直しでは変えない)。"""
    model, materials = layered_model([(FRONT_Z, True, OUTER), (FRONT_Z + GAP, True, INNER)])
    built = build(model, materials)
    front = y_faces(quads_of(built), -1)
    assert np.abs(front - np.rint(built.rest.rgb[0])).max() <= 1


# --- 面ごとの色の受け渡し ---

def test_surface_voxels_keep_one_colour_per_face():
    """surface_voxels は、ボクセルの 6 つの面ごとの色 (faces、rig._SIDES の順) を持つ。向く点が無い面は平均の色。"""
    model, materials = hair()
    grid = rig.rest_grid(model, 20)
    rest = rig.surface_voxels(model, materials, grid)
    assert rest.faces.shape == (len(rest.cells), 6, 3)
    front = rig.side_index(1, -1)
    back = rig.side_index(1, 1)
    assert np.abs(rest.faces[:, front] - expected(OUTER)).max() <= 1
    assert np.abs(rest.faces[:, back] - expected(INNER)).max() <= 1
    # 上下の面 (z) を向く点は無いので、平均の色
    for side in (rig.side_index(2, 1), rig.side_index(2, -1)):
        assert np.allclose(rest.faces[:, side], rest.rgb, atol=1e-3)


def test_fill_interior_gives_inner_voxels_their_mean_colour_on_every_face():
    """閉じた箱の中を埋めたボクセルは、受け継いだ色 (平均) をどの面にも持つ (関節の切り口に見える)。"""
    model, _materials = hair()
    grid = rig.rest_grid(model, 20)
    box = np.array([[x, y, z] for x in range(4) for y in range(4) for z in range(4)
                    if min(x, y, z) == 0 or max(x, y, z) == 3])
    faces = np.zeros((len(box), 6, 3))
    faces[:, :, 0] = np.arange(6) * 10   # 面ごとに違う色 (平均の色とも違う)
    rest = rig.RestVoxels(grid, box, np.full((len(box), 3), 200.0), np.zeros(len(box), np.int64),
                          np.full(len(box), -1), np.ones(len(box), bool), faces)
    filled = rig.fill_interior(rest)
    assert len(filled.cells) == 64 and len(filled.faces) == 64
    inner = ~filled.surface
    assert inner.sum() == 8
    assert np.allclose(filled.faces[inner], 200.0)
    assert np.allclose(filled.faces[filled.surface], faces)


def test_frame_quads_take_the_colour_of_the_face_they_show():
    """planes.frame_quads に面ごとの色を渡すと、板の画素はその面の向きの色。"""
    volume = np.zeros((1, 1, 1), np.int64)
    volume[0, 0, 0] = 1
    rgb = np.array([[100.0, 100.0, 100.0]])
    faces = np.zeros((1, 6, 3))
    for axis in range(3):
        for step in (1, -1):
            faces[0, rig.side_index(axis, step)] = (axis * 60 + (step > 0) * 30, 10, 20)
    quads = planes.frame_quads(volume, rgb, shade=False, faces=faces)
    for quad in quads:
        step = 1 if quad.k == 1 else -1
        assert quad.image[0, 0, :3].tolist() == [quad.axis * 60 + (step > 0) * 30, 10, 20]


def test_the_figure_sheet_has_no_mixed_hair_colour():
    """rig_figure の人物のシートにも、混ざった色 (表と裏の間の色) の画素が無い。"""
    model, materials = hair()
    figure = rig.rig_figure(build(model, materials), figure_blocks=1, shade=False)
    pixels = np.asarray(figure["sheets"][0])
    used = pixels[pixels[..., 3] > 0, :3].astype(np.float64)
    near_outer = np.abs(used - expected(OUTER)).max(axis=1) <= 1
    near_inner = np.abs(used - expected(INNER)).max(axis=1) <= 1
    # 上下と左右の縁の面は向く点が無いので平均になる。正面と奥の面 (板の大部分) は表か裏の色
    assert (near_outer | near_inner).mean() > 0.5
    assert near_outer.any() and near_inner.any()
