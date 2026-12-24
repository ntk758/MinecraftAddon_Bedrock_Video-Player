"""Windows 版の画面 (PackBuilderApp) を実際に作って確かめる: 動画 ID の重複・数字の ID、設定の確認、はじめてガイド。

画面を出せない環境 (CI の Linux など、ディスプレイが無い) では skip する。設定ファイルは読み書きしない。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

tk = pytest.importorskip("tkinter")

import tkinter.font as tkfont  # noqa: E402

import pack_builder  # noqa: E402
import video_player_gui as gui  # noqa: E402
from gui_i18n import LOCALES  # noqa: E402


@pytest.fixture(scope="module")
def shared_app():
    """画面は 1 つだけ作って使い回す (Tk を何度も作り直すと、環境によって Tcl の初期化に失敗することがある)。"""
    patch = pytest.MonkeyPatch()
    # 利用者の設定 (言語・はじめてガイドを出したか) を読まない・書かない
    patch.setattr(gui, "load_settings", lambda: {"wizard_shown": True})
    patch.setattr(gui, "save_settings", lambda settings: None)
    shown = []
    for name in ("showerror", "showwarning", "showinfo"):
        patch.setattr(gui.messagebox, name, lambda title, text, _name=name, **kw: shown.append((_name, text)))
    patch.setattr(gui.messagebox, "askyesno", lambda *args, **kw: False)
    try:
        application = gui.PackBuilderApp(language="en")
    except tk.TclError as error:
        patch.undo()
        pytest.skip(f"画面を作れない: {error}")
    application.withdraw()
    application.shown = shown
    yield application
    application.destroy()
    patch.undo()


@pytest.fixture
def app(shared_app, tmp_path):
    """テストごとに、動画の一覧・入力・言語・はじめてガイドを最初の状態に戻す。"""
    application = shared_app
    if application.wizard is not None and application.wizard.window.winfo_exists():
        application.wizard.window.destroy()
    application.wizard = None
    application.change_language("en")
    application.video_tree.delete(*application.video_tree.get_children())
    application.building = False
    application.namespace_var.set("badapple")
    application.keyframe_interval_var.set(30)
    application.output_var.set(str(tmp_path / "out.mcaddon"))
    application.shown.clear()
    return application


def test_numeric_file_names_get_distinct_ids(app, tmp_path):
    """数字だけの名前 (123.png) を 2 つ足すと、2 つ目は別の ID になる (以前は同じ ID のままアドオンが壊れていた)。"""
    (tmp_path / "dup").mkdir()
    first = app.add_video_path(tmp_path / "123.png")
    second = app.add_video_path(tmp_path / "dup" / "123.png")
    third = app.add_video_path(tmp_path / "007.png")
    assert [first, second, third] == ["123", "123_2", "007"]
    # 一覧から読み直しても文字のまま ("007" が 7 にならない)
    assert app.video_ids() == ["123", "123_2", "007"]


def test_file_names_without_usable_letters_get_a_readable_id(app, tmp_path):
    """日本語だけの名前は video になる (以前は「______」。コマンドで打ちにくい)。規則はブラウザ版 (web/app.js) と同じ。"""
    ids = [app.add_video_path(tmp_path / name) for name in ("テスト 動画.mp4", "別の動画.mp4", "My Clip (1).mp4", "_歌_live_.mp4")]
    assert ids == ["video", "video_2", "my_clip_1", "live"]


def test_audio_is_cut_to_the_chosen_length(app, tmp_path, monkeypatch):
    """長さを指定したら音声も同じ秒数で切り、終わりより後に始まるチャンクは入れない (以前は音声だけ全部入っていた)。"""
    commands = []

    def fake_run(command):
        commands.append(command)
        for n in range(3):  # ffmpeg が切れ端のチャンクを 1 つ余分に書いた場合
            (tmp_path / "sounds" / f"chunk_{n}.ogg").write_bytes(b"OggS" + bytes([n]))

    monkeypatch.setattr(app, "_run", fake_run)
    monkeypatch.setattr(gui, "has_audio_stream", lambda ffmpeg, video: True)
    chunks = app._extract_audio("ffmpeg", tmp_path / "in.mp4", tmp_path / "sounds", 20.0)
    assert commands[0][commands[0].index("-t") + 1] == "20"
    assert sorted(n for n, _kind, _data in chunks) == [0, 1]
    # 指定が無ければ今までどおり全部
    chunks = app._extract_audio("ffmpeg", tmp_path / "in.mp4", tmp_path / "sounds")
    assert "-t" not in commands[1] and len(chunks) == 3


def test_a_video_without_audio_is_reported_plainly(app, tmp_path, monkeypatch):
    """音声の無い動画は、切り出しを試さずに「音声がありません」と知らせる (以前は「終了コード 4294967274 で失敗」)。"""
    ran = []
    monkeypatch.setattr(app, "_run", ran.append)
    monkeypatch.setattr(gui, "has_audio_stream", lambda ffmpeg, video: False)
    while not app.messages.empty():
        app.messages.get()
    assert app._extract_audio("ffmpeg", tmp_path / "in.mp4", tmp_path / "sounds") == []
    assert not ran and app.messages.get() == app.tr("build.no_audio")
    assert gui.signed_exit_code(4294967274) == -22 and gui.signed_exit_code(1) == 1


def test_ids_survive_a_language_switch(app, tmp_path):
    app.add_video_path(tmp_path / "007.png")
    app.add_video_path(tmp_path / "2024_01_05.mp4")
    app.change_language("ja")
    assert app.video_ids() == ["007", "2024_01_05"]


def test_editing_an_id_to_an_existing_one_is_refused(app, tmp_path, monkeypatch):
    from tkinter import simpledialog

    app.add_video_path(tmp_path / "a.mp4")
    app.add_video_path(tmp_path / "b.mp4")
    rows = app.video_tree.get_children()
    app.video_tree.selection_set(rows[1])
    monkeypatch.setattr(simpledialog, "askstring", lambda *args, **kw: "a")
    app._edit_video_id()
    assert app.video_ids() == ["a", "b"]
    assert app.shown and "a" in app.shown[-1][1]
    monkeypatch.setattr(simpledialog, "askstring", lambda *args, **kw: "c")
    app._edit_video_id()
    assert app.video_ids() == ["a", "c"]


def _ready_to_build(app, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    app.add_video_path(video)


@pytest.mark.parametrize("namespace", ["my-pack", "my.pack", "BAD", "minecraft", ""])
def test_namespaces_that_cannot_be_command_names_are_refused(app, tmp_path, namespace):
    _ready_to_build(app, tmp_path)
    app.namespace_var.set(namespace)
    app._start_build()
    assert not app.building
    assert app.shown[-1][0] == "showerror"


def test_the_command_hint_warns_when_only_the_pack_name_is_changed(app):
    """名前だけ変えたアドオンは別のパックになるが、接頭辞が同じほかのアドオンと同じワールドでは動かない。"""
    hint = lambda: app.command_hint.cget("text")  # noqa: E731
    warning = app.tr("pack.shared_prefix", ns="badapple")
    before = app.pack_name_var.get()
    try:
        assert warning not in hint()
        app.pack_name_var.set("My Movie")
        assert hint().endswith(warning) and "/badapple:setup" in hint()
        app.namespace_var.set("movie")
        assert hint() == app.tr("pack.hint", ns="movie")
    finally:
        app.pack_name_var.set(before)


def test_a_too_long_namespace_is_refused_before_the_build_starts(app, tmp_path, monkeypatch):
    """接頭辞の長さは組み立て (check_names) と画像モードの変換でしか見ておらず、変換を全部終えてから止まっていた (#186)。"""
    started = []
    monkeypatch.setattr(gui.threading, "Thread", lambda *args, **kw: started.append(kw) or type("T", (), {"start": lambda self: None})())
    _ready_to_build(app, tmp_path)
    app.namespace_var.set("a" * (gui.MAX_NAMESPACE_LENGTH + 1))
    app._start_build()
    assert not started and not app.building
    assert app.shown[-1][0] == "showerror" and str(gui.MAX_NAMESPACE_LENGTH) in app.shown[-1][1]


@pytest.mark.parametrize("keyframe", ["", "-5", "abc"])
def test_a_bad_keyframe_interval_is_refused_before_the_build_starts(app, tmp_path, keyframe):
    _ready_to_build(app, tmp_path)
    app.tk.globalsetvar(str(app.keyframe_interval_var), keyframe)
    app._start_build()
    assert not app.building
    assert app.shown[-1][0] == "showerror"


def test_wizard_label_goes_back_when_the_build_does_not_start(app, tmp_path):
    _ready_to_build(app, tmp_path)
    app._open_wizard()
    app.namespace_var.set("BAD NS")
    app.wizard.build()
    assert not app.building
    assert app.wizard.build_label.cget("text") == app.tr("wizard.build_hint")


def test_language_switch_reopens_the_wizard(app):
    app._open_wizard()
    app.change_language("ja")
    assert app.wizard is not None and app.wizard.window.winfo_exists()
    assert app.wizard.window.title() == app.tr("wizard.title")


def test_duplicate_video_ids_are_refused_when_packing():
    """同じ ID が 2 つあると videos.js の import がぶつかってアドオン全体が読み込めないので、組み立てで止める。"""
    video = {"id": "a", "title": "a", "frames_js": 'export const FRAME_DATA = {"frame_count":1,"width":1,"height":1};',
             "thumbnail": None, "sounds": []}
    with pytest.raises(ValueError, match="a"):
        pack_builder.build_addon_bytes([video, dict(video)], "P", "ns")


def test_a_failed_build_adds_the_likely_cause(app):
    """作るのに失敗したとき、直前のログから原因を見分けて、ログとエラーの画面に 1 行足す (TODO.md の P1-6)。"""
    app.building = True
    app.messages.put("Traceback (most recent call last):")
    app.messages.put("numpy._core._exceptions._ArrayMemoryError: Unable to allocate 3.1 GiB")
    app.messages.put(("error", app.tr("build.cmd_failed", code=1)))
    app._drain_messages()
    assert app.shown[-1][0] == "showerror"
    assert app.tr("hint.memory") in app.shown[-1][1]
    assert app.tr("hint.memory") in app.log.get("1.0", "end")


def test_flat_areas_checkbox_adds_the_option_only_when_checked(app):
    """「平らな面のムラを減らす」: 切っているときは何も足さない (今までと同じ出力)、入れると --flat-areas を足す (TODO.md の P2-1)。"""
    assert gui.PackBuilderApp._flat_areas_args(app) == []
    app.flat_areas_var.set(True)
    try:
        assert gui.PackBuilderApp._flat_areas_args(app) == ["--flat-areas", gui.FLAT_AREAS_CHOICE]
    finally:
        app.flat_areas_var.set(False)


@pytest.mark.parametrize("block, asked", [(False, False), (True, True)])
def test_the_block_load_warning_is_only_for_block_videos(app, tmp_path, monkeypatch, block, asked):
    """重い設定の確かめ (ブロックを置く負荷) は、ブロックモードの動画を作るときだけ出す。MMD の人物だけ (ブロックの立体なし)
    のときにも、メインの画面の幅・高さから「重い」と聞いていた (v6.43.0 の総合テスト)。"""
    from gui_mmd import default_settings, glass_settings

    model = tmp_path / "doll.pmx"
    model.write_bytes(b"pmx")
    app.add_video_path(model)
    app.mmd_motions[str(model)] = str(tmp_path / "dance.vmd")
    app.mmd_glass[str(model)] = glass_settings({**default_settings(), "figure": True, "rendered": False, "block": block})
    app.width_var.set(256)
    app.height_var.set(256)
    app.fps_var.set(20)
    questions, started = [], []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda title, text, **kw: questions.append(text) or False)
    monkeypatch.setattr(gui.threading, "Thread", lambda *args, **kw: type("T", (), {"start": lambda self: started.append(1)})())
    try:
        app._start_build()
        heavy = [text for text in questions if text.startswith(app.tr("warn.heavy", ms="").split("{")[0][:20])]
        assert bool(heavy) is asked, (questions, app.shown)
        assert bool(started) is not asked
    finally:
        app.mmd_motions.pop(str(model), None)
        app.mmd_glass.pop(str(model), None)
        app.building = False
        app.progress.stop()
        app.build_button.configure(state="normal")
        app.cancel_button.configure(state="disabled")
        app.language_box.configure(state="readonly")
        app.width_var.set(64)
        app.height_var.set(64)
        app.fps_var.set(10)


