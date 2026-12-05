"""三角形の人物 (なめらか) の、実機で決まりを確かめるための試験用のアドオンを作る
(docs/superpowers/plans/2026-12-05-mmd-mesh-figure.md の Task 2)。

    python scripts/make_mesh_test_pack.py dist/test/BlockVideoPlayer-test-mesh-probe.mcaddon

入っているもの (/bvpimg:setup <ID> → /bvpimg:start):
- rot_test: 正八面体 (面ごとに違う色の三角形の板 8 枚) を、cube の rotation の決まりの候補 16 通り
  (image_mode/mesh_geom.py の CONVENTIONS) で 4×4 に並べたもの。正しい候補だけ、八面体が閉じて見える
  (ほかは板が飛び出したり、すき間が開いたりする)。八面体の右手前の 2 本の柱 (紫と水色) の高さ (段の数 1〜4) が番号:
  番号 = (紫 - 1) * 4 + (水色 - 1)。
- poly_0〜poly_3: 文字 F を描いた正方形を poly_mesh で 1 つずつ (POLY_VARIANTS の番号)。poly_mesh は、cube の無い
  自分のボーン (POLY_BONE。pivot は 1 ブロック上の (0, 16, 0)) に入れ、三角形は 3 つ目の頂点を繰り返した 4 頂点で書く。
  右隣に、同じ絵を軸にそろった板 (実機で確かめ済みの north の面) で置いてある。
  正しい候補だけ、F が右隣の板と同じ高さ・同じ向きになる。
- poly_tri: poly_0 と同じ F を、3 頂点の poly で書いたもの (cube の無い自分のボーン)。見えるかどうか。
- poly_light: 法線つきの球 (poly_mesh)。ゲームの光 (lighting world) で描く。上が明るく下が暗ければ、法線の向きが合っている。

1 回目 (2026-12-05) の答え: 八面体は候補 5、球は明るさが変わらない (法線の陰は出ない)。cube と同じボーンに入れた
3 頂点の poly の F は、どの候補でも見えなかった (それで poly_0〜3 を今の形に変え、poly_tri を足した)。
2 回目の答え: poly_0・poly_1 (全体の座標) だけが板の左に正しい高さで出たが、全部水色 (uvs が 0〜1 として読まれ、
端に寄った)。poly_2・poly_3 (pivot から) と poly_tri (3 頂点) は見えない。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import convert_image_mode  # noqa: E402
from image_mode import mesh_geom, planes  # noqa: E402
from mvcodec.resources import use_utf8_for_pipes  # noqa: E402
from pack_builder import write_file_atomic  # noqa: E402

# (positions の空間, UV の v の向き)。番号はこの並び
POLY_VARIANTS = [("model", "down"), ("model", "up"), ("bone", "down"), ("bone", "up")]
FACE_COLOURS = [(230, 60, 60), (60, 190, 70), (60, 90, 230), (240, 220, 50),
                (210, 70, 210), (60, 210, 220), (250, 150, 40), (240, 240, 240)]
PURPLE, CYAN, WHITE, GREY = (150, 60, 200), (60, 200, 230), (245, 245, 245), (120, 120, 120)
RADIUS = 8.0          # 八面体の頂点の中心からの距離 (geometry の単位 = 1/16 ブロック)
SPACING = 40.0        # 八面体を並べる間隔
TEXEL = 4.0           # 板の画素 (geometry の 1 単位あたり)
STEP = 2.0            # 番号の柱の 1 段の高さ
SQUARE = 16.0         # F の正方形の 1 辺
F_PIXELS = 32
POLY_PIVOT = (0.0, 16.0, 0.0)
POLY_BONE = "p0"


def solid(colour, size: int = 4) -> np.ndarray:
    image = np.zeros((size, size, 4), np.uint8)
    image[..., :3] = colour
    image[..., 3] = 255
    return image


def triangle_image(pixels: np.ndarray, size: tuple[int, int], colour) -> np.ndarray:
    """三角形の中 (と、縁から半画素の所) を colour、外を透明にした画像 (高さ, 幅, 4)。"""
    width, height = size
    ys, xs = np.mgrid[0:height, 0:width]
    centres = np.stack([xs + 0.5, ys + 0.5], axis=-1).reshape(-1, 2)
    inside = np.ones(len(centres), bool)
    for i in range(3):
        a, b, c = pixels[i], pixels[(i + 1) % 3], pixels[(i + 2) % 3]
        edge = b - a
        normal = np.array([-edge[1], edge[0]]) / max(np.linalg.norm(edge), 1e-9)
        if (c - a) @ normal < 0:
            normal = -normal
        inside &= (centres - a) @ normal >= -0.5
    image = np.zeros((height, width, 4), np.uint8)
    image.reshape(-1, 4)[inside] = (*colour, 255)
    return image


def f_image() -> np.ndarray:
    """左右・上下の向きが分かる F (白地に黒、上の辺は赤)。"""
    image = Image.new("RGBA", (F_PIXELS, F_PIXELS), (*WHITE, 255))
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, F_PIXELS - 1, 2], fill=(220, 40, 40, 255))
    draw.rectangle([8, 6, 12, 27], fill=(0, 0, 0, 255))
    draw.rectangle([8, 6, 24, 10], fill=(0, 0, 0, 255))
    draw.rectangle([8, 15, 20, 18], fill=(0, 0, 0, 255))
    return np.asarray(image)


def octahedron(centre) -> list[np.ndarray]:
    c = np.asarray(centre, np.float64)
    out = []
    for sx in (1, -1):
        for sy in (1, -1):
            for sz in (1, -1):
                out.append(c + RADIUS * np.array([[sx, 0, 0], [0, sy, 0], [0, 0, sz]], np.float64))
    return out


def box_cube(lo, hi, place: planes.Placement, size: int = 4) -> dict:
    """軸にそろった箱。6 面とも同じ色の画像 (place の size×size)。"""
    uv = {"uv": [place.x, place.y], "uv_size": [size, size]}
    return {"origin": [planes._num(v) for v in lo], "size": [planes._num(h - l) for l, h in zip(lo, hi)],
            "uv": {face: dict(uv) for face in ("north", "south", "east", "west", "up", "down")}}


def pillars(base, purple: int, cyan: int, purple_place, cyan_place) -> list[dict]:
    x, y, z = base
    cubes = []
    for count, place, dx in ((purple, purple_place, 0.0), (cyan, cyan_place, 3.0)):
        for step in range(count):
            lo = (x + dx, y + step * STEP, z)
            cubes.append(box_cube(lo, (lo[0] + 2, lo[1] + STEP - 0.4, lo[2] + 2), place))
    return cubes


def _figure(images: list[np.ndarray], build, size_blocks) -> dict:
    sheets, [places], _per_sheet, size = planes.pack_frames([images], max_sheet=2048, gutter=1)
    bones = build(places, size)
    return {"frames": 1, "per_sheet": 1, "sheet_width": size[0], "sheet_height": size[1],
            "sheets": [Image.fromarray(sheets[0], "RGBA")], "bones": bones,
            "quads": sum(len(b.get("cubes", [])) for b in bones), "size_blocks": size_blocks}


def rotation_figure() -> dict:
    """候補 16 通りの八面体と番号の柱 (ボーン f0)。"""
    plates = []   # (候補の番号, frame, 画素の大きさ, 画像)
    for index, convention in enumerate(mesh_geom.CONVENTIONS):
        row, col = divmod(index, 4)
        centre = ((col - 1.5) * SPACING, RADIUS + 4, (row - 1.5) * SPACING)
        for face, points in enumerate(octahedron(centre)):
            frame = mesh_geom.triangle_frame(points)
            pixels, size = mesh_geom.triangle_pixels(frame, TEXEL)
            plates.append((index, convention, frame, size, triangle_image(pixels, size, FACE_COLOURS[face])))
    images = [p[4] for p in plates] + [solid(PURPLE), solid(CYAN)]

    def build(places, _size):
        cubes = [mesh_geom.plate_cube(frame, TEXEL, size, places[n], convention)
                 for n, (_i, convention, frame, size, _img) in enumerate(plates)]
        purple_place, cyan_place = places[-2], places[-1]
        for index in range(len(mesh_geom.CONVENTIONS)):
            row, col = divmod(index, 4)
            base = ((col - 1.5) * SPACING + RADIUS + 2, 0.0, (row - 1.5) * SPACING - RADIUS - 6)
            cubes += pillars(base, index // 4 + 1, index % 4 + 1, purple_place, cyan_place)
        return [{"name": "f0", "pivot": [0, 0, 0], "cubes": cubes}]

    span = SPACING * 4 / 16
    return _figure(images, build, (span, span, (2 * RADIUS + 8) / 16))


def _square_uvs(place: planes.Placement, v_down: bool, sheet_height: int) -> list[list[float]]:
    """正方形の 4 隅 (左下・右下・右上・左上) の UV (シートの画素)。"""
    corners = [(0, F_PIXELS), (F_PIXELS, F_PIXELS), (F_PIXELS, 0), (0, 0)]
    out = []
    for x, y in corners:
        v = place.y + y
        out.append([place.x + x, v if v_down else sheet_height - v])
    return out


def poly_figure(number: int, quads: bool = True) -> dict:
    """POLY_VARIANTS[number] の poly_mesh の F (ボーン POLY_BONE。pivot は POLY_PIVOT) と、右隣の板の F (ボーン f0)。
    quads なら三角形を 3 つ目の頂点を繰り返した 4 頂点で書く。"""
    space, v_dir = POLY_VARIANTS[number]
    images = [f_image(), solid(PURPLE), solid(CYAN)]

    def build(places, size):
        f_place = places[0]
        x0 = -SQUARE - 2
        corners = np.array([[x0, 0, 0], [x0 + SQUARE, 0, 0], [x0 + SQUARE, SQUARE, 0], [x0, SQUARE, 0]], np.float64)
        positions = corners - np.asarray(POLY_PIVOT) if space == "bone" else corners
        uvs = _square_uvs(f_place, v_dir == "down", size[1])
        mesh = {"normalized_uvs": False,
                "positions": [[planes._num(v) for v in p] for p in positions],
                "normals": [[0, 0, -1]] * 4,
                "uvs": [[planes._num(v) for v in uv] for uv in uvs],
                "polys": [[[0, 0, 0], [1, 1, 1], [2, 2, 2]], [[0, 0, 0], [2, 2, 2], [3, 3, 3]]]}
        if quads:
            mesh["polys"] = [poly + [poly[-1]] for poly in mesh["polys"]]
        reference = {"origin": [2, 0, 0], "size": [SQUARE, SQUARE, 0],
                     "uv": {"north": {"uv": [f_place.x, f_place.y], "uv_size": [F_PIXELS, F_PIXELS]}}}
        cubes = [reference] + pillars((SQUARE + 6, 0.0, -4.0), 1, number + 1, places[1], places[2])
        return [{"name": "f0", "pivot": [0, 0, 0], "cubes": cubes},
                {"name": POLY_BONE, "parent": "f0", "pivot": list(POLY_PIVOT), "poly_mesh": mesh}]

    return _figure(images, build, (3.0, 1.0, 1.5))


def sphere_figure(rings: int = 12, segments: int = 24) -> dict:
    """法線つきの球 (poly_mesh。白)。"""
    images = [solid(WHITE)]

    def build(places, _size):
        place = places[0]
        radius = 12.0
        centre = np.array([0.0, radius + 2, 0.0])
        positions, normals, uvs, polys = [], [], [], []
        for i in range(rings + 1):
            theta = math.pi * i / rings
            for j in range(segments):
                phi = 2 * math.pi * j / segments
                n = np.array([math.sin(theta) * math.cos(phi), math.cos(theta), math.sin(theta) * math.sin(phi)])
                positions.append([planes._num(v) for v in centre + radius * n])
                normals.append([planes._num(v) for v in n])
                uvs.append([place.x + 2, place.y + 2])
        for i in range(rings):
            for j in range(segments):
                a, b = i * segments + j, i * segments + (j + 1) % segments
                c, d = a + segments, b + segments
                polys.append([[a, a, a], [c, c, c], [d, d, d], [b, b, b]])
        mesh = {"normalized_uvs": False, "positions": positions, "normals": normals, "uvs": uvs, "polys": polys}
        return [{"name": "f0", "pivot": [0, 0, 0], "poly_mesh": mesh}]

    figure = _figure(images, build, (2.0, 2.0, 2.0))
    figure["quads"] = 1
    return figure


def _entry(video_id: str, title: str, figure: dict, **extra) -> dict:
    return {"id": video_id, "title": title, "figure": figure, "figure_fps": 1, "figure_loop": True, "case": None,
            "wall_video": None, "audio": None, **extra}


def show_every_bone(files: dict, video_id: str) -> None:
    """video_id の人物の render controller を、全部のボーンをいつも見せる形にする (f0 だけでなく POLY_BONE も)。"""
    name = next(n for n in files if n.endswith(f"screen_{video_id}_a.render_controllers.json"))
    data = json.loads(files[name])
    for controller in data["render_controllers"].values():
        visibility = controller.get("part_visibility", [])
        shown = [rule["f0"] for rule in visibility if "f0" in rule]
        if shown:
            controller["part_visibility"] = [{"*": shown[0].replace("v.fig == 0 && ", "")}]
    files[name] = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


def main(argv=None) -> int:
    use_utf8_for_pipes()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("output", help="出力の .mcaddon")
    parser.add_argument("--pack-name", default="BVP mesh test", help="パック名 (作り直して別のパックとして読み込むとき)")
    args = parser.parse_args(argv)
    output = Path(args.output)
    entries = [_entry("rot_test", "cube rotation (16 candidates)", rotation_figure())]
    entries += [_entry(f"poly_{n}", f"poly_mesh {space} / v {v}", poly_figure(n))
                for n, (space, v) in enumerate(POLY_VARIANTS)]
    entries.append(_entry("poly_tri", "poly_mesh with 3-corner polys", poly_figure(0, quads=False)))
    entries.append(_entry("poly_light", "poly_mesh normals (world light)", sphere_figure(), lighting="world"))
    files, _report = convert_image_mode.build_glass_files(entries, namespace="bvpimg", pack_name=args.pack_name,
                                                          log=lambda *_a, **_k: None)
    for video_id in [f"poly_{n}" for n in range(len(POLY_VARIANTS))] + ["poly_tri"]:
        show_every_bone(files, video_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_file_atomic(output, convert_image_mode.zip_bytes(files))
    print(f"出力: {output}")
    print("rot_test の番号 = (紫の柱の段 - 1) * 4 + (水色の柱の段 - 1):")
    for index, convention in enumerate(mesh_geom.CONVENTIONS):
        mark = "  (今の既定)" if convention == mesh_geom.DEFAULT_CONVENTION else ""
        print(f"  {index:2d}: order {convention.order}, signs {convention.signs}{mark}")
    print("poly_<番号> (水色の柱の段 - 1 = 番号):")
    for index, (space, v) in enumerate(POLY_VARIANTS):
        print(f"  {index}: positions {space}, v {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
