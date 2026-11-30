"""絵を比べる数値と、壊れた絵の確かめ (numpy だけ。scripts/compare_mmd_quality.py が使う)。

絵は numpy の配列。色は (H, W, 3) か (H, W, 4) の uint8 (0〜255)、形 (シルエット・領域) は (H, W) の bool。

- psnr・ssim・gradient_edges・edge_fscore・silhouette_iou: 基準の絵とのずれの数値 (docs/research/mmd_quality_compare_2026-11.md)
- coverage・extra・lost_components: 形の欠けと余り (基準のシルエットに対して)
- validity: 空・透明・一色・NaN の絵を見つける
- colour_bleeding: 領域の中に、基準のその領域に無い色が混ざっている画素の割合
- flicker: 短い連番の、コマ間の差の外れ値

数値は絵を見る代わりにはならない。どれも「どこを見るか」を決める目安。
"""
from __future__ import annotations

import math

import numpy as np

# --- 基本 ---


def luma(rgb) -> np.ndarray:
    """明るさ (BT.601。0〜255 の実数)。rgb は (..., 3 以上) で、先頭の 3 チャンネルを使う。"""
    a = np.asarray(rgb, np.float64)
    return a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114


def _box_sum(mask: np.ndarray, radius: int) -> np.ndarray:
    """各画素の (2r+1)×(2r+1) の中の真の数 (範囲の外は偽)。"""
    size = 2 * radius + 1
    padded = np.pad(mask.astype(np.int32), radius)
    out = padded
    for axis in (0, 1):
        c = np.cumsum(out, axis=axis, dtype=np.int64)
        c = np.concatenate([np.zeros_like(np.take(c, [0], axis=axis)), c], axis=axis)
        n = c.shape[axis]
        out = np.take(c, np.arange(size, n), axis=axis) - np.take(c, np.arange(0, n - size), axis=axis)
    return out


def dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    """真の領域を四角 (半径 radius 画素) で太らせる。"""
    mask = np.asarray(mask, bool)
    if radius <= 0:
        return mask.copy()
    return _box_sum(mask, radius) > 0


def erode(mask: np.ndarray, radius: int) -> np.ndarray:
    """真の領域を四角 (半径 radius 画素) で細らせる。絵の外は真として扱う (絵の端で削らない)。"""
    mask = np.asarray(mask, bool)
    if radius <= 0:
        return mask.copy()
    return ~dilate(~mask, radius)


# --- ずれの数値 ---


def psnr(a, b, mask: np.ndarray | None = None, peak: float = 255.0):
    """PSNR (dB)。同じなら inf。mask (H, W) があればその画素だけ。mask が空なら None。"""
    a = np.asarray(a, np.float64)
    b = np.asarray(b, np.float64)
    if a.shape != b.shape:
        raise ValueError(f"絵の大きさが違います: {a.shape} と {b.shape}")
    diff = (a - b) ** 2
    if mask is not None:
        mask = np.asarray(mask, bool)
        if not mask.any():
            return None
        diff = diff[mask]
    mse = float(diff.mean())
    return math.inf if mse == 0 else 10 * math.log10(peak * peak / mse)


def _gaussian(size: int, sigma: float) -> np.ndarray:
    x = np.arange(size) - (size - 1) / 2
    w = np.exp(-(x * x) / (2 * sigma * sigma))
    return w / w.sum()


def _filter_valid(img: np.ndarray, w: np.ndarray) -> np.ndarray:
    """分けられるフィルター (縦・横の同じ重み) を、はみ出さない範囲で掛ける。"""
    n = len(w)
    h, wd = img.shape
    out = np.zeros((h - n + 1, wd))
    for k in range(n):
        out += w[k] * img[k:h - n + 1 + k]
    final = np.zeros((h - n + 1, wd - n + 1))
    for k in range(n):
        final += w[k] * out[:, k:wd - n + 1 + k]
    return final


def ssim(a, b, window: int = 11, sigma: float = 1.5, peak: float = 255.0) -> float:
    """SSIM (明るさだけで見る。ガウス窓 11×11、σ 1.5、はみ出さない範囲の平均)。絵が窓より小さければ窓を小さくする。
    -1〜1 で、1 が同じ。"""
    x = luma(a) if np.asarray(a).ndim == 3 else np.asarray(a, np.float64)
    y = luma(b) if np.asarray(b).ndim == 3 else np.asarray(b, np.float64)
    if x.shape != y.shape:
        raise ValueError(f"絵の大きさが違います: {x.shape} と {y.shape}")
    side = min(window, x.shape[0], x.shape[1])
    if side % 2 == 0:
        side -= 1
    side = max(1, side)
    w = _gaussian(side, sigma * side / window)
    c1, c2 = (0.01 * peak) ** 2, (0.03 * peak) ** 2
    mx, my = _filter_valid(x, w), _filter_valid(y, w)
    vx = _filter_valid(x * x, w) - mx * mx
    vy = _filter_valid(y * y, w) - my * my
    cxy = _filter_valid(x * y, w) - mx * my
    value = ((2 * mx * my + c1) * (2 * cxy + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2))
    return float(np.clip(value.mean(), -1.0, 1.0))


