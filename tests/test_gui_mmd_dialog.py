"""「MMD のダンスを追加」の画面 (gui_mmd.MmdDialog): 見せ方・見せ場の区間・入るかどうかの見込み。Tk が無ければ飛ばす。"""
from __future__ import annotations

import pytest

import gui_mmd
from gui_i18n import Translator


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
