"""セルフシャドウと地面の影 (mvcodec/mmd_render.py の影の所) のテスト。

形は自分で組んだ箱 (地面の板と宙に浮く立方体)。材質の描画の印 (PMX の 0x02 地面影・0x04 影を落とす・0x08 影を受ける) は
このファイルの中で付ける (人形のフィクスチャは印が 0 なので使わない)。
"""
import dataclasses
import math
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mmd_fixture as fixture  # noqa: E402
from mvcodec import mmd_render, mmd_video  # noqa: E402

GROUND, CASTER, RECEIVER = 0x02, 0x04, 0x08   # PMX の描画の印 (仕様)
BACKGROUND = (10, 20, 30, 255)
SIZE = (240, 180)
CAMERA = mmd_render.Camera(np.array([0.0, 40.0, -6.0]), np.array([0.0, 0.0, 0.0]), fov=30.0)
# 立方体 (中心 (0, 3, 0)、半分の大きさ 1) の影が地面 (y = 0) に落ちる所。光は (-0.5, -1, 0.5) の向きなので、
# 上の面 (y = 4) の中心 (0, 4, 0) は (-2, 0, 2) へ落ちる。反対側の (2, 0, -2) には影が無い
SHADOW_POINT = (-2.0, 0.0, 2.0)
LIT_POINT = (2.0, 0.0, -2.0)
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                  reason="ffmpeg と ffprobe が必要")


def _box(centre, half):
    """面ごとに頂点を分けた箱 (外向きの法線)。頂点 (24, 3)・法線・面 (12, 3)。"""
    centre, half = np.asarray(centre, float), np.asarray(half, float)
    verts, norms, faces = [], [], []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        for sign in (1, -1):
            n = np.zeros(3)
            n[axis] = sign
            corners = []
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = centre + n * half[axis]
                p[u] += su * half[u]
                p[v] += sv * half[v]
                corners.append(p)
            if sign < 0:
                corners = corners[::-1]
            base = len(verts)
            verts += corners
            norms += [n] * 4
            faces += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
    return np.array(verts), np.array(norms), np.array(faces)


def build(groups):
    """groups: [(描画の印, [(中心, 半分の大きさ), …], 色), …] の 1 材質ずつ。(Scene, 頂点, 法線) を返す。"""
    verts, norms, faces, materials = [], [], [], []
    for flags, boxes, colour in groups:
        count = 0
        for centre, half in boxes:
            v, n, f = _box(centre, half)
            faces.append(f + sum(len(x) for x in verts))
            verts.append(v)
            norms.append(n)
            count += len(f) * 3
        materials.append({"name": "m", "diffuse": (*colour, 1.0), "texture": -1, "face_count": count,
                          "specular": (0, 0, 0), "shininess": 0.0, "ambient": (0.3, 0.3, 0.3), "flags": flags,
                          "edge_colour": (0, 0, 0, 1), "edge_size": 0.0, "sphere": -1, "sphere_mode": 0,
                          "toon": -1, "shared_toon": 0})
    positions = np.concatenate(verts).astype(np.float32)
    model = SimpleNamespace(textures=[], materials=materials, faces=np.concatenate(faces).astype(np.int64),
                            positions=positions, normals=np.concatenate(norms).astype(np.float32),
                            uvs=np.zeros((len(positions), 2), np.float32), edge_scales=np.ones(len(positions), np.float32))
    scene = mmd_render.Scene(model, ".")
    return scene, positions.astype(np.float64), model.normals.astype(np.float64)


PLANE = ((0, -0.5, 0), (9, 0.5, 9))      # 上の面が y = 0 の地面の板
CUBE = ((0, 3, 0), (1, 1, 1))            # 宙に浮く立方体 (y = 2〜4)


def draw(meshes, camera=CAMERA, size=SIZE, background=BACKGROUND, supersample=1, **options):
    settings = mmd_render.RenderSettings(size[0], size[1], supersample=supersample, background=background, edges=False,
                                         **options)
    return mmd_render.render(meshes, camera, settings)


def pixel(point, size=SIZE, camera=CAMERA):
    cam = (np.asarray(point, float) - camera.eye) @ camera.basis().T
    focal = (size[1] / 2) / math.tan(math.radians(camera.fov) / 2)
    return int(round(size[0] / 2 + cam[0] / cam[2] * focal)), int(round(size[1] / 2 - cam[1] / cam[2] * focal))


