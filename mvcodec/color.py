import functools
import numpy as np
from PIL import Image, ImageFilter

from mvcodec.block_colors import BLOCK_COLORS
from mvcodec.block_rdo import sum3

CONCRETE_PALETTE = [
    {"name": "white",      "block": "minecraft:white_concrete",      "rgb": (255, 255, 255)},
    {"name": "orange",     "block": "minecraft:orange_concrete",     "rgb": (216, 127, 51)},
    {"name": "magenta",    "block": "minecraft:magenta_concrete",    "rgb": (178, 76, 216)},
    {"name": "light_blue", "block": "minecraft:light_blue_concrete", "rgb": (102, 153, 216)},
    {"name": "yellow",     "block": "minecraft:yellow_concrete",     "rgb": (229, 229, 51)},
    {"name": "lime",       "block": "minecraft:lime_concrete",       "rgb": (127, 204, 25)},
    {"name": "pink",       "block": "minecraft:pink_concrete",       "rgb": (242, 127, 165)},
    {"name": "gray",       "block": "minecraft:gray_concrete",       "rgb": (76, 76, 76)},
    {"name": "light_gray", "block": "minecraft:light_gray_concrete", "rgb": (153, 153, 153)},
    {"name": "cyan",       "block": "minecraft:cyan_concrete",       "rgb": (76, 127, 153)},
    {"name": "purple",     "block": "minecraft:purple_concrete",     "rgb": (127, 63, 178)},
    {"name": "blue",       "block": "minecraft:blue_concrete",       "rgb": (51, 76, 178)},
    {"name": "brown",      "block": "minecraft:brown_concrete",      "rgb": (102, 76, 51)},
    {"name": "green",      "block": "minecraft:green_concrete",      "rgb": (102, 127, 51)},
    {"name": "red",        "block": "minecraft:red_concrete",        "rgb": (153, 51, 51)},
    {"name": "black",      "block": "minecraft:black_concrete",      "rgb": (25, 25, 25)},
]


TERRACOTTA_PALETTE = [
    {"name": "terracotta", "block": "minecraft:hardened_clay", "rgb": (152, 94, 67)},
    {"name": "white_terracotta", "block": "minecraft:white_terracotta", "rgb": (209, 178, 161)},
    {"name": "orange_terracotta", "block": "minecraft:orange_terracotta", "rgb": (161, 83, 37)},
    {"name": "magenta_terracotta", "block": "minecraft:magenta_terracotta", "rgb": (149, 88, 108)},
    {"name": "light_blue_terracotta", "block": "minecraft:light_blue_terracotta", "rgb": (113, 108, 137)},
    {"name": "yellow_terracotta", "block": "minecraft:yellow_terracotta", "rgb": (186, 133, 35)},
    {"name": "lime_terracotta", "block": "minecraft:lime_terracotta", "rgb": (103, 117, 53)},
    {"name": "pink_terracotta", "block": "minecraft:pink_terracotta", "rgb": (160, 77, 78)},
    {"name": "gray_terracotta", "block": "minecraft:gray_terracotta", "rgb": (57, 42, 35)},
    {"name": "light_gray_terracotta", "block": "minecraft:light_gray_terracotta", "rgb": (135, 107, 98)},
    {"name": "cyan_terracotta", "block": "minecraft:cyan_terracotta", "rgb": (86, 91, 91)},
    {"name": "purple_terracotta", "block": "minecraft:purple_terracotta", "rgb": (118, 70, 86)},
    {"name": "blue_terracotta", "block": "minecraft:blue_terracotta", "rgb": (74, 59, 91)},
    {"name": "brown_terracotta", "block": "minecraft:brown_terracotta", "rgb": (77, 51, 35)},
    {"name": "green_terracotta", "block": "minecraft:green_terracotta", "rgb": (76, 83, 42)},
    {"name": "red_terracotta", "block": "minecraft:red_terracotta", "rgb": (143, 61, 47)},
    {"name": "black_terracotta", "block": "minecraft:black_terracotta", "rgb": (37, 22, 16)},
]


FROGLIGHT_PALETTE = [
    {"name": "sea_lantern",          "block": "minecraft:sea_lantern",          "rgb": (172, 217, 203)},
    {"name": "glowstone",            "block": "minecraft:glowstone",            "rgb": (175, 133, 74)},
    {"name": "shroomlight",          "block": "minecraft:shroomlight",          "rgb": (246, 172, 119)},
    {"name": "pearlescent_froglight","block": "minecraft:pearlescent_froglight","rgb": (240, 215, 220)},
    {"name": "verdant_froglight",    "block": "minecraft:verdant_froglight",    "rgb": (210, 230, 200)},
    {"name": "ochre_froglight",      "block": "minecraft:ochre_froglight",      "rgb": (245, 225, 160)},
]


WOOL_PALETTE = [
    {"name": "white_wool",      "block": "minecraft:white_wool",      "rgb": (233, 236, 236)},
    {"name": "orange_wool",     "block": "minecraft:orange_wool",     "rgb": (240, 118, 19)},
    {"name": "magenta_wool",    "block": "minecraft:magenta_wool",    "rgb": (189, 68, 179)},
    {"name": "light_blue_wool", "block": "minecraft:light_blue_wool", "rgb": (58, 175, 217)},
    {"name": "yellow_wool",     "block": "minecraft:yellow_wool",     "rgb": (248, 197, 39)},
    {"name": "lime_wool",       "block": "minecraft:lime_wool",       "rgb": (112, 185, 25)},
    {"name": "pink_wool",       "block": "minecraft:pink_wool",       "rgb": (237, 141, 172)},
    {"name": "gray_wool",       "block": "minecraft:gray_wool",       "rgb": (62, 68, 71)},
    {"name": "light_gray_wool", "block": "minecraft:light_gray_wool", "rgb": (142, 142, 134)},
    {"name": "cyan_wool",       "block": "minecraft:cyan_wool",       "rgb": (21, 137, 145)},
    {"name": "purple_wool",     "block": "minecraft:purple_wool",     "rgb": (121, 42, 172)},
    {"name": "blue_wool",       "block": "minecraft:blue_wool",       "rgb": (53, 57, 157)},
    {"name": "brown_wool",      "block": "minecraft:brown_wool",      "rgb": (114, 71, 40)},
    {"name": "green_wool",      "block": "minecraft:green_wool",      "rgb": (84, 109, 27)},
    {"name": "red_wool",        "block": "minecraft:red_wool",        "rgb": (160, 39, 34)},
    {"name": "black_wool",      "block": "minecraft:black_wool",      "rgb": (20, 21, 25)},
]



