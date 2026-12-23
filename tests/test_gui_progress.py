"""Windows 版の、作っている間の段階の一覧・通知・表示の文 (gui_progress.py) のテスト。"""
import json
import queue
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build_progress  # noqa: E402
import convert  # noqa: E402
import gui_progress as gp  # noqa: E402
from gui_i18n import LOCALES, Translator  # noqa: E402

OPTIONS = {"fps": 10, "palette": "auto", "dither": "blue_noise", "device": "auto"}
JOB = {"id": "a", "kind": "video", "seconds": 12.0, "block": True, "width": 128, "height": 72, "mode": "screen", "depth": 16}


def ids(stages):
    return [s["id"] for s in stages]


def by_id(stages):
    return {s["id"]: s for s in stages}


def test_one_video_has_only_the_stages_it_needs():
    stages = gp.plan([JOB], OPTIONS)
    assert ids(stages) == ["a:thumbnail", "a:audio", "a:start", "a:analyze", "a:convert", "assemble", "check"]
    table = by_id(stages)
    assert table["a:convert"]["units"] == table["a:analyze"]["units"] == 120
    assert table["a:audio"]["units"] == 12.0
    assert table["a:convert"]["key"] == "convert|screen:auto|128x72|blue_noise|auto"
    assert table["a:analyze"]["key"] == "analyze|screen:auto@10|128x72|blue_noise|auto"
    assert table["a:audio"]["key"].endswith("|-") and table["check"]["key"].endswith("|-")


def test_every_kind_of_input_and_option():
    stages = ids(gp.plan([{**JOB, "person": "photo", "flat": True, "anamorphic": True, "mode": "person",
                           "background": {"seconds": 5.0, "width": 40, "height": 30}, "audio": False}], OPTIONS))
    assert stages == ["a:thumbnail", "a:person_start", "a:person", "a:start", "a:analyze", "a:convert", "a:flat.start", "a:flat.analyze",
                      "a:flat.convert", "a:bg.audio", "a:bg.start", "a:bg.analyze", "a:bg.convert", "assemble", "check"]
    mmd = {**JOB, "kind": "mmd", "mode": "vox", "size": "h64", "song": True}
    assert ids(gp.plan([mmd], OPTIONS)) == ["a:mmd", "a:mmd_voxels", "a:thumbnail", "a:start", "a:convert", "a:audio",
                                            "assemble", "check"]
    # .vox の変換は GPU を使わないので、GPU の動画と一緒に作っても履歴の条件は同じ
    table = by_id(gp.plan([mmd], OPTIONS))
    assert table["a:start"]["key"].endswith("|-") and table["a:convert"]["key"] == "convert|vox:auto|h64|-|-"
    only_image = {**JOB, "kind": "mmd", "block": False, "clip_frames": 300, "clip_poses": 301, "clip": "mobile",
                  "clip_size": (854, 480), "clip_device": "cpu", "pose": "standard:cpu", "figure": "mesh"}
    image = {"width": 512, "height": 288, "frames": 300, "rounds": 1, "method": "quality:png"}
    assert ids(gp.plan([only_image], {**OPTIONS, "image": image})) == [
        "a:clip_pose", "a:clip", "a:figure_pose", "a:figure", "image:1:frames", "image:1:sheets"]
    both = ids(gp.plan([JOB], {**OPTIONS, "image": {**image, "rounds": 2}}))
    assert both[-4:] == ["image:1:frames", "image:1:sheets", "image:2:frames", "image:2:sheets"]


def test_people_found_for_the_colours_come_after_the_audio():
    """「人物の色を優先 (AI)」は、音声の後に人物を探す (video_player_gui の _palette_weight_mask)。前に並べていたので、AI の時間が
    音声の時間として履歴に残っていた (#255)。"""
    job = {**JOB, "person": "photo", "person_late": True}
    stages = gp.plan([job], OPTIONS)
    assert ids(stages) == ["a:thumbnail", "a:audio", "a:person_start", "a:person", "a:start", "a:analyze", "a:convert", "assemble", "check"]
    assert by_id(stages)["a:convert"]["key"] == "convert|screen:auto:weight|128x72|blue_noise|auto"
    # 自動パレットでなければ、人物は探さない
    fixed = gp.plan([job], {**OPTIONS, "palette": "standard"})
    assert ids(fixed) == ids(gp.plan([JOB], OPTIONS)) and by_id(fixed)["a:convert"]["key"].startswith("convert|screen:standard|")

    progress = build_progress.BuildProgress(stages, None, 0.0)
    clock = iter([0.0, 0.2, 0.3, 10.0, 50.0, 60.0])
    notes = gp.Reporter(lambda event: getattr(progress, event.op)(*event.args), 1, clock.__next__)
    notes.video = "a"
    notes.begin("thumbnail")
    notes.begin("audio")
    notes.begin("person_start")
    notes.report("person", 1, 120)
    notes.report("person", 120, 120)
    notes.begin("start")
    rates = dict(progress.records())
    assert rates["audio|-|-|-|-"] == pytest.approx(0.1 / 12) and rates["person|photo|-|-|-"] == pytest.approx(50 / 120)


