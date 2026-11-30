"""録画から宣伝の GIF を切り出す (scripts/make_promo_gif.py)。元は ffmpeg の合成映像。"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import make_promo_gif as promo  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")


def recording(path, seconds=3, size="1280x720"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration={seconds}",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def frames(path):
    with Image.open(path) as image:
        return image.size, getattr(image, "n_frames", 1)


@needs_ffmpeg
def test_cuts_the_clip_with_the_aspect(tmp_path):
    out = tmp_path / "tall.gif"
    promo.main([str(recording(tmp_path / "rec.mp4")), "--start", "1", "--seconds", "1", "--aspect", "9:16",
                "--width", "270", "--fps", "10", "-o", str(out)])
    (width, height), count = frames(out)
    assert abs(width / height - 9 / 16) < 0.01 and width == 270
    assert count == 10


@needs_ffmpeg
def test_shrinks_to_fit_the_size_limit(tmp_path, capsys):
    out = tmp_path / "small.gif"
    promo.main([str(recording(tmp_path / "rec.mp4")), "--start", "0", "--seconds", "2", "--width", "640",
                "--fps", "15", "--max-mb", "0.05", "-o", str(out)])
    assert out.stat().st_size <= 0.05 * 1024 * 1024
    assert "fps" in capsys.readouterr().out


@needs_ffmpeg
def test_crop_picks_the_area(tmp_path):
    out = tmp_path / "crop.gif"
    promo.main([str(recording(tmp_path / "rec.mp4")), "--seconds", "1", "--crop", "100,50,400,300",
                "--width", "200", "--fps", "5", "-o", str(out)])
    (width, height), _ = frames(out)
    assert (width, height) == (200, 150)


@needs_ffmpeg
def test_stack_puts_three_side_by_side(tmp_path):
    parts = []
    for i in range(3):
        part = tmp_path / f"p{i}.gif"
        promo.main([str(recording(tmp_path / f"r{i}.mp4", seconds=2)), "--seconds", "1", "--width", "160",
                    "--fps", "5", "-o", str(part)])
        parts.append(part)
    out = tmp_path / "three.gif"
    promo.main(["--stack", *map(str, parts), "-o", str(out)])
    (width, height), count = frames(out)
    (one_width, one_height), _ = frames(parts[0])
    assert width == 3 * one_width and height == one_height and count == 5
