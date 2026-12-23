"""ブロックモードのレート歪み最適化 (Phase 8.5)。

減色したフレーム (パレット番号) を 8×8 のブロックに分け、ブロックごとに次の候補から
「色の誤差 + strength × (ゲーム内で置く費用 + データ量)」が一番小さいものを選ぶ (Smacker・RoQ 型のモード選択):

    exact       減色した結果 (表示中の色が元の色に十分近いマスは表示中のまま = 条件付き更新)
    skip        前のフレームのまま (置き直さない)
    motion      前のフレームを動き補償した予測 (データは動きベクトルだけ)
    solid_mean  1 色で塗る (ブロックの元の平均色に一番近いブロック)
    solid_mode  1 色で塗る (ブロック内で一番多い番号)
    two         ブロック内で多い 2 つの番号だけで描く (各画素は元の色に近い方)

exact より費用が減らない候補は選ばない (strength は「色の誤差と引き換えに費用を減らす」量だけを決める)。
選んだ結果は普通のフレームとして varint_rle_v5 / v6 で符号化するので、データ形式とアドオンは変わらない
(エンコーダが「少しの色の誤差で、置くブロック・呼び出し・データを減らす」判断をするだけ)。
結果は benchmark/rdo_bench.py と docs/research/phase7x.md の 12 章。

色の誤差は OkLab (×100) の二乗誤差で、3×3 でぼかした画像どうしの差に、画素ごとの差を少し (PIXEL_WEIGHT) 足す。
ぼかすのはディザの粒を「平均の色」として評価するため (画素ごとの差だけだと、ディザより単色の方が良く見えてしまう)。

置く費用はアドオンの費用のモデル (main.js の DEFAULT_COST_MODEL、Windows 版の実測) で見積もる:
    rect (同じ色の箱を fillBlocks): 箱 1 個 15 µs + 1 ブロック 0.55 µs
    list (座標リストを fillBlocks): 1 ブロック 1.42 µs
アドオンはフレームごとに速い方を選ぶので、ブロックごとにも安い方の値を使う。箱の数は「左にも上にも同じ色の変更が
続いていないマス」の数で近似する。データ量は、動き補償した予測との差のランの数 (同じ色で横に続く変更) × RUN_BYTES
で見積もる。どれも 8×8 の中だけで数える近似 (ブロックの境目をまたぐ箱・ランは考えない)。
"""
import numpy as np

from mvcodec.motion import MV_RANGE, apply_motion, estimate_motion

RDO_BLOCK = 8
# main.js の DEFAULT_COST_MODEL (µs)
FILL_CALL_US = 15.0
FILL_BLOCK_US = 0.55
LIST_BLOCK_US = 1.42
# ラン 1 個のデータ量 (エントロピー符号化後のおよそのバイト数) と、1 バイトを何 µs と同じ重さにするか
RUN_BYTES = 1.5
BYTE_WEIGHT_US = 2.0
# ぼかした差に足す、画素ごとの差の重み
PIXEL_WEIGHT = 0.1
MODES = ("exact", "skip", "motion", "solid_mean", "solid_mode", "two")
# --block-rdo auto で試す強さ (強い順) と、1 画素あたりに増やしてよい色の誤差 (_distortion と同じ単位の平均)
AUTO_STRENGTHS = (64, 32, 16, 8, 4, 2, 1)
AUTO_BUDGET = 3.0
# 候補ごとに、ブロックの 1 画素あたりで増えてよい色の誤差 (_distortion と同じ単位) の上限。ジャンルを広げた評価
# (スライド・歌詞動画風・雪山・スポーツなど 24 本) で、5 だとスライドの文字が消えず、ぼかした色差 −5%・MS-SSIM +0.007、
# 誤差の大きいマスの上位 0.1% が −10%。データ +12〜29%・描画時間 +6〜9% (docs/research/phase7x.md の 19 章)
BLOCK_ERROR_CAP = 5.0
# なめらかなグラデーション (元の映像の 8×8 の平均の色が、上下左右の 8×8 と GRADIENT_MIN〜GRADIENT_MAX 違う) では、
# 単色・2 色で塗る候補 (solid_mean / solid_mode / two) を使わない。白い背景のぼかし (ビネット) や空のグラデーションで、
# 8×8 ごとに違う白・灰色のブロックが並んで、まだらな四角が目立っていた (ディザなら混ざって見える)。差が大きい所は
# 輪郭なので使ってよい。0.8 でジャンル 24 本の色差 −1.2%・データ +2%、実写 16 本で −1.1%・+0.8% (docs/research/phase7x.md の 23 章)
GRADIENT_MIN = 0.8
GRADIENT_MAX = 8.0
FLAT_MODES = ("solid_mean", "solid_mode", "two")
# 8×8 の平均の色のずれ (元との差の二乗 × 画素数) に掛ける重み。3×3 でぼかした差だけでは、ディザの粒も誤差に数えるので、
# 平均の色が少しずれた単色・2 色の 8×8 の方が良く見え、隣のディザのある 8×8 との境目が、離れて見ると継ぎ目に見えていた。
# 実写・合成 12 本 (128×72、Blue Noise) で、平らな 8×8 とディザのある 8×8 の境目で色の差が ΔE 3 以上ずれる線が 49% → 27%、
# データ +3.3%。2 で 30%・+2.5%、8 で 27%・+4.1% (benchmark/edge_bench.py、docs/research/edge_seams.md)。0 なら v6.38.0 まで
DC_WEIGHT = 4.0

