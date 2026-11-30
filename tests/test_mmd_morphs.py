"""MMD の材質モーフと UV モーフ (mvcodec/mmd.py の読み込みと評価、mvcodec/mmd_render.py の描き)。

モデルはテスト用の箱の人形 (tests/mmd_fixture.py)。材質は m0〜m11 (箱の順)、頂点は箱ごとに 8 個 (番号 = 箱 × 8 + 0〜7)。
テクスチャは人形が持たないので、描きのテストでは読んだ後に model へ足す。
"""
import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mmd_fixture as fixture  # noqa: E402
from mvcodec import mmd, mmd_render  # noqa: E402

LAYOUT = mmd.MATERIAL_MORPH_LAYOUT
BACKGROUND = (0, 0, 0, 0)   # 透明な背景: 人形の画素はアルファで分かる (黒い人形でも背景と区別できる)


def load(tmp_path, extra_morphs, extras=False, extra_uv=0):
    path = tmp_path / "doll.pmx"
    path.write_bytes(fixture.pmx_bytes(extras, extra_morphs, extra_uv))
    return mmd.read_pmx(path)


def effect(model, weights):
    """(乗算 (M, 28), 加算 (M, 28)) の材質 m の行を、名前で引けるようにする。"""
    mul, add = mmd.morph_material_effect(model, weights)
    return mul, add


def field(array, material, name):
    return array[material, LAYOUT[name]]


# --- 既定のバイト列は変えない ---

def test_fixture_default_bytes_are_unchanged():
    """モーフを足す仕組みを入れても、何も渡さない人形は前と同じバイト列 (既存のテストが受け取る物)。"""
    assert hashlib.sha256(fixture.pmx_bytes()).hexdigest() == \
        "3646980c0125ceeaecb7206b544ec1078d307eceb7cd01c8ab414a27ec644db3"
    assert hashlib.sha256(fixture.pmx_bytes(True)).hexdigest() == \
        "c54f01d50fd14a665691bcb1d0b392d98b86f5e91ecdf60ab98d5e2c00525552"


# --- 読み込み ---

def test_reads_material_morph(tmp_path):
    item = dict(material=2, op=fixture.MORPH_ADD, diffuse=(0.1, 0.2, 0.3, 0.4), specular=(0.5, 0.6, 0.7), shininess=8,
                ambient=(0.01, 0.02, 0.03), edge_colour=(1, 0, 0, 1), edge_size=2.5, texture=(0.1, 0.1, 0.1, 0.1),
                sphere=(0.2, 0.2, 0.2, 0.2), toon=(0.3, 0.3, 0.3, 0.3))
    model = load(tmp_path, [fixture.material_morph("色", [item, dict(material=-1)])])
    assert model.tail_error is None
    morph = model.morphs[0]
    assert morph["kind"] == mmd.MORPH_MATERIAL and len(morph["materials"]) == 2
    index, op, values = morph["materials"][0]
    assert (index, op) == (2, fixture.MORPH_ADD) and values.shape == (28,)
    assert np.allclose(values[LAYOUT["diffuse"]], (0.1, 0.2, 0.3, 0.4))
    assert np.allclose(values[LAYOUT["specular"]], (0.5, 0.6, 0.7)) and values[LAYOUT["shininess"]] == 8
    assert np.allclose(values[LAYOUT["ambient"]], (0.01, 0.02, 0.03))
    assert np.allclose(values[LAYOUT["edge_colour"]], (1, 0, 0, 1)) and values[LAYOUT["edge_size"]] == 2.5
    assert np.allclose(values[LAYOUT["texture"]], 0.1) and np.allclose(values[LAYOUT["toon"]], 0.3)
    assert morph["materials"][1][0] == -1 and morph["materials"][1][1] == fixture.MORPH_MULTIPLY


