"""MMD の見た目の比べ方 (mvcodec/image_metrics.py と scripts/compare_mmd_quality.py) のテスト。

画像は全部、その場で作った人工の絵 (四角・グラデーション)。実在のモデルは使わない。
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mvcodec import image_metrics as im  # noqa: E402


def gradient(h=48, w=64):
    """横に明るくなる絵 (RGB uint8)。"""
    row = np.linspace(20, 230, w)
    return np.repeat(np.stack([row, row * 0.8, row * 0.6], axis=-1)[None], h, axis=0).astype(np.uint8)


def square(h=64, w=64, y=20, x=20, size=24):
    mask = np.zeros((h, w), bool)
    mask[y:y + size, x:x + size] = True
    return mask


# --- PSNR ---

def test_psnr_identical_is_infinite_and_known_difference_matches_the_formula():
    a = gradient()
    assert im.psnr(a, a) == math.inf
    b = np.clip(a.astype(int) + 10, 0, 255).astype(np.uint8)
    b[a > 245] = 255
    uniform = np.full((8, 8, 3), 100, np.uint8)
    shifted = np.full((8, 8, 3), 110, np.uint8)
    assert im.psnr(uniform, shifted) == pytest.approx(20 * math.log10(255 / 10), abs=1e-9)


def test_psnr_mask_only_counts_the_masked_pixels():
    a = np.full((10, 10, 3), 100, np.uint8)
    b = a.copy()
    b[:5] = 140
    top = np.zeros((10, 10), bool)
    top[:5] = True
    assert im.psnr(a, b, mask=~top) == math.inf
    assert im.psnr(a, b, mask=top) == pytest.approx(20 * math.log10(255 / 40), abs=1e-9)
    assert im.psnr(a, b, mask=np.zeros((10, 10), bool)) is None


# --- SSIM ---

def test_ssim_is_one_for_identical_and_drops_for_noise_and_for_a_brightness_shift():
    a = gradient(64, 64)
    assert im.ssim(a, a) == pytest.approx(1.0, abs=1e-9)
    rng = np.random.default_rng(1)
    noisy = np.clip(a.astype(int) + rng.integers(-40, 40, a.shape), 0, 255).astype(np.uint8)
    assert im.ssim(a, noisy) < 0.9
    darker = (a * 0.6).astype(np.uint8)
    assert 0.3 < im.ssim(a, darker) < 0.99
    assert im.ssim(a, noisy) == pytest.approx(im.ssim(noisy, a), abs=1e-9)


def test_ssim_works_on_images_smaller_than_the_window():
    a = gradient(5, 7)
    assert im.ssim(a, a) == pytest.approx(1.0, abs=1e-9)
    assert -1.0 <= im.ssim(a, 255 - a) <= 1.0


def test_ssim_of_a_flat_image_against_a_different_flat_image_is_low_but_defined():
    a = np.full((32, 32, 3), 50, np.uint8)
    b = np.full((32, 32, 3), 200, np.uint8)
    value = im.ssim(a, b)
    assert 0.0 <= value < 0.5


# --- 輪郭 (edge F-score) ---

def test_gradient_edges_find_the_step():
    gray = np.zeros((16, 16))
    gray[:, 8:] = 1.0
    edges = im.gradient_edges(gray, threshold=0.2)
    assert edges[:, 7:9].any(axis=0).all() and not edges[:, :5].any() and not edges[:, 11:].any()


def test_edge_fscore_identical_shifted_within_tolerance_and_far_apart():
    a = np.zeros((40, 40), bool)
    a[:, 20] = True
    assert im.edge_fscore(a, a, tolerance=2) == pytest.approx(1.0)
    b = np.zeros_like(a)
    b[:, 22] = True
    assert im.edge_fscore(a, b, tolerance=2) == pytest.approx(1.0)
    c = np.zeros_like(a)
    c[:, 30] = True
    assert im.edge_fscore(a, c, tolerance=2) == pytest.approx(0.0)


def test_edge_fscore_counts_missing_and_extra_edges():
    a = np.zeros((40, 40), bool)
    a[:, 10] = True
    a[:, 30] = True
    half = np.zeros_like(a)
    half[:, 10] = True            # 片方の線しか無い: 適合率 1、再現率 0.5
    assert im.edge_fscore(a, half, tolerance=1) == pytest.approx(2 * 1 * 0.5 / 1.5)
    both_empty = np.zeros_like(a)
    assert im.edge_fscore(both_empty, both_empty, tolerance=1) == 1.0
    assert im.edge_fscore(a, both_empty, tolerance=1) == 0.0


# --- シルエット ---

def test_silhouette_iou_and_coverage():
    a = square(y=10, x=10, size=20)
    b = square(y=10, x=20, size=20)            # 横に 10 ずれる: 重なり 10×20
    assert im.silhouette_iou(a, a) == 1.0
    assert im.silhouette_iou(a, b) == pytest.approx(200 / 600)
    assert im.silhouette_iou(np.zeros((4, 4), bool), np.zeros((4, 4), bool)) == 1.0
    assert im.silhouette_iou(a, np.zeros_like(a)) == 0.0
    # coverage = 基準のうち、比べる絵が覆っている割合。extra = 比べる絵のうち、基準に無い割合
    assert im.coverage(b, a) == pytest.approx(0.5)
    assert im.extra(b, a) == pytest.approx(0.5)
    assert im.coverage(a, np.zeros_like(a)) == 1.0


def test_label_components_uses_eight_connectivity_and_counts_areas():
    mask = np.zeros((10, 10), bool)
    mask[1, 1] = mask[2, 2] = True        # 斜め: 8 近傍ではつながる
    mask[6:9, 6:9] = True
    labels, count = im.label_components(mask)
    assert count == 2
    assert labels[1, 1] == labels[2, 2] != 0
    assert sorted(np.bincount(labels.ravel())[1:].tolist()) == [2, 9]
    _, none = im.label_components(np.zeros((3, 3), bool))
    assert none == 0


def test_lost_components_lists_the_parts_of_the_reference_the_variant_does_not_cover():
    ref = np.zeros((60, 100), bool)
    ref[5:25, 5:25] = True          # 体 (400)
    ref[30:34, 40:44] = True        # 小さい部品 (16): 指
    ref[50, 90] = True              # 1 画素: min_area より小さいので数えない
    var = ref.copy()
    var[30:34, 40:44] = False       # 指が無い
    lost = im.lost_components(ref, var, min_area=9, min_overlap=0.5)
    assert len(lost) == 1
    assert lost[0]["area"] == 16 and lost[0]["covered"] == 0.0
    assert lost[0]["centroid"] == pytest.approx([31.5, 41.5])
    assert im.lost_components(ref, ref, min_area=9) == []
    partly = ref.copy()
    partly[30:32, 40:44] = False    # 半分 (8/16 = 0.5) は覆っている: 0.5 以上なら「ある」
    assert im.lost_components(ref, partly, min_area=9, min_overlap=0.5) == []


# --- 壊れた絵 ---

def test_validity_flags_blank_transparent_uniform_and_non_finite_images():
    good = np.dstack([gradient(32, 32), np.full((32, 32), 255, np.uint8)])
    assert im.validity(good)["ok"] is True
    clear = good.copy()
    clear[..., 3] = 0
    report = im.validity(clear)
    assert report["ok"] is False and "all_transparent" in report["problems"]
    flat = np.dstack([np.full((32, 32, 3), 77, np.uint8), np.full((32, 32), 255, np.uint8)])
    assert "uniform" in im.validity(flat)["problems"]
    nan = good.astype(np.float32)
    nan[3, 3, 1] = np.nan
    assert "non_finite" in im.validity(nan)["problems"]
    assert "shape" in im.validity(good, expected_shape=(31, 32, 4))["problems"]


def test_validity_uniform_is_judged_inside_the_mask_only():
    img = np.dstack([np.full((20, 20, 3), 50, np.uint8), np.full((20, 20), 255, np.uint8)])
    img[5:10, 5:10, :3] = 200
    only_background = np.zeros((20, 20), bool)
    only_background[12:, 12:] = True
    assert "uniform" in im.validity(img, mask=only_background)["problems"]
    assert "uniform" not in im.validity(img)["problems"]


# --- 色のにじみ ---

def red_blue_scene():
    ref = np.zeros((40, 40, 3), np.uint8)
    ref[...] = (200, 40, 40)
    region = np.ones((40, 40), bool)
    return ref, region


def test_colour_bleeding_is_zero_for_the_same_colours_and_for_a_darker_shade():
    ref, region = red_blue_scene()
    covered = np.ones((40, 40), bool)
    assert im.colour_bleeding(ref, covered, ref, region)["fraction"] == 0.0
    darker = (ref * 0.7).astype(np.uint8)       # 陰・面の明るさ違い (同じ色合い)
    assert im.colour_bleeding(darker, covered, ref, region)["fraction"] == 0.0


def test_colour_bleeding_counts_a_foreign_colour_inside_the_region():
    ref, region = red_blue_scene()
    var = ref.copy()
    var[:10, :20] = (40, 60, 210)               # 青: 領域の 1/8
    covered = np.ones((40, 40), bool)
    result = im.colour_bleeding(var, covered, ref, region)
    assert result["fraction"] == pytest.approx(200 / 1600, abs=1e-9)
    assert result["pixels"] == 200 and result["counted"] == 1600
    # 比べる絵が覆っていない所 (穴) は数えない (穴は「形の欠け」の確かめの仕事)
    covered[:10, :20] = False
    assert im.colour_bleeding(var, covered, ref, region)["fraction"] == 0.0


def test_colour_bleeding_accepts_every_colour_the_reference_region_has():
    ref = np.zeros((40, 40, 3), np.uint8)
    ref[:, :20] = (200, 40, 40)
    ref[:, 20:] = (40, 60, 210)                 # 基準の領域が赤と青の 2 色: どちらも「その領域の色」
    region = np.ones((40, 40), bool)
    var = ref.copy()
    var[:, 10:30] = ref[:, 10:30][:, ::-1]      # 入れ替わっても 2 色のうち: にじみではない
    assert im.colour_bleeding(var, np.ones((40, 40), bool), ref, region)["fraction"] == 0.0


def test_colour_bleeding_sees_a_close_but_different_colour_and_a_wrong_brightness():
    ref, region = red_blue_scene()
    covered = np.ones((40, 40), bool)
    orange = ref.copy()
    orange[:10, :20] = (200, 100, 40)           # 赤から橙へ: 色合いが違う
    assert im.colour_bleeding(orange, covered, ref, region)["fraction"] == pytest.approx(200 / 1600)
    brighter = ref.copy()
    brighter[:10, :20] = (255, 51, 51)          # 同じ色合いで少し明るい (明るさの範囲の中): にじみではない
    assert im.colour_bleeding(brighter, covered, ref, region)["fraction"] == 0.0
    black_in_white = np.full((40, 40, 3), 235, np.uint8)
    speckled = black_in_white.copy()
    speckled[:8, :10] = (15, 15, 15)            # 白い領域に黒: 色合いは同じ (無彩色) だが、明るさが範囲の外
    assert im.colour_bleeding(speckled, covered, black_in_white, region)["fraction"] == pytest.approx(80 / 1600)


def test_colour_bleeding_with_an_empty_region_is_none():
    ref, _ = red_blue_scene()
    assert im.colour_bleeding(ref, np.ones((40, 40), bool), ref, np.zeros((40, 40), bool))["fraction"] is None


# --- ちらつき ---

def moving_bar(count=9, glitch=None, jump=3):
    frames = []
    for i in range(count):
        frame = np.zeros((20, 60), np.float32)
        x = 5 + i * jump
        if glitch is not None and i == glitch:
            x += 12
        frame[:, x:x + 6] = 1.0
        frames.append(frame)
    return frames


def test_flicker_finds_the_frame_that_jumps():
    smooth = im.flicker(moving_bar())
    assert smooth["outliers"] == []
    glitch = im.flicker(moving_bar(glitch=4))
    assert glitch["outliers"]
    assert set(glitch["outliers"]) <= {3, 4}      # 4 に入る差と 4 から出る差
    assert glitch["max_over_median"] > smooth["max_over_median"]


def test_flicker_relative_to_a_baseline_sequence():
    baseline = im.flicker(moving_bar())
    same = im.flicker(moving_bar(), baseline=baseline["diffs"])
    assert same["relative_max_over_median"] == pytest.approx(1.0)
    glitch = im.flicker(moving_bar(glitch=4), baseline=baseline["diffs"])
    assert glitch["relative_max_over_median"] > 1.5 and glitch["outliers"]


def test_flicker_with_a_still_sequence_and_with_too_few_frames():
    still = im.flicker([np.ones((8, 8), np.float32)] * 5)
    assert still["outliers"] == [] and still["mean"] == 0.0
    assert im.flicker([np.ones((8, 8), np.float32)])["diffs"] == []


# --- 形のずらし ---

def test_dilate_and_erode_are_inverse_for_a_square():
    mask = square(size=10)
    grown = im.dilate(mask, 2)
    assert grown.sum() == 14 * 14
    assert im.erode(grown, 2).sum() == 100
    assert im.erode(mask, 5).sum() == 0
    assert im.dilate(mask, 0).sum() == 100


def test_luma_matches_bt601():
    rgb = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255]]], np.uint8)
    assert im.luma(rgb)[0] == pytest.approx([0.299 * 255, 0.587 * 255, 0.114 * 255])


# ======================================================================
# scripts/compare_mmd_quality.py
# ======================================================================

import compare_mmd_quality as cmp  # noqa: E402
import mmd_fixture as fixture  # noqa: E402
from mvcodec import mmd, mmd_render  # noqa: E402

MOVE = [("センター", 0, (0, 0, 0), (0, 0, 0, 1)), ("センター", 60, (2, 0, 0), (0, 0, 0, 1)),
        ("頭", 0, (0, 0, 0), (0, 0, 0, 1)), ("頭", 60, (0, 0, 0), (0, 0, 0, 1))]


def front_camera(distance=10.0):
    return mmd_render.Camera(np.array([0.0, 0.0, -distance]), np.array([0.0, 0.0, 0.0]))


def test_splat_one_voxel_is_a_centred_square_of_the_projected_size():
    camera = front_camera(10.0)
    image = cmp.splat_voxels(np.zeros((1, 3)), np.array([[200.0, 100.0, 50.0]]), 1.0, camera, 100, 100)
    assert image.shape == (100, 100, 4)
    mask = image[..., 3] > 0
    focal = 50 / math.tan(math.radians(15))
    expected = focal / 10                       # 1 辺の画素数
    ys, xs = np.nonzero(mask)
    assert abs((xs.max() - xs.min() + 1) - expected) <= 2 and abs((ys.max() - ys.min() + 1) - expected) <= 2
    assert abs(xs.mean() - 49.5) <= 1 and abs(ys.mean() - 49.5) <= 1
    # 正面 (z 向き) の面の明るさ 0.8
    assert tuple(image[50, 50, :3]) == (160, 80, 40)


def test_splat_nearer_voxel_hides_the_farther_one_and_empty_input_is_transparent():
    camera = front_camera(10.0)
    points = np.array([[0.0, 0.0, 3.0], [0.0, 0.0, 0.0]])       # 奥 (青)・手前 (赤)
    rgb = np.array([[0.0, 0.0, 255.0], [255.0, 0.0, 0.0]])
    image = cmp.splat_voxels(points, rgb, 1.0, camera, 100, 100)
    assert image[50, 50, 0] > 100 and image[50, 50, 2] == 0
    empty = cmp.splat_voxels(np.zeros((0, 3)), np.zeros((0, 3)), 1.0, camera, 20, 20)
    assert empty.shape == (20, 20, 4) and empty.max() == 0
    behind = cmp.splat_voxels(np.array([[0.0, 0.0, -20.0]]), np.array([[255.0, 255.0, 255.0]]), 1.0, camera, 20, 20)
    assert behind.max() == 0                                     # カメラの後ろは描かない


def test_splat_shades_the_face_that_looks_at_the_camera():
    from_above = mmd_render.Camera(np.array([0.0, 10.0, 0.0]), np.array([0.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0]))
    top = cmp.splat_voxels(np.zeros((1, 3)), np.array([[100.0, 100.0, 100.0]]), 1.0, from_above, 40, 40)
    assert top[20, 20, 0] == 100                                 # 上の面 1.0
    from_below = mmd_render.Camera(np.array([0.0, -10.0, 0.0]), np.array([0.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0]))
    bottom = cmp.splat_voxels(np.zeros((1, 3)), np.array([[100.0, 100.0, 100.0]]), 1.0, from_below, 40, 40)
    assert bottom[20, 20, 0] == 50                               # 下の面 0.5
    from_side = mmd_render.Camera(np.array([10.0, 0.0, 0.0]), np.array([0.0, 0.0, 0.0]))
    side = cmp.splat_voxels(np.zeros((1, 3)), np.array([[100.0, 100.0, 100.0]]), 1.0, from_side, 40, 40)
    assert side[20, 20, 0] == 60                                 # 横の面 0.6


def test_label_of_names_the_region_of_a_material():
    assert cmp.label_of("hair") == "hair" and cmp.label_of("maegami") == "bangs" and cmp.label_of("前髪") == "bangs"
    assert cmp.label_of("eye") == "eyes" and cmp.label_of("eyebrush") != "eyes"
    assert cmp.label_of("face") == "face" and cmp.label_of("body") == "skin" and cmp.label_of("wear") == "clothes"
    assert cmp.label_of("xyz") == "other" and cmp.label_of(None) == "other"


def test_square_box_stays_inside_the_canvas_and_respects_the_minimum():
    xy = np.array([[2.0, 3.0], [8.0, 9.0]])
    x0, y0, x1, y1 = cmp.square_box(xy, 1.5, 30, 100, 80)
    assert (x1 - x0) == (y1 - y0) == 30 and 0 <= x0 and x1 <= 100 and 0 <= y0 and y1 <= 80
    x0, y0, x1, y1 = cmp.square_box(np.array([[95.0, 70.0], [99.0, 79.0]]), 1.0, 40, 100, 80)
    assert x1 <= 100 and y1 <= 80 and (x1 - x0) == 40
    big = cmp.square_box(xy, 100.0, 4, 100, 80)
    assert big[2] - big[0] == 80                                  # 絵より大きくならない


def test_project_matches_the_camera_centre_and_the_scale():
    camera = front_camera(10.0)
    px = cmp.project(np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]), camera, 200, 100)
    assert px[0, :2] == pytest.approx([100, 50])
    focal = 50 / math.tan(math.radians(15))
    # カメラは -Z から +Z を見る。MMD (左手系) の +x は画面の右
    assert px[1, 0] - px[0, 0] == pytest.approx(focal / 10, rel=1e-9)
    assert px[0, 2] == pytest.approx(10.0)


def test_over_background_and_to_canvas_keep_the_colours():
    rgba = np.zeros((4, 4, 4), np.uint8)
    rgba[..., :3] = (200, 100, 50)
    rgba[:, :2, 3] = 255
    over = cmp.over_background(rgba, (0, 0, 0))
    assert tuple(over[0, 0]) == (200, 100, 50) and tuple(over[0, 3]) == (0, 0, 0)
    small = cmp.to_canvas(rgba, (2, 2))
    assert small.shape == (2, 2, 4)
    assert tuple(small[0, 0]) == (200, 100, 50, 255) and small[0, 1, 3] == 0   # 縮めても透明な所の色が混ざらない
    assert cmp.to_canvas(rgba, (4, 4)) is rgba


def test_parse_size_status_and_verdicts():
    assert cmp.parse_size("1080p") == (1920, 1080) and cmp.parse_size("320x180") == (320, 180)
    with pytest.raises(Exception):
        cmp.parse_size("321x180")
    assert cmp.status_from(0.0, {"warn": 0.02, "fail": 0.08}) == "ok"
    assert cmp.status_from(0.05, {"warn": 0.02, "fail": 0.08}) == "warn"
    assert cmp.status_from(0.5, {"warn": 0.02, "fail": 0.08}) == "fail"
    assert cmp.status_from(None, {"warn": 0.02, "fail": 0.08}) == "n/a"
    entry = {"validity": {"ok": True}, "silhouette": {"missing": 0.0, "lost_parts": 1},
             "colour_bleeding": {"hair": {"fraction": 0.0}, "face": {"fraction": 0.2}}}
    v = cmp.verdicts(entry)
    assert v == {"validity": "ok", "missing_geometry": "warn", "colour_bleeding": "fail", "flicker": "n/a"}
    entry["validity"] = {"ok": False, "problems": ["uniform"]}
    entry["flicker"] = {"max_over_median": 1.0, "relative_max_over_median": 5.0}
    v = cmp.verdicts(entry)
    assert v["validity"] == "fail" and v["flicker"] == "fail"


def test_jsonable_turns_inf_nan_and_numpy_into_json():
    data = {"a": math.inf, "b": np.float32(1.5), "c": [np.int64(3), float("nan")], "d": np.bool_(True), "e": -math.inf}
    text = json.dumps(cmp.jsonable(data))
    assert json.loads(text) == {"a": "inf", "b": 1.5, "c": [3, "nan"], "d": True, "e": "-inf"}


def test_environment_info_and_file_identity(tmp_path):
    info = cmp.environment_info()
    assert info["hardware"]["cpu"] and info["hardware"]["ram_gib"] > 0 and info["hardware"]["gpu"]
    soft = info["software"]
    assert soft["python"] == sys.version.split()[0] and soft["numpy"] == np.__version__
    assert soft["pillow"] and soft["ffmpeg"] and len(soft["git_commit"]) >= 7
    path = tmp_path / "a.bin"
    path.write_bytes(b"hello")
    ident = cmp.file_identity(path)
    import hashlib
    assert ident["bytes"] == 5 and ident["sha256_12"] == hashlib.sha256(b"hello").hexdigest()[:12]
    assert cmp.file_identity(None) is None


# --- 人形で動かす ---

def test_posed_voxels_match_the_rigs_posed_cells(tmp_path):
    """Block の絵のボクセルの位置は、image_mode.rig.posed_cells (テスト済みの、ボーンどおりの形) と同じ。"""
    from image_mode import rig as rigmod

    pmx, vmd = fixture.write_doll(tmp_path, MOVE)
    model, materials = rigmod.load_model(pmx)
    tracks = mmd.read_vmd(vmd)
    poser = mmd.Poser(model)
    skins = np.stack([poser.pose(tracks, f) for f in (0, 30, 60)])
    built = rigmod.build_rig(model, materials, [], voxels=24, posed=[skins], texels=1)
    for k in range(3):
        points, rgb = cmp.posed_voxels(built, skins[k])
        cells = np.unique(np.floor(built.grid.to_voxel(points)).astype(np.int64), axis=0)
        expected = rigmod.posed_cells(built, skins[k], sub=1)
        assert set(map(tuple, cells.tolist())) == set(map(tuple, expected.tolist()))
        assert rgb.shape == (len(points), 3) and rgb.min() >= 0 and rgb.max() <= 255


def test_render_ids_gives_the_material_number_plus_one(tmp_path):
    pmx, _ = fixture.write_doll(tmp_path, MOVE)
    model = mmd.read_pmx(pmx)
    scene = mmd_render.Scene(model, tmp_path)
    skin = mmd.Poser(model).pose({}, 0)
    vertices, _n = scene.posed(skin)
    camera = mmd_render.framing_camera(vertices, 4 / 3)
    ids = cmp.render_ids(scene, skin, camera, 160, 120)
    assert ids.shape == (120, 160) and ids.dtype == np.uint8
    assert ids[0, 0] == 0 and (ids > 0).sum() > 200
    assert 1 in np.unique(ids)                                    # 最初の材質は 1 (0 は何も無い)
    assert set(np.unique(ids).tolist()) <= set(range(0, len(model.materials) + 1))
    image = cmp.render_mesh(scene, skin, camera, 160, 120, 1)
    figure = image[..., 3] > 0
    assert (ids[figure] > 0).mean() > 0.98 and (ids[~figure] > 0).sum() <= 0.02 * figure.sum()   # 絵のある所 (アルファ) と同じ形


def test_render_ids_separates_materials(tmp_path):
    """材質が 2 つのモデルで、番号の絵が材質ごとに分かれる (色のにじみの領域の元)。"""
    pmx, _ = fixture.write_doll(tmp_path, MOVE)
    model = mmd.read_pmx(pmx)
    if len(model.materials) < 2:
        pytest.skip("テスト用の人形の材質が 1 つ")
    scene = mmd_render.Scene(model, tmp_path)
    skin = mmd.Poser(model).pose({}, 0)
    camera = mmd_render.framing_camera(scene.posed(skin)[0], 4 / 3)
    ids = cmp.render_ids(scene, skin, camera, 160, 120)
    assert len(set(np.unique(ids).tolist()) - {0}) >= 2


def test_crop_boxes_follow_the_head_when_the_model_has_no_face_material(tmp_path):
    pmx, _ = fixture.write_doll(tmp_path, MOVE)
    model = mmd.read_pmx(pmx)
    scene = mmd_render.Scene(model, tmp_path)
    skin = mmd.Poser(model).pose({}, 0)
    camera = mmd_render.framing_camera(scene.posed(skin)[0], 16 / 9)
    bones = {b["name"]: i for i, b in enumerate(model.bones)}
    boxes = cmp.crop_boxes(scene, skin, camera, 320, 180, bones)
    assert "face" in boxes and "eyes" not in boxes
    x0, y0, x1, y1 = boxes["face"]
    head = cmp.project(np.array([[0.0, 15.5, 0.0]]), camera, 320, 180)[0]
    assert x0 <= head[0] <= x1 and y0 <= head[1] <= y1


def small_argv(tmp_path, out="out", *extra):
    return ["--pmx", str(tmp_path / "doll.pmx"), "--motion", str(tmp_path / "dance.vmd"), "-o", str(tmp_path / out),
            "--times", "0.5,1.0", "--block", "16,32", "--render", "192x108", "--sequence-render", "192x108",
            "--canvas", "192x108", "--reference-render", "192x108", "--reference-supersample", "2",
            "--sequence-frames", "3", "--physics", "off", "--jobs", "1", "--crop-px", "48", "--body-px", "96", *extra]


@pytest.fixture(scope="module")
def doll_run(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("doll")
    fixture.write_doll(tmp_path, MOVE)
    report = cmp.run(cmp.parse_args(small_argv(tmp_path)), log=lambda *_: None)
    return tmp_path, report


def test_run_writes_the_report_with_machine_versions_inputs_and_timings(doll_run):
    tmp_path, report = doll_run
    on_disk = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert on_disk["schema"] == 1 and on_disk["environment"]["hardware"]["cpu"]
    assert on_disk["environment"]["software"]["numpy"] == np.__version__
    assert on_disk["inputs"]["pmx"]["sha256_12"] and on_disk["inputs"]["motion"]["bytes"] > 0
    assert [v["id"] for v in on_disk["config"]["variants"]] == ["block_16", "block_32", "render_192x108"]
    assert on_disk["config"]["canvas"] == [192, 108] and on_disk["config"]["frames"] == [15, 30]
    timings = on_disk["timings"]
    assert timings["pose_s"] >= 0 and timings["total_wall_s"] > 0 and timings["main_peak_ram_mib"] > 0
    per = timings["per_variant"]
    assert per["block_32"]["build_s"] >= 0 and per["block_32"]["voxels_total"] > per["block_16"]["voxels_total"]
    assert per["render_192x108"]["frames_rendered"] == 4          # 2 時刻 + 連番 3 コマ (最初の時刻と 1 コマ重なる)
    assert per["block_16"]["peak_ram_mib"] > 0
    assert (tmp_path / "out" / "summary.md").read_text(encoding="utf-8").count("|") > 20
    assert not (tmp_path / "out" / "work").exists()                # 作業フォルダーは消える


def test_run_same_size_as_the_reference_is_identical_and_block_is_not(doll_run):
    _tmp, report = doll_run
    for key in ("t0", "t1"):
        same = report["results"][key]["variants"]["render_192x108"]
        assert same["regions"]["body"]["psnr_db"] == "inf"
        assert same["regions"]["body"]["ssim"] == pytest.approx(1.0)
        assert same["silhouette"]["iou"] == 1.0 and same["silhouette"]["missing"] == 0.0 and same["silhouette"]["lost_parts"] == 0
        assert same["validity"]["ok"] is True and same["verdict"]["validity"] == "ok"
        block = report["results"][key]["variants"]["block_32"]
        assert 0.5 < block["silhouette"]["iou"] <= 1.0 and block["regions"]["body"]["ssim"] < 1.0
        assert block["vs_block_finest"] is None                    # 一番細かい Block は自分とは比べない
        coarse = report["results"][key]["variants"]["block_16"]
        assert coarse["vs_block_finest"]["reference"] == "block_32"
        assert coarse["vs_block_finest"]["silhouette"]["iou"] < 1.0
    # 時刻が違えば姿勢が違う (センターが動く) ので、基準のシルエットの位置が違う
    t0, t1 = report["results"]["t0"], report["results"]["t1"]
    assert t0["boxes"]["body"] != t1["boxes"]["body"]


def test_run_writes_the_sheets_and_the_flicker_check(doll_run):
    tmp_path, report = doll_run
    names = sorted(p.name for p in (tmp_path / "out").glob("*.png"))
    assert names == ["compare_t0_body.png", "compare_t0_crops.png", "compare_t1_body.png", "compare_t1_crops.png"]
    from PIL import Image
    with Image.open(tmp_path / "out" / "compare_t0_body.png") as sheet:
        assert sheet.width > 200 and sheet.height > 100
    seq = report["sequence"]
    assert seq["frames"] == [15, 16, 17] and seq["baseline"] == "render_192x108"
    assert len(seq["variants"]["block_16"]["diffs"]) == 2 and "relative_max_over_median" in seq["variants"]["block_16"]
    assert "relative_max_over_median" not in seq["variants"]["render_192x108"]       # 基準自身には基準が無い
    assert report["results"]["t0"]["variants"]["block_16"]["flicker"] is not None
    assert report["results"]["t1"]["variants"]["block_16"]["flicker"] is None
    assert report["results"]["t0"]["variants"]["block_16"]["verdict"]["flicker"] in ("ok", "warn", "fail")


def test_second_run_with_a_baseline_and_two_processes_gives_the_same_numbers(doll_run, tmp_path):
    first_tmp, _first = doll_run
    argv = small_argv(first_tmp, "again", "--baseline", str(first_tmp / "out" / "report.json"))
    argv[argv.index("--jobs") + 1] = "2"
    report = cmp.run(cmp.parse_args(argv), log=lambda *_: None)
    delta = report["delta_vs_baseline"]["delta"]
    assert delta and all(abs(v) < 1e-9 for v in delta.values())      # 同じ入力・同じコード・プロセスの数が違っても同じ数値
    assert report["config"]["jobs"] == 2


def test_summary_markdown_has_one_row_per_variant(doll_run):
    _tmp, report = doll_run
    text = cmp.summary_markdown(report)
    for label in ("Block 16", "Block 32", "Rendered 192x108"):
        assert text.count(f"| {label} |") == 3
    assert "ちらつき" in text and "にじみ" in text