def gradient_edges(gray: np.ndarray, threshold: float = 20.0) -> np.ndarray:
    """輪郭 (明るさの勾配の大きい画素)。勾配は Sobel を、段差の高さと同じ単位にしたもの (段差 c なら隣り合う 2 画素で c)。
    threshold は gray と同じ単位 (0〜255 の明るさなら 20 前後)。"""
    g = np.pad(np.asarray(gray, np.float64), 1, mode="edge")
    dx = g[:, 2:] - g[:, :-2]
    dy = g[2:, :] - g[:-2, :]
    gx = (dx[:-2, :] + 2 * dx[1:-1, :] + dx[2:, :]) / 4
    gy = (dy[:, :-2] + 2 * dy[:, 1:-1] + dy[:, 2:]) / 4
    return np.hypot(gx, gy) > threshold


def edge_fscore(a: np.ndarray, b: np.ndarray, tolerance: int = 2) -> float:
    """2 つの輪郭 (bool) の F 値。tolerance 画素の中で重なれば合っているとする。どちらも輪郭が無ければ 1、片方だけなら 0。"""
    a = np.asarray(a, bool)
    b = np.asarray(b, bool)
    if not a.any() and not b.any():
        return 1.0
    if not a.any() or not b.any():
        return 0.0
    precision = float((b & dilate(a, tolerance)).sum() / b.sum())
    recall = float((a & dilate(b, tolerance)).sum() / a.sum())
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


# --- 形 ---


def silhouette_iou(a: np.ndarray, b: np.ndarray) -> float:
    """シルエットの IoU (共通 ÷ 合わせた分)。どちらも空なら 1。"""
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    union = int((a | b).sum())
    return 1.0 if union == 0 else float((a & b).sum() / union)


def coverage(var: np.ndarray, ref: np.ndarray) -> float:
    """基準 ref のシルエットのうち、var が覆っている割合 (1 − 欠け)。ref が空なら 1。"""
    var, ref = np.asarray(var, bool), np.asarray(ref, bool)
    total = int(ref.sum())
    return 1.0 if total == 0 else float((var & ref).sum() / total)


def extra(var: np.ndarray, ref: np.ndarray) -> float:
    """var のシルエットのうち、基準 ref に無い割合 (はみ出し)。var が空なら 0。"""
    var, ref = np.asarray(var, bool), np.asarray(ref, bool)
    total = int(var.sum())
    return 0.0 if total == 0 else float((var & ~ref).sum() / total)


