"""開発者向けの部品 (packages/minecraft-video-engine) に、アドオンと同じモジュールを写す。

    python scripts/build_sdk.py            写し直す
    python scripts/build_sdk.py --check    写しが古ければ名前を出して 1 で終わる

元はリポジトリのルートの .js。写し (lib/) は手で直さない (tests/test_sdk.py が、元と同じことを確かめる)。
"""
import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "packages" / "minecraft-video-engine"
# Minecraft の API を読まない (Node でも動く) モジュールだけ
MODULES = ("block_colors.js", "codec.js", "playback_tuning.js", "screen_effects.js", "screen_events.js", "screen_system.js")


def _text(path):
    """改行の違い (Windows の取り出し) は、違いに数えない。"""
    return path.read_bytes().replace(b"\r\n", b"\n") if path.is_file() else None


def outdated(package=PACKAGE):
    """元と違う・足りない・元に無い写し。"""
    names = [f"lib/{name}" for name in MODULES if _text(package / "lib" / name) != _text(ROOT / name)]
    extra = [f"lib/{p.name}" for p in (package / "lib").glob("*") if p.name not in MODULES]
    if _text(package / "LICENSE") != _text(ROOT / "LICENSE"):
        names.append("LICENSE")
    return sorted(names + extra)


def build(package=PACKAGE):
    lib = package / "lib"
    if lib.exists():
        shutil.rmtree(lib)
    lib.mkdir(parents=True)
    for name in MODULES:
        (lib / name).write_bytes(_text(ROOT / name))
    (package / "LICENSE").write_bytes(_text(ROOT / "LICENSE"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="写さずに、古い写しを調べる")
    args = parser.parse_args(argv)
    if args.check:
        stale = outdated()
        print("\n".join(stale) if stale else "up to date")
        return 1 if stale else 0
    build()
    print(f"copied {len(MODULES)} modules to {PACKAGE / 'lib'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
