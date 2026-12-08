"""プロセスのメモリと CPU を、決まった間隔で CSV に記録する (Windows、TODO.md の P0-6・P1-1・P1-3)。

    python scripts/sample_process.py Minecraft.Windows [bedrock_server ...] --interval 5 --duration 2100 --out mem.csv

Windows の標準の Get-Counter (PowerShell) を 1 回だけ起動し、項目「Working Set - Private」(MB) と「% Processor Time」
(%、論理コアの合計なので 100 を超えることがある) を読み続ける。新しい依存は足さない。
プロセスの名前は拡張子なし (クライアントは Minecraft.Windows、BDS は bedrock_server)。
"""
from __future__ import annotations

import argparse
import csv
import math
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mvcodec.resources import use_utf8_for_pipes  # noqa: E402

FIELDS = ["time", "process", "memory_mb", "cpu_percent"]
PATH = re.compile(r"\\process\((?P<name>[^)]+)\)\\(?P<counter>.+)$", re.I)


def counter_command(process_names: list[str], interval_s: float, duration_s: float) -> list[str]:
    """Get-Counter を続けて読み、1 行に「時刻<TAB>項目のパス<TAB>値」を出す PowerShell のコマンド。"""
    interval = max(1, round(interval_s))
    samples = max(1, math.ceil(duration_s / interval))
    counters = ",".join(f"'\\Process({name})\\Working Set - Private','\\Process({name})\\% Processor Time'"
                        for name in process_names)
    script = (f"Get-Counter -Counter {counters} -SampleInterval {interval} -MaxSamples {samples} "
              "-ErrorAction SilentlyContinue | ForEach-Object { $t = $_.Timestamp.ToString('o'); "
              "foreach ($s in $_.CounterSamples) { \"$t`t$($s.Path)`t$($s.CookedValue)\" } }")
    return ["powershell", "-NoProfile", "-Command", script]


def parse_counter_lines(lines) -> list[dict]:
    """counter_command の出力の行を、(時刻, プロセス) ごとの {time, process, memory_mb, cpu_percent} にする (出た順)。"""
    rows: dict[tuple[str, str], dict] = {}
    for line in lines:
        parts = line.rstrip("\r\n").split("\t")
        if len(parts) != 3:
            continue
        time, path, value = parts
        match = PATH.search(path)
        try:
            number = float(value)
        except ValueError:
            continue
        if not match:
            continue
        name, counter = match.group("name").lower(), match.group("counter").lower()
        row = rows.setdefault((time, name), {"time": time, "process": name, "memory_mb": None, "cpu_percent": None})
        if counter.startswith("working set"):
            row["memory_mb"] = round(number / (1024 * 1024), 1)
        elif counter.startswith("% processor"):
            row["cpu_percent"] = round(number, 1)
    return list(rows.values())


def write_csv(rows: list[dict], out_csv: Path) -> Path:
    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "" if row[k] is None else row[k] for k in FIELDS})
    return out_csv


def sample(process_names: list[str], interval_s: float, duration_s: float, out_csv: Path) -> Path:
    """Get-Counter を動かして記録し、終わったら CSV を書く。途中の行は標準出力にも出す。"""
    process = subprocess.Popen(counter_command(process_names, interval_s, duration_s), stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
    lines = []
    assert process.stdout is not None
    for line in process.stdout:
        lines.append(line)
        print(line.rstrip(), flush=True)
    process.wait()
    rows = parse_counter_lines(lines)
    if not rows:
        raise RuntimeError("記録できませんでした (プロセスが動いていないか、名前が違います。拡張子なしで指定します)")
    return write_csv(rows, out_csv)


def main(argv=None) -> int:
    use_utf8_for_pipes()
    parser = argparse.ArgumentParser(description="プロセスのメモリと CPU を CSV に記録する (Windows)")
    parser.add_argument("names", nargs="+", help="プロセスの名前 (拡張子なし。例 Minecraft.Windows)")
    parser.add_argument("--interval", type=float, default=5, help="間隔 (秒、既定 5)")
    parser.add_argument("--duration", type=float, default=1800, help="長さ (秒、既定 1800)")
    parser.add_argument("--out", required=True, help="書く CSV")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        print("エラー: Windows でだけ動きます (Get-Counter を使うため)", file=sys.stderr)
        return 1
    try:
        out = sample(args.names, args.interval, args.duration, Path(args.out))
    except RuntimeError as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1
    print(f"書きました: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
