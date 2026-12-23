"""テスト用に、PMX (2.0) と VMD を一から書き出す (mvcodec/mmd.py のテスト用。実在のモデルは使わない)。

箱を組み合わせた簡単な人型: センター・下半身・上半身・頭・左右の腕とひじ・左右の足とひざと足首、両足の IK。
頭の前 (-Z) には目印の赤い箱 (顔) がある。「左ひざD」は左ひざの回転を付与で受け、左のすねの頂点はこれに付く。

extras=True (表情と物理のテスト用) のときは、さらに次を足す。
- 頭の後ろに垂れる髪: ボーン 髪1・髪2・髪3 (と先の 髪先)。物理で動く剛体 3 つが、頭の剛体からジョイントでつながる
- 体の当たり: 頭 (球)・上半身 (カプセル) の、ボーンに付いて動く剛体
- 表情: 頂点モーフ「あ」(顔の目印の下の辺を下げる = 口を開ける)・グループモーフ「にやり」(あ × 0.5)・
  ボーンモーフ「うなずき」(頭を前へ 30 度)

extra_morphs (uv_morph・material_morph・impulse_morph などで作ったモーフ) を渡すと、表情の最後に足す (材質は m0 から順に
BOXES の順。extras=False でも、モーフだけは書く)。extra_uv は頂点に付ける追加 UV の数 (0〜4)。何も渡さなければ、
これまでと同じバイト列になる。
"""
import struct

import numpy as np

# (名前, 位置, 親, 変形階層)
BONES = [
    ("センター", (0, 8, 0), -1, 0),
    ("下半身", (0, 10, 0), 0, 0),
    ("上半身", (0, 10, 0), 0, 0),
    ("頭", (0, 15, 0), 2, 0),
    ("左腕", (2, 14, 0), 2, 0),
    ("左ひじ", (5, 14, 0), 4, 0),
    ("右腕", (-2, 14, 0), 2, 0),
    ("右ひじ", (-5, 14, 0), 6, 0),
    ("左足", (1, 10, 0), 1, 0),
    ("左ひざ", (1, 5, 0), 8, 0),
    ("左足首", (1, 0.5, 0), 9, 0),
    ("右足", (-1, 10, 0), 1, 0),
    ("右ひざ", (-1, 5, 0), 11, 0),
    ("右足首", (-1, 0.5, 0), 12, 0),
    ("左足ＩＫ", (1, 0.5, 0), -1, 0),
    ("右足ＩＫ", (-1, 0.5, 0), -1, 0),
    ("左ひざD", (1, 5, 0), 8, 1),
]
# extras のときだけ足すボーン (頭の後ろ +Z に垂れる髪)
HAIR_BONES = [
    ("髪1", (0, 15.5, 1.4), "頭", 0),
    ("髪2", (0, 13.5, 1.4), "髪1", 0),
    ("髪3", (0, 11.5, 1.4), "髪2", 0),
    ("髪先", (0, 9.5, 1.4), "髪3", 0),
]
INDEX = {name: i for i, (name, *_rest) in enumerate(BONES)}
INDEX_ALL = {**INDEX, **{name: len(BONES) + i for i, (name, *_rest) in enumerate(HAIR_BONES)}}
# 膝は X 軸まわりにだけ、前へ (負の角度) 曲がる
KNEE_LIMIT = ((-3.14159, 0.0, 0.0), (-0.0087, 0.0, 0.0))

