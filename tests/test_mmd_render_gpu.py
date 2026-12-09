"""GPU の描き手 (mvcodec/mmd_render_gpu.py) のテスト。CPU の描き手 (mmd_render.render) と同じ意味の絵になるか。

GPU (wgpu-py とアダプター) が無い環境では、GPU のテストは飛ばす。画素はラスタライズの規則と丸めで少し違うので、
同じ形の確かめ (test_mmd_render・test_mmd_shadow と同じ assert) と、CPU との SSIM・PSNR で比べる。
"""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mmd_fixture as fixture  # noqa: E402
from mvcodec import image_metrics, mmd, mmd_render, mmd_render_gpu  # noqa: E402
from test_mmd_render import BACKGROUND, background, doll, front_camera, red  # noqa: E402

gpu = pytest.mark.skipif(mmd_render_gpu.unavailable_reason() is not None, reason="GPU の描き手が使えない")


def draw_gpu(scene, camera, skin=None, weights=None, size=(160, 120), **options):
    skin = skin if skin is not None else mmd.Poser(scene.model).pose({}, 0)
    v, n = scene.posed(skin, weights)
    settings = mmd_render.RenderSettings(size[0], size[1], background=BACKGROUND, **options)
    return mmd_render_gpu.GpuRenderer([scene], settings).render([(v, n)], camera)


def draw_cpu(scene, camera, skin=None, weights=None, size=(160, 120), **options):
    skin = skin if skin is not None else mmd.Poser(scene.model).pose({}, 0)
    v, n = scene.posed(skin, weights)
    settings = mmd_render.RenderSettings(size[0], size[1], background=BACKGROUND, **options)
    return mmd_render.render([(scene, v, n)], camera, settings)


def close_to_cpu(cpu, gpu_image, min_ssim, min_psnr):
    assert gpu_image.shape == cpu.shape and gpu_image.dtype == np.uint8
    mask = ~background(cpu) | ~background(gpu_image)
    assert mask.any()
    ssim = image_metrics.ssim(cpu, gpu_image)
    psnr = image_metrics.psnr(cpu[..., :3], gpu_image[..., :3], mask)
    assert ssim >= min_ssim and psnr >= min_psnr, (ssim, psnr)


def test_unavailable_reason_is_a_sentence_or_none():
    reason = mmd_render_gpu.unavailable_reason()
    assert reason is None or (isinstance(reason, str) and reason)
    assert mmd_render_gpu.unavailable_reason() is reason   # 1 回だけ調べて覚える


# --- GPU の無い PC (Windows の「Microsoft Basic Render Driver」は CPU で描くソフトウェアのアダプター) ---

def test_a_software_adapter_is_not_a_gpu():
    assert mmd_render_gpu.adapter_problem({"adapter_type": "DiscreteGPU", "device": "AMD Radeon"}) is None
    assert mmd_render_gpu.adapter_problem({"adapter_type": "IntegratedGPU", "device": "Intel UHD"}) is None
    reason = mmd_render_gpu.adapter_problem({"adapter_type": "CPU", "device": "Microsoft Basic Render Driver"})
    assert reason and "Microsoft Basic Render Driver" in reason


def test_only_a_software_adapter_falls_back_to_the_cpu_with_a_reason(monkeypatch):
    wgpu = pytest.importorskip("wgpu")
    software = wgpu.gpu.request_adapter_sync(force_fallback_adapter=True)
    if software is None or software.info.get("adapter_type") != "CPU":
        pytest.skip("この PC にはソフトウェアのアダプターが無い")
    monkeypatch.setattr(mmd_render_gpu, "_reason_cache", [])
    monkeypatch.setattr(mmd_render_gpu, "_device_cache", [])
    monkeypatch.setattr(wgpu.gpu, "request_adapter_sync", lambda **_k: software)
    reason = mmd_render_gpu.unavailable_reason()
    assert reason and software.info["device"] in reason


# --- 自己診断 (EXE の --self-check の動作の報告に出す) ---

@gpu
def test_self_test_draws_a_frame_on_the_gpu():
    result = mmd_render_gpu.self_test()
    assert result["status"] == "ok", result
    assert result["adapter"] and result["backend"] and result["ms"] >= 0


