"""Windows 版の「プレビュー動画を書き出す」(gui_preview_export): 書き出すものの選び方・出力の名前・画面の答え。"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gui_preview_export as gpe  # noqa: E402
from gui_i18n import Translator  # noqa: E402
from mvcodec.mmd_video import probe_media  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")


@pytest.fixture(scope="module")
def root():
    import tkinter as tk
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk が使えない")
    window.withdraw()
    yield window
    window.destroy()


def test_default_output_sits_next_to_the_addon():
    out = gpe.default_output(Path("C:/out/Pack.mcaddon"), {"kind": "clip", "id": "alicia_video"}, "9:16")
    assert out == Path("C:/out/Pack_alicia_video_9x16.mp4")


def test_labels_tell_the_kinds_apart():
    tr = Translator("en")
    preview = gpe.source_label(tr, {"kind": "preview", "id": "demo"})
    clip = gpe.source_label(tr, {"kind": "clip", "id": "alicia_video"})
    assert "demo" in preview and "alicia_video" in clip and preview != clip.replace("alicia_video", "demo")


def test_a_clip_is_reframed_and_a_blank_credit_is_dropped(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(gpe.preview_video, "reframe_video",
                        lambda source, output, aspect, credit, ffmpeg: calls.append((source, output, aspect, credit)) or output)
    gpe.export_source({"kind": "clip", "id": "c", "path": "c.mp4"}, tmp_path / "o.mp4", aspect="16:9", credit="   ")
    assert calls == [("c.mp4", tmp_path / "o.mp4", "16:9", None)]


@needs_ffmpeg
def test_a_block_video_is_exported_from_its_frames(tmp_path):
    from test_codec_v4 import make_scene_frames, run_convert

    make_scene_frames(tmp_path / "frames")
    data = run_convert(tmp_path / "frames", tmp_path / "scene.js", "--keyframe-interval", "1000")
    source = {"kind": "preview", "id": "scene", "frames_js": (tmp_path / "scene.js").read_text(encoding="utf-8"), "audio": None}
    output = gpe.export_source(source, tmp_path / "scene.mp4", aspect="9:16", credit="BVP")
    info = probe_media(output)
    assert (info["width"], info["height"]) == (1080, 1920)
    assert info["frames"] >= 2
    assert data["width"] > 0


@needs_ffmpeg
def test_a_rendered_clip_is_exported(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=1",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    output = gpe.export_source({"kind": "clip", "id": "c", "path": str(clip)}, tmp_path / "out.mp4", aspect="16:9")
    info = probe_media(output)
    assert (info["width"], info["height"]) == (1920, 1080)


def test_the_dialog_returns_the_choice(root):
    sources = [{"kind": "preview", "id": "demo"}, {"kind": "clip", "id": "alicia_video"}]
    dialog = gpe.ExportDialog(root, Translator("en"), sources)
    assert dialog.aspect.get() == "9:16"
    dialog.source.set(dialog.labels[1])
    dialog.aspect.set("16:9")
    dialog.credit.set("  made with BVP  ")
    dialog._accept()
    assert dialog.result == {"source": sources[1], "aspect": "16:9", "credit": "made with BVP"}


def test_the_export_texts_are_translated():
    import json

    keys = ("export.title", "export.source", "export.source_preview", "export.source_clip", "export.aspect",
            "export.vertical", "export.horizontal", "export.credit", "export.hint", "export.ok", "export.cancel",
            "export.running", "export.done", "export.failed", "export.none", "after.export")
    for path in sorted((ROOT / "locales").glob("*.json")):
        texts = json.loads(path.read_text(encoding="utf-8"))
        missing = [key for key in keys if not texts.get(key)]
        assert not missing, f"{path.name}: {missing}"


@needs_ffmpeg
def test_the_build_remembers_what_can_be_exported(tmp_path, monkeypatch):
    """作り終わったら、書き出せるもの (ブロックモードの動画のプレビューと、MMD を描いた見せ場) を覚えておく。"""
    from mvcodec import mmd_video
    from test_gui_mmd_rendered import Headless, build, entry

    monkeypatch.setitem(mmd_video.RENDER_PRESETS, "mobile", (96, 64, 10))
    monkeypatch.setattr(mmd_video, "default_jobs", lambda *_: 1)
    good = tmp_path / "good.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=64x36:rate=10:duration=1",
                    "-pix_fmt", "yuv420p", str(good)], check=True)
    app = Headless()
    rows = [{"file_path": str(good), "video_id": "good", "thumb_sec": 0}, entry(tmp_path, figure=False, rendered=True)]
    (kind, _), log = build(app, rows, tmp_path / "out.mcaddon")
    assert kind == "success", log
    exports = app.building_exports
    assert [(e["kind"], e["id"]) for e in exports] == [("preview", "good"), ("clip", "doll_video")]
    assert exports[0]["audio"] == str(good) and "FRAME_DATA" in exports[0]["frames_js"]
    assert Path(exports[1]["path"]) == tmp_path / "out_doll.mp4"


def test_exporting_reports_success_and_failure(tmp_path, monkeypatch):
    """書き出しは別のスレッドで行い、できた場所か失敗の理由をログ (messages) に出す。"""
    import queue
    import threading

    import video_player_gui as gui

    class App:
        tr = Translator("en")

        def __init__(self):
            self.messages = queue.Queue()

    def fine(source, output, aspect, credit, ffmpeg):
        Path(output).write_bytes(b"mp4")
        return Path(output)

    monkeypatch.setattr(gpe, "export_source", fine)
    app = App()
    thread = gui.PackBuilderApp._export_in_background(app, {"kind": "clip", "id": "c", "path": "c.mp4"},
                                                      tmp_path / "o.mp4", "9:16", "", "ffmpeg")
    assert isinstance(thread, threading.Thread)
    thread.join(10)
    logged = []
    while not app.messages.empty():
        logged.append(app.messages.get())
    assert all(isinstance(m, str) for m in logged)
    assert str(tmp_path / "o.mp4") in logged[-1]

    def broken(*_args, **_kwargs):
        raise gpe.preview_video.PreviewVideoError("boom")

    monkeypatch.setattr(gpe, "export_source", broken)
    thread = gui.PackBuilderApp._export_in_background(app, {"kind": "clip", "id": "c", "path": "c.mp4"},
                                                      tmp_path / "o2.mp4", "9:16", "", "ffmpeg")
    thread.join(10)
    logged = []
    while not app.messages.empty():
        logged.append(app.messages.get())
    assert "boom" in logged[-1]