# (中心, 半分の大きさ, ボーン, 色)
BOXES = [
    ((0, 12, 0), (1.5, 2, 0.8), "上半身", (0.9, 0.9, 0.9)),
    ((0, 9, 0), (1.4, 1, 0.8), "下半身", (0.2, 0.3, 0.7)),
    ((0, 15.5, 0), (1, 1, 1), "頭", (1.0, 0.85, 0.7)),
    ((0, 15.6, -1.05), (0.6, 0.3, 0.1), "頭", (0.9, 0.1, 0.1)),  # 顔の目印 (正面 = -Z)
    ((3.5, 14, 0), (1.5, 0.4, 0.4), "左腕", (0.9, 0.9, 0.9)),
    ((6, 14, 0), (1, 0.35, 0.35), "左ひじ", (1.0, 0.85, 0.7)),
    ((-3.5, 14, 0), (1.5, 0.4, 0.4), "右腕", (0.9, 0.9, 0.9)),
    ((-6, 14, 0), (1, 0.35, 0.35), "右ひじ", (1.0, 0.85, 0.7)),
    ((1, 7.5, 0), (0.5, 2.5, 0.5), "左足", (0.1, 0.1, 0.1)),
    ((1, 2.75, 0), (0.45, 2.25, 0.45), "左ひざD", (0.1, 0.1, 0.1)),
    ((-1, 7.5, 0), (0.5, 2.5, 0.5), "右足", (0.1, 0.1, 0.1)),
    ((-1, 2.75, 0), (0.45, 2.25, 0.45), "右ひざ", (0.1, 0.1, 0.1)),
]
HAIR_BOXES = [
    ((0, 14.5, 1.4), (0.5, 1, 0.2), "髪1", (0.3, 0.2, 0.1)),
    ((0, 12.5, 1.4), (0.5, 1, 0.2), "髪2", (0.3, 0.2, 0.1)),
    ((0, 10.5, 1.4), (0.5, 1, 0.2), "髪3", (0.3, 0.2, 0.1)),
]
FACE_BOX = 3            # BOXES の顔の目印
# knee_ring のときだけ足す、左ひざの周りの輪 (中心, 半分の大きさ)。人形はほかの頂点が全部 1 つのボーンなので、
# 関節をまたぐ三角形 (三角形の人物の中間のボーンのテスト用) はこの輪の 8 つだけ
KNEE_RING = ((1, 5, 0), (0.46, 0.25, 0.46))
# hip_strip のときだけ足す、左足と右足の間の細い帯 (中心, 半分の大きさ)。hip_strip=2 なら足首の高さにもう 1 本
# (同じウェイトの組の三角形の群が 2 つ離れている人形。三角形の人物の混ぜたボーンのテスト用)
HIP_STRIPS = (((0, 10, 0), (0.5, 0.5, 0.5)), ((0, 1, 0), (0.5, 0.5, 0.5)))
MOUTH_OPEN = 0.4        # 「あ」で顔の目印の下の辺を下げる量
# 剛体: (名前, ボーン, グループ, 形 (0 球・1 箱・2 カプセル), 大きさ, 位置, 種類 (0 ボーン・1 物理))
RIGID_BODIES = [
    ("頭", "頭", 0, 0, (1.1, 0, 0), (0, 15.5, 0), 0),
    ("上半身", "上半身", 0, 2, (1.4, 2.5, 0), (0, 12, 0), 0),
    ("髪1", "髪1", 1, 0, (0.3, 0, 0), (0, 14.5, 1.4), 1),
    ("髪2", "髪2", 1, 0, (0.3, 0, 0), (0, 12.5, 1.4), 1),
    ("髪3", "髪3", 1, 0, (0.3, 0, 0), (0, 10.5, 1.4), 1),
]
# thin_hair のときの髪の剛体 (カプセル。半径・高さ)。マンハッタンカフェ私服 (ShiniNet) のアホ毛 02 と同じ大きさ
THIN_HAIR_SIZE = (0.02, 0.2, 0)
# ジョイント: (名前, 剛体 A, 剛体 B, 位置, 回転の下限, 上限)
JOINTS = [
    ("頭-髪1", 0, 2, (0, 15.5, 1.4), (-1.5, -0.3, -1.0), (1.5, 0.3, 1.0)),
    ("髪1-髪2", 2, 3, (0, 13.5, 1.4), (-1.0, -0.3, -1.0), (1.0, 0.3, 1.0)),
    ("髪2-髪3", 3, 4, (0, 11.5, 1.4), (-1.0, -0.3, -1.0), (1.0, 0.3, 1.0)),
]


def _text(s):
    data = s.encode("utf-16-le")
    return struct.pack("<i", len(data)) + data


