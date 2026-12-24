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


@pytest.mark.parametrize("files", [["clip.srt", "clip.vtt"], ["clip.vtt", "clip.srt"], ["Clip.VTT", "clip.srt"]])
@pytest.mark.parametrize("before", [True, False], ids=["with_the_video", "before_the_video"])
def test_srt_wins_when_both_kinds_are_chosen_at_once(files, before):
    """同じ名前の .srt と .vtt を一緒に選んだら .srt を使う (Windows 版の subtitles.find_subtitle_file と同じ)。
    前は選んだ順の後のほうになり、同じファイルでも Windows 版と違う字幕になることがあった。"""
    steps = [{"videos": ["clip.mp4"], "subtitles": files}] if before else [{"subtitles": files}, {"videos": ["clip.mp4"]}]
    out = run(steps)
    assert out["videos"] == [["clip.mp4", "clip.srt"]]
    assert [name for result in out["results"] for name, _ in result["attached"]] == ["clip.srt"]


def test_a_vtt_chosen_later_replaces_the_srt():
    """後から選び直したときは、選び直したほう。"""
    out = run([{"videos": ["clip.mp4"], "subtitles": ["clip.srt"]}, {"subtitles": ["clip.vtt"]}])
    assert out["videos"] == [["clip.mp4", "clip.vtt"]]