# 上の色は古い版で使っていた目安の値 (Java 版の地図の色に近く、実際の見た目と違う: 白いコンクリートが (255, 255, 255) など)。
# 実際のテクスチャの平均色 (mvcodec/block_colors.py、Mojang の bedrock-samples から生成) で置き換える
MEASURED_RGB = {item["block"]: tuple(item["rgb"]) for item in BLOCK_COLORS}
for _item in CONCRETE_PALETTE + TERRACOTTA_PALETTE + FROGLIGHT_PALETTE + WOOL_PALETTE:
    _item["rgb"] = MEASURED_RGB.get(_item["block"], _item["rgb"])

ALL_BLOCKS = CONCRETE_PALETTE + TERRACOTTA_PALETTE + FROGLIGHT_PALETTE

def _palette_item(item):
    return {"name": item["block"].split(":", 1)[1], "block": item["block"], "rgb": tuple(item["rgb"]),
            "side": tuple(item.get("side", item["rgb"])), "group": item["group"],
            "tex": item.get("tex", 0.0), "tex_side": item.get("tex_side", item.get("tex", 0.0))}


# 1 つのパレットに入れられる色の数 (パレット番号は 7bit、立体は 1 つを空気に使う)
MAX_PALETTE_BLOCKS = 127


def _most_distinct(items, count):
    """items から、上面と側面の色 (OkLab) が互いに一番離れるように count 個を選ぶ (先頭から優先。順番は items のまま)。"""
    if len(items) <= count:
        return list(items)
    from mvcodec.block_rdo import rgb_to_oklab

    lab = np.concatenate([rgb_to_oklab(np.array([item["rgb"] for item in items], dtype=np.uint8)),
                          rgb_to_oklab(np.array([item["side"] for item in items], dtype=np.uint8))], axis=1)
    chosen = [0]
    distance = np.linalg.norm(lab - lab[0], axis=1)
    while len(chosen) < count:
        index = int(distance.argmax())
        chosen.append(index)
        distance = np.minimum(distance, np.linalg.norm(lab - lab[index], axis=1))
    return [items[i] for i in sorted(chosen)]


def side_palette(palette):
    """立体用: 各ブロックの色を側面の色にしたパレット (立体は横から見るので、原木などは樹皮の色で選ぶ)。
    テクスチャのばらつき (tex) も側面のものにする。"""
    return [dict(item, rgb=tuple(item.get("side", item["rgb"])),
                 tex=item.get("tex_side", BLOCK_TEX_SIDE.get(item["block"], 0.0))) for item in palette]


# 重力で落ちず・時間で変化せず・まわりに作用しない不透明な立方体のブロックすべて (上面も側面も色がほぼ同じものは 1 つに絞り済み)。
# 雪のブロックは光るブロックの明かりで溶けるので、光るブロックと一緒に使うパレット (全ブロック) には入れない
OPAQUE_BLOCKS = [_palette_item(item) for item in BLOCK_COLORS if item["group"] != "glass"]
EVERY_BLOCK_PALETTE = [item for item in OPAQUE_BLOCKS if item["group"] != "snow"]
# 半透明のステンドグラス (3D ホログラム向け。奥のブロックや景色が透けるので、平面スクリーンでは色が背景で変わる)。
# 色はテクスチャの不透明な部分の色 (透けて見える色は後ろの物で変わる)
GLASS_PALETTE = [_palette_item(item) for item in BLOCK_COLORS if item["group"] == "glass"]

PALETTES = {
    "concrete": CONCRETE_PALETTE,
    "expanded": CONCRETE_PALETTE + TERRACOTTA_PALETTE,
    "full": ALL_BLOCKS,
    # 全ブロックは 127 色を超えるので、色が互いに一番離れる 127 色を選ぶ
    "all": _most_distinct(EVERY_BLOCK_PALETTE, MAX_PALETTE_BLOCKS),
    "glass": GLASS_PALETTE,
}

# 自動パレットが色を選ぶ候補 (全ブロックから光るものを除いたもの)。光るブロックは入れない (置き替えるたびに明るさの計算が起き、
# 夜はスクリーンの明るさがまだらになる。負荷はまだ実機で測っていない)。「全ブロック」パレットと 39 色以下のパレットには入っている
AUTO_PALETTE_CANDIDATES = [item for item in OPAQUE_BLOCKS if item["group"] != "light"]

# ブロックID -> RGB (デコーダ・評価用)
BLOCK_RGB = {item["block"]: tuple(item["rgb"]) for item in ALL_BLOCKS + WOOL_PALETTE + OPAQUE_BLOCKS + GLASS_PALETTE}
# ブロックID -> 側面の RGB (立体のプレビュー用。原木などは上面と違う)
BLOCK_SIDE_RGB = {**BLOCK_RGB, **{item["block"]: tuple(item.get("side", item["rgb"])) for item in BLOCK_COLORS}}
# ブロックID -> テクスチャのばらつき (上面 / 側面。OkLab × 100。mvcodec/block_colors.py)。表に無いブロックは 0
BLOCK_TEX = {item["block"]: float(item.get("tex", 0.0)) for item in BLOCK_COLORS}
BLOCK_TEX_SIDE = {item["block"]: float(item.get("tex_side", item.get("tex", 0.0))) for item in BLOCK_COLORS}


def palette_tex(palette):
    """パレットの各ブロックのテクスチャのばらつき (K,)。項目に tex があればそれ (立体は side_palette で側面の値)、
    無ければ (手書きの CONCRETE_PALETTE など) ブロック ID で引く。"""
    return np.array([float(item["tex"]) if "tex" in item else BLOCK_TEX.get(item["block"], 0.0) for item in palette],
                    dtype=np.float32)

def create_palette_image(palette):
    pal_img = Image.new("P", (1, 1))
    pal_data = []
    for item in palette:
        pal_data.extend(item['rgb'])
    if len(pal_data) < 768:
        pal_data.extend(pal_data[:min(768 - len(pal_data), len(palette) * 3)])
    pal_img.putpalette(pal_data)
    return pal_img

