"""映像ブロック (投影台・プロジェクター・モニター) の形と絵。

形は 3D Builds「映像ブロック3種」の設計と同じ数値で、箱の一覧として 1 か所に書く。そこからゲームの形
(RP/models/blocks/*.geo.json) と、面ごとに場所を割り当てた 1 枚の絵を作る。設計:
docs/superpowers/specs/2026-12-23-screen-blocks-3d-design.md

単位は 1/16 ブロック。x は幅 (真ん中が 0)、y は高さ (床が 0)、z は奥行きで、手前 (人の側・レンズの向く側) が -z。
標準ライブラリだけで動く (ブラウザ版の Pyodide でも使う)。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

# 1/16 ブロックあたりの絵の細かさ (画素)
DETAIL = 2
BEAM_DETAIL = 4
# 正八角形の 1 辺の半分 ÷ 内接円の半径
OCTAGON = math.tan(math.radians(22.5))

# 金属は面の端を明るく・暗くする。光る所は、影と向きの暗さを付けない (pack_builder.py の "glow")
METALS = {"dark": (40, 43, 53), "body": (68, 75, 91), "steel": (134, 145, 163), "frame": (29, 31, 39), "glass": (7, 9, 14)}
LIGHTS = {"cyan": (72, 230, 255), "violet": (172, 112, 255), "amber": (255, 178, 66), "lens": (216, 251, 255), "beam": (120, 236, 255)}
PLAIN = {"glass", *LIGHTS}

# モニターの画面 (16:9)。枠を入れて、ゲームで許される一番大きい幅 (30) になる。front は絵を出す面 (ガラスの少し手前)。
# image_mode/image_screens.js の MONITOR と同じ値
MONITOR_SCREEN = {"width": 28.8, "height": 16.2, "bottom": 7.6, "front": 0.8}


@dataclass(frozen=True)
class Box:
    material: str
    low: tuple
    high: tuple
    # (軸, 角度 (右ねじの向き), 回す中心)
    turn: tuple | None = None
    # 重なる箱どうしの面がちらつかないよう、この軸を向いた面は模様を付けない (八角形)
    flat: str | None = None


@dataclass(frozen=True)
class BlockModel:
    boxes: tuple
    render_method: str
    map_color: str
    light: int
    # 当たり判定と、選ぶ枠の (原点, 大きさ)
    collision: tuple
    selection: tuple
    # 手前 (-z) を向ける方: "viewer" = 置いた人、"away" = 置いた人が見ていた方
    front: str


def _box(material, x0, y0, z0, x1, y1, z1, turn=None, flat=None):
    low = (min(x0, x1), min(y0, y1), min(z0, z1))
    return Box(material, low, (max(x0, x1), max(y0, y1), max(z0, z1)), turn, flat)


def _both(material, x0, y0, z0, x1, y1, z1, turn=None):
    """左右に 1 つずつ。"""
    other = turn and (turn[0], turn[1] if turn[0] == "x" else -turn[1], (-turn[2][0], *turn[2][1:]))
    return [_box(material, x0, y0, z0, x1, y1, z1, turn), _box(material, -x1, y0, z0, -x0, y1, z1, other)]


def _slab(material, r, cut, y0, y1):
    """上から見て角を落とした板 (重ならない 3 つの箱)。"""
    inner = r - cut
    return [_box(material, -inner, y0, -r, inner, y1, r), _box(material, -r, y0, -inner, -inner, y1, inner),
            _box(material, inner, y0, -inner, r, y1, inner)]


def _around(material, axis, near, far, start, end, center, steps):
    """軸のまわりに 45 度ずつ回した箱。near = -far なら柱 (4 つ)、そうでなければ輪 (8 つ)。"""
    half = far * OCTAGON
    x, y, z = center
    low, high = {"z": ((x + near, y - half, start), (x + far, y + half, end)),
                 "y": ((x + near, start, z - half), (x + far, end, z + half)),
                 "x": ((start, y + near, z - half), (end, y + far, z + half))}[axis]
    return [_box(material, *low, *high, turn=(axis, 45 * k, center) if k else None, flat=axis) for k in range(steps)]


def _drum(material, axis, r, start, end, center=(0, 0, 0)):
    return _around(material, axis, -r, r, start, end, center, 4)


def _ring(material, axis, inner, outer, start, end, center=(0, 0, 0)):
    return _around(material, axis, inner, outer, start, end, center, 8)


def _pad():
    """画面を立てる投影台。四隅の爪が光る輪を支え、光が真上の画面へ伸びる。"""
    p = []
    p += _slab("dark", 8, 2.5, 0, 1.5)
    p += _slab("cyan", 7, 2.25, 1.5, 2.25)
    p += _slab("body", 7.5, 2.75, 2.25, 6)
    p += _slab("steel", 6, 2, 6, 6.75)
    p += _ring("cyan", "y", 4.1, 4.8, 6.75, 7.1)
    p += _drum("dark", "y", 3.5, 6.75, 8)
    p += _drum("lens", "y", 2.6, 8, 8.6)
    for k in range(4):
        turn = ("y", 45 + 90 * k, (0, 0, 0))
        p.append(_box("steel", 6.4, 0.75, -1.5, 9.7, 5.5, 1.5, turn))
        p.append(_box("body", 7.4, 5.5, -1.1, 9.3, 9.8, 1.1, turn))
        p.append(_box("steel", 6.2, 9.8, -1.1, 9.3, 12, 1.1, turn))
        p.append(_box("cyan", 9.3, 6.2, -0.35, 9.5, 9.2, 0.35, turn))
    p += _ring("steel", "y", 5.5, 6.3, 10.2, 11.8)
    p += _ring("cyan", "y", 5.1, 5.5, 10.6, 11.4)
    # 手前の操作盤 (少し寝かせる)
    tilt = ("x", 18, (0, 3.2, -7.5))
    p.append(_box("steel", -3.4, 2.4, -8.1, 3.4, 5.6, -7.2, tilt))
    p.append(_box("glass", -2.8, 3.4, -8.3, 0.8, 5.1, -8.1, tilt))
    p.append(_box("cyan", -2.4, 3.8, -8.4, 0.2, 4.1, -8.3, tilt))
    p.append(_box("cyan", -2.4, 4.4, -8.4, -0.8, 4.7, -8.3, tilt))
    for i, material in enumerate(("lens", "violet", "amber")):
        p.append(_box(material, 1.3, 3.0 + i * 0.8, -8.4, 2.7, 3.45 + i * 0.8, -8.1, tilt))
    # 横と後ろの放熱の溝
    for i in range(3):
        p += _both("dark", 7.5, 2.9 + i, -3, 7.75, 3.4 + i, 3)
        p.append(_box("dark", -3, 2.9 + i, 7.5, 3, 3.4 + i, 7.75))
    # レンズから上の画面へ伸びる光 (透ける所のある絵の板。正面と横)
    p.append(_box("beam", -8, 9, 0, 8, 16, 0))
    p.append(_box("beam", 0, 9, -3, 0, 16, 3))
    return p


def _projector():
    """壁に映すプロジェクター。首の付いた台に本体が載り、レンズが映す方を向く。"""
    p, cy = [], 9.3
    p += _slab("dark", 6.75, 2, 0, 1.25)
    p += _slab("cyan", 5.75, 1.75, 1.25, 1.75)
    p += _slab("steel", 6.1, 1.75, 1.75, 2.75)
    p.append(_box("body", -7.6, 2.75, -2.25, 7.6, 4, 2.25))
    p += _both("body", 6.5, 4, -2, 7.6, 8, 2)
    p += _both("body", 6.5, 8, -1.5, 7.6, 11.2, 1.5)
    p += _drum("steel", "x", 1.1, 7.6, 8, (0, cy, 0)) + _drum("steel", "x", 1.1, -8, -7.6, (0, cy, 0))
    # 本体 (角を落とした箱) と、レンズの面
    w, h, cut = 6, 4.2, 1.4
    p.append(_box("body", cut - w, cy - h, -3.5, w - cut, cy + h, 7))
    p += _both("body", w - cut, cy - h + cut, -3.5, w, cy + h - cut, 7)
    p.append(_box("steel", -5.2, cy - 3.4, -4.3, 5.2, cy + 3.4, -3.5))
    p += _both("cyan", 6, cy - 1.85, 2.4, 6.15, cy - 1.35, 6.4)
    p += _both("cyan", 4.3, cy - 2.6, -4.5, 4.7, cy + 2.6, -4.3)
    # レンズの筒
    lens = (0, cy, 0)
    p += _drum("dark", "z", 3.7, -5.3, -4.3, lens)
    p += _drum("body", "z", 3.05, -6.9, -5.3, lens)
    p += _ring("steel", "z", 2.45, 3.5, -8, -6.9, lens)
    p += _ring("cyan", "z", 1.95, 2.45, -7.7, -6.9, lens)
    p += _drum("lens", "z", 1.95, -7.3, -6.9, lens)
    # 上の放熱の板と表示、後ろの排気口
    top = cy + h
    for i in range(5):
        p.append(_box("dark", -3.6, top, 1 + i * 1.15, 3.6, top + 0.6, 1.6 + i * 1.15))
    p.append(_box("glass", -2.6, top, -2.8, 2.6, top + 0.25, -0.4))
    p.append(_box("cyan", -2.1, top + 0.25, -2.2, 0.6, top + 0.35, -1.8))
    p.append(_box("violet", 1.1, top + 0.25, -2.2, 2.1, top + 0.35, -1.8))
    p.append(_box("dark", -4.2, cy - 2.8, 7, 4.2, cy + 2.8, 7.4))
    for i in range(4):
        p.append(_box("steel", -3.8, cy - 2.3 + i * 1.3, 7.4, 3.8, cy - 1.7 + i * 1.3, 7.8))
    return p


def _monitor():
    """ゲーミングモニター。細い枠、背面の光る輪、手前へ開く 2 本の脚。"""
    p, base = [], 4.6
    x1, y0 = MONITOR_SCREEN["width"] / 2, MONITOR_SCREEN["bottom"]
    y1 = y0 + MONITOR_SCREEN["height"]
    cy, edge = (y0 + y1) / 2, 0.6
    p.append(_box("frame", -x1 - edge, y0 - 1.1, -1, x1 + edge, y0, 0))
    p.append(_box("frame", -x1 - edge, y1, -1, x1 + edge, y1 + edge, 0))
    p += _both("frame", x1, y0, -1, x1 + edge, y1, 0)
    p.append(_box("glass", -x1, y0, -0.5, x1, y1, 0))
    # 下の真ん中の張り出しと、下を照らす光、電源のランプ
    p.append(_box("body", -4.5, y0 - 1.7, -1.3, 4.5, y0 - 0.5, 0))
    p.append(_box("violet", -3.8, y0 - 1.95, -1.0, 3.8, y0 - 1.7, -0.3))
    p.append(_box("lens", 12.7, y0 - 0.7, -1.1, 13.7, y0 - 0.35, -1))
    p.append(_box("cyan", -13.7, y0 - 0.7, -1.1, -11.2, y0 - 0.35, -1))
    # 背面: 外ほど薄い 3 段
    p.append(_box("dark", -x1, y0 - 0.6, 0, x1, y1 + 0.1, 0.7))
    p.append(_box("body", -11.6, y0 + 1, 0.7, 11.6, y1 - 1.4, 1.6))
    p.append(_box("dark", -7, y0 + 2.2, 1.6, 7, y1 - 2.4, 2.5))
    # 光る輪と、四隅へ伸びる線、放熱の溝
    p += _ring("violet", "z", 4.0, 4.7, 2.5, 3.0, (0, cy, 0))
    p += _ring("steel", "z", 3.0, 4.0, 2.5, 2.8, (0, cy, 0))
    for s in (1, -1):
        y = cy + s * 3.4
        p += _both("violet", 7.4, y - 0.3, 1.6, 11.6, y + 0.3, 1.9, ("z", s * 32, (7.4, y, 0)))
    for i in range(3):
        p += _both("dark", 8.0, cy - 1.45 + i * 1.2, 1.6, 10.9, cy - 0.95 + i * 1.2, 1.8)
    # 首・土台・脚
    p += _drum("steel", "z", 2.2, 2.5, 4.0, (0, cy, 0))
    p.append(_box("steel", -1.4, 1.2, 3.8, 1.4, cy + 1.6, 5.4))
    p.append(_box("cyan", -0.3, 3, 5.4, 0.3, 14, 5.55))
    p += _drum("steel", "y", 2.9, 0, 1.2, (0, 0, base))
    p += _both("steel", -0.9, 0, base - 13.8, 0.9, 0.9, base, ("y", -38, (0, 0, base)))
    p += _both("cyan", -0.3, 0.9, base - 13.2, 0.3, 1.02, base - 4.5, ("y", -38, (0, 0, base)))
    p.append(_box("steel", -0.9, 0, base, 0.9, 0.9, 8))
    return p


KINDS = {
    "video_screen": BlockModel(tuple(_pad()), "alpha_test", "#2a3140", 7, ((-8, 0, -8), (16, 12, 16)), ((-8, 0, -8), (16, 12, 16)), "viewer"),
    "projector": BlockModel(tuple(_projector()), "opaque", "#444b5b", 4, ((-8, 0, -8), (16, 14, 16)), ((-8, 0, -8), (16, 14, 16)), "away"),
    "monitor": BlockModel(tuple(_monitor()), "opaque", "#1d1f27", 4, ((-8, 0, -4), (16, 16, 8)), ((-8, 0, -8), (16, 16, 16)), "viewer"),
}

# 面 → (向いている軸, 絵の横になる軸, 絵の縦になる軸)
_FACES = {"north": ("z", 0, 1), "south": ("z", 0, 1), "east": ("x", 2, 1), "west": ("x", 2, 1), "up": ("y", 0, 2), "down": ("y", 0, 2)}


def _faces(box: Box):
    """箱の、絵の要る面 [(面の名前, 絵の種類)]。絵の種類が同じ面は、同じ絵を使う。"""
    size = [round(h - l, 4) for l, h in zip(box.low, box.high)]
    if 0 in size:
        # 厚みの無い板 (光)。両側から見えるので、面は 1 つでよい
        across, face = (size[0], "north") if size[2] == 0 else (size[2], "east")
        return [(face, (box.material, round(across * BEAM_DETAIL), round(size[1] * BEAM_DETAIL), "beam"))]
    out = []
    for name, (axis, across, up) in _FACES.items():
        if box.material in PLAIN:
            out.append((name, (box.material, 4, 4, "plain")))
        elif box.flat == axis:
            out.append((name, (box.material, 4, 4, "plain")))
        else:
            w, h = (max(1, math.ceil(size[i] * DETAIL - 1e-6)) for i in (across, up))
            out.append((name, (box.material, w, h, "metal")))
    return out


def _shade(color, factor):
    return tuple(max(0, min(255, round(c * factor))) for c in color) + (255,)


def _paint(key):
    """1 つの面の絵 (RGBA の行)。"""
    material, w, h, style = key
    color = METALS.get(material) or LIGHTS[material]
    if style == "beam":
        # 下のレンズの幅から上の画面へ広がる、細い光の筋。間は、下ほど濃い点々
        rows = []
        for y in range(h):
            up = (h - 1 - y) / (h - 1)
            half = 2.4 * BEAM_DETAIL + (w / 2 - 2.4 * BEAM_DETAIL) * up
            line, dots = y % 4 == 3, up < 0.75 and y % 4 == 1
            rows.append([(*color, 255 if abs(x + 0.5 - w / 2) <= half and (line or dots and x % (2 if up < 0.35 else 4) == 0) else 0)
                         for x in range(w)])
        return rows
    if style == "plain":
        return [[(*color, 255)] * w for _ in range(h)]
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            # 上ほど少し明るい金属に、細かいむら
            factor = 1.06 - 0.12 * (y / max(1, h - 1)) + (((x * 7 + y * 13 + w * 5 + h * 3) * 2654435761 >> 7) % 5 - 2) * 0.012
            if h >= 4 and w >= 4:
                if y == 0 or x == 0:
                    factor *= 1.35
                elif y == h - 1 or x == w - 1:
                    factor *= 0.68
            elif h >= 3 and y == 0:
                factor *= 1.25
            row.append(_shade(color, factor))
        rows.append(row)
    if w >= 14 and h >= 10:
        # 大きい面の四隅に、ねじ
        for x in (3, w - 4):
            for y in (3, h - 4):
                rows[y][x] = _shade(color, 0.5)
                rows[y - 1][x] = _shade(color, 1.3)
    return rows


@lru_cache(maxsize=None)
def _atlas(kind):
    """(幅, 高さ, 絵の種類 → 左上)。まわりに 1 画素ずつ余白を取り、棚に並べて詰める。"""
    keys = sorted({key for box in KINDS[kind].boxes for _name, key in _faces(box)},
                  key=lambda k: (k[0] in LIGHTS, -k[2], -k[1], k[0], k[3]))
    for width, height in ((64, 64), (128, 64), (128, 128), (256, 128), (256, 256)):
        places, x, y, shelf = {}, 0, 0, 0
        for key in keys:
            w, h = key[1] + 2, key[2] + 2
            if x + w > width:
                x, y, shelf = 0, y + shelf, 0
            if x + w > width or y + h > height:
                break
            places[key] = (x + 1, y + 1)
            x, shelf = x + w, max(shelf, h)
        else:
            return width, height, places
    raise ValueError(f"絵に入りません: {kind}")


@lru_cache(maxsize=None)
def texture(kind: str) -> tuple:
    """(幅, 高さ, RGBA の行の一覧)。"""
    width, height, places = _atlas(kind)
    empty = (*METALS["dark"], 255)
    rows = [[empty] * width for _ in range(height)]
    for key, (left, top) in places.items():
        picture = _paint(key)
        w, h = key[1], key[2]
        # 余白は端の色で埋める (遠くで縮めた絵に、隣の色がにじまないように)
        for y in range(-1, h + 1):
            for x in range(-1, w + 1):
                rows[top + y][left + x] = picture[min(max(y, 0), h - 1)][min(max(x, 0), w - 1)]
    return width, height, rows


def _number(value):
    value = round(value, 4)
    return int(value) if value == int(value) else value


def _view(rotation, scale, translation=(0, 0, 0)) -> dict:
    return {"rotation": list(rotation), "translation": list(translation), "scale": [scale] * 3}


def item_views(kind: str) -> dict:
    """持ち物の絵と手に持ったときの向き・大きさ (geometry の item_display_transforms)。書かない場面はゲームの既定。

    既定はブロックの奥の面 (置いた人と反対の側) を見せるので、置いた人に前を向けるブロックは前を見せる。角度は実機で合わせた
    (Minecraft 1.26.71)。プロジェクターは、既定でレンズが見える。
    """
    if KINDS[kind].front != "viewer":
        return {}
    wide = kind == "monitor"  # 1 ブロックより大きい
    return {
        "gui": _view((15, 210, 0), 0.52, (0, -2, 0)) if wide else _view((30, 210, 0), 0.625),
        "firstperson_righthand": _view((0, 145, 0), 0.2 if wide else 0.35),
    }


def geometry(kind: str, identifier: str) -> dict:
    """リソースパックの geometry (RP/models/blocks/*.geo.json)。"""
    width, height, places = _atlas(kind)
    views = item_views(kind)
    cubes = []
    for box in KINDS[kind].boxes:
        cube = {"origin": [_number(v) for v in box.low], "size": [_number(h - l) for l, h in zip(box.low, box.high)]}
        if box.turn:
            axis, angle, pivot = box.turn
            # Bedrock の rotation は、x と z のまわりが右ねじと逆 (Blockbench の書き出しと同じ)
            cube["pivot"] = [_number(v) for v in pivot]
            cube["rotation"] = [_number(-angle if axis == "x" else 0), _number(angle if axis == "y" else 0), _number(-angle if axis == "z" else 0)]
        uv = {}
        for name, key in _faces(box):
            left, top = places[key]
            uv[name] = {"uv": [left, top], "uv_size": [key[1], key[2]]}
            if box.material in LIGHTS:
                uv[name]["material_instance"] = "glow"
        cube["uv"] = uv
        cubes.append(cube)
    return {
        "format_version": "1.21.0",
        "minecraft:geometry": [{
            "description": {"identifier": identifier, "texture_width": width, "texture_height": height,
                            "visible_bounds_width": 3, "visible_bounds_height": 3, "visible_bounds_offset": [0, 0.75, 0]},
            "bones": [{"name": "body", "pivot": [0, 0, 0], "cubes": cubes}],
            **({"item_display_transforms": views} if views else {}),
        }],
    }
