"""影 (セルフシャドウ・地面の影) の有る無しで、1 コマを描く時間と最大メモリを測る (docs/research/mmd_render_shadows_2026-11.md)。

    python scripts/bench_mmd_shadow.py --pmx model.pmx --motion dance.vmd --out-dir bench_out

設定ごとに別のプロセスで描く (ピークのメモリが混ざらない)。時間は 1 コマを --repeat 回描いた最小。
PNG は <out-dir>/<高さ>p_<設定>.png に書く。結果は JSON を 1 行ずつ標準出力へ。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CONFIGS = {"off": (False, False), "self": (True, False), "ground": (False, True), "both": (True, True)}


def _peak_mib() -> float:
    import psutil
    info = psutil.Process().memory_info()
    return (getattr(info, "peak_wset", None) or info.rss) / 1024 ** 2


def run_one(args) -> dict:
    import numpy as np
    from PIL import Image

    from image_mode import rig_anim
    from mvcodec import mmd_render

    self_shadow, ground_shadow = CONFIGS[args.config]
    width, height = args.width, args.height
    dance = rig_anim.PosedDance(args.pmx, args.motion, seconds=2.0, rate=30, log=lambda *_: None, face_vmds=[],
                                expressions=True, physics=None, camera_vmd=None)
    scene = mmd_render.Scene(dance.model, Path(args.pmx).parent)
    points = np.concatenate([scene.posed(dance.skins[k])[0] for k in range(0, len(dance.skins), 4)])
    camera = mmd_render.framing_camera(points, width / height)
    vertices, normals = scene.posed(dance.skins[min(args.frame, len(dance.skins) - 1)])
    settings = mmd_render.RenderSettings(width, height, supersample=args.supersample, background=(32, 36, 48, 255),
                                         self_shadow=self_shadow, ground_shadow=ground_shadow,
                                         shadow_quality=args.quality)
    before = _peak_mib()
    times = []
    for _ in range(args.repeat):
        start = time.perf_counter()
        image = mmd_render.render([(scene, vertices, normals)], camera, settings)
        times.append(time.perf_counter() - start)
    out = Path(args.out_dir) / f"{height}p_{args.config}_{args.quality}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(image[..., :3]).save(out)
    return {"size": f"{width}x{height}", "supersample": args.supersample, "config": args.config, "quality": args.quality,
            "min_s": round(min(times), 2), "times_s": [round(t, 2) for t in times],
            "peak_before_render_mib": round(before), "peak_mib": round(_peak_mib()), "png": str(out)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="影の有る無しの、1 コマの時間とメモリ")
    parser.add_argument("--pmx", required=True)
    parser.add_argument("--motion", required=True)
    parser.add_argument("--out-dir", default="bench_out")
    parser.add_argument("--sizes", default="1280x720,1920x1080", help="幅x高さ (コンマ区切り)")
    parser.add_argument("--quality", default="standard", choices=("low", "standard", "high"))
    parser.add_argument("--frame", type=int, default=20)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--supersample", type=int, default=2)
    parser.add_argument("--config", default=None, choices=tuple(CONFIGS), help="内部用: 1 つの設定だけ、このプロセスで描く")
    parser.add_argument("--width", type=int, default=1280, help="内部用")
    parser.add_argument("--height", type=int, default=720, help="内部用")
    args = parser.parse_args(argv)
    if args.config:
        print(json.dumps(run_one(args), ensure_ascii=False))
        return 0
    for size in args.sizes.split(","):
        width, height = (int(v) for v in size.lower().split("x"))
        for config in CONFIGS:
            cmd = [sys.executable, str(Path(__file__).resolve()), "--pmx", args.pmx, "--motion", args.motion,
                   "--out-dir", args.out_dir, "--quality", args.quality, "--frame", str(args.frame),
                   "--repeat", str(args.repeat), "--supersample", str(args.supersample), "--config", config,
                   "--width", str(width), "--height", str(height)]
            result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if result.returncode != 0:
                print(f"エラー ({size} {config}): {result.stderr.strip()[-400:]}", file=sys.stderr)
                return 1
            print(result.stdout.strip(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