def test_reads_uv_morphs_and_additional_uv_morphs(tmp_path):
    model = load(tmp_path, [fixture.uv_morph("ずれ", [(0, (0.25, -0.5, 0, 0)), (9, (0.1, 0.2, 0.3, 0.4))]),
                            fixture.uv_morph("追加 1", [(3, (1, 2, 3, 4))], kind=4),
                            fixture.uv_morph("追加 4", [(4, (1, 2, 3, 4))], kind=7),
                            fixture.group_morph("まとめ", [(0, 1.0)])], extra_uv=2)
    assert model.tail_error is None
    uv = model.morphs[0]
    assert uv["kind"] == mmd.MORPH_UV and list(uv["vertices"]) == [0, 9]
    assert np.allclose(uv["offsets"], [(0.25, -0.5, 0, 0), (0.1, 0.2, 0.3, 0.4)])
    assert model.morphs[1]["kind"] == 4 and model.morphs[2]["kind"] == 7
    assert list(model.morphs[1]["vertices"]) == [3] and np.allclose(model.morphs[1]["offsets"], [(1, 2, 3, 4)])
    assert model.morphs[3]["members"] == [(0, 1.0)]


def test_drops_morph_elements_that_point_outside_the_model(tmp_path):
    model = load(tmp_path, [fixture.uv_morph("壊れ", [(0, (1, 1, 0, 0)), (99999, (1, 1, 0, 0)), (-1, (1, 1, 0, 0))]),
                            fixture.material_morph("壊れ材質", [dict(material=99), dict(material=-2),
                                                                dict(material=1, diffuse=(float("nan"),) * 4),
                                                                dict(material=1)])])
    assert model.tail_error is None
    assert list(model.morphs[0]["vertices"]) == [0]
    assert [m[0] for m in model.morphs[1]["materials"]] == [1]


def test_impulse_morph_is_skipped_and_the_rest_still_reads(tmp_path):
    model = load(tmp_path, [fixture.impulse_morph("押す", [(0, 1, (0, 1, 0), (0, 0, 0))]),
                            fixture.material_morph("色", [dict(material=0)])], extras=True)
    assert model.tail_error is None
    assert [m["kind"] for m in model.morphs] == [1, 0, 2, mmd.MORPH_IMPULSE, mmd.MORPH_MATERIAL]
    assert len(model.rigid_bodies) == 5 and len(model.joints) == 3


def test_extras_doll_with_extra_morphs_keeps_vertex_and_bone_morphs_working(tmp_path):
    model = load(tmp_path, [fixture.uv_morph("ずれ", [(0, (0.1, 0.1, 0, 0))])], extras=True)
    offsets = mmd.morph_vertex_offsets(model, {"あ": 1.0})
    assert offsets[:, 1].min() == pytest.approx(-fixture.MOUTH_OPEN)
    assert mmd.morph_bone_offsets(model, {"うなずき": 1.0})
    assert not mmd.morph_vertex_offsets(model, {"ずれ": 1.0}).any()   # UV モーフは頂点を動かさない


# --- 材質モーフの評価 (MMD の意味) ---

def test_no_active_material_morph_gives_none(tmp_path):
    model = load(tmp_path, [fixture.material_morph("色", [dict(material=0, diffuse=(0, 0, 0, 1))])])
    assert mmd.morph_material_effect(model, {}) is None
    assert mmd.morph_material_effect(model, {"色": 0.0}) is None
    assert mmd.morph_material_effect(model, {"ない名前": 1.0}) is None
    plain = load(tmp_path, [])
    assert mmd.morph_material_effect(plain, {"色": 1.0}) is None


def test_multiply_is_lerp_from_one_to_the_value(tmp_path):
    model = load(tmp_path, [fixture.material_morph("暗く", [dict(material=3, diffuse=(0.0, 0.5, 1.0, 0.0))])])
    mul, add = effect(model, {"暗く": 0.25})
    assert np.allclose(field(mul, 3, "diffuse"), (0.75, 0.875, 1.0, 0.75))
    assert np.allclose(field(mul, 2, "diffuse"), 1.0)         # ほかの材質は変わらない
    assert np.allclose(add, 0.0)
    mul, _ = effect(model, {"暗く": 1.0})
    assert np.allclose(field(mul, 3, "diffuse"), (0.0, 0.5, 1.0, 0.0))