def test_the_clip_is_counted_for_the_renderer_that_drew_it():
    """MMD の動画の履歴が、変換の装置 (convert.py の知らせ) で書き換わり、CPU と GPU が混ざっていた (#259)。"""
    doll = {**JOB, "id": "m", "kind": "mmd", "block": False, "clip_frames": 300, "clip_poses": 301, "clip": "mobile",
            "clip_size": (854, 480), "clip_device": "gpu", "pose": "standard:gpu"}
    progress = build_progress.BuildProgress(gp.plan([JOB, doll], OPTIONS), None, 0.0)
    notes = gp.Reporter(lambda event: getattr(progress, event.op)(*event.args), 1, lambda: 0.0)
    keys = lambda: {s["id"]: s["key"] for s in progress.stages}  # noqa: E731
    notes.device("cpu")
    assert keys()["a:convert"].endswith("|cpu") and keys()["m:clip"] == "clip|mobile|-|-|gpu"
    clip = next(s for s in progress.stages if s["id"] == "m:clip")
    fast = progress._default(clip)
    notes.device("cpu", "clip")
    assert keys()["m:clip"] == "clip|mobile|-|-|cpu" and progress._default(clip) > fast


def test_the_check_of_a_figure_takes_longer_than_the_check_of_a_flat_video():
    """仕上がりの確認の初期値は、作るもの (平面・立体・MMD) ごとの時間を、コマの数で重みを付けて混ぜる。"""
    figure = {**JOB, "id": "m", "kind": "mmd", "mode": "vox", "size": "h64", "cells": 131072}
    flat, solid, both = (by_id(gp.plan(jobs, OPTIONS))["check"]["default"] for jobs in ([JOB], [figure], [JOB, figure]))
    assert flat < both < solid
    count = [gp.frame_total(job, OPTIONS["fps"]) for job in (JOB, figure)]
    assert both == pytest.approx((flat * count[0] + solid * count[1]) / sum(count))


def test_lengths_that_are_not_known_yet_have_no_units():
    table = by_id(gp.plan([JOB, {**JOB, "id": "b", "seconds": None}], OPTIONS))
    assert table["a:convert"]["units"] == 120 and table["b:convert"]["units"] is None
    # 読めない動画が 1 本あっても、ほかの動画の残り時間は出せるように、分かる分だけを数える
    assert table["check"]["units"] == 120 and table["b:start"]["units"] == 1
    assert by_id(gp.plan([{**JOB, "seconds": None}], OPTIONS))["check"]["units"] is None
    assert [table["a:convert"]["video"], table["b:convert"]["video"], table["check"]["video"]] == [1, 2, None]


def test_no_names_or_paths_in_the_history_conditions():
    jobs = [{**JOB, "id": "secret_name", "person": "anime", "flat": True, "mode": "person_anime"}]
    for stage in gp.plan(jobs, {**OPTIONS, "image": {"width": 512, "height": 288, "frames": 9, "rounds": 1, "method": "q"}}):
        assert "secret" not in stage["key"]


def test_every_stage_has_a_default_and_a_name_in_every_language():
    jobs = [{**JOB, "person": "photo", "flat": True, "mode": "person", "anamorphic": True,
             "background": {"seconds": 1.0, "width": 9, "height": 9}},
            {**JOB, "id": "m", "kind": "mmd", "mode": "vox", "size": "h40", "clip_frames": 9, "clip_poses": 10,
             "clip": "mobile", "clip_size": (854, 480), "clip_device": "gpu", "pose": "off:gpu", "figure": "mesh"}]
    stages = gp.plan(jobs, {**OPTIONS, "image": {"width": 512, "height": 288, "frames": 9, "rounds": 1, "method": "q"}})
    for stage in stages:
        rates = stage["default"].values() if isinstance(stage["default"], dict) else [stage["default"]]
        assert all(rate > 0 for rate in rates), stage
        for table in LOCALES.values():
            assert f"progress.stage.{stage['label']}" in table


def test_the_poses_of_a_figure_are_counted_and_then_its_parts():
    """人物は、踊りの姿勢の計算 (コマの数が分かる) と、部品を作る所 (数が無い) の 2 つの段階。"""
    events = []
    notes = gp.Reporter(events.append, 1, iter(range(100)).__next__)
    image = gp.ImageNotes(notes)
    image("figure", "doll")
    image("pose", 1, 3)
    image("pose", 3, 3)
    image("frames", 5)
    assert [(e.op, e.args[:3]) for e in events if e.op in ("begin", "report")] == [
        ("begin", ("doll:figure_pose", 0)), ("report", ("doll:figure_pose", 1, 3)), ("report", ("doll:figure_pose", 3, 3)),
        ("begin", ("doll:figure", 3)), ("begin", ("image:1:frames", 4)), ("report", ("image:1:frames", 5, None))]


