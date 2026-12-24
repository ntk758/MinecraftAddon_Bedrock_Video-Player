"""ブロックモードの音: 一時停止・停止・シーク・再開・音量で、鳴っている音と映像の位置が合っているか (モックの Minecraft、Node が要る)。

実機 (1.26.71、2026-12-24) で、一時停止しても音が続き、シークの後は音が映像より遅れて鳴った。playSound で鳴らした音を
stopMusic で止めようとしていたのと、区切り (10 秒) の途中からでも音を頭から鳴らしていたため。モックも前は「鳴らした回数」しか
見ておらず通していたので、いま鳴っている音 (playingSounds) を持つようにした。
"""
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_playback_control import drive  # noqa: E402
from test_playback_fixes import frames, moving  # noqa: E402
from test_codec_v4 import run_convert  # noqa: E402
from test_screen_block import assert_texts_are_translated, choose_video, messages_with  # noqa: E402
from test_screen_commands import READY, cmd  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

FPS = 10
TOLERANCE = 0.3   # 映像と音のずれ (秒) をここまで許す
SETUP = [{"clock": 50}, {"event": "badapple:setup"}, {"event": "badapple:start"}]
REMOTE_PLAY = {"ui": [{"selection": 0}]}
LATER = "bvp.sound_later"


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    """25 秒 (音の区切りは 0・10・20 秒)。"""
    tmp = tmp_path_factory.mktemp("clip")
    run_convert(frames(tmp / "f", 25 * FPS, moving), tmp / "a.js")
    return tmp / "a.js"


def watch(work):
    """映像の位置 (秒) を、コマンドの画面 (cmd) とスクリーンブロック (番号) ごとに出す。"""
    main = work / "main.js"
    main.write_text(main.read_text(encoding="utf-8") + """
globalThis.__positions = () => {
  const at = {};
  for (const vp of activePlayers.values()) at.cmd = frameToSeconds(vp.videoData, vp.currentFrame);
  for (const renderer of screenManager.renderers.values()) at[`s${Object.keys(at).length}`] = renderer.position();
  return at;
};
""", encoding="utf-8")


def play(tmp_path, clip, steps, chunks=3, **kwargs):
    out = drive(tmp_path / "addon", {"a": clip}, steps, prepare=watch, listing_extra={"a": {"audio_chunks": chunks}}, **kwargs)
    assert out["errors"] == []
    return out


def seek(seconds):
    return {"ui": [{"selection": 5}, {"formValues": [seconds]}]}


def sound_seconds(sound):
    """その音が、動画の何秒の所を鳴らしているか。"""
    return int(sound["id"].removesuffix(".pos").rsplit("_", 1)[1]) * 10 + sound["seconds"]


def assert_in_step(heard, count=1, screen="cmd"):
    """count 個の音だけが、映像と同じ所を鳴らしている。"""
    assert len(heard["sounds"]) == count, heard
    for sound in heard["sounds"]:
        assert abs(sound_seconds(sound) - heard["positions"][screen]) <= TOLERANCE, heard


@pytest.mark.parametrize("halt", [REMOTE_PLAY, {"event": "badapple:stop"}], ids=["pause", "stop"])
def test_the_sound_ends_when_playback_halts(clip, tmp_path, halt):
    heard = play(tmp_path, clip, SETUP + [{"tick": 60}, {"listen": "playing"}, halt, {"listen": "halted"}])["listens"]
    assert_in_step(heard["playing"])
    assert heard["halted"]["sounds"] == []


