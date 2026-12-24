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
def test_a_rendered_clip_keeps_its_fps_and_the_model_name(tmp_path):
    """描いた見せ場は、描いた fps のまま画像モードのアドオンに入れる (前は画像モードの 30 fps に直し、mobile の 24 fps の
    見せ場のコマが増えて、見込みと合わなかった)。題名はモデルの名前 (前は出力の名前から「out_doll」になっていた)。
    v6.43.0 の総合テスト。"""
    output = tmp_path / "out.mcaddon"
    (kind, _), log = build(Headless(), [entry(tmp_path, figure=False, rendered=True)], output)
    assert kind == "success", log
    _, videos = image_videos(output)
    assert [(v["fps"], v["title"]) for v in videos] == [(10, "doll")]


@needs_ffmpeg
def test_figure_and_video_share_one_image_addon(tmp_path):
    output = tmp_path / "out.mcaddon"
    (kind, _), log = build(Headless(), [entry(tmp_path, figure=True, rendered=True)], output)
    assert kind == "success", log
    _, videos = image_videos(output)
    by_id = {v["id"]: v for v in videos}
    assert set(by_id) == {"doll", "doll_video"} and "glass" in by_id["doll"] and "glass" not in by_id["doll_video"]


@needs_ffmpeg
def test_an_image_only_build_tells_the_image_mode_commands(tmp_path):
    """画像モードのアドオンだけを作ったときは、できたときの文と案内を /<接頭辞>_img: のコマンドにする (#221)。"""
    output = tmp_path / "out.mcaddon"
    app = Headless()
    (kind, text), log = build(app, [entry(tmp_path, figure=True, rendered=False, block=False)], output)
    assert kind == "success", log
    assert "/badapple_img:setup" in text
    assert "/badapple:" not in text
    app.last_output, app.last_guide = output, app.building_guide
    guide = gui.PackBuilderApp.play_guide_text(app)
    assert "/badapple_img:play doll" in guide
    assert "/badapple:" not in guide


def test_an_image_only_build_reports_why_it_failed(tmp_path, monkeypatch):
    """画像モードのアドオンだけを作るとき、失敗したら本当の理由を伝える (前は「画像モードでは作れる動画がありません」)。"""
    import convert_image_mode

    def broken(*_args, **_kwargs):
        raise ValueError("the model is broken")

    monkeypatch.setattr(convert_image_mode, "build", broken)
    (kind, text), log = build(Headless(), [entry(tmp_path, figure=True, rendered=False, block=False)],
                              tmp_path / "out.mcaddon")
    assert kind == "error" and "the model is broken" in text, log


@needs_ffmpeg
def test_a_failed_image_addon_is_told_in_the_finish_message(tmp_path, monkeypatch):
    """ブロックモードはできて画像モードだけ失敗したとき、できたときの知らせにも書く (前は処理ログの途中だけ)。"""
    import convert_image_mode

    def broken(*_args, **_kwargs):
        raise ValueError("the model is broken")

    monkeypatch.setattr(convert_image_mode, "build", broken)
    app = Headless()
    (kind, text), log = build(app, [entry(tmp_path, figure=True, rendered=False, block=True)], tmp_path / "out.mcaddon")
    assert kind == "success" and "the model is broken" in text and "badapple_img" not in text, log
    assert app.building_guide["extra"] == []
    # 次の作成には持ち越さない
    (_, text), _ = build(app, [entry(tmp_path, figure=False, rendered=False, block=True)], tmp_path / "out.mcaddon")
    assert "the model is broken" not in text


@needs_ffmpeg
@pytest.mark.parametrize("combine", [False, True])
def test_a_build_with_both_modes_tells_both_commands(tmp_path, combine):
    """ブロックモードと画像モードの両方を作ったら、画像モードのコマンドも知らせと案内に出す (前は処理ログの途中だけ)。"""
    output = tmp_path / "out.mcaddon"
    app = Headless()
    app.image_combine_var = _Var(combine)
    (kind, text), log = build(app, [entry(tmp_path, figure=True, rendered=False, block=True)], output)
    assert kind == "success", log
    app.last_output, app.last_guide = output, app.building_guide
    file = output if combine else tmp_path / f"out{gui.IMAGE_MODE_SUFFIX}.mcaddon"
    for shown in (text, gui.PackBuilderApp.play_guide_text(app)):
        assert "/badapple:setup" in shown and "/badapple_img:setup" in shown and str(file) in shown
    assert file.is_file()