# --- URL から取り込む (スクリーンシステムの Phase 5、案 A) ---

def _pump(app, until, limit=200):
    import time
    for _ in range(limit):
        app.update()
        if until():
            return True
        time.sleep(0.02)
    return False


def test_url_dialog_needs_the_rights_check(app, tmp_path):
    from gui_url import UrlImportDialog
    dialog = UrlImportDialog(app, app.tr, tmp_path, probe=lambda p: (64, 36))
    try:
        assert str(dialog.download_button["state"]) == "disabled"
        dialog.url_var.set("https://example.com/a.mp4")
        app.update()
        assert str(dialog.download_button["state"]) == "disabled"
        dialog.rights_var.set(True)
        app.update()
        assert str(dialog.download_button["state"]) == "normal"
        dialog.url_var.set("  ")
        app.update()
        assert str(dialog.download_button["state"]) == "disabled"
    finally:
        dialog.destroy()


def test_url_dialog_refuses_a_bad_url_without_downloading(app, tmp_path):
    from gui_url import UrlImportDialog
    called = []
    dialog = UrlImportDialog(app, app.tr, tmp_path, probe=lambda p: (64, 36),
                             download=lambda *a, **k: called.append(a))
    try:
        dialog.url_var.set("file:///C:/Windows/win.ini")
        dialog.rights_var.set(True)
        dialog.start()
        app.update()
        assert called == [] and dialog.result is None
        assert dialog.status_var.get() == app.tr("url.bad_url")
    finally:
        dialog.destroy()


