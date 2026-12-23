"""三角形の人物の裂け目をなくす「伸び縮みするまとまり」。

docs/superpowers/specs/2026-12-23-mmd-mesh-stretch-design.md。ゲームの geometry は 1 つの頂点を 1 本のボーンにしか載せられない。
MMD は頂点ごとに何本かのボーンを混ぜるので、布や髪の三角形は踊りの中で伸び縮みする。固いまま動かすと、隣の三角形との
間が開く (裂け目)。そこで、固いボーンでは合わない三角形を、隣どうしのまとまり (Piece) に分け、まとまりごとにボーンを 1 本
付けて、コマごとに「回転 R・3 つの軸の倍率 s・移動」を MMD の頂点の位置へ合わせる。

- 変形は x → c + R · diag(s) · axesᵀ · (x − pivot)。倍率の軸 (axes) は、まとまりごとに 1 つに決めて動かさない。geometry には
  頂点を axesᵀ で回して入れておくので、アニメーションは回転 (R)・倍率 (s)・移動だけで済む
- 軸ごとに違う倍率は、ゲームの標準のアニメーション (クリーパーのふくらみ・子馬の脚・エリトラ) も使っている
- まとまりは、ずれの一番大きいものを 2 つに割ることをくり返して決める。固いボーンで足りる所 (頭・靴など) は割らないので、
  ボーンは足りない所にだけ増える
"""
from __future__ import annotations

import heapq
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np

from mvcodec import mmd

# まとまりの数の上限の既定 (0 は使わない。関節の中間のボーンだけの、v6.47.0 までの作り方)
DEFAULT_PIECES = 512
# 割るのをやめるずれ (身長に対する割合)。身長 6.8 ブロックの人物で 0.02 ブロック
PIECE_TOLERANCE = 0.003
# まとまりを決めるときに見る姿勢の数の上限 (踊りから等間隔に選ぶ)
PIECE_SAMPLES = 96
# 頂点から決まらない向き (点や線に潰れた三角形) を、載せたボーンの回転へ引く強さ (頂点の広がり Σ|p|² に対する割合)
PULL = 0.01
# 広がりの無い向き (平らなまとまりの厚み) の倍率を 1 へ引く強さ (同じ割合)
KEEP = 1e-3
# 倍率の範囲。初期姿勢で細く折りたたまれた三角形が、踊りで何倍にも伸びることがある
SCALE_RANGE = (0.05, 20.0)
# 回転と倍率を交互に直す回数
ROUNDS = 8
# 割るときに、三角形を近い方のまとまりへ移し直す回数
SPLIT_ROUNDS = 6
# 継ぎ目 (隣の三角形と載るボーンが違う辺) を外へ広げる幅 (身長に対する割合) と、細い三角形での上限 (高さに対する割合)
SEAM_WIDTH = 0.002
GROW_LIMIT = 0.35
# 裏地 (内を向いた面) と決める向き。まとまりの中心から見た面の向きの平均 (-1 = すべて内向き、1 = すべて外向き) がこれより小さい
LINING_FACING = -0.3
# 辺をはさむ面の向きがこれより反対なら (法線の内積)、続きの布と見ない (表地と裏地が裾でつながっているとき)
FOLD_COSINE = -0.5
# まとめて計算するコマの数と、同時に計算する数 (1 つで 200 MB ほど使う)
CHUNK = 128
WORKERS = 4


@dataclass(frozen=True)
class Piece:
    """伸び縮みするまとまり。bone は仮想の番号 (PMX のボーンの数 + k)、parent はぶら下げる残したボーン、near は三角形の一番強い
    ボーン (頂点から向きが決まらないときに合わせる)、pivot は頂点の平均 (MMD の座標、初期姿勢)、axes (3, 3) は倍率の軸
    (列。回転行列)。"""
    bone: int
    parent: int
    near: int
    pivot: tuple[float, float, float]
    axes: np.ndarray


def _polar(matrices: np.ndarray) -> np.ndarray:
    """行列 (..., 3, 3) に一番近い回転 (鏡写しにしない)。"""
    u, _s, vt = np.linalg.svd(matrices)
    sign = np.sign(np.linalg.det(u @ vt))
    u[..., :, 2] *= np.where(sign == 0, 1.0, sign)[..., None]
    return u @ vt


