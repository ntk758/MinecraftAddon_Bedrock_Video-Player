"""三角形の人物の骨組み: PMX の三角形をそのまま部品に載せ、動かないボーンを親にまとめ、関節に中間のボーンを足す。

docs/superpowers/specs/2026-12-05-mmd-mesh-figure-design.md の 1 章。今の人物 (image_mode/rig.py) と同じ格子 (RestGrid)
を、ボクセルを作らずに座標の枠としてだけ使う。これで rig_placing・bone_pivot・rig_anim の Motion がそのまま使える。

- 三角形のボーン: rig.triangle_bones の (一番強いボーン, 関節の相手)。まとめた先 (target) に直して載せる
- 動かないボーンを親にまとめる: rig.MotionCheck を三角形の頂点の箱で使う (今の人物はボクセルの箱)
- 関節の中間のボーン: 一番強いボーンと関節の相手が親子なら、その三角形は親子の組の中間のボーン (Joint) に載せる。
  中間のボーンは子の初期位置に置き、親から見た子の変形の半分 (回転は単位との球面の補間 0.5、移動も半分) で動く
- 使わない三角形: 面積 0 (mesh_geom.triangle_frame が平面を作れない) と、材質の diffuse のアルファが 0 (隠しの材質)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from image_mode import mesh_geom, rig
from mvcodec import mmd

# 隠しの材質とみなす diffuse のアルファ (rig.surface_voxels と同じ)
HIDDEN_ALPHA = 0.01


@dataclass(frozen=True)
class Joint:
    """関節の中間のボーン。bone は仮想の番号 (PMX のボーンの数 + k)、parent と child は残したボーン (child の親は parent)。"""
    bone: int
    parent: int
    child: int


@dataclass(frozen=True)
class MeshRig:
    """三角形の人物の部品とボーン。bones は geometry に入れるボーン (残した PMX のボーン、その後に仮想のボーン。親が先)、
    parents はその親 (根は -1)、target は PMX のボーン → 受け持つボーン (rig.resolve_targets)。faces は使う三角形の
    PMX の番号、owner はその三角形を載せるボーン、face_vertices はその 3 つの頂点の番号。rest_positions は
    ボーンの初期位置 (MMD。仮想のボーンは子の位置)、vertices は初期姿勢の頂点 (MMD)。skipped は使わなかった三角形の数。"""
    grid: rig.RestGrid
    bones: list[int]
    parents: dict[int, int]
    target: dict[int, int]
    faces: np.ndarray
    owner: np.ndarray
    face_vertices: np.ndarray
    rest_positions: np.ndarray
    joints: tuple[Joint, ...]
    vertices: np.ndarray
    names: list[str]
    poses_checked: int
    skipped: dict[str, int]
    patches: tuple = ()

    def part_points(self, bone: int, surface_only: bool = True) -> np.ndarray:
        """部品 bone の三角形の頂点 (ボクセルの座標 (M, 3))。surface_only は今の人物と同じ形のためだけ (三角形は全部表面)。"""
        chosen = self.face_vertices[self.owner == bone].reshape(-1)
        return self.grid.to_voxel(self.vertices[chosen])


def _face_materials(model) -> np.ndarray:
    """三角形ごとの材質の番号。"""
    counts = [m["face_count"] // 3 for m in model.materials]
    out = np.repeat(np.arange(len(counts)), counts)
    if len(out) < len(model.faces):   # 材質に入らない残りの三角形 (壊れたファイル) は最後の材質に
        out = np.concatenate([out, np.full(len(model.faces) - len(out), max(len(counts) - 1, 0))])
    return out[:len(model.faces)]


def _flat(points: np.ndarray) -> np.ndarray:
    """三角形 (T, 3, 3) が平面を作れないか (mesh_geom.triangle_frame が None を返すのと同じ判定)。"""
    edges = np.stack([points[:, 1] - points[:, 0], points[:, 2] - points[:, 1], points[:, 0] - points[:, 2]], axis=1)
    longest = np.linalg.norm(edges, axis=2).max(axis=1)
    area2 = np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        height = np.where(longest > 0, area2 / longest, 0.0)
    return ~np.isfinite(longest) | ~np.isfinite(height) | (longest <= 0) | (height <= mesh_geom.FLAT_RATIO * longest)


def build_mesh_rig(model, motions=(), *, voxels: int = rig.DEFAULT_VOXELS, tolerance: float = rig.DEFAULT_TOLERANCE,
                   posed=None, joints: bool = True, progress=None, check_rate: float = rig.DEFAULT_CHECK_RATE,
                   margin: int = 2) -> MeshRig:
    """MMD のモデル (と踊り) から、三角形の部品とボーンを決める。引数は rig.build_rig と同じ意味 (voxels は座標の枠の
    細かさだけで、ボクセルは作らない。tolerance はまとめてよいずれ (ボクセル))。joints が偽なら中間のボーンを作らない。"""
    grid = rig.rest_grid(model, voxels, margin)
    poser = mmd.Poser(model)
    parent = poser.parent
    faces = np.asarray(model.faces, np.int64)
    vertices = np.asarray(model.positions, np.float64).copy()
    alphas = np.array([float(np.asarray(m["diffuse"], np.float64)[3]) for m in model.materials] or [1.0])
    hidden = alphas[_face_materials(model)] <= HIDDEN_ALPHA if len(faces) else np.zeros(0, bool)
    flat = _flat(vertices[faces]) if len(faces) else np.zeros(0, bool)
    flat &= ~hidden
    used = np.flatnonzero(~hidden & ~flat)
    if len(used) == 0:
        raise ValueError("モデルに見える三角形がありません")
    dominant, second = rig.triangle_bones(model)
    dominant, second = dominant[used], second[used]
    needed = rig.needed_bones_of(parent, dominant)

    errors = None
    checked = 0
    motions = list(motions)
    if posed is not None or motions:
        points = vertices[faces[used]].reshape(-1, 3)
        check = rig.MotionCheck(parent, rig.subtree_boxes_of(parent, np.repeat(dominant, 3), points, needed))
        if posed is not None:
            for skins in posed:
                for skin in skins:
                    check.add(np.asarray(skin, np.float64))
        else:
            frames = [(tracks, f) for tracks in motions for f in rig.motion_frames(tracks, check_rate)]
            for number, (tracks, frame) in enumerate(frames):
                check.add(poser.pose(tracks, frame))
                if progress:
                    progress(number + 1, len(frames))
        errors = check.errors()
        checked = check.poses
    else:   # 踊りが無ければ、どのボーンも動かないので全部まとめる (動かない人形)
        errors = {(bone, a): 0.0 for bone in needed for a in rig.ancestors(parent, bone)}
    target = rig.resolve_targets(parent, rig.choose_bones(parent, needed, errors, tolerance / grid.scale))
    parents = rig.kept_parents(parent, target)
    kept = [b for b in needed if b in parents]

    lookup = np.array([target.get(b, -1) for b in range(len(parent))], np.int64)
    owner = lookup[dominant]
    partner = np.where(second >= 0, lookup[np.maximum(second, 0)], -1)
    joint_list: list[Joint] = []
    if joints:
        pairs = {}
        for t, (d, s) in enumerate(zip(owner.tolist(), partner.tolist())):
            if s < 0 or s == d:
                continue
            if parents.get(d) == s:
                pair = (s, d)
            elif parents.get(s) == d:
                pair = (d, s)
            else:
                continue
            pairs.setdefault(pair, []).append(t)
        order = {b: i for i, b in enumerate(kept)}
        for k, pair in enumerate(sorted(pairs, key=lambda p: (order[p[1]], order[p[0]]))):
            joint = Joint(len(parent) + k, pair[0], pair[1])
            joint_list.append(joint)
            owner[pairs[pair]] = joint.bone
            parents[joint.bone] = joint.parent

    rest = np.asarray(poser.rest, np.float64)
    if joint_list:
        rest = np.concatenate([rest, rest[[j.child for j in joint_list]]])
    names = list(poser.names) + [f"{poser.names[j.parent]}~{poser.names[j.child]}" for j in joint_list]
    return MeshRig(grid, kept + [j.bone for j in joint_list], parents, target, used, owner, faces[used], rest,
                   tuple(joint_list), vertices, names, checked,
                   {"degenerate": int(flat.sum()), "hidden": int(hidden.sum())})


def _quaternions(m: np.ndarray) -> np.ndarray:
    """回転行列 (N, 3, 3) → 四元数 (N, 4。w, x, y, z、w ≥ 0)。一番大きい成分から求める (Shepperd の方法)。"""
    m00, m11, m22 = m[:, 0, 0], m[:, 1, 1], m[:, 2, 2]
    trace = m00 + m11 + m22
    pick = np.argmax(np.stack([trace, m00, m11, m22], axis=1), axis=1)
    big = np.sqrt(np.maximum(1 + np.stack([trace, m00 - m11 - m22, m11 - m00 - m22, m22 - m00 - m11], axis=1), 0)) / 2
    s = 4 * np.maximum(big[np.arange(len(m)), pick], 1e-12)
    a = m[:, 2, 1] - m[:, 1, 2]
    b = m[:, 0, 2] - m[:, 2, 0]
    c = m[:, 1, 0] - m[:, 0, 1]
    xy = m[:, 0, 1] + m[:, 1, 0]
    xz = m[:, 0, 2] + m[:, 2, 0]
    yz = m[:, 1, 2] + m[:, 2, 1]
    cases = np.stack([
        np.stack([big[:, 0], a / s, b / s, c / s], axis=1),
        np.stack([a / s, big[:, 1], xy / s, xz / s], axis=1),
        np.stack([b / s, xy / s, big[:, 2], yz / s], axis=1),
        np.stack([c / s, xz / s, yz / s, big[:, 3]], axis=1),
    ], axis=1)
    q = cases[np.arange(len(m)), pick]
    q *= np.where(q[:, :1] < 0, -1.0, 1.0)
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def _matrices(q: np.ndarray) -> np.ndarray:
    """四元数 (N, 4。w, x, y, z) → 回転行列 (N, 3, 3)。"""
    w, x, y, z = q.T
    return np.stack([
        np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], axis=1),
        np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], axis=1),
        np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], axis=1),
    ], axis=1)


def extend_skins(skins: np.ndarray, mesh: MeshRig) -> np.ndarray:
    """ボーンの変形 (F, B, 4, 4) に、中間のボーンの変形を足す (F, B + J, 4, 4)。

    親 p・子 c の組で R = inv(S_p) @ S_c (親から見た子の変形)。R x = Q (x − c0) + c0 + t (c0 は子の初期位置) と分け、
    H = T(c0 + t/2) · (Q の半分) · T(−c0)、中間のボーンは S_p @ H。"""
    skins = np.asarray(skins, np.float64)
    if not mesh.joints:
        return skins
    frames = len(skins)
    out = [skins]
    for joint in mesh.joints:
        s_p = skins[:, joint.parent]
        r = np.linalg.inv(s_p) @ skins[:, joint.child]
        c0 = mesh.rest_positions[joint.bone]
        q = r[:, :3, :3]
        t = np.einsum("fij,j->fi", q, c0) + r[:, :3, 3] - c0
        quat = _quaternions(q)
        quat[:, 0] += 1.0           # 単位との slerp 0.5 = (1 + q) を正規化 (w ≥ 0 なので 0 にならない)
        half = _matrices(quat / np.linalg.norm(quat, axis=1, keepdims=True))
        h = np.tile(np.eye(4), (frames, 1, 1))
        h[:, :3, :3] = half
        h[:, :3, 3] = c0 + t / 2 - np.einsum("fij,j->fi", half, c0)
        out.append((s_p @ h)[:, None])
    return np.concatenate(out, axis=1)


def posed_vertices(mesh: MeshRig, skin_ext: np.ndarray) -> np.ndarray:
    """部品の剛体の変形 (B + J, 4, 4。extend_skins の 1 フレーム) で動かした三角形の 3 点 (T, 3, 3。MMD)。"""
    m = np.asarray(skin_ext, np.float64)[mesh.owner]
    points = mesh.vertices[mesh.face_vertices]
    return np.einsum("tij,tkj->tki", m[:, :3, :3], points) + m[:, None, :3, 3]