def test_self_test_reports_why_the_gpu_cannot_be_used(monkeypatch):
    monkeypatch.setattr(mmd_render_gpu, "_reason_cache", ["wgpu-py を読み込めません: test"])
    assert mmd_render_gpu.self_test() == {"status": "unavailable", "reason": "wgpu-py を読み込めません: test"}


def test_self_test_reports_a_failed_draw_instead_of_raising(monkeypatch):
    monkeypatch.setattr(mmd_render_gpu, "_reason_cache", [None])

    def broken(*_a, **_k):
        raise RuntimeError("shader boom")

    monkeypatch.setattr(mmd_render_gpu, "GpuRenderer", broken)
    result = mmd_render_gpu.self_test()
    assert result["status"] == "failed" and "shader boom" in result["error"]


@gpu
def test_gpu_front_view_shows_the_face_marker_and_the_back_view_hides_it(tmp_path):
    _pmx, _vmd, _model, scene = doll(tmp_path)
    camera = front_camera(scene)
    image = draw_gpu(scene, camera)
    assert image.shape == (120, 160, 4) and image.dtype == np.uint8
    assert background(image)[0, 0] and background(image)[-1, -1]
    assert red(image).sum() > 10
    ys, xs = np.nonzero(red(image))
    assert ys.mean() < 120 * 0.4 and abs(xs.mean() - 80) < 10
    behind = mmd_render.Camera(camera.target + (camera.target - camera.eye), camera.target)
    assert red(draw_gpu(scene, behind)).sum() == 0
    assert (~background(draw_gpu(scene, behind))).sum() > 100


@gpu
def test_gpu_model_left_is_on_the_viewers_right(tmp_path):
    _pmx, _vmd, model, scene = doll(tmp_path)
    poser = mmd.Poser(model)
    q = (0, 0, math.sin(math.radians(40)), math.cos(math.radians(40)))
    skins = [poser.pose({"左腕": [(0, (0, 0, 0), (q[0], q[1], s * q[2], q[3]))]}, 0) for s in (1, -1)]
    lifted = []
    for skin in skins:
        v, _ = scene.posed(skin)
        lifted.append(v[model.bone_indices[:, 0] == fixture.INDEX["左ひじ"]][:, 1].max())
    skin = skins[int(np.argmax(lifted))]
    camera = front_camera(scene, skin)
    image = draw_gpu(scene, camera, skin)
    head_row = np.nonzero((~background(draw_gpu(scene, camera))).any(axis=1))[0].min()
    above = (~background(image))[:head_row]
    assert above.any() and np.nonzero(above)[1].min() > 80


@gpu
def test_gpu_vertex_morph_changes_the_face(tmp_path):
    _pmx, _vmd, _model, scene = doll(tmp_path, extras=True)
    camera = front_camera(scene)
    closed = red(draw_gpu(scene, camera, size=(320, 240))).sum()
    opened = red(draw_gpu(scene, camera, size=(320, 240), weights={"あ": 1.0})).sum()
    assert opened > closed * 1.2


@gpu
def test_gpu_supersampling_keeps_the_size_and_smooths_edges(tmp_path):
    _pmx, _vmd, _model, scene = doll(tmp_path)
    camera = front_camera(scene)
    sharp = draw_gpu(scene, camera, supersample=1)
    smooth = draw_gpu(scene, camera, supersample=3)
    assert sharp.shape == smooth.shape
    colours = lambda image: len(np.unique(image[..., :3].reshape(-1, 3), axis=0))  # noqa: E731
    assert colours(smooth) > colours(sharp)


@gpu
def test_gpu_draws_materials_without_textures(tmp_path):
    """テクスチャ番号 -1 の材質と、読めないファイル名のテクスチャの材質も、材質の色で描く。"""
    _pmx, _vmd, model, scene = doll(tmp_path)
    scene.material_texture = [None] * len(scene.material_texture)
    scene.has_texture[:] = False
    camera = front_camera(scene)
    close_to_cpu(draw_cpu(scene, camera, edges=False, self_shadow=False, ground_shadow=False),
                 draw_gpu(scene, camera, edges=False, self_shadow=False, ground_shadow=False), 0.97, 30)


