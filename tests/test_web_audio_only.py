"""ブラウザ版の「音声だけ」の項目 (web/audio_only.js) のテスト。

音声ファイルか、「動画は音声だけ入れる」をオンにした動画は、タイトルカードの止まった絵が音声の長さだけ続く 1 fps の
スクリーンの動画にして、今の変換・組み立て・再生の仕組みに渡す。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def run(calls):
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "audio_only.mjs"), str(ROOT / "web" / "audio_only.js"),
                             json.dumps(calls)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def one(name, *args):
    return run([[name, *args]])[0]


SETTINGS = {"width": 128, "height": 72, "fps": 10, "mode": "screen", "anamorphic": False, "pairFlat": False,
            "audioOnly": False, "duration": 0}


def test_still_fps_is_one():
    assert one("STILL_FPS") == 1


@pytest.mark.parametrize("name, kind", [
    ("song.mp3", ""), ("voice.WAV", ""), ("bgm.ogg", ""), ("a.oga", ""), ("a.opus", ""), ("a.m4a", ""),
    ("a.aac", ""), ("a.flac", ""), ("a.weba", ""), ("noext", "audio/mpeg"),
])
def test_audio_files_are_recognised(name, kind):
    assert one("isAudio", {"name": name, "type": kind}) is True


@pytest.mark.parametrize("name, kind", [
    ("clip.mp4", "video/mp4"), ("clip.webm", "video/webm"), ("pic.png", "image/png"), ("model.vox", ""),
    ("subs.srt", ""), ("song.mp3.txt", "text/plain"),
])
def test_other_files_are_not_audio(name, kind):
    assert one("isAudio", {"name": name, "type": kind}) is False


def test_audio_files_are_always_audio_only():
    assert one("isAudioOnlyItem", {"audio": True}, SETTINGS) is True


def test_videos_stay_videos_by_default():
    """既定 (スイッチがオフ) では、動画は今までどおり映像も変換する。"""
    assert one("isAudioOnlyItem", {"duration": 5}, SETTINGS) is False


def test_the_switch_makes_videos_audio_only():
    assert one("isAudioOnlyItem", {"duration": 5}, {**SETTINGS, "audioOnly": True}) is True


@pytest.mark.parametrize("item", [{"image": True}, {"vox": True}, {"vox": True, "mmd": {}}])
def test_the_switch_leaves_pictures_and_3d_alone(item):
    """画像・.vox・MMD には音声が無いので、スイッチがオンでも今までどおり。"""
    assert one("isAudioOnlyItem", item, {**SETTINGS, "audioOnly": True}) is False


@pytest.mark.parametrize("seconds, frames", [(0, 1), (0.2, 2), (1, 2), (1.01, 3), (59.5, 61), (240, 241)])
def test_still_frames_cover_the_whole_sound(seconds, frames):
    """ゲームの再生は最後のコマを出したところで終わり、音も止める (main.js の stopPlayback)。N コマの再生は (N - 1) 秒
    なので、音声の終わりまで届くように 切り上げた秒数 + 1 コマにする。"""
    assert one("stillFrameCount", seconds) == frames


def test_memory_estimate_counts_audio_at_one_fps():
    items = [{"duration": 10}, {"audio": True, "duration": 100}, {"vox": True}, {"image": True, "width": 8}]
    # 動画 10 秒 × 10 fps = 100 コマ、音声 100 秒 = 101 コマ。.vox と画像はこれまでどおり数えない
    assert one("frameCount", items, SETTINGS) == 201


def test_memory_estimate_respects_the_length_limit():
    """変換する長さを短くしたら、音声もその長さで数える。"""
    items = [{"audio": True, "duration": 100}]
    assert one("frameCount", items, {**SETTINGS, "duration": 30}) == 31


def test_memory_estimate_with_the_switch_counts_videos_at_one_fps():
    items = [{"duration": 10}]
    assert one("frameCount", items, {**SETTINGS, "audioOnly": True}) == 11


def test_job_settings_force_a_flat_screen_at_one_fps():
    """立体・だまし絵・セットの設定のままでも、音声だけの項目はスクリーンにする。"""
    s = {**SETTINGS, "mode": "relief", "anamorphic": True, "pairFlat": True}
    js = one("jobSettings", s, {"still": {"count": 3}, "fps": 1})
    assert js["fps"] == 1 and js["mode"] == "screen" and js["anamorphic"] is False and js["pairFlat"] is False
    assert js["width"] == 128 and js["height"] == 72


def test_job_settings_leave_other_jobs_alone():
    s = {**SETTINGS, "mode": "relief"}
    assert one("jobSettings", s, {"frames": []}) == s


def test_expand_still_repeats_the_one_picture():
    out = one("expandStill", {"still": {"ppm": "P6-card", "count": 4}, "frames": []})
    assert out == {"frames": 4, "same": True, "first": "P6-card"}


def test_expand_still_leaves_other_jobs_alone():
    out = one("expandStill", {"frames": ["a", "b"]})
    assert out == {"frames": 2, "same": False, "first": "a"}


def test_a_one_fps_still_plays_every_sound_chunk_in_game(tmp_path):
    """音声だけの項目 (11 秒の音声 → 止まった絵 12 コマ・1 fps、10 秒ごとの音声 2 つ) を、今のコマンドで最後まで
    再生できる。音声の終わり (11 秒 = 220 tick) より前に止まらず、2 つ目の音声 (10 秒目から) も鳴る。"""
    import numpy as np
    from PIL import Image

    from test_codec_v4 import run_convert
    from test_playback_control import drive

    folder = tmp_path / "f"
    folder.mkdir()
    card = np.zeros((16, 24, 3), np.uint8)
    card[:] = (30, 30, 90)
    card[6:10, 8:16] = (250, 250, 250)
    for i in range(12):
        Image.fromarray(card).save(folder / f"frame_{i:04d}.png")
    js = tmp_path / "tone.js"
    data = run_convert(folder, js, "--fps", str(1))
    assert data["frame_count"] == 12 and data["fps"] == 1
    steps = [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "tone"},
             {"until": "bvp.playback_finished"}, {"settle": 3}]
    out = drive(tmp_path / "w", {"tone": js}, steps, listing_extra={"tone": {"audio_chunks": 2}})
    assert out["errors"] == []
    assert "badapple.tone.chunk_0" in out["sounds"] and "badapple.tone.chunk_1" in out["sounds"]
    # 1 コマ 20 tick。最後のコマ (11 コマ目、220 tick) を出すまで鳴り、読み込みの待ちを足しても大きく延びない
    assert 220 <= out["ticks"] < 300