def test_resuming_goes_back_to_where_the_sound_can_start(clip, tmp_path):
    """音の途中からは鳴らせないので、画像モードと同じく区切りの頭まで戻り、すぐに音を出す。"""
    steps = SETUP + [{"tick": 280}, {"listen": "before"}, REMOTE_PLAY, {"tick": 30}, REMOTE_PLAY, {"tick": 2}, {"listen": "resumed"},
                     {"tick": 60}, {"listen": "later"}, {"tick": 100}, {"listen": "end"}, {"until": "bvp.playback_finished"}, {"listen": "done"}]
    heard = play(tmp_path, clip, steps)["listens"]
    assert 13 < heard["before"]["positions"]["cmd"] < 14.2
    assert 10 <= heard["resumed"]["positions"]["cmd"] < 10.5
    for name in ("before", "resumed", "later", "end"):
        assert_in_step(heard[name])
    assert heard["done"]["sounds"] == []


def test_seeking_into_a_part_waits_for_the_next_part(clip, tmp_path):
    """シークは頼まれた秒の絵を出す。音は、ずれて鳴らさず、次の区切りから映像に合わせて鳴らす。"""
    steps = SETUP + [{"tick": 40}, seek(5), {"tick": 20}, {"listen": "sought"}, REMOTE_PLAY, {"tick": 20}, {"listen": "waiting"},
                     {"tick": 90}, {"listen": "next"}, {"tick": 100}, {"listen": "later"}]
    out = play(tmp_path, clip, steps)
    heard = out["listens"]
    assert heard["sought"]["sounds"] == heard["waiting"]["sounds"] == []
    assert 5.5 < heard["waiting"]["positions"]["cmd"] < 6.5
    assert_in_step(heard["next"])
    assert_in_step(heard["later"])
    assert len(messages_with(out, LATER)) == 1
    assert_texts_are_translated(out)


def test_seeking_to_the_start_of_a_part_has_sound_at_once(clip, tmp_path):
    out = play(tmp_path, clip, SETUP + [{"tick": 40}, seek(10), {"tick": 20}, REMOTE_PLAY, {"tick": 5}, {"listen": "resumed"}])
    assert_in_step(out["listens"]["resumed"])
    assert messages_with(out, LATER) == []


def test_a_slow_video_also_starts_with_its_sound_after_a_seek(tmp_path_factory, tmp_path):
    """1 秒に 1 コマの動画 (音声だけのパックなど) でも、区切りの頭へシークすれば音がすぐ出て、1 コマ分もずれない。"""
    tmp = tmp_path_factory.mktemp("slow")
    run_convert(frames(tmp / "f", 25, moving), tmp / "a.js", "--fps", "1")
    out = play(tmp_path, tmp / "a.js", SETUP + [{"tick": 40}, seek(10), {"tick": 20}, REMOTE_PLAY, {"tick": 5}, {"listen": "resumed"}])
    heard = out["listens"]["resumed"]
    assert len(heard["sounds"]) == 1 and heard["sounds"][0]["id"].endswith("chunk_1")
    assert heard["positions"]["cmd"] <= 11 and messages_with(out, LATER) == []


def test_pausing_while_waiting_for_the_sound_does_not_go_back(clip, tmp_path):
    """シークした後、まだ音が出ていない所で止めて再開しても、シークした所より前へ戻らない。"""
    steps = SETUP + [{"tick": 40}, seek(5), {"tick": 20}, REMOTE_PLAY, {"tick": 20}, REMOTE_PLAY, {"tick": 5}, REMOTE_PLAY, {"tick": 3},
                     {"listen": "resumed"}]
    heard = play(tmp_path, clip, steps)["listens"]["resumed"]
    assert heard["sounds"] == [] and heard["positions"]["cmd"] >= 5.5


def test_a_silent_video_resumes_where_it_stopped(clip, tmp_path):
    steps = SETUP + [{"tick": 80}, REMOTE_PLAY, {"tick": 5}, REMOTE_PLAY, {"tick": 3}, {"listen": "resumed"}, seek(5), {"tick": 10}]
    out = play(tmp_path, clip, steps, chunks=0)
    assert out["listens"]["resumed"]["positions"]["cmd"] > 3
    assert messages_with(out, LATER) == []


