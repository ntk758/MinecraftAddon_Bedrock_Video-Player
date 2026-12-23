"""三角形の人物の骨組み: PMX の三角形をそのまま部品に載せ、動かないボーンを親にまとめ、関節に中間のボーンを足す。

docs/superpowers/specs/2026-12-05-mmd-mesh-figure-design.md の 1 章。今の人物 (image_mode/rig.py) と同じ格子 (RestGrid)
を、ボクセルを作らずに座標の枠としてだけ使う。これで rig_placing・bone_pivot・rig_anim の Motion がそのまま使える。

- 三角形のボーン: rig.triangle_bones の (一番強いボーン, 関節の相手)。まとめた先 (target) に直して載せる
- 動かないボーンを親にまとめる: rig.MotionCheck を三角形の頂点の箱で使う (今の人物はボクセルの箱)
- 関節の中間のボーン: 一番強いボーンと関節の相手が親子なら、その三角形は親子の組の中間のボーン (Joint) に載せる。
  中間のボーンは子の初期位置に置き、親から見た子の変形の半分 (回転は単位との球面の補間 0.5、移動も半分) で動く。
  これは伸び縮みするまとまりを使わないとき (pieces = 0) だけ
- 伸び縮みするまとまり: 固いボーンに載せるとずれる三角形 (スカート・髪・袖など) は、まとまりごとのボーンに載せ、回転と
  軸ごとの倍率を MMD の頂点の位置へ合わせる (image_mode/rig_stretch.py)
- 使わない三角形: 面積 0 (mesh_geom.triangle_frame が平面を作れない) と、材質の diffuse のアルファが 0 (隠しの材質)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
from PIL import Image

from image_mode import mesh_geom, planes, rig, rig_face, rig_stretch
from mvcodec import mmd, mmd_render

# 隠しの材質とみなす diffuse のアルファ (rig.surface_voxels と同じ)
HIDDEN_ALPHA = 0.01
# テクスチャのシートの大きさ (1 辺の画素) の選択肢と既定
MESH_SHEETS = (1024, 2048, 4096)
DEFAULT_MESH_SHEET = 2048
# 細かさの二分探索の回数
DENSITY_STEPS = 20
# 書き出し方: 回した板 (cube) か、poly_mesh か
WRITERS = ("plates", "polymesh")
# poly_mesh の決まり (実機の試験用のアドオン (scripts/make_mesh_test_pack.py) の 2 回目、2026-12-05。
# docs/research/mmd_mesh_runtime_2026-12.md): positions は全体の座標 ("model"。ボーンの pivot からの座標にすると、
# pivot の分だけ下にずれて見えなくなった)。uvs は normalized_uvs が false でも 0〜1 として読まれたので 0〜1 で書き、
# v は上向き (1 - 行 / 高さ。範囲の外の値が右上の端に寄ったことからの推測)
POLY_SPACE = "model"
# 三角形の縁を広げる幅 (画素)。隣の三角形との間に隙間が見えないように、画素の中心が三角形の外でもこの距離までは塗る
EDGE_GROW = 0.5
# まとまりを使う人物の三角形の、細かさの下限 (人物の高さあたりのテクセル。シートに入る範囲で)。元のテクスチャが粗い所でも、
# 透明で切り抜く輪郭が階段に見えないように
OUTLINE_TEXELS = 600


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
    pieces: tuple[rig_stretch.Piece, ...] = ()     # 伸び縮みするまとまり (joints とどちらか片方だけ)
    lining: np.ndarray | None = None               # 裏地の三角形か (pieces があるときだけ。rig_stretch.lining)

    def part_points(self, bone: int, surface_only: bool = True) -> np.ndarray:
        """部品 bone の三角形の頂点 (ボクセルの座標 (M, 3))。surface_only は今の人物と同じ形のためだけ (三角形は全部表面)。"""
        chosen = self.owner == bone
        points = rig_stretch.turn_corners(self.vertices[self.face_vertices[chosen]], self.owner[chosen], self.pieces)
        return self.grid.to_voxel(points.reshape(-1, 3))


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
                   margin: int = 2, pieces: int = rig_stretch.DEFAULT_PIECES) -> MeshRig:
    """MMD のモデル (と踊り) から、三角形の部品とボーンを決める。引数は rig.build_rig と同じ意味 (voxels は座標の枠の
    細かさだけで、ボクセルは作らない。tolerance はまとめてよいずれ (ボクセル))。
    pieces は伸び縮みするまとまりの数の上限。0 なら使わず、joints が真のとき関節の中間のボーンを作る。"""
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
    samples = []
    motions = list(motions)
    if posed is not None or motions:
        points = vertices[faces[used]].reshape(-1, 3)
        check = rig.MotionCheck(parent, rig.subtree_boxes_of(parent, np.repeat(dominant, 3), points, needed))
        if posed is not None:
            for skins in posed:
                for skin in skins:
                    check.add(np.asarray(skin, np.float64))
            samples = [skin for skins in posed for skin in _evenly(skins, rig_stretch.PIECE_SAMPLES // len(posed))]
        else:
            frames = [(tracks, f) for tracks in motions for f in rig.motion_frames(tracks, check_rate)]
            for number, (tracks, frame) in enumerate(frames):
                samples.append(poser.pose(tracks, frame))
                check.add(samples[-1])
                if progress:
                    progress(number + 1, len(frames))
        samples = _evenly(samples, rig_stretch.PIECE_SAMPLES)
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
    found: list[rig_stretch.Piece] = []
    if pieces > 0:
        found, owner = rig_stretch.find_pieces(model, faces[used], owner, np.array(samples), len(parent),
                                               parents=parents, limit=pieces)
        holding = set()         # 三角形かまとまりを載せているボーンと、その先祖。ほかは動きを書いても見えないので外す
        for bone in {*owner[owner < len(parent)].tolist(), *(piece.parent for piece in found)}:
            while bone >= 0 and bone not in holding:
                holding.add(bone)
                bone = parents[bone]
        kept = [b for b in kept if b in holding]
        parents = {b: parents[b] for b in kept} | {piece.bone: piece.parent for piece in found}
    elif joints:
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

    lining = None
    if found and getattr(model, "normals", None) is not None:
        lining = rig_stretch.lining(faces[used], vertices, _face_materials(model)[used], np.asarray(model.normals, np.float64))
    rest = np.asarray(poser.rest, np.float64)
    if joint_list:
        rest = np.concatenate([rest, rest[[j.child for j in joint_list]]])
    if found:
        rest = np.concatenate([rest, [piece.pivot for piece in found]])
    names = (list(poser.names) + [f"{poser.names[j.parent]}~{poser.names[j.child]}" for j in joint_list]
             + [f"{poser.names[piece.near]}+{piece.bone - len(parent)}" for piece in found])
    return MeshRig(grid, kept + [part.bone for part in (*joint_list, *found)], parents, target, used, owner, faces[used],
                   rest, tuple(joint_list), vertices, names, checked,
                   {"degenerate": int(flat.sum()), "hidden": int(hidden.sum())}, pieces=tuple(found), lining=lining)


def _evenly(items, limit: int) -> list:
    """並びから等間隔に、多くても limit 個 (最初と最後を含む)。"""
    picks = np.unique(np.linspace(0, len(items) - 1, min(len(items), max(2, limit))).round().astype(np.int64))
    return [items[i] for i in picks]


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
    skins = np.asarray(skins)
    if not mesh.joints:
        return skins
    frames = len(skins)
    out = [skins]
    for joint in mesh.joints:
        s_p = skins[:, joint.parent].astype(np.float64)
        r = np.linalg.inv(s_p) @ skins[:, joint.child].astype(np.float64)
        c0 = mesh.rest_positions[joint.bone]
        q = r[:, :3, :3]
        t = np.einsum("fij,j->fi", q, c0) + r[:, :3, 3] - c0
        quat = _quaternions(q)
        quat[:, 0] += 1.0           # 単位との slerp 0.5 = (1 + q) を正規化 (w ≥ 0 なので 0 にならない)
        half = _matrices(quat / np.linalg.norm(quat, axis=1, keepdims=True))
        h = np.tile(np.eye(4), (frames, 1, 1))
        h[:, :3, :3] = half
        h[:, :3, 3] = c0 + t / 2 - np.einsum("fij,j->fi", half, c0)
        out.append((s_p @ h)[:, None].astype(skins.dtype))   # 姿勢の配列と同じ型 (pose_song は float32)
    return np.concatenate(out, axis=1)


def pose_parts(skins: np.ndarray, mesh: MeshRig, model) -> tuple[np.ndarray, np.ndarray | None]:
    """ボーンの変形 (F, B, 4, 4) に仮想のボーンの変形を足したもの (F, B + J か P, 4, 4) と、伸び縮みするまとまりの倍率
    (F, P, 3。まとまりを使っていなければ None)。"""
    if not mesh.pieces:
        return extend_skins(skins, mesh), None
    rigid, scales = rig_stretch.pose_pieces(model, skins, mesh.face_vertices, mesh.owner, mesh.pieces)
    return np.concatenate([skins, rigid], axis=1), scales


def rest_corners(mesh: MeshRig) -> np.ndarray:
    """geometry に入れる、三角形の 3 点の初期の位置 (T, 3, 3。MMD)。まとまりの三角形は倍率の軸に合わせて回してある。"""
    return rig_stretch.turn_corners(mesh.vertices[mesh.face_vertices], mesh.owner, mesh.pieces)


def seam_growth(mesh: MeshRig) -> np.ndarray:
    """三角形を継ぎ目の側へ広げる行列 (T, 3, 3。rig_stretch.seam_growth)。まとまりを使わない人物は広げない。"""
    if not mesh.pieces:
        return np.broadcast_to(np.eye(3), (len(mesh.faces), 3, 3))
    height = float(np.ptp(mesh.vertices[:, 1]))
    return rig_stretch.seam_growth(mesh.face_vertices, mesh.vertices, mesh.owner, rig_stretch.SEAM_WIDTH * height,
                                   still=mesh.lining)


def posed_vertices(mesh: MeshRig, skin_ext: np.ndarray, scales: np.ndarray | None = None) -> np.ndarray:
    """pose_parts の 1 フレーム (変形 (B + J か P, 4, 4) と倍率 (P, 3)) で動かした三角形の 3 点 (T, 3, 3。MMD)。"""
    m = np.asarray(skin_ext, np.float64)[mesh.owner]
    points = rest_corners(mesh)
    if scales is not None:
        chosen = np.flatnonzero(mesh.owner >= mesh.pieces[0].bone)
        pivots = mesh.rest_positions[mesh.owner[chosen]][:, None]
        points[chosen] = pivots + (points[chosen] - pivots) * scales[mesh.owner[chosen] - mesh.pieces[0].bone][:, None]
    return np.einsum("tij,tkj->tki", m[:, :3, :3], points) + m[:, None, :3, 3]


@dataclass
class MeshSheet:
    """三角形のテクスチャのシート (1 枚)。density は決まった細かさ (MMD 1 単位あたりのテクセル)。frames・texels
    (三角形ごとの geometry 1 単位あたりのテクセル)・pixels (三角形の 3 点の画像の中の座標。frame.order の順)・places
    (三角形の画像の左上) は、どれも rig.faces と同じ順で、その後に表情の差し替えの三角形 (場所ごと・状態ごと・patch.faces の順)。
    normals は三角形の 3 頂点の法線 (T, 3, 3。MMD の座標、元の頂点の順。poly_mesh が使う)。"""
    image: Image.Image
    size: tuple[int, int]
    density: float
    frames: list
    texels: np.ndarray
    pixels: list
    places: list
    normals: np.ndarray | None = None


def _texture_caps(model, scene: mmd_render.Scene, faces: np.ndarray, face_vertices: np.ndarray) -> np.ndarray:
    """三角形ごとの細かさの上限 (MMD 1 単位あたりのテクセル) = sqrt(UV の面積 (テクスチャの画素) / 面の面積)。
    テクスチャが無い (読めない) 材質と、UV の面積が 0 の三角形は上限なし (inf)。"""
    caps = np.full(len(faces), np.inf)
    points = np.asarray(model.positions, np.float64)[face_vertices]
    area = 0.5 * np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1)
    uv = np.asarray(model.uvs, np.float64)[face_vertices]
    a, b = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    uv_area = 0.5 * np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    material = scene.face_material[faces]
    for m in np.unique(material):
        texture = scene.material_texture[m]
        if texture is None:
            continue
        sel = (material == m) & (uv_area > 0) & (area > 0)
        caps[sel] = np.sqrt(uv_area[sel] * texture.shape[0] * texture.shape[1] / area[sel])
    return caps


def _sizes(lengths: np.ndarray, heights: np.ndarray, caps: np.ndarray, density: float, unit: float):
    """三角形ごとの geometry 1 単位あたりのテクセルと、画像の大きさ [(幅, 高さ)] (mesh_geom.triangle_pixels と同じ丸め)。"""
    texels = np.minimum(density, caps) / unit
    widths = np.maximum(1, np.ceil(lengths * texels - 1e-9)).astype(np.int64)
    tall = np.maximum(1, np.ceil(heights * texels - 1e-9)).astype(np.int64)
    return texels, list(zip(widths.tolist(), tall.tolist()))


def _choose_density(frames, caps, unit: float, sheet: int, gutter: int, count: int):
    """シートに入る一番大きな細かさ (MMD 1 単位あたりのテクセル) と、そのときの (細かさ, テクセル, 大きさ, 詰め方)。"""
    lengths = np.array([frame.length for frame in frames])
    heights = np.array([frame.height for frame in frames])

    def fits(density):
        texels, sizes = _sizes(lengths, heights, caps, density, unit)
        packed = planes._shelf_pack(sizes, sheet, gutter)
        return None if packed is None else (density, texels, sizes, packed)

    low = fits(1e-6 * unit / max(float(lengths.max()), 1e-9))       # どの三角形も 1×1
    if low is None:
        raise planes.SheetOverflow(f"三角形 {count} 個が、1 つ 1 画素でもシート ({sheet}x{sheet}) に入りません。"
                                   "シートを大きくするか (--mesh-sheet)、モデルを軽くしてください")
    finite = caps[np.isfinite(caps)]
    top = float(finite.max()) if len(finite) == len(caps) else math.inf
    best = low
    high = low[0]
    while True:   # 入らなくなるか、どの三角形も上限に届くまで倍にする
        high *= 2
        if high >= top:
            found = fits(top)
            if found is not None:
                return found
            break
        found = fits(high)
        if found is None:
            break
        best = found
    lo, hi = best[0], high
    for _ in range(DENSITY_STEPS):
        mid = math.sqrt(lo * hi)
        found = fits(mid)
        if found is None:
            hi = mid
        else:
            best, lo = found, mid
    return best


def mesh_sheet(mesh: MeshRig, model, base_dir, points_geo: np.ndarray, unit: float, *, sheet: int = DEFAULT_MESH_SHEET,
               shade: bool = True, gutter: int = 1, log=print, patch_points=()) -> MeshSheet:
    """三角形ごとの画像を 1 枚のシートに詰める。細かさはシートに入る一番大きな値 (三角形ごとに、元のテクスチャより
    細かくしない)。points_geo は geometry の座標の三角形 (T, 3, 3。triangle_points_geo)、unit は MMD 1 単位あたりの
    geometry の単位。patch_points は表情の差し替えの三角形の geometry の座標 (patch_points_geo。場所ごと・状態ごと)。
    色は mmd_render.bake_colours (初期姿勢の法線)。三角形の外の画素はアルファ 0 (縁は EDGE_GROW 画素だけ広げる)。"""
    log = log or (lambda _message: None)
    scene = mmd_render.Scene(model, base_dir, log=log)
    faces_all = [mesh.faces]
    corners_all = [mesh.face_vertices]
    mmd_all = [mesh.vertices[mesh.face_vertices]]
    geo_all = [np.asarray(points_geo, np.float64).reshape(-1, 3, 3)]
    for patch, states in zip(mesh.patches, patch_points):
        corners = np.asarray(model.faces, np.int64)[patch.faces]
        for vertices, points in zip(patch.states, states):
            faces_all.append(patch.faces)
            corners_all.append(corners)
            mmd_all.append(np.asarray(vertices, np.float64)[corners])
            geo_all.append(np.asarray(points, np.float64).reshape(-1, 3, 3))
    faces = np.concatenate(faces_all)
    corners = np.concatenate(corners_all)
    triangles_mmd = np.concatenate(mmd_all)
    geo = np.concatenate(geo_all)
    frames = [mesh_geom.triangle_frame(points) for points in geo]
    if any(frame is None for frame in frames):
        raise ValueError("平面を作れない三角形があります (build_mesh_rig で飛ばすはずの三角形)")
    caps = _texture_caps(model, scene, faces, corners)
    if mesh.pieces:
        caps = np.maximum(caps, OUTLINE_TEXELS / rig.rest_height(model))
    density, texels, sizes, (positions, used) = _choose_density(frames, caps, unit, sheet, gutter, len(faces))
    pixels = [mesh_geom.triangle_pixels(frame, texel)[0] for frame, texel in zip(frames, texels)]
    log(f"三角形のシート: {used[0]}x{used[1]} 画素、細かさ {density:.2f} テクセル / MMD 単位 "
        f"(人物の高さ {density * rig.rest_height(model):.0f} テクセル)")

    normals_v = getattr(model, "normals", None)
    if normals_v is not None and np.abs(np.asarray(normals_v)).sum() > 0:
        vertex_normals = np.asarray(normals_v, np.float64)[corners]
    else:   # 法線の無いモデルは面の向き
        flat = np.cross(triangles_mmd[:, 1] - triangles_mmd[:, 0], triangles_mmd[:, 2] - triangles_mmd[:, 0])
        vertex_normals = np.repeat(flat[:, None], 3, axis=1)
    vertex_normals = vertex_normals / np.maximum(np.linalg.norm(vertex_normals, axis=2, keepdims=True), 1e-12)

    width, height = max(1, used[0]), max(1, used[1])
    canvas = np.zeros((height, width, 4), np.uint8)
    widths = np.array([s[0] for s in sizes], np.int64)
    heights = np.array([s[1] for s in sizes], np.int64)
    counts = widths * heights
    tri = np.repeat(np.arange(len(sizes)), counts)
    local = np.arange(counts.sum()) - np.repeat(np.cumsum(counts) - counts, counts)
    xs = local % widths[tri]
    ys = local // widths[tri]
    centre = np.stack([xs + 0.5, ys + 0.5], axis=1)
    weights, distance = _barycentric(np.stack(pixels)[tri], centre)
    keep = distance >= -EDGE_GROW
    tri, xs, ys, weights = tri[keep], xs[keep], ys[keep], weights[keep]
    weights = np.clip(weights, 0.0, None)
    weights /= np.maximum(weights.sum(axis=1, keepdims=True), 1e-12)
    orders = np.array([frame.order for frame in frames], np.int64)     # 画像の 3 点 → 元の頂点
    bary = np.zeros_like(weights)
    np.put_along_axis(bary, orders[tri], weights, axis=1)
    if mesh.pieces:     # 広げた三角形の中の位置 → 元の三角形での位置 (広げた所は縁の色)
        parts = np.flatnonzero(tri < len(mesh.faces))
        bary[parts] = np.clip(np.einsum("nk,nkj->nj", bary[parts], seam_growth(mesh)[tri[parts]]), 0.0, None)
        bary[parts] /= bary[parts].sum(axis=1, keepdims=True)
    normals = np.einsum("nk,nkj->nj", bary, vertex_normals[tri])
    colour, alpha = mmd_render.bake_colours(scene, faces[tri], bary, normals, shade=shade)
    rgba = np.round(np.clip(np.concatenate([colour, alpha[:, None]], axis=1), 0, 1) * 255).astype(np.uint8)
    rgba[:, 3] = np.where(rgba[:, 3] >= 128, 255, 0)                  # 透けない材質の板 (アルファは 0 か 255)
    starts = np.array(positions, np.int64)
    canvas[starts[tri, 1] + ys, starts[tri, 0] + xs] = rgba
    if gutter:
        _fill_gutters(canvas, starts, widths, heights, gutter)
    places = [planes.Placement(0, int(x), int(y)) for x, y in positions]
    return MeshSheet(Image.fromarray(canvas, "RGBA"), (width, height), float(density), frames, texels, pixels, places,
                     vertex_normals)


def _barycentric(corners: np.ndarray, points: np.ndarray):
    """2D の三角形 corners (N, 3, 2) での点 points (N, 2) の重心座標 (N, 3) と、3 辺までの内側を正とする距離の最小 (N,)。"""
    a, b, c = corners[:, 0], corners[:, 1], corners[:, 2]

    def cross(u, v):
        return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]

    area = cross(b - a, c - a)
    sign = np.where(area < 0, -1.0, 1.0)
    w0 = cross(c - b, points - b) * sign
    w1 = cross(a - c, points - c) * sign
    w2 = cross(b - a, points - a) * sign
    total = np.maximum(np.abs(area), 1e-12)
    lengths = np.stack([np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1), np.linalg.norm(b - a, axis=1)], axis=1)
    distance = (np.stack([w0, w1, w2], axis=1) / np.maximum(lengths, 1e-12)).min(axis=1)
    return np.stack([w0, w1, w2], axis=1) / total[:, None], distance


def _fill_gutters(canvas: np.ndarray, starts: np.ndarray, widths: np.ndarray, heights: np.ndarray, gutter: int) -> None:
    """三角形の画像の周りの gutter 画素を、端の画素の繰り返しで埋める (planes._blit_with_gutter と同じ)。"""
    for (x, y), w, h in zip(starts.tolist(), widths.tolist(), heights.tolist()):
        block = canvas[y:y + h, x:x + w]
        canvas[y - gutter:y + h + gutter, x - gutter:x + w + gutter] = np.pad(
            block, ((gutter, gutter), (gutter, gutter), (0, 0)), mode="edge")


@dataclass(frozen=True)
class MeshFacePatch:
    """顔の場所 1 つの差し替え (三角形)。bone は載せるボーン (MeshRig.bones の 1 つ)、weights は状態ごとのモーフの重み
    (S, m)、states は状態ごとの頂点 (V, 3。MMD の初期姿勢にモーフを足したもの)、faces はこの場所の三角形の PMX の番号
    (部品から抜いたもの)、labels はアニメーションのコマごとの状態の番号。rig_anim.build_animation は states の長さと
    labels を使う (rig_face.FacePatch と同じ名前)。"""
    bone: int
    morphs: list
    weights: np.ndarray
    states: list
    faces: np.ndarray
    labels: np.ndarray
    corners: np.ndarray | None = None    # faces の 3 頂点の番号 (N, 3)


def _without_triangles(mesh: MeshRig, taken: np.ndarray) -> MeshRig:
    """taken (T,) の三角形を抜いた MeshRig。三角形の無くなったまとまりは外し、残りの番号を詰める (動きは三角形から決めるので、
    空のまとまりは計算できない)。"""
    keep = ~taken
    owner = mesh.owner[keep]
    lining = None if mesh.lining is None else mesh.lining[keep]
    mesh = replace(mesh, faces=mesh.faces[keep], owner=owner, face_vertices=mesh.face_vertices[keep], lining=lining)
    left = [piece for piece in mesh.pieces if (owner == piece.bone).any()]
    if len(left) == len(mesh.pieces):
        return mesh
    first = mesh.pieces[0].bone
    old = [piece.bone for piece in left]
    number = np.arange(len(mesh.names))
    number[old] = np.arange(first, first + len(left))
    rows = [*range(first), *old]
    pieces = tuple(replace(piece, bone=first + k) for k, piece in enumerate(left))
    bones = [bone for bone in mesh.bones if bone < first]
    return replace(mesh, owner=number[owner], bones=bones + [piece.bone for piece in pieces],
                   parents={bone: mesh.parents[bone] for bone in bones} | {piece.bone: piece.parent for piece in pieces},
                   rest_positions=mesh.rest_positions[rows], names=[mesh.names[row] for row in rows], pieces=pieces)


def build_mesh_patches(mesh: MeshRig, model, morph_tracks: dict, frames, *, states: int = rig_face.DEFAULT_STATES,
                       log=print) -> MeshRig:
    """表情の差し替えを作り、部品からその場所の三角形を抜いた MeshRig を返す (rig_face.build_patches と同じ考え方。
    場所の決め方・状態のまとめ方は rig_face の関数をそのまま使う)。表情のキーが無い・使われる頂点モーフが無いときは、
    mesh をそのまま返す。frames はアニメーションのコマの MMD のフレーム番号。"""
    if not morph_tracks:
        return mesh
    morphs, table = rig_face.vertex_morph_weights(model, rig_face.frame_weights(morph_tracks, frames))
    if not morphs:
        return mesh
    log = log or (lambda _message: None)
    grid = mesh.grid
    rest = np.asarray(model.positions, np.float64)
    taken = np.zeros(len(mesh.faces), bool)
    patches = []
    for group in rig_face.face_regions(model, grid, morphs):
        names = [model.morphs[morphs[i]]["name"] for i in group]
        boxes = [rig_face._morph_box(model, grid, morphs[i]) for i in group]
        box = (np.min([b[0] for b in boxes], axis=0) - rig_face.MARGIN,
               np.max([b[1] for b in boxes], axis=0) + rig_face.MARGIN)
        region = rig_face._region_faces(model, grid, [morphs[i] for i in group], box)
        chosen = region[mesh.faces] & ~taken
        if not chosen.any():
            continue
        centres, labels = rig_face.quantize(table[:, group], states)
        state_vertices = []
        for centre in centres:
            vertices = rest.copy()
            for j, i in enumerate(group):
                m = model.morphs[morphs[i]]
                np.add.at(vertices, m["vertices"], np.asarray(m["offsets"], np.float64) * centre[j])
            state_vertices.append(vertices)
        # 載せるボーン: 抜いた三角形のボーンの多数決
        values, counts = np.unique(mesh.owner[chosen], return_counts=True)
        bone = int(values[np.argmax(counts)])
        bone = next((piece.parent for piece in mesh.pieces if piece.bone == bone), bone)   # まとまりは伸び縮みするので親へ
        if bone not in mesh.parents:
            bone = mesh.bones[0]
        taken |= chosen
        patches.append(MeshFacePatch(bone, names, centres, state_vertices, mesh.faces[chosen].copy(), labels,
                                     mesh.face_vertices[chosen].copy()))
        log(f"表情: 顔の場所 {len(patches)} ({', '.join(names[:6])}{' など' if len(names) > 6 else ''}) を "
            f"{len(centres)} 通りの差し替えにしました (三角形 {int(chosen.sum())} 個)")
    if not patches:
        return mesh
    return replace(_without_triangles(mesh, taken), patches=tuple(patches))


# --- 書き出し ---

def _rest_range(mesh: MeshRig) -> tuple[np.ndarray, np.ndarray]:
    """使う三角形の頂点の、ボクセルの座標の範囲 (最小, 最大)。"""
    points = mesh.grid.to_voxel(mesh.vertices[mesh.face_vertices].reshape(-1, 3))
    return points.min(axis=0), points.max(axis=0)


def mesh_placing(mesh: MeshRig, figure_blocks: float, extent=None) -> planes.Placing:
    """rig.rig_placing と同じ置き方 (初期姿勢の高さを figure_blocks ブロック、水平の中心を原点、MMD の床を y = 0)。
    初期姿勢の範囲は、三角形の頂点のボクセルの座標の最小・最大。"""
    scale = 16 * figure_blocks / mesh.grid.height
    lo, hi = (np.asarray(extent[0]), np.asarray(extent[1])) if extent is not None else _rest_range(mesh)
    return planes.Placing(scale=scale, centre=((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2),
                          offset=(0.0, -mesh.grid.floor * scale, 0.0))


def _geo(voxels: np.ndarray, placing: planes.Placing, mapping: planes.FaceMapping) -> np.ndarray:
    """ボクセルの座標の点 (..., 3) → geometry の座標 (planes.model_point を配列で)。"""
    voxels = np.asarray(voxels, np.float64)
    centres = (placing.centre[0], placing.centre[1], 0.0)
    out = np.zeros(voxels.shape)
    for vox_axis in range(3):
        model, sign = mapping.model_axis(vox_axis)
        out[..., model] = sign * (voxels[..., vox_axis] - centres[vox_axis]) * placing.scale + placing.offset[model]
    return out


def _geo_directions(vectors_mmd: np.ndarray, mapping: planes.FaceMapping) -> np.ndarray:
    """MMD の向き (..., 3) → geometry の軸の向き (長さ 1)。"""
    voxels = np.asarray(vectors_mmd, np.float64)[..., [0, 2, 1]]       # RestGrid.to_voxel と同じ入れ替え
    out = np.zeros(voxels.shape)
    for vox_axis in range(3):
        model, sign = mapping.model_axis(vox_axis)
        out[..., model] = sign * voxels[..., vox_axis]
    return out / np.maximum(np.linalg.norm(out, axis=-1, keepdims=True), 1e-12)


def triangle_points_geo(mesh: MeshRig, placing: planes.Placing,
                        mapping: planes.FaceMapping = planes.DEFAULT_MAPPING) -> np.ndarray:
    """部品の三角形 (rig.faces の順) の geometry の座標 (T, 3, 3)。継ぎ目の側へ広げてある (seam_growth)。"""
    return _geo(mesh.grid.to_voxel(seam_growth(mesh) @ rest_corners(mesh)), placing, mapping)


def patch_points_geo(mesh: MeshRig, placing: planes.Placing,
                     mapping: planes.FaceMapping = planes.DEFAULT_MAPPING) -> list:
    """表情の差し替えの三角形の geometry の座標 (場所ごと・状態ごとの (N, 3, 3))。"""
    out = []
    for patch in mesh.patches:
        corners = _patch_corners(mesh, patch)
        out.append([_geo(mesh.grid.to_voxel(np.asarray(vertices, np.float64)[corners]), placing, mapping)
                    for vertices in patch.states])
    return out


def _patch_corners(mesh: MeshRig, patch: MeshFacePatch) -> np.ndarray:
    """差し替えの三角形の 3 頂点の番号 (N, 3)。MeshRig は抜いた三角形の頂点の番号を持たないので、patch に持たせる。"""
    return patch.corners


def _frame_points(frame) -> np.ndarray:
    """板の平面 frame から、元の 3 点 (元の順。geometry の座標) を戻す。"""
    u, v = frame.axes[:, 0], frame.axes[:, 1]
    points = np.zeros((3, 3))
    points[frame.order[0]] = frame.origin
    points[frame.order[1]] = frame.origin + u * frame.length
    points[frame.order[2]] = frame.origin + u * frame.apex + v * frame.height
    return points


def _poly_mesh(indices, sheet: MeshSheet, mapping: planes.FaceMapping, pivot) -> dict:
    positions, normals, uvs, polys = [], [], [], []
    shift = np.asarray(pivot, np.float64) if POLY_SPACE == "bone" else np.zeros(3)
    for i in indices:
        frame, pixels, place = sheet.frames[i], sheet.pixels[i], sheet.places[i]
        points = _frame_points(frame) - shift
        normal = _geo_directions(sheet.normals[i], mapping)
        uv = np.zeros((3, 2))
        for k in range(3):
            uv[frame.order[k]] = pixels[k] + (place.x, place.y)
        uv = np.column_stack([uv[:, 0] / sheet.size[0], 1 - uv[:, 1] / sheet.size[1]])
        base = len(positions)
        positions += [[planes._num(v) for v in p] for p in points]
        normals += [[planes._num(v) for v in n] for n in normal]
        uvs += [[round(float(v), 7) for v in p] for p in uv]   # 0〜1 なので、4096 画素のシートでも 0.001 画素まで
        # 3 つ目の頂点を繰り返した 4 頂点 (実機で 3 頂点の poly は描かれなかった)
        polys.append([[base, base, base], [base + 1, base + 1, base + 1], [base + 2, base + 2, base + 2],
                      [base + 2, base + 2, base + 2]])
    return {"normalized_uvs": True, "positions": positions, "normals": normals, "uvs": uvs, "polys": polys}


def _shapes(indices, sheet: MeshSheet, writer: str, mapping, convention, pivot) -> dict:
    """ボーン 1 本に入れる三角形の形 ({"cubes": [...]} か {"poly_mesh": {...}})。"""
    indices = list(indices)
    if writer == "polymesh":
        return {"poly_mesh": _poly_mesh(indices, sheet, mapping, pivot)} if indices else {}
    cubes = []
    for i in indices:
        size = mesh_geom.triangle_pixels(sheet.frames[i], sheet.texels[i])[1]
        cubes.append(mesh_geom.plate_cube(sheet.frames[i], sheet.texels[i], size, sheet.places[i], convention))
    return {"cubes": cubes}


def mesh_figure_dict(mesh: MeshRig, sheet: MeshSheet, *, writer: str, placing: planes.Placing, movers=(), extent=None,
                     mapping: planes.FaceMapping = planes.DEFAULT_MAPPING,
                     convention: mesh_geom.RotationConvention = mesh_geom.DEFAULT_CONVENTION) -> dict:
    """三角形の人物の geometry のボーンとシート (rig.rig_figure と同じ形)。ボーンは b<番号> (仮想のボーンも)、
    表情の差し替えは e<場所>s<状態>。各ボーンの三角形は rig.faces の順。movers のボーンには移動のボーン m<番号> を足す。
    伸び縮みするまとまりの三角形は、倍率だけを受け持つ子のボーン s<番号> に入れる (回転と倍率を同じボーンに入れたときの
    順番に頼らない)。"""
    if writer not in WRITERS:
        raise ValueError(f"書き出し方は {' / '.join(WRITERS)} のどれかにしてください: {writer}")
    geometry_bones = []
    for bone in mesh.bones:
        entry = {"name": rig.bone_name(bone)}
        parent = mesh.parents[bone]
        pivot = rig.bone_pivot(mesh, bone, placing, mapping)
        if bone in movers:
            mover = {"name": f"m{bone}"}
            if parent >= 0:
                mover["parent"] = rig.bone_name(parent)
            mover["pivot"] = pivot
            geometry_bones.append(mover)
            entry["parent"] = mover["name"]
        elif parent >= 0:
            entry["parent"] = rig.bone_name(parent)
        entry["pivot"] = pivot
        if mesh.pieces and bone >= mesh.pieces[0].bone:
            geometry_bones.append(entry)
            entry = {"name": rig.scaler_name(bone), "parent": entry["name"], "pivot": pivot}
        entry.update(_shapes(np.flatnonzero(mesh.owner == bone), sheet, writer, mapping, convention, pivot))
        geometry_bones.append(entry)
    cursor = len(mesh.faces)
    for region, patch in enumerate(mesh.patches):
        pivot = rig.bone_pivot(mesh, patch.bone, placing, mapping)
        for state in range(len(patch.states)):
            indices = range(cursor, cursor + len(patch.faces))
            cursor += len(patch.faces)
            entry = {"name": f"e{region}s{state}", "parent": rig.bone_name(patch.bone), "pivot": pivot}
            entry.update(_shapes(indices, sheet, writer, mapping, convention, pivot))
            geometry_bones.append(entry)
    s = placing.scale / 16
    if extent is None:
        lo, hi = _rest_range(mesh)
        size_blocks = ((hi[0] - lo[0]) * s, (hi[1] - lo[1]) * s, mesh.grid.height * s)
    else:   # rig.rig_figure と同じ (範囲は外形の近似なので 1 ボクセルの余白を足す)
        lo, hi = np.asarray(extent[0]) - 1, np.asarray(extent[1]) + 1
        size_blocks = ((hi[0] - lo[0]) * s, (hi[1] - lo[1]) * s, max(mesh.grid.height * s, (hi[2] - mesh.grid.floor) * s))
    return {
        "frames": 1, "per_sheet": 1, "sheet_width": sheet.size[0], "sheet_height": sheet.size[1],
        "sheets": [sheet.image], "bones": geometry_bones, "quads": cursor,
        "size_blocks": tuple(round(float(v), 4) for v in size_blocks),
        "rig": {"placing": placing, "bones": list(mesh.bones), "parents": dict(mesh.parents)},
    }
