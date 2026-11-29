"""ゲームの中の字幕 (main.js): 再生の位置に合わせて actionbar に出す。動画は 7.5 秒 (10 fps)。"""
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_playback_control import drive, scene  # noqa: E402,F401 (scene はフィクスチャ)
from test_screen_block import BLOCK, choose_video, messages_with  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

CUES = {"demo": [(500, 2000, "hello"), (3000, 4000, "world")]}
START = [{"event": "badapple:setup"}, {"event": "badapple:start"}]


def shown(out, name="Steve"):
    return [(tick, text) for tick, who, text in out["actionBars"] if who == name]


def test_subtitles_follow_the_video_and_clear_once_in_a_gap(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"demo": path}, START + [{"until": "bvp.playback_finished"}], subtitles=CUES)
    assert out["errors"] == []
    texts = [text for _, text in shown(out)]
    assert "hello" in texts and "world" in texts
    gap = texts[len(texts) - 1 - texts[::-1].index("hello") + 1:texts.index("world")]
    assert gap == [""], texts
    hello_ticks = [tick for tick, text in shown(out) if text == "hello"]
    assert len(hello_ticks) >= 2 and all(b - a == 20 for a, b in zip(hello_ticks, hello_ticks[1:])), hello_ticks


def test_paused_video_does_not_refresh_and_a_seek_jumps(scene, tmp_path):
    path, _ = scene
    steps = START + [{"tick": 25}, {"ui": [{"selection": 0}]}, {"tickMark": "paused"}, {"tick": 60}, {"tickMark": "still"},
                     {"ui": [{"selection": 5}, {"formValues": [3]}]}, {"until": "bvp.seek_done"},
                     {"ui": [{"selection": 0}]}, {"tick": 10}]
    out = drive(tmp_path / "addon", {"demo": path}, steps, subtitles=CUES)
    assert out["errors"] == []
    paused, still = out["tickMarks"]["paused"], out["tickMarks"]["still"]
    assert not [t for t, _ in shown(out) if paused < t <= still], shown(out)
    assert shown(out)[-1][1] == "world"


def test_a_player_can_turn_subtitles_off_and_on(scene, tmp_path):
    path, _ = scene
    off = [{"command": "badapple:subtitles", "args": ["off"]}, {"tick": 2}]
    out = drive(tmp_path / "addon", {"demo": path}, off + START + [{"tick": 40}], subtitles=CUES)
    assert out["errors"] == []
    # 消したときに出ている字幕を 1 回だけ空にする。字幕の文は出ない
    assert [text for _, text in shown(out) if text] == []
    assert messages_with(out, "bvp.subtitles.off")
    toggled = drive(tmp_path / "again", {"demo": path}, off + [{"command": "badapple:subtitles", "args": []}, {"tick": 2}]
                    + START + [{"tick": 40}], subtitles=CUES)
    assert "hello" in [text for _, text in shown(toggled)]
    assert messages_with(toggled, "bvp.subtitles.on")


def test_a_screen_shows_subtitles_only_to_players_who_can_hear_it(scene, tmp_path):
    path, _ = scene
    steps = [{"secondPlayer": "join"}, {"placeScreen": BLOCK}, {"useScreen": BLOCK, "ui": choose_video()},
             {"runUntil": "bvp.screen.playing", "max": 200}, {"run": 60}]
    out = drive(tmp_path / "addon", {"demo": path}, steps, subtitles=CUES)
    assert out["errors"] == []
    assert "hello" in [text for _, text in shown(out)]
    assert shown(out, "Alex") == []


def test_the_legacy_add_on_can_turn_subtitles_off(scene, tmp_path):
    from test_legacy_target import legacy_prepare

    path, _ = scene
    steps = [{"event": "badapple:subtitles", "message": "off"}, {"tick": 2}] + START + [{"tick": 40}]
    out = drive(tmp_path / "addon", {"demo": path}, steps, prepare=legacy_prepare, subtitles=CUES)
    assert out["errors"] == []
    assert messages_with(out, "bvp.subtitles.off")
    assert [text for _, text in shown(out) if text] == []


def test_the_flat_half_of_a_background_pair_shows_the_3d_video_s_subtitles(scene, tmp_path):
    path, _ = scene
    # だまし絵の組: 平面版の音声は背景の映像 (bg) から、字幕は立体版 (demo) から
    steps = [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "demo_flat"}, {"tick": 40}]
    out = drive(tmp_path / "addon", {"demo": path, "demo_bg": path, "demo_flat": path}, steps, subtitles=CUES,
                listing_extra={"demo_flat": {"audio_from": "demo_bg", "subtitles_from": "demo"}})
    assert out["errors"] == []
    assert "hello" in [text for _, text in shown(out)]