def test_url_dialog_downloads_and_returns_the_file(app, tmp_path):
    from gui_url import UrlImportDialog

    def fake_download(url, dest_dir, progress=None, cancel=None, **kwargs):
        path = dest_dir / "download_x.mp4"
        path.write_bytes(b"v")
        progress(1, 1)
        return path

    dialog = UrlImportDialog(app, app.tr, tmp_path, probe=lambda p: (64, 36), download=fake_download)
    dialog.url_var.set("https://example.com/a.mp4")
    dialog.rights_var.set(True)
    dialog.keep_var.set(True)
    dialog.start()
    assert _pump(app, lambda: not dialog.winfo_exists())
    assert dialog.result == (tmp_path / "download_x.mp4", True)


def test_url_dialog_reports_a_non_video(app, tmp_path):
    from gui_url import UrlImportDialog

    def fake_download(url, dest_dir, **kwargs):
        path = dest_dir / "download_x.bin"
        path.write_bytes(b"hello")
        return path

    dialog = UrlImportDialog(app, app.tr, tmp_path, probe=lambda p: None, download=fake_download)
    try:
        dialog.url_var.set("https://example.com/a.txt")
        dialog.rights_var.set(True)
        dialog.start()
        assert _pump(app, lambda: dialog.status_var.get() == app.tr("url.not_video"))
        assert dialog.result is None and not (tmp_path / "download_x.bin").exists()
        assert str(dialog.download_button["state"]) == "normal"
    finally:
        dialog.destroy()


