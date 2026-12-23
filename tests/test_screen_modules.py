"""Minecraft の API を使わないアドオンのモジュール (再生の重さ・出来事・演出) の単体テストを node で走らせる。"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MODULES = ("playback_tuning", "screen_events", "screen_effects", "screen_links", "stage_builder")


@pytest.mark.parametrize("module", MODULES)
def test_unit_tests(module):
    if shutil.which("node") is None:
        pytest.skip("node が必要")
    result = subprocess.run(["node", "--test", f"tests/js/{module}_test.mjs"], cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", timeout=300, check=False)
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
    assert re.search(r"^(?:ℹ|#) pass [1-9]\d*", result.stdout, re.M), result.stdout[-2000:]
    assert re.search(r"^(?:ℹ|#) fail 0$", result.stdout, re.M), result.stdout[-2000:]


@pytest.mark.parametrize("module", MODULES + ("venue_shapes", "venue_cinema", "venue_live"))
def test_modules_do_not_import_minecraft(module):
    text = (ROOT / f"{module}.js").read_text(encoding="utf-8")
    assert "@minecraft" not in text
