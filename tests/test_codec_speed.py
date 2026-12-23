"""速くした関数 (flat_mask・estimate_motion) が、v6.47.0 の書き方と 1 つも違わない結果を返す。

ここの reference_* は v6.47.0 の実装の写し。速くするときに直さない (比べる相手)。"""
import sys
from pathlib import Path

import numpy as np
import pytest
from numpy.lib.stride_tricks import sliding_window_view

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mvcodec.block_rdo import rgb_to_oklab, sum3  # noqa: E402
from mvcodec.color import (FLAT_GROW, FLAT_MIN_SIZE, FLAT_RANGE, FLAT_REACH, FLAT_STD, FLAT_WINDOW, flat_mask,  # noqa: E402
                           window_all, window_any)
from mvcodec.motion import (GLOBAL_SEARCH_RANGE, MV_BLOCK, MV_MIN_GAIN, MV_RANGE, candidate_vectors,  # noqa: E402
                            downscale_factor, estimate_global_motion, estimate_motion, vector_limit)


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


def reference_flat_mask(rgb, window=FLAT_WINDOW, threshold=FLAT_STD, reach=FLAT_REACH, max_range=FLAT_RANGE, grow=FLAT_GROW,
              min_size=FLAT_MIN_SIZE):
    rgb = np.asarray(rgb, dtype=np.uint8)
    lab = rgb_to_oklab(rgb.reshape(-1, 3)).reshape(*rgb.shape[:2], 3).astype(np.float64)  # OkLab × 100
    variance = (_box_mean(lab * lab, window) - _box_mean(lab, window) ** 2).sum(-1)
    flat = np.sqrt(np.maximum(variance, 0.0)) < threshold
    if not flat.any():
        return flat
    if reach > 0:
        # 最大と最小をまとめて伝える: (色, −色) の最大を隣から受け取る。平らでない画素は cap (−∞) で打ち消して、
        # 平らな画素どうしだけでつながるようにする
        cap = np.where(flat, np.float32(np.inf), np.float32(-np.inf))[..., None]
        extreme = np.minimum(np.concatenate([lab, -lab], axis=-1).astype(np.float32), cap)
        for i in range(reach):
            spread_to = extreme.copy()
            for axis in (0, 1):
                for step in (1, -1):
                    dst, src = _neighbour_views(axis, step)
                    np.maximum(spread_to[dst], extreme[src], out=spread_to[dst])
            np.minimum(spread_to, cap, out=spread_to)
            if i % 8 == 7 and np.array_equal(spread_to, extreme):
                break
            extreme = spread_to
        hi, neg_lo = extreme[..., :3], extreme[..., 3:]
        with np.errstate(invalid="ignore"):
            flat &= np.sqrt(((hi + neg_lo) ** 2).sum(-1)) < max_range
    # 角まで届くよう、上下左右に (窓の半分の幅) × 2 歩まで広げる
    # 隣どうしの色の差は変わらないので、上下左右それぞれ 1 回だけ求める
    links = []
    for axis in (0, 1):
        for step in (1, -1):
            dst, src = _neighbour_views(axis, step)
            links.append((dst, src, ((lab[dst] - lab[src]) ** 2).sum(-1) < grow * grow))
    for _ in range(2 * (window // 2) + 1):
        grown = flat.copy()
        for dst, src, close in links:
            grown[dst] |= flat[src] & close
        if np.array_equal(grown, flat):
            break
        flat = grown
    if min_size > 1 and flat.any():
        pad = min_size // 2
        inside = np.lib.stride_tricks.sliding_window_view(np.pad(flat, pad), (min_size, min_size)).all(axis=(-1, -2))
        flat &= np.lib.stride_tricks.sliding_window_view(np.pad(inside, pad), (min_size, min_size)).any(axis=(-1, -2))
    return flat


class _Shifter:
    """前フレームを端の値で margin だけ広げておき、(dx, dy) ずらした画像をコピーせずに取り出す。

    shifted(dx, dy)[y][x] = prev[clamp(y + dy)][clamp(x + dx)]  (|dx|, |dy| <= margin)
    毎回 clip した番号で引く (fancy indexing) より速い。"""

    def __init__(self, prev2d, margin):
        self.margin = margin
        self.height, self.width = prev2d.shape
        self.padded = np.pad(prev2d, margin, mode="edge")

    def mismatch(self, cur2d, dx, dy, out=None):
        m = self.margin
        shifted = self.padded[m + dy:m + dy + self.height, m + dx:m + dx + self.width]
        return np.not_equal(shifted, cur2d, out=out)


def reference_global_motion(prev2d, cur2d, search_range=GLOBAL_SEARCH_RANGE):
    """縮小画像で画面全体の動き (カメラのパンなど) を 1 本だけ探す。縮小しない解像度なら None。"""
    height, width = cur2d.shape
    factor = downscale_factor(width, height)
    if factor == 1:
        return None
    small_cur = cur2d[::factor, ::factor]
    shifter = _Shifter(prev2d[::factor, ::factor], search_range)
    mismatch = np.empty(small_cur.shape, dtype=bool)
    best, best_cost = (0, 0), None
    for dy in range(-search_range, search_range + 1):
        for dx in range(-search_range, search_range + 1):
            cost = int(np.count_nonzero(shifter.mismatch(small_cur, dx, dy, mismatch)))
            if best_cost is None or cost < best_cost:
                best, best_cost = (dx, dy), cost
    return best[0] * factor, best[1] * factor


def reference_motion(prev, cur, width, height, block=MV_BLOCK, search_range=MV_RANGE, min_gain=MV_MIN_GAIN):
    """各マクロブロックの最良の動きベクトルを {ブロック番号: (dx, dy)} で返す (ゼロベクトルは含めない)。

    評価は「パレット番号が一致しない画素の数」。全候補を画面全体でまとめて計算する。
    高解像度では、縮小画像で見つけた全体の動きの周辺も候補に加える (2 段階探索)。
    ベクトルの成分は vector_limit(width, height, search_range) 以内。
    """
    prev2d = np.asarray(prev).reshape(height, width)
    cur2d = np.asarray(cur).reshape(height, width)
    if not np.any(prev2d != cur2d):
        return {}

    row_starts = np.arange(0, height, block)
    col_starts = np.arange(0, width, block)
    global_vector = reference_global_motion(prev2d, cur2d)
    candidates = candidate_vectors(search_range, global_vector, vector_limit(width, height, search_range))

    costs = np.empty((len(candidates), len(row_starts), len(col_starts)), dtype=np.int32)
    shifter = _Shifter(prev2d, max(max(abs(dx), abs(dy)) for dx, dy in candidates))
    mismatch = np.empty(cur2d.shape, dtype=bool)
    for k, (dx, dy) in enumerate(candidates):
        shifter.mismatch(cur2d, dx, dy, mismatch)
        # 行方向は小さな整数型で足してから int32 で列方向に足す (ブロックの 1 列は最大 MV_BLOCK 画素)
        rows = np.add.reduceat(mismatch.view(np.uint8), row_starts, axis=0, dtype=np.uint8 if block < 256 else np.int32)
        costs[k] = np.add.reduceat(rows, col_starts, axis=1, dtype=np.int32)

    best_k = costs.argmin(axis=0)
    best_cost = np.take_along_axis(costs, best_k[None], axis=0)[0]
    use = (best_k != 0) & (best_cost + min_gain <= costs[0])

    mb_cols = len(col_starts)
    vectors = {}
    for by, bx in zip(*np.nonzero(use)):
        vectors[int(by * mb_cols + bx)] = candidates[int(best_k[by, bx])]
    return vectors


def pictures():
    """平らな面・ゆるい段・ノイズ・細い線・小さな面を混ぜた絵。端数の大きさも。"""
    rng = np.random.default_rng(11)
    for number, (h, w) in enumerate([(72, 128), (90, 160), (33, 47), (8, 8), (5, 130), (64, 64)] * 8):
        y, x = np.mgrid[0:h, 0:w]
        picture = np.zeros((h, w, 3), np.float64) + rng.integers(0, 256, 3)
        if number % 2:
            picture += (x * rng.uniform(0, 1.5) + y * rng.uniform(0, 1.5))[..., None]
        for _ in range(6):
            top, left = rng.integers(0, h), rng.integers(0, w)
            picture[top:top + rng.integers(1, h + 1), left:left + rng.integers(1, w + 1)] = rng.integers(0, 256, 3)
        if number % 3:
            picture += rng.normal(0, rng.uniform(0, 3), picture.shape)
        if number % 4 == 0:
            picture[:, ::7] = 255
        yield np.clip(picture, 0, 255).astype(np.uint8)


def test_flat_mask_gives_the_same_areas():
    found = 0
    for picture in pictures():
        expected = reference_flat_mask(picture)
        found += bool(expected.any()) and not expected.all()
        assert np.array_equal(flat_mask(picture), expected)
        for options in ({"reach": 0}, {"reach": 5}, {"min_size": 1}, {"min_size": 5}, {"window": 5, "threshold": 1.5}):
            assert np.array_equal(flat_mask(picture, **options), reference_flat_mask(picture, **options)), options
    assert found >= 8


def boards():
    rng = np.random.default_rng(5)
    for number, (h, w) in enumerate([(72, 128), (144, 256), (90, 160), (33, 47), (8, 8), (5, 130), (180, 320)] * 3):
        top = [127, 40, 3][number % 3]
        previous = rng.integers(0, top, (h // 3 + 1, w // 3 + 1)).repeat(3, 0).repeat(3, 1)[:h, :w]
        dy, dx = rng.integers(-9, 10, 2)
        current = np.roll(previous, (dy, dx), (0, 1))
        current = np.where(rng.random((h, w)) < 0.05, rng.integers(0, top, (h, w)), current)
        if number % 4 == 1:  # 未設置のマスがある盤面
            previous = np.where(rng.random((h, w)) < 0.1, -1, previous)
        yield previous.astype(np.int32), current.astype(np.int32)


def test_motion_search_finds_the_same_vectors():
    found = 0
    for previous, current in boards():
        h, w = previous.shape
        assert estimate_global_motion(previous, current) == reference_global_motion(previous, current)
        expected = reference_motion(previous, current, w, h)
        found += bool(expected)
        got = estimate_motion(previous, current, w, h)
        assert got == expected and list(got) == list(expected)
        for options in ({"search_range": 2}, {"block": 16}, {"min_gain": 9}):
            assert estimate_motion(previous, current, w, h, **options) == reference_motion(previous, current, w, h, **options)
    assert found >= 8


@pytest.mark.parametrize("low, high", [(-1, 300), (-5, 90), (0, 255), (0, 256)])
def test_motion_search_with_levels_outside_a_byte(low, high):
    """2.5D の値の平面など、1 バイトに入らない番号でも同じ。"""
    rng = np.random.default_rng(1)
    previous = rng.integers(low, high + 1, (24, 32)).repeat(2, 0).repeat(2, 1)
    current = np.roll(previous, 3, 1)
    assert estimate_motion(previous, current, 64, 48) == reference_motion(previous, current, 64, 48) != {}


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_sum3_adds_like_numpy(dtype):
    """3 つの成分の和は、.sum(-1) と最後の桁まで同じ (足す順番も同じ)。"""
    rng = np.random.default_rng(2)
    values = (rng.normal(size=(40, 50, 3)) * 10.0 ** rng.uniform(-6, 6, (40, 50, 3))).astype(dtype)
    for part in (values, values[:, ::-1], values[None], values.reshape(-1, 3), values[:1, :1], values[:0]):
        got = sum3(part)
        assert got.dtype == dtype and np.array_equal(got, part.sum(-1))
    assert np.array_equal(sum3(values) / 3, values.mean(axis=-1))


@pytest.mark.parametrize("size", [2, 3, 5, 8, 9])
def test_squares_of_flat_pixels(size):
    """size × size がまるごと True の所だけを残す計算 (1 方向ずつ) が、窓を直接調べるのと同じ。"""
    rng = np.random.default_rng(size)
    for h, w in ((30, 41), (size, size), (3, 60)):
        flat = rng.random((h, w)) < 0.97
        pad = size // 2
        inside = sliding_window_view(np.pad(flat, pad), (size, size)).all(axis=(-1, -2))
        expected = sliding_window_view(np.pad(inside, pad), (size, size)).any(axis=(-1, -2))
        assert np.array_equal(window_any(np.pad(window_all(np.pad(flat, pad), size), pad), size), expected)