_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
                [0.0883024619, 0.2817188376, 0.6299787005]])
_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
                [0.0259040371, 0.7827717662, -0.8086757660]])


def _srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


# 0〜255 の整数の sRGB → 線形の表 (フレームは整数なので表で引く)
_LINEAR_LUT = _srgb_to_linear(np.arange(256))


# 色の誤差を測るときに、OkLab の色合い (a, b) に掛ける重み。減色 (mvcodec/color.py の CHROMA_WEIGHT) と同じ考え方で、
# 色合いの崩れ (緑の芝生が茶色の 8×8 になるなど) を重く見る。1.5 で実写 16 本のぼかした色差 −3%、評価用 8 本で −1〜−5%、
# データ +3〜+19%。2 にすると木の映像の MS-SSIM が −0.05 と落ちた (docs/research/phase7x.md の 18 章)
RDO_CHROMA_WEIGHT = 1.5
_LAB_SCALE = np.array([1.0, RDO_CHROMA_WEIGHT, RDO_CHROMA_WEIGHT], np.float32)


def sum3(values):
    """(..., 3) の最後の軸の和。values.sum(-1) と最後の桁まで同じで、長さ 3 の軸では数倍速い (ブラウザ版で約 10 倍)。"""
    return values[..., 0] + values[..., 1] + values[..., 2]


def rgb_to_oklab(rgb):
    """(..., 3) の sRGB (0〜255) を OkLab × 100 にする。"""
    rgb = np.asarray(rgb)
    lin = _LINEAR_LUT[rgb] if rgb.dtype == np.uint8 else _srgb_to_linear(rgb)
    return (np.cbrt(lin @ _M1.T.astype(np.float32)) @ (_M2.T * 100.0).astype(np.float32))


def _box_blur(img):
    """(H, W, C) の 3×3 の平均 (端は端の値を伸ばす)。"""
    h, w = img.shape[:2]
    padded = np.pad(img, ((1, 1), (1, 1), (0, 0)), mode="edge")
    rows = padded[:-2] + padded[1:-1] + padded[2:]
    return (rows[:, :-2] + rows[:, 1:-1] + rows[:, 2:]) / 9.0