def test_downloaded_videos_join_the_list_and_are_removed_on_close(app, tmp_path, monkeypatch):
    kept, dropped = tmp_path / "download_k.mp4", tmp_path / "download_d.mp4"
    kept.write_bytes(b"1")
    dropped.write_bytes(b"2")
    video_id = app.add_downloaded_video(dropped, keep=False, host="example.com")
    app.add_downloaded_video(kept, keep=True, host="example.com")
    assert video_id in app.video_ids()
    app.cleanup_url_downloads()
    assert kept.exists() and not dropped.exists()



def _comboboxes(widget):
    for child in widget.winfo_children():
        if isinstance(child, gui.ttk.Combobox):
            yield child
        yield from _comboboxes(child)


@pytest.mark.parametrize("language", sorted(LOCALES))
def test_every_choice_fits_in_its_box(app, language):
    """どの言語でも、選択肢の文字が Combobox の幅で切れない。以前は幅を文字数で決めていて、全角の文字や長い翻訳では
    足りず、「対象」が「…(Tier 2、22」で切れ、パレット・明るさ・表示モードなども言語によって切れていた。"""
    app.change_language(language)
    app.update_idletasks()
    boxes = list(_comboboxes(app))
    assert len(boxes) >= 10
    for box in boxes:
        font = tkfont.nametofont(str(box.cget("font")) or "TkTextFont")
        room = int(box.cget("width")) * font.measure("0")
        for value in box.cget("values"):
            assert font.measure(str(value)) <= room, (language, value)


