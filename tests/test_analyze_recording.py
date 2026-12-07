"""scripts/analyze_recording.py (OBS の録画から、画面の更新・止まり・音・目印の時刻を数える) のテスト。

ffmpeg の合成動画 (numpy で作ったコマを無損失で符号化) で確かめる。コマの内容が分かっているので、数える結果を決められる:

    60 fps、8 秒 (480 コマ)、320x180。画面 = 真ん中の 160x90、その外側 (10 % 広げた枠) = 周り。
    コマ 60〜419 の偶数コマで画面が変わる (30 fps)。ただしコマ 200〜209 は変わらない (12 コマの止まり)。
    コマ 360〜419 (6 秒目) は周りも毎コマ変わる (視点が動いた)。
    左上の目印: コマ 120 から赤、コマ 300 から緑 (2.0 秒と 5.0 秒)。
    音 (あれば): 1.0〜5.0 秒だけ 440 Hz。
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import analyze_recording as ar  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                reason="ffmpeg と ffprobe が必要")

W, H, FPS, FRAMES = 320, 180, 60, 480
REGION = (80, 45, 160, 90)


def frames_of(seed=1):
    rng = np.random.default_rng(seed)
    background = rng.integers(0, 256, (H, W, 3), dtype=np.uint8)
    level = 128
    for i in range(FRAMES):
        if 360 <= i < 420:
            background = rng.integers(0, 256, (H, W, 3), dtype=np.uint8)   # 視点が動いて、周りが毎コマ変わる
        if 60 <= i < 420 and i % 2 == 0 and not 200 <= i < 210:
            level = 40 + ((i - 60) // 2 * 37) % 180                         # 画面が変わる (前と 37 以上違う)
        frame = background.copy()
        x, y, w, h = REGION
        frame[y:y + h, x:x + w] = level
        frame[4:24, 4:24] = (255, 0, 0) if 120 <= i < 300 else (0, 255, 0) if i >= 300 else (0, 0, 0)
        yield frame


def make_recording(path, audio):
    """audio: "tone" (1〜5 秒だけ 440 Hz)・"zero" (全部 0)・None (音声なし)。"""
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if audio == "tone":
        cmd += ["-f", "lavfi", "-i", "aevalsrc='if(between(t,1,5),0.5*sin(2*PI*440*t),0)':s=48000:d=8"]
    elif audio == "zero":
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "8"]
    cmd += ["-c:v", "libx264", "-qp", "0", "-preset", "ultrafast", "-pix_fmt", "yuv444p"]
    if audio:
        cmd += ["-c:a", "pcm_s16le", "-shortest"]
    cmd += [str(path)]
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for frame in frames_of():
        process.stdin.write(frame.tobytes())
    process.stdin.close()
    assert process.wait() == 0
    return path


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return make_recording(tmp_path_factory.mktemp("rec") / "tone.mkv", "tone")


@pytest.fixture(scope="module")
def report_of_tone(tone):
    return ar.analyze(tone, region=REGION, markers=["red=4,4,20,20,255,0,0", "green=4,4,20,20,0,255,0"])


def test_basic_facts(report_of_tone):
    r = report_of_tone
    assert r["fps"] == pytest.approx(60) and r["frames"] == FRAMES and r["size"] == [W, H]
    assert r["duration_s"] == pytest.approx(8.0, abs=0.05)
    assert r["region"] == list(REGION)


def test_updates_per_second_and_stillness(report_of_tone):
    seconds = {s["second"]: s for s in report_of_tone["per_second"]}
    assert seconds[0]["updates"] == 0 and seconds[7]["updates"] == 0
    assert seconds[1]["updates"] == 30 and seconds[2]["updates"] == 30
    assert seconds[3]["updates"] == 25            # 12 コマの止まりで 5 回減る
    assert seconds[5]["updates"] == 30
    assert all(seconds[s]["still"] for s in (0, 1, 2, 3, 4, 5, 7))
    assert seconds[6]["still"] is False           # 周りが動いた秒
    summary = report_of_tone["summary"]
    assert summary["still_seconds"] == 7
    assert summary["updates_in_active_still_seconds"] == [30, 30, 25, 30, 30]   # 1〜5 秒 (0 と 7 は流れていない)
    assert summary["median_updates_per_second"] == 30


def test_longest_stall_and_histogram(report_of_tone):
    stalls = report_of_tone["stalls"]
    top = stalls[0]
    assert top["frames"] == 12 and top["seconds"] == pytest.approx(0.2, abs=1e-6)
    assert top["start_s"] == pytest.approx(198 / 60, abs=1e-6) and top["still"] is True
    # 止まっていない秒の間に入る更新は、ほかの更新との間隔の数え方から外れる (周りが動いた 6 秒目)
    histogram = report_of_tone["gap_histogram_still"]
    assert histogram["2"] > 100 and histogram["12"] == 1
    assert report_of_tone["first_update_s"] == pytest.approx(1.0, abs=1e-6)
    assert report_of_tone["last_update_s"] == pytest.approx(418 / 60, abs=1e-6)


def test_audio_presence_loudness_and_onset(report_of_tone):
    audio = report_of_tone["audio"]
    assert len(audio) == 1
    track = audio[0]
    assert track["present"] is True and track["all_zero"] is False
    loud = track["loudness_db"]
    assert len(loud) == 8
    assert loud[0] < -90 and loud[7] < -90         # 無音の秒 (リサンプルの余韻が -97 dBFS ほど残ることがある)
    assert -12 < loud[2] < -8          # 振幅 0.5 の正弦波の RMS は約 -9 dBFS
    assert track["onset_s"] == pytest.approx(1.0, abs=0.02)
    # 映像の動き始め (1.0 秒) と音の始まりの差
    assert report_of_tone["audio_minus_video_s"] == pytest.approx(0.0, abs=0.03)


def test_markers_and_the_time_between_them(report_of_tone):
    markers = report_of_tone["markers"]
    assert markers["red"] == pytest.approx(2.0, abs=1e-6) and markers["green"] == pytest.approx(5.0, abs=1e-6)
    assert report_of_tone["marker_delta_s"] == pytest.approx(3.0, abs=1e-6)


def test_all_zero_audio_is_detected(tmp_path):
    path = make_recording(tmp_path / "zero.mkv", "zero")
    r = ar.analyze(path, region=REGION)
    track = r["audio"][0]
    assert track["present"] is True and track["all_zero"] is True and track["onset_s"] is None
    assert "全部 0" in ar.format_report(r)


def test_no_audio_track(tmp_path):
    path = make_recording(tmp_path / "silent.mkv", None)
    r = ar.analyze(path, region=REGION)
    assert r["audio"] == []
    assert "音声トラックなし" in ar.format_report(r)


def test_default_region_is_the_centre_and_the_ring_is_the_border(tone):
    r = ar.analyze(tone)
    assert r["region"] == [80, 45, 160, 90]
    # 周り = 画面を (縦横の 10 %) 広げた外側。この枠の外 (左上の目印) は周りに入らない
    assert r["border_outer"] == [48, 27, 224, 126]
    assert r["summary"]["median_updates_per_second"] == 30


def test_start_and_end_limit_the_range(tone):
    r = ar.analyze(tone, region=REGION, start=1.0, end=4.0)
    assert r["frames"] == 180 and r["start_s"] == 1.0
    assert [s["second"] for s in r["per_second"]] == [1, 2, 3]
    assert r["per_second"][0]["updates"] == 30


def test_threshold_decides_what_counts_as_an_update(tone):
    # 画面の変わりは 37〜143 (値が 37 ずつ増え、180 で戻る)。しきい値をそれより上にすると、更新は 0 回、下なら全部
    r = ar.analyze(tone, region=REGION, threshold=200)
    assert r["summary"]["median_updates_per_second"] == 0


def test_bad_region_is_refused(tone):
    with pytest.raises(ValueError):
        ar.analyze(tone, region=(300, 0, 100, 100))      # 画面の外にはみ出す
    with pytest.raises(ValueError):
        ar.parse_region("1,2,3")


def test_cli_prints_the_report_and_writes_json(tone, tmp_path, capsys):
    out = tmp_path / "r.json"
    code = ar.main([str(tone), "--region", "80,45,160,90", "--marker", "red=4,4,20,20,255,0,0",
                    "--marker", "green=4,4,20,20,0,255,0", "--json", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert "1 秒あたりの更新" in text and "一番長い止まり" in text and "red" in text and "3.000" in text
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["marker_delta_s"] == pytest.approx(3.0, abs=1e-6)


def test_cli_missing_file_is_an_error(tmp_path, capsys):
    assert ar.main([str(tmp_path / "none.mkv")]) == 1
    assert "見つかりません" in capsys.readouterr().err


def test_help_prints_without_error(capsys):
    # "10 %" in a help string made argparse fail on --help (it formats % itself).
    with pytest.raises(SystemExit) as exit_info:
        ar.main(["--help"])
    assert exit_info.value.code == 0
    assert "--border" in capsys.readouterr().out


# --- P0-2: 試験用の動画 (scripts/make_sync_test_video.py) と、光・クリック・コマの符号の読み取り ---

import make_sync_test_video as sync  # noqa: E402

CODE_SIZE = (320, 180)


def code_strip(value, bits=sync.CODE_BITS, size=CODE_SIZE):
    """sync_frame のコマの、下の端の符号の帯だけを灰色で (領域, 灰色のコマ)。"""
    frame = sync.sync_frame(value, size=size, bits=bits).mean(axis=2)
    return sync.code_region(size), frame


@pytest.mark.parametrize("value", [0, 1, 1023])
def test_decode_frame_code_reads_ten_bits(value):
    region, gray = code_strip(value, bits=10)
    assert ar.decode_frame_code(gray, region, bits=10) == value


def test_decode_frame_code_reads_the_largest_default_number():
    region, gray = code_strip(2 ** sync.CODE_BITS - 1)
    assert ar.decode_frame_code(gray, region) == 2 ** sync.CODE_BITS - 1


def test_decode_frame_code_refuses_a_square_whose_halves_agree():
    # 四角の左右は必ず白黒が逆。両方が同じ色なら、その四角は読めない (画面が隠れた・混ざったコマ)
    region, gray = code_strip(5)
    x, y, w, h = region
    cell = w / sync.CODE_BITS
    gray[y:y + h, int(x + 3 * cell):int(x + 4 * cell)] = 255
    assert ar.decode_frame_code(gray, region) is None


def test_decode_frame_code_refuses_a_frame_without_the_strip():
    region, _gray = code_strip(5)
    assert ar.decode_frame_code(np.full((CODE_SIZE[1], CODE_SIZE[0]), 90.0), region) is None


def test_frame_code_survives_the_image_mode_downscale():
    # 画像モードは 128x72 まで縮める。縮めて戻した (ぼけた) コマでも読める
    region, gray = code_strip(1234)
    small = gray.reshape(36, 5, 64, 5).mean(axis=(1, 3))                      # 64x36 (128x72 より粗い)
    blurred = np.repeat(np.repeat(small, 5, axis=0), 5, axis=1)
    assert ar.decode_frame_code(blurred, region) == 1234


def test_sync_frames_hold_repeats_each_picture():
    codes = [code for code, _frame in sync.sync_frames(seconds=1, fps=20, hold=2)]
    assert codes[:6] == [0, 0, 1, 1, 2, 2] and len(codes) == 20


def test_sync_frames_flash_on_the_first_frame_of_each_second():
    flashes = [i for i, (_code, frame) in enumerate(sync.sync_frames(seconds=3, fps=20))
               if frame[sync.flash_region(CODE_SIZE)[1] + 2, CODE_SIZE[0] // 2].min() == 255]
    assert flashes == [0, 20, 40]


def _write(path, frames, fps, audio=None):
    w, h = CODE_SIZE
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    if audio:
        cmd += ["-f", "lavfi", "-i", audio]
    cmd += ["-c:v", "libx264", "-qp", "0", "-preset", "ultrafast", "-pix_fmt", "yuv444p"]
    if audio:
        cmd += ["-c:a", "pcm_s16le", "-shortest"]
    process = subprocess.Popen(cmd + [str(path)], stdin=subprocess.PIPE)
    for frame in frames:
        process.stdin.write(frame.tobytes())
    process.stdin.close()
    assert process.wait() == 0
    return path


def test_make_sync_test_video_writes_a_video_with_clicks(tmp_path):
    out = sync.make_sync_test_video(tmp_path / "sync.mp4", seconds=3, fps=20)
    info = ar.probe(out)
    assert (info["width"], info["height"]) == CODE_SIZE and info["fps"] == pytest.approx(20)
    assert info["audio_tracks"] == 1


def test_flash_and_click_offset_is_measured(tmp_path):
    out = sync.make_sync_test_video(tmp_path / "late.mp4", seconds=4, fps=20, click_offset=0.15)
    r = ar.analyze(out, flash=sync.flash_region(CODE_SIZE))
    assert len(r["flashes"]) == 4 and len(r["clicks"]) == 4
    assert r["sync_offsets_s"] == pytest.approx([0.15] * 4, abs=0.02)
    assert r["sync_offset_max_s"] == pytest.approx(0.15, abs=0.02)


def test_frame_code_finds_a_dropped_frame_and_a_rewind(tmp_path):
    # コマ 10 を抜き (前への飛び 1 回)、コマ 42 の後に 40 へ戻って続ける (後ろへの飛び 1 回)
    frames = [frame for _code, frame in sync.sync_frames(seconds=3, fps=20)]
    order = [i for i in range(43) if i != 10] + list(range(40, 60))
    rec = _write(tmp_path / "jumps.mkv", [frames[i] for i in order], 20)
    r = ar.analyze(rec, frame_code=sync.code_region(CODE_SIZE))
    assert r["frame_codes"][:12] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12]
    assert r["forward_jumps"] == {"count": 1, "max": 2}
    assert r["backward_jumps"] == {"count": 1, "max": 2}
    assert r["unreadable_frames"] == 0


def test_flash_and_frame_code_are_off_by_default(report_of_tone):
    for key in ("flashes", "clicks", "sync_offsets_s", "frame_codes", "backward_jumps", "forward_jumps"):
        assert key not in report_of_tone


def test_cli_takes_flash_and_frame_code(tmp_path, capsys):
    out = sync.make_sync_test_video(tmp_path / "cli.mp4", seconds=2, fps=20)
    flash = ",".join(map(str, sync.flash_region(CODE_SIZE)))
    code = ",".join(map(str, sync.code_region(CODE_SIZE)))
    js = tmp_path / "out.json"
    assert ar.main([str(out), "--flash", flash, "--frame-code", code, "--json", str(js)]) == 0
    text = capsys.readouterr().out
    assert "音 − 映像" in text and "後ろへの飛び" in text
    data = json.loads(js.read_text(encoding="utf-8"))
    assert data["backward_jumps"]["count"] == 0 and len(data["flashes"]) == 2
    # 符号化 (H.264・yuv420p) の後でも全部のコマが読める
    assert data["frame_codes"] == list(range(40)) and data["unreadable_frames"] == 0


def test_sync_video_cli_writes_the_file(tmp_path):
    out = tmp_path / "s.mp4"
    assert sync.main([str(out), "--seconds", "1", "--hold", "2"]) == 0
    assert out.is_file()