@gpu
def test_gpu_background_image_is_drawn_behind_the_model(tmp_path):
    _pmx, _vmd, _model, scene = doll(tmp_path)
    camera = front_camera(scene)
    gradient = np.zeros((30, 40, 3), np.float32)
    gradient[..., 0] = np.linspace(0, 1, 40)[None, :]
    gradient[..., 2] = np.linspace(1, 0, 30)[:, None]
    options = dict(edges=False, self_shadow=False, ground_shadow=False, background_image=gradient)
    close_to_cpu(draw_cpu(scene, camera, **options), draw_gpu(scene, camera, **options), 0.97, 30)


@gpu
@pytest.mark.parametrize("options", [dict(edges=False, self_shadow=False, ground_shadow=False)])
def test_gpu_matches_cpu(tmp_path, options):
    """人形を 3 つの姿勢・2 つのカメラで、CPU と GPU で描き、SSIM >= 0.97・PSNR >= 30 dB (背景でない画素)。"""
    _pmx, _vmd, model, scene = doll(tmp_path, extras=True)
    poser = mmd.Poser(model)
    s, c = math.sin(math.radians(30)), math.cos(math.radians(30))
    poses = [poser.pose({}, 0), poser.pose({"左腕": [(0, (0, 0, 0), (0, 0, s, c))]}, 0),
             poser.pose({"頭": [(0, (0, 0, 0), (s, 0, 0, c))], "センター": [(0, (0.5, 0, 0), (0, 0, 0, 1))]}, 0)]
    base = front_camera(scene)
    side = mmd_render.Camera(base.target + np.array([1.5, 0.4, -1.0]) * np.linalg.norm(base.eye - base.target) * 0.8,
                             base.target)
    for skin in poses:
        for camera in (base, side):
            close_to_cpu(draw_cpu(scene, camera, skin, size=(320, 240), **options),
                         draw_gpu(scene, camera, skin, size=(320, 240), **options), 0.97, 30)


@gpu
def test_gpu_renderer_draws_many_frames_with_one_setup(tmp_path):
    """1 回の準備 (テクスチャを送る) で、姿勢の違うコマを続けて描ける。"""
    _pmx, _vmd, model, scene = doll(tmp_path)
    settings = mmd_render.RenderSettings(160, 120, background=BACKGROUND, edges=False, self_shadow=False,
                                         ground_shadow=False)
    renderer = mmd_render_gpu.GpuRenderer([scene], settings)
    assert renderer.fits()
    camera = front_camera(scene)
    poser = mmd.Poser(model)
    for angle in (0, 20, 40):
        q = (0, 0, math.sin(math.radians(angle)), math.cos(math.radians(angle)))
        skin = poser.pose({"左腕": [(0, (0, 0, 0), q)]}, 0)
        v, n = scene.posed(skin)
        close_to_cpu(mmd_render.render([(scene, v, n)], camera, settings), renderer.render([(v, n)], camera), 0.97, 30)


def _decorate(scene):
    """人形の材質に、テクスチャ (透けない)・スフィア (乗算と加算)・モデルのトゥーンの画像・鏡面を付ける。"""
    rng = np.random.default_rng(4)
    count = len(scene.diffuse)
    texture = np.ones((16, 12, 4), np.float32)
    texture[..., :3] = np.round(rng.uniform(0.2, 1.0, size=(16, 12, 3)) * 255) / 255
    sphere = np.ones((8, 8, 4), np.float32)
    sphere[..., :3] = np.round(np.linspace(0.3, 1.0, 64).reshape(8, 8, 1) * 255) / 255
    toon = np.round(np.linspace(1.0, 0.4, 32)[:, None].repeat(3, axis=1) * 255).astype(np.float32) / 255
    for m in range(count):
        scene.material_texture[m] = texture if m % 2 == 0 else None
        scene.has_texture[m] = m % 2 == 0
        scene.material_sphere[m] = sphere if m % 3 != 2 else None
        scene.sphere_mode[m] = mmd_render.SPHERE_MULTIPLY if m % 3 == 0 else mmd_render.SPHERE_ADD
        scene.toon[m] = toon if m % 2 else "shared"
    scene.specular[:] = 0.4
    scene.shininess[:] = 12.0
    # 材質モーフの色付けの代わり (乗算・加算の値)
    scene.texture_mul[1::4] = (0.9, 1.0, 0.8, 1.0)
    scene.toon_add[2::5] = (0.05, 0.0, 0.0, 0.0)


