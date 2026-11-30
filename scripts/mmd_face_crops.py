"""骨で動かす MMD の人物 (画像モード) の顔を、正面から見た絵にする (docs/research/mmd_hair_layers_2026-11.md の画像)。

    python scripts/mmd_face_crops.py --pmx model.pmx --presets 256x2,384x2,512x1 --out docs/images/mmd_hair_bleed_after

人物は初期姿勢で 1 つの部品にまとめ (踊りなし)、ゲームと同じ板 (rig.part_quads) を作る。正面 (-y の向き) から見て、
画素ごとに一番手前の板の画素を描く (平行投影。面の明るさは付けない)。顔の範囲は材質「face」の三角形の外形から決める
(上の 65 % と、その上の髪の 10 %)。画素は板の画素そのまま (1 画素 = 板の 1 画素) を、--width の幅に拡大する。
--compare に 2 つの接頭辞を渡すと、前と後の絵を左右に並べた 1 枚も作る。

--mean-colours は直す前の色 (面ごとの色を捨て、どの面もボクセルの全部の点の平均) で描く。--measure は、正しい絵
(三角形の上の点を細かい格子の画素ごとに並べ、一番手前の点 (と、その 0.15 画素以内の点) の色) との差 (RGB の差の平均と、
8 を超える画素の割合) を、切り抜きの全部と、一番手前の材質ごと (GROUPS) に出す。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def front_view(built, scale_texels: int) -> tuple[np.ndarray, np.ndarray]:
    """部品の板を正面から見た絵 (高さ, 幅, 3) と、画素があるか (高さ, 幅)。格子の細かさ × scale_texels の画素。"""
    from image_mode import rig as rigmod

    t = scale_texels
    sx, _sy, sz = built.grid.size
    colour = np.zeros((sz * t, sx * t, 3), np.uint8)
    depth = np.full((sz * t, sx * t), np.iinfo(np.int64).max)
    for bone in built.bones:
        for quad in rigmod.part_quads(built, bone, shade=False):
            if quad.axis != 1:
                continue
            image = quad.image   # [行 = z, 列 = x]
            rows, cols = np.nonzero(image[..., 3] > 0)
            z = quad.b0 * t + rows
            x = quad.a0 * t + cols
            nearer = quad.k < depth[z, x]
            z, x, rows, cols = z[nearer], x[nearer], rows[nearer], cols[nearer]
            depth[z, x] = quad.k
            colour[z, x] = image[rows, cols, :3]
    present = depth < np.iinfo(np.int64).max
    return colour[::-1], present[::-1]


def face_box(model, materials, grid, name: str = "face") -> tuple[int, int, int, int]:
    """材質 name の三角形の外形から、顔の切り抜き (x0, x1, z0, z1。粗い格子のボクセル)。"""
    index = next((i for i, m in enumerate(model.materials) if m["name"] == name), None)
    if index is None:
        raise ValueError(f"材質 {name} がありません")
    start, end, _texture, _diffuse = materials.ranges[index]
    points = grid.to_voxel(np.asarray(model.positions, np.float64)[model.faces[start:end]].reshape(-1, 3))
    lo, hi = points.min(axis=0), points.max(axis=0)
    span = hi[2] - lo[2]
    return int(lo[0]), int(hi[0]) + 1, int(lo[2] + span * 0.35), int(hi[2] + span * 0.1)


def reference_view(model, materials, grid, depth_tolerance: float = 0.15):
    """正しい絵 (高さ, 幅, 3): 三角形の上の点 (rig.surface_voxels と同じ点と色) を grid の画素ごとに並べ、一番手前の点と、
    その depth_tolerance 画素以内の点の色の平均。ボクセルにしないので、奥の層の色は手前に混ざらない。
    戻り値は (色, 画素があるか, 一番手前の点の材質の番号 (無い所は -1))。"""
    from mvcodec import mmd

    sx, _sy, sz = grid.size
    sums = np.zeros((sz, sx, 3))
    counts = np.zeros((sz, sx))
    nearest = np.full((sz, sx), np.inf)
    material = np.full((sz, sx), -1)
    batches = []
    for number, (start, end, texture, diffuse) in enumerate(materials.ranges):
        if end <= start or diffuse[3] <= 0.01:
            continue
        tri = grid.to_voxel(np.asarray(model.positions, np.float64)[model.faces[start:end]])
        points, uvs, _owners = mmd._triangle_points(tri, model.uvs[model.faces[start:end]], 0.5)
        if texture is not None:
            th, tw = texture.shape[:2]
            tx = np.clip((np.mod(uvs[:, 0], 1) * tw).astype(int), 0, tw - 1)
            ty = np.clip((np.mod(uvs[:, 1], 1) * th).astype(int), 0, th - 1)
            rgba = texture[ty, tx].astype(np.float64)
            visible = rgba[:, 3] >= 128
            colours = rgba[visible, :3] * np.clip(diffuse[:3], 0, 1)[None]
            points = points[visible]
        else:
            colours = np.tile(np.clip(diffuse[:3], 0, 1) * 255, (len(points), 1))
        cells = np.floor(points).astype(np.int64)
        inside = (cells[:, 0] >= 0) & (cells[:, 0] < sx) & (cells[:, 2] >= 0) & (cells[:, 2] < sz)
        row, col = sz - 1 - cells[inside, 2], cells[inside, 0]
        batches.append((row, col, points[inside, 1], colours[inside]))
        before = nearest.copy()
        np.minimum.at(nearest, (row, col), points[inside, 1])
        material[nearest < before] = number
    for row, col, depth, colours in batches:
        near = depth <= nearest[row, col] + depth_tolerance
        np.add.at(sums, (row[near], col[near]), colours[near])
        np.add.at(counts, (row[near], col[near]), 1)
    present = counts > 0
    return np.clip(np.rint(sums / np.maximum(counts, 1)[..., None]), 0, 255).astype(np.uint8), present, material


def drop_face_colours(built):
    """直す前の色にする: 面ごとの色を捨てる (どの面もボクセルの全部の点の平均。細かい表面も同じ)。"""
    from dataclasses import replace

    fine = None if built.fine is None else replace(built.fine, faces=None)
    return replace(built, rest=replace(built.rest, faces=None), fine=fine)


# 差を分けて数える所 (正しい絵の一番手前の材質。名前は Alicia の材質。None は切り抜きの全部)
GROUPS = {"all": None, "hair": ["hair", "maegami"], "eyes": ["eye", "eyehole", "eyebrush", "tear"],
          "skin": ["face"]}


def crop(pmx: str, voxels: int, texels: int, width: int, mean_colours: bool = False,
         measure: bool = False) -> tuple[Image.Image, dict | None]:
    from image_mode import rig as rigmod

    model, materials = rigmod.load_model(pmx)
    built = rigmod.build_rig(model, materials, [], voxels=voxels, texels=texels)
    if mean_colours:
        built = drop_face_colours(built)
    image, present = front_view(built, texels)
    x0, x1, z0, z1 = face_box(model, materials, built.grid)
    sz = built.grid.size[2]
    t = texels
    window = (slice((sz - z1) * t, (sz - z0) * t), slice(x0 * t, x1 * t))
    part, mask = image[window], present[window]
    out = np.where(mask[..., None], part, np.array([24, 26, 33], np.uint8))
    picture = Image.fromarray(out)
    stats = None
    if measure:
        truth, known, material = reference_view(model, materials,
                                                rigmod.fine_grid(built.grid, t) if t > 1 else built.grid)
        both = mask & known[window]
        error = np.abs(part.astype(np.float64) - truth[window].astype(np.float64)).mean(axis=2)
        names = np.array([m["name"] for m in model.materials] + [""])
        nearest = names[material[window]]
        stats = {"preset": f"{voxels}x{texels}", "mean_colours": mean_colours}
        for group, members in GROUPS.items():
            chosen = both if members is None else both & np.isin(nearest, members)
            values = error[chosen]
            stats[group] = {"pixels": int(chosen.sum()), "mean_abs_error": round(float(values.mean()), 2),
                            "over_8_pct": round(float((values > 8).mean() * 100), 1)}
    return picture.resize((width, round(width * picture.height / picture.width)), Image.NEAREST), stats


def side_by_side(rows: list[tuple[str, Path, Path]], output: Path) -> None:
    """前 | 後 の 2 列を、細かさごとに縦に並べる。"""
    images = [(label, Image.open(a), Image.open(b)) for label, a, b in rows]
    gap, head = 8, 22
    width = max(a.width + b.width for _l, a, b in images) + 3 * gap
    height = sum(max(a.height, b.height) + head for _l, a, b in images) + gap
    sheet = Image.new("RGB", (width, height), (18, 19, 24))
    draw = ImageDraw.Draw(sheet)
    y = gap
    for label, a, b in images:
        draw.text((gap, y + 4), f"{label}  before", fill=(230, 230, 230))
        draw.text((2 * gap + a.width, y + 4), f"{label}  after", fill=(230, 230, 230))
        sheet.paste(a, (gap, y + head))
        sheet.paste(b, (2 * gap + a.width, y + head))
        y += head + max(a.height, b.height)
    sheet.save(output)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="MMD の人物の顔を正面から見た絵にします")
    parser.add_argument("--pmx", required=True)
    parser.add_argument("--presets", default="256x2,384x2,512x1", help="ボクセルx板の画素 (カンマで複数)")
    parser.add_argument("--out", default=None, help="出力の接頭辞 (<接頭辞>_<ボクセル>x<画素>.png)")
    parser.add_argument("--width", type=int, default=360)
    parser.add_argument("--mean-colours", action="store_true", help="直す前の色 (どの面もボクセルの平均) で描く")
    parser.add_argument("--measure", action="store_true", help="正しい絵との差 (RGB の差の平均、8 を超える画素の割合 %%)")
    parser.add_argument("--compare", nargs=3, metavar=("BEFORE", "AFTER", "OUTPUT"), default=None,
                        help="前と後の接頭辞と、並べた絵の出力")
    args = parser.parse_args(argv)
    presets = [tuple(int(v) for v in p.split("x")) for p in args.presets.split(",")]
    if args.out or args.measure:
        for voxels, texels in presets:
            picture, stats = crop(args.pmx, voxels, texels, args.width, args.mean_colours, args.measure)
            if args.out:
                path = Path(f"{args.out}_{voxels}x{texels}.png")
                picture.save(path)
                print(path)
            if stats:
                print(json.dumps(stats))
    if args.compare:
        before, after, output = args.compare
        side_by_side([(f"{v}x{t}", Path(f"{before}_{v}x{t}.png"), Path(f"{after}_{v}x{t}.png")) for v, t in presets],
                     Path(output))
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