def test_palette_speed_checkbox_adds_the_option_only_when_checked(app):
    """「自動パレットを速く計算する」: 切っているときは何も足さない (大きさ重視の今の出力)、入れると --palette-priority speed。"""
    assert gui.PackBuilderApp._palette_priority_args(app) == []
    app.palette_speed_var.set(True)
    try:
        assert gui.PackBuilderApp._palette_priority_args(app) == ["--palette-priority", "speed"]
    finally:
        app.palette_speed_var.set(False)


# --- 窓の高さ (1080 の画面でも作るボタンとログが見える) ---

@pytest.mark.parametrize("language", ["en", "ja"])
def test_the_window_opens_no_taller_than_the_screen(app, language):
    """窓は画面の高さを超えて開かない (開くときの高さ = 求める高さ)。前は内容の高さ (日本語で約 1510) のまま開き、
    高さ 1440 の画面でも下のログが、1080 の画面では作るボタンまでが画面の外に出ていた。"""
    app.change_language(language)
    app.update_idletasks()
    assert app.winfo_reqheight() <= app.winfo_screenheight() - gui.SCREEN_MARGIN


def test_the_build_button_and_the_log_stay_in_a_short_window(app):
    """窓が内容より低くても、作るボタンと処理ログは窓の中に見える (上の設定はスクロールで見る)。前は作るボタンが窓の外に
    出て、ログは高さ 0 になっていた。"""
    before = app.wm_geometry()
    app.deiconify()
    try:
        app.geometry("1000x800")
        app.update()
        bar = app.build_button.master
        assert bar.winfo_y() + bar.winfo_height() <= app.winfo_height()
        assert app.log.winfo_height() >= 80
    finally:
        app.withdraw()
        app.geometry(before)


def test_the_wheel_scrolls_the_settings_and_leaves_the_choices_alone(app):
    """設定の上でホイールを回すと設定の欄がスクロールし、通った選択肢 (Combobox) の値は変わらない (前は窓がスクロール
    できず、選択肢の上でホイールを回すと値が変わった。スクロールのつもりで設定が変わらないように)。"""
    before = app.wm_geometry()
    app.deiconify()
    try:
        app.geometry("1000x700")
        app.update()
        box = next(_comboboxes(app.scroll_area.body))
        value = box.get()
        top = app.scroll_area.canvas.yview()[0]
        box.event_generate("<MouseWheel>", delta=-120)
        app.update()
        assert box.get() == value
        assert app.scroll_area.canvas.yview()[0] > top
    finally:
        app.withdraw()
        app.geometry(before)