@gpu
def test_gpu_matches_cpu_with_textures_spheres_toons_and_specular(tmp_path):
    _pmx, _vmd, model, scene = doll(tmp_path, extras=True)
    _decorate(scene)
    poser = mmd.Poser(model)
    s, c = math.sin(math.radians(25)), math.cos(math.radians(25))
    skin = poser.pose({"頭": [(0, (0, 0, 0), (0, s, 0, c))]}, 0)
    camera = front_camera(scene)
    options = dict(edges=False, self_shadow=False, ground_shadow=False)
    close_to_cpu(draw_cpu(scene, camera, skin, size=(320, 240), **options),
                 draw_gpu(scene, camera, skin, size=(320, 240), **options), 0.97, 30)


# --- Task 5: 輪郭線・半透明・セルフシャドウ・地面の影 ---

import test_mmd_shadow as shadow_case  # noqa: E402
from test_mmd_shadow import CASTER, CUBE, GROUND, LIT_POINT, PLANE, RECEIVER, SHADOW_POINT, brightness, build, patch  # noqa: E402,E501


def draw_meshes_gpu(meshes, camera=shadow_case.CAMERA, size=shadow_case.SIZE, background=shadow_case.BACKGROUND,
                    supersample=1, **options):
    """test_mmd_shadow.draw と同じ設定で、GPU の描き手で描く。"""
    settings = mmd_render.RenderSettings(size[0], size[1], supersample=supersample, background=background,
                                         edges=False, **options)
    return mmd_render_gpu.GpuRenderer([m[0] for m in meshes], settings).render([(v, n) for _, v, n in meshes], camera)


def draw_meshes_cpu(meshes, **options):
    return shadow_case.draw(meshes, **options)


@gpu
def test_gpu_edges_draw_an_outline_in_the_edge_colour(tmp_path):
    _pmx, _vmd, _model, scene = doll(tmp_path)
    camera = front_camera(scene)
    scene.flags[:] |= mmd_render.FLAG_EDGE
    scene.edge_size[:] = 3.0
    scene.edge_colour[:] = (1.0, 0.0, 1.0, 1.0)
    magenta = lambda image: (image[..., 0] > 200) & (image[..., 1] < 60) & (image[..., 2] > 200)  # noqa: E731
    assert magenta(draw_gpu(scene, camera, size=(320, 240))).sum() > 10
    assert magenta(draw_gpu(scene, camera, size=(320, 240), edges=False)).sum() == 0


@gpu
def test_gpu_transparent_material_blends_with_what_is_behind(tmp_path):
    _pmx, _vmd, _model, scene = doll(tmp_path)
    camera = front_camera(scene)
    solid = draw_gpu(scene, camera)
    scene.diffuse[:, 3] = 0.5
    scene.may_be_transparent[:] = True
    half = draw_gpu(scene, camera)
    mask = ~background(solid)
    assert (half[mask][:, :3].astype(int) != solid[mask][:, :3].astype(int)).any()
    scene.diffuse[:, 3] = 0.0
    assert background(draw_gpu(scene, camera)).all()


def _stack(count, alpha=0.4):
    """半透明の薄い板を count 枚、上 (カメラの側) へ重ねた場面。板ごとに違う色・違う材質。"""
    rng = np.random.default_rng(count)
    groups = [(0, [((0, 0.5 * k, 0), (3, 0.01, 3))], tuple(rng.uniform(0.2, 1.0, 3))) for k in range(count)]
    scene, v, n = build(groups)
    scene.diffuse[:, 3] = alpha
    scene.may_be_transparent[:] = True
    return scene, v, n


