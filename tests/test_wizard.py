"""はじめてガイド (gui_wizard.py) の、画面を持たない計算: 環境の確認・アドオンの大きさの見込み・勧める設定・案内。"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gui_wizard as wizard  # noqa: E402


def test_size_estimate_matches_the_bundled_sample():
    """同梱のサンプル (15 秒、128 × 72、10 fps、音声付き) は 501 KB (192 kbps の音声)。音声を品質 3 にすると
    同じ曲で 284,567 → 172,789 バイトなので約 389 KB。見込みの「ふつう」が近く、範囲に入る。"""
    sample = 501_000 - (284_567 - 172_789)
    low, typical, high = wizard.estimate_addon_size(15, 128, 72, 10)
    assert low < sample < high
    assert abs(typical - sample) / sample < 0.2
    # 立体 (2.5D) は色と高さの 2 枚分、音声なしなら音声の分だけ小さい
    assert wizard.estimate_addon_size(15, 128, 72, 10, volume=True)[1] > typical
    assert wizard.estimate_addon_size(15, 128, 72, 10, audio=False)[1] < typical - 150_000


def test_recommended_settings_follow_the_aspect_ratio_and_length():
    import video_player_gui as gui

    assert wizard.recommend_settings(1920, 1080, 60, gui.suggest_size) == {"width": 128, "height": 72, "fps": 10}
    # 縦の動画も長い辺 128
    assert wizard.recommend_settings(1080, 1920, 60, gui.suggest_size) == {"width": 72, "height": 128, "fps": 10}
    # 5 分を超える動画は 5 fps (データを小さく)
    assert wizard.recommend_settings(1920, 1080, 600, gui.suggest_size)["fps"] == 5


def test_play_commands_use_the_namespace_and_video_ids():
    commands = wizard.play_commands("mytv", ["intro", "song"])
    # 独自のコマンド (Script API 2.x) の短い書き方。/scriptevent mytv:setup も今までどおり使える
    assert commands == ["/mytv:setup", "/mytv:play intro", "/mytv:play song", "/mytv:stop"]


def test_play_commands_list_every_video_not_just_the_first_three():
    """4 本以上作っても、案内に全部の play を出す (前は先頭の 3 本だけで、4 本目からが抜けていた。#235)。"""
    commands = wizard.play_commands("badapple", ["base", "smoke", "test", "doll"])
    assert [c for c in commands if ":play " in c] == [
        "/badapple:play base", "/badapple:play smoke", "/badapple:play test", "/badapple:play doll"]


def test_format_size():
    assert wizard.format_size(500) == "1 KB"
    assert wizard.format_size(501_000) == "489 KB"
    assert wizard.format_size(12 * (1 << 20)) == "12.0 MB"
    assert wizard.format_size(3 * (1 << 30)) == "3.0 GB"


def test_environment_checks_report_every_item(tmp_path):
    checks = wizard.environment_checks(None, tmp_path / "out" / "a.mcaddon")
    keys = [check["key"] for check in checks]
    assert keys == ["ffmpeg", "gpu", "memory", "ai_photo", "ai_anime", "disk", "minecraft"]
    assert all(check["status"] in ("ok", "warn", "error") for check in checks)
    # FFmpeg が無いのはエラー (動画を読めない)
    assert checks[0]["status"] == "error"
    # 保存先がまだ無いフォルダでも、ある所まで戻って空きを調べる
    disk = checks[keys.index("disk")]
    assert "GB free" in disk["detail"]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")
def test_environment_checks_find_ffmpeg_and_probe_duration(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    checks = wizard.environment_checks(ffmpeg, tmp_path / "a.mcaddon")
    assert checks[0]["status"] == "ok" and "ffmpeg" in checks[0]["detail"].lower()
    video = tmp_path / "clip.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:size=64x36:rate=10:duration=2.5",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)], check=True)
    assert wizard.probe_video_duration(video, ffmpeg) == pytest.approx(2.5, abs=0.15)
    assert wizard.probe_video_duration(tmp_path / "missing.mp4", ffmpeg) is None