@needs_ffmpeg
def test_a_still_image_is_left_out_of_image_mode_and_the_rest_is_built(tmp_path):
    """前は画像モードの変換が 1 枚の画像を読めず、「動画の長さを読めませんでした」で画像モードのアドオン全体が
    作れなかった (ブラウザ版は作れる)。画像は画像モードから外して知らせ、動画は入れる (リリース前の QA)。
    変換は v6.43.1 で画像を読めるようになったが、Windows 版は今まで通り画像を外す。"""
    import subprocess

    from PIL import Image

    clip, still = tmp_path / "clip.mp4", tmp_path / "still.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=64x36:rate=10:duration=1",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    Image.new("RGB", (32, 18), (200, 80, 40)).save(still)
    output = tmp_path / "out.mcaddon"
    app = Headless()
    gui.PackBuilderApp._build_pack(app, [{"file_path": str(clip), "video_id": "clip", "thumb_sec": 0},
                                    {"file_path": str(still), "video_id": "still", "thumb_sec": 0}],
                                   output, "P", "badapple", 16, 9, 10, None, "full", "none", "cpu", image_mode=True)
    log = []
    while not app.messages.empty():
        log.append(app.messages.get())
    assert [m for m in log if isinstance(m, tuple)][-1][0] == "success", log
    _, videos = image_videos(tmp_path / f"out{gui.IMAGE_MODE_SUFFIX}.mcaddon")
    assert [v["id"] for v in videos] == ["clip"]
    assert any("still" in str(m) and not isinstance(m, tuple) and "image" in str(m).lower() for m in log), log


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


# --- 最終レビューで見つけたこと ---

def test_the_exe_calls_freeze_support_first():
    """EXE で描く子プロセスが画面をもう 1 つ開かないように、__main__ の最初で freeze_support を呼ぶ。"""
    import ast
    tree = ast.parse(Path(gui.__file__).read_text(encoding="utf-8"))
    main = next(node for node in tree.body if isinstance(node, ast.If) and "__main__" in ast.dump(node.test))
    first = main.body[0]
    assert isinstance(first, ast.Expr) and "freeze_support" in ast.dump(first.value)


@needs_ffmpeg
def test_the_rendered_clip_keeps_its_rendered_size(tmp_path):
    """描いた見せ場は、画像モードの普通の大きさ (横 512) に縮めず、描いた大きさで入れる (予算が許す限り)。"""
    output = tmp_path / "out.mcaddon"
    (kind, _), log = build(Headless(), [entry(tmp_path, figure=False, rendered=True)], output)
    assert kind == "success", log
    report = json.loads(output.with_suffix(".report.json").read_text(encoding="utf-8"))
    assert (report["videos"][0]["width"], report["videos"][0]["height"]) == (96, 64)


@needs_ffmpeg
def test_an_image_only_report_names_the_addon_it_describes(tmp_path):
    """画像モードだけのときは、アドオンとレポートを選んだ名前に変える。レポートの中の output も同じ名前にする。"""
    # 前は「<出力>_image.mcaddon」(名前を変えたので無いファイル) のままだった
    output = tmp_path / "out.mcaddon"
    (kind, _), log = build(Headless(), [entry(tmp_path, figure=False, rendered=True)], output)
    assert kind == "success", log
    report = json.loads(output.with_suffix(".report.json").read_text(encoding="utf-8"))
    assert report["output"] == str(output)
    assert report["size_bytes"] == output.stat().st_size


def test_rendered_ids_are_checked_before_building(tmp_path):
    glass = gui_mmd.glass_settings({**gui_mmd.default_settings(), "rendered": True})
    entries = [{"file_path": "a/alicia.pmx", "video_id": "alicia", "glass": glass},
               {"file_path": "a/clip.mp4", "video_id": "alicia_video"}]
    ids = gui.planned_video_ids(entries, "screen", False, None, False)
    assert ("error.id_conflict", "alicia_video") in gui.id_problems(ids)