def pmx_bytes(extras=False, extra_morphs=(), extra_uv=0, knee_ring=False, thin_hair=False, hip_strip=False):
    bones = BONES + ([(name, position, INDEX_ALL[parent], layer) for name, position, parent, layer in HAIR_BONES]
                     if extras else [])
    index = {name: i for i, (name, *_rest) in enumerate(bones)}
    out = bytearray(b"PMX " + struct.pack("<f", 2.0) + bytes([8, 0, extra_uv, 4, 4, 4, 4, 4, 4]))
    for s in ("テスト人形", "test doll", "", ""):
        out += _text(s)
    vertices, faces, materials = [], [], []
    corners = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], np.float32)
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    for centre, half, bone, colour in BOXES + (HAIR_BOXES if extras else []):
        base = len(vertices)
        for c in corners:
            vertices.append((np.array(centre) + c * np.array(half), index[bone]))
        tris = []
        for a, b, c, d in quads:
            tris += [base + a, base + b, base + c, base + a, base + c, base + d]
        faces += tris
        materials.append((colour, len(tris)))
    blends = {}
    if knee_ring:  # 左ひざの周りの細い輪 (側面だけ)。下の 4 頂点は 左ひざD 0.75・左足 0.25、上の 4 頂点はその逆 (BDEF2)
        centre, half = np.array(KNEE_RING[0]), np.array(KNEE_RING[1])
        base = len(vertices)
        for c in corners:
            low = c[1] < 0
            vertices.append((centre + c * half, index["左ひざD"] if low else index["左足"]))
            blends[len(vertices) - 1] = index["左足"] if low else index["左ひざD"]
        tris = []
        for a, b, c, d in quads[2:]:
            tris += [base + a, base + b, base + c, base + a, base + c, base + d]
        faces += tris
        materials.append(((0.1, 0.1, 0.1), len(tris)))
    for centre, half in HIP_STRIPS[:int(hip_strip)]:
        # 左足と右足の間の帯 (側面だけ)。左 (+x) の 4 頂点は 左足 0.75・右足 0.25、右の 4 頂点はその逆 (BDEF2)
        centre, half = np.array(centre), np.array(half)
        base = len(vertices)
        for c in corners:
            left = c[0] > 0
            vertices.append((centre + c * half, index["左足"] if left else index["右足"]))
            blends[len(vertices) - 1] = index["右足"] if left else index["左足"]
        tris = []
        for a, b, c, d in quads[2:]:
            tris += [base + a, base + b, base + c, base + a, base + c, base + d]
        faces += tris
        materials.append(((0.1, 0.1, 0.1), len(tris)))
    out += struct.pack("<i", len(vertices))
    for number, (position, bone) in enumerate(vertices):
        out += struct.pack("<8f", *position, 0, 1, 0, 0.5, 0.5) + bytes(16 * extra_uv)
        if number in blends:
            out += bytes([1]) + struct.pack("<ii", bone, blends[number]) + struct.pack("<ff", 0.75, 1.0)  # 重み・輪郭線
        else:
            out += bytes([0]) + struct.pack("<i", bone) + struct.pack("<f", 1.0)  # 輪郭線の太さ
    out += struct.pack("<i", len(faces)) + struct.pack(f"<{len(faces)}i", *faces)
    out += struct.pack("<i", 0)  # テクスチャ
    out += struct.pack("<i", len(materials))
    for n, (colour, count) in enumerate(materials):
        out += _text(f"m{n}") + _text("")
        out += struct.pack("<4f", *colour, 1.0) + struct.pack("<3f", 0, 0, 0) + struct.pack("<f", 5)
        out += struct.pack("<3f", 0.3, 0.3, 0.3) + bytes([0]) + struct.pack("<4f", 0, 0, 0, 1) + struct.pack("<f", 1)
        out += struct.pack("<i", -1) + struct.pack("<i", -1) + bytes([0]) + bytes([1, 0]) + _text("")
        out += struct.pack("<i", count)
    out += struct.pack("<i", len(bones))
    for name, position, parent, layer in bones:
        flags = 0x0002 | 0x0008 | 0x0010  # 回転・表示・操作
        if name.endswith("ＩＫ"):
            flags |= 0x0004 | 0x0020  # 移動・IK
        if name in ("センター",):
            flags |= 0x0004
        if name == "左ひざD":
            flags |= 0x0100  # 回転の付与
        out += _text(name) + _text("")
        out += struct.pack("<3f", *position) + struct.pack("<i", parent) + struct.pack("<i", layer)
        out += struct.pack("<H", flags) + struct.pack("<3f", 0, 0, 0)
        if name == "左ひざD":
            out += struct.pack("<i", INDEX["左ひざ"]) + struct.pack("<f", 1.0)
        if name.endswith("ＩＫ"):
            side = name[0]
            out += struct.pack("<i", INDEX[f"{side}足首"]) + struct.pack("<i", 40) + struct.pack("<f", 2.0)
            out += struct.pack("<i", 2)
            lower, upper = KNEE_LIMIT
            out += struct.pack("<i", INDEX[f"{side}ひざ"]) + bytes([1]) + struct.pack("<3f", *lower) + struct.pack("<3f", *upper)
            out += struct.pack("<i", INDEX[f"{side}足"]) + bytes([0])
    if not extras:
        out += struct.pack("<i", len(extra_morphs)) + b"".join(extra_morphs)  # モーフ
        out += struct.pack("<i", 0)  # 表示枠
        out += struct.pack("<i", 0)  # 剛体
        out += struct.pack("<i", 0)  # ジョイント
        return bytes(out)
    # モーフ: あ (頂点)・にやり (グループ)・うなずき (ボーン)
    out += struct.pack("<i", 3 + len(extra_morphs))
    mouth = [FACE_BOX * 8 + c for c in (0, 1, 4, 5)]  # 顔の目印の下の辺 (y = -1 の角)
    out += _text("あ") + _text("a") + bytes([3, 1]) + struct.pack("<i", len(mouth))
    for v in mouth:
        out += struct.pack("<i", v) + struct.pack("<3f", 0, -MOUTH_OPEN, 0)
    out += _text("にやり") + _text("grin") + bytes([3, 0]) + struct.pack("<i", 1) + struct.pack("<i", 0) + struct.pack("<f", 0.5)
    angle = np.radians(30) / 2
    out += _text("うなずき") + _text("nod") + bytes([4, 2]) + struct.pack("<i", 1)
    out += struct.pack("<i", index["頭"]) + struct.pack("<3f", 0, 0, 0) + struct.pack("<4f", np.sin(angle), 0, 0, np.cos(angle))
    out += b"".join(extra_morphs)
    out += struct.pack("<i", 1)  # 表示枠 1 つ (読み飛ばせるか)
    out += _text("表情") + _text("") + bytes([1]) + struct.pack("<i", 1) + bytes([1]) + struct.pack("<i", 0)
    out += struct.pack("<i", len(RIGID_BODIES))
    for name, bone, group, shape, size, position, mode in RIGID_BODIES:
        if thin_hair and name.startswith("髪"):  # 細い髪 (物理の裏返りのテスト用。実在のモデルのアホ毛と同じ大きさ)
            shape, size = 2, THIN_HAIR_SIZE
        out += _text(name) + _text("") + struct.pack("<i", index[bone]) + bytes([group]) + struct.pack("<H", 0xFFFF)
        out += bytes([shape]) + struct.pack("<3f", *size) + struct.pack("<3f", *position) + struct.pack("<3f", 0, 0, 0)
        out += struct.pack("<5f", 1.0, 0.5, 0.5, 0.0, 0.5) + bytes([mode])
    out += struct.pack("<i", len(JOINTS))
    for name, a, b, position, lower, upper in JOINTS:
        out += _text(name) + _text("") + bytes([0]) + struct.pack("<i", a) + struct.pack("<i", b)
        out += struct.pack("<3f", *position) + struct.pack("<3f", 0, 0, 0)
        out += struct.pack("<6f", 0, 0, 0, 0, 0, 0) + struct.pack("<3f", *lower) + struct.pack("<3f", *upper)
        out += struct.pack("<6f", 0, 0, 0, 0, 0, 0)
    return bytes(out)