@gpu
def test_gpu_transparency_matches_cpu_up_to_eight_layers():
    off = dict(self_shadow=False, ground_shadow=False)
    eight = [_stack(8)]
    cpu, gpu_image = draw_meshes_cpu(eight, **off), draw_meshes_gpu(eight, **off)
    centre = (slice(70, 110), slice(100, 140))   # 板の内側 (横の面の掛からない所)
    assert np.abs(cpu[centre].astype(int) - gpu_image[centre].astype(int)).max() <= 2
    # 10 枚: 落ちずに描けて、手前の 8 枚は CPU で手前の 8 枚だけを描いたのと同じ (奥の 2 枚は捨ててよい)
    scene, v, n = _stack(10)
    ten = draw_meshes_gpu([(scene, v, n)], **off)
    top = _stack(10)
    top[0].diffuse[:2, 3] = 0.0
    front_eight = draw_meshes_cpu([top], **off)
    assert np.abs(ten[centre].astype(int) - front_eight[centre].astype(int)).max() <= 2


@gpu
def test_gpu_box_casts_a_shadow_onto_the_plane():
    plane = build([(RECEIVER, [PLANE], (1, 1, 1)), (CASTER, [CUBE], (1, 1, 1))])
    with_shadow = draw_meshes_gpu([plane], self_shadow=True, ground_shadow=False)
    without = draw_meshes_gpu([plane], self_shadow=False, ground_shadow=False)
    dark, lit = patch(with_shadow, SHADOW_POINT), patch(with_shadow, LIT_POINT)
    assert brightness(dark) < brightness(lit) * 0.95
    assert np.allclose(patch(without, SHADOW_POINT), patch(without, LIT_POINT), atol=1)
    assert np.allclose(lit, patch(without, LIT_POINT), atol=1)


@gpu
def test_gpu_box_casts_a_shadow_onto_itself():
    scene = build([(CASTER | RECEIVER, [PLANE, CUBE], (1, 1, 1))])
    on = draw_meshes_gpu([scene], self_shadow=True, ground_shadow=False)
    off = draw_meshes_gpu([scene], self_shadow=False, ground_shadow=False)
    assert brightness(patch(on, SHADOW_POINT)) < brightness(patch(off, SHADOW_POINT)) * 0.95
    assert np.allclose(patch(on, LIT_POINT), patch(off, LIT_POINT), atol=1)


@gpu
def test_gpu_lit_sides_of_a_box_have_no_acne():
    cube = build([(CASTER | RECEIVER, [CUBE], (1, 1, 1))])
    on = draw_meshes_gpu([cube], self_shadow=True, ground_shadow=False, size=(480, 360))
    off = draw_meshes_gpu([cube], self_shadow=False, ground_shadow=False, size=(480, 360))
    x, y = shadow_case.pixel((0, 4, 0), (480, 360))
    assert np.abs(on[y - 6:y + 7, x - 6:x + 7].astype(int) - off[y - 6:y + 7, x - 6:x + 7].astype(int)).max() <= 1


@gpu
def test_gpu_flags_decide_who_casts_and_who_receives():
    def shadowed(plane_flags, cube_flags):
        scene = build([(plane_flags, [PLANE], (1, 1, 1)), (cube_flags, [CUBE], (1, 1, 1))])
        image = draw_meshes_gpu([scene], self_shadow=True, ground_shadow=False)
        return brightness(patch(image, SHADOW_POINT)) < brightness(patch(image, LIT_POINT)) * 0.95
    assert shadowed(RECEIVER, CASTER)
    assert not shadowed(0, CASTER)
    assert not shadowed(RECEIVER, 0)
    assert not shadowed(RECEIVER, RECEIVER)
    assert not shadowed(CASTER, CASTER)
    assert not shadowed(GROUND | RECEIVER, GROUND)


@gpu
def test_gpu_ground_shadow_on_a_transparent_background():
    cube = build([(GROUND, [CUBE], (1, 1, 1))])
    image = draw_meshes_gpu([cube], background=(0, 0, 0, 0), self_shadow=False, ground_shadow=True)
    inside = patch(image, SHADOW_POINT)
    assert abs(inside[3] - 255 * mmd_render.GROUND_SHADOW_OPACITY) <= 2 and inside[:3].max() <= 1
    assert patch(image, LIT_POINT)[3] == 0
    plain = draw_meshes_gpu([cube], background=(0, 0, 0, 0), self_shadow=False, ground_shadow=False)
    assert patch(plain, SHADOW_POINT)[3] == 0