def patch(image, point, radius=1):
    x, y = pixel(point, (image.shape[1], image.shape[0]))
    return image[y - radius:y + radius + 1, x - radius:x + radius + 1].astype(float).mean(axis=(0, 1))


def brightness(rgba):
    return float(np.asarray(rgba)[:3].sum())


# --- 描画の印 (PMX の仕様) ---

def test_material_flag_constants_follow_the_pmx_spec():
    assert mmd_render.FLAG_DOUBLE_SIDED == 0x01
    assert mmd_render.FLAG_GROUND_SHADOW == 0x02
    assert mmd_render.FLAG_SHADOW_CASTER == 0x04
    assert mmd_render.FLAG_SHADOW_RECEIVER == 0x08
    assert mmd_render.FLAG_EDGE == 0x10


# --- セルフシャドウ ---

def test_box_casts_a_shadow_onto_the_plane():
    plane = build([(RECEIVER, [PLANE], (1, 1, 1)), (CASTER, [CUBE], (1, 1, 1))])
    with_shadow = draw([plane], self_shadow=True, ground_shadow=False)
    without = draw([plane], self_shadow=False, ground_shadow=False)
    dark, lit = patch(with_shadow, SHADOW_POINT), patch(with_shadow, LIT_POINT)
    assert brightness(dark) < brightness(lit) * 0.95
    assert np.allclose(patch(without, SHADOW_POINT), patch(without, LIT_POINT), atol=1)   # 影が無ければ同じ明るさ
    assert np.allclose(lit, patch(without, LIT_POINT), atol=1)                          # 影の外は変わらない


def test_box_casts_a_shadow_onto_itself():
    """同じ材質 (影を落とし、影を受ける) の板と立方体: 立方体の影が板に落ちる。"""
    scene = build([(CASTER | RECEIVER, [PLANE, CUBE], (1, 1, 1))])
    on = draw([scene], self_shadow=True, ground_shadow=False)
    off = draw([scene], self_shadow=False, ground_shadow=False)
    assert brightness(patch(on, SHADOW_POINT)) < brightness(patch(off, SHADOW_POINT)) * 0.95
    assert np.allclose(patch(on, LIT_POINT), patch(off, LIT_POINT), atol=1)


def test_a_lit_plane_has_no_self_shadow_acne():
    """影を落とすものが無い (板だけ) なら、影の有る無しで 1 画素も変わらない (深さのバイアスが足りて縞が出ない)。"""
    plane = build([(CASTER | RECEIVER, [PLANE], (1, 1, 1))])
    on = draw([plane], self_shadow=True, ground_shadow=False)
    off = draw([plane], self_shadow=False, ground_shadow=False)
    assert np.array_equal(on, off)


def test_lit_sides_of_a_box_have_no_acne():
    """立方体だけ: 光を受ける面 (上・光に向く 2 面) が縞にならない。"""
    cube = build([(CASTER | RECEIVER, [CUBE], (1, 1, 1))])
    on = draw([cube], self_shadow=True, ground_shadow=False, size=(480, 360))
    off = draw([cube], self_shadow=False, ground_shadow=False, size=(480, 360))
    x, y = pixel((0, 4, 0), (480, 360))
    top_on, top_off = on[y - 6:y + 7, x - 6:x + 7].astype(int), off[y - 6:y + 7, x - 6:x + 7].astype(int)
    assert np.abs(top_on - top_off).max() <= 1


def test_flags_decide_who_casts_and_who_receives():
    def shadowed(plane_flags, cube_flags):
        scene = build([(plane_flags, [PLANE], (1, 1, 1)), (cube_flags, [CUBE], (1, 1, 1))])
        image = draw([scene], self_shadow=True, ground_shadow=False)
        return brightness(patch(image, SHADOW_POINT)) < brightness(patch(image, LIT_POINT)) * 0.95
    assert shadowed(RECEIVER, CASTER)
    assert not shadowed(0, CASTER)                    # 板が影を受けない
    assert not shadowed(RECEIVER, 0)                  # 立方体が影を落とさない
    assert not shadowed(RECEIVER, RECEIVER)           # 受けるだけでは落とさない
    assert not shadowed(CASTER, CASTER)               # 落とすだけでは受けない
    assert not shadowed(GROUND | RECEIVER, GROUND)    # 地面影の印は、セルフシャドウとは別