def _block_sum(values, block):
    """(H, W) をブロックごとに足して (ブロックの行数, 列数) にする (端の半端なブロックも中の画素だけで足す)。"""
    h, w = values.shape
    bh, bw = -(-h // block), -(-w // block)
    if (bh * block, bw * block) != (h, w):
        values = np.pad(values, ((0, bh * block - h), (0, bw * block - w)))
    return values.reshape(bh, block, bw, block).sum(axis=(1, 3))


def _expand(block_values, shape, block):
    """ブロックごとの値を画素ごとに広げる。"""
    h, w = shape
    return np.repeat(np.repeat(block_values, block, axis=0), block, axis=1)[:h, :w]


class BlockRDO:
    """フレームの列に順番にかける (前のフレームを覚えるのは呼び出し側: reference に符号化済みの盤面を渡す)。"""

    def __init__(self, strength, block=RDO_BLOCK, modes=MODES, hysteresis=24.0, mv_range=MV_RANGE,
                 budget=AUTO_BUDGET, block_cap=BLOCK_ERROR_CAP, gradient_min=GRADIENT_MIN, dc_weight=DC_WEIGHT):
        # 8×8 の平均の色のずれの重み。0 なら v6.38.0 まで
        self.dc_weight = float(dc_weight)
        # 1 ブロックで増えてよい色の誤差 (1 画素あたり)。0 なら上限なし (v6.12.0 まで)
        self.block_cap = float(block_cap)
        # グラデーションで単色・2 色の候補を使わない境目。0 なら制限なし (v6.16.0 まで)
        self.gradient_min = float(gradient_min)
        # "auto" はフレームごとに強さを選ぶ (AUTO_STRENGTHS の強い方から、色の誤差の増え方が budget 以内のもの)
        self.auto = strength == "auto"
        self.strength = AUTO_STRENGTHS[0] if self.auto else float(strength)
        self.budget = float(budget)
        self.strength_counts = {}
        # フレームごとの、増えた色の誤差 (1 画素あたり)。強さの予算を決めるための記録
        self.added_errors = []
        self.mv_range = mv_range
        # exact の画素のうち、表示中の色が元の色から (RGB の距離で) これ以内しか悪くならないものは表示中のままにする
        # (convert.py の条件付き更新 --temporal-hysteresis と同じ。減色は自分の前の結果と比べて条件付き更新するが、
        # このクラスがブロックを置き替えた後は、アドオンの盤面と比べないと変わらないはずのマスまで置き直してしまう)
        self.hysteresis = float(hysteresis)
        self.block = block
        self.modes = tuple(modes)
        self._palette_key = None
        self._weight = None
        self.stats = {mode: 0 for mode in MODES}

    def _palette_lab(self, palette_rgb):
        key = id(palette_rgb)
        if key != self._palette_key:
            self._palette_key = key
            self._pal_lab = rgb_to_oklab(np.asarray(palette_rgb, dtype=np.float32)) * _LAB_SCALE
        return self._pal_lab

    def __call__(self, indices, source_rgb, palette_rgb, reference=None, place_weight=None, fresh=None):
        """indices (H, W) のパレット番号を、ブロックごとに選んだ候補に置き替えて返す。

        source_rgb は減色前の (H, W, 3)、reference はアドオンが今表示している盤面 (同じパレットの番号、未設置は -1)。
        GOP の先頭などで前の盤面が使えないときは None (skip を使わない)。
        place_weight (H, W) は 2.5D の立体の色の平面用: 各マスの色を変えると置き直すブロックの数 (列の厚み)。
        0 のマスは空の列なので、色の誤差にも数えない (見えない)。
        fresh (H, W) が True のマス (--flat-areas の平らな面) は減色の結果 (indices) のままにする: 表示中のままにする
        条件付き更新をかけず、そのマスを含むブロックでは減色の結果と違う候補を使わない (色の誤差は平均の色で測るので、
        前のフレームの模様の強いブロックや混ぜた粒が「同じくらい良い」と見なされて残るのを防ぐ)。
        """
        target = np.asarray(indices, dtype=np.int32)
        if self.strength <= 0:
            return target
        h, w = target.shape
        self._weight = None if place_weight is None else np.asarray(place_weight, dtype=np.float32).reshape(h, w)
        b = self.block
        pal_lab = self._palette_lab(palette_rgb)
        src_lab = rgb_to_oklab(source_rgb).reshape(h, w, 3) * _LAB_SCALE
        src_blur = _box_blur(src_lab)
        if reference is not None:
            reference = np.asarray(reference, dtype=np.int32).reshape(h, w)

        fresh = None if fresh is None else np.asarray(fresh, bool).reshape(h, w)
        if reference is not None and self.hysteresis > 0:
            target = self._keep_reference(target, reference, source_rgb, palette_rgb, fresh)
        candidates = {"exact": target}
        # データはエンコーダと同じく動き補償した予測との差で見積もる (置く費用は表示中の盤面との差)
        predicted = reference
        if reference is not None and "skip" in self.modes:
            candidates["skip"] = reference
        if reference is not None and "motion" in self.modes:
            vectors = estimate_motion(reference, target, w, h, search_range=self.mv_range)
            if vectors:
                predicted = apply_motion(reference, vectors, w, h).reshape(h, w)
                candidates["motion"] = predicted
        bh, bw = -(-h // b), -(-w // b)
        block_id = (np.arange(h)[:, None] // b) * bw + (np.arange(w)[None, :] // b)
        if "solid_mean" in self.modes:
            counts = _block_sum(np.ones((h, w), np.float32), b)
            mean_lab = np.stack([_block_sum(src_lab[..., k], b) for k in range(3)], -1) / counts[..., None]
            nearest = sum3((mean_lab[..., None, :] - pal_lab) ** 2).argmin(-1)
            candidates["solid_mean"] = _expand(nearest, (h, w), b).astype(np.int32)
        if "solid_mode" in self.modes or "two" in self.modes:
            n = len(pal_lab)
            hist = np.bincount((block_id * n + target).ravel(), minlength=bh * bw * n).reshape(bh * bw, n)
            first = hist.argmax(1)
            if "solid_mode" in self.modes:
                candidates["solid_mode"] = first[block_id].astype(np.int32)
            if "two" in self.modes:
                hist[np.arange(len(first)), first] = -1
                second = np.where(hist.max(1) > 0, hist.argmax(1), first)
                a, c = first[block_id], second[block_id]
                closer_a = sum3((src_lab - pal_lab[a]) ** 2) <= sum3((src_lab - pal_lab[c]) ** 2)
                candidates["two"] = np.where(closer_a, a, c).astype(np.int32)

        names = list(candidates)
        distortion = np.empty((len(names), bh, bw), np.float64)
        rate = np.empty_like(distortion)
        usable = np.ones(distortion.shape, bool)
        exact_place = None
        for k, name in enumerate(names):
            place, data = self._rate(candidates[name], reference, predicted)
            rate[k] = place + data
            distortion[k] = self._distortion(candidates[name], pal_lab, src_lab, src_blur)
            if name == "exact":
                exact_place = place
            else:
                # 減色の結果より費用が減らない候補と、置く費用が増える候補は使わない (強さは「色の誤差と引き換えに
                # 費用を減らす」量だけを決める。ぼかした誤差だけ小さくて費用が増える候補や、データは減るが置くブロックが
                # 増える候補 (パンで動き補償の予測を選ぶと、条件付き更新で残せたマスまで置き直す) を選ぶと、
                # ゲーム内の描画がかえって重くなるため)
                usable[k] = (rate[k] < rate[0]) & (place <= exact_place)
        # 1 つのブロックで色の誤差が大きく増える候補は使わない (強さの予算はフレーム全体の平均なので、動きの少ない
        # 画面ほど、細い文字を白で塗りつぶす・白い壁や雪に灰色の 8×8 を残すといった局所的な崩れが平均に埋もれていた)
        if self.block_cap > 0:
            usable[1:] &= (distortion[1:] - distortion[0]) <= self.block_cap * b * b
        if self.gradient_min > 0:
            gradient = _gradient_blocks(src_lab, b, self.gradient_min, GRADIENT_MAX)
            for name in FLAT_MODES:
                if name in candidates:
                    usable[names.index(name)] &= ~gradient
        if fresh is not None and fresh.any():
            for k, name in enumerate(names[1:], 1):
                usable[k] &= _block_sum((fresh & (candidates[name] != target)).astype(np.int32), b) == 0
        # 未設置 (-1) のマスを含む skip / motion は使えない (前の盤面に描かれていない)
        for name in ("skip", "motion"):
            if name in candidates:
                usable[names.index(name)] &= _block_sum((candidates[name] < 0).astype(np.int32), b) == 0
        base = distortion
        if self.dc_weight > 0:
            # 2.5D の空の列 (place_weight が 0) は見えないので、平均にも数えない
            seen = np.ones((h, w), np.float32) if self._weight is None else (self._weight > 0).astype(np.float32)
            counts = _block_sum(seen, b)
            safe = np.maximum(counts, 1)[..., None]
            src_mean = np.stack([_block_sum(src_lab[..., c] * seen, b) for c in range(3)], -1) / safe
            dc = np.empty_like(distortion)
            for k, name in enumerate(names):
                lab = pal_lab[np.maximum(candidates[name], 0)]
                mean = np.stack([_block_sum(lab[..., c] * seen, b) for c in range(3)], -1) / safe
                dc[k] = self.dc_weight * counts * sum3((mean - src_mean) ** 2)
            distortion = base + dc
            if self.block_cap > 0:
                usable[1:] &= (distortion[1:] - distortion[0]) <= self.block_cap * b * b
        choice = self._choose(distortion, rate, usable, h * w, base)
        for k, name in enumerate(names):
            self.stats[name] += int((choice == k).sum())
        stacked = np.stack([candidates[name] for name in names])
        return np.take_along_axis(stacked, _expand(choice, (h, w), b)[None], 0)[0]

    def _choose(self, distortion, rate, usable, pixels, base=None):
        """ブロックごとに選ぶ候補の番号 (0 は exact)。auto なら、増える色の誤差が予算以内の一番強い強さで選ぶ。"""

        def choose(strength):
            costs = np.where(usable, distortion + strength * rate, np.inf)
            return costs.argmin(0)

        measured = distortion if base is None else base

        def added_error(choice):
            return float((np.take_along_axis(measured, choice[None], 0)[0] - measured[0]).sum() / pixels)

        strengths = AUTO_STRENGTHS if self.auto else (self.strength,)
        for strength in strengths:
            choice = choose(strength)
            added = added_error(choice)
            if not self.auto or added <= self.budget:
                break
        self.strength_counts[strength] = self.strength_counts.get(strength, 0) + 1
        self.added_errors.append(added)
        return choice

    def _keep_reference(self, target, reference, source_rgb, palette_rgb, fresh=None):
        palette = np.asarray(palette_rgb, dtype=np.float32)
        source = np.asarray(source_rgb, dtype=np.float32).reshape(*target.shape, 3)
        valid = reference >= 0
        ref = np.where(valid, reference, 0)
        new_error = sum3((palette[target] - source) ** 2)
        old_error = sum3((palette[ref] - source) ** 2)
        keep = valid & (old_error <= new_error + self.hysteresis ** 2)
        if fresh is not None:
            keep &= ~fresh
        return np.where(keep, ref, target).astype(np.int32)

    def _distortion(self, recon, pal_lab, src_lab, src_blur):
        lab = pal_lab[recon]
        blur_err = sum3((_box_blur(lab) - src_blur) ** 2)
        pixel_err = sum3((lab - src_lab) ** 2)
        error = blur_err + PIXEL_WEIGHT * pixel_err
        if self._weight is not None:
            error = error * (self._weight > 0)
        return _block_sum(error, self.block)

    def _rate(self, recon, reference, predicted):
        """ブロックごとの (置く費用 (µs、表示中の盤面との差), データ量 (µs 換算、動き補償した予測との差))。"""
        b = self.block
        changed = np.ones(recon.shape, bool) if reference is None else (recon != reference)
        run_starts = _run_starts(recon, changed)
        up_same = np.zeros_like(changed)
        up_same[1:] = changed[1:] & changed[:-1] & (recon[1:] == recon[:-1])
        box_starts = run_starts & ~up_same
        if self._weight is not None:
            # 2.5D: 色を変えたマスは列の厚みだけブロックを置き直す (rect 方式では奥行き方向に 1 個の箱)。空の列は置かない
            changed_blocks = changed * self._weight
            box_starts = box_starts & (self._weight > 0)
        else:
            changed_blocks = changed.astype(np.float32)
        n_changed = _block_sum(changed_blocks, b)
        boxes = _block_sum(box_starts.astype(np.float32), b)
        place = np.minimum(FILL_CALL_US * boxes + FILL_BLOCK_US * n_changed, LIST_BLOCK_US * n_changed)
        if predicted is not reference:
            run_starts = _run_starts(recon, recon != predicted)
        runs = _block_sum(run_starts.astype(np.float32), b)
        return place, BYTE_WEIGHT_US * RUN_BYTES * runs


def _gradient_blocks(src_lab, block, low, high):
    """元の映像の 8×8 の平均の色 (OkLab) が、上下左右のどれかの 8×8 と low より大きく high より小さく違うブロック。"""
    h, w = src_lab.shape[:2]
    counts = _block_sum(np.ones((h, w), np.float32), block)
    means = np.stack([_block_sum(src_lab[..., k], block) for k in range(3)], -1) / counts[..., None]
    bh, bw = means.shape[:2]
    padded = np.pad(means, ((1, 1), (1, 1), (0, 0)), mode="edge")
    step = np.max([np.linalg.norm(means - padded[y:y + bh, x:x + bw], axis=-1)
                   for y, x in ((0, 1), (2, 1), (1, 0), (1, 2))], axis=0)
    return (step > low) & (step < high)


def _run_starts(recon, changed):
    """差分ランの先頭のマス (左のマスが同じ色の変更なら同じランの続き)。"""
    left_same = np.zeros_like(changed)
    left_same[:, 1:] = changed[:, 1:] & changed[:, :-1] & (recon[:, 1:] == recon[:, :-1])
    return changed & ~left_same