def _shared_axes(stretches: np.ndarray) -> np.ndarray:
    """伸び縮みの行列 (F, 3, 3。対称) を、まとめて一番よく対角にする軸 (列。回転行列)。2 軸ずつ回すヤコビ法。"""
    axes = np.eye(3)
    d = stretches
    for _ in range(ROUNDS):
        largest = 0.0
        for i, j in ((0, 1), (0, 2), (1, 2)):
            apart, cross = d[:, i, i] - d[:, j, j], 2 * d[:, i, j]
            angle = 0.25 * np.arctan2(2 * (apart @ cross), apart @ apart - cross @ cross)
            c, s = np.cos(angle), np.sin(angle)
            turn = np.eye(3)
            turn[i, i] = turn[j, j] = c
            turn[i, j], turn[j, i] = -s, s
            d = turn.T @ d @ turn
            axes = axes @ turn
            largest = max(largest, abs(s))
        if largest < 1e-6:
            break
    return axes


def solve(moment: np.ndarray, spread: np.ndarray, near: np.ndarray, axes: np.ndarray | None = None):
    """まとまりの (回転 R · axes (F, ..., 3, 3), 倍率 (F, ..., 3), 軸)。

    moment (F, ..., 3, 3) は Σ q pᵀ (p は初期姿勢の頂点 − 平均、q は動いた頂点 − 平均)、spread (..., 3, 3) は Σ p pᵀ、
    near (F, ..., 3, 3) は載せたボーンの回転。axes が None なら、全部のコマで一番よく合う軸を決める (まとまり 1 つのとき)。"""
    size = np.maximum(np.trace(spread, axis1=-2, axis2=-1), 1e-12)[..., None, None]
    rigid = _polar(moment + PULL * size * near)          # 平らなまとまりの厚みの向きは、頂点の動いた面に合わせる
    moment = moment + KEEP * size * rigid
    spread = spread + KEEP * size * np.eye(3)
    free = moment @ np.linalg.inv(spread)
    if axes is None:
        axes = _shared_axes(np.swapaxes(free, -1, -2) @ free)
    weight = np.einsum("...ji,...jk,...ki->...i", axes, spread, axes)
    scale = np.linalg.norm(free @ axes, axis=-2)
    moment = moment @ axes
    for _ in range(ROUNDS):
        turned = _polar(moment * scale[..., None, :])
        scale = np.clip(np.einsum("...ji,...ji->...i", turned, moment) / weight, *SCALE_RANGE)
    return turned, scale, axes


class _Search:
    """三角形をまとまりに割る計算。points (T, 3, 3) は初期姿勢の 3 点、moved (T, 3, F, 3) は動いた 3 点、
    near (F, B, 3, 3) はボーンの回転、owner (T,) は三角形の載っているボーン。T はずれる三角形だけ (moved は 1 つに 7 KB ほど使う)。"""

    def __init__(self, points, moved, near, owner):
        self.points, self.moved, self.near, self.owner = points, moved, near, owner
        self.frames = moved.shape[2]

    def strongest(self, members) -> int:
        return int(np.bincount(self.owner[members]).argmax())

    def _centred(self, members):
        p = self.points[members].reshape(-1, 3)
        q = self.moved[members].reshape(-1, self.frames, 3)
        centre, moved_centre = p.mean(axis=0), q.mean(axis=0)
        return p - centre, q - moved_centre, centre, moved_centre

    def fit(self, members):
        """(三角形ごとのずれの最大 (n,), 初期姿勢の中心, 軸)。"""
        p, q, centre, _moved = self._centred(members)
        turned, scale, axes = solve(np.einsum("nfi,nj->fij", q, p), p.T @ p, self.near[:, self.strongest(members)])
        fitted = np.einsum("fij,fj,nj->nfi", turned, scale, p @ axes)
        error = np.linalg.norm(fitted - q, axis=2).max(axis=1)
        return error.reshape(-1, 3).max(axis=1), centre, axes

    def _loose_error(self, members, chosen) -> np.ndarray:
        """chosen の三角形に合わせた自由な変形 (3x3 の行列と移動) での、members の三角形のずれの 2 乗の和。"""
        p, q, centre, moved_centre = self._centred(chosen)
        spread = p.T @ p
        keep = KEEP * max(float(np.trace(spread)), 1e-12)
        near = np.transpose(self.near[:, self.strongest(chosen)], (2, 0, 1)).reshape(3, -1)
        free = np.linalg.solve(spread + keep * np.eye(3), p.T @ q.reshape(len(q), -1) + keep * near)
        ahead = (self.points[members].reshape(-1, 3) - centre) @ free + moved_centre.reshape(-1)
        apart = ahead - self.moved[members].reshape(len(ahead), -1)
        return (apart ** 2).sum(axis=1).reshape(-1, 3).sum(axis=1)

    def split(self, members, errors):
        """ずれの一番大きい三角形と、そこから一番遠い三角形を種にして 2 つに割り、合う方へ移し直す。"""
        place = np.concatenate([self.points[members].mean(axis=1),
                                self.moved[members].mean(axis=1).reshape(len(members), -1) / np.sqrt(self.frames)], axis=1)
        first = int(errors.argmax())
        from_first = np.linalg.norm(place - place[first], axis=1)
        from_second = np.linalg.norm(place - place[int(from_first.argmax())], axis=1)
        side = from_first < from_second
        if side.all() or not side.any():       # 全部同じ場所 (重なった三角形)
            side = np.arange(len(members)) == first
        for _ in range(SPLIT_ROUNDS):
            moved = self._loose_error(members, members[side]) < self._loose_error(members, members[~side])
            if moved.all() or not moved.any() or (moved == side).all():
                break
            side = moved
        return members[~side], members[side]