@needs_ffmpeg
def test_the_same_settings_reuse_the_rendered_mp4(tmp_path, monkeypatch):
    calls = []
    original = mmd_video.render_video

    def counting(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(mmd_video, "render_video", counting)
    row = entry(tmp_path, figure=False, rendered=True)
    build(Headless(), [row], tmp_path / "out.mcaddon")
    (kind, _), log = build(Headless(), [row], tmp_path / "out.mcaddon")
    assert kind == "success" and len(calls) == 1, log
    assert any("reus" in str(m).lower() for m in log)


@needs_ffmpeg
def test_a_clip_drawn_without_the_gpu_is_drawn_again_when_the_gpu_works(tmp_path, monkeypatch):
    """「GPU で速く作る」で GPU が使えず CPU で描いた見せ場を、GPU が使えるようになってから作り直したときに使い回さない。"""
    from mvcodec import mmd_render_gpu
    calls, reason = [], ["no GPU"]
    original = mmd_video.render_video

    def counting(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(mmd_video, "render_video", counting)
    monkeypatch.setattr(mmd_video, "_gpu_drawer", lambda *_: (None, "no GPU"))
    monkeypatch.setattr(mmd_render_gpu, "unavailable_reason", lambda: reason[0])
    row = entry(tmp_path, figure=False, rendered=True, gpu_fast=True)
    for expected, now in ((1, "no GPU"), (1, "no GPU"), (2, None), (2, None)):
        reason[0] = now
        (kind, _), log = build(Headless(), [row], tmp_path / "out.mcaddon")
        assert kind == "success" and len(calls) == expected, log


@needs_ffmpeg
def test_a_failed_render_alone_reports_its_reason(tmp_path, monkeypatch):
    def broken(*_args, **_kwargs):
        raise mmd_video.RenderError("the start is past the song")
    monkeypatch.setattr(mmd_video, "render_video", broken)
    (kind, text), log = build(Headless(), [entry(tmp_path, figure=False, rendered=True)], tmp_path / "out.mcaddon")
    assert kind == "error" and "past the song" in text, log


@needs_ffmpeg
@pytest.mark.parametrize("gpu_fast, expected", [(True, ("gpu", "batched")), (False, ("cpu", "sequential"))])
def test_gpu_fast_reaches_the_render_job(tmp_path, monkeypatch, gpu_fast, expected):
    jobs = []
    original = mmd_video.render_video

    def recording(job, *args, **kwargs):
        jobs.append((job.renderer, job.pose))
        return original(job, *args, **kwargs)
    monkeypatch.setattr(mmd_video, "render_video", recording)
    (kind, _), log = build(Headless(), [entry(tmp_path, figure=False, rendered=True, gpu_fast=gpu_fast)],
                           tmp_path / "out.mcaddon")
    assert kind == "success", log
    assert jobs == [expected]


@needs_ffmpeg
@pytest.mark.parametrize("gpu_fast, expected", [(True, "batched"), (False, None)])
def test_gpu_fast_reaches_the_figure(tmp_path, monkeypatch, gpu_fast, expected):
    import convert_image_mode
    poses = []
    original = convert_image_mode.mmd_glass_entry

    def recording(*args, **kwargs):
        poses.append(kwargs.get("pose"))
        return original(*args, **kwargs)
    monkeypatch.setattr(convert_image_mode, "mmd_glass_entry", recording)
    (kind, _), log = build(Headless(), [entry(tmp_path, figure=True, rendered=False, gpu_fast=gpu_fast)],
                           tmp_path / "out.mcaddon")
    assert kind == "success", log
    assert poses == [expected]


@needs_ffmpeg
def test_the_done_message_counts_the_videos_it_lists(tmp_path):
    """できたときの文の「収録動画」の数は、並べた動画の数と同じ。動画に描くだけの MMD は、描いた動画 1 本だけが入る
    (前は MMD の行と描いた動画を足して 2 本と出ていた)。"""
    output = tmp_path / "out.mcaddon"
    (kind, text), log = build(Headless(), [entry(tmp_path, figure=False, rendered=True, block=False)], output)
    assert kind == "success", log
    assert "Videos: doll_video (1)\n" in text, text