def test_add_is_value_times_weight(tmp_path):
    model = load(tmp_path, [fixture.material_morph("足す", [dict(material=1, op=fixture.MORPH_ADD, ambient=(0.4, 0.2, 0.0),
                                                              edge_size=2.0, shininess=10)])])
    mul, add = effect(model, {"足す": 0.5})
    assert np.allclose(field(add, 1, "ambient"), (0.2, 0.1, 0.0))
    assert field(add, 1, "edge_size") == pytest.approx(1.0) and field(add, 1, "shininess") == pytest.approx(5.0)
    assert np.allclose(mul, 1.0)


def test_minus_one_means_all_materials(tmp_path):
    model = load(tmp_path, [fixture.material_morph("全部", [dict(material=-1, diffuse=(1, 1, 1, 0.0))])])
    mul, _ = effect(model, {"全部": 1.0})
    assert len(mul) == len(model.materials)
    assert np.allclose(mul[:, LAYOUT["diffuse"]][:, 3], 0.0)


def test_several_morphs_combine_multiplies_multiply_and_adds_add(tmp_path):
    model = load(tmp_path, [
        fixture.material_morph("乗算 1", [dict(material=0, diffuse=(0.5, 0.5, 0.5, 1))]),
        fixture.material_morph("乗算 2", [dict(material=-1, diffuse=(0.0, 1.0, 1.0, 1))]),
        fixture.material_morph("加算 1", [dict(material=0, op=fixture.MORPH_ADD, diffuse=(0.1, 0.0, 0.0, 0))]),
        fixture.material_morph("加算 2", [dict(material=0, op=fixture.MORPH_ADD, diffuse=(0.2, 0.0, 0.0, 0))])])
    mul, add = effect(model, {"乗算 1": 1.0, "乗算 2": 0.5, "加算 1": 1.0, "加算 2": 0.5})
    # 乗算は重ねて掛ける: (1 → 0.5) × (1 → 0.0 を半分 = 0.5)。加算は足す
    assert np.allclose(field(mul, 0, "diffuse"), (0.5 * 0.5, 0.5 * 1.0, 0.5 * 1.0, 1.0))
    assert np.allclose(field(mul, 5, "diffuse"), (0.5, 1.0, 1.0, 1.0))
    assert np.allclose(field(add, 0, "diffuse"), (0.2, 0, 0, 0))
    # 順番に関係しない
    mul2, add2 = effect(model, dict(reversed(list({"乗算 1": 1.0, "乗算 2": 0.5, "加算 1": 1.0, "加算 2": 0.5}.items()))))
    assert np.allclose(mul, mul2) and np.allclose(add, add2)


def test_group_morph_passes_weight_to_material_morphs(tmp_path):
    model = load(tmp_path, [
        fixture.material_morph("暗く", [dict(material=0, diffuse=(0.0, 0.0, 0.0, 1))]),
        fixture.group_morph("半分暗く", [(0, 0.5)]),
        fixture.group_morph("入れ子", [(1, 1.0)])])
    mul, _ = effect(model, {"半分暗く": 1.0})
    assert np.allclose(field(mul, 0, "diffuse")[:3], 0.5)        # 1.0 × 0.5 の重み
    mul, _ = effect(model, {"入れ子": 0.5})
    assert np.allclose(field(mul, 0, "diffuse")[:3], 0.75)       # 0.5 × 1.0 × 0.5 = 0.25 の重み
    mul, _ = effect(model, {"半分暗く": 1.0, "暗く": 0.5})        # 同じモーフに届く重みは足す: 0.5 + 0.5 = 1.0
    assert np.allclose(field(mul, 0, "diffuse")[:3], 0.0)


