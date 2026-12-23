"""ブラウザ版の進み具合: 段階の一覧 (web/build_progress.js の webStages)・画面に出す文・app.js と worker.js のつなぎ。"""
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gui_progress  # noqa: E402
from gui_i18n import LOCALES, Translator  # noqa: E402

WEB = ROOT / "web"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node がありません")
S = {"width": 128, "height": 72, "fps": 10, "duration": 0, "mode": "screen", "depth": 16, "anamorphic": False, "pairFlat": False,
     "imageMode": False, "imageFullSize": False, "palette": "auto", "dither": "blue_noise", "perceptual": True, "flatAreas": False,
     "imagePngOptimize": False, "target": "latest"}
VIDEO = {"id": "a", "kind": "video", "seconds": 12.05}


def ask(**question):
    result = subprocess.run([NODE, str(ROOT / "tests/js/build_progress.mjs"), str(WEB / "build_progress.js")],
                            input=json.dumps(question), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def plan(items, settings=None, extra=None):
    return ask(plan=[[items, {**S, **(settings or {})}, extra or {}]])["plan"][0]


def ids(stages):
    return [s["id"] for s in stages]


@needs_node
def test_the_stages_follow_the_order_of_the_work():
    """コマと音声を全部の動画から取り出してから、変換・確認・組み立て。Python がまだ読み込み中なら、その時間も入る。"""
    stages = plan([VIDEO, {**VIDEO, "id": "b"}])
    assert ids(stages) == ["a:frames", "a:audio", "b:frames", "b:audio", "a:analyze", "a:convert", "b:analyze", "b:convert",
                           "check", "assemble"]
    table = {s["id"]: s for s in stages}
    assert table["a:frames"]["units"] == table["a:convert"]["units"] == 120  # app.js の Math.floor(長さ * fps)
    assert table["check"]["units"] == 240 and table["b:convert"]["video"] == 2 and table["check"]["video"] is None
    assert table["a:convert"]["key"] == "convert|screen:auto|128x72|blue_noise|cpu"
    assert table["a:analyze"]["key"] == "analyze|screen:auto@10|128x72|blue_noise|cpu"
    assert ids(plan([VIDEO], extra={"python": True}))[0] == "python"


@needs_node
def test_every_kind_of_item():
    assert ids(plan([{"id": "a", "kind": "audio", "seconds": 30.0}])) == ["a:audio", "a:analyze", "a:convert", "check", "assemble"]
    assert plan([{"id": "a", "kind": "audio", "seconds": 30.0}])[1]["units"] == 31  # 1 fps の止まった絵 (AudioOnly.stillFrameCount)
    assert ids(plan([{"id": "a", "kind": "image"}])) == ["a:analyze", "a:convert", "check", "assemble"]
    assert ids(plan([{"id": "a", "kind": "vox", "frames": 9}])) == ["a:convert", "check", "assemble"]
    assert ids(plan([{"id": "a", "kind": "mmd", "seconds": 3.0}])) == ["a:mmd", "a:mmd_voxels", "a:convert", "check", "assemble"]
    pair = ids(plan([VIDEO], {"mode": "extrude", "pairFlat": True, "anamorphic": True},
                    {"background": {"seconds": 5}}))
    assert pair == ["bg:frames", "bg:audio", "a:frames", "a:audio", "a:analyze", "a:convert", "a:flat.analyze", "a:flat.convert",
                    "a:bg.analyze", "a:bg.convert", "check", "assemble"]


@needs_node
def test_image_mode_stages():
    small = ids(plan([VIDEO], {"imageMode": True}))
    assert small[-2:] == ["image:frames", "image:sheets"] and "a:image_frames" not in small
    full = plan([VIDEO, {"id": "p", "kind": "image"}], {"imageMode": True, "imageFullSize": True})
    assert ids(full)[:4] == ["a:frames", "a:audio", "a:image_frames", "a:analyze"]
    assert {s["id"]: s for s in full}["a:image_frames"]["units"] == 361  # 予算が分かるまでは 30 fps の見込み
    planned = plan([VIDEO], {"imageMode": True, "imageFullSize": True},
                   {"imagePlan": {"width": 384, "height": 216, "fps": 20, "seconds": [10.0]}})
    assert {s["id"]: s for s in planned}["a:image_frames"]["units"] == 200
    # 古い版向けと、.vox・MMD だけのときは、画像モードを作らない
    assert not [i for i in ids(plan([VIDEO], {"imageMode": True, "target": "legacy"})) if "image" in i]
    assert not [i for i in ids(plan([{"id": "v", "kind": "vox", "frames": 9}], {"imageMode": True})) if "image" in i]


@needs_node
def test_two_picture_sizes_are_two_rounds():
    """小さい端末用の絵も入れると、並べる → 書き出すを小さい順に 2 回くり返す (worker.js の img_progress と同じ名前)。"""
    both = {"imageMode": True, "imageFullSize": True, "imageBothTiers": True}
    before = {s["id"]: s for s in plan([VIDEO], both)}
    assert list(before)[-4:] == ["image:frames", "image:sheets", "image:2:frames", "image:2:sheets"]
    assert before["image:frames"]["default"] < before["image:2:frames"]["default"]  # 小さいほうが先
    chosen = {"width": 512, "height": 288, "fps": 20, "seconds": [10.0]}
    table = {s["id"]: s for s in plan([VIDEO], both, {"imagePlan": {**chosen, "sizes": [[1, 192, 108], [3, 512, 288]]}})}
    assert [(table[i]["units"], table[i]["key"].split("|")[2]) for i in ("image:sheets", "image:2:sheets")] == [
        (200, "192x108"), (200, "512x288")]
    # 1 つの大きさで足りたときと、予算を決められなかったときは、2 回目の段階を 0 にして残り時間から外す
    single = {s["id"]: s for s in plan([VIDEO], both, {"imagePlan": {**chosen, "sizes": [[1, 512, 288]]}})}
    failed = {s["id"]: s for s in plan([VIDEO], {**both, "imageFullSize": False})}
    assert single["image:sheets"]["units"] == 200 and single["image:2:sheets"]["units"] == 0
    assert failed["image:sheets"]["units"] == 120 and failed["image:2:frames"]["units"] == 0


@needs_node
def test_every_stage_has_a_default_and_a_name():
    stages = plan([{**VIDEO, "id": "secret"}, {"id": "secret_m", "kind": "mmd", "seconds": 1.0, "size": "h40"}],
                  {"mode": "extrude", "pairFlat": True, "anamorphic": True, "imageMode": True, "imageFullSize": True},
                  {"background": {"seconds": 5}, "python": True})
    for stage in stages:
        assert stage["default"] > 0 and "secret" not in stage["key"]
        for table in LOCALES.values():
            assert f"progress.stage.{stage['label']}" in table


@needs_node
def test_the_texts_are_the_same_as_the_windows_version():
    base = {"label": "convert", "video": 1, "videos": 2, "elapsed": 0}
    snapshots = [{**base, "state": "running", "percent": p, "minutes": m} for p, m in ((0, 0), (43, 3), (5, 60), (5, 70), (99, 1500))]
    snapshots += [{**base, "state": "calculating", "percent": None, "minutes": None}, {**base, "state": "stopped", "percent": 3, "minutes": None}]
    snapshots += [{**base, "state": "done", "percent": 100, "minutes": None, "label": None, "elapsed": e} for e in (0.4, 59.6, 252, 3725)]
    for language in ("ja", "en", "de"):
        table = {k: v for k, v in LOCALES[language].items() if k.startswith("progress.")}
        got = ask(texts=[[table, s] for s in snapshots])["texts"]
        assert got == [list(gui_progress.texts(Translator(language), s)) for s in snapshots]


@needs_node
def test_lengths_of_a_dance_and_a_vox():
    keys = b"".join(b"name".ljust(15, b"\0") + struct.pack("<I", frame) + bytes(92) for frame in (0, 90, 45))
    vmd = b"Vocaloid Motion Data 0002".ljust(30, b"\0") + bytes(20) + struct.pack("<I", 3) + keys
    vox = b"VOX " + bytes(16) + (b"SIZE" + struct.pack("<II3I", 12, 0, 4, 5, 6)) * 3
    got = ask(measure=[["vmdSeconds", list(vmd)], ["vmdSeconds", [1, 2]], ["voxInfo", list(vox)], ["voxInfo", []]])["measure"]
    assert got == [3, None, {"frames": 3, "size": "4x5x6", "cells": 120}, None]


def test_the_page_and_the_worker_are_connected():
    """値を画面で決め打ちしない: worker は段階と数だけを送り、％は build_progress.js だけが計算する。"""
    app, worker, ui = ((WEB / name).read_text(encoding="utf-8") for name in ("app.js", "worker.js", "ui.js"))
    assert '$("progress").value' not in app and "PROGRESS_HOOK" not in worker
    assert not re.search(r'post\("progress", \{ value', worker)
    assert "STAGE_HOOK = null" in worker
    assert "ClipEdit.range(v, durationLimit(s)).length" in app  # 切り出した動画は、使う所の長さで見込む
    assert "BuildProgress.Tracker" in app and "UI.progress(" in app and "progress(" in ui
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert html.index('src="build_progress.js"') < html.index('src="ui.js"') < html.index('src="app.js"')
