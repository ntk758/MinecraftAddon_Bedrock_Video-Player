"""プレビュー動画の書き出し (mvcodec/preview_video.py): 横 16:9 (1920×1080) と縦 9:16 (1080×1920)。

ブロックの絵は入る一番大きい整数倍で最近傍に拡大して真ん中に置き、まわりを暗い色 (BACKGROUND) で埋める。クレジット (任意の
1 行) は縦なら下の余白、横なら右下。MMD を描いた見せ場 (MP4) は、縦横比を保って縮めて同じ枠に入れる (reframe_video)。
"""
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mvcodec import preview_video as pv  # noqa: E402
from mvcodec.mmd_video import probe_media  # noqa: E402
from mvcodec.preview import Preview  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")


def picture(width=16, height=9):
    rng = np.random.default_rng(1)
    # 背景の色と同じ画素が出ないよう、明るめの色だけにする
    return rng.integers(80, 256, size=(height, width, 3), dtype=np.uint8)


def test_constants():
    assert pv.ASPECTS == {"16:9": (1920, 1080), "9:16": (1080, 1920)}
    assert pv.BACKGROUND == (16, 18, 24)


def test_vertical_uses_the_largest_whole_scale_in_the_middle():
    rgb = picture()
    out = pv.place_frame(rgb, "9:16", None)
    assert out.shape == (1920, 1080, 3) and out.dtype == np.uint8
    # 67 倍 = 1072×603。横は (1080 - 1072) / 2 = 4、縦は (1920 - 603) // 2 = 658 から
    left, top = 4, (1920 - 603) // 2
    inner = out[top:top + 603, left:left + 1072]
    assert np.array_equal(inner, np.repeat(np.repeat(rgb, 67, axis=0), 67, axis=1))
    outside = np.ones(out.shape[:2], bool)
    outside[top:top + 603, left:left + 1072] = False
    assert (out[outside] == pv.BACKGROUND).all()


def test_horizontal_fills_the_frame():
    rgb = picture()
    out = pv.place_frame(rgb, "16:9", None)
    assert out.shape == (1080, 1920, 3)
    assert np.array_equal(out, np.repeat(np.repeat(rgb, 120, axis=0), 120, axis=1))


def test_a_large_picture_is_shrunk_keeping_its_shape():
    rgb = np.full((720, 1280, 3), 200, np.uint8)
    out = pv.place_frame(rgb, "9:16", None)
    assert out.shape == (1920, 1080, 3)
    rows = np.where((out != pv.BACKGROUND).any(axis=(1, 2)))[0]
    # 1080 幅に縮めると 1080×607〜608
    assert 606 <= len(rows) <= 609


def test_credit_goes_in_the_bottom_margin_when_vertical():
    rgb = picture()
    bottom = slice(1920 - 300, 1920)
    plain = pv.place_frame(rgb, "9:16", None)
    assert (plain[bottom] == pv.BACKGROUND).all()
    credited = pv.place_frame(rgb, "9:16", "Block & Image Video Player")
    assert (credited[bottom] != pv.BACKGROUND).any()
    # 絵には重ならない
    assert np.array_equal(credited[658:658 + 603], plain[658:658 + 603])


def test_credit_goes_bottom_right_when_horizontal():
    rgb = np.full((9, 16, 3), 200, np.uint8)
    credited = pv.place_frame(rgb, "16:9", "made with BVP")
    changed = np.where((credited != 200).any(axis=2))
    assert changed[0].min() > 1080 * 0.8 and changed[1].min() > 1920 * 0.5


def test_unknown_aspect_is_refused():
    with pytest.raises(ValueError):
        pv.place_frame(picture(), "4:3", None)


def make_preview(count=5, fps=5.0):
    frames = [np.full((9, 16, 3), 40 * (i + 1), np.uint8) for i in range(count)]
    return Preview(width=16, height=9, fps=fps, step=1, total_frames=count, volume=False, frames=frames)


@needs_ffmpeg
def test_write_preview_video_without_audio(tmp_path):
    output = pv.write_preview_video(make_preview(), tmp_path / "clip.mp4", aspect="9:16")
    info = probe_media(output)
    assert (info["width"], info["height"]) == (1080, 1920)
    assert info["frames"] == 5
    assert "audio_duration" not in info
    assert not list(tmp_path.glob("*.part*"))


def write_tone(path, seconds=1.0, rate=44100):
    t = np.arange(int(seconds * rate)) / rate
    samples = (np.sin(2 * np.pi * 440 * t) * 8000).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())
    return path


@needs_ffmpeg
def test_write_preview_video_with_audio(tmp_path):
    audio = write_tone(tmp_path / "tone.wav")
    output = pv.write_preview_video(make_preview(), tmp_path / "clip.mp4", aspect="16:9", credit="BVP", audio=audio)
    info = probe_media(output)
    assert (info["width"], info["height"]) == (1920, 1080)
    assert info.get("audio_duration", 0) > 0.5
    # 映像の長さ (5 コマ ÷ 5 fps = 1 秒) にそろえる
    assert info["duration"] == pytest.approx(1.0, abs=0.15)


@needs_ffmpeg
def test_reframe_video_makes_it_vertical(tmp_path):
    source = tmp_path / "wide.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30:duration=1",
                    "-pix_fmt", "yuv420p", str(source)], check=True)
    output = pv.reframe_video(source, tmp_path / "tall.mp4", aspect="9:16", credit="BVP")
    info = probe_media(output)
    assert (info["width"], info["height"]) == (1080, 1920)
    assert info["duration"] == pytest.approx(1.0, abs=0.1)


def test_write_preview_video_refuses_an_empty_preview(tmp_path):
    with pytest.raises(pv.PreviewVideoError):
        pv.write_preview_video(make_preview(count=0), tmp_path / "none.mp4")


LONG_CREDIT = "Block & Image Video Player - MMD dance by someone, model by someone else, music by a third person"


@pytest.mark.parametrize("aspect", ["9:16", "16:9"])
def test_a_long_credit_is_shrunk_to_fit_the_frame(aspect):
    rgb = np.full((9, 16, 3), 200, np.uint8)
    width = pv.ASPECTS[aspect][0]
    plain = pv.place_frame(rgb, aspect, None)
    credited = pv.place_frame(rgb, aspect, LONG_CREDIT)
    columns = np.where((credited != plain).any(axis=(0, 2)))[0]
    assert len(columns) > 0
    # 端から余白 (40) の内側に収まる (切れない)
    assert columns.min() >= 40 - 4 and columns.max() <= width - 40 + 4


def test_japanese_credit_is_drawn_with_real_glyphs():
    if pv.credit_font_path() is None:
        pytest.skip("日本語の入ったフォントが無い")
    rgb = picture()
    assert not np.array_equal(pv.place_frame(rgb, "9:16", "あ"), pv.place_frame(rgb, "9:16", "ミ"))


@needs_ffmpeg
def test_reframe_with_a_long_credit_works(tmp_path):
    source = tmp_path / "wide.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=1",
                    "-pix_fmt", "yuv420p", str(source)], check=True)
    output = pv.reframe_video(source, tmp_path / "tall.mp4", aspect="9:16", credit=LONG_CREDIT + " / ダンス")
    assert (probe_media(output)["width"], probe_media(output)["height"]) == (1080, 1920)