def test_shadowed_fragments_take_the_dark_side_of_the_toon():
    """影の中は、トゥーンの陰の側の色になる (共有トゥーンの陰の色 SHARED_TOON_SHADOW を掛けた明るさ)。"""
    plane = build([(RECEIVER, [PLANE], (1, 1, 1)), (CASTER, [CUBE], (1, 1, 1))])
    on = draw([plane], self_shadow=True, ground_shadow=False)
    ratio = patch(on, SHADOW_POINT)[:3] / np.maximum(patch(on, LIT_POINT)[:3], 1)
    assert np.allclose(ratio, mmd_render.SHARED_TOON_SHADOW, atol=0.02)


def test_shadow_edge_is_soft_and_wider_than_one_texel():
    """影の縁は、1 画素ごとの階段ではなく、途中の明るさ (PCF) を持つ。"""
    plane = build([(RECEIVER, [PLANE], (1, 1, 1)), (CASTER, [CUBE], (1, 1, 1))])
    image = draw([plane], self_shadow=True, ground_shadow=False, size=(480, 360))
    y = pixel(SHADOW_POINT, (480, 360))[1]
    row = image[y, :, :3].astype(int).sum(axis=1)
    lit, dark = row.max(), np.median(row[row < row.max() * 0.93]) if (row < row.max() * 0.93).any() else row.min()
    middle = ((row > dark + 3) & (row < lit - 3)).sum()
    assert middle >= 2


def test_shadow_map_grows_with_resolution_and_quality():
    plane = build([(RECEIVER, [PLANE], (1, 1, 1)), (CASTER, [CUBE], (1, 1, 1))])

    def texels(size, quality):
        settings = mmd_render.RenderSettings(size[0], size[1], supersample=1, shadow_quality=quality)
        shadow = mmd_render.build_shadow_map([plane], CAMERA, settings, size[0], size[1])
        return shadow.depth.size
    assert texels((480, 360), "standard") > texels((240, 180), "standard") * 2
    assert texels((240, 180), "low") < texels((240, 180), "standard") < texels((240, 180), "high")


def test_shadow_map_grid_does_not_swim_when_the_model_moves():
    """モデルが動いても地図の格子は世界に固定 (地図の画素の大きさ・原点が、格子の整数倍) なので、動画で影の縁がちらつかない。"""
    settings = mmd_render.RenderSettings(240, 180, supersample=1)
    grids = []
    for shift in (0.0, 0.013, 0.37, 1.91):
        scene, v, n = build([(RECEIVER, [PLANE], (1, 1, 1)), (CASTER, [CUBE], (1, 1, 1))])
        moved = v + np.array([shift, 0.0, shift * 0.5])
        shadow = mmd_render.build_shadow_map([(scene, moved, n)], CAMERA, settings, 240, 180)
        grids.append((shadow.texel, shadow.lo / shadow.texel, shadow.basis))
        assert np.allclose(grids[-1][1], np.round(grids[-1][1]), atol=1e-6)   # 原点が格子の上
    assert all(g[0] == grids[0][0] for g in grids)                            # 画素の大きさは動いても同じ


def test_unknown_shadow_quality_is_an_error():
    scene = build([(CASTER | RECEIVER, [PLANE, CUBE], (1, 1, 1))])
    with pytest.raises(ValueError):
        draw([scene], shadow_quality="ultra")


def test_no_shadow_when_disabled_even_with_flags():
    flagged = build([(CASTER | RECEIVER | GROUND, [PLANE], (1, 1, 1)), (CASTER | GROUND, [CUBE], (1, 1, 1))])
    plain = build([(0, [PLANE], (1, 1, 1)), (0, [CUBE], (1, 1, 1))])
    off = draw([flagged], self_shadow=False, ground_shadow=False)
    assert np.array_equal(off, draw([plain], self_shadow=True, ground_shadow=True))   # 印が無ければ何も起きない
    assert np.array_equal(off, draw([plain], self_shadow=False, ground_shadow=False))
    assert not np.array_equal(off, draw([flagged], self_shadow=True, ground_shadow=False))
    assert not np.array_equal(off, draw([flagged], self_shadow=False, ground_shadow=True))


