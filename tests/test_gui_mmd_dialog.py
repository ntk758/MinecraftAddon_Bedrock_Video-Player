"""「MMD のダンスを追加」の画面 (gui_mmd.MmdDialog): 見せ方・見せ場の区間・入るかどうかの見込み。Tk が無ければ飛ばす。"""
from __future__ import annotations

import pytest

import gui_mmd
from gui_i18n import LOCALES, Translator


@pytest.fixture(scope="module")
def root():
    # 1 つの Tk を使い回す (pytest の中で Tk() を何度も作ると、たまに TclError になる)
    import tkinter as tk
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk が使えない")
    window.withdraw()
    yield window
    window.destroy()


def dialog(root, initial=None, tier=2, priority="quality"):
    return gui_mmd.MmdDialog(root, Translator("en"), initial, tier=tier, priority=priority)


def test_the_dialog_returns_the_ways_to_show_and_the_clip(root):
    d = dialog(root, {"pmx": "C:/m/a.pmx", "motion": "C:/m/a.vmd"})
    d.rendered.set(True)
    d.clip_start.set("42")
    s = d.settings()
    assert (s["figure"], s["rendered"], s["block"]) == (True, True, False)
    assert s["clip_start"] == 42.0 and s["clip_seconds"] == 15.0 and s["render_preset"] == "standard"
    d.destroy()


def test_video_options_follow_the_video_check(root):
    d = dialog(root)
    assert all(str(w.cget("state")) == "disabled" for w in d.render_widgets)
    d.rendered.set(True)
    d.update_idletasks()
    assert all(str(w.cget("state")) != "disabled" for w in d.render_widgets)
    d.destroy()


def test_fit_sets_the_longest_clip_that_keeps_the_rendered_size(root):
    d = dialog(root, tier=5)
    d.rendered.set(True)
    d.figure.set(False)
    d.fit_clip()
    seconds = d.settings()["clip_seconds"]
    assert seconds > 0 and seconds * 2 == int(seconds * 2)          # 0.5 秒きざみ
    assert gui_mmd.clip_estimate(seconds, "standard", 5, "quality", None)["fits_as_rendered"]
    assert not gui_mmd.clip_estimate(seconds + 0.5, "standard", 5, "quality", None)["fits_as_rendered"]
    d.destroy()


def test_the_estimate_line_says_when_the_clip_shrinks(root):
    d = dialog(root, tier=2)
    d.rendered.set(True)
    d.refresh_estimate()
    assert "1280" in d.estimate_text.get() and "10" in d.estimate_text.get()   # 15 秒は Tier 2 で 720p・10 fps になる
    d.destroy()


def test_dialog_offers_mesh_and_the_polymesh_check(root):
    d = dialog(root, {"pmx": "C:/m/a.pmx", "motion": "C:/m/a.vmd"})
    assert d.settings()["detail"] == "high" and d.settings()["mesh_writer"] == "plates"
    assert not d.polymesh_check.grid_info()                       # 三角形を選ぶまで出ない
    d.detail.set(d.detail_labels[gui_mmd.DETAILS.index("mesh")])
    d.update_idletasks()
    assert d.polymesh_check.grid_info()
    d.polymesh.set(True)
    s = d.settings()
    assert s["detail"] == "mesh" and s["mesh_writer"] == "polymesh"
    assert gui_mmd.glass_settings(s)["mesh_writer"] == "polymesh"
    d.destroy()


def test_old_rows_without_mesh_writer_read_as_plates(root):
    assert gui_mmd.glass_settings({"detail": "high"})["mesh_writer"] == "plates"
    d = dialog(root, {"pmx": "C:/m/a.pmx", "motion": "C:/m/a.vmd", "detail": "mesh"})
    assert d.settings()["mesh_writer"] == "plates" and d.polymesh_check.grid_info()
    d.destroy()
    assert gui_mmd.FIGURE_TEXTURE_MIB["mesh"] == 16.0 and gui_mmd.DEFAULT_DETAIL == "high"


@pytest.mark.parametrize("language", sorted(LOCALES))
def test_every_choice_fits_in_its_box(root, language):
    """どの言語でも、選択肢の文字が切れない (以前は「1080p (scharf, schwer)」などが 6 言語で切れていた)。"""
    import tkinter.font as tkfont
    from tkinter import ttk

    d = gui_mmd.MmdDialog(root, Translator(language), None, tier=2, priority="quality")
    try:
        boxes = []
        stack = [d]
        while stack:
            widget = stack.pop()
            boxes += [w for w in widget.winfo_children() if isinstance(w, ttk.Combobox)]
            stack += widget.winfo_children()
        assert len(boxes) == 3
        for box in boxes:
            font = tkfont.nametofont(str(box.cget("font")) or "TkTextFont")
            room = int(box.cget("width")) * font.measure("0")
            for value in box.cget("values"):
                assert font.measure(str(value)) <= room, (language, value)
    finally:
        d.destroy()


def test_gpu_fast_is_off_by_default():
    assert gui_mmd.default_settings()["gpu_fast"] is False
    assert gui_mmd.glass_settings(gui_mmd.default_settings())["gpu_fast"] is False
    assert gui_mmd.glass_settings({**gui_mmd.default_settings(), "gpu_fast": True})["gpu_fast"] is True
    old_row = {k: v for k, v in gui_mmd.default_settings().items() if k != "gpu_fast"}
    assert gui_mmd.glass_settings(old_row)["gpu_fast"] is False   # 前の版で作った行


def test_the_dialog_returns_gpu_fast_and_keeps_it_usable_without_the_video(root):
    d = dialog(root, {"pmx": "C:/m/a.pmx", "motion": "C:/m/a.vmd"})
    assert d.settings()["gpu_fast"] is False
    assert str(d.gpu_fast_check.cget("state")) != "disabled"   # 人物にも効くので、動画を選ばなくても選べる
    d.gpu_fast.set(True)
    assert d.settings()["gpu_fast"] is True
    d.destroy()
    again = dialog(root, {"pmx": "C:/m/a.pmx", "motion": "C:/m/a.vmd", "gpu_fast": True})
    assert again.gpu_fast.get() is True
    again.destroy()


def test_the_case_check_is_on_by_default_and_saved(root):
    d = dialog(root, {"pmx": "C:/m/a.pmx", "motion": "C:/m/a.vmd"})
    assert d.settings()["case"] is True
    assert gui_mmd.glass_settings(d.settings())["case"] is True
    d.case.set(False)
    assert d.settings()["case"] is False
    assert gui_mmd.glass_settings(d.settings())["case"] is False
    d.destroy()


def test_old_rows_without_case_read_as_on():
    assert gui_mmd.glass_settings({})["case"] is True


def test_case_off_turns_off_the_back_picture(root):
    d = dialog(root, {"pmx": "C:/m/a.pmx", "motion": "C:/m/a.vmd", "case_image": "C:/m/wall.png"})
    assert all(str(w.cget("state")) != "disabled" for w in d.case_image_widgets)
    assert not d.case_image_notice.grid_info()
    d.case.set(False)
    d.update_idletasks()
    assert all(str(w.cget("state")) == "disabled" for w in d.case_image_widgets)
    assert d.case_image_notice.grid_info()
    assert d.settings()["case_image"] is None
    d.case.set(True)
    d.update_idletasks()
    assert d.settings()["case_image"] == "C:/m/wall.png"
    d.destroy()
