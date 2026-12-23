"""変換の色の表 (mvcodec/color.py) から、ゲーム内で使うブロックの色の表 (block_colors.js) を作る。

スクリーンのまわりの光 (screen_effects.js) が、今の画面の平均の色を出すのに使う。画面は立てて見るので、側面の色を書く。

    python scripts/make_block_colors_js.py            # 書く
    python scripts/make_block_colors_js.py --check    # 今のファイルと同じか確かめる (違えば終了コード 1)
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mvcodec.color import BLOCK_SIDE_RGB, PALETTES  # noqa: E402

OUTPUT = ROOT / "block_colors.js"
HEADER = """/**
 * Block & Image Video Player - ブロックの側面の色 (0xRRGGBB)
 *
 * scripts/make_block_colors_js.py が mvcodec/color.py の色の表から作る。手で直さない (tests/test_block_colors.py が確かめる)。
 */
export const BLOCK_COLORS = Object.freeze({
"""


def render() -> str:
    blocks = sorted({item["block"] for palette in PALETTES.values() for item in palette})
    rows = []
    for block in blocks:
        r, g, b = (int(c) for c in BLOCK_SIDE_RGB[block])
        rows.append(f'  "{block}": 0x{r:02x}{g:02x}{b:02x},\n')
    return HEADER + "".join(rows) + "});\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = render()
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            print("block_colors.js is out of date: run python scripts/make_block_colors_js.py")
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