def label_components(mask: np.ndarray) -> tuple[np.ndarray, int]:
    """つながった領域に 1 から番号を付ける (8 近傍)。(番号の絵 int32、領域の数)。行ごとの連なりをつなぐ。"""
    mask = np.asarray(mask, bool)
    h, w = mask.shape
    runs = []          # (行, 開始, 終了(含まない))
    row_runs = []      # 行ごとの runs の番号の範囲
    for y in range(h):
        line = np.concatenate([[False], mask[y], [False]]).astype(np.int8)
        change = np.flatnonzero(np.diff(line))
        starts, ends = change[0::2], change[1::2]
        first = len(runs)
        runs.extend((y, int(s), int(e)) for s, e in zip(starts, ends))
        row_runs.append((first, len(runs)))
    parent = list(range(len(runs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for y in range(1, h):
        p0, p1 = row_runs[y - 1]
        c0, c1 = row_runs[y]
        i = p0
        for j in range(c0, c1):
            _, s, e = runs[j]
            while i < p1 and runs[i][2] < s:      # 前の行の連なりが、j の左端より完全に左 (斜めもつながるので < s)
                i += 1
            k = i
            while k < p1 and runs[k][1] <= e:     # 前の行の連なりの左端が j の右端 (含む) の 1 つ右まで
                a, b = find(k), find(j)
                if a != b:
                    parent[max(a, b)] = min(a, b)
                k += 1
    labels = np.zeros((h, w), np.int32)
    names = {}
    for index, (y, s, e) in enumerate(runs):
        root = find(index)
        if root not in names:
            names[root] = len(names) + 1
        labels[y, s:e] = names[root]
    return labels, len(names)


def lost_components(ref: np.ndarray, var: np.ndarray, min_area: int = 9, min_overlap: float = 0.5) -> list[dict]:
    """基準のシルエットの部品 (つながった領域) のうち、var が min_overlap 未満しか覆っていないもの。面積の大きい順。
    min_area 未満の小さな部品は数えない。各項目: area・covered (覆っている割合)・centroid ([y, x])・bbox ([y0, x0, y1, x1])。"""
    ref, var = np.asarray(ref, bool), np.asarray(var, bool)
    labels, count = label_components(ref)
    if count == 0:
        return []
    area = np.bincount(labels.ravel(), minlength=count + 1)
    inside = np.bincount(labels[var & ref].ravel(), minlength=count + 1)
    out = []
    for n in range(1, count + 1):
        if area[n] < min_area:
            continue
        covered = float(inside[n] / area[n])
        if covered < min_overlap:
            ys, xs = np.nonzero(labels == n)
            out.append({"area": int(area[n]), "covered": covered,
                        "centroid": [float(ys.mean()), float(xs.mean())],
                        "bbox": [int(ys.min()), int(xs.min()), int(ys.max()) + 1, int(xs.max()) + 1]})
    return sorted(out, key=lambda item: -item["area"])


# --- 壊れた絵 ---

UNIFORM_STD = 0.5   # 0〜255 の単位で、色のばらつき (標準偏差) がこれ未満なら「一色」


def validity(image, mask: np.ndarray | None = None, expected_shape: tuple | None = None) -> dict:
    """絵が使えるか。{"ok", "problems", "std"}。problems:
    shape (大きさ・チャンネル数が違う)・non_finite (NaN・inf)・all_transparent (アルファが全部 0)・
    uniform (mask の中 (無ければアルファのある所) が一色)。"""
    a = np.asarray(image)
    problems = []
    if expected_shape is not None and tuple(a.shape) != tuple(expected_shape):
        problems.append("shape")
    if a.ndim != 3 or a.shape[2] not in (3, 4):
        problems.append("shape")
        return {"ok": False, "problems": sorted(set(problems)), "std": None}
    if a.dtype.kind == "f" and not np.isfinite(a).all():
        problems.append("non_finite")
    values = np.nan_to_num(a.astype(np.float64), nan=0.0, posinf=0.0, neginf=0.0)
    alpha = values[..., 3] if a.shape[2] == 4 else None
    if alpha is not None and alpha.max() <= 0:
        problems.append("all_transparent")
    if mask is not None:
        area = np.asarray(mask, bool)
    elif alpha is not None:
        area = alpha > 0
    else:
        area = np.ones(a.shape[:2], bool)
    std = None
    if area.any():
        std = float(values[..., :3][area].std(axis=0).max())
        if std < UNIFORM_STD:
            problems.append("uniform")
    return {"ok": not problems, "problems": sorted(set(problems)), "std": std}


# --- 色のにじみ ---

def rgb_to_lab(rgb) -> np.ndarray:
    """sRGB (0〜255、(..., 3)) → CIE Lab (D65)。"""
    c = np.asarray(rgb, np.float64)[..., :3] / 255.0
    linear = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = linear @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def srgb_to_linear(rgb) -> np.ndarray:
    c = np.asarray(rgb, np.float64)[..., :3] / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def chromaticity(rgb) -> np.ndarray:
    """色合い: 線形の RGB を合計で割った (r, b) (0〜1)。明るさを掛けても変わらない (陰・面の明るさ違いで変わらない)。"""
    lin = srgb_to_linear(rgb)
    total = np.maximum(lin.sum(axis=-1, keepdims=True), 1e-6)
    return (lin / total)[..., [0, 2]]


BLEED_BIN = 0.02         # パレットを作るときの、色合いの升の幅
BLEED_MIN_SHARE = 0.005  # 領域の画素のこの割合以上ある色合いを、その領域のパレットに入れる
BLEED_CHROMA = 0.06      # パレットのどの色合いからも (r, b) の色合いでこれ以上離れていたら、にじみ
BLEED_LIGHTNESS = 40.0   # 領域の明るさの範囲 (L* の 2〜98 %) からこれ以上はみ出していたら、にじみ
BLEED_DARK = 10.0        # L* がこれ未満の暗い画素は色合いが不安定なので、色合いの判定に使わない


def colour_bleeding(var_rgb, var_covered: np.ndarray, ref_rgb, region: np.ndarray, *, chroma: float = BLEED_CHROMA,
                    lightness: float = BLEED_LIGHTNESS, min_share: float = BLEED_MIN_SHARE) -> dict:
    """色のにじみ: 領域 region (H, W) の中で、var の色が基準 ref のその領域の「パレット」から遠い画素の割合。

    パレット: ref の領域の画素の色合い (chromaticity) を BLEED_BIN の升に分け、領域の min_share 以上を占める升の平均を、
    その領域の色合いとする。明るさは L* の 2〜98 % の範囲を使う。
    にじみの画素: var が覆っている (var_covered) 領域の画素で、色合いがパレットのどの色合いからも chroma 以上離れている
    (L* が BLEED_DARK 以上のとき)、または L* が範囲から lightness 以上はみ出している。色合いは明るさを掛けても変わらないので、
    陰や面の明るさ違いはにじみに数えない (明るさが範囲に入っている間)。同じ系統の色の中の違い (髪の濃い黄色と薄い黄色) は見ない。
    返す値: fraction (にじみ ÷ 数えた画素。領域が空なら None)・pixels (にじみの数)・counted (数えた画素)。"""
    region = np.asarray(region, bool)
    covered = np.asarray(var_covered, bool)
    if not region.any():
        return {"fraction": None, "pixels": 0, "counted": 0}
    ref_pixels = np.asarray(ref_rgb)[region]
    cr = chromaticity(ref_pixels)
    keys = np.floor(cr / BLEED_BIN).astype(np.int64)
    _unique, inverse, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    inverse = inverse.ravel()
    means = np.stack([np.bincount(inverse, weights=cr[:, c]) / counts for c in range(2)], axis=1)
    keep = counts >= max(1.0, min_share * len(cr))
    palette = means[keep] if keep.any() else means[[int(counts.argmax())]]
    ref_l = rgb_to_lab(ref_pixels)[:, 0]
    low, high = np.percentile(ref_l, [2, 98])
    count_mask = region & covered
    counted = int(count_mask.sum())
    if counted == 0:
        return {"fraction": None, "pixels": 0, "counted": 0}
    var_pixels = np.asarray(var_rgb)[count_mask]
    lab_l = rgb_to_lab(var_pixels)[:, 0]
    distance = np.sqrt(((chromaticity(var_pixels)[:, None, :] - palette[None]) ** 2).sum(axis=2)).min(axis=1)
    off_colour = (distance >= chroma) & (lab_l >= BLEED_DARK)
    off_light = (lab_l < low - lightness) | (lab_l > high + lightness)
    pixels = int((off_colour | off_light).sum())
    return {"fraction": pixels / counted, "pixels": pixels, "counted": counted}


# --- ちらつき ---

FLICKER_K = 3.0


def _outliers(values: np.ndarray, k: float = FLICKER_K) -> list[int]:
    if len(values) < 3:
        return []
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median))) * 1.4826
    spread = max(mad, 0.25 * median, 1e-9)
    return [int(i) for i in np.flatnonzero(values > median + k * spread)]


