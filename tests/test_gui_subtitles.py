"""Windows 版の字幕の決め方 (自動で見つける・選んだもの・外したもの) と、読めないファイルの扱い。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from subtitles import read_subtitles_for, subtitle_for  # noqa: E402

SRT = "1\n00:00:01,000 --> 00:00:02,000\nこんにちは\n"


def test_the_subtitle_next_to_the_video_is_used_unless_another_was_chosen(tmp_path):
    video = tmp_path / "movie.mp4"
    video.write_bytes(b"")
    beside = tmp_path / "movie.srt"
    beside.write_text(SRT, encoding="utf-8")
    other = tmp_path / "other.vtt"
    other.write_text("WEBVTT\n\n00:01.000 --> 00:02.000\nやあ\n", encoding="utf-8")
    assert subtitle_for(video, {}) == beside
    assert subtitle_for(video, {str(video): other}) == other
    assert subtitle_for(video, {str(video): None}) is None


def test_reading_logs_what_it_found_and_never_raises(tmp_path):
    video = tmp_path / "movie.mp4"
    video.write_bytes(b"")
    logs = []
    assert read_subtitles_for(video, {}, logs.append) is None
    assert logs == []
    (tmp_path / "movie.srt").write_text(SRT, encoding="utf-8")
    assert read_subtitles_for(video, {}, logs.append) == [(1000, 2000, "こんにちは")]
    assert any("movie.srt" in line for line in logs)
    broken = tmp_path / "broken.srt"
    broken.write_bytes(b"\x00\xff\x00\xfe\x81")
    logs.clear()
    assert read_subtitles_for(video, {str(video): broken}, logs.append) is None
    assert logs
    logs.clear()
    assert read_subtitles_for(video, {str(video): tmp_path / "gone.srt"}, logs.append) is None
    assert logs


# --- 画面: 字幕を選ぶ・外す・見せる (Tk の画面は test_gui_app と同じものを使い回す) ---
import video_player_gui as gui  # noqa: E402
from test_gui_app import app, shared_app  # noqa: E402,F401 (フィクスチャ)


def test_the_window_shows_chooses_and_removes_a_video_s_subtitles(app, tmp_path, monkeypatch):
    video = tmp_path / "movie.mp4"
    video.write_bytes(b"")
    (tmp_path / "movie.srt").write_text(SRT, encoding="utf-8")
    other = tmp_path / "other.vtt"
    other.write_text("WEBVTT\n\n00:01.000 --> 00:02.000\nやあ\n", encoding="utf-8")
    app._remove_subtitle()
    assert app.shown and app.shown[-1][0] == "showwarning"
    app.add_video_path(video)
    app.video_tree.selection_set(app.video_tree.get_children()[0])
    app._show_subtitle()
    assert "movie.srt" in app.subtitle_var.get()
    monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kw: str(other))
    app._choose_subtitle()
    assert app.subtitle_choices[str(video)] == other
    assert "other.vtt" in app.subtitle_var.get()
    app._remove_subtitle()
    assert app.subtitle_choices[str(video)] is None
    assert "other.vtt" not in app.subtitle_var.get() and "movie.srt" not in app.subtitle_var.get()


def test_with_no_video_selected_the_subtitle_buttons_ask_to_select_one(app, tmp_path, monkeypatch):
    """何も選んでいないとき、「字幕を選ぶ」は動画を選ぶように知らせる (一覧の先頭の動画に黙って付けない)。"""
    first, second = tmp_path / "first.mp4", tmp_path / "second.mp4"
    for video in (first, second):
        video.write_bytes(b"")
    (tmp_path / "first.srt").write_text(SRT, encoding="utf-8")
    other = tmp_path / "other.vtt"
    other.write_text("WEBVTT\n\n00:01.000 --> 00:02.000\nやあ\n", encoding="utf-8")
    app.add_video_path(first)
    app.add_video_path(second)
    app.video_tree.selection_remove(*app.video_tree.selection())
    monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kw: str(other))
    app._choose_subtitle()
    assert str(first) not in app.subtitle_choices and str(second) not in app.subtitle_choices
    assert app.shown and app.shown[-1][0] == "showwarning"
    app._show_subtitle()
    assert app.subtitle_var.get() == ""


def test_an_mmd_row_takes_no_subtitles_but_a_vox_row_does(app, tmp_path, monkeypatch):
    """MMD (.pmx) の行には字幕を付けない (作るときにその行の字幕を読まないので)。選ぶと、動画を選ぶように知らせる。
    .vox の行は、作るときにその .vox のパスで字幕を読むので、今までどおり付けられる。"""
    other = tmp_path / "other.srt"
    other.write_text(SRT, encoding="utf-8")
    monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kw: str(other))
    for name, takes in (("doll.pmx", False), ("ball.vox", True)):
        path = tmp_path / name
        path.write_bytes(b"x")
        app.video_tree.delete(*app.video_tree.get_children())
        app.add_video_path(path)
        app.video_tree.selection_set(app.video_tree.get_children()[0])
        app.shown.clear()
        app._choose_subtitle()
        assert (str(path) in app.subtitle_choices) is takes, name
        if not takes:
            assert app.shown and app.shown[-1][0] == "showwarning", name
            app._show_subtitle()
            assert app.subtitle_var.get() == "", name
