"""変換が「段階・済んだ数・全体」を知らせること (convert.STAGE_HOOK と機械用の行、画像モード・MMD・プレビューの progress)。

知らせるだけで、出力 (frames_*.js・アドオン) と、単体で使うときの表示は変わらない。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import convert  # noqa: E402
from test_codec_v4 import make_scene_frames, run_convert  # noqa: E402


def cli(tmp_path, name, *extra, **env):
    out = tmp_path / f"{name}.js"
    result = subprocess.run(
        [sys.executable, str(ROOT / "convert.py"), "--frames-dir", str(tmp_path / "frames"), "--output", str(out),
         "--width", "32", "--height", "18", "--fps", "10", "--device", "cpu", "--threads", "2", "--lang", "en", *extra],
        capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1", **env}, timeout=120)
    assert result.returncode == 0, result.stderr
    return out, result.stdout


def notes(stdout):
    return [json.loads(line[len(convert.STAGE_LINE_PREFIX):]) for line in stdout.splitlines()
            if line.startswith(convert.STAGE_LINE_PREFIX)]


@pytest.mark.parametrize("palette", ["auto", "full"])
def test_the_hook_sees_every_stage_to_the_end(tmp_path, monkeypatch, palette):
    make_scene_frames(tmp_path / "frames")
    calls = []
    monkeypatch.setattr(convert, "STAGE_HOOK", lambda *args: calls.append(args))
    run_convert(tmp_path / "frames", tmp_path / "out.js", "--palette", palette)
    total = len(list((tmp_path / "frames").iterdir()))
    stages = [stage for stage, *_ in calls]
    assert stages == sorted(stages)  # analyze がすべて済んでから convert
    analyze = [c for c in calls if c[0] == "analyze"]
    assert analyze[0] == ("analyze", 0, None) and analyze[-1] == ("analyze", total, total)
    converted = [c for c in calls if c[0] == "convert"]
    assert converted[0] == ("convert", 0, total) and converted[-1] == ("convert", total, total)
    for group in (analyze, converted):
        done = [c[1] for c in group]
        assert done == sorted(done)


def test_machine_lines_only_when_the_gui_asks(tmp_path):
    make_scene_frames(tmp_path / "frames")
    plain, plain_text = cli(tmp_path, "plain")
    asked, asked_text = cli(tmp_path, "asked", **{convert.STAGE_ENV: "1"})
    assert notes(plain_text) == []
    lines = notes(asked_text)
    assert lines[0] == {"stage": "analyze", "done": 0, "total": None, "device": "cpu"}
    assert lines[-1]["stage"] == "convert" and lines[-1]["done"] == lines[-1]["total"]
    assert plain.read_bytes() == asked.read_bytes()

    def words(text):  # 速さと大きさの数は毎回違うので、文の形だけを比べる
        return [line.split(":")[0] for line in text.splitlines() if not line.startswith(convert.STAGE_LINE_PREFIX)]
    assert words(plain_text) == words(asked_text)


def test_vox_reports_its_frames(tmp_path, monkeypatch):
    from mvcodec.volume import write_vox

    palette = np.zeros((256, 4), np.uint8)
    palette[0] = (230, 40, 40, 255)
    models = [((8, 3, 4), np.array([[x, y, z, 1] for x in range(t, t + 3) for y in range(3) for z in range(4)], np.uint8))
              for t in range(5)]
    (tmp_path / "walk.vox").write_bytes(write_vox(models, palette))
    calls = []
    monkeypatch.setattr(convert, "STAGE_HOOK", lambda *args: calls.append(args))
    assert convert.main(["--input-vox", str(tmp_path / "walk.vox"), "--mode", "vox", "--output", str(tmp_path / "vox.js"),
                         "--fps", "10", "--palette", "full", "--device", "cpu"]) == 0
    assert calls[0] == ("convert", 0, 5) and calls[-1] == ("convert", 5, 5)


def test_image_mode_reports_frames_and_sheets(tmp_path):
    import convert_image_mode as cim

    def source(video_id, count):
        rng = np.random.default_rng(count)
        return {"id": video_id, "title": video_id, "fps": 10, "audio": None,
                "frames": iter(rng.integers(0, 255, (count, 18, 32, 3), np.uint8))}

    def build(progress=None):
        files, _ = cim.build_files([source("a", 7), source("b", 4)], width=32, height=18, methods=["a"], namespace="ns",
                                   pack_name="P", log=lambda _t: None, max_sheet=64, **({"progress": progress} if progress else {}))
        return {k: v for k, v in files.items() if "manifest" not in k}

    calls = []
    assert build(lambda phase, amount: calls.append((phase, amount))) == build()
    assert sum(n for phase, n in calls if phase == "frames") == 11
    assert sum(n for phase, n in calls if phase == "sheets") == 11  # シートの分もコマの数で数える
    phases = [phase for phase, _ in calls]
    assert phases == sorted(phases)


def test_mmd_reports_the_poses_and_the_voxels(tmp_path):
    from mmd_fixture import write_doll
    from mvcodec.mmd import mmd_to_vox

    keys = [("左腕", 0, (0, 0, 0), (0, 0, 0, 1)), ("左腕", 30, (0, 0, 0), (0, 0, 0.7071068, 0.7071068))]
    pmx, vmd = write_doll(tmp_path, keys)
    poses, voxels = [], []
    mmd_to_vox(pmx, vmd, tmp_path / "a.vox", height=12, fps=10, progress=lambda *a: poses.append(a),
               voxel_progress=lambda *a: voxels.append(a))
    mmd_to_vox(pmx, vmd, tmp_path / "b.vox", height=12, fps=10)
    assert (tmp_path / "a.vox").read_bytes() == (tmp_path / "b.vox").read_bytes()
    assert poses[-1][0] == poses[-1][1] == len(poses) and voxels[-1] == poses[-1] and len(voxels) == len(poses)


def test_a_figure_reports_its_poses(tmp_path):
    """ガラスケースの人物は、時間の大半が踊りの姿勢の計算なので、そのコマの数を知らせる。作ったものは同じ。"""
    from image_mode import rig_anim
    from mmd_fixture import write_doll

    keys = [("左腕", 0, (0, 0, 0), (0, 0, 0, 1)), ("左腕", 30, (0, 0, 0), (0, 0, 0.7071068, 0.7071068))]
    pmx, vmd = write_doll(tmp_path, keys)
    for build, options in ((rig_anim.mmd_figure, {"voxels": 16}), (rig_anim.mesh_figure, {"sheet": 512})):
        calls = []
        common = {"identifier": "animation.x", "figure_blocks": 2.0, "log": lambda *_: None, **options}
        figure = build(pmx, vmd, progress=lambda *a: calls.append(a), **common)
        assert calls == [(n, len(calls)) for n in range(1, len(calls) + 1)] and len(calls) == 31
        assert figure["rig"]["animation"] == build(pmx, vmd, **common)["rig"]["animation"]


def test_the_rendered_dance_reports_its_poses_and_its_frames(tmp_path):
    from mvcodec import mmd_video
    from test_mmd_render import _job

    calls = []
    report = mmd_video.render_video(_job(tmp_path, seconds=0.5), log=lambda *_: None, progress=lambda *a: calls.append(a))
    phases = [call[0] for call in calls]
    assert phases == sorted(phases, reverse=True) and set(phases) == {"pose", "frames"}
    assert [c for c in calls if c[0] == "frames"][-1] == ("frames", report["frames"], report["frames"])
    poses = [c for c in calls if c[0] == "pose"]
    assert poses[-1][1] == poses[-1][2] == len(poses)


def test_preview_gifs_report_all_the_frames(tmp_path):
    from mvcodec.preview import write_preview_gifs

    make_scene_frames(tmp_path / "frames")
    run_convert(tmp_path / "frames", tmp_path / "out.js")
    text = (tmp_path / "out.js").read_text(encoding="utf-8")
    total = len(list((tmp_path / "frames").iterdir()))
    calls = []
    videos = [{"id": "a", "frames_js": text}, {"id": "bg", "frames_js": text, "hidden": True}, {"id": "b", "frames_js": text}]
    write_preview_gifs(tmp_path / "x.mcaddon", videos, progress=lambda *a: calls.append(a))
    assert calls[-1] == (2 * total, 2 * total)
    assert [d for d, _ in calls] == sorted(d for d, _ in calls)