MORPH_ADD, MORPH_MULTIPLY = 1, 0   # 材質モーフの演算 (0 乗算・1 加算)
ALL_MATERIALS = -1


def uv_morph(name, offsets, kind=3):
    """UV モーフ (kind 3 は UV、4〜7 は追加 UV 1〜4)。offsets: [(頂点の番号, (x, y, z, w)), ...]"""
    out = _text(name) + _text("") + bytes([4, kind]) + struct.pack("<i", len(offsets))
    for vertex, offset in offsets:
        out += struct.pack("<i", vertex) + struct.pack("<4f", *offset)
    return out


def material_morph(name, items):
    """材質モーフ。items: [dict(material=材質の番号 (-1 は全部), op=0 乗算か 1 加算, 値の名前=値...)]。
    値は diffuse (4)・specular (3)・shininess・ambient (3)・edge_colour (4)・edge_size・texture (4)・sphere (4)・toon (4)。
    書かなかった値は、乗算なら 1・加算なら 0 (何も変えない値)。"""
    out = _text(name) + _text("") + bytes([4, 8]) + struct.pack("<i", len(items))
    for item in items:
        op = item.get("op", MORPH_MULTIPLY)
        neutral = 1.0 if op == MORPH_MULTIPLY else 0.0
        out += struct.pack("<i", item.get("material", ALL_MATERIALS)) + bytes([op])
        for key, count in MATERIAL_MORPH_FIELDS:
            value = item.get(key, (neutral,) * count)
            value = (value,) if count == 1 and not isinstance(value, (tuple, list)) else tuple(value)
            assert len(value) == count, key
            out += struct.pack(f"<{count}f", *value)
    return out


