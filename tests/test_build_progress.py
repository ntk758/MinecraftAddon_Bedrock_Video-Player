"""作っている間の％と残り時間の計算 (build_progress.py と web/build_progress.js) のテスト。

2 つは同じテストデータ (tests/data/build_progress_cases.json) で同じ結果になること。設計:
docs/superpowers/specs/2026-12-23-build-progress-eta-design.md
"""
import json
import math
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build_progress as bp  # noqa: E402

DATA = json.loads((ROOT / "tests" / "data" / "build_progress_cases.json").read_text(encoding="utf-8"))
NODE = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def play(case):
    """場面の出来事を順に渡し、tick の結果の一覧と、履歴に書く分を返す。"""
    progress = bp.BuildProgress(case["stages"], case.get("history"), 0, case.get("videos", 1))
    ticks = []
    for op, *args in case["ops"]:
        if op == "tick":
            ticks.append(progress.tick(args[0]))
        else:
            getattr(progress, op)(*args)
    return {"ticks": ticks, "records": [list(r) for r in progress.records()]}


def play_js(query):
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "build_progress.mjs"), str(ROOT / "web" / "build_progress.js")],
                            input=json.dumps(query), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def check(case, result):
    expected = [args[1] for op, *args in case["ops"] if op == "tick"]
    assert len(expected) == len(result["ticks"])
    for n, (want, got) in enumerate(zip(expected, result["ticks"])):
        for key, value in want.items():
            shown = got[key]
            if isinstance(value, (int, float)) and not isinstance(value, bool) and shown is not None:
                assert shown == pytest.approx(value, abs=0.05), (case["name"], n, key, got)
            else:
                assert shown == value, (case["name"], n, key, got)
    if "records" in case:
        assert [r[0] for r in result["records"]] == [r[0] for r in case["records"]]
        assert [r[1] for r in result["records"]] == pytest.approx([r[1] for r in case["records"]])


@pytest.mark.parametrize("case", DATA["cases"], ids=[c["name"][:60] for c in DATA["cases"]])
def test_shared_cases(case):
    check(case, play(case))


@NODE
def test_shared_cases_in_the_browser_version():
    for case, result in zip(DATA["cases"], play_js({"cases": DATA["cases"]})["cases"], strict=True):
        check(case, result)


