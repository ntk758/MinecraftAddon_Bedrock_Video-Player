"""Minecraft の Content Log から、30 秒ごとの記録 (stats の行) を CSV の表にする (TODO.md の P0-6)。

    python scripts/analyze_content_log.py ContentLog.txt --out stats.csv

image_mode/image_main.js は、再生中 30 秒ごとに次の行を console.log に出す
(設定 > クリエイター > Content Log の「ファイル」を Info 以上にしたときだけファイルに残る):

    [<名前空間>] stats video=<ID> frame=<コマ> playMs=<再生位置 ms> now=<Date.now() ms> tps=<TPS> uncountedMs=<数えなかった ms>

main.js (ブロックモード) は 600 tick ごとに、uncountedMs の代わりに driftS (映像の遅れの秒。正なら映像が遅い) を書く。

表の列: namespace, elapsed_s (その名前空間の最初の stats の行からの実時間), video, frame, play_s, tps, uncounted_s
(画像モードだけ), drift_s (ブロックモードだけ)。elapsed_s と play_s の差の広がりが、時計の遅れ (P0-2) の目安になる。
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mvcodec.resources import use_utf8_for_pipes  # noqa: E402

LINE = re.compile(r"\[(?P<ns>[a-z0-9_]+)\] stats video=(?P<video>\S+) frame=(?P<frame>\d+) playMs=(?P<play>\d+) "
                  r"now=(?P<now>\d+) tps=(?P<tps>[\d.]+|-)"
                  r"(?: uncountedMs=(?P<uncounted>\d+)| driftS=(?P<drift>-?[\d.]+))")
FIELDS = ["namespace", "elapsed_s", "video", "frame", "play_s", "tps", "uncounted_s", "drift_s"]


def parse_stats(lines) -> list[dict]:
    rows, first = [], {}
    for line in lines:
        m = LINE.search(line)
        if not m:
            continue
        now = int(m["now"])
        start = first.setdefault(m["ns"], now)
        rows.append({"namespace": m["ns"], "elapsed_s": round((now - start) / 1000, 3), "video": m["video"],
                     "frame": int(m["frame"]), "play_s": round(int(m["play"]) / 1000, 3),
                     "tps": None if m["tps"] == "-" else float(m["tps"]),
                     "uncounted_s": None if m["uncounted"] is None else round(int(m["uncounted"]) / 1000, 3),
                     "drift_s": None if m["drift"] is None else float(m["drift"])})
    return rows


def main(argv=None) -> int:
    use_utf8_for_pipes()
    parser = argparse.ArgumentParser(description="Content Log の stats の行 (画像モード・ブロックモード) を CSV にする")
    parser.add_argument("log", help="Content Log のファイル")
    parser.add_argument("--out", required=True, help="書く CSV")
    args = parser.parse_args(argv)
    log = Path(args.log)
    if not log.is_file():
        print(f"エラー: ファイルが見つかりません: {log}", file=sys.stderr)
        return 1
    rows = parse_stats(log.read_text(encoding="utf-8", errors="replace").splitlines())
    if not rows:
        print("エラー: stats の行がありません (Content Log の「ファイル」を Info 以上にして、30 秒以上再生してください)",
              file=sys.stderr)
        return 1
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "" if row[k] is None else row[k] for k in FIELDS})
    print(f"{len(rows)} 行を書きました: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