def flicker(frames, baseline=None) -> dict:
    """短い連番 (明るさの絵 (H, W) のリスト) の、コマ間の差 (平均の絶対差) と、その外れ値。

    diffs[t] は t コマ目と t+1 コマ目の差。outliers は、diffs の中央値 + 3 × max(MAD, 中央値の 1/4) を超える t。
    max_over_median は最大 ÷ 中央値 (動きが一定なら 1 に近い)。baseline (同じ連番を基準の描き方で作ったときの diffs) があれば、
    差 ÷ 基準の差 (relative) の最大 ÷ 中央値 (relative_max_over_median) も返す: 基準の動きの速さの変化を取り除いた、
    その描き方だけの跳び。"""
    arrays = [np.asarray(f, np.float64) for f in frames]
    diffs = [float(np.abs(arrays[i + 1] - arrays[i]).mean()) for i in range(len(arrays) - 1)]
    d = np.array(diffs)
    out = {"diffs": diffs, "mean": float(d.mean()) if len(d) else 0.0, "median": float(np.median(d)) if len(d) else 0.0,
           "max": float(d.max()) if len(d) else 0.0, "outliers": _outliers(d)}
    out["max_over_median"] = out["max"] / out["median"] if out["median"] > 1e-12 else 0.0
    if baseline is not None and len(d):
        base = np.asarray(baseline, np.float64)[:len(d)]
        d = d[:len(base)]
        if len(base):
            floor = max(1e-6, 0.1 * float(np.median(base)))
            relative = d / np.maximum(base, floor)
            median = float(np.median(relative))
            out["relative"] = [float(v) for v in relative]
            out["relative_max_over_median"] = float(relative.max() / median) if median > 1e-12 else 0.0
            out["relative_outliers"] = _outliers(relative)
    return out