def test_the_wheel_in_an_open_choice_list_leaves_the_settings_still(app):
    """開いた選択肢の一覧 (Combobox の下に出る一覧) の上でホイールを回しても、設定の欄は動かない (一覧と欄がずれないように)。"""
    before = app.wm_geometry()
    app.deiconify()
    try:
        app.geometry("1000x700")
        app.update()
        box = next(_comboboxes(app.scroll_area.body))
        # 一覧を開く (開いていない一覧は地図に無く、ホイールの出来事が届かないので確かめにならない)
        app.tk.call("ttk::combobox::Post", box)
        try:
            app.update()
            listbox = str(app.tk.call("ttk::combobox::PopdownWindow", box)) + ".f.l"
            top = app.scroll_area.canvas.yview()[0]
            app.tk.call("event", "generate", listbox, "<MouseWheel>", "-delta", -120)
            app.update()
            assert app.scroll_area.canvas.yview()[0] == top
        finally:
            app.tk.call("ttk::combobox::Unpost", box)
            app.update()
    finally:
        app.withdraw()
        app.geometry(before)


def test_the_wheel_over_the_video_list_scrolls_only_the_list(app):
    """動画の一覧の上でホイールを回すと一覧だけが動き、設定の欄は動かない。"""
    before = app.wm_geometry()
    app.deiconify()
    try:
        app.geometry("1000x700")
        app.update()
        top = app.scroll_area.canvas.yview()[0]
        app.video_tree.event_generate("<MouseWheel>", delta=-120)
        app.update()
        assert app.scroll_area.canvas.yview()[0] == top
    finally:
        app.withdraw()
        app.geometry(before)


# --- ダイアログの置き場所 ---
def _url_dialog(app, tmp_path):
    from gui_url import UrlImportDialog
    return UrlImportDialog(app, app.tr, tmp_path, probe=lambda p: (64, 36))


def _mmd_dialog(app, tmp_path):
    from gui_mmd import MmdDialog
    return MmdDialog(app, app.tr, None, tier=2, priority="quality")


def _export_dialog(app, tmp_path):
    from gui_preview_export import ExportDialog
    return ExportDialog(app, app.tr, [{"kind": "preview", "id": "demo"}])


def _guide(app, tmp_path):
    app._open_wizard()
    return app.wizard.window


@pytest.mark.parametrize("open_dialog", [_url_dialog, _mmd_dialog, _export_dialog, _guide],
                         ids=["url", "mmd", "export", "guide"])
def test_a_dialog_opens_over_the_main_window(app, tmp_path, open_dialog):
    """ダイアログはメインの窓の上 (真ん中) に開く。前は Windows の決めた場所 (画面の左上など) に出たので、
    メインの窓を別の画面に置いていると、ダイアログは別の画面に出ていた。"""
    before = app.wm_geometry()
    app.deiconify()
    try:
        # Windows が決める場所 (左上から少しずつずらす) と重ならないよう、右下に置く
        app.geometry("1000x700+1300+500")
        app.update()
        dialog = open_dialog(app, tmp_path)
        try:
            dialog.update()
            middle_x = dialog.winfo_rootx() + dialog.winfo_width() // 2
            middle_y = dialog.winfo_rooty() + dialog.winfo_height() // 2
            assert app.winfo_rootx() <= middle_x <= app.winfo_rootx() + app.winfo_width()
            assert app.winfo_rooty() <= middle_y <= app.winfo_rooty() + app.winfo_height()
        finally:
            dialog.destroy()
    finally:
        app.withdraw()
        app.geometry(before)


# --- 作っている間の進み具合 ---

PROGRESS_STAGES = [
    {"id": "a:convert", "kind": "convert", "label": "convert", "video": 1, "units": 100, "key": "convert|x|1x1|none|cpu",
     "default": 0.1, "group": "python", "frames": True},
    {"id": "check", "kind": "check", "label": "check", "video": None, "units": 100, "key": "check|x|1x1|-|-",
     "default": 0.01, "group": "python", "frames": False},
]