@functools.lru_cache(maxsize=8)
def _blue_noise_cached(width, height):
    # 全体共有の乱数 (np.random.seed) は複数スレッドから同時に使うと結果が毎回変わるため、専用の乱数を使う
    rng = np.random.default_rng(42)
    noise = rng.integers(0, 256, (height, width), dtype=np.uint8)
    img = Image.fromarray(noise)
    blur = img.filter(ImageFilter.GaussianBlur(radius=1.5))
    noise_f = noise.astype(np.float32)
    blur_f = np.array(blur).astype(np.float32)
    hp = noise_f - blur_f
    hp_min, hp_max = hp.min(), hp.max()
    if hp_max > hp_min:
        hp = (hp - hp_min) / (hp_max - hp_min)
    else:
        hp = np.zeros_like(hp)
    hp.setflags(write=False)
    return hp


def generate_blue_noise_approx_numpy(width, height):
    """ディザ用の高周波ノイズ (0〜1)。同じ大きさなら常に同じ模様を返す (スレッドから同時に呼んでも安全)。"""
    return _blue_noise_cached(width, height).copy()

def get_edge_mask_cpu(img_pil):
    edges = img_pil.convert("L").filter(ImageFilter.FIND_EDGES)
    edges = edges.filter(ImageFilter.GaussianBlur(radius=1.0))
    edges_f = np.array(edges).astype(np.float32) / 255.0
    max_val = edges_f.max()
    if max_val > 0:
        edges_f /= max_val
    mask = np.clip(1.0 - edges_f, 0.0, 1.0)
    return np.expand_dims(mask, axis=-1)

def get_edge_mask_gpu(img_tensor_h_w_3):
    import torch
    import torch.nn.functional as F
    img = img_tensor_h_w_3.permute(2, 0, 1).unsqueeze(0) / 255.0
    gray = 0.299 * img[:, 0:1, :, :] + 0.587 * img[:, 1:2, :, :] + 0.114 * img[:, 2:3, :, :]
    
    sobel_x = torch.tensor([[-1., 0., 1.], [-2., 0., 2.], [-1., 0., 1.]], dtype=torch.float32, device=img.device).view(1, 1, 3, 3)
    sobel_y = torch.tensor([[-1., -2., -1.], [0., 0., 0.], [1., 2., 1.]], dtype=torch.float32, device=img.device).view(1, 1, 3, 3)
    
    grad_x = F.conv2d(gray, sobel_x, padding=1)
    grad_y = F.conv2d(gray, sobel_y, padding=1)
    
    mag = torch.sqrt(grad_x**2 + grad_y**2)
    mag = torch.clamp(mag / 2.0, 0.0, 1.0)
    mask = 1.0 - mag
    return mask[0].permute(1, 2, 0)

