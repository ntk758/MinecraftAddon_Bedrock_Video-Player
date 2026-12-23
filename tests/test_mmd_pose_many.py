"""全コマの姿勢をまとめて計算する (Poser.pose_many・simulate(batched=True)・--pose batched) のテスト。

まとめた計算は、コマごとの Poser.pose と同じ式を同じ順で行うので、値は丸めの差だけ違う。
"""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mmd_fixture as fixture  # noqa: E402
from mvcodec import mmd  # noqa: E402

S45, C45 = math.sin(math.pi / 4), math.cos(math.pi / 4)
# 左腕を上げ、左足 IK を上げて膝を曲げ、センターを動かす (tests/test_mmd.py の人形と同じ)
IK_DANCE = [("左腕", 0, (0, 0, 0), (0, 0, 0, 1)), ("左腕", 30, (0, 0, 0), (0, 0, S45, C45)),
            ("左足ＩＫ", 0, (0, 0, 0), (0, 0, 0, 1)), ("左足ＩＫ", 30, (0, 3, -1), (0, 0, 0, 1)),
            ("センター", 0, (0, 0, 0), (0, 0, 0, 1)), ("センター", 30, (0, 2, 1), (0, 0, 0, 1))]


def per_frame(poser, tracks, frames, offsets=None, use_ik=True):
    return np.stack([poser.pose(tracks, float(f), bone_offsets=None if offsets is None else offsets[i], use_ik=use_ik)
                     for i, f in enumerate(frames)])


def load(tmp_path, keys=IK_DANCE, extras=False):
    pmx, vmd = fixture.write_doll(tmp_path, keys, extras=extras)
    model = mmd.read_pmx(pmx)
    return model, mmd.Poser(model), mmd.read_vmd(vmd)


def test_pose_many_matches_pose_with_ik(tmp_path):
    _model, poser, tracks = load(tmp_path)
    frames = np.arange(0, 61, 1.5)
    out = poser.pose_many(tracks, frames)
    assert out.shape == (len(frames), poser.count, 4, 4) and out.dtype == np.float64
    assert np.abs(out - per_frame(poser, tracks, frames)).max() < 1e-5


def test_pose_many_matches_pose_after_the_last_key(tmp_path):
    _model, poser, tracks = load(tmp_path)
    frames = np.array([0.0, 30.0, 45.0, 90.0])
    assert np.abs(poser.pose_many(tracks, frames) - per_frame(poser, tracks, frames)).max() < 1e-5


def test_pose_many_applies_bone_morph_offsets(tmp_path):
    model, poser, tracks = load(tmp_path, extras=True)
    frames = np.arange(0, 31, 3.0)
    offsets = [mmd.morph_bone_offsets(model, {"うなずき": w}) for w in np.linspace(0, 1, len(frames))]
    offsets[2] = None
    got = poser.pose_many(tracks, frames, bone_offsets=offsets)
    assert np.abs(got - per_frame(poser, tracks, frames, offsets)).max() < 1e-5


def test_pose_many_without_tracks_is_the_rest_pose(tmp_path):
    _model, poser, _tracks = load(tmp_path)
    out = poser.pose_many({}, np.array([0.0, 10.0]))
    assert np.allclose(out, np.broadcast_to(np.eye(4), out.shape))


def test_pose_many_without_ik_matches_pose_without_ik(tmp_path):
    _model, poser, tracks = load(tmp_path)
    frames = np.arange(0, 40, 2.0)
    got = poser.pose_many(tracks, frames, use_ik=False)
    assert np.abs(got - per_frame(poser, tracks, frames, use_ik=False)).max() < 1e-5


def test_pose_many_of_no_frames_is_empty(tmp_path):
    _model, poser, tracks = load(tmp_path)
    assert poser.pose_many(tracks, np.array([])).shape == (0, poser.count, 4, 4)


# --- Task 2: 物理ありの姿勢の前半 (物理の前のボーン) をまとめる: simulate(batched=True) ---

REFERENCE = Path(__file__).resolve().parent / "data" / "pose_doll_reference.npz"


def physics_doll(tmp_path):
    model, _poser, tracks = load(tmp_path, extras=True)
    frames = np.arange(0, 60, 1.0)
    offsets = [mmd.morph_bone_offsets(model, {"うなずき": w}) for w in np.linspace(0, 1, len(frames))]
    return model, tracks, frames, offsets


@pytest.mark.parametrize("preset", ["standard", "light"])
def test_simulate_batched_matches_sequential(tmp_path, preset):
    from mvcodec import mmd_physics
    model, tracks, frames, _offsets = physics_doll(tmp_path)
    a = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, preset)
    b = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, preset, batched=True)
    assert b.shape == a.shape and b.dtype == a.dtype
    assert np.abs(a - b).max() < 1e-4


def test_simulate_batched_with_bone_morphs_matches(tmp_path):
    from mvcodec import mmd_physics
    model, tracks, frames, offsets = physics_doll(tmp_path)
    morph = lambda f: offsets[int(f)]  # noqa: E731
    a = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, "standard", morph_bones=morph)
    b = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, "standard", morph_bones=morph, batched=True)
    assert np.abs(a - b).max() < 1e-4


def test_simulate_batched_without_physics_matches(tmp_path):
    from mvcodec import mmd_physics
    model, tracks, frames, _offsets = physics_doll(tmp_path)
    a = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, None)
    b = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, None, batched=True)
    assert np.abs(a - b).max() < 1e-5


def test_simulate_batched_reports_progress_like_sequential(tmp_path):
    from mvcodec import mmd_physics
    model, tracks, frames, _offsets = physics_doll(tmp_path)
    calls = []
    mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, "standard", batched=True,
                         progress=lambda done, total: calls.append((done, total)))
    assert calls == [(n, len(frames)) for n in range(1, len(frames) + 1)]