@pytest.fixture
def building(app, monkeypatch):
    """作っている途中の画面。時計は clock[0]。通知は notes で送り、drain で画面に入れる。"""
    import build_progress
    import gui_progress

    clock = [0.0]
    monkeypatch.setattr(gui.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(app, "after", lambda *args: None)  # 時計を進めるのはテスト
    while not app.messages.empty():
        app.messages.get()
    app.settings.pop(gui_progress.HISTORY_SETTING, None)
    app.building, app.build_number = True, app.build_number + 1
    app.progress_notes = gui_progress.Reporter(app.messages.put, app.build_number, lambda: clock[0])
    app.progress_notes.video = "a"
    app.build_progress = build_progress.BuildProgress(PROGRESS_STAGES, None, 0.0, 2)
    app.progress.configure(mode="indeterminate", value=0)
    app.clock = clock
    yield app
    app.building, app.build_progress, app.progress_notes = False, None, None


def _advance(app, seconds, done=None):
    app.clock[0] = seconds
    if done is not None:
        app.progress_notes.report("convert", done, 100)
    app._drain_messages()
    app._show_progress()
    return app.progress_stage.cget("text"), app.progress_status.cget("text"), float(app.progress.cget("value"))


def test_progress_notes_do_not_end_the_build(building):
    """進捗の知らせはタプルではないので、作り終えた扱いにならない。画面に ％・残り時間・段階が出る。"""
    app = building
    app.progress_notes.begin("convert")
    stage, status, _ = _advance(app, 0.0)
    assert stage == app.tr("progress.of_videos", stage=app.tr("progress.stage.convert"), index=1, total=2)
    assert status == app.tr("progress.calculating") and str(app.progress.cget("mode")) == "indeterminate"
    # 速さは最初の知らせから後で測るので、知らせが 1 つでは計算できない
    assert _advance(app, 3.0, 1)[1] == app.tr("progress.calculating")
    _, status, value = _advance(app, 30.0, 10)
    assert app.building and str(app.build_button.cget("state")) != "disabled"
    assert str(app.progress.cget("mode")) == "determinate" and 0 < value < 100
    assert status == app.tr("progress.status", percent=int(value), remaining=app.tr("progress.minutes", minutes=5))
    # 完成するまで 100% にしない
    app.progress_notes.end("convert")
    app.progress_notes.video = None
    app.progress_notes.begin("check")
    assert _advance(app, 5000.0)[2] == 99
    app.messages.put(("success", "ok"))
    app._drain_messages()
    assert not app.building and float(app.progress.cget("value")) == 100
    assert app.progress_status.cget("text") == app.tr("progress.done", time=app.tr("progress.time_hours", hours=1, minutes=23, seconds=20))
    assert set(app.settings["progress_history"]) == {"convert|x|1x1|none|cpu", "check|x|1x1|-|-"}


@pytest.mark.parametrize("kind", ["cancelled", "error"])
def test_a_stopped_build_clears_the_remaining_time(building, kind):
    app = building
    app.progress_notes.begin("convert")
    old = app.progress_notes
    assert _advance(app, 30.0, 50)[1]
    app.messages.put((kind, "no"))
    app._drain_messages()
    assert (app.progress_stage.cget("text"), app.progress_status.cget("text")) == ("", "")
    assert float(app.progress.cget("value")) == 0 and app.settings["progress_history"] == {}
    # 前の作成の、遅れて届いた知らせは、次の作成に混ざらない
    old.report("convert", 90, 100)
    app._drain_messages()
    assert app.build_progress is None


def test_a_broken_progress_does_not_stop_the_screen(building):
    """進み具合の計算が失敗しても、画面のキューの処理は続く (止まると、作り終えても画面が戻らない)。"""
    import gui_progress

    app = building
    app.messages.put(gui_progress.ProgressEvent(app.build_number, "no_such_method", ()))
    app.messages.put(("success", "ok"))
    app._drain_messages()
    assert not app.building and "AttributeError" in app.log.get("1.0", "end")


def test_the_wizard_shows_the_same_progress(building):
    app = building
    app._open_wizard()
    app.progress_notes.begin("convert")
    _advance(app, 3.0, 5)
    stage, status, value = _advance(app, 30.0, 50)
    wizard = app.wizard
    assert (wizard.progress_stage.cget("text"), wizard.progress_status.cget("text")) == (stage, status)
    assert float(wizard.progress.cget("value")) == value > 0
    app.messages.put(("cancelled", "no"))
    app._drain_messages()
    assert wizard.progress_status.cget("text") == "" and float(wizard.progress.cget("value")) == 0


@pytest.mark.parametrize("kind", ["success", "error"])
def test_the_result_belongs_to_the_open_guide(app, monkeypatch, kind):
    """はじめてガイドを開いているときは、作り終えた知らせの親をガイドにする。親がメインの窓だと、知らせを閉じたときに
    メインの窓が前に出て、「Minecraft で再生する」の案内が出たガイドが後ろに隠れていた (v6.48.0-beta.1 の EXE の確認)。"""
    parents = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *_args, **kw: parents.append(kw.get("parent")))
    while not app.messages.empty():
        app.messages.get()
    app._open_wizard()
    app.messages.put((kind, "x"))
    app._drain_messages()
    app.wizard.window.destroy()
    app.messages.put((kind, "x"))
    app._drain_messages()
    assert parents == [app.wizard.window, app]


