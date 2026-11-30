"""ブラウザ版で、選んだ字幕 (.srt・.vtt) を同じ名前の動画に付ける処理 (web/subtitle_match.js) のテスト。"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def run(steps):
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "subtitle_match.mjs"),
                             str(ROOT / "web" / "subtitle_match.js"), json.dumps(steps)],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_a_subtitle_goes_to_the_video_with_the_same_name_ignoring_case():
    out = run([{"videos": ["Clip.MP4", "other.mp4"], "subtitles": ["clip.srt"]}])
    assert out["videos"] == [["Clip.MP4", "clip.srt"], ["other.mp4", None]]
    assert out["results"][0] == {"attached": [["clip.srt", "Clip"]], "waiting": []}


def test_every_video_with_the_same_name_gets_the_subtitle():
    out = run([{"videos": ["clip.mp4", "CLIP.mov"], "subtitles": ["clip.vtt"]}])
    assert out["videos"] == [["clip.mp4", "clip.vtt"], ["CLIP.mov", "clip.vtt"]]
    # ログは一覧の順
    assert out["results"][0]["attached"] == [["clip.vtt", "clip"], ["clip.vtt", "CLIP"]]


def test_a_subtitle_chosen_before_its_video_is_attached_when_the_video_comes():
    out = run([{"subtitles": ["later.srt"]}, {"videos": ["later.mp4"]}])
    assert out["results"][0] == {"attached": [], "waiting": ["later.srt"]}
    assert out["results"][1] == {"attached": [["later.srt", "later"]], "waiting": []}
    assert out["videos"] == [["later.mp4", "later.srt"]]


def test_a_newer_subtitle_replaces_a_waiting_one_with_the_same_name():
    out = run([{"subtitles": ["clip.srt"]}, {"subtitles": ["clip.vtt"]}, {"videos": ["clip.mp4"]}])
    assert out["videos"] == [["clip.mp4", "clip.vtt"]]
