"""出力を変えずに速くする工夫 (設計書 5 章の H1〜H4、計画の Task 0) のテスト。どれも今の出力と同じことを確かめる。"""
import math
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import convert_image_mode as cim  # noqa: E402
import mmd_fixture as fixture  # noqa: E402
from mvcodec import mmd, mmd_physics  # noqa: E402


def _sheets(count=12, size=(1280, 1441)):
    rng = np.random.default_rng(3)
    sheets = []
    for n in range(count):
        base = np.zeros((size[1], size[0], 3), np.uint8)
        base[..., n % 3] = 40 + n * 15
        # 模様 (PNG と JPEG の大きさが絵ごとに違うように)
        # (強い乱数の模様は、Pillow の JPEG の optimize が「Suspension not allowed here」で書けないので避ける)
        y, x = np.mgrid[0:size[1], 0:size[0]]
        base[..., (n + 1) % 3] = ((x * (n + 1) + y * 3) % 256).astype(np.uint8)
        base[::9 + n, ::5] = rng.integers(0, 256, 3, dtype=np.uint8)
        sheets.append(Image.fromarray(base))
    return sheets


# --- H1: シートの書き出しをスレッドで並べる ---

@pytest.mark.parametrize("fmt", ["png", "jpeg"])
def test_encode_sheets_matches_sheet_file_in_order(fmt):
    sheets = _sheets()
    expected = [cim.sheet_file(s, fmt, False, 90) for s in sheets]
    assert cim.encode_sheets(sheets, fmt, False, 90) == expected
    assert cim.encode_sheets(sheets, fmt, False, 90, workers=1) == expected


def test_encode_sheets_of_nothing_is_empty():
    assert cim.encode_sheets([], "png", False, 90) == []


def test_image_mode_pack_bytes_do_not_change(tmp_path, monkeypatch):
    """シートを 1 本で書いても 8 本で書いても、アドオンの中身 (名前・順・バイト列) が同じ。"""
    import shutil
    import subprocess
    import zipfile

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("ffmpeg が必要")
    video = tmp_path / "moving.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=3", "-pix_fmt", "yuv420p",
                    str(video)], check=True)
    monkeypatch.setattr(cim, "build_manifest_version", lambda: [6, 1000, 0])

    def build(workers, name):
        monkeypatch.setattr(cim, "SHEET_WORKERS", workers)
        out = tmp_path / name
        assert cim.main([str(video), "--output", str(out), "--width", "160", "--height", "90", "--fps", "24",
                         "--max-sheet", "512"]) == 0
        with zipfile.ZipFile(out) as z:
            return [(i.filename, z.read(i.filename)) for i in z.infolist()]

    one, eight = build(1, "one.mcaddon"), build(8, "eight.mcaddon")
    assert sum(1 for name, _ in one if "/sheet_" in name) > 1
    assert one == eight


# --- H2: 物理の np.cross を同じ式の書き下し (cross3) にする ---

def test_cross3_is_bit_identical_to_np_cross():
    rng = np.random.default_rng(5)
    a = rng.normal(size=(1000, 3)) * 10.0 ** rng.integers(-6, 7, size=(1000, 1))
    b = rng.normal(size=(1000, 3))
    a[:5] = [[0.0, -0.0, 1.0], [-0.0, 0.0, 0.0], [1e300, 1e-300, -1e300], [np.inf, 1.0, 0.0], [3.0, 4.0, 5.0]]
    with np.errstate(invalid="ignore", over="ignore"):
        pairs = [(a, b), (a[0], b), (a, b[3]), (a[7], b[9]), (a.astype(np.float32), b.astype(np.float32)),
                 (a.astype(np.float32), b), ([1, 2, 3], [4, 5, 6])]
        for x, y in pairs:
            expected, got = np.cross(x, y), mmd_physics.cross3(x, y)
            assert got.dtype == expected.dtype and got.shape == expected.shape
            assert got.tobytes() == expected.tobytes()


@pytest.mark.parametrize("preset", ["light", "standard"])
def test_physics_pose_is_bit_identical_with_cross3(tmp_path, monkeypatch, preset):
    angle = math.radians(35)
    keys = [("上半身", 0, (0, 0, 0), (0, 0, 0, 1)), ("上半身", 30, (0, 0, 0), (math.sin(angle), 0, 0, math.cos(angle))),
            ("上半身", 60, (0, 0, 0), (0, 0, 0, 1))]
    pmx, vmd = fixture.write_doll(tmp_path, keys, extras=True)
    model, tracks = mmd.read_pmx(pmx), mmd.read_vmd(vmd)
    frames = np.arange(0, 60)
    new = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, preset)
    monkeypatch.setattr(mmd_physics, "cross3", np.cross)
    old = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, preset)
    assert new.tobytes() == old.tobytes()