def test_every_wizard_text_exists_in_every_language():
    keys = ["wizard.open", "wizard.recommended", "after.guide", "after.import", "after.open_folder",
            "build.memory_check", "profile.full", "profile.photo"]
    keys += [f"wizard.check.{key}" for key in ("ffmpeg", "gpu", "memory", "ai_photo", "ai_anime", "disk", "minecraft")]
    keys += [f"wizard.fix.{key}" for key in ("ffmpeg", "gpu", "memory", "ai_photo", "ai_anime", "disk", "minecraft")]
    for path in (ROOT / "locales").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        missing = [key for key in keys if key not in data]
        assert not missing, (path.name, missing)
        # 案内の文はコマンドと保存先を差し込める
        assert "{commands}" in data["after.guide"] and "{output}" in data["after.guide"], path.name


# --- モードの勧めと、失敗の原因の 1 行 (TODO.md の P1-6) ---

@pytest.mark.parametrize("seconds,width,height,mode,reason", [
    (5, 1920, 1080, "image", "mode_image"),
    (10, 1920, 1080, "image", "mode_image"),
    (15, 1920, 1080, "image", "mode_image"),
    (10, 1080, 1920, "image", "mode_image"),          # 縦長
    (20, 1920, 1080, "block", "mode_block_fps"),      # 入れるには 15 fps まで下がる
    (28, 1920, 1080, "block", "mode_block_fps"),
    (25, 640, 480, "block", "mode_block_fps"),
    (45, 1920, 1080, "block", "mode_block_cut"),      # 画像モードでは長さが切れる
    (120, 1920, 1080, "block", "mode_block_cut"),
    (600, 1280, 720, "block", "mode_block_cut"),
])
def test_ten_typical_videos_get_a_mode_and_a_reason(seconds, width, height, mode, reason):
    result = wizard.recommend_mode(seconds, width, height)
    assert (result["mode"], result["key"]) == (mode, f"wizard.{reason}")
    assert result["args"]["seconds"] == seconds


def test_the_reasons_fill_in_every_language():
    for path in (ROOT / "locales").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for seconds, size in ((10, (1920, 1080)), (20, (1920, 1080)), (45, (1920, 1080))):
            result = wizard.recommend_mode(seconds, *size)
            text = data[result["key"]].format(**result["args"])
            # 理由の数 (秒数・残る秒数・下がる fps) が文に入る
            shown = {"mode_image": "seconds", "mode_block_fps": "fps", "mode_block_cut": "kept"}[result["key"].split(".")[1]]
            assert str(result["args"][shown]) in text and "{" not in text, (path.name, text)


@pytest.mark.parametrize("texts,key", [
    (("could not start ffmpeg: ffmpeg ([WinError 2] The system cannot find the file specified)",), "hint.ffmpeg"),
    (("The command failed with exit code 1.", "FileNotFoundError: [WinError 2] ... 'ffmpeg'"), "hint.ffmpeg"),
    (("The command failed with exit code 1.", "numpy._core._exceptions._ArrayMemoryError: Unable to allocate 3.1 GiB"),
     "hint.memory"),
    (("MemoryError: 空きの RAM が少なくなりました (512 MB)",), "hint.memory"),
    (("The command failed with exit code 1.", "RuntimeError: ffmpeg がエラー終了しました (code 1): moov atom not found"),
     "hint.video_unreadable"),
    (("clip.mp4: Invalid data found when processing input",), "hint.video_unreadable"),
    # 途中で切れた動画 (EXE の確認で、「MP4 で保存し直す」の案内が出ていた)
    (("The command failed with exit code 1.", "error: 動画が途中で切れています: 読めたのは 2.9 秒 / 5.0 秒 (a.mp4)",
      "Invalid data found when processing input"), "hint.video_truncated"),
    (("input error: The video is truncated: only 2.9 of 5.0 seconds could be read",), "hint.video_truncated"),
    (("does not fit the budget of Tier 2",), "hint.budget"),
    (("The command failed with exit code 1.", "something else"), None),
])
def test_common_failures_get_a_one_line_cause(texts, key):
    assert wizard.failure_hint(*texts) == key


def test_every_hint_exists_in_every_language():
    keys = [key for key, _ in wizard.FAILURE_HINTS] + ["hint.audio", "wizard.mode_image", "wizard.mode_block_long",
                                                       "wizard.mode_block_cut", "wizard.mode_block_fps"]
    for path in (ROOT / "locales").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert not [key for key in keys if key not in data], path.name