def test_group_with_vertex_bone_material_and_uv_members_drives_all(tmp_path):
    # extras の人形のモーフは あ(0)・にやり(1)・うなずき(2) の後ろに 暗く(3)・ずれ(4)・全部(5)
    model = load(tmp_path, [
        fixture.material_morph("暗く", [dict(material=0, diffuse=(0.0, 0.0, 0.0, 1))]),
        fixture.uv_morph("ずれ", [(0, (0.5, 0, 0, 0))]),
        fixture.group_morph("全部", [(0, 1.0), (2, 1.0), (3, 1.0), (4, 0.5)])], extras=True)
    weights = {"全部": 1.0}
    assert mmd.morph_vertex_offsets(model, weights)[:, 1].min() == pytest.approx(-fixture.MOUTH_OPEN)
    assert mmd.morph_bone_offsets(model, weights)
    assert np.allclose(field(mmd.morph_material_effect(model, weights)[0], 0, "diffuse")[:3], 0.0)
    assert mmd.morph_uv_offsets(model, weights)[0, 0] == pytest.approx(0.25)


# --- UV モーフの評価 ---

def test_uv_morph_offsets_scale_with_weight_and_sum(tmp_path):
    model = load(tmp_path, [fixture.uv_morph("右", [(0, (0.2, 0.0, 0, 0)), (1, (0.2, 0.1, 0, 0))]),
                            fixture.uv_morph("下", [(1, (0.0, 0.3, 0, 0))])])
    offsets = mmd.morph_uv_offsets(model, {"右": 0.5, "下": 1.0})
    assert offsets.shape == (len(model.positions), 4)
    assert np.allclose(offsets[0], (0.1, 0.0, 0, 0)) and np.allclose(offsets[1], (0.1, 0.35, 0, 0))
    assert not offsets[2:].any()
    assert not mmd.morph_uv_offsets(model, {}).any()


def test_additional_uv_morphs_are_separate_from_uv(tmp_path):
    model = load(tmp_path, [fixture.uv_morph("追加 1", [(0, (1, 1, 1, 1))], kind=4),
                            fixture.uv_morph("追加 2", [(0, (2, 2, 2, 2))], kind=5)], extra_uv=2)
    assert not mmd.morph_uv_offsets(model, {"追加 1": 1.0, "追加 2": 1.0}).any()
    assert np.allclose(mmd.morph_uv_offsets(model, {"追加 1": 0.5, "追加 2": 1.0}, mmd.MORPH_UV + 1)[0], 0.5)
    assert np.allclose(mmd.morph_uv_offsets(model, {"追加 1": 1.0, "追加 2": 0.5}, mmd.MORPH_UV + 2)[0], 1.0)


def test_group_morph_passes_weight_to_uv_morphs(tmp_path):
    model = load(tmp_path, [fixture.uv_morph("右", [(0, (0.4, 0, 0, 0))]), fixture.group_morph("半分", [(0, 0.5)])])
    assert np.allclose(mmd.morph_uv_offsets(model, {"半分": 1.0})[0], (0.2, 0, 0, 0))


# --- 描き ---

def textured(tmp_path, extra_morphs, **extra):
    """全部の材質に、左半分が赤・右半分が青のテクスチャを付けた人形 (UV は全部 (0.5, 0.5) = 赤と青の境目)。"""
    model = load(tmp_path, extra_morphs, **extra)
    image = np.zeros((8, 8, 4), np.uint8)
    image[:, :4] = (255, 0, 0, 255)
    image[:, 4:] = (0, 0, 255, 255)
    Image.fromarray(image, "RGBA").save(tmp_path / "split.png")
    model.textures = ["split.png"]
    for material in model.materials:
        material["texture"] = 0
        material["diffuse"] = np.ones(4, np.float32)
        material["ambient"] = np.zeros(3, np.float32)
    return model, mmd_render.Scene(model, tmp_path)


def draw(scene, weights=None, size=(160, 120), **options):
    skin = mmd.Poser(scene.model).pose({}, 0)
    v, n = scene.posed(skin, weights)
    settings = mmd_render.RenderSettings(size[0], size[1], background=BACKGROUND, **options)
    camera = mmd_render.framing_camera(v, size[0] / size[1])
    return mmd_render.render([(scene, v, n)], camera, settings)