def calm_parents(model, parents: dict[int, int]) -> dict[int, int]:
    """残したボーン (parents) ごとの、まとまりをぶら下げるボーン: 物理で揺れない一番近い先祖 (自分も含む。無ければ根)。

    スカートや髪の鎖は、1 コマに何十度も回ることがある。鎖の先にぶら下げると、コマの間で鎖の回転の補間のずれが積もって、
    まとまりが身長の数 % も飛ぶ。"""
    swinging = {body["bone"] for body in getattr(model, "rigid_bodies", ()) if body["mode"] != mmd.RIGID_FOLLOW_BONE}
    out = {}
    for bone in parents:
        calm = bone
        while calm in swinging and parents[calm] >= 0:
            calm = parents[calm]
        out[bone] = calm
    return out


def find_pieces(model, corners: np.ndarray, owner: np.ndarray, samples: np.ndarray, first_bone: int, *, parents: dict[int, int],
                limit: int = DEFAULT_PIECES, tolerance: float = PIECE_TOLERANCE) -> tuple[list[Piece], np.ndarray]:
    """固いボーン (owner) に載せるとずれる三角形を、まとまりに分ける。(まとまり, 三角形ごとの載せるボーン)。

    parents は残したボーンの親、corners (T, 3) は三角形の頂点の番号、samples (F, B, 4, 4) は踊りの姿勢の見本。ずれ (見本の中の最大) が身長の
    tolerance 倍までの三角形は owner のまま。まとまりは、ずれが tolerance を超える間、limit 個まで割る。"""
    vertices = np.asarray(model.positions, np.float64)
    tolerance = tolerance * float(np.ptp(vertices[:, 1]))
    samples = np.asarray(samples, np.float64)
    if limit <= 0 or not len(samples) or not len(corners):
        return [], owner
    used, corners = np.unique(corners, return_inverse=True)
    corners = corners.reshape(-1, 3)
    moved = np.stack([mmd.skin_vertices(model, skin)[used] for skin in samples], axis=1)     # (V, F, 3)
    points = vertices[used][corners]
    errors = np.zeros(len(corners))
    for start in range(0, len(corners), 4096):
        part = slice(start, start + 4096)
        skins = np.swapaxes(samples[:, owner[part]], 0, 1)
        rigid = np.einsum("tfij,tkj->tkfi", skins[..., :3, :3], points[part]) + skins[:, None, :, :3, 3]
        errors[part] = np.linalg.norm(rigid - moved[corners[part]], axis=3).max(axis=(1, 2))
    loose = np.flatnonzero(errors > tolerance)
    if not len(loose):
        return [], owner
    # ここからの三角形の番号は、loose の中の番号
    search = _Search(points[loose], moved[corners[loose]], samples[:, :, :3, :3], owner[loose])
    del moved, points
    fits: dict[int, tuple] = {}
    queue: list[tuple[float, int]] = []

    def add(members):
        number = len(fits) + len(done)
        found = search.fit(members)
        fits[number] = (members, *found)
        heapq.heappush(queue, (-float(found[0].max()), number))

    done: list[int] = []
    starts = [np.flatnonzero(search.owner == bone) for bone in np.unique(search.owner)]
    starts.sort(key=lambda members: -float(errors[loose[members]].max()))
    for members in starts[:limit]:             # 上限がボーンの数より少なければ、ずれの小さい所は固いまま
        add(members)
    while queue and len(fits) < limit and -queue[0][0] > tolerance:
        _worst, number = heapq.heappop(queue)
        members, found, _centre, _axes = fits[number]
        if len(members) < 2:
            continue
        del fits[number]
        done.append(number)
        for half in search.split(members, found):
            add(half)
    pieces, owner, calm = [], owner.copy(), calm_parents(model, parents)
    for members, _errors, centre, axes in sorted(fits.values(), key=lambda fit: int(fit[0].min())):
        near = search.strongest(members)
        piece = Piece(first_bone + len(pieces), calm[near], near, tuple(float(v) for v in centre), axes)
        owner[loose[members]] = piece.bone
        pieces.append(piece)
    return pieces, owner