# --- 地面の影 ---

def test_ground_shadow_on_a_transparent_background():
    cube = build([(GROUND, [CUBE], (1, 1, 1))])
    image = draw([cube], background=(0, 0, 0, 0), self_shadow=False, ground_shadow=True)
    inside = patch(image, SHADOW_POINT)
    assert abs(inside[3] - 255 * mmd_render.GROUND_SHADOW_OPACITY) <= 2 and inside[:3].max() <= 1
    assert patch(image, LIT_POINT)[3] == 0
    # 影の無い設定では、立方体のほかは透明のまま
    plain = draw([cube], background=(0, 0, 0, 0), self_shadow=False, ground_shadow=False)
    assert patch(plain, SHADOW_POINT)[3] == 0


def test_ground_shadow_darkens_a_background_colour_and_an_image():
    cube = build([(GROUND, [CUBE], (1, 1, 1))])
    on = draw([cube], self_shadow=False, ground_shadow=True)
    off = draw([cube], self_shadow=False, ground_shadow=False)
    keep = 1 - mmd_render.GROUND_SHADOW_OPACITY
    assert np.allclose(patch(on, SHADOW_POINT)[:3], np.array(BACKGROUND[:3]) * keep, atol=2)
    assert np.array_equal(patch(on, LIT_POINT), patch(off, LIT_POINT))
    image = np.full((90, 120, 3), 0.8, np.float32)
    on = draw([cube], self_shadow=False, ground_shadow=True, background_image=image)
    assert np.allclose(patch(on, SHADOW_POINT)[:3], 0.8 * 255 * keep, atol=2)
    assert patch(on, SHADOW_POINT)[3] == 255


def test_ground_shadow_falls_on_a_stage_and_the_model_hides_it():
    cube = build([(GROUND, [CUBE], (1, 1, 1))])
    stage = build([(0, [PLANE], (1, 1, 1))])
    both = draw([cube, stage], self_shadow=False, ground_shadow=True)
    off = draw([cube, stage], self_shadow=False, ground_shadow=False)
    keep = 1 - mmd_render.GROUND_SHADOW_OPACITY
    assert np.allclose(patch(both, SHADOW_POINT)[:3], patch(off, SHADOW_POINT)[:3] * keep, atol=2)
    assert np.array_equal(patch(both, LIT_POINT), patch(off, LIT_POINT))
    centre = (0.0, 4.0, 0.0)   # 立方体の上の面は、影より手前なので立方体の色のまま
    assert np.array_equal(patch(both, centre), patch(off, centre))


def test_ground_shadow_does_not_double_where_parts_overlap():
    two = build([(GROUND, [CUBE, ((0.3, 3.4, 0.2), (1, 1, 1))], (1, 1, 1))])
    image = draw([two], background=(0, 0, 0, 0), self_shadow=False, ground_shadow=True)
    solid = draw([two], background=(0, 0, 0, 0), self_shadow=False, ground_shadow=False)[..., 3] == 255   # 立方体そのもの
    assert solid.any() and image[..., 3][~solid].max() <= round(255 * mmd_render.GROUND_SHADOW_OPACITY) + 2
    assert image[..., 3][~solid].max() > 100                                                          # 影はある


def test_ground_shadow_needs_the_flag_and_only_the_model_casts_it():
    no_flag = build([(CASTER | RECEIVER, [CUBE], (1, 1, 1))])
    image = draw([no_flag], background=(0, 0, 0, 0), self_shadow=False, ground_shadow=True)
    assert patch(image, SHADOW_POINT)[3] == 0
    model = build([(0, [((6, 0.5, 6), (0.5, 0.5, 0.5))], (1, 1, 1))])
    stage = build([(GROUND, [CUBE], (1, 1, 1))])      # 2 つ目以降 (ステージ) は地面の影を落とさない
    image = draw([model, stage], background=(0, 0, 0, 0), self_shadow=False, ground_shadow=True)
    assert patch(image, SHADOW_POINT)[3] == 0


def test_defaults_have_both_shadows_on():
    settings = mmd_render.RenderSettings(10, 10)
    assert settings.self_shadow is True and settings.ground_shadow is True and settings.shadow_quality == "standard"


