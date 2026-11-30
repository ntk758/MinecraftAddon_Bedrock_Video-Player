"""撮影用のカメラ (film_shots.js) の単体テストを node で走らせる。"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_film_shots_unit_tests():
    if shutil.which("node") is None:
        pytest.skip("node が必要")
    result = subprocess.run(["node", "--test", "tests/js/film_shots_test.mjs"], cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", timeout=120, check=False)
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
    assert re.search(r"^(?:ℹ|#) pass [1-9]\d*", result.stdout, re.M), result.stdout[-2000:]
    assert re.search(r"^(?:ℹ|#) fail 0$", result.stdout, re.M), result.stdout[-2000:]


def test_film_shots_has_no_minecraft_import():
    text = (ROOT / "film_shots.js").read_text(encoding="utf-8")
    assert "@minecraft" not in text
