"""字幕のファイル (.srt・.vtt) の読み込み (subtitles.py)。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from subtitles import MAX_CUE_CHARS, MAX_CUES, find_subtitle_file, load_subtitles  # noqa: E402

NL = chr(10)
SRT = NL.join([
    "1", "00:00:01,000 --> 00:00:02,500", "こんにちは", "",
    "2", "00:00:03,000 --> 00:00:04,000", "二行目の", "字幕です", "",
])
EXPECTED = [(1000, 2500, "こんにちは"), (3000, 4000, "二行目の" + NL + "字幕です")]


def test_srt_cues_are_read():
    cues, warnings = load_subtitles(SRT.encode("utf-8"), "movie.srt")
    assert cues == EXPECTED
    assert warnings == []


def test_srt_without_numbers_and_with_dots_is_read():
    text = NL.join(["00:00:01.000 --> 00:00:02.500", "こんにちは", "", "", "00:00:03.000 --> 00:00:04.000", "二行目の", "字幕です"])
    assert load_subtitles(text.encode("utf-8"), "movie.srt")[0] == EXPECTED


def test_every_common_text_encoding_reads_the_same():
    crlf = SRT.replace(NL, chr(13) + NL)
    for data in (SRT.encode("utf-8"), b"\xef\xbb\xbf" + SRT.encode("utf-8"), SRT.encode("utf-16"), crlf.encode("cp932")):
        cues, warnings = load_subtitles(data, "movie.srt")
        assert cues == EXPECTED, data[:8]
        assert warnings == []


def test_webvtt_is_read_and_notes_are_skipped():
    text = NL.join(["WEBVTT", "", "NOTE これは説明", "", "STYLE", "::cue { color: red }", "",
                    "intro", "00:01.000 --> 00:02.500 align:start", "こんにちは", "",
                    "01:00:03.000 --> 01:00:04.000", "あと"])
    cues, warnings = load_subtitles(text.encode("utf-8"), "movie.vtt")
    assert cues == [(1000, 2500, "こんにちは"), (3603000, 3604000, "あと")]
    assert warnings == []


def test_tags_are_removed_and_long_cues_are_shortened():
    text = NL.join(["00:00:01,000 --> 00:00:02,000", "<i>こんにちは</i>{\\an8}", "",
                    "00:00:03,000 --> 00:00:04,000", "一", "二", "三", "",
                    "00:00:05,000 --> 00:00:06,000", "あ" * 201])
    cues, _ = load_subtitles(text.encode("utf-8"), "movie.srt")
    assert cues[0][2] == "こんにちは"
    assert cues[1][2] == "一" + NL + "二 三"
    assert MAX_CUE_CHARS == 200
    assert len(cues[2][2]) == 200 and cues[2][2].endswith("…")


def test_backward_cues_are_dropped_and_the_rest_are_sorted():
    text = NL.join(["00:00:05,000 --> 00:00:06,000", "後", "", "00:00:03,000 --> 00:00:02,000", "逆", "",
                    "00:00:01,000 --> 00:00:02,000", "先"])
    cues, _ = load_subtitles(text.encode("utf-8"), "movie.srt")
    assert [c[2] for c in cues] == ["先", "後"]


def test_too_many_cues_are_cut_with_a_warning():
    assert MAX_CUES == 5000
    lines = []
    for i in range(5001):
        lines += [f"{i // 3600000:02d}:{i // 60000 % 60:02d}:{i // 1000 % 60:02d},{i % 1000:03d} --> "
                  f"{(i + 1) // 3600000:02d}:{(i + 1) // 60000 % 60:02d}:{(i + 1) // 1000 % 60:02d},{(i + 1) % 1000:03d}", "x", ""]
    cues, warnings = load_subtitles(NL.join(lines).encode("utf-8"), "many.srt")
    assert len(cues) == 5000
    assert warnings


def test_broken_files_give_no_cues_and_a_warning():
    for data in (b"just some words" + NL.encode() + b"no times here", b"\x00\xff\x00\xfe\x81", b""):
        cues, warnings = load_subtitles(data, "broken.srt")
        assert cues == []
        assert warnings


def test_the_subtitle_next_to_a_video_is_found(tmp_path):
    video = tmp_path / "movie.mp4"
    video.write_bytes(b"")
    assert find_subtitle_file(video) is None
    (tmp_path / "movie.VTT").write_text("WEBVTT", encoding="utf-8")
    assert find_subtitle_file(video).name == "movie.VTT"
    (tmp_path / "movie.srt").write_text("", encoding="utf-8")
    assert find_subtitle_file(video).name == "movie.srt"


def test_an_uploaded_subtitle_file_is_read_and_logged():
    from subtitles import cues_from_upload

    logs = []
    assert cues_from_upload(SRT.encode("utf-8"), "movie.srt", logs.append) == EXPECTED
    assert any("movie.srt" in line for line in logs)
    logs.clear()
    assert cues_from_upload(b"\x00\xff\x00\xfe\x81", "broken.srt", logs.append) is None
    assert logs


def test_srt_without_blank_lines_between_cues_is_split_at_each_timing():
    text = NL.join(["1", "00:00:01,000 --> 00:00:02,000", "A", "2", "00:00:03,000 --> 00:00:04,000", "B"])
    cues, warnings = load_subtitles(text.encode("utf-8"), "movie.srt")
    assert cues == [(1000, 2000, "A"), (3000, 4000, "B")]
    assert warnings == []


def test_dropped_cues_are_counted_in_a_warning():
    text = NL.join(["00:00:03,000 --> 00:00:02,000", "逆", "", "00:00:01,000 --> 00:00:02,000", "先"])
    cues, warnings = load_subtitles(text.encode("utf-8"), "movie.srt")
    assert [c[2] for c in cues] == ["先"]
    assert any("1" in w and "movie.srt" in w for w in warnings), warnings


def test_only_ass_style_overrides_in_braces_are_removed():
    text = NL.join(["00:00:01,000 --> 00:00:02,000", "{\\an8}上 {not a tag}"])
    cues, _ = load_subtitles(text.encode("utf-8"), "movie.srt")
    assert cues[0][2] == "上 {not a tag}"


@pytest.mark.parametrize("name", ["a.srt", "a.vtt"])
@pytest.mark.parametrize("text", ["x < y and y > z", "1<2 and 3>2", "I <3 you -> always", "<笑> ただいま <3", "a <- b -> c", "<Tokyo, 1999>"])
def test_text_between_angle_brackets_stays(name, text):
    """< と > の間を全部タグと見なして、「x < y and y > z」の真ん中が消えていた。"""
    cues, _ = load_subtitles(NL.join(["00:00:01.000 --> 00:00:02.000", text]).encode(), name)
    assert cues == [(1000, 2000, text)]


@pytest.mark.parametrize("line, shown", [
    ('<font color="#ffff00">黄色</font> <B>太字</B><br>', "黄色 太字"),
    ("<font face=Arial size=12>x < y</font>", "x < y"),
    ("<v Roger Bingham>やあ</v>", "やあ"), ("<v.loud Mary>Hi", "Hi"),
    ("<c.yellow.bg_blue>色</c> <i.foo>斜め</i>", "色 斜め"),
    ("<lang en-GB>Hello</lang>", "Hello"),
    ("<00:00:01.500>カラ<00:01.750><c>オケ</c>", "カラオケ"),
    ("<ruby>漢<rt>かん</rt></ruby>", "漢かん"),
    ('<span class="a">あ</span><u>い</u><s>う</s>', "あいう"),
])
def test_real_tags_are_still_removed(line, shown):
    cues, _ = load_subtitles(NL.join(["WEBVTT", "", "00:01.000 --> 00:02.000", line]).encode(), "a.vtt")
    assert cues == [(1000, 2000, shown)]
