"""MMD の行の設定: 見せ方 (水槽・動画に描く・ブロックの立体) と見せ場の区間、入るかどうかの見込み (gui_mmd)。"""
from __future__ import annotations

import gui_mmd


def test_defaults_are_the_figure_only_with_a_15_second_clip():
    s = gui_mmd.default_settings()
    assert (s["figure"], s["rendered"], s["block"]) == (True, False, False)
    assert s["render_preset"] == "standard" and (s["clip_start"], s["clip_seconds"]) == (0.0, 15.0)


def test_an_old_row_reads_as_figure_with_its_block_choice():
    assert gui_mmd.normalize_show({"block": False})["figure"] is True
    assert gui_mmd.normalize_show({"block": False})["rendered"] is False
    assert gui_mmd.normalize_show({})["block"] is True and gui_mmd.normalize_show(None)["block"] is True


def test_at_least_one_way_to_show_is_needed():
    s = {**gui_mmd.default_settings(), "pmx": "a.pmx", "motion": "a.vmd", "figure": False}
    assert gui_mmd.validate(s) == "mmd.need_show"
    assert gui_mmd.validate({**s, "rendered": True}) is None
    assert gui_mmd.validate({**s, "rendered": True, "clip_seconds": 0}) == "mmd.bad_clip"
    assert gui_mmd.validate({**s, "rendered": True, "clip_start": -1}) == "mmd.bad_clip"


def test_the_row_keeps_every_choice():
    s = {**gui_mmd.default_settings(), "rendered": True, "clip_start": 30.0, "render_preset": "high"}
    glass = gui_mmd.glass_settings(s)
    for key in ("figure", "rendered", "block", "render_preset", "clip_start", "clip_seconds", "edges", "shadows",
                "background"):
        assert key in glass
    assert glass["clip_start"] == 30.0 and glass["render_preset"] == "high"


def test_kind_lists_the_chosen_ways():
    assert gui_mmd.kind_key({"figure": True, "rendered": True, "block": False}) == ("kind.show_figure", "kind.show_video")
    assert gui_mmd.kind_key({"block": False}) == ("kind.show_figure",)


def test_a_short_clip_fits_as_rendered_and_a_whole_song_does_not():
    # 720p 30 fps は Tier 2 では約 2 秒、Tier 5 では約 7 秒まで入る (image_mode/budget.py)
    short = gui_mmd.clip_estimate(5.0, "standard", 5, "quality", None)
    assert short["fits_as_rendered"] and (short["width"], short["height"]) == (1280, 720)
    long = gui_mmd.clip_estimate(180.0, "standard", 2, "quality", "high")
    assert not long["fits_as_rendered"] and long["approximate"]


def test_the_figure_uses_part_of_the_budget():
    alone = gui_mmd.clip_estimate(30.0, "standard", 2, "length", None)
    shared = gui_mmd.clip_estimate(30.0, "standard", 2, "length", "max")
    assert shared["width"] * shared["height"] < alone["width"] * alone["height"]


def test_a_start_past_the_song_is_refused():
    s = {**gui_mmd.default_settings(), "pmx": "a.pmx", "motion": "a.vmd", "rendered": True, "clip_start": 200.0}
    assert gui_mmd.validate(s, song_seconds=180.0) == "mmd.bad_clip"
    assert gui_mmd.validate({**s, "clip_start": 170.0}, song_seconds=180.0) is None


def test_not_a_number_clip_is_refused():
    s = {**gui_mmd.default_settings(), "pmx": "a.pmx", "motion": "a.vmd", "rendered": True}
    assert gui_mmd.validate({**s, "clip_seconds": float("inf")}) == "mmd.bad_clip"
    assert gui_mmd.validate({**s, "clip_start": float("nan")}) == "mmd.bad_clip"