def pose_pieces(model, skins: np.ndarray, corners: np.ndarray, owner: np.ndarray, pieces) -> tuple[np.ndarray, np.ndarray]:
    """コマごとのまとまりの変形: 固い部分 (F, P, 4, 4) と倍率 (F, P, 3)。

    固い部分は x → R · axes · (x − pivot) + 動いた中心。geometry の頂点は rest_corners で回してあるので、倍率はその前に掛ける。"""
    members = [np.unique(corners[owner == piece.bone]) for piece in pieces]
    used, vertex = np.unique(np.concatenate(members), return_inverse=True)
    counts = np.array([len(m) for m in members])
    starts = np.cumsum(counts) - counts
    group = np.repeat(np.arange(len(pieces)), counts)
    rest = np.asarray(model.positions, np.float64)[used][vertex]
    pivots = np.array([piece.pivot for piece in pieces])
    axes = np.array([piece.axes for piece in pieces])
    near = [piece.near for piece in pieces]
    p = rest - (np.add.reduceat(rest, starts, axis=0) / counts[:, None])[group]
    spread = np.add.reduceat(p[:, :, None] * p[:, None, :], starts, axis=0)
    shift = np.add.reduceat(rest, starts, axis=0) / counts[:, None] - pivots
    rigid = np.zeros((len(skins), len(pieces), 4, 4), np.asarray(skins).dtype)
    scales = np.empty((len(skins), len(pieces), 3), np.float32)

    def part(start):
        poses = np.asarray(skins[start:start + CHUNK], np.float64)
        moved = np.stack([mmd.skin_vertices(model, skin)[used] for skin in poses])[:, vertex]
        centre = np.add.reduceat(moved, starts, axis=1) / counts[None, :, None]
        moved -= centre[:, group]
        moment = np.stack([np.add.reduceat(moved * p[None, :, k, None], starts, axis=1) for k in range(3)], axis=-1)
        turned, scale, _axes = solve(moment, spread, poses[:, near, :3, :3], axes)
        # pivot は三角形の 3 点の平均で、頂点の平均 (centre) とは少し違う。pivot の行き先に直す
        at = centre - np.einsum("fpij,fpj,pkj,pk->fpi", turned, scale, axes, shift)
        rigid[start:start + CHUNK, :, :3, :3] = turned
        rigid[start:start + CHUNK, :, :3, 3] = at - np.einsum("fpij,pj->fpi", turned, pivots)
        scales[start:start + CHUNK] = scale

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(part, range(0, len(skins), CHUNK)))
    rigid[:, :, 3, 3] = 1.0
    return rigid, scales


def turn_corners(points: np.ndarray, owner: np.ndarray, pieces) -> np.ndarray:
    """geometry に入れる初期姿勢の三角形 (T, 3, 3): まとまりの三角形を、pivot の周りに axesᵀ で回したもの。"""
    if not pieces:
        return points
    first = pieces[0].bone
    out = np.array(points, np.float64)
    chosen = np.flatnonzero(owner >= first)
    number = owner[chosen] - first
    pivots = np.array([piece.pivot for piece in pieces])[number][:, None]
    axes = np.array([piece.axes for piece in pieces])[number]
    out[chosen] = (out[chosen] - pivots) @ axes + pivots
    return out


