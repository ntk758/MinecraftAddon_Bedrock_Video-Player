"""なめらかな MMD の人物の裂け目と、物理の裏返りを測る (docs/superpowers/specs/2026-12-07-mmd-mesh-tearing-design.md)。

- 裂け目: PMX のウェイトどおりに動かした頂点 (mmd.skin_vertices) と、三角形を部品に載せて動かした頂点
  (rig_mesh.posed_vertices) の距離。三角形ごとの 3 頂点の最大を、測ったフレームの最大で取る。
  「悪い」は、その距離が身長 (頂点の y の幅) の share 倍を超えるもの
- 裏返り: 物理で動く剛体 (種類が 0 でない) のボーンの、隣のフレームどうしの回転の角度が limit_deg を超えた回数

使い方 (作業場所から):
    python benchmark/mmd_mesh_tearing.py --pmx model.pmx --vmd dance.vmd [--start 900 --end 1500 --physics standard --pieces 512]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from image_mode import rig_mesh, rig_stretch  # noqa: E402
from mvcodec import mmd, mmd_physics  # noqa: E402


def tearing(model, skins: np.ndarray, mesh: rig_mesh.MeshRig, every: int = 25, share: float = 0.01) -> dict:
    """skins (F, B, 4, 4) の every フレームおきで、三角形ごとのずれの最大。"""
    extended, scales = rig_mesh.pose_parts(skins, mesh, model)
    corners = mesh.face_vertices
    worst = np.zeros(len(corners))
    for k in range(0, len(skins), max(1, every)):
        true = mmd.skin_vertices(model, np.asarray(skins[k], np.float64))[corners]
        posed = rig_mesh.posed_vertices(mesh, extended[k], None if scales is None else scales[k])
        worst = np.maximum(worst, np.linalg.norm(true - posed, axis=2).max(axis=1))
    height = float(np.ptp(np.asarray(model.positions)[:, 1]))
    bad = worst > share * height
    material = rig_mesh._face_materials(model)[mesh.faces]
    by_material = {}
    for m in np.unique(material):
        sel = material == m
        by_material[model.materials[m]["name"]] = (float(bad[sel].mean()), int(sel.sum()))
    return {"bad": int(bad.sum()), "total": len(worst), "p99": float(np.percentile(worst, 99)),
            "max": float(worst.max()), "by_material": by_material}


def flips(model, skins: np.ndarray, limit_deg: float = 90.0) -> dict:
    """物理で動くボーンが、隣のフレームどうしで limit_deg を超えて回った回数と、最大の角度の大きい 5 本。"""
    bones = sorted({b["bone"] for b in model.rigid_bodies if b["mode"] != mmd.RIGID_FOLLOW_BONE and b["bone"] >= 0})
    if not bones or len(skins) < 2:
        return {"count": 0, "worst": []}
    rot = np.asarray(skins, np.float64)[:, bones, :3, :3]
    rel = np.einsum("fbji,fbjk->fbik", rot[:-1], rot[1:])
    angle = np.degrees(np.arccos(np.clip((np.trace(rel, axis1=2, axis2=3) - 1) / 2, -1, 1)))
    peak = angle.max(axis=0)
    worst = [(model.bones[bones[i]]["name"], round(float(peak[i]), 1)) for i in np.argsort(-peak)[:5]]
    return {"count": int((angle > limit_deg).sum()), "worst": worst}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pmx", required=True)
    parser.add_argument("--vmd", required=True)
    parser.add_argument("--start", type=int, default=900)
    parser.add_argument("--end", type=int, default=1500)
    parser.add_argument("--physics", default="standard", choices=["off", *mmd_physics.PRESETS])
    parser.add_argument("--pieces", type=int, default=rig_stretch.DEFAULT_PIECES, help="build_mesh_rig の pieces (0 は使わない)")
    args = parser.parse_args(argv)
    model = mmd.read_pmx(args.pmx)
    poser = mmd.Poser(model)
    tracks = mmd.read_vmd(args.vmd)
    started = time.perf_counter()
    skins = mmd_physics.simulate(model, poser, tracks, list(range(args.start, args.end)),
                                 None if args.physics == "off" else args.physics)
    simulated = time.perf_counter()
    mesh = rig_mesh.build_mesh_rig(model, posed=[skins], pieces=args.pieces)
    built = time.perf_counter()
    report = tearing(model, skins, mesh)
    flipped = flips(model, skins)
    print(f"物理 {args.physics}、フレーム {args.start}〜{args.end}、まとまり {args.pieces} まで")
    print(f"時間: 物理 {simulated - started:.1f} 秒、骨組み {built - simulated:.1f} 秒")
    print(f"ボーン: {len(mesh.bones)} 本 (中間のボーン {len(mesh.joints)} 本、伸び縮みするまとまり {len(mesh.pieces)} 本)、使わなかった三角形 {mesh.skipped}")
    print(f"悪い三角形: {report['bad']} / {report['total']}、ずれ 99% 点 {report['p99']:.3f}、最大 {report['max']:.3f}")
    for name, (bad, count) in sorted(report["by_material"].items(), key=lambda item: -item[1][0]):
        if bad > 0:
            print(f"  {bad * 100:5.1f}%  {count:6d}  {name}")
    print(f"裏返り (1 フレームで 90° 超): {flipped['count']} 回、最大の 5 本 {flipped['worst']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