def test_changing_the_volume_does_not_start_a_second_sound(clip, tmp_path):
    volume = {"ui": [{"selection": 4}, {"formValues": [30]}]}
    steps = SETUP + [{"tick": 80}, volume, {"tick": 5}, {"listen": "changed"}, {"tick": 140}, {"listen": "next"}]
    out = play(tmp_path, clip, steps)
    assert_in_step(out["listens"]["changed"])
    assert_in_step(out["listens"]["next"])
    assert out["soundVolumes"][-1] == {"to": "player", "id": "badapple.a.chunk_1", "volume": 0.3}
    assert len(messages_with(out, LATER)) == 1


def test_volume_zero_is_silent_at_once_and_comes_back_in_step(clip, tmp_path):
    def volume(value):
        return {"ui": [{"selection": 4}, {"formValues": [value]}]}
    steps = SETUP + [{"tick": 80}, volume(0), {"listen": "muted"}, {"tick": 20}, volume(50), {"tick": 5}, {"listen": "unmuted"},
                     {"tick": 130}, {"listen": "next"}]
    heard = play(tmp_path, clip, steps)["listens"]
    assert heard["muted"]["sounds"] == heard["unmuted"]["sounds"] == []
    assert_in_step(heard["next"])


def test_everyone_hears_the_sound_stop(clip, tmp_path):
    steps = [{"clock": 50}, {"secondPlayer": "join"}, *SETUP[1:], {"tick": 40}, {"listen": "playing"}, {"event": "badapple:stop"},
             {"listen": "stopped"}]
    heard = play(tmp_path, clip, steps)["listens"]
    assert_in_step(heard["playing"], count=2)
    assert {sound["to"] for sound in heard["playing"]["sounds"]} == {"Steve", "Alex"}
    assert heard["stopped"]["sounds"] == []


def test_the_command_screen_and_a_screen_block_do_not_stop_each_other(clip, tmp_path):
    """同じ動画の同じ区切りは音の ID も同じ。片方を止めても、もう片方がその人に鳴らしている音は止めない。"""
    both = READY + [cmd("screen", "1", "stop"), {"run": 30}, {"x": 60, "z": 100}, {"event": "badapple:setup"}, {"x": 0, "z": 100},
                    {"event": "badapple:start"}, {"run": 7}, cmd("screen", "1", "play"), {"run": 30}]
    heard = play(tmp_path / "1", clip, both + [{"listen": "both"}, {"event": "badapple:stop"}, {"listen": "left"}])["listens"]
    assert len(heard["both"]["sounds"]) == 2
    assert heard["left"]["sounds"] != []
    heard = play(tmp_path / "2", clip, both + [cmd("screen", "1", "pause"), {"run": 1}, {"listen": "left"}])["listens"]
    assert heard["left"]["sounds"] != []


def test_a_screen_block_keeps_its_sound_in_step(clip, tmp_path):
    steps = [{"clock": 50}, *READY, {"run": 80}, cmd("screen", "1", "pause"), {"run": 5}, {"listen": "paused"},
             cmd("screen", "1", "play"), {"run": 5}, {"listen": "resumed"},
             cmd("screen", "1", "seek", 5), {"run": 20}, {"listen": "sought"}, {"run": 100}, {"listen": "next"}]
    heard = play(tmp_path, clip, steps)["listens"]
    assert heard["paused"]["sounds"] == [] and heard["sought"]["sounds"] == []
    assert 5.5 < heard["sought"]["positions"]["s0"] < 6.5
    assert heard["resumed"]["positions"]["s0"] < 1
    assert_in_step(heard["resumed"], screen="s0")
    assert_in_step(heard["next"], screen="s0")


def test_going_back_for_the_sound_does_not_repeat_a_cue(clip, tmp_path):
    steps = [{"clock": 50}, *READY, cmd("screenset", "1", "cue", "2 say once"), {"run": 80}, cmd("screen", "1", "pause"), {"run": 5},
             cmd("screen", "1", "play"), {"run": 80}]
    out = play(tmp_path, clip, steps)
    assert len([c for c in out["commands"] if c.endswith("say once")]) == 1