def test_sequential_pose_is_unchanged(tmp_path):
    """既定の経路 (コマごとの Poser.pose と simulate) は、書き直す前と同じ (参照はこのテストを書いたときに保存)。
    参照はこの PC で保存したもので、CPU や BLAS の計算の道すじが違うと最後の桁がずれる
    (例: OPENBLAS_CORETYPE=Sandybridge で 3.6e-15)。そのずれだけを許し、計算が変わったことは見逃さない幅で比べる。
    物理の参照は、2026-12-07 の物理の修正 (小さい剛体の回りやすさの下限) で変わった髪の分を 2026-12-23 に保存し直した。"""
    from mvcodec import mmd_physics
    model, tracks, frames, offsets = physics_doll(tmp_path)
    reference = np.load(REFERENCE)
    plain = per_frame(mmd.Poser(model), tracks, frames, offsets)
    assert plain.dtype == reference["plain"].dtype
    plain_diff = np.abs(plain - reference["plain"]).max()
    assert plain_diff < 1e-9, plain_diff
    physics = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, "standard",
                                   morph_bones=lambda f: offsets[int(f)])
    assert physics.dtype == reference["physics"].dtype
    physics_diff = np.abs(physics - reference["physics"]).max()
    assert physics_diff < 1e-4, physics_diff
    # 物理が実際に効いている (参照が物理なしと同じなら、この確かめは意味が無い)
    assert np.abs(reference["physics"] - reference["plain"].astype(np.float32)).max() > 1e-3


def test_simulate_batched_in_small_chunks_matches(tmp_path, monkeypatch):
    """コマを POSE_CHUNK ずつに分けても、つなぎ目で物理と姿勢が途切れない。"""
    from mvcodec import mmd_physics
    model, tracks, frames, offsets = physics_doll(tmp_path)
    morph = lambda f: offsets[int(f)]  # noqa: E731
    whole = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, "standard", morph_bones=morph, batched=True)
    monkeypatch.setattr(mmd_physics, "POSE_CHUNK", 7)
    chunked = mmd_physics.simulate(model, mmd.Poser(model), tracks, frames, "standard", morph_bones=morph, batched=True)
    assert np.abs(whole - chunked).max() < 1e-5


# --- Task 3: --pose batched (rig_anim.PosedDance・mmd_figure・convert_image_mode) ---

@pytest.mark.parametrize("physics", [None, "standard"])
def test_posed_dance_batched_matches_sequential(tmp_path, physics):
    from image_mode import rig_anim
    pmx, vmd = fixture.write_doll(tmp_path, IK_DANCE, morphs=[("うなずき", 0, 0.0), ("うなずき", 30, 1.0)], extras=True)
    a = rig_anim.PosedDance(pmx, vmd, seconds=2, log=lambda *_: None, physics=physics)
    b = rig_anim.PosedDance(pmx, vmd, seconds=2, log=lambda *_: None, physics=physics, batched=True)
    assert a.skins.shape == b.skins.shape and a.skins.dtype == b.skins.dtype
    assert np.abs(a.skins - b.skins).max() < 1e-4


def test_pose_song_batched_matches_sequential(tmp_path):
    from image_mode import rig_anim
    _model, poser, tracks = load(tmp_path)
    frames = np.arange(0, 61, 1.0)
    calls = []
    a = rig_anim.pose_song(poser, tracks, frames)
    b = rig_anim.pose_song(poser, tracks, frames, progress=lambda n, t: calls.append((n, t)), batched=True)
    assert b.dtype == np.float32 and np.abs(a - b).max() < 1e-5
    assert calls[-1] == (len(frames), len(frames))


def test_convert_image_mode_pose_flag_defaults_to_sequential():
    import convert_image_mode
    assert convert_image_mode.parse_args(["x.pmx"]).pose == "sequential"
    assert convert_image_mode.parse_args(["x.pmx", "--pose", "batched"]).pose == "batched"
    with pytest.raises(SystemExit):
        convert_image_mode.parse_args(["x.pmx", "--pose", "fast"])


def test_figure_with_batched_pose_has_the_same_shape(tmp_path):
    from image_mode import rig_anim
    pmx, vmd = fixture.write_doll(tmp_path, IK_DANCE)
    common = dict(identifier="animation.t.d", figure_blocks=3, voxels=32, texels=1, max_sheet=1024, log=lambda *_: None)
    a = rig_anim.mmd_figure(pmx, vmd, **common)
    b = rig_anim.mmd_figure(pmx, vmd, batched=True, **common)
    for key in ("quads", "bones", "sheet_width", "sheet_height", "size_blocks", "resolution"):
        assert a[key] == b[key], key
    assert a["rig"]["bones"] == b["rig"]["bones"] and a["rig"]["seconds"] == b["rig"]["seconds"]
    assert [s.size for s in a["sheets"]] == [s.size for s in b["sheets"]]


def test_mmd_glass_entry_passes_the_pose_option(tmp_path, monkeypatch):
    import convert_image_mode
    from image_mode import rig_anim
    seen = []
    monkeypatch.setattr(rig_anim, "mmd_figure", lambda *a, **k: seen.append(k.get("batched")) or {"rig": {}})
    pmx, vmd = fixture.write_doll(tmp_path, IK_DANCE)
    for flag, expected in (("sequential", False), ("batched", True)):
        args = convert_image_mode.parse_args([str(pmx), "--motion", str(vmd), "--pose", flag])
        convert_image_mode.mmd_glass_entry(Path(pmx), "doll", "doll", args, tmp_path, log=lambda *_: None, motion=vmd)
    assert seen == [False, True]