def body(image):
    return image[..., 3] > 0


def mean_rgb(image):
    """人形の中 (縁のぼかしを除く、アルファが 255 の画素) の色の平均。"""
    core = image[..., 3] == 255
    return image[core][:, :3].astype(float).mean(axis=0) if core.any() else np.zeros(3)


def test_uv_morph_moves_the_texture_in_the_render(tmp_path):
    """UV を右へずらすと青い側、左へずらすと赤い側を引く。重みを 0 に戻せば元に戻る (毎コマ作り直す)。"""
    model, scene = textured(tmp_path, [fixture.uv_morph("右", [(v, (0.25, 0, 0, 0)) for v in range(96)]),
                                       fixture.uv_morph("左", [(v, (-0.25, 0, 0, 0)) for v in range(96)])])
    right = mean_rgb(draw(scene, {"右": 1.0}))
    left = mean_rgb(draw(scene, {"左": 1.0}))
    assert right[2] > 3 * right[0] and left[0] > 3 * left[2]
    again = draw(scene, {"右": 0.0})
    assert np.array_equal(again, draw(scene, {}))
    assert scene.uvs is model.uvs or np.array_equal(scene.uvs, model.uvs)


def test_uv_morph_moves_the_texture_alpha_too(tmp_path):
    """透けるかの判定 (_fragment_alpha) も、ずらした UV で引く: 左が透明・右が不透明のテクスチャ。"""
    model, scene = textured(tmp_path, [fixture.uv_morph("右", [(v, (0.25, 0, 0, 0)) for v in range(96)]),
                                       fixture.uv_morph("左", [(v, (-0.25, 0, 0, 0)) for v in range(96)])])
    image = np.zeros((8, 8, 4), np.uint8)
    image[:, 4:] = (0, 0, 255, 255)
    Image.fromarray(image, "RGBA").save(tmp_path / "split.png")
    scene = mmd_render.Scene(model, tmp_path)
    assert body(draw(scene, {"右": 1.0})).sum() > 500
    assert body(draw(scene, {"左": 1.0})).sum() == 0


def test_material_morph_diffuse_multiply_darkens(tmp_path):
    _, scene = textured(tmp_path, [fixture.material_morph("暗く", [dict(material=-1, diffuse=(0, 0, 0, 1))])])
    plain = mean_rgb(draw(scene, {}))
    half = mean_rgb(draw(scene, {"暗く": 0.5}))
    black = mean_rgb(draw(scene, {"暗く": 1.0}))
    assert plain.sum() > 0 and black.sum() == 0
    assert half.sum() < plain.sum() * 0.8 and half.sum() > 0
    assert np.allclose(mean_rgb(draw(scene, {})), plain)           # 0 に戻れば元の色


def test_material_morph_diffuse_add_and_ambient(tmp_path):
    model, scene = textured(tmp_path, [
        fixture.material_morph("緑", [dict(material=-1, op=fixture.MORPH_ADD, diffuse=(0, 1, 0, 0))]),
        fixture.material_morph("環境", [dict(material=-1, op=fixture.MORPH_ADD, ambient=(0, 0.5, 0))])])
    for m in model.materials:
        m["diffuse"][:3] = 0.0   # 黒い材質に足す (テクスチャは付けない。緑はテクスチャの赤・青に消されるので)
        m["texture"] = -1
    scene = mmd_render.Scene(model, tmp_path)
    assert mean_rgb(draw(scene, {})).sum() == 0
    green = mean_rgb(draw(scene, {"緑": 1.0}))
    assert green[1] > 20 and green[0] == 0 and green[2] == 0
    ambient = mean_rgb(draw(scene, {"環境": 1.0}))
    assert ambient[1] > 10 and ambient[0] == 0 and ambient[2] == 0