@gpu
def test_gpu_matches_cpu_with_everything_on(tmp_path):
    """輪郭線・セルフシャドウ・地面の影をすべて有効にして、人形と板を CPU と比べる。SSIM >= 0.95・PSNR >= 28 dB。"""
    _pmx, _vmd, model, scene = doll(tmp_path, extras=True)
    _decorate(scene)
    scene.flags[:] |= mmd_render.FLAG_EDGE | GROUND | CASTER | RECEIVER
    scene.edge_size[:] = 1.0
    poser = mmd.Poser(model)
    s, c = math.sin(math.radians(30)), math.cos(math.radians(30))
    skin = poser.pose({"左腕": [(0, (0, 0, 0), (0, 0, s, c))]}, 0)
    camera = front_camera(scene)
    options = dict(edges=True, self_shadow=True, ground_shadow=True)
    close_to_cpu(draw_cpu(scene, camera, skin, size=(320, 240), **options),
                 draw_gpu(scene, camera, skin, size=(320, 240), **options), 0.95, 28)


@gpu
@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="ffmpeg が必要")
def test_render_video_with_the_gpu_renderer_makes_a_checked_mp4(tmp_path):
    from mvcodec import mmd_video
    from test_mmd_render import _job
    job = _job(tmp_path, renderer="gpu", pose="batched", seconds=1.0)
    report = mmd_video.render_video(job, log=lambda *_: None)
    assert report["renderer_used"] == "gpu" and "renderer_fallback" not in report
    assert report["probe"]["frames"] == report["frames"] == 10
    assert Path(job.output).is_file() and not (tmp_path / "doll.frames").exists()


@gpu
@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="ffmpeg が必要")
def test_gpu_frames_are_close_to_cpu_frames(tmp_path):
    """同じ job を CPU と GPU で描いたコマが近い (SSIM >= 0.95)。"""
    from PIL import Image
    from mvcodec import mmd_video
    from test_mmd_render import _job
    images = {}
    for renderer in ("cpu", "gpu"):
        folder = tmp_path / renderer
        folder.mkdir()
        job = _job(folder, renderer=renderer, seconds=0.3, keep_frames=True)
        mmd_video.render_video(job, log=lambda *_: None)
        images[renderer] = [np.asarray(Image.open(p).convert("RGBA")) for p in sorted((folder / "doll.frames").glob("frame_*.png"))]
    assert len(images["cpu"]) == len(images["gpu"]) == 3
    for cpu, gpu_image in zip(images["cpu"], images["gpu"]):
        assert image_metrics.ssim(cpu, gpu_image) >= 0.95


@gpu
@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="ffmpeg が必要")
def test_gpu_render_overlaps_with_a_camera_vmd(tmp_path):
    from mvcodec import mmd_video
    from test_mmd_render import _camera_job
    report = mmd_video.render_video(_camera_job(tmp_path, "g", renderer="gpu"), log=lambda *_: None)
    assert report["renderer_used"] == "gpu" and report["render_overlapped"] is True
    assert report["probe"]["frames"] == 10


# --- 2 段目: 最後の合成を計算シェーダーで ---

def _reference_mix(layers, settings, s):
    """1 段目の render が読み戻した後に numpy でしていた合成 (背景・不透明・地面の影・半透明・縮小・アルファを戻す)。"""
    result = layers["background"].copy()
    out = layers["colour"]
    solid = out[:, 3] > 0.5
    result[solid, :3] = out[solid, :3]
    result[solid, 3] = 1.0
    if layers["ground"] is not None:
        hit = layers["ground"]
        a = mmd_render.GROUND_SHADOW_OPACITY
        result[hit, :3] *= 1.0 - a
        result[hit, 3] = result[hit, 3] + a * (1.0 - result[hit, 3])
    if layers["accum"] is not None:
        acc = layers["accum"]
        t = acc[:, 3:4]
        result[:, :3] = result[:, :3] * t + acc[:, :3]
        result[:, 3:4] = result[:, 3:4] * t + (1.0 - t)
    image = result.reshape(settings.height * s, settings.width * s, 4)
    if s > 1:
        image = image.reshape(settings.height, s, settings.width, s, 4).mean(axis=(1, 3))
    rgb = np.where(image[..., 3:4] > 1e-6, image[..., :3] / np.maximum(image[..., 3:4], 1e-6), 0.0)
    final = np.concatenate([rgb, image[..., 3:4]], axis=-1)
    return np.clip(np.round(final * 255), 0, 255).astype(np.uint8)


