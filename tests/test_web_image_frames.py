"""ブラウザ版の画像モードを専用の大きさで作る (web/image_frames.js、TODO の P1-5、設計の案 A) のテスト。

設計: docs/superpowers/specs/2026-12-05-p1-5-web-image-mode-size-design.md。予算は Windows 版と同じ
image_mode.budget.plan を worker の Pyodide で計算し、その大きさでコマを取り直して PNG で worker に送る。
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import video_player_gui as gui  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

PLAN = {"width": 512, "height": 288, "fps": 30, "seconds": [2.0, 0.5], "fits": True, "changed": []}


def run(query):
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "image_frames.mjs"), str(ROOT / "web" / "image_frames.js")],
                            input=json.dumps(query), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_the_budget_arguments_match_the_windows_defaults():
    constants = run({})["constants"]
    assert constants == {"priority": gui.DEFAULT_IMAGE_PRIORITY, "tier": int(gui.DEFAULT_IMAGE_TIER),
                         "width": gui.IMAGE_MODE_WIDTH, "fps": gui.IMAGE_MODE_FPS, "snap": True}


@pytest.mark.parametrize("size", [(128, 72), (64, 64), (96, 32), (16, 160), (1, 1)])
def test_the_requested_size_matches_the_windows_version(size):
    out = run({"requestSize": [list(size)]})["requestSize"][0]
    assert (out["width"], out["height"]) == gui.image_mode_size(*size)


def test_the_plan_request_carries_the_durations_and_the_source_size():
    out = run({"planRequest": [[[3.5, 1.0], {"width": 128, "height": 72}, [1920, 1080]]]})["planRequest"][0]
    assert out == {"durations": [3.5, 1.0], "width": 512, "height": 288, "fps": 30, "priority": "quality", "tier": 2,
                   "snap": True, "sourceSize": [1920, 1080]}


def test_a_source_twice_as_large_is_drawn_at_twice_the_size():
    out = run({"scaleFor": [[PLAN, 1920, 1080], [PLAN, 1024, 576], [PLAN, 1023, 576], [PLAN, 640, 360]]})["scaleFor"]
    assert out == [2, 2, 1, 1]


def test_frames_are_drawn_at_k_times_the_plan_and_sent_one_by_one():
    out = run({"extract": [{"plan": PLAN, "index": 0, "length": 10, "duration": 10, "source": [1920, 1080]}]})["extract"][0]
    # 2 秒 × 30 fps = 60 コマ。canvas は 1 枚 (1024×576) を使い回す
    assert out["result"] == {"count": 60, "scale": 2}
    assert out["canvases"] == [[1024, 576]]
    assert [index for index, _ in out["sent"]] == list(range(60))
    assert out["seeks"][1] == pytest.approx(1 / 30 + 0.001)
    assert out["progress"][-1] == [60, 60]


def test_the_count_follows_the_plan_seconds_and_the_readable_length():
    out = run({"extract": [{"plan": PLAN, "index": 1, "length": 10, "duration": 10, "source": [640, 360]},
                           {"plan": PLAN, "index": 0, "length": 1.0, "duration": 1.0, "source": [640, 360]}]})["extract"]
    assert out[0]["result"] == {"count": 15, "scale": 1}
    assert out[0]["canvases"] == [[512, 288]]
    assert out[1]["result"]["count"] == 30


def test_cancelling_stops_the_extraction():
    out = run({"extract": [{"plan": PLAN, "index": 0, "length": 10, "duration": 10, "source": [640, 360], "cancelAt": 5}]})
    assert out["extract"][0]["result"] == {"error": "cancelled"}
    assert len(out["extract"][0]["sent"]) == 5


def test_the_page_has_the_switch_and_saves_it_off_by_default():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    switch = re.search(r'<input type="checkbox" id="imageFullSize"[^>]*>', html)
    assert switch and "checked" not in switch.group(0)
    assert html.index('src="image_frames.js"') < html.index('src="app.js"')
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert '"imageFullSize"' in app[app.index("const SAVED_FIELDS"):app.index("const SAVED_FIELDS") + 400]


def test_the_worker_uses_the_windows_budget_and_the_sent_frames():
    worker = (ROOT / "web" / "worker.js").read_text(encoding="utf-8")
    assert "budget.plan(" in worker and '"planImage"' in worker and '"imageFrame"' in worker
    assert "reduce(" in worker


def test_both_tiers_ask_for_two_budgets_and_only_change_the_size():
    """「小さい端末用も入れる」は Windows 版の「両方」と同じ (--subpack-tiers 2,5 と、なめらかさの優先)。"""
    s = {"width": 128, "height": 72, "imageBothTiers": True}
    out = run({"planRequest": [[[3.5], s, None]]})["planRequest"][0]
    args, _note = gui.image_extra_args(gui.BOTH_TIERS, "quality", figures=False)
    assert out["priority"] == args[args.index("--priority") + 1]
    assert ",".join(str(t) for t in out["tiers"]) == args[args.index("--subpack-tiers") + 1]


def test_the_page_can_add_the_smaller_version():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    switch = re.search(r'<input type="checkbox" id="imageBothTiers"[^>]*>', html)
    assert switch and "checked" not in switch.group(0)
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert '"imageBothTiers"' in app[app.index("const SAVED_FIELDS"):app.index("const SAVED_FIELDS") + 400]
    worker = (ROOT / "web" / "worker.js").read_text(encoding="utf-8")
    assert "budget.plan_tiers(" in worker and "build_tiered_files(" in worker