def test_material_morph_alpha_hides_a_material_only(tmp_path):
    """材質 2 (m2 = 頭の箱) だけアルファを 0 にすると、頭の画素だけ背景になる。前の絵と比べて、減るのは頭の所だけ。"""
    _, scene = textured(tmp_path, [fixture.material_morph("消す", [dict(material=2, diffuse=(1, 1, 1, 0.0))]),
                                   fixture.material_morph("全部消す", [dict(material=-1, diffuse=(1, 1, 1, 0.0))])])
    plain = draw(scene, {})
    gone = draw(scene, {"消す": 1.0})
    assert body(plain).sum() > body(gone).sum() > 0
    changed = np.any(plain != gone, axis=-1)
    ys = np.nonzero(changed)[0]
    assert ys.max() < 120 * 0.5   # 頭の箱は人形の上のほう
    assert body(draw(scene, {"全部消す": 1.0})).sum() == 0
    half = draw(scene, {"消す": 0.5})                              # 半分は半透明で、前と後ろの間の色
    assert np.any(half != plain) and np.any(half != gone)


def test_material_morph_specular_and_shininess(tmp_path):
    """鏡面は、色 (specular) と鋭さ (shininess) の両方で決まる。材質は真っ黒、テクスチャなし (光った分だけが色になる)。"""
    model, scene = textured(tmp_path, [
        fixture.material_morph("光", [dict(material=-1, op=fixture.MORPH_ADD, specular=(1, 1, 1))]),
        fixture.material_morph("ツヤ", [dict(material=-1, op=fixture.MORPH_ADD, shininess=-99)])])
    for m in model.materials:
        m["texture"] = -1
        m["diffuse"][:3] = 0.0
    for m in model.materials:
        m["specular"] = np.zeros(3, np.float32)
        m["shininess"] = 1.0
    plain = mmd_render.Scene(model, tmp_path)
    assert mean_rgb(draw(plain, {})).sum() == 0                  # 鏡面の色 0 なので黒のまま
    assert mean_rgb(draw(plain, {"光": 1.0})).sum() > 100         # 鏡面の色を足すと光る
    for m in model.materials:
        m["specular"] = np.ones(3, np.float32)
        m["shininess"] = 100.0
    sharp = mmd_render.Scene(model, tmp_path)
    assert mean_rgb(draw(sharp, {})).sum() < 1                    # 鋭すぎて光らない
    assert mean_rgb(draw(sharp, {"ツヤ": 1.0})).sum() > 100       # 鋭さを 1 に下げると広く光る


def test_material_morph_edge_colour_and_size(tmp_path):
    model, scene = textured(tmp_path, [
        fixture.material_morph("輪郭", [dict(material=-1, op=fixture.MORPH_ADD, edge_colour=(1, 0, 0, 0), edge_size=6.0)])])
    for m in model.materials:
        m["flags"] = mmd_render.FLAG_EDGE
        m["edge_size"] = 1.0
        m["edge_colour"] = np.array([0.0, 0.0, 0.0, 1.0], np.float32)
    scene = mmd_render.Scene(model, tmp_path)
    plain = draw(scene, {}, size=(320, 240))
    thick = draw(scene, {"輪郭": 1.0}, size=(320, 240))
    # 太さ 1 → 7: 輪郭の分、絵に出る画素が増える。色は黒に赤を足す
    assert body(thick).sum() > body(plain).sum()
    red_edge = thick[..., 0].astype(int) - thick[..., 2].astype(int)
    assert (red_edge > 100).sum() > 50
    assert (plain[..., 0].astype(int) - plain[..., 2].astype(int) > 100).sum() == 0


def test_material_morph_edge_alpha_zero_removes_the_outline(tmp_path):
    model, scene = textured(tmp_path, [fixture.material_morph("輪郭なし", [dict(material=-1, edge_colour=(1, 1, 1, 0.0))])])
    for m in model.materials:
        m["flags"] = mmd_render.FLAG_EDGE
        m["edge_size"] = 2.0
        m["edge_colour"] = np.array([0.0, 0.0, 0.0, 1.0], np.float32)
    scene = mmd_render.Scene(model, tmp_path)
    assert body(draw(scene, {"輪郭なし": 1.0}, size=(320, 240))).sum() < body(draw(scene, {}, size=(320, 240))).sum()


