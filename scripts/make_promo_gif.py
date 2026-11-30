"""Minecraft の中の録画から、宣伝の GIF を切り出す (MMD の 3 つの見せ方など)。

    python scripts/make_promo_gif.py 録画.mp4 --start 秒 --seconds 秒 [--aspect 16:9|9:16] [--crop x,y,w,h]
        [--width 640] [--fps 15] [--max-mb 10] -o out.gif
    python scripts/make_promo_gif.py --stack a.gif b.gif c.gif -o three.gif

- --crop が無ければ、録画の真ん中を --aspect の縦横比で切る。--crop があれば、その長方形を --width の幅に縮める。
- 色は ffmpeg の palettegen (stats_mode=diff) → paletteuse (dither=bayer)。
- --max-mb を超えたら fps を FPS_STEPS の順に下げ、それでも超えたら幅を 0.85 倍ずつ下げて作り直す。最後の設定を出す。
- --stack は、同じ高さに合わせて横に並べる (一番短いものの長さ、最初の GIF の fps)。
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FPS_STEPS = (15, 12, 10, 8, 6)
SCALE_STEP = 0.85
MIN_WIDTH = 120


def _even(value: float) -> int:
    return max(2, int(value) // 2 * 2)


def _ffmpeg(args: list[str]) -> None:
    result = subprocess.run(["ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise SystemExit(f"ffmpeg が失敗しました: {result.stderr.strip()[-400:]}")


def _probe_size(path: str) -> tuple[int, int]:
    result = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                             "stream=width,height", "-of", "csv=p=0", path], capture_output=True, text=True)
    width, height = (int(v) for v in result.stdout.strip().split(",")[:2])
    return width, height


def crop_box(size: tuple[int, int], aspect: str, crop: str | None) -> tuple[int, int, int, int]:
    """切り出す長方形 (x, y, w, h)。crop があればそれ、無ければ真ん中を aspect の縦横比で。"""
    if crop:
        x, y, w, h = (int(v) for v in crop.split(","))
        return x, y, w, h
    width, height = size
    a, b = (int(v) for v in aspect.split(":"))
    if width * b > height * a:          # 録画のほうが横長: 横を切る
        w, h = _even(height * a / b), _even(height)
    else:
        w, h = _even(width), _even(width * b / a)
    return (width - w) // 2, (height - h) // 2, w, h


def make_gif(source: str, output: Path, start: float, seconds: float, box, width: int, fps: float) -> None:
    x, y, w, h = box
    height = _even(width * h / w)
    scale = f"crop={w}:{h}:{x}:{y},fps={fps:g},scale={width}:{height}:flags=lanczos"
    with tempfile.TemporaryDirectory() as temp:
        palette = Path(temp) / "palette.png"
        cut = ["-ss", f"{start:g}", "-t", f"{seconds:g}", "-i", source]
        _ffmpeg([*cut, "-vf", f"{scale},palettegen=stats_mode=diff", str(palette)])
        _ffmpeg([*cut, "-i", str(palette), "-lavfi", f"{scale}[v];[v][1:v]paletteuse=dither=bayer:bayer_scale=4",
                 "-loop", "0", str(output)])


def stack(parts: list[str], output: Path) -> None:
    inputs = [arg for part in parts for arg in ("-i", part)]
    filters = "".join(f"[{i}:v]scale=-2:ih[s{i}];" for i in range(len(parts)))
    joined = "".join(f"[s{i}]" for i in range(len(parts)))
    graph = f"{filters}{joined}hstack=inputs={len(parts)}:shortest=1,split[a][b];[a]palettegen=stats_mode=diff[p];" \
            "[b][p]paletteuse=dither=bayer:bayer_scale=4"
    _ffmpeg([*inputs, "-filter_complex", graph, "-loop", "0", str(output)])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", nargs="?", help="録画 (.mp4 など)")
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--seconds", type=float, default=6.0)
    parser.add_argument("--aspect", default="16:9", choices=("16:9", "9:16", "1:1"))
    parser.add_argument("--crop", default=None, help="切り出す長方形 x,y,w,h (録画の画素)")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--fps", type=float, default=15)
    parser.add_argument("--max-mb", type=float, default=10.0)
    parser.add_argument("--stack", nargs="+", default=None, help="横に並べる GIF")
    parser.add_argument("-o", "--output", required=True)
    args = parser.parse_args(argv)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg が見つかりません")
    if args.stack:
        stack(args.stack, output)
        print(f"{output}: {output.stat().st_size / 1024 / 1024:.2f} MB")
        return 0
    if not args.source:
        parser.error("録画か --stack を指定してください")
    box = crop_box(_probe_size(args.source), args.aspect, args.crop)
    width, fps = args.width, args.fps
    limit = args.max_mb * 1024 * 1024
    steps = [f for f in FPS_STEPS if f < fps]
    while True:
        make_gif(args.source, output, args.start, args.seconds, box, width, fps)
        size = output.stat().st_size
        if size <= limit:
            break
        if steps:
            fps = steps.pop(0)
        elif width * SCALE_STEP >= MIN_WIDTH:
            width = _even(width * SCALE_STEP)
        else:
            print(f"注意: 一番小さい設定でも {size / 1024 / 1024:.2f} MB で、{args.max_mb} MB を超えています")
            break
    print(f"{output}: {output.stat().st_size / 1024 / 1024:.2f} MB、幅 {width}、{fps:g} fps、{args.seconds:g} 秒")
    return 0


if __name__ == "__main__":
    sys.exit(main())