# --- H3: 作り直しで、ボクセル数が同じなら部品とボーンを使い回し、板の画素の表面だけ作り直す ---

DOLL_DANCE = [("左腕", 0, (0, 0, 0), (0, 0, 0, 1)), ("左腕", 30, (0, 0, 0), (0, 0, math.sin(math.pi / 4), math.cos(math.pi / 4))),
              ("センター", 0, (0, 0, 0), (0, 0, 0, 1)), ("センター", 30, (0, 2, 1), (0, 0, 0, 1))]
MOUTH = [("あ", 0, 0.0), ("あ", 10, 1.0), ("あ", 20, 0.0)]


def _canon(value):
    """比べるための形: 配列と画像はバイト列、dataclass と dict と列は中身を順に。"""
    import dataclasses
    if isinstance(value, np.ndarray):
        return ("nd", value.dtype.str, value.shape, value.tobytes())
    if isinstance(value, Image.Image):
        return ("img", value.mode, value.size, value.tobytes())
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return (type(value).__name__,) + tuple((f.name, _canon(getattr(value, f.name)))
                                              for f in dataclasses.fields(value))
    if isinstance(value, dict):
        return ("dict",) + tuple((k, _canon(v)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return ("seq",) + tuple(_canon(v) for v in value)
    if isinstance(value, float) and math.isnan(value):
        return ("nan",)
    return value


@pytest.mark.parametrize("start, texels", [(2, 1), (1, 2), (2, 3)])
def test_with_texels_equals_build_rig_with_those_texels(tmp_path, start, texels):
    from image_mode import rig
    pmx, vmd = fixture.write_doll(tmp_path, DOLL_DANCE)
    model, materials = rig.load_model(pmx)
    tracks = mmd.read_vmd(vmd)
    first = rig.build_rig(model, materials, [tracks], voxels=32, texels=start)
    expected = rig.build_rig(model, materials, [tracks], voxels=32, texels=texels)
    assert _canon(rig.with_texels(first, model, materials, texels)) == _canon(expected)
    # 元の Rig は変わらない
    assert _canon(first) == _canon(rig.build_rig(model, materials, [tracks], voxels=32, texels=start))


def test_build_patches_does_not_change_the_rig(tmp_path):
    from image_mode import rig, rig_face
    pmx, vmd = fixture.write_doll(tmp_path, DOLL_DANCE, morphs=MOUTH, extras=True)
    model, materials = rig.load_model(pmx)
    built = rig.build_rig(model, materials, [], voxels=48)
    before = _canon(built)
    rig_face.build_patches(built, model, materials, rig_face.merged_morph_tracks(vmd), np.arange(0, 21), states=4,
                           log=lambda _t: None)
    assert _canon(built) == before


def test_mmd_figure_retry_builds_the_rig_once_and_keeps_the_output(tmp_path, monkeypatch):
    from image_mode import rig, rig_anim
    pmx, vmd = fixture.write_doll(tmp_path, DOLL_DANCE, morphs=MOUTH, extras=True)
    quiet = lambda *_a: None  # noqa: E731
    # 32 ボクセル・板の画素 2×2 は幅 100 のシートに入らず、1×1 なら入る (test_image_rig_anim と同じ)
    dance = rig_anim.PosedDance(pmx, vmd, log=quiet)
    expected = rig_anim.figure_from_dance(dance, identifier="animation.t.d", figure_blocks=3, voxels=32, texels=1,
                                          max_sheet=100, log=quiet)
    calls = []
    real = rig.build_rig
    monkeypatch.setattr(rig, "build_rig", lambda *a, **k: calls.append(k.get("texels")) or real(*a, **k))
    figure = rig_anim.mmd_figure(pmx, vmd, identifier="animation.t.d", figure_blocks=3, voxels=32, texels=2,
                                 max_sheet=100, log=quiet)
    assert figure.pop("resolution") == {"voxels": 32, "texels": 1, "requested": [32, 2]}
    assert len(calls) == 1
    assert _canon(figure) == _canon(expected)


# --- H4: 場面の切れ目の計算で、コマごとの特徴 (画素・ヒストグラム・輪郭) を 1 回だけ作る ---

def _old_scene_score(a, b):
    """v6.46.0 の convert.scene_score をそのまま写したもの。"""
    a = a.astype(np.float32)
    b = b.astype(np.float32)
    sad = np.abs(a - b).mean()
    hist_a, _ = np.histogram(a, bins=32, range=(0, 256))
    hist_b, _ = np.histogram(b, bins=32, range=(0, 256))
    hist_diff = np.abs(hist_a - hist_b).sum() / a.size * 255.0
    if min(a.shape[:2]) < 2:
        edge_diff = 0.0
    else:
        gx_a, gy_a = np.gradient(a.mean(axis=2))
        gx_b, gy_b = np.gradient(b.mean(axis=2))
        edge_diff = np.abs(np.sqrt(gx_a**2 + gy_a**2) - np.sqrt(gx_b**2 + gy_b**2)).mean()
    return 0.5 * sad + 0.3 * hist_diff + 0.2 * edge_diff


@pytest.mark.parametrize("shape", [(8, 8, 3), (72, 128, 3), (1, 5, 3), (5, 1, 3)])
def test_scene_score_features_match_the_old_scene_score(shape):
    import convert
    rng = np.random.default_rng(11)
    frames = [rng.integers(0, 256, size=shape, dtype=np.uint8) for _ in range(50)]
    frames[3] = np.zeros(shape, np.uint8)
    frames[4] = np.full(shape, 255, np.uint8)
    features = [convert.scene_features(f) for f in frames]
    new = [convert.scene_score_features(features[i], features[i - 1]) for i in range(1, 50)]
    old = [_old_scene_score(frames[i], frames[i - 1]) for i in range(1, 50)]
    assert new == old
    assert [convert.scene_score(frames[i], frames[i - 1]) for i in range(1, 50)] == old


def test_scene_features_work_where_bincount_takes_only_32_bit_indexes(monkeypatch):
    """ブラウザ版 (Pyodide) は 32 ビットなので、np.bincount は int32 に安全に直せる型しか受け取らない。"""
    import convert
    real_bincount = np.bincount

    def wasm32_bincount(x, *args, **kwargs):
        x = np.asarray(x)
        if not np.can_cast(x.dtype, np.int32, "safe"):
            raise TypeError(f"Cannot cast array data from dtype('{x.dtype}') to dtype('int32') according to the rule 'safe'")
        return real_bincount(x, *args, **kwargs)

    monkeypatch.setattr(convert.np, "bincount", wasm32_bincount)
    frame = np.arange(8 * 8 * 3, dtype=np.uint8).reshape(8, 8, 3)
    hist = convert.scene_features(frame).hist
    assert hist.sum() == frame.size
    assert len(hist) == 32


def _old_analyze_gops(frames, palette_for_gop=None):
    import convert
    boundaries, palettes, samples, first_frame, prev, count = [0], [], [], None, None, 0
    for i, frame in enumerate(frames):
        if prev is not None:
            since = i - boundaries[-1]
            is_cut = _old_scene_score(frame, prev) > convert.SCENE_CUT_THRESHOLD and since >= convert.MIN_GOP_SIZE
            if is_cut or since >= convert.MAX_GOP_SIZE:
                if palette_for_gop is not None and first_frame is not None:
                    palettes.append(palette_for_gop(samples, first_frame))
                boundaries.append(i)
                samples, first_frame = [], None
        if first_frame is None:
            first_frame = frame
        if palette_for_gop is not None:
            offset = i - boundaries[-1]
            if offset % convert.AUTO_PALETTE_SAMPLE_STRIDE == 0 and len(samples) < convert.AUTO_PALETTE_MAX_SAMPLES:
                samples.append(frame)
        prev = frame
        count = i + 1
    if count == 0:
        return [0], []
    if palette_for_gop is not None and first_frame is not None:
        palettes.append(palette_for_gop(samples, first_frame))
    boundaries.append(count)
    return boundaries, palettes


def test_analyze_gops_boundaries_do_not_change():
    import convert
    rng = np.random.default_rng(3)
    frames = []
    for scene, length in enumerate([40, 7, 25, 300]):
        base = rng.integers(0, 256, size=(36, 64, 3)).astype(np.int16)
        for _ in range(length):
            frames.append(np.clip(base + rng.integers(-6, 7, size=base.shape), 0, 255).astype(np.uint8))
    marker = lambda samples, first: (len(samples), int(first.sum()))  # noqa: E731
    expected = _old_analyze_gops(frames, marker)
    assert len(expected[0]) >= 4
    assert convert.analyze_gops(iter(frames), marker) == expected
    assert convert.analyze_gops(frames) == (expected[0], [])


def test_analyze_gops_makes_the_features_once_per_frame(monkeypatch):
    import convert
    frames = [np.full((8, 8, 3), v, np.uint8) for v in range(20)]
    calls = []
    real = convert.scene_features
    monkeypatch.setattr(convert, "scene_features", lambda f: calls.append(1) or real(f))
    convert.analyze_gops(frames)
    assert len(calls) == 20