def test_texture_tint_multiplies_and_adds_to_the_texel(tmp_path):
    _, scene = textured(tmp_path, [
        fixture.material_morph("テクスチャ黒", [dict(material=-1, texture=(0, 0, 0, 1))]),
        fixture.material_morph("テクスチャ緑", [dict(material=-1, op=fixture.MORPH_ADD, texture=(0, 1, 0, 0))])])
    plain = mean_rgb(draw(scene, {}))
    assert mean_rgb(draw(scene, {"テクスチャ黒": 1.0})).sum() == 0
    green = mean_rgb(draw(scene, {"テクスチャ緑": 1.0}))
    assert green[1] > plain[1] + 20


def test_texture_tint_alpha_fades_the_material(tmp_path):
    _, scene = textured(tmp_path, [fixture.material_morph("テクスチャ透明", [dict(material=-1, texture=(1, 1, 1, 0.0))])])
    assert body(draw(scene, {})).sum() > 500
    assert body(draw(scene, {"テクスチャ透明": 1.0})).sum() == 0


def test_toon_tint_multiplies_the_toon_colour(tmp_path):
    _, scene = textured(tmp_path, [fixture.material_morph("トゥーン黒", [dict(material=-1, toon=(0, 0, 0, 1))])])
    assert mean_rgb(draw(scene, {})).sum() > 0
    assert mean_rgb(draw(scene, {"トゥーン黒": 1.0})).sum() == 0


def test_sphere_tint_scales_the_sphere_map(tmp_path):
    model, scene = textured(tmp_path, [
        fixture.material_morph("スフィア消し", [dict(material=-1, sphere=(0, 0, 0, 1))]),
        fixture.material_morph("テクスチャ黒", [dict(material=-1, texture=(0, 0, 0, 1))])])
    Image.fromarray(np.full((4, 4, 4), 255, np.uint8), "RGBA").save(tmp_path / "white.png")
    model.textures = ["split.png", "white.png"]
    for m in model.materials:
        m["sphere"], m["sphere_mode"] = 1, mmd_render.SPHERE_ADD   # 白を足すスフィア
    scene = mmd_render.Scene(model, tmp_path)
    # テクスチャを黒にしても、スフィア (白を足す) で明るくなる。スフィアの色を 0 倍にすると黒のまま
    both = mean_rgb(draw(scene, {"テクスチャ黒": 1.0}))
    assert both.min() > 100
    none = mean_rgb(draw(scene, {"テクスチャ黒": 1.0, "スフィア消し": 1.0}))
    assert none.sum() == 0


def test_posed_without_weights_returns_to_the_plain_look(tmp_path):
    """重みの無い posed (形の測り・止めた物の描き) は、前のコマの材質モーフを引きずらない。"""
    _, scene = textured(tmp_path, [fixture.material_morph("暗く", [dict(material=-1, diffuse=(0, 0, 0, 1))])])
    plain = draw(scene)
    assert mean_rgb(draw(scene, {"暗く": 1.0})).sum() == 0
    assert np.array_equal(draw(scene), plain)


def test_model_without_material_or_uv_morphs_keeps_scene_arrays_untouched(tmp_path):
    """材質・UV モーフの無いモデルは、Scene の配列を毎コマ作り直さない (既存のテストが diffuse を直接書き換えるため)。"""
    model = load(tmp_path, [])
    scene = mmd_render.Scene(model, tmp_path)
    scene.diffuse[:, 3] = 0.5
    scene.posed(mmd.Poser(model).pose({}, 0), {"あ": 1.0})
    assert np.allclose(scene.diffuse[:, 3], 0.5)
    assert scene.uvs is model.uvs