def test_the_progress_bar_is_empty_before_the_first_build(app):
    """作り始める前のバーに、動いているような緑のかけらを出さない。"""
    assert str(app.progress.cget("mode")) == "determinate" and float(app.progress.cget("value")) == 0


def test_the_machine_lines_are_asked_for_only_while_converting(app, monkeypatch):
    """convert.py を起動するときだけ環境変数を付け、機械用の行はログに出さない。ほかのコマンドは今までどおり。"""
    import gui_progress

    line = gui_progress.STAGE_LINE_PREFIX + '{"stage": "convert", "done": 1, "total": 2}'
    code = f"import os; print(os.environ.get({gui_progress.STAGE_ENV!r})); print({line!r}); print('end')"
    while not app.messages.empty():
        app.messages.get()
    monkeypatch.setattr(app, "progress_notes", gui_progress.Reporter(app.messages.put, 1), raising=False)
    app.progress_notes.video = "a"

    def output():
        found = []
        while not app.messages.empty():
            found.append(app.messages.get())
        return found

    app._run([sys.executable, "-c", code])
    assert [m for m in output() if isinstance(m, str)][1:] == ["None", line, "end"]
    with app.progress_notes.converter():
        app._run([sys.executable, "-c", code])
    found = output()
    assert [m for m in found if isinstance(m, str)][1:] == ["1", "end"]
    assert [m.op for m in found if not isinstance(m, str)] == ["begin", "report", "end"]


def test_a_clip_that_is_used_again_leaves_no_time_in_the_history(app, monkeypatch, tmp_path):
    """同じ設定で描いてある MMD の動画を使い回すときは、描く段階を始めない (0 秒で描けたことにすると、次の見込みが狂う)。"""
    import gui_progress
    from mvcodec import mmd_video

    def render(job, log=None, cancel=None, progress=None, renderer_chosen=None):
        renderer_chosen("cpu")
        progress("pose", 3, 3)
        progress("frames", 5, 5)
        Path(job.output).write_bytes(b"mp4")
        return {"renderer_used": "cpu"}   # 本物の render_video と同じく、使った描き手を返す

    monkeypatch.setattr(mmd_video, "render_video", render)
    model = tmp_path / "doll.pmx"
    model.write_bytes(b"pmx")
    entry = {"file_path": str(model), "video_id": "doll", "motion": None, "glass": {"clip_seconds": 1.0}}
    sent = []
    for _ in range(2):
        events = []
        monkeypatch.setattr(app, "progress_notes", gui_progress.Reporter(events.append, 1), raising=False)
        app.progress_notes.video = "doll"
        app._render_mmd_clip(entry, tmp_path / "P.mcaddon", "ffmpeg")
        sent.append([event.op for event in events])
        if len(sent) == 1:      # 実際に使った描き手を、MMD を描く段階の条件にする (#259)
            assert [event.args for event in events if event.op == "device"] == [("cpu", "clip")]
    assert sent == [["begin", "device", "report", "report", "end"], []]