def apply_ordered_dither_bias(img, palette_rgb):
    bayer_matrix = np.array([
        [ 0,  8,  2, 10],
        [12,  4, 14,  6],
        [ 3, 11,  1,  9],
        [15,  7, 13,  5]
    ], dtype=np.float32)
    bayer_matrix = (bayer_matrix / 16.0) - 0.5
    spread = 32.0
    bayer_matrix *= spread

    img_arr = np.array(img, dtype=np.float32)
    h, w, c = img_arr.shape
    
    bayer_tiled = np.tile(bayer_matrix, (h // 4 + 1, w // 4 + 1))[:h, :w]
    bayer_tiled = np.expand_dims(bayer_tiled, axis=-1)
    
    img_arr += bayer_tiled
    img_arr = np.clip(img_arr, 0, 255).astype(np.uint8)
    return Image.fromarray(img_arr)

def apply_custom_dither(img, palette_rgb, dither_method):
    h, w = img.height, img.width
    working = np.array(img, dtype=np.float32)
    out_indices = np.empty((h, w), dtype=np.int32)

    if dither_method == "atkinson":
        matrix = [(1, 0, 1/8), (2, 0, 1/8), (-1, 1, 1/8), (0, 1, 1/8), (1, 1, 1/8), (0, 2, 1/8)]
    elif dither_method == "burkes":
        matrix = [(1, 0, 8/32), (2, 0, 4/32), (-2, 1, 2/32), (-1, 1, 4/32), (0, 1, 8/32), (1, 1, 4/32), (2, 1, 2/32)]
    elif dither_method == "sierra":
        matrix = [(1, 0, 2/4), (-1, 1, 1/4), (0, 1, 1/4)]
    else:
        matrix = []

    for y in range(h):
        for x in range(w):
            pix = working[y, x]
            dists = np.sum((palette_rgb - pix) ** 2, axis=1)
            idx = int(np.argmin(dists))
            out_indices[y, x] = idx
            err = pix - palette_rgb[idx]

            for dx, dy, weight in matrix:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h:
                    working[ny, nx] += err * weight

    return out_indices

def process_single_frame_img(img, pal_img, width, height, num_colors, dither_method, apply_perceptual=True, palette_rgb=None,
                             dither_offset=(0, 0), pal_tex=None, flat_areas="off", flat=None):
    """1 フレームをパレット番号 (H, W) にする。dither_offset は Blue Noise / Ordered の模様をずらす量
    (mvcodec/dither_motion.py: 映像の全体の動きに合わせて模様を動かし、パンでのちらつきとデータ量を抑える)。
    flat_areas ("smooth" / "balance") と pal_tex (palette_tex) を渡すと、Blue Noise とディザなしで、色が一定の面を
    模様の少ないブロックで塗る (FLAT_AREA_SETTINGS)。"off" と、ほかのディザでは今までと同じ結果。
    flat は、求め済みの flat_mask (大きさを width × height にしたフレームのもの。None ならここで求める)。"""
    from mvcodec.dither_motion import dither_pattern

    if img.size != (width, height):
        img = img.resize((width, height), Image.Resampling.LANCZOS)
    settings = FLAT_AREA_SETTINGS.get(flat_areas)
    if settings is not None and palette_rgb is not None and dither_method in FLAT_AREA_DITHERS:
        rgb = np.asarray(img)
        flat = flat_mask(rgb) if flat is None else flat
        tex = np.zeros(len(palette_rgb), np.float32) if pal_tex is None else np.asarray(pal_tex, np.float32)
        if dither_method == "none":
            return nearest_oklab_indices(rgb, palette_rgb, tex, flat, settings) % num_colors
        noise = dither_pattern("blue_noise", width, height, dither_offset) + 0.5
        mask = get_edge_mask_cpu(img)[..., 0] if apply_perceptual else None
        return knoll_dither_indices(rgb, palette_rgb, noise, mask, pal_tex=tex, flat=flat, settings=settings) % num_colors
        
    if dither_method == 'blue_noise' and palette_rgb is not None:
        noise = dither_pattern("blue_noise", width, height, dither_offset) + 0.5
        mask = get_edge_mask_cpu(img)[..., 0] if apply_perceptual else None
        return knoll_dither_indices(np.asarray(img), palette_rgb, noise, mask) % num_colors
    if dither_method == 'blue_noise':
        bn = dither_pattern("blue_noise", width, height, dither_offset) * 64.0
        bn_tiled = np.stack([bn]*3, axis=-1)
        if apply_perceptual:
            mask = get_edge_mask_cpu(img)
            bn_tiled *= mask
        img_arr = np.array(img, dtype=np.float32) + bn_tiled
        img = Image.fromarray(np.clip(img_arr, 0, 255).astype(np.uint8))
        if palette_rgb is not None:
            return nearest_oklab_indices(np.asarray(img), palette_rgb)
        q = img.quantize(palette=pal_img, dither=Image.Dither.NONE)
        return np.array(q, dtype=np.int32) % num_colors
    elif dither_method == 'ordered':
        bayer_tiled = np.expand_dims(dither_pattern("ordered", width, height, dither_offset) * 32.0, axis=-1)
        if apply_perceptual:
            bayer_tiled = bayer_tiled * get_edge_mask_cpu(img)
        img_arr = np.array(img, dtype=np.float32) + bayer_tiled
        img = Image.fromarray(np.clip(img_arr, 0, 255).astype(np.uint8))
        if palette_rgb is not None:
            return nearest_oklab_indices(np.asarray(img), palette_rgb)
        q = img.quantize(palette=pal_img, dither=Image.Dither.NONE)
        return np.array(q, dtype=np.int32) % num_colors
    elif dither_method in ('atkinson', 'burkes', 'sierra'):
        if palette_rgb is None:
            palette_rgb = np.array(pal_img.getpalette()[:num_colors*3], dtype=np.float32).reshape(-1, 3)
        return apply_custom_dither(img, palette_rgb, dither_method) % num_colors
    elif dither_method == 'floyd':
        q = img.quantize(palette=pal_img, dither=Image.Dither.FLOYDSTEINBERG)
        return np.array(q, dtype=np.int32) % num_colors
    else:
        if palette_rgb is not None:
            return nearest_oklab_indices(np.asarray(img), palette_rgb)
        q = img.quantize(palette=pal_img, dither=Image.Dither.NONE)
        return np.array(q, dtype=np.int32) % num_colors


# 減色 (CPU / GPU) で、OkLab の色合い (a, b) の差に掛ける重み。1 だと暗い緑の木の葉・芝生が、明るさの近い茶色や
# 青緑のブロックになっていた。実写 16 本でぼかした色差 −7%、評価用 8 本で −2%、データ −8〜12% (GPU)。
# CPU は以前 Pillow の RGB の距離で選んでいて、同じ OkLab にしたことで実写のぼかした色差が −11%
# (docs/research/phase7x.md の 18 章)
CHROMA_WEIGHT = 2.0
# パターンディザ (knoll_dither_indices) の候補の数と、誤差を足す割合。1.0 より 0.5 の方が、実写 16 本・ジャンル 24 本で
# MS-SSIM が高く (粒が細かい)、ぼかした色差は同じ (docs/research/phase7x.md の 20 章)
KNOLL_STEPS = 8
KNOLL_GAIN = 0.5


def nearest_oklab_indices(rgb, palette_rgb, pal_tex=None, flat=None, settings=None):
    """各画素に一番近いパレットの色の番号 (OkLab、色合いの差を CHROMA_WEIGHT 倍に重く見る)。
    settings (FLAT_AREA_SETTINGS の値) を渡すと、距離に「α × テクスチャのばらつき²」を足す (模様の強いブロックを避ける)。
    α は flat (平らな面、flat_mask) の画素で settings["alpha_flat"]、それ以外で settings["alpha_detail"]。"""
    from mvcodec.block_rdo import rgb_to_oklab

    scale = np.array([1.0, CHROMA_WEIGHT, CHROMA_WEIGHT], np.float32)
    lab = rgb_to_oklab(np.asarray(rgb, dtype=np.uint8)).reshape(-1, 3) * scale
    pal = rgb_to_oklab(np.clip(np.asarray(palette_rgb), 0, 255).astype(np.uint8)) * scale
    # |x - p|^2 = |x|^2 - 2 x.p + |p|^2 (|x|^2 は比較に要らない)
    d = (pal ** 2).sum(1)[None] - 2.0 * lab @ pal.T
    if settings is not None and pal_tex is not None:
        alpha = np.full(len(lab), settings["alpha_detail"], np.float32)
        if flat is not None:
            alpha[np.asarray(flat, bool).reshape(-1)] = settings["alpha_flat"]
        d = d + alpha[:, None] * (np.asarray(pal_tex, np.float32) ** 2)[None]
    return d.argmin(1).astype(np.int32).reshape(np.asarray(rgb).shape[:2])

def _srgb_to_linear_np(rgb):
    c = np.asarray(rgb, dtype=np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _linear_to_oklab_np(lin):
    from mvcodec.block_rdo import _M1, _M2

    return np.cbrt(np.maximum(lin, 0) @ _M1.T.astype(np.float32)) @ (_M2.T * 100.0).astype(np.float32)


def knoll_dither_indices(rgb, palette_rgb, noise01, edge_mask=None, steps=KNOLL_STEPS, error_gain=KNOLL_GAIN,
                         pal_tex=None, flat=None, settings=None):
    """パターンディザ (Knoll): 各画素で、誤差を足しながら一番近い色を steps 回選んで候補を作り、明るさの順に並べて、
    ノイズ (0〜1) で 1 つを選ぶ。候補の平均 (線形の明るさ) が元の色に近づくので、明るさだけでなく色合いも、2 色に限らず
    混ざる (肌の桃色が白と暖色のブロックの混ざりになる)。元の色にちょうど合うブロックがある所では粒が出ず、暗い所で
    明るさの揺らぎが大きすぎることもない (以前の Blue Noise は明るさに一定の揺らぎを足していた)。
    edge_mask (輪郭で小さい) が 0.5 未満の画素は 1 つ目の候補 (一番近い色) にする。
    settings (FLAT_AREA_SETTINGS の値) と pal_tex (palette_tex) を渡すと _knoll_flat_areas で減色する。"""
    from mvcodec.block_rdo import rgb_to_oklab

    if settings is not None:
        return _knoll_flat_areas(rgb, palette_rgb, noise01, edge_mask, steps, error_gain, pal_tex, flat, settings)
    shape = np.asarray(rgb).shape[:2]
    scale = np.array([1.0, CHROMA_WEIGHT, CHROMA_WEIGHT], np.float32)
    pixels = np.asarray(rgb, dtype=np.uint8).reshape(-1, 3)
    # 候補はその画素の色だけで決まるので、同じ色の画素はまとめて 1 回だけ計算する (結果は同じ)。1 フレームの
    # 違う色は、実写で画素の 2〜5 割、アニメ・CG で 1〜2 割。ブラウザ版 (Pyodide) では距離の計算が変換の 1/3 を占めていた
    key = (pixels[:, 0].astype(np.int32) << 16) | (pixels[:, 1].astype(np.int32) << 8) | pixels[:, 2]
    unique_keys, inverse = np.unique(key, return_inverse=True)
    inverse = inverse.reshape(-1)
    src = np.stack([(unique_keys >> 16) & 0xFF, (unique_keys >> 8) & 0xFF, unique_keys & 0xFF], 1).astype(np.uint8)
    pal_rgb = np.clip(np.asarray(palette_rgb, dtype=np.float32), 0, 255)
    pal_lab = rgb_to_oklab(pal_rgb.astype(np.uint8)) * scale
    pal_lin = _srgb_to_linear_np(pal_rgb)
    pal_sq = (pal_lab ** 2).sum(1)
    goal = _srgb_to_linear_np(src)
    err = np.zeros_like(goal)
    cands = np.empty((steps, len(src)), np.int32)
    for i in range(steps):
        attempt = np.clip(goal + err * error_gain, 0, 1)
        lab = _linear_to_oklab_np(attempt) * scale
        c = (pal_sq[None] - 2.0 * lab @ pal_lab.T).argmin(1)
        cands[i] = c
        err += goal - pal_lin[c]
    first = cands[0][inverse]
    order = np.argsort(pal_lab[:, 0][cands], axis=0, kind="stable")
    cands = np.take_along_axis(cands, order, 0)
    n = np.asarray(noise01, dtype=np.float32).reshape(-1)
    pick = np.clip((n * steps).astype(np.int32), 0, steps - 1)
    out = cands[pick, inverse]
    if edge_mask is not None:
        out = np.where(np.asarray(edge_mask, dtype=np.float32).reshape(-1) < 0.5, first, out)
    return out.astype(np.int32).reshape(shape)


# --flat-areas: 色が一定の面 (元の映像で 1 色の空や壁) を、模様の少ないブロック 1 種類で塗る (docs/research/flat_areas.md)。
# 見た目の悪さを J = 平均の色の誤差² + β × 粒の分散 (粒 = 混ぜたブロックの色の散らばり + テクスチャのばらつき²) で測り、
# 平らな面では β を大きく (粒が隠れる所が無い)、それ以外では小さくする。照合の距離には α × テクスチャのばらつき² を足す。
# radius は、パターンディザで混ぜてよい相手の、一番近いブロックからの距離 (OkLab × 100) の上限 (明暗の差が大きい粒を作らない)
# smooth は平らな面のムラを優先し、balance は色の正確さを優先する。β_flat を 1 (混ぜない) にすると、近いブロックの無い色
# (テスト映像の空・紺の背景) がくすむので、平らな面でも混ぜた方が J が小さい色は混ぜる。値はテスト映像・アニメ風・
# グラデーション・パンで測った (docs/research/flat_areas.md の「色のくすみを直す」)
FLAT_AREA_SETTINGS = {
    "smooth": {"alpha_flat": 1.0, "beta_flat": 0.5, "alpha_detail": 0.25, "beta_detail": 0.1, "radius": 12.0},
    "balance": {"alpha_flat": 0.5, "beta_flat": 0.25, "alpha_detail": 0.25, "beta_detail": 0.1, "radius": 12.0},
}
FLAT_AREA_CHOICES = ("off", "smooth", "balance")
# 混ぜてよい相手の距離の上限は max(radius, FLAT_MIX_ERROR_FACTOR × 一番近いブロックまでの距離)。色の近いブロックが無い色
# (コンクリート 16 色のグラデーションなど) では、遠いブロックどうしを混ぜないと色の段になるので、元の色から遠いほど広げる
FLAT_MIX_ERROR_FACTOR = 3.0
# --flat-areas が効くディザ。ほかのディザ (Ordered・誤差拡散) では "off" と同じ
FLAT_AREA_DITHERS = ("blue_noise", "none")
# flat_mask: 局所的に平らとみなす窓と標準偏差 (OkLab × 100)、平らな画素をたどる歩数と、たどった範囲の色の幅の上限、
# 面のふちへ広げるときの隣の画素との色の差の上限
FLAT_WINDOW = 7
FLAT_STD = 0.5
FLAT_REACH = 32
FLAT_RANGE = 1.0
FLAT_GROW = 0.7
# この大きさの正方形がまるごと平らな所に入らない、小さな平らな面は使わない (なめらかな模様が動く映像で、小さな面がコマごとに
# 出たり消えたりして、置き直すブロックとデータが増えていた。パンの合成映像でデータ +16% → +1%)
FLAT_MIN_SIZE = 9
_CHROMA_SCALE = np.array([1.0, CHROMA_WEIGHT, CHROMA_WEIGHT], np.float32)


def _box_mean(img, window):
    """(H, W, C) の window × window の平均 (端は端の画素を繰り返す)。積分画像で計算する。"""
    pad = window // 2
    padded = np.pad(img, ((pad, pad), (pad, pad), (0, 0)), mode="edge").astype(np.float64)
    integral = np.zeros((padded.shape[0] + 1, padded.shape[1] + 1, padded.shape[2]), np.float64)
    integral[1:, 1:] = padded.cumsum(0).cumsum(1)
    h, w = img.shape[:2]
    total = (integral[window:window + h, window:window + w] - integral[:h, window:window + w]
             - integral[window:window + h, :w] + integral[:h, :w])
    return total / (window * window)


def _neighbour_views(axis, step):
    """上下左右の隣へ 1 つずらすときの、(受け取る側, 渡す側) のスライス。"""
    dst = [slice(None), slice(None)]
    src = [slice(None), slice(None)]
    dst[axis] = slice(1, None) if step == 1 else slice(0, -1)
    src[axis] = slice(0, -1) if step == 1 else slice(1, None)
    return tuple(dst), tuple(src)


def _windows(values, size, combine):
    """(H, W) の size × size の窓ごとに combine でまとめた (H − size + 1, W − size + 1)。
    1 方向ずつ、まとめた幅を倍に伸ばしていくので、窓の中を全部調べるより速い。"""
    for axis in (0, 1):
        done = 1
        while done < size:
            step = min(done, size - done)
            ahead, behind = [slice(None)] * 2, [slice(None)] * 2
            ahead[axis], behind[axis] = slice(step, None), slice(None, -step)
            values = combine(values[tuple(ahead)], values[tuple(behind)])
            done += step
    return values


def window_all(values, size):
    """真偽の (H, W) の、size × size の窓がまるごと True か。"""
    return _windows(values, size, np.logical_and)


def window_any(values, size):
    """真偽の (H, W) の、size × size の窓に True があるか。"""
    return _windows(values, size, np.logical_or)


def _ordered_bits(values):
    """float32 を、大小の順番が同じ int32 にする (負の数はビットを反転する)。_ordered_bits_back で元に戻る。"""
    bits = values.view(np.int32)
    return np.where(bits < 0, bits ^ 0x7FFFFFFF, bits)


def _ordered_bits_back(bits):
    return np.where(bits < 0, bits ^ 0x7FFFFFFF, bits).astype(np.int32).view(np.float32)


def flat_mask(rgb, window=FLAT_WINDOW, threshold=FLAT_STD, reach=FLAT_REACH, max_range=FLAT_RANGE, grow=FLAT_GROW,
              min_size=FLAT_MIN_SIZE):
    """元のフレーム (H, W, 3) で「色が一定の面」にある画素 (True) を返す。3 段で決める:
    1. まわり window × window の色 (OkLab × 100) の標準偏差が threshold 未満 (局所的に平ら)
    2. 1 の画素を上下左右に reach 歩までたどって届く範囲の色の幅 (最大 − 最小) が max_range 未満
       (空のゆるいグラデーションは局所的には平らでも、たどると色が変わるので外れる。外さないと単色の帯になる)
    3. 面のふち (窓の半分の幅) は 1 で平らにならないので、平らな画素の隣で色の差が grow 未満の画素へ広げる
       (広げないと、面のまわりに別のブロックの輪ができる)
    4. min_size × min_size の正方形がまるごと平らな所に入る画素だけ残す (小さな面を除く)"""
    from mvcodec.block_rdo import rgb_to_oklab

    rgb = np.asarray(rgb, dtype=np.uint8)
    lab = rgb_to_oklab(rgb.reshape(-1, 3)).reshape(*rgb.shape[:2], 3).astype(np.float64)  # OkLab × 100
    variance = sum3(_box_mean(lab * lab, window) - _box_mean(lab, window) ** 2)
    flat = np.sqrt(np.maximum(variance, 0.0)) < threshold
    if not flat.any():
        return flat
    if reach > 0:
        # 最大と最小をまとめて伝える: (色, −色) の最大を隣から受け取る。平らでない画素は cap (−∞) で打ち消して、
        # 平らな画素どうしだけでつながるようにする
        # 小数の大小は、順番を保つ整数 (_ordered_bits) にして比べる。結果は同じで、ブラウザ版 (Pyodide) では
        # np.maximum が float32 の約 5 倍速い (この繰り返しが、平らな面の多い映像の変換時間の約 3 割だった)
        cap = _ordered_bits(np.where(flat, np.float32(np.inf), np.float32(-np.inf)))[..., None]
        extreme = np.minimum(_ordered_bits(np.concatenate([lab, -lab], axis=-1).astype(np.float32)), cap)
        spread_to = np.empty_like(extreme)
        views = [_neighbour_views(axis, step) for axis in (0, 1) for step in (1, -1)]
        for i in range(reach):
            spread_to[...] = extreme
            for dst, src in views:
                np.maximum(spread_to[dst], extreme[src], out=spread_to[dst])
            np.minimum(spread_to, cap, out=spread_to)
            if i % 8 == 7 and np.array_equal(spread_to, extreme):
                break
            extreme, spread_to = spread_to, extreme
        extreme = _ordered_bits_back(extreme)
        hi, neg_lo = extreme[..., :3], extreme[..., 3:]
        with np.errstate(invalid="ignore"):
            flat &= np.sqrt(sum3((hi + neg_lo) ** 2)) < max_range
    # 角まで届くよう、上下左右に (窓の半分の幅) × 2 歩まで広げる
    # 隣どうしの色の差は変わらず、向きを替えても同じなので、縦と横で 1 回ずつだけ求める
    links = []
    for axis in (0, 1):
        dst, src = _neighbour_views(axis, 1)
        close = sum3((lab[dst] - lab[src]) ** 2) < grow * grow
        links += [(dst, src, close), (src, dst, close)]
    for _ in range(2 * (window // 2) + 1):
        grown = flat.copy()
        for dst, src, close in links:
            grown[dst] |= flat[src] & close
        if np.array_equal(grown, flat):
            break
        flat = grown
    if min_size > 1 and flat.any():
        pad = min_size // 2
        inside = window_all(np.pad(flat, pad), min_size)
        flat &= window_any(np.pad(inside, pad), min_size)
    return flat


class ColorMemory:
    """前のコマまでに求めた色の答えを、パレットごとに覚えておく。動画の隣のコマは色の多くが同じなので、新しい色だけを計算する。

    ブラウザ版だけが使う (mvcodec/web_speed.py)。ブラウザの numpy は色を 1 つずつ計算するので、一緒に計算する色が違っても答えは
    同じ。Windows 版の numpy (OpenBLAS) は、まとめ方で最後の桁が変わることがあるので使わない。"""

    LIMIT = 200_000  # 1 つのパレットで覚える色の数。超えたら覚え直す
    PALETTES = 4     # 平らな面とそれ以外で 2 つずつ使う。場面 (GOP) が替わっても戻ってくることがあるので、前の場面の分も残す

    def __init__(self):
        self._tables = {}

    def size(self):
        return max((len(table[0]) for table in self._tables.values()), default=0)

    def lookup(self, palette, keys, solve):
        """小さい順に並べた色 keys (U,) の答え。solve(新しい色) は、最後の軸が色の配列の組を返す。"""
        table = self._tables.pop(palette, None)
        if table is None:
            table = (keys, *solve(keys))
        else:
            at = np.searchsorted(table[0], keys)
            known = table[0][np.minimum(at, len(table[0]) - 1)] == keys
            fresh = keys[~known]
            if len(fresh) and len(table[0]) + len(fresh) > self.LIMIT:
                table = (keys, *solve(keys))
            elif len(fresh):
                # 色が 1 つだけの計算は、numpy の足す順番が変わる。2 つにして、いつもと同じ順番で計算する
                found = solve(np.repeat(fresh, 2)) if len(fresh) == 1 else solve(fresh)
                table = tuple(np.insert(old, at[~known], new[..., :len(fresh)], axis=-1)
                              for old, new in zip(table, (fresh, *found)))
        self._tables[palette] = table
        while len(self._tables) > self.PALETTES:
            del self._tables[next(iter(self._tables))]
        at = np.searchsorted(table[0], keys)
        return tuple(values[..., at] for values in table[1:])


# web_speed.install が ColorMemory を入れる。None なら毎回計算する
color_memory = None


def _knoll_group(keys, noise, inverse, pal_lin, pal_lab, pal_tex, pair, alpha, beta, radius, steps, error_gain):
    """_knoll_flat_areas の 1 組 (同じ α, β の画素): 色ごとの候補を作り、(画素ごとの番号, 一番近いブロック) を返す。
    keys は違う色 (U,) の 0xRRGGBB (小さい順)、inverse は画素から色への番号、noise は画素ごとのノイズ (0〜1)。"""

    def solve(colors):
        src = np.stack([(colors >> 16) & 0xFF, (colors >> 8) & 0xFF, colors & 0xFF], 1).astype(np.uint8)
        return _knoll_colors(src, pal_lin, pal_lab, pal_tex, pair, alpha, beta, radius, steps, error_gain)

    if color_memory is None or len(keys) == 1:
        first, cands, mixed = solve(keys)
    else:
        palette = (pal_lin.tobytes(), pal_tex.tobytes(), alpha, beta, radius, steps, error_gain)
        first, cands, mixed = color_memory.lookup(palette, keys, solve)
    one = first[inverse]
    if beta >= 1.0:  # 混ぜない (単色)
        return one, one
    pick = np.clip((noise * steps).astype(np.int32), 0, steps - 1)
    return np.where(mixed[inverse], cands[pick, inverse], one), one


def _knoll_colors(src, pal_lin, pal_lab, pal_tex, pair, alpha, beta, radius, steps, error_gain):
    """色 src (U, 3) の uint8 ごとの (一番近いブロック (U,), 明るさ順の混ぜる候補 (steps, U), 混ぜるか (U,))。"""
    pal_w = pal_lab * _CHROMA_SCALE
    pal_sq = (pal_w ** 2).sum(1)
    pen = alpha * pal_tex ** 2
    goal = _srgb_to_linear_np(src)
    goal_lab = _linear_to_oklab_np(goal)
    first = (pal_sq[None] - 2.0 * (goal_lab * _CHROMA_SCALE) @ pal_w.T + pen[None]).argmin(1)
    if beta >= 1.0:
        return first, first[None], np.zeros(len(first), bool)
    limit = np.maximum(radius, FLAT_MIX_ERROR_FACTOR * np.sqrt(sum3((pal_lab[first] - goal_lab) ** 2)))
    blocked = pair[first] > limit[:, None]  # (U, K): 混ぜてはいけない相手
    err = np.zeros_like(goal)
    cands = np.empty((steps, len(src)), np.int32)
    for i in range(steps):
        lab = _linear_to_oklab_np(np.clip(goal + err * error_gain, 0, 1)) * _CHROMA_SCALE
        d = pal_sq[None] - 2.0 * lab @ pal_w.T + pen[None]
        d[blocked] = np.inf
        c = d.argmin(1)
        cands[i] = c
        err += goal - pal_lin[c]
    mix_lab = _linear_to_oklab_np(pal_lin[cands].mean(0))
    j_mix = sum3((mix_lab - goal_lab) ** 2) + beta * (
        sum3((pal_lab[cands] - mix_lab[None]) ** 2) + pal_tex[cands] ** 2).mean(0)
    j_one = sum3((pal_lab[first] - goal_lab) ** 2) + beta * pal_tex[first] ** 2
    order = np.argsort(pal_lab[:, 0][cands], axis=0, kind="stable")
    return first, np.take_along_axis(cands, order, 0), j_mix < j_one


def _knoll_flat_areas(rgb, palette_rgb, noise01, edge_mask, steps, error_gain, pal_tex, flat, settings):
    """--flat-areas のパターンディザ。knoll_dither_indices に次の 3 つを足したもの:
    1. 照合の距離に α × テクスチャのばらつき² を足す (模様の強いブロックを避ける)
    2. 混ぜる候補を、一番近いブロックから OkLab × 100 で max(radius, FLAT_MIX_ERROR_FACTOR × 一番近いブロックまでの距離)
       以内のブロックに限る (近い色で表せるのに、明暗の差が大きい粒を作らない)
    3. 混ぜた結果の J (平均の色の誤差² + β × 粒の分散) が単色より小さい色だけ混ぜる (β ≥ 1 なら混ぜない)
    平らな面 (flat) とそれ以外で (α, β) を変える。色ごとの計算は knoll_dither_indices と同じく違う色の数だけ。"""
    shape = np.asarray(rgb).shape[:2]
    pixels = np.asarray(rgb, dtype=np.uint8).reshape(-1, 3)
    noise = np.asarray(noise01, dtype=np.float32).reshape(-1)
    is_flat = np.zeros(len(pixels), bool) if flat is None else np.asarray(flat, bool).reshape(-1)
    pal_lin = _srgb_to_linear_np(np.clip(np.asarray(palette_rgb, dtype=np.float32), 0, 255))
    pal_lab = _linear_to_oklab_np(pal_lin)
    tex = np.zeros(len(pal_lin), np.float32) if pal_tex is None else np.asarray(pal_tex, np.float32)
    pair = np.sqrt(((pal_lab[:, None] - pal_lab[None]) ** 2).sum(-1))
    out = np.empty(len(pixels), np.int32)
    one = np.empty(len(pixels), np.int32)
    for selected, alpha, beta in ((is_flat, settings["alpha_flat"], settings["beta_flat"]),
                                  (~is_flat, settings["alpha_detail"], settings["beta_detail"])):
        if not selected.any():
            continue
        part = pixels[selected]
        key = (part[:, 0].astype(np.int32) << 16) | (part[:, 1].astype(np.int32) << 8) | part[:, 2]
        unique_keys, inverse = np.unique(key, return_inverse=True)
        out[selected], one[selected] = _knoll_group(unique_keys, noise[selected], inverse.reshape(-1), pal_lin, pal_lab,
                                                    tex, pair, alpha, beta, settings["radius"], steps, error_gain)
    if edge_mask is not None:
        out = np.where(np.asarray(edge_mask, dtype=np.float32).reshape(-1) < 0.5, one, out)
    return out.reshape(shape)


def rgb_to_oklab_torch(rgb_tensor):
    import torch
    rgb = rgb_tensor / 255.0
    mask = rgb > 0.04045
    linear = torch.where(mask, torch.pow((rgb + 0.055) / 1.055, 2.4), rgb / 12.92)
    
    m1 = torch.tensor([
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005]
    ], dtype=rgb_tensor.dtype, device=rgb_tensor.device)
    lms = torch.matmul(linear, m1.T)
    
    lms_ = torch.sign(lms) * torch.pow(torch.abs(lms), 1.0/3.0)
    
    m2 = torch.tensor([
        [ 0.2104542553,  0.7936177850, -0.0040720468],
        [ 1.9779984951, -2.4285922050,  0.4505937099],
        [ 0.0259040371,  0.7827717662, -0.8086757660]
    ], dtype=rgb_tensor.dtype, device=rgb_tensor.device)
    return torch.matmul(lms_, m2.T)


def linear_to_oklab_torch(linear):
    """線形 RGB (0〜1) の tensor を OkLab にする (rgb_to_oklab_torch の後半と同じ)。"""
    import torch

    m1 = torch.tensor([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
                       [0.0883024619, 0.2817188376, 0.6299787005]], dtype=linear.dtype, device=linear.device)
    m2 = torch.tensor([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
                       [0.0259040371, 0.7827717662, -0.8086757660]], dtype=linear.dtype, device=linear.device)
    lms = torch.matmul(linear, m1.T)
    return torch.matmul(torch.sign(lms) * torch.pow(torch.abs(lms), 1.0 / 3.0), m2.T)


def knoll_dither_torch(img_rgb, pal_rgb, noise01, edge_mask=None, chroma_weight=CHROMA_WEIGHT, steps=KNOLL_STEPS,
                       error_gain=KNOLL_GAIN):
    """knoll_dither_indices の GPU (PyTorch) 版。img_rgb は (H, W, 3) の 0〜255、pal_rgb は (K, 3)、noise01 と edge_mask は
    (H, W)。戻り値は (H, W) のパレット番号 (long)。"""
    import torch

    h, w = img_rgb.shape[:2]
    scale = torch.tensor([1.0, chroma_weight, chroma_weight], dtype=torch.float32, device=img_rgb.device)

    def to_linear(rgb):
        c = rgb / 255.0
        return torch.where(c > 0.04045, torch.pow((c + 0.055) / 1.055, 2.4), c / 12.92)

    goal = to_linear(img_rgb.reshape(-1, 3))
    pal_lin = to_linear(pal_rgb)
    pal_lab = linear_to_oklab_torch(pal_lin) * scale
    # 1 回ごとの演算の数を減らす (DirectML は小さな演算ごとの手間が大きい): 線形 RGB は 0 以上なので LMS も 0 以上で、
    # 立方根は pow だけでよい。OkLab への 2 つ目の行列に色合いの重みを掛けておき、距離は |p|^2 - 2 x.p で比べる
    m1t = torch.tensor([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
                        [0.0883024619, 0.2817188376, 0.6299787005]], dtype=torch.float32, device=img_rgb.device).T
    m2s = torch.tensor([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
                        [0.0259040371, 0.7827717662, -0.8086757660]], dtype=torch.float32, device=img_rgb.device).T * scale
    pal_t2 = (pal_lab * -2.0).T.contiguous()
    pal_sq = (pal_lab ** 2).sum(1)
    err = torch.zeros_like(goal)
    cands = []
    for _ in range(steps):
        attempt = torch.clamp(goal + err * error_gain, 0, 1)
        lab = torch.pow(attempt @ m1t, 1.0 / 3.0) @ m2s
        c = torch.argmin(torch.addmm(pal_sq, lab, pal_t2), dim=1)
        cands.append(c)
        err = err + (goal - pal_lin[c])
    cands = torch.stack(cands)
    first = cands[0]
    # 候補を明るさの順に並べて pick 番目を取る。並べ替え (argsort) は DirectML で遅いので、各候補の順位を比べて数える
    lum = pal_lab[:, 0][cands]
    idx = torch.arange(steps, device=img_rgb.device).view(steps, 1, 1)
    before = (lum.unsqueeze(1) < lum.unsqueeze(0)) | ((lum.unsqueeze(1) == lum.unsqueeze(0)) & (idx.transpose(0, 1) < idx))
    rank = before.sum(0)  # rank[i]: 候補 i より前に並ぶ候補の数
    pick = torch.clamp((noise01.reshape(1, -1) * steps).long(), 0, steps - 1)
    slot = torch.argmax((rank == pick).int(), dim=0)
    out = torch.gather(cands, 0, slot.unsqueeze(0))[0]
    if edge_mask is not None:
        out = torch.where(edge_mask.reshape(-1) < 0.5, first, out)
    return out.view(h, w)

