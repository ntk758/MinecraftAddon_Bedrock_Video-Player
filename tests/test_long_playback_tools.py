"""長時間の再生の記録の道具 (TODO.md の P0-6): scripts/sample_process.py と scripts/analyze_content_log.py。

実際のプロセスや Minecraft は使わない (出力の解析だけを、決まった文字列で確かめる)。
"""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import analyze_content_log as acl  # noqa: E402
import sample_process as sp  # noqa: E402

COUNTER = """2026-12-07T21:00:00.0000000+09:00\t\\\\pc\\process(minecraft.windows)\\working set - private\t1073741824
2026-12-07T21:00:00.0000000+09:00\t\\\\pc\\process(minecraft.windows)\\% processor time\t250.5
2026-12-07T21:00:05.0000000+09:00\t\\\\pc\\process(minecraft.windows)\\working set - private\t1132462080
2026-12-07T21:00:05.0000000+09:00\t\\\\pc\\process(minecraft.windows)\\% processor time\t180
2026-12-07T21:00:05.0000000+09:00\t\\\\pc\\process(bedrock_server)\\working set - private\t524288000
"""


def test_counter_lines_become_rows_per_time_and_process():
    rows = sp.parse_counter_lines(COUNTER.splitlines())
    assert rows[0] == {"time": "2026-12-07T21:00:00.0000000+09:00", "process": "minecraft.windows",
                       "memory_mb": 1024.0, "cpu_percent": 250.5}
    assert rows[1]["memory_mb"] == pytest.approx(1080.0) and rows[1]["cpu_percent"] == 180.0
    assert rows[2] == {"time": "2026-12-07T21:00:05.0000000+09:00", "process": "bedrock_server",
                       "memory_mb": 500.0, "cpu_percent": None}


def test_counter_lines_skip_noise():
    assert sp.parse_counter_lines(["", "Get-Counter : 警告", "a\tb"]) == []


def test_command_asks_for_both_counters_of_every_process():
    command = sp.counter_command(["Minecraft.Windows", "bedrock_server"], 5, 2100)
    script = command[-1]
    assert command[0].lower().startswith("powershell")
    for name in ("Minecraft.Windows", "bedrock_server"):
        assert f"\\Process({name})\\Working Set - Private" in script and f"\\Process({name})\\% Processor Time" in script
    assert "-SampleInterval 5" in script and "-MaxSamples 420" in script


def test_rows_are_written_as_csv(tmp_path):
    out = sp.write_csv(sp.parse_counter_lines(COUNTER.splitlines()), tmp_path / "mem.csv")
    with open(out, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["process"] == "minecraft.windows" and rows[0]["memory_mb"] == "1024.0"
    assert rows[2]["cpu_percent"] == ""


LOG = """[2026-12-07 21:00:00:000 INFO] [Scripting] [bvpimg] start video=demo frame=0 playMs=0 now=1000000
[2026-12-07 21:00:30:000 INFO] [Scripting] [bvpimg] stats video=demo frame=900 playMs=30000 now=1030000 tps=20.0 uncountedMs=0
[2026-12-07 21:01:00:000 INFO] [Scripting] [bvpimg] stats video=demo frame=1650 playMs=55000 now=1060000 tps=10.2 uncountedMs=4800
unrelated line
"""


def test_content_log_stats_become_a_table():
    rows = acl.parse_stats(LOG.splitlines())
    assert rows == [
        {"namespace": "bvpimg", "elapsed_s": 0.0, "video": "demo", "frame": 900, "play_s": 30.0, "tps": 20.0, "uncounted_s": 0.0,
         "drift_s": None},
        {"namespace": "bvpimg", "elapsed_s": 30.0, "video": "demo", "frame": 1650, "play_s": 55.0, "tps": 10.2,
         "uncounted_s": 4.8, "drift_s": None},
    ]


def test_block_mode_stats_lines_have_the_drift():
    # main.js (ブロックモード) は数えなかった秒の代わりに映像の遅れ (driftS) を書く。名前空間ごとに経過を数える
    log = ["[Scripting] [bvpimg] stats video=a frame=10 playMs=30000 now=5000000 tps=20.0 uncountedMs=0",
           "[Scripting] [badapple] stats video=b frame=300 playMs=30000 now=5010000 tps=19.5 driftS=0.25",
           "[Scripting] [badapple] stats video=b frame=598 playMs=60000 now=5040500 tps=18.0 driftS=-0.10"]
    rows = acl.parse_stats(log)
    assert [r["namespace"] for r in rows] == ["bvpimg", "badapple", "badapple"]
    assert rows[1] == {"namespace": "badapple", "elapsed_s": 0.0, "video": "b", "frame": 300, "play_s": 30.0,
                       "tps": 19.5, "uncounted_s": None, "drift_s": 0.25}
    assert rows[2]["elapsed_s"] == 30.5 and rows[2]["drift_s"] == -0.1


def test_content_log_cli_writes_csv(tmp_path, capsys):
    log = tmp_path / "ContentLog.txt"
    log.write_text(LOG, encoding="utf-8")
    out = tmp_path / "stats.csv"
    assert acl.main([str(log), "--out", str(out)]) == 0
    assert "2 行" in capsys.readouterr().out
    assert out.read_text(encoding="utf-8").splitlines()[0].startswith("namespace,elapsed_s")


def test_content_log_without_stats_is_an_error(tmp_path, capsys):
    log = tmp_path / "empty.txt"
    log.write_text("nothing\n", encoding="utf-8")
    assert acl.main([str(log), "--out", str(tmp_path / "x.csv")]) == 1
    assert "stats" in capsys.readouterr().err
