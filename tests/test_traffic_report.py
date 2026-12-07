"""scripts/traffic_report.py の --usage-row (docs/USAGE_REVIEW.md の表の 1 行、TODO.md の P1-7)。ネットワークは使わない。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import traffic_report as tr  # noqa: E402


def release(tag, exe, addons, prerelease=False):
    assets = [{"name": f"BlockVideoPlayer-{tag}-windows-x64.zip", "download_count": exe}]
    assets += [{"name": f"BlockVideoPlayer-sample-{tag}.mcaddon", "download_count": n} for n in addons]
    assets.append({"name": "SHA256SUMS.txt", "download_count": 99})
    return {"tag_name": tag, "prerelease": prerelease, "draft": False, "assets": assets}


RELEASES = [release("showcase-source", 0, [7], prerelease=True), release("v6.45.0", 4, [2, 3]),
            release("v6.44.0", 10, [5]), release("v6.43.1", 1, []), release("v6.43.0", 50, [60])]


def test_usage_row_counts_the_latest_three_releases():
    row = tr.usage_row(RELEASES, "2026-12-07")
    assert row == ("| 2026-12-07 | v6.45.0: 4 / 5、v6.44.0: 10 / 5、v6.43.1: 1 / 0 | 未記入 | 未記入 | 未記入 | 未記入 | |")


def test_usage_row_has_the_columns_of_the_review_table():
    table = (ROOT / "docs" / "USAGE_REVIEW.md").read_text(encoding="utf-8")
    header = next(line for line in table.splitlines() if line.startswith("| 日付 |"))
    assert tr.usage_row(RELEASES, "2026-12-07").count("|") == header.count("|")


def test_cli_usage_row_prints_only_the_row(monkeypatch, capsys):
    monkeypatch.setattr(tr, "gh", lambda path: RELEASES if path.startswith("releases") else {})
    assert tr.main(["--usage-row", "--date", "2026-12-07"]) == 0
    assert capsys.readouterr().out.strip().startswith("| 2026-12-07 | v6.45.0: 4 / 5")