def random_case(seed):
    """乱数で作った長い作成 (動画 3 本。速さは揺れ、途中で失敗・量の訂正・止まることもある)。"""
    rng = random.Random(seed)
    stages, ops, now = [], [], 0.0
    kinds = ["frames", "audio", "analyze", "convert", "flat_convert"]
    for video in range(1, 4):
        for kind in kinds:
            stages.append({"id": f"{kind}:{video}", "kind": kind, "label": kind, "video": video,
                           "units": rng.choice([None, 50, 200]) if kind == "frames" else rng.randint(1, 300),
                           "key": f"{kind}|m|64x64|none|{rng.choice(['auto', '-'])}",
                           "default": {"cpu": 0.02, "gpu": 0.01} if kind == "convert" else 0.03,
                           "group": "browser" if kind == "frames" else "python"})
    stages.append({"id": "assemble", "kind": "assemble", "label": "assemble", "video": None, "units": 1,
                   "key": "assemble|-", "default": 2.0, "group": "python"})
    history = {s["key"].replace("auto", "cpu"): [rng.uniform(0.001, 0.2) for _ in range(rng.randint(1, 5))]
               for s in stages if rng.random() < 0.5}
    next_tick = 0.0
    failed = rng.choice([None, 2])
    for stage in stages:
        if stage["video"] == failed and stage["kind"] == "convert":
            ops.append(["drop_video", failed, now])
            continue
        if stage["video"] == failed and stage["kind"] == "flat_convert":
            continue
        ops.append(["begin", stage["id"], now])
        total = stage["units"] or rng.randint(20, 100)
        counted = rng.random() < 0.7
        speed = rng.uniform(0.01, 0.2)
        steps = 12
        for step in range(1, steps + 1):
            now += speed * total / steps * rng.uniform(0.3, 2.0)
            while next_tick <= now:
                ops.append(["tick", next_tick, {}])
                next_tick += 1.0
            if counted:
                ops.append(["report", stage["id"], total * step // steps, total, now])
        if stage["kind"] == "analyze":
            ops.append(["device", rng.choice(["cpu", "gpu"])])
        ops.append(["end", stage["id"], now])
    ops += [["finish", now], ["tick", now, {}]]
    return {"name": f"random {seed}", "videos": 3, "stages": stages, "history": history, "ops": ops}


RANDOM = [random_case(seed) for seed in range(30)]


def test_the_percentage_never_goes_back_and_reaches_100_only_at_the_end():
    for case in RANDOM:
        ticks = play(case)["ticks"]
        shown = [t["percent"] for t in ticks if t["percent"] is not None]
        assert shown == sorted(shown), case["name"]
        assert all(p <= 99 for p in shown[:-1]) and shown[-1] == 100
        assert all(t["seconds"] is None or (math.isfinite(t["seconds"]) and t["seconds"] >= 0) for t in ticks)
        # 1 度数字を出したら「計算中」に戻らない
        states = [t["state"] for t in ticks]
        assert "calculating" not in states[states.index("running"):] if "running" in states else True


@NODE
def test_python_and_javascript_agree_on_random_builds():
    for case, js in zip(RANDOM, play_js({"cases": RANDOM})["cases"], strict=True):
        py = play(case)
        assert len(py["ticks"]) == len(js["ticks"]) > 10
        for a, b in zip(py["ticks"], js["ticks"]):
            assert a.keys() == b.keys()
            for key in a:
                assert a[key] == (pytest.approx(b[key], abs=1e-6) if isinstance(b[key], float) else b[key]), (case["name"], key)
        assert [r[0] for r in py["records"]] == [r[0] for r in js["records"]]
        assert [r[1] for r in py["records"]] == pytest.approx([r[1] for r in js["records"]])


def test_minutes_do_not_flicker_at_the_border():
    assert [bp.shown_minutes(seconds, previous) for seconds, previous, _ in DATA["minutes"]] == [m for *_, m in DATA["minutes"]]


def test_broken_history_is_ignored():
    for item in DATA["history"]:
        assert bp.clean_history(item["given"]) == item["clean"]
    assert bp.clean_history({"a": [float("nan"), float("inf"), 1.0]}) == {"a": [1.0]}


def test_history_keeps_the_last_five_and_forgets_old_conditions():
    history = {}
    for n in range(1, 8):
        history = bp.add_records(history, [("convert|k", float(n))])
    assert history == {"convert|k": [7.0, 6.0, 5.0, 4.0, 3.0]}
    history = bp.add_records({}, [(f"k{n}", 1.0) for n in range(bp.HISTORY_KEYS + 10)])
    assert len(history) == bp.HISTORY_KEYS and "k0" not in history and f"k{bp.HISTORY_KEYS + 9}" in history
    # 使った条件は新しい順に残る
    assert list(bp.add_records({"a": [1.0], "b": [1.0]}, [("a", 2.0)])) == ["b", "a"]


@NODE
def test_the_browser_version_has_the_same_helpers():
    out = play_js({"minutes": [[s, p] for s, p, _ in DATA["minutes"]], "clean": [i["given"] for i in DATA["history"]],
                   "add": [[{}, [["a", 1], ["a", 2]]], [{"a": [1], "b": [1]}, [["a", 2]]]]})
    assert out["minutes"] == [m for *_, m in DATA["minutes"]]
    assert out["clean"] == [i["clean"] for i in DATA["history"]]
    assert out["add"][0] == {"a": [2, 1]} and list(out["add"][1]) == ["b", "a"]
    for name in ("RECENT_SECONDS", "MIN_MEASURED", "SMOOTHING_SECONDS", "HISTORY_LENGTH", "HISTORY_KEYS"):
        assert out["constants"][name] == getattr(bp, name), name
