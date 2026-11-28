"""Windows 版の作る処理で、MMD の「動画に描く」(見せ場を MP4 に描いて画像モードのアドオンに入れる) を作る。

画面は作らず、_build_pack を要る物だけを持つ代わりのオブジェクトで呼ぶ。描く大きさは小さくして速くする。
"""
from __future__ import annotations

import json
import queue
import shutil
import sys
import threading
import wave
import zipfile
from pathlib import Path

import numpy as np
import pytest

import gui_mmd
import video_player_gui as gui
from gui_i18n import Translator
from mvcodec import mmd_video

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mmd_fixture import write_doll  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")
KEYS = [("左腕", 0, (0, 0, 0), (0, 0, 0, 1)), ("左腕", 30, (0, 0, 0), (0, 0, 0.7071068, 0.7071068))]


class _Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class Headless:
    def __init__(self):
        self.tr = Translator("en")
        self.messages = queue.Queue()
        self.keyframe_interval_var = _Var(30)
        self.perceptual_var = _Var(True)
        self.image_combine_var = _Var(False)
        self.namespace_var = _Var("badapple")
        self.image_priority_key, self.image_tier_key = "quality", "2"
        self.cancel_event = threading.Event()
        self.active_processes = set()
        self.process_lock = threading.Lock()

    def __getattr__(self, name):
        return getattr(gui.PackBuilderApp, name).__get__(self)


@pytest.fixture(autouse=True)
def small_and_serial(monkeypatch):
    # 描く大きさを 96x64・10 fps にし、並べて描かない (テストを速く)
    monkeypatch.setitem(mmd_video.RENDER_PRESETS, "mobile", (96, 64, 10))
    monkeypatch.setattr(mmd_video, "default_jobs", lambda *_: 1)


def song(path, seconds=1.5, rate=22050):
    t = np.arange(int(seconds * rate)) / rate
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((np.sin(2 * np.pi * 440 * t) * 8000).astype(np.int16).tobytes())
    return path


def entry(tmp_path, **show):
    pmx, vmd = write_doll(tmp_path, KEYS)
    settings = {**gui_mmd.default_settings(), "pmx": str(pmx), "motion": str(vmd),
                "audio": str(song(tmp_path / "song.wav")), "render_preset": "mobile", "clip_seconds": 1.0,
                **show}
    return {"file_path": str(pmx), "video_id": "doll", "thumb_sec": 0, "motion": str(vmd),
            "glass": gui_mmd.glass_settings(settings)}


def build(app, entries, output):
    gui.PackBuilderApp._build_pack(app, entries, output, "P", "badapple", 16, 9, 10, None, "full", "none", "cpu")
    log = []
    while not app.messages.empty():
        log.append(app.messages.get())
    return [m for m in log if isinstance(m, tuple)][-1], log


def image_videos(archive_path):
    with zipfile.ZipFile(archive_path) as archive:
        names = set(archive.namelist())
        text = archive.read("BP/scripts/image_videos.js").decode("utf-8")
    return names, json.loads("[" + text.split("IMAGE_VIDEOS = [", 1)[1].rsplit("];", 1)[0] + "]")


@needs_ffmpeg
def test_rendered_only_row_builds_an_image_addon_with_the_video(tmp_path):
    output = tmp_path / "out.mcaddon"
    (kind, text), log = build(Headless(), [entry(tmp_path, figure=False, rendered=True)], output)
    assert kind == "success", log
    names, videos = image_videos(output)
    assert [v["id"] for v in videos] == ["doll_video"]
    assert "BP/scripts/frames_doll.js" not in names
    assert (tmp_path / "out_doll.mp4").is_file()


@needs_ffmpeg
def test_figure_and_video_share_one_image_addon(tmp_path):
    output = tmp_path / "out.mcaddon"
    (kind, _), log = build(Headless(), [entry(tmp_path, figure=True, rendered=True)], output)
    assert kind == "success", log
    _, videos = image_videos(output)
    by_id = {v["id"]: v for v in videos}
    assert set(by_id) == {"doll", "doll_video"} and "glass" in by_id["doll"] and "glass" not in by_id["doll_video"]


@needs_ffmpeg
def test_a_failed_render_keeps_the_figure(tmp_path, monkeypatch):
    def broken(*_args, **_kwargs):
        raise mmd_video.RenderError("boom")
    monkeypatch.setattr(mmd_video, "render_video", broken)
    output = tmp_path / "out.mcaddon"
    (kind, text), log = build(Headless(), [entry(tmp_path, figure=True, rendered=True)], output)
    assert kind == "success", log
    _, videos = image_videos(output)
    assert [v["id"] for v in videos] == ["doll"]
    assert "doll_video" in text and "boom" in " ".join(str(m) for m in log)


@needs_ffmpeg
def test_cancel_during_render_stops_the_build(tmp_path, monkeypatch):
    app = Headless()
    original = mmd_video._render_one

    def one_then_cancel(task):
        result = original(task)
        app.cancel_event.set()
        return result
    monkeypatch.setattr(mmd_video, "_render_one", one_then_cancel)
    output = tmp_path / "out.mcaddon"
    (kind, _), log = build(app, [entry(tmp_path, figure=True, rendered=True)], output)
    assert kind == "cancelled", log
    assert not output.exists()


def test_rendered_id_stays_within_the_limit():
    long_id = "a" * 64
    rendered = gui.rendered_video_id(long_id)
    assert len(rendered) == 64 and rendered.endswith("_video") and rendered != long_id
    assert gui.rendered_video_id("doll") == "doll_video"
