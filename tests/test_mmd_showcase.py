"""scripts/make_mmd_showcase.py のオールインワン (前の showcase のブロックの動画 + MMD の 3 つの見せ方) のテスト。

人形のモデル (tests/mmd_fixture.write_doll) と、テストの中で作る小さなブロックの showcase を使う。描く大きさは小さくする。
"""
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import convert_image_mode  # noqa: E402
import make_mmd_showcase  # noqa: E402
import pack_builder  # noqa: E402
import repack_addon  # noqa: E402
from image_mode import pack_check  # noqa: E402
from mmd_fixture import write_doll  # noqa: E402
from mvcodec import mmd_video  # noqa: E402
from test_license_credit import check_credited  # noqa: E402
from test_main_js import make_scene_frames, run_convert  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")
KEYS = [("左腕", 0, (0, 0, 0), (0, 0, 0, 1)), ("左腕", 30, (0, 0, 0), (0, 0, 0.7071068, 0.7071068))]
CREDIT = "mocap.cs.cmu.edu"


def read(path):
    with zipfile.ZipFile(path) as archive:
        return {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}


@pytest.fixture(scope="module")
def showcase(tmp_path_factory):
    """前の showcase (ブロックの動画 1 本 "demo") に MMD を足したオールインワン。作るのが重いので 1 回だけ作る。"""
    tmp = tmp_path_factory.mktemp("showcase")
    make_scene_frames(tmp / "frames")
    run_convert(tmp / "frames", tmp / "demo.js", "--keyframe-interval", "10")
    base = tmp / "base.mcaddon"
    pack_builder.build_addon(base, [{"id": "demo", "title": "Demo", "frames_js": (tmp / "demo.js").read_text(encoding="utf-8"),
                                     "sounds": []}], "Block Video Player Showcase", "showcase")
    pmx, vmd = write_doll(tmp, KEYS)
    out = tmp / "all.mcaddon"
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(mmd_video.RENDER_PRESETS, "mobile", (96, 64, 10))
        patch.setattr(mmd_video, "default_jobs", lambda *_: 1)
        result = make_mmd_showcase.build_showcase(base, pmx, vmd, out, seconds=1.0, render_preset="mobile",
                                                  clip_seconds=1.0, detail="standard", physics="off",
                                                  block_height=16, log=lambda *_: None)
    return base, out, result


@needs_ffmpeg
def test_one_addon_holds_the_old_videos_and_every_mmd_show(showcase):
    base, out, result = showcase
    files = read(out)
    assert result["block_ids"] == ["demo", "mmd"]
    assert sorted(result["image_ids"]) == ["mmd", "mmd_video"]
    assert result["bytes"] == out.stat().st_size
    namespace, videos = convert_image_mode.read_image_videos_js(files["BP_image/scripts/image_videos.js"].decode("utf-8"))
    assert namespace == "showcase_img"
    with zipfile.ZipFile(out) as archive:
        listing = repack_addon.read_listing(archive)
    titles = {v["id"]: v["title"] for v in listing} | {f"img:{v['id']}": v["title"] for v in videos}
    assert titles["mmd"].startswith("MMD") and titles["img:mmd"].startswith("MMD") and titles["img:mmd_video"].startswith("MMD")


@needs_ffmpeg
def test_the_showcase_keeps_the_old_pack_and_ships_no_source_files(showcase):
    base, out, _ = showcase
    files, old = read(out), read(base)
    for name in ("BP/manifest.json", "RP/manifest.json"):
        assert json.loads(files[name])["header"]["uuid"] == json.loads(old[name])["header"]["uuid"]
    assert files["BP/scripts/frames_demo.js"] == old["BP/scripts/frames_demo.js"]
    assert not any(n.lower().endswith((".pmx", ".vmd", ".bvh", ".mp4")) for n in files)
    assert CREDIT in files["BP/credits.txt"].decode("utf-8")
    assert CREDIT in files["BP_image/credits.txt"].decode("utf-8")
    assert pack_check.check_files(pack_check.image_part(files), max_side=convert_image_mode.MAX_SHEET_SIDE) == []


@needs_ffmpeg
def test_every_pack_of_the_showcase_names_its_author(showcase, tmp_path):
    """素材から作ったショーケースも、それを次の版に作り直したものも、4 つのパックすべてに LICENSE.txt と作者。"""
    _, out, _ = showcase
    check_credited(read(out), 4)
    again = tmp_path / "again.mcaddon"
    repack_addon.repack(out, again)
    check_credited(read(again), 4)


@needs_ffmpeg
def test_the_showcase_without_a_base_names_its_author(tmp_path):
    pmx, vmd = write_doll(tmp_path, KEYS)
    out = tmp_path / "figure.mcaddon"
    assert make_mmd_showcase.main(["--pmx", str(pmx), "--bvh", str(vmd), "-o", str(out), "--seconds", "1",
                                   "--detail", "standard", "--physics", "off", "--no-camera"]) == 0
    check_credited(read(out), 2)


@needs_ffmpeg
def test_the_showcase_survives_a_repack(showcase, tmp_path):
    _, out, _ = showcase
    again = tmp_path / "again.mcaddon"
    repack_addon.repack(out, again)
    before, after = read(out), read(again)
    data = [n for n in before if n.startswith("RP_image/textures/") or n.startswith("BP/scripts/frames_")]
    assert data and all(after[n] == before[n] for n in data)
    assert after["BP/credits.txt"] == before["BP/credits.txt"]
    assert pack_check.check_files(pack_check.image_part(after), max_side=convert_image_mode.MAX_SHEET_SIDE) == []


@needs_ffmpeg
def test_the_rendered_clip_frames_the_whole_body_without_the_orbit_camera(tmp_path, monkeypatch):
    """回るカメラ (人物の mmdcamera 用) は、動画に描く見せ場には使わない。近くて見下ろすので、描くと頭が切れた
    (実機の確認、2026-12-01)。描く側はカメラ無しで、全身が入る固定のカメラ (mmd_render.framing_camera) になる。"""
    monkeypatch.setitem(mmd_video.RENDER_PRESETS, "mobile", (96, 64, 10))
    monkeypatch.setattr(mmd_video, "default_jobs", lambda *_: 1)
    cameras = []
    original = mmd_video.render_video

    def spy(job, *args, **kwargs):
        cameras.append(job.camera_motion)
        return original(job, *args, **kwargs)
    monkeypatch.setattr(mmd_video, "render_video", spy)
    make_scene_frames(tmp_path / "frames")
    run_convert(tmp_path / "frames", tmp_path / "demo.js", "--keyframe-interval", "10")
    base = tmp_path / "base.mcaddon"
    pack_builder.build_addon(base, [{"id": "demo", "title": "Demo", "sounds": [],
                                     "frames_js": (tmp_path / "demo.js").read_text(encoding="utf-8")}],
                             "Block Video Player Showcase", "showcase")
    pmx, vmd = write_doll(tmp_path, KEYS)
    out = tmp_path / "all.mcaddon"
    result = make_mmd_showcase.build_showcase(base, pmx, vmd, out, seconds=1.0, render_preset="mobile",
                                              clip_seconds=1.0, detail="standard", physics="off",
                                              block_height=16, log=lambda *_: None)
    assert cameras == [None]
    assert sorted(result["image_ids"]) == ["mmd", "mmd_video"]
    _, videos = convert_image_mode.read_image_videos_js(read(out)["BP_image/scripts/image_videos.js"].decode("utf-8"))
    figure = next(v for v in videos if v["id"] == "mmd")
    assert "camera" in json.dumps(figure)