def _edge_numbers(corners: np.ndarray, positions: np.ndarray) -> np.ndarray:
    """三角形の辺の番号 (T * 3,)。辺 i は頂点 i の向かい (頂点 i + 1 と i + 2 の間)。両端の位置が同じ辺は同じ番号。"""
    _unique, place = np.unique(np.round(positions, 5), axis=0, return_inverse=True)
    place = place.reshape(-1)[corners]
    ends = np.sort(np.stack([np.roll(place, -1, axis=1), np.roll(place, -2, axis=1)], axis=2), axis=2).reshape(-1, 2)
    return np.unique(ends, axis=0, return_inverse=True)[1].reshape(-1)


def lining(corners: np.ndarray, positions: np.ndarray, material: np.ndarray, normals: np.ndarray) -> np.ndarray:
    """裏地 (内を向いた布) の三角形か (T,)。同じ材質で続いている面ごとに、面の向きが中心を向いているかで決める。

    MMD は裏地を内からだけ描くが、ゲームの板は両面が見える。表地と同じ材質の裏地は見分けない (色も同じことが多い)。"""
    points = positions[corners]
    face = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    if (face * normals[corners].sum(axis=1)).sum() < 0:      # 頂点の回り方が逆のモデル
        face = -face
    area = np.linalg.norm(face, axis=1)
    unit = face / np.maximum(area, 1e-12)[:, None]
    edge = _edge_numbers(corners, positions)
    order = np.argsort(edge, kind="stable")
    triangle = order // 3
    group = np.arange(len(corners))

    def root(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for step in (1, 2, 3):      # 1 つの辺に 3 枚以上あるときも、間に反対向きの面をはさんでつなぐ
        near = np.flatnonzero(edge[order][step:] == edge[order][:-step])
        a, b = triangle[near], triangle[near + step]
        joined = (material[a] == material[b]) & ((unit[a] * unit[b]).sum(axis=1) > FOLD_COSINE)
        for i, j in zip(a[joined].tolist(), b[joined].tolist()):
            group[root(i)] = root(j)
    sheet = np.unique([root(i) for i in range(len(corners))], return_inverse=True)[1].reshape(-1)
    middle = points.mean(axis=1)
    weight = np.maximum(np.bincount(sheet, area), 1e-12)
    centre = np.stack([np.bincount(sheet, area * middle[:, k]) for k in range(3)], axis=1) / weight[:, None]
    away = middle - centre[sheet]
    facing = np.bincount(sheet, (face * away).sum(axis=1))
    most = np.bincount(sheet, area * np.linalg.norm(away, axis=1))
    return (facing < LINING_FACING * np.maximum(most, 1e-12))[sheet]


def seam_growth(corners: np.ndarray, positions: np.ndarray, owner: np.ndarray, width: float,
                still: np.ndarray | None = None) -> np.ndarray:
    """継ぎ目を隠すために三角形を広げる行列 (T, 3, 3)。行は広げた三角形の頂点の、元の三角形での重心座標。

    隣の三角形 (辺の両端の位置が同じもの) と載るボーンが違う辺だけを、width (positions の単位) 外へ動かす。踊りの間に
    ボーンどうしが少しずれても、両側が重なっているので隙間が見えない。布の端 (隣の無い辺) は動かさない。細い三角形では
    高さの GROW_LIMIT 倍まで。still (T,) が真の三角形 (裏地) は動かさない。広げると、表地の外へはみ出して裏の色の線になる。"""
    points = positions[corners]
    edge = _edge_numbers(corners, positions)
    owners = np.repeat(owner, 3)
    low = np.full(edge.max(initial=-1) + 1, np.iinfo(np.int64).max)
    high = np.full(len(low), -1, np.int64)
    np.minimum.at(low, edge, owners)
    np.maximum.at(high, edge, owners)
    seam = (low != high)[edge].reshape(-1, 3)
    if still is not None:
        seam &= ~still[:, None]
    sides = np.linalg.norm(np.roll(points, -1, axis=1) - np.roll(points, -2, axis=1), axis=2)
    area = np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1)
    grow = np.where(seam, np.minimum(width * sides / np.maximum(area, 1e-12)[:, None], GROW_LIMIT), 0.0)
    out = -np.repeat(grow[:, None], 3, axis=1)
    index = np.arange(3)
    out[:, index, index] = 1 + grow.sum(axis=1, keepdims=True) - grow
    return out