def test_the_reporter_sends_events_that_are_not_tuples():
    messages = queue.Queue()
    clock = iter([1.0, 1.1, 1.2, 9.0]).__next__
    notes = gp.Reporter(messages.put, 7, clock)
    notes.video = "a"
    notes.begin("audio")
    notes.report("audio", 1, 10)
    notes.report("audio", 2, 10)   # すぐ続く知らせは間引く
    notes.report("audio", 3, 10)
    events = [messages.get() for _ in range(messages.qsize())]
    assert all(not isinstance(e, tuple) and e.build == 7 for e in events)
    assert [(e.op, e.args) for e in events] == [("begin", ("a:audio", 1.0)), ("report", ("a:audio", 1, 10, 1.1)),
                                                ("report", ("a:audio", 3, 10, 9.0))]


def test_converter_lines_become_stages_and_are_not_logged():
    messages = queue.Queue()
    notes = gp.Reporter(messages.put, 1, iter(range(100)).__next__)
    notes.video, notes.prefix = "a", "flat."
    line = convert.STAGE_LINE_PREFIX + json.dumps({"stage": "analyze", "done": 0, "total": None, "device": "gpu"})
    assert notes.converter_line(line) is True
    assert notes.converter_line("[MVCodec] 2/2: Converting") is False
    assert notes.converter_line(convert.STAGE_LINE_PREFIX + "{broken") is True   # 機械用の行は、壊れていてもログに出さない
    ops = [(e.op, e.args[0]) for e in (messages.get() for _ in range(messages.qsize()))]
    assert ops == [("device", "gpu"), ("begin", "a:flat.analyze")]
    assert gp.STAGE_ENV == convert.STAGE_ENV and gp.STAGE_LINE_PREFIX == convert.STAGE_LINE_PREFIX


def test_without_a_reporter_nothing_happens():
    notes = gp.reporter_of(object())
    notes.video = "a"
    notes.begin("audio")
    notes.report("audio", 1, 2)
    notes.end("audio")
    notes.drop(1)
    assert notes.converting is False and gp.reporter_of(object()).video is None


@pytest.mark.parametrize("snapshot, stage, status", [
    ({"state": "running", "percent": 43, "minutes": 3, "label": "convert", "video": 1, "videos": 2},
     "ブロックに変換中（動画 1/2）", "43%・残り 約3分"),
    ({"state": "running", "percent": 98, "minutes": 0, "label": "check", "video": None, "videos": 2}, "仕上がりを確認中", "98%・残り 1分未満"),
    ({"state": "running", "percent": 5, "minutes": 70, "label": "convert", "video": 1, "videos": 1}, "ブロックに変換中", "5%・残り 約1時間10分"),
    ({"state": "running", "percent": 5, "minutes": 120, "label": "convert", "video": 1, "videos": 1}, "ブロックに変換中", "5%・残り 約2時間"),
    ({"state": "calculating", "percent": None, "minutes": None, "label": "analyze", "video": 1, "videos": 1},
     "映像を解析中", "残り時間を計算中"),
    ({"state": "done", "percent": 100, "minutes": None, "elapsed": 252.4, "label": None, "video": None, "videos": 1}, "", "完了（4分12秒）"),
    ({"state": "done", "percent": 100, "minutes": None, "elapsed": 9.6, "label": None, "video": None, "videos": 1}, "", "完了（10秒）"),
    ({"state": "done", "percent": 100, "minutes": None, "elapsed": 3725, "label": None, "video": None, "videos": 1}, "", "完了（1時間2分5秒）"),
    ({"state": "stopped", "percent": 43, "minutes": None, "label": None, "video": None, "videos": 1}, "", ""),
])
def test_the_texts_on_the_screen(snapshot, stage, status):
    assert gp.texts(Translator("ja"), snapshot) == (stage, status)


def test_vmd_and_vox_lengths_are_read_quickly_and_tolerate_broken_files(tmp_path):
    vmd = tmp_path / "a.vmd"
    keys = b"".join(b"name".ljust(15, b"\0") + struct.pack("<I", frame) + bytes(92) for frame in (0, 90, 45))
    vmd.write_bytes(b"Vocaloid Motion Data 0002".ljust(30, b"\0") + bytes(20) + struct.pack("<I", 3) + keys)
    assert gp.vmd_seconds(vmd) == 3.0
    (tmp_path / "bad.vmd").write_bytes(b"nothing")
    assert gp.vmd_seconds(tmp_path / "bad.vmd") is None and gp.vmd_seconds(tmp_path / "none.vmd") is None
    size = b"SIZE" + struct.pack("<II3I", 12, 0, 4, 5, 6)
    (tmp_path / "a.vox").write_bytes(b"VOX " + bytes(16) + size * 3)
    assert gp.vox_info(tmp_path / "a.vox") == (3, (4, 5, 6))
    assert gp.vox_info(tmp_path / "none.vox") is None


def test_a_plan_with_history_shows_the_time_from_the_start():
    stages = gp.plan([JOB], {**OPTIONS, "device": "cpu"})
    history = {s["key"]: [0.05] for s in stages}
    snapshot = build_progress.BuildProgress(stages, history, 0).tick(0)
    assert snapshot["state"] == "running" and snapshot["seconds"] > 0