# 材質モーフの値の並び (PMX 2.0: 28 個の float)
MATERIAL_MORPH_FIELDS = (("diffuse", 4), ("specular", 3), ("shininess", 1), ("ambient", 3), ("edge_colour", 4),
                         ("edge_size", 1), ("texture", 4), ("sphere", 4), ("toon", 4))


def group_morph(name, members, kind=0):
    """グループモーフ (kind 9 は反転モーフ)。members: [(モーフの番号, 割合), ...]"""
    out = _text(name) + _text("") + bytes([4, kind]) + struct.pack("<i", len(members))
    for index, ratio in members:
        out += struct.pack("<i", index) + struct.pack("<f", ratio)
    return out


def impulse_morph(name, items):
    """インパルスモーフ (物理用。読み飛ばせるかの確認に使う)。items: [(剛体の番号, ローカルか, 移動 (3), 回転 (3)), ...]"""
    out = _text(name) + _text("") + bytes([4, 10]) + struct.pack("<i", len(items))
    for rigid, local, move, turn in items:
        out += struct.pack("<i", rigid) + bytes([local]) + struct.pack("<3f", *move) + struct.pack("<3f", *turn)
    return out


LINEAR = bytes([20, 20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107] * 4)


# カメラの補間 (直線): 6 本の曲線 (X・Y・Z・回転・距離・視野角) の x1, x2, y1, y2
CAMERA_LINEAR = bytes([20, 107, 20, 107] * 6)


def vmd_bytes(keys, morphs=(), cameras=()):
    """keys: [(ボーン名, フレーム, 位置 (3), 回転 (x, y, z, w)), ...]、morphs: [(モーフ名, フレーム, 重み), ...]、
    cameras: [(フレーム, 距離, 注視点 (3), 回転 (3) ラジアン, 視野角), ...]"""
    out = bytearray(b"Vocaloid Motion Data 0002".ljust(30, b"\0") + "テスト".encode("shift_jis").ljust(20, b"\0"))
    out += struct.pack("<I", len(keys))
    for name, frame, position, rotation in keys:
        out += name.encode("shift_jis").ljust(15, b"\0")
        out += struct.pack("<I", frame) + struct.pack("<3f", *position) + struct.pack("<4f", *rotation) + LINEAR
    out += struct.pack("<I", len(morphs))
    for name, frame, weight in morphs:
        out += name.encode("shift_jis").ljust(15, b"\0") + struct.pack("<I", frame) + struct.pack("<f", weight)
    out += struct.pack("<I", len(cameras))
    for frame, distance, centre, rotation, fov in cameras:
        out += struct.pack("<I", frame) + struct.pack("<f", distance) + struct.pack("<3f", *centre)
        out += struct.pack("<3f", *rotation) + CAMERA_LINEAR + struct.pack("<I", fov) + bytes([0])
    out += struct.pack("<I", 0) * 2  # 照明・セルフ影
    return bytes(out)


def write_doll(folder, keys, morphs=(), extras=False, cameras=(), extra_morphs=(), extra_uv=0, knee_ring=False,
               thin_hair=False, hip_strip=False):
    pmx = folder / "doll.pmx"
    vmd = folder / "dance.vmd"
    pmx.write_bytes(pmx_bytes(extras or bool(morphs), extra_morphs, extra_uv, knee_ring, thin_hair, hip_strip))
    vmd.write_bytes(vmd_bytes(keys, morphs, cameras))
    return pmx, vmd
