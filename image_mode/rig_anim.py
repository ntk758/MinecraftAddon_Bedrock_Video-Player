"""骨で動かす人物の踊りを、ゲームのボーンのアニメーションにする (docs/research/glass_case_practical.md の 4.4)。

1. 踊りを 30 Hz で並べ、各時刻で mvcodec.mmd.Poser の姿勢を解く (IK・付与・センターの移動は解いた結果を焼き込む)。
2. geometry に入れたボーン (image_mode/rig.py の Rig.bones) ごとに、親から見た変形を求める。全部ボクセルの座標
   (x 右・y 奥・z 上) で考える。ゲームのボーンは「pivot の周りの回転 R」と「親の座標での移動 d」なので、
   親から見た変形 L (v → R v + t) を R と d = t − pivot + R pivot に分ける。関節でつながったボーンは d = 0 になる。
3. R をオイラー角にする。A20 (Minecraft の実機で決めた) のとおり、rotation の値 (a, b, c) は R = Ry(c) · Rz(−b) · Rx(a)。
   角度が ±180 度で跳ばないよう、前の時刻に一番近い値を選んでつなぐ。
4. ゲームはキーの間をオイラー角の各成分の直線で補間するので、同じ補間で誤差が小さいキーを落とす。誤差は、そのボーンと
   子孫の部品の点が動く距離 (ボクセル) で測る。

移動 (d) があるボーン (センター・全ての親など、根の近く) には、geometry に移動だけを受け持つボーン m<番号> を親として
足す (rig.rig_figure の movers)。回転と移動を同じボーンに入れたときの順番を実機で確かめなくて済む。
移動の値の向き (POSITION_SIGNS) は実機で確かめた (DECISIONS.md の A21。geometry の軸の移動がそのまま position)。
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from image_mode import planes, rig as rigmod
from mvcodec.mmd import MAX_MOTION_SECONDS

ANIMATION_RATE = 30          # 踊りを並べる間隔 (1 秒あたり)。MMD のフレームと同じ
# 人物が 1 枚のシートに入らないときに下げていくボクセルの段 (板の画素は先に 1×1 にする)。64 は --figure-preset の mobile
FALLBACK_VOXELS = (512, 384, 320, 256, 192, 128, 96, 64)
CAMERA_RATE = 20             # カメラの点の間隔 (1 秒あたり。ゲームの tick と同じ。間はスクリプトが直線で補間する)
ROTATION_TOLERANCE = 0.25    # キーを落としてよい、部品の点のずれ (ボクセル)
POSITION_TOLERANCE = 0.1     # 移動のキーを落としてよいずれ (ボクセル)
PIECE_TOLERANCE = 0.3        # 三角形の人物の伸び縮みするまとまりの、回転・移動・倍率それぞれのずれ (ボクセル)
MOVER_THRESHOLD = 0.05       # 踊りの間にこれより動く (ボクセル) ボーンだけ、移動のボーンを足す
# アニメーションの position の値 = geometry の軸での移動 × この符号 (x, y, z)。実機で、x も含めて geometry と同じ向き
# (DECISIONS.md の A21。Bedrock Wiki の「アニメーションでは x が geometry と逆」は、移動には当たらなかった)
POSITION_SIGNS = (1, 1, 1)
# ボクセルの軸 ↔ MMD の軸 (x, y 上, z 奥) → (x, y 奥, z 上)
_SWAP = np.array([[1, 0, 0], [0, 0, 1], [0, 1, 0]], np.float64)


# --- 回転とオイラー角 (A20) ---

def rx(angle):
    c, s = np.cos(angle), np.sin(angle)
    return _stack(np.ones_like(c), 0 * c, 0 * c, 0 * c, c, -s, 0 * c, s, c)


def ry(angle):
    c, s = np.cos(angle), np.sin(angle)
    return _stack(c, 0 * c, s, 0 * c, np.ones_like(c), 0 * c, -s, 0 * c, c)


def rz(angle):
    c, s = np.cos(angle), np.sin(angle)
    return _stack(c, -s, 0 * c, s, c, 0 * c, 0 * c, 0 * c, np.ones_like(c))


def _stack(*values):
    arrays = np.broadcast_arrays(*[np.asarray(v, np.float64) for v in values])
    return np.stack(arrays, axis=-1).reshape(arrays[0].shape + (3, 3))


def game_rotation(values_deg) -> np.ndarray:
    """アニメーションの rotation の値 (a, b, c) 度 (..., 3) → ボクセルの軸の回転行列 (..., 3, 3)。A20 の式。"""
    v = np.radians(np.asarray(values_deg, np.float64))
    return ry(v[..., 2]) @ rz(-v[..., 1]) @ rx(v[..., 0])


def euler_from_matrix(matrices: np.ndarray) -> np.ndarray:
    """回転行列 (..., 3, 3) → (a, β, c) ラジアン (R = Ry(c) · Rz(β) · Rx(a)。rotation の値は (a, −β, c))。
    β が ±90 度 (ジンバルロック) のときは a = 0 にする。"""
    m = np.asarray(matrices, np.float64)
    beta = np.arcsin(np.clip(m[..., 1, 0], -1.0, 1.0))
    a = np.arctan2(-m[..., 1, 2], m[..., 1, 1])
    c = np.arctan2(-m[..., 2, 0], m[..., 0, 0])
    lock = np.cos(beta) < 1e-6
    if np.any(lock):
        a = np.where(lock, 0.0, a)
        c = np.where(lock, np.arctan2(m[..., 0, 2], m[..., 2, 2]), c)
    return np.stack([a, beta, c], axis=-1)


def _nearest_turn(value: np.ndarray, previous: np.ndarray) -> np.ndarray:
    """value に 2π の倍数を足して、previous に一番近くする。"""
    return value + 2 * np.pi * np.round((previous - value) / (2 * np.pi))


def continuous_euler(matrices: np.ndarray) -> np.ndarray:
    """時刻の順の回転行列 (F, K, 3, 3) → つながったオイラー角 (F, K, 3) ラジアン。

    同じ回転は (a, β, c) と (a + π, π − β, c + π) の 2 通りに書け、どの成分も 2π ずらせる。前の時刻に一番近いものを選ぶ
    (ゲームは成分ごとの直線で補間するので、跳ぶと間のコマで大回りする)。"""
    raw = euler_from_matrix(matrices)
    out = np.empty_like(raw)
    out[0] = raw[0]
    for f in range(1, len(raw)):
        prev = out[f - 1]
        first = _nearest_turn(raw[f], prev)
        other = raw[f] + np.array([np.pi, 0.0, np.pi])
        other[..., 1] = np.pi - raw[f][..., 1]
        second = _nearest_turn(other, prev)
        pick = (np.abs(second - prev).max(axis=-1) < np.abs(first - prev).max(axis=-1))[..., None]
        out[f] = np.where(pick, second, first)
    return out


def to_game_values(euler: np.ndarray) -> np.ndarray:
    """(a, β, c) ラジアン → rotation の値 (a, b, c) 度 (b = −β)。"""
    deg = np.degrees(euler)
    return np.stack([deg[..., 0], -deg[..., 1], deg[..., 2]], axis=-1)


# --- 姿勢 → 親から見た変形 ---

def voxel_transforms(grid: rigmod.RestGrid, skin: np.ndarray) -> np.ndarray:
    """MMD の変形 (B, 4, 4) → ボクセルの座標での変形 (B, 4, 4)。"""
    rot = _SWAP @ skin[:, :3, :3] @ _SWAP.T
    origin = np.asarray(grid.origin, np.float64)
    shift = (skin[:, :3, :3] @ origin) + skin[:, :3, 3] - origin
    out = np.zeros_like(skin, dtype=np.float64)
    out[:, :3, :3] = rot
    out[:, :3, 3] = grid.scale * (shift @ _SWAP.T)
    out[:, 3, 3] = 1.0
    return out


def centre_shift(poser, skin: np.ndarray) -> np.ndarray:
    """その場で踊らせるときに全体から引く、センターの前後左右の移動 (MMD の単位。mmd_to_vox の in_place と同じ)。"""
    if mmd_centre(poser) < 0:
        return np.zeros(3)
    i = mmd_centre(poser)
    moved = skin[i, :3, :3] @ poser.rest[i] + skin[i, :3, 3] - poser.rest[i]
    return np.array([moved[0], 0.0, moved[2]])


def mmd_centre(poser) -> int:
    from mvcodec.mmd import CENTRE_BONE

    return poser.names.index(CENTRE_BONE) if CENTRE_BONE in poser.names else -1


def song_frames(tracks: dict, rate: float = ANIMATION_RATE, seconds: float | None = None) -> np.ndarray:
    """踊りを 1 秒 rate 回で並べた MMD のフレーム番号。seconds があれば、その長さまで (踊りが短ければ最後の姿勢のまま)。
    長さは mvcodec.mmd.MAX_MOTION_SECONDS まで (超えたら ValueError)。"""
    last = max((keys[-1][0] for keys in tracks.values() if keys), default=0)
    length = last / 30 if seconds is None else seconds
    if length > MAX_MOTION_SECONDS:
        limit = MAX_MOTION_SECONDS // 60
        if seconds is None:
            raise ValueError(f"踊りが長すぎます: 最後のキーが {last / 30 / 60:.0f} 分の所にあります (上限 {limit} 分)。"
                             "曲を付けると、曲の長さで作ります")
        raise ValueError(f"曲が長すぎます: {seconds / 60:.0f} 分 (上限 {limit} 分)")
    count = int(math.floor(length * rate + 1e-9)) + 1
    return np.minimum(np.arange(count) * (30 / rate), last if seconds is None else np.inf)


def pose_song(poser, tracks: dict, frames: np.ndarray, progress=None, batched: bool = False, on_frame=None) -> np.ndarray:
    """各フレームの姿勢 (F, B, 4, 4)。メモリを抑えるため float32 (188 秒・224 ボーンで約 80 MB)。
    batched なら mmd_physics.POSE_CHUNK コマずつまとめて計算する (Poser.pose_many。速い。結果は丸めの差だけ違う)。
    on_frame (コマの番号, 姿勢) は、各コマの姿勢を出したすぐ後に呼ぶ。"""
    out = np.empty((len(frames), poser.count, 4, 4), np.float32)
    if batched:
        from mvcodec.mmd_physics import POSE_CHUNK

        frames = np.asarray(frames, np.float64)
        for start in range(0, len(frames), POSE_CHUNK):
            chunk = frames[start:start + POSE_CHUNK]
            out[start:start + len(chunk)] = poser.pose_many(tracks, chunk)
            for number in range(start, start + len(chunk)):
                if on_frame:
                    on_frame(number, out[number])
                if progress:
                    progress(number + 1, len(frames))
        return out
    for number, frame in enumerate(frames):
        out[number] = poser.pose(tracks, float(frame))
        if on_frame:
            on_frame(number, out[number])
        if progress:
            progress(number + 1, len(frames))
    return out


def camera_keys_for(vmd_path=None, face_vmds=(), camera_vmd=None) -> tuple[list, str | None]:
    """カメラのキーと、それを読んだファイル: カメラの VMD があればそれ、無ければダンス・表情の VMD のどれかに入っているもの。"""
    from mvcodec import mmd

    for path in ([camera_vmd] if camera_vmd else [vmd_path, *face_vmds]):
        if path:
            keys = mmd.read_vmd_camera(path)
            if keys:
                return keys, path
    return [], None


class Motion:
    """geometry のボーンごとの、時刻ごとの回転 (F, K, 3, 3) と移動 d (F, K, 3。ボクセル)、と踊りが通る範囲。

    scales (F, P, 3。MMD の軸) は、最後の P 本のボーン (三角形の人物の伸び縮みするまとまり) の倍率。"""

    def __init__(self, built: rigmod.Rig, skins: np.ndarray, poser, in_place: bool = True, scales=None):
        grid = built.grid
        bones = built.bones
        index = {b: k for k, b in enumerate(bones)}
        parent_index = [index[built.parents[b]] if built.parents[b] >= 0 else -1 for b in bones]
        pivots = grid.to_voxel(built.rest_positions[bones])
        count = len(skins)
        self.rotation = np.empty((count, len(bones), 3, 3))
        self.move = np.empty((count, len(bones), 3))
        self.scale = None if scales is None else np.asarray(scales, np.float64)[..., [0, 2, 1]]   # ボクセルの軸の順
        self.scaled = [] if scales is None else bones[len(bones) - self.scale.shape[1]:]
        hull_bones, hull_points = _part_hulls(built)
        first = len(bones) - len(self.scaled)
        stretched = np.flatnonzero(hull_bones >= first)
        hull_pivots = pivots[hull_bones[stretched]][:, None]
        lo = np.full(3, np.inf)
        hi = np.full(3, -np.inf)
        for f in range(count):
            skin = skins[f].astype(np.float64)
            if in_place:
                skin = skin.copy()
                skin[:, :3, 3] -= centre_shift(poser, skin)
            world = voxel_transforms(grid, skin[bones])
            parent = np.where(np.array(parent_index)[:, None, None] >= 0,
                              world[np.maximum(parent_index, 0)], np.eye(4)[None])
            local = np.linalg.inv(parent) @ world
            r = local[:, :3, :3]
            t = local[:, :3, 3]
            self.rotation[f] = r
            self.move[f] = t - pivots + np.einsum("kij,kj->ki", r, pivots)
            if len(hull_bones):
                chosen = world[hull_bones]
                points = hull_points
                if len(stretched):
                    points = hull_points.copy()
                    times = self.scale[f, hull_bones[stretched] - first][:, None]
                    points[stretched] = hull_pivots + (points[stretched] - hull_pivots) * times
                moved = np.einsum("kij,kcj->kci", chosen[:, :3, :3], points) + chosen[:, None, :3, 3]
                lo = np.minimum(lo, moved.reshape(-1, 3).min(axis=0))
                hi = np.maximum(hi, moved.reshape(-1, 3).max(axis=0))
        self.bones = bones
        self.parent_index = parent_index
        self.pivots = pivots
        self.extent = (lo, hi)
        self.radius = _reach(built, bones, parent_index, pivots)
        # まとまりの点の広がり (P, 3, 3。ボクセル)。変形の差 E での点のずれを ‖E · shape‖ で測る: 点のずれの 2 乗平均に、
        # 一番遠い点と平均の比を掛けたもの
        self.shape = np.zeros((len(self.scaled), 3, 3))
        for k, bone in enumerate(self.scaled):
            points = built.part_points(bone) - pivots[first + k]
            far = np.linalg.norm(points, axis=1)
            _u, size, axes = np.linalg.svd(points / math.sqrt(len(points)), full_matrices=False)
            self.shape[k] = axes.T * size * (far.max() / max(math.sqrt((far ** 2).mean()), 1e-12))

    def movers(self, threshold: float = MOVER_THRESHOLD) -> list[int]:
        """移動のボーンを足すボーン (PMX の番号)。"""
        far = np.abs(self.move).max(axis=(0, 2)) if len(self.move) else np.zeros(len(self.bones))
        return [b for b, d in zip(self.bones, far) if d > threshold]


def _corners(lo, hi) -> np.ndarray:
    return np.array([[(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)],
                    np.float64)


# 部品の外側の点を選ぶ向き (26 方向)。踊りが通る範囲は、この向きで一番外の点 (ボクセルの角) を動かして求める
_DIRECTIONS = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)],
                       np.float64)
_DIRECTIONS /= np.linalg.norm(_DIRECTIONS, axis=1, keepdims=True)


def _part_hulls(built: rigmod.Rig) -> tuple[np.ndarray, np.ndarray]:
    """geometry のボーンの番号 (Rig.bones の順) と、その部品の外側の点 (K, 26, 3。ボクセルの角)。

    部品を囲む箱の角を動かすと、細長い部品が斜めに回ったときに箱の角がはみ出して、範囲が大きく出る。26 の向き
    それぞれで一番外の角を選ぶ (立体の外形の近似。本物より少し小さく出ることがあるので、使う側で余白を足す。
    実物のモデルの 202 コマでは、メッシュの範囲より各向き 0.6〜1.2 ボクセル外側だった)。"""
    bones, points = [], []
    for k, bone in enumerate(built.bones):
        candidates = built.part_points(bone)
        if not len(candidates):
            continue
        picks = np.argmax(candidates @ _DIRECTIONS.T, axis=0)
        bones.append(k)
        points.append(candidates[picks])
    if not bones:
        return np.zeros(0, np.int64), np.zeros((0, 26, 3))
    return np.array(bones, np.int64), np.array(points)


def _part_boxes(built: rigmod.Rig) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """geometry のボーンの番号 (Rig.bones の順) → その部品のボクセルを囲む箱 (ボクセルの座標)。"""
    out = {}
    for k, bone in enumerate(built.bones):
        points = built.part_points(bone, surface_only=False)
        if len(points):
            out[k] = (points.min(axis=0), points.max(axis=0))
    return out


def _reach(built: rigmod.Rig, bones, parent_index, pivots) -> np.ndarray:
    """ボーンごとに、そのボーンが回るとき部品と子孫の部品の点が pivot から離れうる距離の上限 (ボクセル)。
    子孫は自分の関節で回るので、関節までの距離 + 子の上限、で抑える。"""
    radius = np.zeros(len(bones))
    boxes = _part_boxes(built)
    for k, (lo, hi) in boxes.items():
        radius[k] = np.linalg.norm(_corners(lo, hi) - pivots[k], axis=1).max()
    for k in reversed(range(len(bones))):  # 親が先の順なので、後ろから子を親へ足す
        p = parent_index[k]
        if p >= 0:
            radius[p] = max(radius[p], np.linalg.norm(pivots[k] - pivots[p]) + radius[k])
    return radius


# --- キーを落とす ---

def _rotation_angle(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """回転行列どうしの角度 (ラジアン)。"""
    trace = np.einsum("...ji,...ji->...", a, b)
    return np.arccos(np.clip((trace - 1) / 2, -1.0, 1.0))


# 一度に計算する補間の点の数の上限 (メモリのため)
BATCH_POINTS = 400_000


def _greedy_keys(count: int, lanes: int, worst, limits: np.ndarray, breaks: np.ndarray | None = None) -> list[list[int]]:
    """lanes 本の動きのキー (時刻の番号)。前のキーから、直線の補間のずれが limits (本ごと) 以下の一番遠い時刻へ進む
    (倍々に伸ばして、二分で詰める)。全部の動きを同時に進めるので、1 本ずつより何十倍も速い。

    worst(lane, start, end, frame, t) は、動き lane の start から end への直線の t (0〜1) の所と、時刻 frame の正しい値との
    ずれ (引数はどれも同じ長さの配列)。breaks (F, lanes) が真の時刻 f の前では、f − 1 と f の両方を
    キーにして、間をまたがない (そこは補間せずに切り替える)。"""
    if count <= 1:
        return [list(range(count)) for _ in range(lanes)]
    last = np.full((count, lanes), count - 1)               # その時刻から直線で行ってよい一番先
    if breaks is not None:
        for f in range(count - 2, -1, -1):
            last[f] = np.where(breaks[f + 1], f, last[f + 1])
    keys: list[list[int]] = [[0] for _ in range(lanes)]
    lane = np.arange(lanes)
    start = np.zeros(lanes, np.int64)
    good = np.minimum(start + 1, last[0])
    step = np.ones(lanes, np.int64)
    bad = np.full(lanes, -1)
    while len(lane):
        done = np.where(bad < 0, good >= last[start, lane], bad - good <= 1)
        while done.any():
            for i in np.flatnonzero(done):
                k = keys[lane[i]]
                if good[i] > start[i]:
                    k.append(int(good[i]))
                if good[i] == last[start[i], lane[i]] and good[i] < count - 1:
                    k.append(int(good[i]) + 1)              # 切り替えの後の時刻
                    good[i] += 1
            start = np.where(done, good, start)
            going = start < count - 1
            lane, start, good, step, bad, done = (x[going] for x in (lane, start, good, step, bad, done))
            good = np.where(done, np.minimum(start + 1, last[start, lane]), good)
            step = np.where(done, 1, step)
            bad = np.where(done, -1, bad)
            done = np.where(bad < 0, good >= last[start, lane], bad - good <= 1)
        if not len(lane):
            break
        end = np.where(bad < 0, np.minimum(last[start, lane], good + step), (good + bad) // 2)
        ok = _spans_ok(lane, start, end, worst, limits)
        doubling = bad < 0
        good = np.where(ok, end, good)
        step = np.where(ok & doubling, step * 2, step)
        bad = np.where(ok, bad, end)
    return keys


def _spans_ok(lane, start, end, worst, limits) -> np.ndarray:
    """動きごとの、start から end への直線の間の時刻のずれが、全部 limits 以下か。"""
    inside = end - start - 1
    ok = np.ones(len(lane), bool)
    edges = np.cumsum(inside)
    for low in range(0, int(edges[-1]) if len(edges) else 0, BATCH_POINTS):
        flat = np.arange(low, min(low + BATCH_POINTS, int(edges[-1])))
        which = np.searchsorted(edges, flat, side="right")
        offset = flat - (edges[which] - inside[which]) + 1
        far = worst(lane[which], start[which], end[which], start[which] + offset, offset / (inside[which] + 1))
        np.logical_and.at(ok, which, far <= limits[lane[which]])
    return ok


def reduce_rotations(euler: np.ndarray, truth: np.ndarray, radius: np.ndarray, tolerance: float) -> list[list[int]]:
    """ボーンごとの回転のキー (時刻の番号)。euler (F, K, 3) を成分ごとに直線で補間したとき、正しい回転 truth (F, K, 3, 3)
    との角度 θ で、部品の点のずれ 2 sin(θ / 2) × radius (K) が tolerance 以下になるキーだけ残す。"""
    count, lanes = euler.shape[:2]
    limits = np.array([2 * math.asin(min(1.0, tolerance / max(2 * r, 1e-9))) if r > 0 else math.pi for r in radius])

    def worst(lane, start, end, frame, t):
        values = euler[start, lane] * (1 - t)[:, None] + euler[end, lane] * t[:, None]
        mats = ry(values[:, 2]) @ rz(values[:, 1]) @ rx(values[:, 0])
        return _rotation_angle(mats, truth[frame, lane])

    still = np.array([_rotation_angle(truth[0, k], truth[:, k]).max() <= limits[k] for k in range(lanes)], bool)
    still &= _spans_ok(np.arange(lanes), np.zeros(lanes, np.int64), np.full(lanes, count - 1), worst, limits)
    return _moving_keys(count, still if count > 2 else np.zeros(lanes, bool), worst, limits, None)


def reduce_piece_rotations(euler: np.ndarray, truth: np.ndarray, scale: np.ndarray, shape: np.ndarray, tolerance: float,
                           breaks: np.ndarray) -> list[list[int]]:
    """伸び縮みするまとまりの回転のキー。ずれは、その時刻の倍率 scale (F, P, 3) で伸ばした点の広がり shape (P, 3, 3。
    Motion.shape) で測る (潰れて細くなった向きの回転は、見た目を変えないので細かく書かない)。breaks は _greedy_keys。"""
    count, lanes = euler.shape[:2]

    def worst(lane, start, end, frame, t):
        values = euler[start, lane] * (1 - t)[:, None] + euler[end, lane] * t[:, None]
        mats = ry(values[:, 2]) @ rz(values[:, 1]) @ rx(values[:, 0])
        return np.linalg.norm(((mats - truth[frame, lane]) * scale[frame, lane][:, None]) @ shape[lane], axis=(1, 2))

    still = np.array([(np.linalg.norm(((truth[:, k] - truth[:1, k]) * scale[:, k, None]) @ shape[k], axis=(1, 2))
                       <= tolerance).all() for k in range(lanes)], bool)
    return _moving_keys(count, still, worst, np.full(lanes, tolerance), breaks)


def reduce_positions(move: np.ndarray, tolerance: float, breaks: np.ndarray | None = None) -> list[list[int]]:
    """動きごとの移動 (F, K, 3) のキー。直線の補間のずれが tolerance (ボクセル) 以下。breaks は _greedy_keys。"""
    count, lanes = move.shape[:2]

    def worst(lane, start, end, frame, t):
        values = move[start, lane] * (1 - t)[:, None] + move[end, lane] * t[:, None]
        return np.linalg.norm(values - move[frame, lane], axis=1)

    still = np.abs(move - move[:1]).max(axis=(0, 2), initial=0.0) <= tolerance
    return _moving_keys(count, still if count > 2 else np.zeros(lanes, bool), worst, np.full(lanes, tolerance), breaks)


def _moving_keys(count: int, still: np.ndarray, worst, limits: np.ndarray, breaks) -> list[list[int]]:
    """ずっと同じ値の動き (still) はキー 1 つ、ほかは _greedy_keys。"""
    keys = [[0] for _ in still]
    moving = np.flatnonzero(~still)
    found = _greedy_keys(count, len(moving), lambda lane, *rest: worst(moving[lane], *rest), limits[moving],
                         None if breaks is None else breaks[:, moving])
    for k, chosen in zip(moving, found):
        keys[k] = chosen
    return keys


# --- 書き出し ---

def _time(index: int, rate: float) -> str:
    text = f"{index / rate:.4f}".rstrip("0").rstrip(".")
    return text if "." in text else text + ".0"


def _value(v: float, digits: int = 3) -> float | int:
    v = round(float(v), digits)
    return int(v) if v == int(v) else v


def position_values(move_voxels: np.ndarray, placing: planes.Placing,
                    mapping: planes.FaceMapping = planes.DEFAULT_MAPPING) -> np.ndarray:
    """ボクセルの移動 (..., 3) → アニメーションの position の値 (geometry の単位 × POSITION_SIGNS)。"""
    out = np.zeros(np.shape(move_voxels))
    for vox_axis in range(3):
        model, sign = mapping.model_axis(vox_axis)
        out[..., model] = sign * np.asarray(move_voxels)[..., vox_axis] * placing.scale * POSITION_SIGNS[model]
    return out


def build_animation(motion: Motion, placing: planes.Placing, identifier: str, *, rate: float = ANIMATION_RATE,
                    loop: bool = False, time_expression: str = "v.secs", movers: list[int] | None = None,
                    rotation_tolerance: float = ROTATION_TOLERANCE, position_tolerance: float = POSITION_TOLERANCE,
                    mapping: planes.FaceMapping = planes.DEFAULT_MAPPING, patches=(),
                    piece_tolerance: float = PIECE_TOLERANCE) -> tuple[dict, dict]:
    """アニメーションの JSON (dict) と、数 (キーの数など) の dict。時刻は time_expression (秒) で決める
    (anim_time_update。止める・飛ばすは時計の側)。繰り返さないときは最後の姿勢で止まる。
    patches は表情の差し替え (image_mode.rig_face.FacePatch)。差し替えのボーンの大きさを、使う状態だけ 1 にする。"""
    count = len(motion.rotation)
    length = (count - 1) / rate
    movers = motion.movers() if movers is None else movers
    channels = {}
    rotation_keys = position_keys = 0
    first = len(motion.bones) - len(motion.scaled)
    euler = continuous_euler(motion.rotation[:, :first])
    turns = reduce_rotations(euler, motion.rotation[:, :first], motion.radius[:first], rotation_tolerance)
    moving = [k for k, bone in enumerate(motion.bones) if bone in set(movers)]
    stiff = [k for k in moving if k < first]
    moves = dict(zip(stiff, reduce_positions(motion.move[:, stiff], position_tolerance)))
    move = motion.move
    steps = None
    if motion.scaled:
        # まとまりは、親がゲームの中で実際に動く位置 (キーを落とした後) から見た動きにする (親のずれを足さない)
        rotation, piece_move = _follow_played(motion, first, euler, turns, moves)
        piece_euler = continuous_euler(rotation)
        steps = _steps(piece_euler, rotation, motion.scale, motion.shape, piece_tolerance)
        euler = np.concatenate([euler, piece_euler], axis=1)
        turns += reduce_piece_rotations(piece_euler, rotation, motion.scale, motion.shape, piece_tolerance, steps)
        move = np.concatenate([move[:, :first], piece_move], axis=1)
        chasing = [k for k in moving if k >= first]
        moves.update(zip(chasing, reduce_positions(move[:, chasing], piece_tolerance)))
    values = to_game_values(euler)
    for k, bone in enumerate(motion.bones):
        keys = turns[k]
        rotation_keys += len(keys)
        if len(keys) == 1 and np.allclose(values[keys[0], k], 0, atol=1e-3):
            pass  # 初期姿勢のまま (書かない)
        else:
            channels[rigmod.bone_name(bone)] = {"rotation": _channel(
                values[:, k], keys, rate, *((steps[:, k - first], 1) if k >= first else ()))}
        if k in moves:
            position_keys += len(moves[k])
            channels[mover_name(bone)] = {"position": _channel(
                position_values(move[:, k], placing, mapping), moves[k], rate, digits=2 if k >= first else 3)}
    scale_keys = 0
    if motion.scaled:
        game = scale_values(motion.scale, mapping)
        size = np.linalg.norm(motion.shape, axis=2)
        for k, keys in enumerate(reduce_positions(motion.scale * size, piece_tolerance, steps)):
            if len(keys) == 1 and np.abs((motion.scale[0, k] - 1) * size[k]).max() <= piece_tolerance:
                continue    # 大きさは初期姿勢のまま (書かない)
            scale_keys += len(keys)
            channels[rigmod.scaler_name(motion.scaled[k])] = {"scale": _channel(game[:, k], keys, rate, steps[:, k])}
    switch_keys = 0
    for region, patch in enumerate(patches):
        labels = np.asarray(patch.labels, np.int64)
        if len(labels) < count:
            labels = np.concatenate([labels, np.full(count - len(labels), labels[-1] if len(labels) else 0)])
        labels = labels[:count]
        for state in range(len(patch.states)):
            channel, keys = switch_channel(labels == state, rate)
            switch_keys += keys
            channels[f"e{region}s{state}"] = {"scale": channel}
    if loop:
        update = f"math.mod({time_expression}, {_value(length) or 1})"
    else:
        update = f"math.clamp({time_expression}, 0, {_value(max(0.0, length - 0.001))})"
    body = {"loop": True, "animation_length": _value(length) or 0.05, "anim_time_update": update, "bones": channels}
    stats = {"seconds": round(length, 3), "rate": rate, "bones": len(motion.bones), "animated": len(channels),
             "rotation_keys": rotation_keys, "position_keys": position_keys, "scale_keys": scale_keys, "movers": len(movers),
             "expression_regions": len(patches), "expression_keys": switch_keys,
             "raw_keys": count * len(motion.bones)}
    return {"format_version": "1.8.0", "animations": {identifier: body}}, stats


def _channel(values: np.ndarray, keys: list[int], rate: float, steps: np.ndarray | None = None, digits: int = 3):
    """時刻ごとの値 (F, 3) とキー → アニメーションのチャンネル。キーが 1 つなら値だけ。steps (F) が真のキーは、前の値を
    そこまで保って (pre)、補間せずに切り替える (post)。"""
    def row(i):
        return [_value(v, digits) for v in values[i]]
    if len(keys) == 1:
        return row(keys[0])
    return {_time(i, rate): {"pre": row(i - 1), "post": row(i)} if steps is not None and steps[i] else row(i)
            for i in keys}


def _follow_played(motion: Motion, first: int, euler: np.ndarray, turns: list, moves: dict) -> tuple[np.ndarray, np.ndarray]:
    """伸び縮みするまとまり (first 番目から) の、親のゲームの中での動きから見た回転 (F, P, 3, 3) と移動 (F, P, 3)。

    親とその先祖は、キーを落としたぶん正しい位置から少しずれて動く。そのずれ D = inv(動く位置) · 正しい位置 を、まとまりの
    動きに入れて打ち消す。"""
    frames = np.arange(len(motion.rotation))
    needed = set()
    for p in motion.parent_index[first:]:
        while p >= 0 and p not in needed:
            needed.add(p)
            p = motion.parent_index[p]

    def matrices(k, rotation, move):
        out = np.zeros((len(frames), 4, 4))
        out[:, :3, :3] = rotation
        out[:, :3, 3] = motion.pivots[k] - rotation @ motion.pivots[k] + move
        out[:, 3, 3] = 1.0
        return out

    def played(values, keys):
        return np.stack([np.interp(frames, keys, values[keys, i]) for i in range(3)], axis=1)

    off = {}
    for k in sorted(needed):        # 親が先の順
        angles = played(euler[:, k], turns[k])
        shown = matrices(k, ry(angles[:, 2]) @ rz(angles[:, 1]) @ rx(angles[:, 0]),
                         played(motion.move[:, k], moves[k]) if k in moves else 0.0)
        true = matrices(k, motion.rotation[:, k], motion.move[:, k])
        p = motion.parent_index[k]
        off[k] = np.linalg.inv(shown) @ (off[p] @ true if p >= 0 else true)
    rotation = motion.rotation[:, first:].copy()
    move = motion.move[:, first:].copy()
    for n, p in enumerate(motion.parent_index[first:]):
        if p < 0:
            continue
        k = first + n
        local = off[p] @ matrices(k, rotation[:, n], move[:, n])
        rotation[:, n] = local[:, :3, :3]
        move[:, n] = local[:, :3, 3] - motion.pivots[k] + local[:, :3, :3] @ motion.pivots[k]
    return rotation, move


def _steps(euler: np.ndarray, rotation: np.ndarray, scale: np.ndarray, shape: np.ndarray, tolerance: float) -> np.ndarray:
    """まとまりの向きを補間せずに切り替える時刻 (F, P。その時刻の前で切り替える)。

    まとまりが平らに潰れると、同じ形を表す回転と倍率の組がいくつもあり、隣のコマで別の組に変わることがある。直線で補間すると、
    間の時刻だけ大きく回って見える。補間した真ん中が、前後の真ん中から tolerance (ボクセル) より離れ、前のコマのまま待つより
    悪いときに切り替える。"""
    steps = np.zeros(euler.shape[:2], bool)
    for low in range(0, len(euler) - 1, 256):
        a, b = slice(low, min(low + 256, len(euler) - 1)), slice(low + 1, min(low + 256, len(euler) - 1) + 1)
        middle = (euler[a] + euler[b]) / 2
        turned = ry(middle[..., 2]) @ rz(middle[..., 1]) @ rx(middle[..., 0])
        before = rotation[a] * scale[a][..., None, :]
        after = rotation[b] * scale[b][..., None, :]
        halfway = turned * ((scale[a] + scale[b]) / 2)[..., None, :]
        swing = np.linalg.norm((halfway - (before + after) / 2) @ shape, axis=(-2, -1))
        wait = np.linalg.norm((after - before) @ shape, axis=(-2, -1)) / 2
        steps[b] = swing > np.maximum(tolerance, wait)
    return steps


def switch_channel(visible: np.ndarray, rate: float):
    """表示するコマ (真偽の並び) を、大きさ 1 / 0 のキーにする。変わる時刻は、前と後の値を分けたキー (pre・post) で、
    補間せずに切り替える。ずっと同じなら値 1 つ。(channel, キーの数) を返す。"""
    visible = np.asarray(visible, bool)
    if len(visible) == 0 or visible.all() or not visible.any():
        value = 1 if len(visible) and visible[0] else 0
        return [value, value, value], 1
    first = 1 if visible[0] else 0
    channel = {_time(0, rate): [first, first, first]}
    for i in np.flatnonzero(visible[1:] != visible[:-1]) + 1:
        old, new = (1, 0) if visible[i - 1] else (0, 1)
        channel[_time(int(i), rate)] = {"pre": [old, old, old], "post": [new, new, new]}
    return channel, len(channel)


def scale_values(scale_voxels: np.ndarray, mapping: planes.FaceMapping = planes.DEFAULT_MAPPING) -> np.ndarray:
    """ボクセルの軸ごとの倍率 (..., 3) → アニメーションの scale の値 (geometry の軸の順)。"""
    out = np.ones(np.shape(scale_voxels))
    for vox_axis in range(3):
        out[..., mapping.model_axis(vox_axis)[0]] = np.asarray(scale_voxels)[..., vox_axis]
    return out


def mover_name(bone: int) -> str:
    """移動だけを受け持つ geometry のボーンの名前 (rig.rig_figure と同じ)。"""
    return f"m{bone}"


def dump(animation: dict) -> str:
    return json.dumps(animation, separators=(",", ":"), ensure_ascii=False) + "\n"


# --- ゲームと同じ計算で姿勢を戻す (テストと測定用) ---

def _channel_value(channel, time: float) -> np.ndarray:
    if not isinstance(channel, dict):
        return np.asarray(channel, np.float64)
    keys = sorted(((float(t), v) for t, v in channel.items()), key=lambda key: key[0])
    times = np.array([t for t, _v in keys])
    after = int(np.searchsorted(times, time, side="right"))

    def side(n, name):
        value = keys[n][1]
        return np.asarray(value[name] if isinstance(value, dict) else value, np.float64)
    if after == 0:
        return side(0, "pre")
    if after == len(keys):
        return side(-1, "post")
    t = (time - times[after - 1]) / (times[after] - times[after - 1])
    return side(after - 1, "post") * (1 - t) + side(after, "pre") * t


def evaluate(animation: dict, identifier: str, motion: Motion, placing: planes.Placing, time: float,
             mapping: planes.FaceMapping = planes.DEFAULT_MAPPING) -> np.ndarray:
    """アニメーションの時刻 time の、geometry のボーンごとのボクセルの座標での変形 (K, 4, 4)。A20 のとおり
    (回転は pivot の周り・ローカル、移動は移動のボーン (親の座標))。ゲームの中の計算の代わり。"""
    bones = animation["animations"][identifier]["bones"]
    out = np.zeros((len(motion.bones), 4, 4))
    for k, bone in enumerate(motion.bones):
        rotation = np.eye(3)
        channel = bones.get(rigmod.bone_name(bone), {}).get("rotation")
        if channel is not None:
            rotation = game_rotation(_channel_value(channel, time))
        move = np.zeros(3)
        channel = bones.get(mover_name(bone), {}).get("position")
        if channel is not None:
            game = _channel_value(channel, time)
            for vox_axis in range(3):
                model, sign = mapping.model_axis(vox_axis)
                move[vox_axis] = game[model] * POSITION_SIGNS[model] * sign / placing.scale
        pivot = motion.pivots[k]
        channel = bones.get(rigmod.scaler_name(bone), {}).get("scale")
        if channel is not None:     # 倍率のボーンは回転のボーンの子なので、先に掛かる
            game = _channel_value(channel, time)
            rotation = rotation * np.array([game[mapping.model_axis(vox_axis)[0]] for vox_axis in range(3)])
        local = np.eye(4)
        local[:3, :3] = rotation
        local[:3, 3] = pivot - rotation @ pivot + move
        p = motion.parent_index[k]
        out[k] = (out[p] if p >= 0 else np.eye(4)) @ local
    return out


# --- MMD から人物を作る (convert_image_mode.py の .pmx の入力) ---

class PosedDance:
    """MMD のモデルと、踊りの全部の姿勢 (1 回だけ計算して、重ね代などを変えた人物で使い回す)。

    face_vmds は表情・口の VMD (ダンスの VMD の表情のキーと合わせる)。expressions が偽なら表情を使わない。
    physics は物理のプリセットの名前 (mvcodec.mmd_physics.PRESETS) か None (物理なし。髪とスカートは体に付いて動く)。
    on_frame (この PosedDance, コマの番号, 姿勢) は、各コマの姿勢を出したすぐ後に呼ぶ (frames・morph_tracks・camera_keys は
    もう入っている。skins はまだ無い)。"""

    def __init__(self, pmx_path, vmd_path=None, *, seconds: float | None = None, rate: float = ANIMATION_RATE,
                 log=print, face_vmds=(), expressions: bool = True, physics: str | None = None, camera_vmd=None,
                 batched: bool = False, on_frame=None, progress=None):
        from image_mode import rig_face
        from mvcodec import mmd, mmd_physics

        self.model, self.materials = rigmod.load_model(pmx_path)
        if self.model.tail_error:
            log(f"注意: PMX の表情・物理の所を読めませんでした ({self.model.tail_error})。表情と物理なしで作ります")
        self.tracks = mmd.read_vmd(vmd_path) if vmd_path else {}
        self.poser = mmd.Poser(self.model)
        self.rate = rate
        self.morph_tracks = rig_face.merged_morph_tracks(vmd_path, *face_vmds) if expressions else {}
        # カメラ: カメラの VMD があればそれ、無ければダンス・表情の VMD のどれかに入っているもの
        self.camera_keys, camera_path = camera_keys_for(vmd_path, face_vmds, camera_vmd)
        if self.camera_keys:
            log(f"カメラ: {len(self.camera_keys)} 個のキー ({Path(camera_path).name})")
        dynamic = any(b["mode"] != mmd.RIGID_FOLLOW_BONE for b in self.model.rigid_bodies)
        self.physics = physics if physics and dynamic else None
        frames = song_frames(self.tracks, rate, seconds)
        self.frames = frames
        log(f"踊りの姿勢を計算します: {len(frames)} コマ ({rate:g} Hz、{(len(frames) - 1) / rate:.1f} 秒)"
            + (f"、物理 {physics}" if self.physics else "")
            + (f"、表情 {len(self.morph_tracks)} 種類" if self.morph_tracks else ""))
        if physics and not self.physics:
            log("物理: このモデルには物理で動く剛体が無いので、揺れは付きません")
        step = max(1, len(frames) // 10)

        def posed(n, total):
            if n % step == 0 and n != total:
                log(f"  姿勢 {n}/{total}")
            if progress is not None:
                progress(n, total)

        morph_bones = None
        if self.morph_tracks and any(m["kind"] == mmd.MORPH_BONE for m in self.model.morphs):
            def morph_bones(frame):
                weights = {name: mmd.sample_morph(keys, float(frame)) for name, keys in self.morph_tracks.items()}
                return mmd.morph_bone_offsets(self.model, weights)
        each = (lambda number, skin: on_frame(self, number, skin)) if on_frame else None
        if self.physics or morph_bones:
            self.skins = mmd_physics.simulate(self.model, self.poser, self.tracks, frames, self.physics,
                                              morph_bones=morph_bones, progress=posed, frame_rate=rate,
                                              batched=batched, on_frame=each)
        else:
            self.skins = pose_song(self.poser, self.tracks, frames, progress=posed, batched=batched, on_frame=each)


def figure_from_dance(dance: PosedDance, *, identifier: str, figure_blocks: float,
                      voxels: int = rigmod.DEFAULT_VOXELS, overlap: int = rigmod.DEFAULT_OVERLAP, loop: bool = False,
                      in_place: bool = True, split: str = planes.DEFAULT_PLANE_SPLIT, shade: bool = True,
                      mapping: planes.FaceMapping = planes.DEFAULT_MAPPING, max_sheet: int = 2048, gutter: int = 1,
                      texels: int = 1, expression_states: int | None = None, log=print,
                      built: rigmod.Rig | None = None) -> dict:
    """計算済みの踊りから、骨で動かす人物 (convert_image_mode.build_glass_files の figure)。
    figure["rig"] に、アニメーションの JSON の文字列 ("animation")・長さ ("seconds")・数を入れる。
    texels は板の画素の細かさ (rig.build_rig)、expression_states は表情の顔の場所ごとの状態の数 (既定は rig_face の値)。
    built は前に作った部品とボーン (dance_rig。表情を入れる前)。ボクセル数が同じなら板の画素の表面だけ作り直して使う。"""
    from image_mode import rig_face
    from mvcodec import mmd_physics

    built = dance_rig(dance, voxels=voxels, overlap=overlap, texels=texels, built=built)
    if dance.morph_tracks:
        built = rig_face.build_patches(built, dance.model, dance.materials, dance.morph_tracks, dance.frames,
                                       states=expression_states or rig_face.DEFAULT_STATES, log=log)
    log(f"部品: ボクセル {len(built.rest.cells)} (表面 {int(built.rest.surface.sum())})、"
        f"geometry のボーン {len(built.bones)} 本 (動かないボーンを親にまとめた)"
        + (f"、板の画素 {texels}×{texels}" if texels > 1 else ""))
    motion = Motion(built, dance.skins, dance.poser, in_place)
    movers = motion.movers()
    figure = rigmod.rig_figure(built, figure_blocks=figure_blocks, split=split, shade=shade, mapping=mapping,
                               max_sheet=max_sheet, gutter=gutter, movers=movers, extent=motion.extent)
    tolerance = mmd_physics.PRESETS[dance.physics].tolerance if dance.physics else ROTATION_TOLERANCE
    animation, stats = build_animation(motion, figure["rig"]["placing"], identifier, rate=dance.rate, loop=loop,
                                       movers=movers, mapping=mapping, patches=built.patches,
                                       rotation_tolerance=tolerance)
    figure["rig"].update({"animation": dump(animation), "seconds": stats["seconds"], "bones": len(built.bones),
                          "keys": stats["rotation_keys"] + stats["position_keys"], "stats": stats})
    if dance.camera_keys:
        figure["rig"]["camera"] = camera_track(dance, built.grid, figure["rig"]["placing"], mapping, in_place,
                                               stats["seconds"])
        log(f"カメラ: {len(figure['rig']['camera']['points'])} 点 ({CAMERA_RATE} Hz) をアドオンに入れます")
    return figure


def camera_track(dance, grid, placing, mapping, in_place: bool, seconds: float, rate: float = None) -> dict:
    """MMD のカメラを、人物のエンティティの座標 (ブロック。geometry と同じ軸) の目と注視点の並びにする。
    {"rate": 1 秒の点の数, "points": [[目 x, y, z, 注視点 x, y, z]…]}。その場で踊らせるとき (in_place) は、人物と同じく
    センターの前後左右の移動を引く (カメラは踊る人に付いて動く)。ゲームの中では、エンティティの位置と向きで世界の座標にする。"""
    from mvcodec import mmd

    rate = rate or CAMERA_RATE
    count = int(math.floor(max(0.0, seconds) * rate + 1e-9)) + 1
    points = []
    for n in range(count):
        t = n / rate
        centre, rotation, distance, _fov = mmd.sample_camera(dance.camera_keys, t * 30)
        eye = mmd.camera_eye(centre, rotation, distance)
        if in_place:
            k = min(len(dance.skins) - 1, int(round(t * dance.rate)))
            shift = centre_shift(dance.poser, dance.skins[k].astype(np.float64))
            eye, centre = eye - shift, centre - shift
        row = []
        for point in (eye, centre):
            model = planes.model_point(grid.to_voxel(point), placing, mapping)
            row += [round(v / 16, 3) for v in model]
        points.append(row)
    return {"rate": rate, "points": points}


def dance_rig(dance: PosedDance, *, voxels: int, overlap: int, texels: int, built: rigmod.Rig | None = None) -> rigmod.Rig:
    """踊りの部品とボーン (表情を入れる前)。built (同じ dance と overlap で作った Rig) のボクセル数が同じなら、
    部品とボーンは使い回し、板の画素の細かさが違うときだけ表面を作り直す (rig.with_texels)。"""
    if built is not None and built.grid.height == float(voxels):
        current = built.fine.texels if built.fine is not None else 1
        if current == max(1, texels):
            return built
        return rigmod.with_texels(built, dance.model, dance.materials, texels)
    moving = bool(dance.tracks) or dance.physics is not None
    return rigmod.build_rig(dance.model, dance.materials, [dance.tracks] if moving else [], voxels=voxels,
                            overlap=overlap, posed=[dance.skins] if moving else None, texels=texels)


def mmd_figure(pmx_path, vmd_path=None, *, identifier: str, figure_blocks: float, seconds: float | None = None,
               rate: float = ANIMATION_RATE, log=print, face_vmds=(), expressions: bool = True,
               physics: str | None = None, camera_vmd=None, batched: bool = False, progress=None, **options) -> dict:
    """PMX と VMD から、骨で動かす人物。VMD が無ければ動かない人物。seconds は再生の長さ (曲があれば曲の長さ)。
    踊りが短ければ最後の姿勢で止まり、長ければそこで切る。progress は PosedDance のもの。options は figure_from_dance のもの。"""
    dance = PosedDance(pmx_path, vmd_path, seconds=seconds, rate=rate, log=log, face_vmds=face_vmds,
                       expressions=expressions, physics=physics, camera_vmd=camera_vmd, batched=batched, progress=progress)
    # 表面の多いモデルを細かくすると、板が 1 枚のシート (4096 まで) に入らない (v6.42.0 の Windows 版で「最高」が
    # 作れなかった)。姿勢と物理は 1 回だけ計算し、板の画素 → ボクセルの順に下げて、入る細かさで作り直す
    voxels = options.pop("voxels", rigmod.DEFAULT_VOXELS)
    texels = options.pop("texels", 1)
    tries = fallback_resolutions(voxels, texels)
    overlap = options.pop("overlap", rigmod.DEFAULT_OVERLAP)
    built = None
    for number, (try_voxels, try_texels) in enumerate(tries):
        try:
            # ボクセル数が前の試行と同じなら、部品とボーンは使い回す (板の画素の表面だけ作り直す)
            built = dance_rig(dance, voxels=try_voxels, overlap=overlap, texels=try_texels, built=built)
            figure = figure_from_dance(dance, identifier=identifier, figure_blocks=figure_blocks, log=log,
                                       voxels=try_voxels, texels=try_texels, overlap=overlap, built=built, **options)
        except planes.SheetOverflow:
            if number == len(tries) - 1:
                raise
            next_voxels, next_texels = tries[number + 1]
            sheet = options.get("max_sheet", 2048)
            log(f"注意: 人物の板が 1 枚のシート ({sheet}x{sheet}) に入らないので、高さ {next_voxels} ボクセル・"
                f"板の画素 {next_texels}×{next_texels} で作り直します (選んだのは {voxels} ボクセル・"
                f"{texels}×{texels})")
            continue
        figure["resolution"] = {"voxels": try_voxels, "texels": try_texels, "requested": [voxels, texels]}
        return figure
    raise AssertionError("fallback_resolutions は空にならない")


def mesh_figure(pmx_path, vmd_path=None, *, identifier: str, figure_blocks: float, writer: str = "plates",
                sheet: int = 2048, shade: bool = True, seconds: float | None = None, rate: float = ANIMATION_RATE,
                log=print, face_vmds=(), expressions: bool = True, physics: str | None = None, camera_vmd=None,
                loop: bool = False, in_place: bool = True, mapping: planes.FaceMapping = planes.DEFAULT_MAPPING,
                expression_states: int | None = None, batched: bool = False, pieces: int | None = None,
                progress=None) -> dict:
    """PMX と VMD から、三角形の人物 (docs/superpowers/specs/2026-12-05-mmd-mesh-figure-design.md)。mmd_figure と同じ形の
    dict (figure["rig"] にアニメーション) に、"resolution": {"shape": "mesh", "writer", "sheet", "density"} を入れる。
    writer は rig_mesh.WRITERS、sheet はシートの 1 辺の画素 (rig_mesh.MESH_SHEETS)、pieces は伸び縮みするまとまりの数の
    上限 (rig_stretch。None は既定、0 は使わない)。progress は PosedDance のもの。"""
    from image_mode import rig_face, rig_mesh, rig_stretch
    from mvcodec import mmd_physics

    dance = PosedDance(pmx_path, vmd_path, seconds=seconds, rate=rate, log=log, face_vmds=face_vmds,
                       expressions=expressions, physics=physics, camera_vmd=camera_vmd, batched=batched, progress=progress)
    moving = bool(dance.tracks) or dance.physics is not None
    mesh = rig_mesh.build_mesh_rig(dance.model, [dance.tracks] if moving else [],
                                   posed=[dance.skins] if moving else None,
                                   pieces=rig_stretch.DEFAULT_PIECES if pieces is None else pieces)
    if mesh.skipped["degenerate"] or mesh.skipped["hidden"]:
        log(f"三角形: 面積 0 の {mesh.skipped['degenerate']} 個と、隠しの材質の {mesh.skipped['hidden']} 個を使いません")
    if dance.morph_tracks:
        mesh = rig_mesh.build_mesh_patches(mesh, dance.model, dance.morph_tracks, dance.frames,
                                           states=expression_states or rig_face.DEFAULT_STATES, log=log)
    log(f"部品: 三角形 {len(mesh.faces)}、geometry のボーン {len(mesh.bones)} 本 ("
        + (f"伸び縮みするまとまり {len(mesh.pieces)} 本を含む)" if mesh.pieces
           else f"関節の中間のボーン {len(mesh.joints)} 本を含む)"))
    skins, scales = rig_mesh.pose_parts(dance.skins, mesh, dance.model)
    motion = Motion(mesh, skins, dance.poser, in_place, scales)
    movers = motion.movers()
    placing = rig_mesh.mesh_placing(mesh, figure_blocks, motion.extent)
    sheet_data = rig_mesh.mesh_sheet(mesh, dance.model, Path(pmx_path).parent,
                                     rig_mesh.triangle_points_geo(mesh, placing, mapping),
                                     placing.scale * mesh.grid.scale, sheet=sheet, shade=shade, log=log,
                                     patch_points=rig_mesh.patch_points_geo(mesh, placing, mapping))
    figure = rig_mesh.mesh_figure_dict(mesh, sheet_data, writer=writer, placing=placing, movers=movers,
                                       extent=motion.extent, mapping=mapping)
    tolerance = mmd_physics.PRESETS[dance.physics].tolerance if dance.physics else ROTATION_TOLERANCE
    animation, stats = build_animation(motion, placing, identifier, rate=dance.rate, loop=loop, movers=movers,
                                       mapping=mapping, patches=mesh.patches, rotation_tolerance=tolerance)
    figure["rig"].update({"animation": dump(animation), "seconds": stats["seconds"], "bones": len(mesh.bones),
                          "keys": stats["rotation_keys"] + stats["position_keys"] + stats["scale_keys"], "stats": stats})
    if dance.camera_keys:
        figure["rig"]["camera"] = camera_track(dance, mesh.grid, placing, mapping, in_place, stats["seconds"])
        log(f"カメラ: {len(figure['rig']['camera']['points'])} 点 ({CAMERA_RATE} Hz) をアドオンに入れます")
    figure["resolution"] = {"shape": "mesh", "writer": writer, "sheet": sheet, "density": round(sheet_data.density, 3)}
    return figure


def fallback_resolutions(voxels: int, texels: int) -> list[tuple[int, int]]:
    """人物がシートに入らないときに試す (ボクセル, 板の画素) の順。最初は選んだもの、次に板の画素だけ 1×1
    (形の細かさはそのまま、テクスチャは 1/4)、それでも入らなければ FALLBACK_VOXELS の小さい段へ。"""
    tries = [(voxels, texels)]
    if texels > 1:
        tries.append((voxels, 1))
    tries += [(step, 1) for step in FALLBACK_VOXELS if step < voxels]
    return tries