def _mix_renderer(size, supersample, case, half_float=False):
    """地面の影を落とす半透明の箱と、影を受ける不透明の板。case は背景 (colour・clear・image)。"""
    scene, v, n = build([(RECEIVER, [PLANE], (0.9, 0.8, 0.7)), (GROUND | CASTER, [CUBE], (0.3, 0.6, 1.0))])
    scene.diffuse[1, 3] = 0.5
    scene.may_be_transparent[1] = True
    options = {}
    if case == "clear":
        options["background"] = (0, 0, 0, 0)
    elif case == "image":
        gradient = np.zeros((30, 40, 3), np.float32)
        gradient[..., 0] = np.linspace(0, 1, 40)[None, :]
        gradient[..., 1] = np.linspace(1, 0, 30)[:, None]
        options["background"] = shadow_case.BACKGROUND
        options["background_image"] = gradient
    else:
        options["background"] = shadow_case.BACKGROUND
    settings = mmd_render.RenderSettings(size[0], size[1], supersample=supersample, edges=True, self_shadow=True,
                                         ground_shadow=True, **options)
    renderer = mmd_render_gpu.GpuRenderer([scene], settings)
    if half_float:
        renderer.accum_format = renderer.wgpu.TextureFormat.rgba16float   # float32-blendable の無い PC と同じ形式
        renderer._build_pipelines()
    return renderer, v, n


@gpu
@pytest.mark.parametrize("size,supersample", [((160, 120), 1), ((160, 120), 2), ((150, 90), 3)])
@pytest.mark.parametrize("case", ["colour", "clear", "image"])
@pytest.mark.parametrize("half_float", [False, True])
def test_gpu_mix_matches_the_numpy_mix(size, supersample, case, half_float):
    renderer, v, n = _mix_renderer(size, supersample, case, half_float)
    image, layers = renderer._render([(v, n)], shadow_case.CAMERA, read_layers=True)
    assert layers["ground"] is not None and layers["ground"].any()
    assert layers["accum"] is not None and (layers["accum"][:, 3] < 0.99).any()
    expected = _reference_mix(layers, renderer.settings, renderer.s)
    assert image.shape == expected.shape == (size[1], size[0], 4) and image.dtype == np.uint8
    assert np.abs(image.astype(int) - expected.astype(int)).max() <= 1
    if case == "clear":
        assert (expected[..., 3] == 0).any()   # 何も無い画素は透明のまま


@gpu
def test_gpu_background_image_is_the_same_on_every_frame():
    renderer, v, n = _mix_renderer((160, 120), 2, "image")
    first = renderer.render([(v, n)], shadow_case.CAMERA)
    second = renderer.render([(v, n)], shadow_case.CAMERA)
    assert first.tobytes() == second.tobytes()


@gpu
def test_gpu_fits_checks_the_output_buffer_limit():
    renderer, _v, _n = _mix_renderer((160, 120), 2, "colour")
    real = renderer.adapter

    class Limited:
        def __init__(self, storage):
            self.limits = dict(real.limits)
            self.limits["max-storage-buffer-binding-size"] = storage

    renderer.adapter = Limited(160 * 120 * 4 - 4)
    assert not renderer.fits()
    renderer.adapter = Limited(160 * 120 * 4)
    assert renderer.fits()


@gpu
def test_gpu_reuses_its_working_textures_between_frames(monkeypatch):
    """同じ大きさのコマを続けて描くとき、2 コマ目からは中間のテクスチャ (剥がしの層・深さ・影の地図) を作り直さない。"""
    renderer, v, n = _mix_renderer((160, 120), 2, "colour")
    first = renderer.render([(v, n)], shadow_case.CAMERA)
    made = []
    real = renderer.device.create_texture
    monkeypatch.setattr(renderer.device, "create_texture", lambda **kw: made.append(kw) or real(**kw))
    second = renderer.render([(v, n)], shadow_case.CAMERA)
    assert made == []
    assert first.tobytes() == second.tobytes()
