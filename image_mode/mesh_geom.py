"""三角形 1 つを、面 1 つ (north) だけに UV を貼った厚さ 0 の回した cube (板) にする計算。

docs/superpowers/specs/2026-12-05-mmd-mesh-figure-design.md の 3 章。座標は geometry の単位 (1/16 ブロック)。

- triangle_frame: 三角形の平面の向き。一番長い辺を u (横) にし、残りの頂点 (頂) は v (縦) の正の側。
  一番長い辺の向かいの角が一番大きいので、ほかの 2 つの角は 90 度未満で、頂の u の座標は 0〜長さに入る
- triangle_pixels: 板の画像の中の三角形 (x 右、y 下の画素)。長い辺が一番下の行、頂が上
- plate_cube: 板の cube (origin = 長い辺の始まり、pivot も同じ点、rotation = 平面の向き)
- plate_corners: cube の north の面の 4 隅 (テストと確かめ用)

cube の rotation の値の向き (軸の順と符号) は文書に書いてないので、候補 (CONVENTIONS) を並べた試験用のアドオン
(scripts/make_mesh_test_pack.py) を実機で見て決めた (DEFAULT_CONVENTION)。
north の面の UV は u が +x、v が −y (planes.FaceMapping の north_u。実機で確かめ済み)。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from image_mode import planes

# 面積 0 とみなす、高さ ÷ 長さ の下限
FLAT_RATIO = 1e-6


@dataclass(frozen=True)
class RotationConvention:
    """cube の rotation の値 (度) → 回転行列 の決まり。order "xyz" は x を先に回す (行列は Rz·Ry·Rx)、
    "zyx" は z を先に回す (Rx·Ry·Rz)。signs は各軸の角度に掛ける符号。"""
    order: str
    signs: tuple[int, int, int]


CONVENTIONS = [RotationConvention(order, (sx, sy, sz)) for order in ("xyz", "zyx")
               for sx in (1, -1) for sy in (1, -1) for sz in (1, -1)]
# 実機で確かめた決まり (2026-12-05。CONVENTIONS の 5 番): x を先に回し、x と z の角度の符号が逆。
# 試験用のアドオンの八面体が閉じて色も合った候補と、閉じない八面体の形の計算の比べから決めた
# (docs/research/mmd_mesh_runtime_2026-12.md)
DEFAULT_CONVENTION = RotationConvention("xyz", (-1, 1, -1))


def _rx(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], np.float64)


def _ry(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], np.float64)


def _rz(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], np.float64)


def rotation_matrix(values_deg, convention: RotationConvention = DEFAULT_CONVENTION) -> np.ndarray:
    """rotation の値 (x, y, z 度) → geometry の軸の回転行列 (3, 3)。"""
    a = np.radians(np.asarray(values_deg, np.float64) * np.asarray(convention.signs, np.float64))
    if convention.order == "xyz":
        return _rz(a[2]) @ _ry(a[1]) @ _rx(a[0])
    return _rx(a[0]) @ _ry(a[1]) @ _rz(a[2])


def rotation_values(matrix: np.ndarray, convention: RotationConvention = DEFAULT_CONVENTION) -> np.ndarray:
    """回転行列 (3, 3) → rotation の値 (x, y, z 度)。真ん中の軸が ±90 度 (ジンバルロック) なら x を 0 にする
    ("zyx" では z を 0)。"""
    m = np.asarray(matrix, np.float64)
    if convention.order == "xyz":     # m = Rz Ry Rx
        y = math.asin(max(-1.0, min(1.0, -m[2, 0])))
        if math.cos(y) > 1e-9:
            x = math.atan2(m[2, 1], m[2, 2])
            z = math.atan2(m[1, 0], m[0, 0])
        else:
            x = 0.0
            z = math.atan2(-m[0, 1], m[1, 1])
    else:                             # m = Rx Ry Rz
        y = math.asin(max(-1.0, min(1.0, m[0, 2])))
        if math.cos(y) > 1e-9:
            x = math.atan2(-m[1, 2], m[2, 2])
            z = math.atan2(-m[0, 1], m[0, 0])
        else:
            z = 0.0
            x = math.atan2(m[2, 1], m[1, 1])
    return np.degrees([x, y, z]) / np.asarray(convention.signs, np.float64)


@dataclass(frozen=True)
class TriangleFrame:
    """三角形の平面。origin は一番長い辺の始まり、axes の列は u (長い辺の向き)・v (頂の側)・n (u × v)。
    length は長い辺の長さ、apex は頂の u の座標、height は頂の v の座標。order は元の 3 点の番号
    (長い辺の始まり, 終わり, 頂)。"""
    origin: np.ndarray
    axes: np.ndarray
    length: float
    height: float
    apex: float
    order: tuple[int, int, int]


_ORDERS = ((0, 1, 2), (1, 2, 0), (2, 0, 1))


def triangle_frame(points: np.ndarray) -> TriangleFrame | None:
    """三角形 (3, 3) の平面。面積 0 (一直線・同じ点) なら None。"""
    p = np.asarray(points, np.float64)
    lengths = [float(np.linalg.norm(p[j] - p[i])) for i, j, _k in _ORDERS]
    edge = int(np.argmax(lengths))
    i, j, k = _ORDERS[edge]
    length = lengths[edge]
    if not math.isfinite(length) or length <= 0:
        return None
    u = (p[j] - p[i]) / length
    w = p[k] - p[i]
    apex = float(w @ u)
    side = w - apex * u
    height = float(np.linalg.norm(side))
    if height <= FLAT_RATIO * length:
        return None
    v = side / height
    n = np.cross(u, v)
    return TriangleFrame(p[i].copy(), np.column_stack([u, v, n]), length, height, apex, (i, j, k))


def triangle_pixels(frame: TriangleFrame, texel: float) -> tuple[np.ndarray, tuple[int, int]]:
    """板の画像の中の三角形の 3 点 (長い辺の始まり, 終わり, 頂。x 右、y 下の画素の座標) と、画像の大きさ
    (幅, 高さ)。texel は geometry の 1 単位あたりの画素。大きさはどちらも最低 1。"""
    width = max(1, math.ceil(frame.length * texel - 1e-9))
    height = max(1, math.ceil(frame.height * texel - 1e-9))
    pixels = np.array([[0.0, height], [frame.length * texel, height],
                       [frame.apex * texel, height - frame.height * texel]], np.float64)
    return pixels, (width, height)


def plate_cube(frame: TriangleFrame, texel: float, size_px: tuple[int, int], place: planes.Placement,
               convention: RotationConvention = DEFAULT_CONVENTION) -> dict:
    """三角形の板の cube。大きさは画像の大きさ ÷ texel (三角形は左下に入り、右と上は透明)。"""
    width, height = size_px
    origin = [planes._num(v) for v in frame.origin]
    return {
        "origin": origin,
        "size": [planes._num(width / texel), planes._num(height / texel), 0],
        "pivot": list(origin),
        "rotation": [planes._num(v) for v in rotation_values(frame.axes, convention)],
        "uv": {"north": {"uv": [place.x, place.y], "uv_size": [int(width), int(height)]}},
    }


def plate_corners(cube: dict, convention: RotationConvention = DEFAULT_CONVENTION) -> np.ndarray:
    """cube の north の面の 4 隅 (左下・右下・右上・左上。geometry の座標)。"""
    origin = np.asarray(cube["origin"], np.float64)
    size = np.asarray(cube["size"], np.float64)
    pivot = np.asarray(cube.get("pivot", origin + size / 2), np.float64)
    rotation = rotation_matrix(cube.get("rotation", [0, 0, 0]), convention)
    local = origin + np.array([[0, 0, 0], [size[0], 0, 0], [size[0], size[1], 0], [0, size[1], 0]], np.float64)
    return pivot + (local - pivot) @ rotation.T
