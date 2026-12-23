"""ゲーム内で画面の平均の色を出すための、ブロックの色の表 (block_colors.js) が、変換の色の表と一致することを確かめる。"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mvcodec.color import BLOCK_SIDE_RGB, PALETTES  # noqa: E402


def table():
    text = (ROOT / "block_colors.js").read_text(encoding="utf-8")
    return {name: int(value, 16) for name, value in re.findall(r'"([a-z0-9_:]+)": 0x([0-9a-f]{6})', text)}


def test_the_table_has_every_palette_block_with_its_side_colour():
    colors = table()
    blocks = {item["block"] for palette in PALETTES.values() for item in palette}
    assert set(colors) == blocks
    for block in blocks:
        r, g, b = (int(c) for c in BLOCK_SIDE_RGB[block])
        assert colors[block] == (r << 16) | (g << 8) | b, block


def test_the_table_is_what_the_script_writes():
    """手で直していない (scripts/make_block_colors_js.py --check が通る)。"""
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_block_colors_js.py"), "--check"], capture_output=True,
                            text=True, encoding="utf-8", check=False)
    assert result.returncode == 0, result.stdout + result.stderr