# --- 設定と、描き直しの判断 ---

def _job(tmp_path, **options):
    pmx, vmd = fixture.write_doll(tmp_path, [("頭", 0, (0, 0, 0), (0, 0, 0, 1)), ("頭", 30, (0, 0, 0), (0, 0, 0, 1))])
    values = {"pmx": str(pmx), "motion": str(vmd), "output": str(tmp_path / "doll.mp4"), "width": 96, "height": 64,
              "fps": 10, "physics": "off", "jobs": 1, "encoder": "libx264", "supersample": 1}
    values.update(options)
    return mmd_video.VideoJob(**values)


def test_video_job_defaults_and_fingerprint_follow_the_shadow_settings(tmp_path):
    base = _job(tmp_path)
    assert base.self_shadow is True and base.ground_shadow is True and base.shadow_quality == "standard"
    reference = mmd_video.job_fingerprint(base)
    for change in ({"self_shadow": False}, {"ground_shadow": False}, {"shadow_quality": "high"}):
        # 同じファイルのまま、設定だけを変える (書き直すと、秒の変わり目でファイルの時刻も変わる)
        assert mmd_video.job_fingerprint(dataclasses.replace(base, **change)) != reference, change
    assert mmd_video.job_fingerprint(dataclasses.replace(base)) == reference


def test_render_video_passes_the_shadow_settings_to_the_workers(tmp_path, monkeypatch):
    seen = {}
    real = mmd_video._worker_init

    def spy(pmx, stage, settings, background_image):
        seen.update(settings)
        real(pmx, stage, settings, background_image)
    monkeypatch.setattr(mmd_video, "_worker_init", spy)
    job = _job(tmp_path, seconds=0.2, self_shadow=False, ground_shadow=False, shadow_quality="low", encoder="auto")
    try:
        mmd_video.render_video(job, log=lambda *_: None)
    except mmd_video.RenderError:
        pass   # ffmpeg が無い環境では動画にできない。ここで見るのは設定の受け渡し
    assert seen["self_shadow"] is False and seen["ground_shadow"] is False and seen["shadow_quality"] == "low"


@needs_ffmpeg
def test_changing_a_shadow_setting_redraws_the_frames(tmp_path):
    work = tmp_path / "work"
    job = _job(tmp_path, seconds=0.5, work_dir=str(work), keep_frames=True)
    mmd_video.render_video(job, log=lambda *_: None)
    again = mmd_video.render_video(job, log=lambda *_: None)
    assert again["frames_reused"] == 5               # 同じ設定なら使い回す
    job.self_shadow = False
    assert mmd_video.render_video(job, log=lambda *_: None)["frames_reused"] == 0
    job.ground_shadow = False
    assert mmd_video.render_video(job, log=lambda *_: None)["frames_reused"] == 0
    job.shadow_quality = "high"
    assert mmd_video.render_video(job, log=lambda *_: None)["frames_reused"] == 0


def test_bad_shadow_quality_is_refused_by_the_job(tmp_path):
    with pytest.raises(mmd_video.RenderError):
        mmd_video.render_video(_job(tmp_path, shadow_quality="ultra"), log=lambda *_: None)


def test_cli_flags(monkeypatch):
    import render_mmd
    args = render_mmd.parse_args(["--pmx", "a.pmx", "-o", "b.mp4"])
    assert args.self_shadow is True and args.ground_shadow is True and args.shadow_quality == "standard"
    args = render_mmd.parse_args(["--pmx", "a.pmx", "-o", "b.mp4", "--no-self-shadow", "--no-ground-shadow",
                                  "--shadow-quality", "high"])
    assert args.self_shadow is False and args.ground_shadow is False and args.shadow_quality == "high"
    captured = {}

    def fake_render(job):
        captured["job"] = job
        raise mmd_video.RenderError("stop")
    monkeypatch.setattr(render_mmd, "render_video", fake_render)
    assert render_mmd.main(["--pmx", "a.pmx", "-o", "b.mp4", "--no-self-shadow", "--shadow-quality", "low"]) == 1
    job = captured["job"]
    assert job.self_shadow is False and job.ground_shadow is True and job.shadow_quality == "low"
