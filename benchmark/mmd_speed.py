"""MMD の姿勢・人物・描いた動画の 1 コマの速さを測る (docs/PERFORMANCE.md の「MMD」の節の数字を出す道具)。

    python benchmark/mmd_speed.py --pmx model.pmx --motion dance.vmd --seconds 5
    python benchmark/mmd_speed.py --pmx model.pmx --motion dance.vmd --seconds 5 --pose batched --renderer gpu

測るだけで、ファイルは残さない (人物は作業フォルダーを作らずメモリの中で作る)。結果は 1 行ずつ「名前 秒」で出し、
--json があればその形でも書く。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _timed(label, results, fn):
    start = time.perf_counter()
    value = fn()
    results[label] = round(time.perf_counter() - start, 2)
    print(f"{label} {results[label]:.2f}s", flush=True)
    return value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="MMD の姿勢・人物・描く 1 コマの速さを測ります")
    parser.add_argument("--pmx", required=True)
    parser.add_argument("--motion", required=True)
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--pose", default="sequential", choices=("sequential", "batched"))
    parser.add_argument("--renderer", default="cpu", choices=("cpu", "gpu"))
    parser.add_argument("--fps", type=float, default=30.0, help="姿勢と描く 1 コマの fps (人物は rig_anim の既定)")
    parser.add_argument("--voxels", type=int, default=256)
    parser.add_argument("--texels", type=int, default=2)
    parser.add_argument("--skip", action="append", default=[], choices=("pose", "figure", "mesh", "render"),
                        help="測らない所 (何回でも)")
    parser.add_argument("--json", default=None, help="結果を書く JSON")
    args = parser.parse_args(argv)

    from image_mode import rig_anim
    from mvcodec import mmd_render

    batched = args.pose == "batched"
    quiet = lambda *_a, **_k: None  # noqa: E731
    results = {"pose": args.pose, "renderer": args.renderer, "seconds": args.seconds}
    if "pose" not in args.skip:
        for physics in (None, "standard"):
            _timed(f"pose_{physics or 'off'}", results, lambda physics=physics: rig_anim.PosedDance(
                args.pmx, args.motion, seconds=args.seconds, rate=args.fps, log=quiet, physics=physics, batched=batched))
    if "figure" not in args.skip:
        _timed(f"figure_voxels{args.voxels}_texels{args.texels}", results, lambda: rig_anim.mmd_figure(
            args.pmx, args.motion, identifier="bench", figure_blocks=4.0, seconds=args.seconds, log=quiet,
            physics="standard", voxels=args.voxels, texels=args.texels, batched=batched))
    if "mesh" not in args.skip:
        _timed("figure_mesh", results, lambda: rig_anim.mesh_figure(
            args.pmx, args.motion, identifier="bench", figure_blocks=4.0, seconds=args.seconds, log=quiet,
            physics="standard", batched=batched))
    if "render" not in args.skip:
        dance = rig_anim.PosedDance(args.pmx, args.motion, seconds=min(args.seconds, 1.0), rate=args.fps, log=quiet,
                                    physics=None, batched=batched)
        scene = mmd_render.Scene(dance.model, Path(args.pmx).parent, log=quiet)
        settings = mmd_render.RenderSettings(1280, 720, supersample=2)
        skin = dance.skins[len(dance.skins) // 2]
        vertices, normals = scene.posed(skin)
        camera = mmd_render.framing_camera(vertices, 1280 / 720)
        if args.renderer == "gpu":
            from mvcodec import mmd_render_gpu
            reason = mmd_render_gpu.unavailable_reason()
            if reason:
                print(f"GPU の描き手を使えません: {reason}")
                return 1
            renderer = mmd_render_gpu.GpuRenderer([scene], settings)
            draw = lambda: renderer.render([scene.posed(skin)], camera)  # noqa: E731
        else:
            draw = lambda: mmd_render.render([(scene, *scene.posed(skin))], camera, settings)  # noqa: E731
        draw()  # 1 回目 (準備・キャッシュ) は数えない
        _timed("render_frame_720p_ss2_x5", results, lambda: [draw() for _ in range(5)])
        results["render_frame_720p_ss2"] = round(results.pop("render_frame_720p_ss2_x5") / 5, 3)
        print(f"render_frame_720p_ss2 {results['render_frame_720p_ss2']:.3f}s (1 コマ)")
    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
