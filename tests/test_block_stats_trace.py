"""ブロックモードの 30 秒ごとの記録 (main.js の trace の「stats」の行、TODO.md の P0-6)。

長い再生の確認で、Content Log に TPS・今のコマ・映像の遅れを残す。scripts/analyze_content_log.py が表にする。
テストでは間隔 (STATS_TRACE_TICKS) を 20 tick に書き換えて、短い動画で確かめる。
"""
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_playback_control import drive, scene  # noqa: E402,F401 (scene はフィクスチャ)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

STATS = re.compile(r"^\[badapple\] stats video=demo frame=(\d+) playMs=(\d+) now=(\d+) tps=([\d.]+|-) "
                   r"driftS=(-?[\d.]+)$")


def short_interval(work):
    main = work / "main.js"
    text = main.read_text(encoding="utf-8")
    assert "const STATS_TRACE_TICKS = 600;" in text
    main.write_text(text.replace("const STATS_TRACE_TICKS = 600;", "const STATS_TRACE_TICKS = 20;"), encoding="utf-8")


def test_block_mode_writes_a_stats_line_every_interval(scene, tmp_path):
    path, _data = scene
    steps = [{"event": "badapple:setup"}, {"event": "badapple:start"}, {"tick": 70}]
    out = drive(tmp_path / "addon", {"demo": path}, steps, prepare=short_interval)
    assert out["errors"] == []
    lines = [m for m in (STATS.match(line) for line in out["logs"]) if m]
    assert len(lines) >= 2, out["logs"]
    frames = [int(m.group(1)) for m in lines]
    assert frames == sorted(frames) and frames[-1] > frames[0]
    assert all(m.group(4) == "-" or float(m.group(4)) > 0 for m in lines)


def test_no_stats_line_while_stopped(scene, tmp_path):
    path, _data = scene
    steps = [{"event": "badapple:setup"}, {"tick": 70}]
    out = drive(tmp_path / "addon", {"demo": path}, steps, prepare=short_interval)
    assert not [line for line in out["logs"] if " stats " in line]
