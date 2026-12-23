"""MVCodec - 動画 / PNG連番を Minecraft Bedrock 用のフレーム差分データ (varint_rle_v4) へ変換する CLI。

処理は 2 パスのストリーミングで行い、動画全体をメモリへ載せない。
  Pass 1: シーン検出で GOP 境界を決め、自動パレット時は GOP ごとのパレットを生成
  Pass 2: 減色 (GPU / CPU) → RLE 差分エンコード → GOP 単位でチャンク化
"""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageOps

from mvcodec.color import (
    AUTO_PALETTE_CANDIDATES,
    CHROMA_WEIGHT,
    FLAT_AREA_CHOICES,
    FLAT_AREA_DITHERS,
    PALETTES,
    create_palette_image,
    flat_mask,
    palette_tex,
    process_single_frame_img,
    rgb_to_oklab_torch,
    side_palette,
)
from conversion_profiles import DEFAULT_PROFILE, PROFILES
from gui_i18n import LOCALES, Translator, detect_system_language
from mvcodec.device import DEVICE_CHOICES, detect_gpu, empty_cache, squared_distances
from mvcodec.fileio import write_text_atomic
from mvcodec.limits import MAX_ID_LENGTH
from mvcodec.dither_motion import DitherAligner
from mvcodec.block_rdo import AUTO_BUDGET, BLOCK_ERROR_CAP, MODES as BLOCK_MODES, BlockRDO, sum3
# 条件付き更新のしきい値 (RGB の距離)。前のブロックの色がこれ以内しか悪くならなければ変えない
TEMPORAL_HYSTERESIS = 24.0
# ブロックモードのレート歪み最適化の強さ (mvcodec/block_rdo.py。0 で無効)。auto はフレームごとに選ぶ
# (固定の 16 と比べ、8 本の映像でデータの削減は平均 −34% → −37%、MS-SSIM の一番大きい低下は −0.041 → −0.021。
# docs/research/phase7x.md の 16 章)
BLOCK_RDO_STRENGTH = "auto"
from mvcodec.encode import MAX_PALETTE_COLORS
from mvcodec.entropy import MODE_HUFFMAN, MODE_RANGE
from mvcodec.motion import MV_BLOCK, MV_RANGE
from mvcodec.stream import StreamEncoder
from mvcodec import truncation
from mvcodec.planes import (
    LAYOUT as PLANES_LAYOUT,
    column_ranges,
    planes_supported,
    solid_rule_for,
    volume_change_ratio,
    volume_to_planes,
)
from mvcodec.resources import ffmpeg_found, use_utf8_for_pipes
from mvcodec.volume import (
    AIR_LEVEL,
    RELIEF_HYSTERESIS,
    VolumeLifter,
    fill_enclosed_air,
    load_vox_frames_with_palettes,
    luminance01,
    nearest_levels,
    vox_to_volume,
    vox_volume_shape,
)
from mvcodec.evaluate import calculate_ssim_global

WIDTH = PROFILES["legacy"]["width"]
HEIGHT = PROFILES["legacy"]["height"]
OUTPUT_DIR = "BP/scripts"
OUTPUT_FILE = f"{OUTPUT_DIR}/frames_data.js"
FORMAT_NAME = "varint_rle_v5"
# GOP ごとにエントロピー符号化したもの (mvcodec/entropy.py)。フレームの中身は v5 と同じ
FORMAT_NAME_ENTROPY = "varint_rle_v6"
MIN_GOP_SIZE = 20
MAX_GOP_SIZE = 300
SCENE_CUT_THRESHOLD = 30.0
AUTO_PALETTE_MAX_COLORS = 64
# --palette-colors の既定。auto は GOP ごとに 24 / 32 / 48 / 64 色から選ぶ (mvcodec/auto_palette.py)
AUTO_PALETTE_COLORS = "auto"
AUTO_PALETTE_SAMPLE_STRIDE = 10
AUTO_PALETTE_MAX_SAMPLES = 30
SSIM_SAMPLE_INTERVAL = 10
SSIM_MAX_SAMPLES = 50
CPU_BATCH_SIZE = 256
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".ppm")
GPU_DITHER_METHODS = ("none", "ordered", "blue_noise")

# ログの表示言語 (main で --lang に合わせて切り替える)
_tr = Translator(detect_system_language())


# ---------------------------------------------------------------------------
# 入力 (FFmpeg / 画像フォルダ)
# ---------------------------------------------------------------------------

def _subprocess_kwargs():
    """Windows の GUI (EXE) から呼ばれた時にコンソール窓が開かないようにする。"""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def build_video_filter(width, height, fps=None, fit="pad"):
    """アスペクト比を保って width × height にする FFmpeg フィルタ文字列。
    fit="pad" は全体を入れて余白を黒で中央に埋め、"cover" は画面を埋めるように拡大してはみ出した所を中央で切る。"""
    filters = []
    if fps is not None:
        filters.append(f"fps={fps}")
    # 画素の縦横比 (SAR) が 1:1 でない動画 (アナモルフィック) は、表示の大きさに直してから収める。直さないと横に
    # 縮んだまま変換していた (#166)。SAR の情報が無い動画では sar は 1 なので、何も変わらない
    filters.append("scale=iw*sar:ih,setsar=1")
    if fit == "cover":
        filters.append(f"scale={width}:{height}:force_original_aspect_ratio=increase")
        filters.append(f"crop={width}:{height}")
    else:
        # 縦横比が極端だと、縮めた辺が 0 になって ffmpeg が止まる (2000x60 を 8x8 など)。1 以上に収める
        filters.append(f"scale='max(1,min({width},iw*min({width}/iw,{height}/ih)))'"
                       f":'max(1,min({height},ih*min({width}/iw,{height}/ih)))'")
        filters.append(f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black")
    return ",".join(filters)


# --width / --height の上限 (ブロック)。Windows 版 (video_player_gui.py) とブラウザ版 (web/index.html) の入力欄の上限と同じ
MAX_SCREEN_SIDE = 512


def ffmpeg_frame_generator(video_path, width, height, fps, duration=None, ffmpeg="ffmpeg", fit="pad"):
    cmd = [ffmpeg, "-v", "error", "-i", str(video_path), "-vf", build_video_filter(width, height, fps, fit)]
    if duration is not None:
        cmd.extend(["-t", str(duration)])
    cmd.extend(["-f", "rawvideo", "-pix_fmt", "rgb24", "-"])

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_subprocess_kwargs())
    # stderr は別のスレッドで読み続ける (読まないと、壊れた動画でパイプが詰まって止まる)。表示には最後の 8 KB、
    # 途中で切れたかの判定にはデコードのエラーの行も使う (mvcodec/truncation.py)
    collector = truncation.StderrCollector(proc.stderr).start()
    frame_size = width * height * 3
    completed = False
    frames = 0
    try:
        while True:
            raw = proc.stdout.read(frame_size)
            if len(raw) < frame_size:
                break
            frames += 1
            yield np.frombuffer(raw, dtype=np.uint8).reshape((height, width, 3))
        completed = True
    finally:
        if not completed:
            proc.kill()
        proc.stdout.close()
        returncode = proc.wait()
        collector.join(timeout=5)
        proc.stderr.close()
    if completed and returncode != 0:
        raise RuntimeError(f"ffmpeg がエラー終了しました (code {returncode}): {collector.text.strip()}")
    if completed:
        expected = truncation.expected_seconds(truncation.probe_duration(video_path, ffmpeg), duration=duration)
        if frames == 0 and expected is not None and expected * fps < 1:
            # fps 0.1 で 3 秒の動画など。「No input frames.」より先に、理由を出す (#168)
            raise ValueError(f"--fps {fps:g} では、{expected:.1f} 秒の動画から 1 コマも作れません (1 コマに {1 / fps:g} 秒要ります) / "
                             f"--fps {fps:g} cannot make even one frame from a {expected:.1f} s video")
        # 末尾の欠けた動画は ffmpeg が 0 で終わるので、読めた長さとエラーの文で見つける (mvcodec/truncation.py)
        truncation.check_complete(video_path, frames, fps, expected, collector.for_check, warn=_warn_once)


# 同じ注意を、2 回目の読み込み (変換は動画を 2 回読む) で繰り返さない
_WARNED = set()


def _warn_once(message):
    if message not in _WARNED:
        _WARNED.add(message)
        print(message, flush=True)


def to_rgb(img):
    """画像を 8 bit の RGB にする。写真の EXIF の向きに合わせて回し、16 bit の階調は 8 bit に縮め (そのまま RGB に
    すると白く飛ぶ)、透明な所は黒 (余白と同じ) の上に重ねる (隠れた色が出ないように)。"""
    img = ImageOps.exif_transpose(img)
    if img.mode in ("I;16", "I;16B", "I;16L", "I"):
        array = np.asarray(img, dtype=np.float64)
        peak = 65535.0 if img.mode.startswith("I;16") or array.max() > 255 else 255.0
        img = Image.fromarray(np.clip(array / peak * 255.0 + 0.5, 0, 255).astype(np.uint8), "L")
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        canvas = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
        return Image.alpha_composite(canvas, rgba).convert("RGB")
    return img.convert("RGB")


def natural_key(path):
    """ファイル名の数字を数として並べる (1, 2, 10 の順。文字の順だと 1, 10, 2 になる)。"""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", Path(path).name)]


def letterbox_image(img, width, height, fit="pad"):
    """FFmpeg の scale(decrease)+pad と同じ規則で画像を収める。fit="cover" なら scale(increase)+crop と同じく、
    画面を埋めるように拡大してはみ出した所を中央で切る。"""
    img = to_rgb(img)
    if img.size == (width, height):
        return img
    if fit == "cover":
        ratio = max(width / img.width, height / img.height)
        new_size = (max(width, round(img.width * ratio)), max(height, round(img.height * ratio)))
        resized = img.resize(new_size, Image.Resampling.LANCZOS)
        left = (new_size[0] - width) // 2
        top = (new_size[1] - height) // 2
        return resized.crop((left, top, left + width, top + height))
    ratio = min(width / img.width, height / img.height)
    new_size = (max(1, round(img.width * ratio)), max(1, round(img.height * ratio)))
    resized = img.resize(new_size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (width, height), (0, 0, 0))
    canvas.paste(resized, ((width - new_size[0]) // 2, (height - new_size[1]) // 2))
    return canvas


def image_dir_frame_generator(frames_dir, width, height, fit="pad", limit=None):
    files = sorted((p for p in Path(frames_dir).iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS), key=natural_key)
    if limit is not None:
        files = files[:limit]
    for path in files:
        with Image.open(path) as img:
            yield np.asarray(letterbox_image(img, width, height, fit), dtype=np.uint8)


def still_image_frame_generator(path, width, height, fit="pad"):
    with Image.open(path) as img:
        img.seek(0)  # GIF・WebP のアニメは最初のコマ
        yield np.asarray(letterbox_image(img, width, height, fit), dtype=np.uint8)


def make_frame_source(args):
    """呼ぶたびに先頭からフレームを流すイテレータを返す関数 (2 パス処理用)。"""
    if args.input_video and Path(args.input_video).suffix.lower() in IMAGE_EXTENSIONS:
        # 画像 1 枚は 1 コマの動画にする (ffmpeg の fps のフィルターは 1 枚の画像を落とすので、Pillow で読む)。
        # 再生が終わってもブロックは残るので、止まったブロックアートになる
        return lambda: still_image_frame_generator(args.input_video, args.width, args.height, args.fit)
    if args.input_video:
        return lambda: ffmpeg_frame_generator(
            args.input_video, args.width, args.height, args.fps, args.duration, args.ffmpeg, args.fit
        )
    # --duration は連番の画像でも効かせる (fps × 秒のコマ数まで)
    limit = max(1, round(args.duration * args.fps)) if args.duration else None
    return lambda: image_dir_frame_generator(args.frames_dir, args.width, args.height, args.fit, limit)


# ---------------------------------------------------------------------------
# Pass 1: シーン検出 / GOP 分割 / 自動パレット
# ---------------------------------------------------------------------------

class SceneFeatures(NamedTuple):
    """場面の切れ目を調べるための 1 コマの特徴。pixels は float32 の画素、hist は 32 段の明るさのヒストグラム、
    edges は輪郭の強さ (幅か高さが 1 マスのときは None)。analyze_gops は 1 コマにつき 1 回だけ作る。"""
    pixels: np.ndarray
    hist: np.ndarray
    edges: np.ndarray | None


def scene_features(frame) -> SceneFeatures:
    pixels = np.asarray(frame).astype(np.float32)
    # np.histogram(bins=32, range=(0, 256)) と同じ (段の境目は 8 の倍数)。段の番号は 0〜31 なので uint8 にする
    # (int64 だと 32 ビットのブラウザ版 (Pyodide) の bincount が受け取れない)
    hist = np.bincount((pixels // 8).astype(np.uint8).ravel(), minlength=32)
    if min(pixels.shape[:2]) < 2:
        # 幅か高さが 1 マスでは輪郭 (勾配) を求められないので、その項は 0 にする
        edges = None
    else:
        gx, gy = np.gradient(sum3(pixels) / 3)
        edges = np.sqrt(gx**2 + gy**2)
    return SceneFeatures(pixels, hist, edges)


def scene_score_features(a: SceneFeatures, b: SceneFeatures) -> float:
    """0.5*SAD + 0.3*ヒストグラム差 + 0.2*エッジ差"""
    sad = np.abs(a.pixels - b.pixels).mean()
    hist_diff = np.abs(a.hist - b.hist).sum() / a.pixels.size * 255.0
    edge_diff = 0.0 if a.edges is None or b.edges is None else np.abs(a.edges - b.edges).mean()
    return 0.5 * sad + 0.3 * hist_diff + 0.2 * edge_diff


def scene_score(a, b):
    """0.5*SAD + 0.3*ヒストグラム差 + 0.2*エッジ差"""
    return scene_score_features(scene_features(a), scene_features(b))


# --palette-weight-mask: マスクの白い所がこの割合より少ないコマは、重み付けせずに今のまま使う (人物がほぼいない場面)
PALETTE_WEIGHT_MIN_AREA = 0.005


def weighted_sample(frame, mask, weight):
    """パレットを選ぶためのコマの画素に、マスクの中 (人物など、大事な所) の画素を weight - 1 回ずつ足したもの (N, 1, 3)。
    自動パレットはコマの画素から無作為に選んで代表色を求めるので、マスクの中の色が weight 倍の重みで数えられる。
    マスクの中が少なすぎるときは frame をそのまま返す。"""
    if mask is None or weight <= 1:
        return frame
    inside = np.asarray(mask)[..., 0] > 127 if np.asarray(mask).ndim == 3 else np.asarray(mask) > 127
    if inside.mean() < PALETTE_WEIGHT_MIN_AREA:
        return frame
    pixels = np.asarray(frame).reshape(-1, 3)
    extra = np.repeat(np.asarray(frame)[inside], int(weight) - 1, axis=0)
    return np.concatenate([pixels, extra])[:, None, :]


def analyze_gops(frames, palette_for_gop=None, weight_masks=None, palette_weight=1):
    """シーンチェンジで GOP 境界を決める。palette_for_gop(samples, first_frame) を渡すと GOP ごとに呼ぶ。
    weight_masks (コマごとのマスク) を渡すと、パレットを選ぶ画素のうちマスクの中を palette_weight 倍に数える。

    戻り値: (gop_boundaries, palettes)  gop_boundaries は [0, ..., total_frames]
    """
    boundaries = [0]
    palettes = []
    samples = []
    first_frame = None
    prev = None
    count = 0

    def close_gop():
        if palette_for_gop is not None and first_frame is not None:
            palettes.append(palette_for_gop(samples, first_frame))

    masks = iter(weight_masks) if weight_masks is not None else None
    for i, frame in enumerate(frames):
        mask = next(masks, None) if masks is not None else None
        features = scene_features(frame)
        if prev is not None:
            frames_since_last = i - boundaries[-1]
            is_cut = (scene_score_features(features, prev) > SCENE_CUT_THRESHOLD
                      and frames_since_last >= MIN_GOP_SIZE)
            if is_cut or frames_since_last >= MAX_GOP_SIZE:
                close_gop()
                boundaries.append(i)
                samples = []
                first_frame = None
        if first_frame is None:
            first_frame = frame
        if palette_for_gop is not None:
            offset = i - boundaries[-1]
            if offset % AUTO_PALETTE_SAMPLE_STRIDE == 0 and len(samples) < AUTO_PALETTE_MAX_SAMPLES:
                samples.append(weighted_sample(frame, mask, palette_weight))
        prev = features
        count = i + 1

    if count == 0:
        return [0], []
    close_gop()
    boundaries.append(count)
    return boundaries, palettes


def make_auto_palette_builder(gpu, color_space="rgb", max_colors=AUTO_PALETTE_MAX_COLORS, candidates=None,
                              flat_areas="off", priority="size"):
    from mvcodec.auto_palette import generate_auto_palette

    candidates = AUTO_PALETTE_CANDIDATES if candidates is None else candidates

    cache = {}

    def build(samples, first_frame):
        # 同じ見た目の GOP はパレットを使い回す (JS 側の容量節約)。最初のコマだけで比べると、黒い画面から
        # 始まる別々の場面が同じパレットになってしまうので、パレットを作るのに使うコマ全部で比べる
        # 見た目を比べる鍵なので安全用途ではない (FIPS の Python でも使えるよう usedforsecurity=False)
        digest = hashlib.md5(np.ascontiguousarray(first_frame[::8, ::8]).tobytes(), usedforsecurity=False)
        for sample in samples:
            digest.update(np.ascontiguousarray(sample[::8, ::8]).tobytes())
        thumb_hash = digest.hexdigest()
        if thumb_hash not in cache:
            cache[thumb_hash] = generate_auto_palette(
                samples, candidates, max_colors=max_colors, device=gpu.torch_device if gpu else None, sample_stride=1,
                warn=lambda error: print(_tr("convert.palette_cpu_retry", error=error)), color_space=color_space,
                **({"flat_areas": flat_areas} if flat_areas != "off" else {}),
                **({"priority": priority} if priority != "size" else {}),
            )
        return cache[thumb_hash]

    return build


# ---------------------------------------------------------------------------
# Pass 2: 減色
# ---------------------------------------------------------------------------

def iter_gop_ids(gop_boundaries):
    """フレーム番号順に所属 GOP 番号を返す。"""
    for gop_id in range(len(gop_boundaries) - 1):
        for _ in range(gop_boundaries[gop_id], gop_boundaries[gop_id + 1]):
            yield gop_id


def quantize_frames_gpu(frames, gop_palettes_rgb, gop_boundaries, width, height,
                        dither_method="none", apply_perceptual=True, gpu=None, dither_follow_motion=False,
                        temporal_hysteresis=0.0):
    """GPU (CUDA / ROCm / DirectML) で OkLab 色空間のマッチングとディザを行い、フレームごとに (H, W) のパレット番号を返す。

    temporal_hysteresis > 0 なら CPU 版 (keep_previous_blocks) と同じく、前のフレームから色がほとんど変わらない
    画素は前の番号のままにする。どのブロックを置き直すか (データ量・描画の手間とのかね合い) はブロックモードの
    最適化 (mvcodec/block_rdo.py) が元の色と比べて決めるので、ここでは各フレームをできるだけ忠実に減色する。
    パレットが切り替わる GOP 境界では前フレームの参照をリセットする。
    gpu が None の場合は PyTorch の CPU 実行になる (テスト用)。
    """
    import torch
    from mvcodec.color import get_edge_mask_gpu, knoll_dither_torch
    from mvcodec.dither_motion import DitherAligner, dither_pattern

    device = gpu.torch_device if gpu is not None else torch.device("cpu")

    def weighted(lab):
        # 色合い (a, b) の差を明るさ (L) の差より重く見る: 暗い緑の葉が「明るさの近い茶色」になるのを防ぐ
        return torch.cat([lab[..., :1], lab[..., 1:] * CHROMA_WEIGHT], dim=-1)

    def get_pal_tensors(pal_data):
        t = torch.tensor(pal_data, dtype=torch.float32, device=device)
        return t, weighted(rgb_to_oklab_torch(t))

    dither_scale = {"ordered": 32.0, "blue_noise": 64.0}.get(dither_method)
    # ディザ模様と前フレームの番号を、映像の全体の動きに合わせてずらす (mvcodec/dither_motion.py)
    aligner = DitherAligner(enabled=dither_follow_motion and dither_scale is not None)
    offset = (0, 0)

    def dither_tensor_at(position):
        pattern = dither_pattern(dither_method, width, height, position) * dither_scale
        return torch.tensor(np.stack([pattern] * 3, axis=-1), dtype=torch.float32, device=device)

    current_palette = None
    pal_tensor = pal_oklab = None
    prev_idx_tensor = None

    for i, (img_arr, gop_id) in enumerate(zip(frames, iter_gop_ids(gop_boundaries))):
        if gop_palettes_rgb[gop_id] is not current_palette:
            current_palette = gop_palettes_rgb[gop_id]
            pal_tensor, pal_oklab = get_pal_tensors(current_palette)
            # パレット番号の意味が変わるので前フレームの番号は使わない
            prev_idx_tensor = None

        new_offset = aligner.update(img_arr)
        dx, dy = new_offset[0] - offset[0], new_offset[1] - offset[1]
        offset = new_offset
        if (dx or dy) and prev_idx_tensor is not None:
            # 中身が (dx, dy) ずれたので、前フレームの番号も同じだけずらす: 今[y][x] ← 前[y + dy][x + dx]
            prev_idx_tensor = torch.roll(prev_idx_tensor, shifts=(-dy, -dx), dims=(0, 1))

        orig_img_tensor = torch.tensor(img_arr, dtype=torch.float32, device=device)
        img_tensor = orig_img_tensor
        if dither_method == "blue_noise":
            # パターンディザ (mvcodec/color.py の knoll_dither_indices と同じ。CPU と同じ結果の考え方)
            noise = torch.tensor(dither_pattern("blue_noise", width, height, offset) + 0.5, dtype=torch.float32, device=device)
            mask = get_edge_mask_gpu(img_tensor)[..., 0] if apply_perceptual else None
            idx_tensor = knoll_dither_torch(img_tensor, pal_tensor, noise, mask)
        else:
            if dither_scale is not None:
                dither_tensor = dither_tensor_at(offset)
                bias = dither_tensor * get_edge_mask_gpu(img_tensor) if apply_perceptual else dither_tensor
                img_tensor = torch.clamp(img_tensor + bias, 0, 255)

            # OkLab 知覚色空間でのカラーマッチング
            img_oklab = weighted(rgb_to_oklab_torch(img_tensor.view(-1, 3)))
            idx_tensor = torch.argmin(squared_distances(img_oklab, pal_oklab), dim=1).view(height, width)

        if prev_idx_tensor is not None and temporal_hysteresis > 0:
            # 条件付き更新 (keep_previous_blocks と同じ): 誤差は今のフレームの元の色と比べるので積み重ならない
            new_error = ((pal_tensor[idx_tensor] - orig_img_tensor) ** 2).sum(-1)
            old_error = ((pal_tensor[prev_idx_tensor] - orig_img_tensor) ** 2).sum(-1)
            idx_tensor = torch.where(old_error <= new_error + temporal_hysteresis ** 2, prev_idx_tensor, idx_tensor)

        yield idx_tensor.cpu().numpy().astype(np.int32)
        prev_idx_tensor = idx_tensor

        if i % 64 == 0:
            empty_cache(gpu)


def keep_previous_blocks(indices, previous, source_rgb, palette_rgb, threshold, fresh=None):
    """条件付き更新: 前のフレームのパレット番号の色が、新しく選んだ色より (RGB の距離で) threshold 以内しか
    悪くならない画素は、前の番号のままにする。誤差は今のフレームの元の色と比べるので、ずれが積み重なることはない。
    fresh (H, W) が True の画素は前の番号を使わない (--flat-areas の平らな面: 色が同じなら毎回同じブロックになるので
    静止した面は変わらず、前のフレームの模様の強いブロックや混ぜた粒が残るのを防ぐ)。"""
    if previous is None or threshold <= 0 or previous.shape != indices.shape:
        return indices
    source = np.asarray(source_rgb, dtype=np.float32).reshape(*indices.shape, 3)
    palette = np.asarray(palette_rgb, dtype=np.float32)
    new_error = sum3((palette[indices] - source) ** 2)
    old_error = sum3((palette[previous] - source) ** 2)
    keep = old_error <= new_error + threshold * threshold
    if fresh is not None:
        keep &= ~np.asarray(fresh, bool)
    return np.where(keep, previous, indices)


def quantize_frames_cpu(frames, gop_palettes, gop_boundaries, width, height,
                        dither_method, apply_perceptual, threads, dither_follow_motion=False,
                        temporal_hysteresis=0.0, flat_areas="off", flat_masks=None):
    """CPU スレッドプールで減色し、フレームごとに (H, W) のパレット番号を返す。

    temporal_hysteresis > 0 なら、前のフレームから色がほとんど変わらない画素は前の番号のままにする
    (keep_previous_blocks)。GOP が変わる (パレットが変わる) ときは前のフレームを使わない。
    flat_areas は色が一定の面の塗り方 (--flat-areas。mvcodec/color.py の FLAT_AREA_SETTINGS)。flat_masks (dict) を渡すと、
    フレームの番号ごとの平らな面 (flat_mask) を入れる (ブロックモードの最適化で、平らな面を減色の結果のままにするため)。
    """
    # GOP 間で同じパレットオブジェクトは Pillow パレット画像も共有する
    prepared = {}
    for pal in gop_palettes:
        if id(pal) not in prepared:
            rgb = np.array([item["rgb"] for item in pal], dtype=np.float64)
            prepared[id(pal)] = (create_palette_image(pal), rgb, len(pal), palette_tex(pal))

    def task(job):
        img_arr, pal, offset = job
        pal_img, pal_rgb, num_colors, pal_tex = prepared[id(pal)]
        img = Image.fromarray(img_arr)
        if flat_areas == "off":
            # 引数を足す前と同じ呼び出し (--flat-areas off は v6.36.0 と同じ出力)
            return process_single_frame_img(img, pal_img, width, height, num_colors,
                                            dither_method, apply_perceptual, pal_rgb, offset), None
        if img.size != (width, height):
            img = img.resize((width, height), Image.Resampling.LANCZOS)
        flat = flat_mask(np.asarray(img))
        return process_single_frame_img(img, pal_img, width, height, num_colors, dither_method, apply_perceptual,
                                        pal_rgb, offset, pal_tex=pal_tex, flat_areas=flat_areas, flat=flat), flat

    state = {"previous": None, "palette": None}

    def finish(batch, results):
        """スレッドで減色した結果に、順番どおり条件付き更新をかける。"""
        for (img_arr, pal, offset), (indices, flat) in zip(batch, results):
            if flat_masks is not None and flat is not None:
                flat_masks[state.setdefault("frame", 0)] = flat
            state["frame"] = state.get("frame", 0) + 1
            if pal is not state["palette"]:
                state["previous"], state["palette"] = None, pal
            last = state.get("offset", (0, 0))
            dx, dy = offset[0] - last[0], offset[1] - last[1]
            state["offset"] = offset
            if (dx or dy) and state["previous"] is not None:
                # 中身が (dx, dy) ずれたので、前フレームの番号も同じだけずらしてから比べる (GPU の処理と同じ)
                state["previous"] = np.roll(state["previous"], shift=(-dy, -dx), axis=(0, 1))
            if temporal_hysteresis > 0 and np.asarray(img_arr).shape[:2] == indices.shape:
                indices = keep_previous_blocks(indices, state["previous"], img_arr, prepared[id(pal)][1],
                                               temporal_hysteresis, flat)
            state["previous"] = indices
            yield indices

    # ディザ模様のずらし量は順番に決める必要があるので、スレッドに渡す前に計算する
    aligner = DitherAligner(enabled=dither_follow_motion and dither_method in ("blue_noise", "ordered"))
    jobs = ((frame, gop_palettes[gop_id], aligner.update(frame))
            for frame, gop_id in zip(frames, iter_gop_ids(gop_boundaries)))
    if threads <= 1:
        # スレッドを使わない (ブラウザの中の Python (Pyodide、web/) はスレッドを作れない)
        for job in jobs:
            yield from finish([job], [task(job)])
        return
    with ThreadPoolExecutor(max_workers=threads) as executor:
        batch = []
        for job in jobs:
            batch.append(job)
            if len(batch) >= CPU_BATCH_SIZE:
                yield from finish(batch, executor.map(task, batch))
                batch = []
        if batch:
            yield from finish(batch, executor.map(task, batch))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="MVCodec - Minecraft Video Codec: PNG連番や動画をBedrock用フレーム差分データへ超高速変換します。"
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input-video", default=None, help="入力動画ファイル (FFmpeg で読み込み)")
    source.add_argument("--frames-dir", default=None, help="入力画像 (PNG等の連番) フォルダ。ファイル名順に読み込む")
    source.add_argument("--input-vox", default=None,
                        help="MagicaVoxel の .vox (アニメーションの各フレームが 1 フレーム、シーンのオブジェクトはまとめて 1 つの立体。"
                             "シーングラフの無い古い形式は各モデルが 1 フレーム) または .vox が並んだフォルダ (--mode vox)")
    parser.add_argument("--mode", default=None, choices=["screen", "relief", "extrude", "inflate", "vox"],
                        help="screen: 平面スクリーン / relief: 明るさを奥行きにした立体 / extrude: 明るい部分を押し出した立体 / "
                             "inflate: 明るい部分を丸くふくらませた立体 / "
                             "vox: MagicaVoxel の立体アニメ (既定は入力に合わせて screen か vox)")
    parser.add_argument("--depth", type=int, default=16, help="立体モードの奥行き (ブロック数)")
    parser.add_argument("--view", default="blocks", choices=["blocks", "anamorphic"],
                        help="立体の見せ方。blocks: 立体をブロックで置く / anamorphic: 立体は置かず、見ている人の目の位置から"
                             "見たとおりに後ろの壁と足元の床へ描く (正しい位置から見ると立体に見えるだまし絵。見る人は 1 人)")
    parser.add_argument("--stage-background", default=None, metavar="VIDEO_ID",
                        help="だまし絵の後ろの壁に流す背景の映像の動画 ID (同じアドオンに、後ろの壁と同じ大きさの平面の"
                             "動画として入れる。音声もその動画のものを鳴らす)")
    parser.add_argument("--fit", default="pad", choices=["pad", "cover"],
                        help="映像の縦横比が画面と違うとき。pad: 全体を入れて余白を黒く / cover: 画面を埋めるようにはみ出した所を切る")
    parser.add_argument("--depth-video", default=None,
                        help="relief で奥行きに使うグレースケール動画 (明るいほど手前)。省略時は各画素の明るさを使う")
    parser.add_argument("--mask-video", default=None,
                        help="extrude / inflate で立体にする範囲の動画 (白い所を立体にする)。省略時は各画素の明るさを"
                             "しきい値で分ける。scripts/make_person_videos.py で人物の範囲の動画を作れる")
    parser.add_argument("--mask-dir", default=None, metavar="DIR",
                        help="--mask-video と同じことを、連番の画像 (入力と同じ枚数) で渡す。ffmpeg を使わない (ブラウザ版の人物の切り抜き)")
    parser.add_argument("--extrude-threshold", type=float, default=0.5,
                        help="extrude / inflate で立体にする明るさのしきい値 (0〜1)")
    parser.add_argument("--extrude-invert", action="store_true", help="extrude / inflate で暗い部分を立体にする")
    parser.add_argument("--thickness", type=int, default=None, help="extrude の厚み (ブロック数、既定は奥行き全体)")
    parser.add_argument("--hollow", action=argparse.BooleanOptionalAction, default=False,
                        help="外から見えない内部のブロックを置かない。既定の描画 (fillBlocks で箱ごとに置く) では"
                             "詰まっている方が呼び出しもデータも少ないので無効。block 方式で 1 個ずつ置くなら有効にすると置く数が減る")
    parser.add_argument("--volume-encoding", default="auto", choices=["auto", "planes", "voxels"],
                        help="relief / extrude / inflate の送り方。planes: 色の平面と高さ (厚み) の平面の 2 枚の 2D 映像で送り、"
                             "アドオンで立体に組み立てる (データが小さい) / voxels: 立体のボクセルをそのまま送る / "
                             "auto: 送れるなら planes (--hollow のときは voxels)")
    parser.add_argument("--depth-hysteresis", type=float, default=RELIEF_HYSTERESIS,
                        help="relief の奥行きのヒステリシス (段数)。明るさが少し揺れただけでは奥行きを変えない (0 で無効)")
    parser.add_argument("--output", default=OUTPUT_FILE, help="出力パス")
    parser.add_argument("--width", type=int, default=WIDTH)
    parser.add_argument("--height", type=int, default=HEIGHT)
    parser.add_argument("--fps", type=float, default=20.0, help="出力フレームレート (Minecraft は最大 20fps)")
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--palette", default="full", choices=[*PALETTES.keys(), "auto"])
    parser.add_argument("--palette-space", default="rgb", choices=["rgb", "oklab"],
                        help="--palette auto で代表色を求め、ブロックを選ぶ色空間。oklab は人の目に近い色の差で選ぶ "
                             "(候補より少ない --palette-colors のときだけ結果が変わる。docs/research/palette_space.md)")
    parser.add_argument("--palette-priority", default="size", choices=["size", "speed"],
                        help="--palette auto の代表色の計算で重視するもの。size (既定) はデータが小さくなる K-Means (PyTorch "
                             "があれば使う)。speed は PyTorch を読み込まず numpy で計算する (短い動画で数秒速いが、データは "
                             "2 割ほど大きくなることがある)")
    parser.add_argument("--palette-weight-mask", default=None,
                        help="--palette auto で、この動画の白い所 (人物の範囲など。scripts/make_person_videos.py や Windows 版の "
                             "AI の切り抜きで作れる) の色を重く数えてパレットを選ぶ")
    parser.add_argument("--palette-weight", type=float, default=8.0,
                        help="--palette-weight-mask の白い所を何倍に数えるか (既定 8。docs/research/phase7x.md の 30 章)")
    parser.add_argument("--palette-colors", type=palette_colors, default=AUTO_PALETTE_COLORS,
                        help=f"--palette auto で GOP ごとに選ぶブロックの色数の上限 (候補は {len(AUTO_PALETTE_CANDIDATES)} 色。"
                             "減らすとディザの粒・ちらつき・データが減るが、色の再現は粗くなる)。既定の auto はシーンごとに "
                             "24〜127 色から、色の誤差が 127 色のときの 1.02 倍以内に収まる一番少ない色数を選ぶ")
    parser.add_argument("--dither-method", default="none", choices=["none", "floyd", "ordered", "blue_noise", "atkinson", "burkes", "sierra"])
    parser.add_argument("--temporal-hysteresis", type=float, default=TEMPORAL_HYSTERESIS,
                        help="前のフレームと同じブロックの色が、新しく選んだ色より RGB の距離でこの値以内しか悪くならないなら"
                             "変えない (条件付き更新)。置き直すブロックとデータが減る。0 で無効。CPU で減色するときに使う "
                             "(GPU の減色には同様の仕組み (RDO) が入っている)")
    parser.add_argument("--block-rdo", type=block_rdo_strength, default=BLOCK_RDO_STRENGTH,
                        help="(既定 auto) 平面スクリーンと 2.5D の立体の色の平面で、8×8 ごとに「減色のまま / 前のフレームのまま / 動き補償の予測 / 1 色 / 2 色」から、色の誤差と"
                             "置く費用・データ量の釣り合いで選ぶ強さ (0 で無効)。大きいほど置くブロック・呼び出し・データが減り、"
                             "色は粗くなる。auto はフレームごとに、色の誤差の増え方が --rdo-budget 以内の一番強い強さを選ぶ。"
                             "データ形式は変わらない")
    parser.add_argument("--rdo-budget", type=float, default=AUTO_BUDGET,
                        help="--block-rdo auto で、1 画素あたりに増やしてよい色の誤差 (OkLab×100 の二乗、3×3 でぼかした差の平均)")
    parser.add_argument("--rdo-block-cap", type=float, default=BLOCK_ERROR_CAP,
                        help="ブロックモードの最適化で、1 つのブロックに増やしてよい色の誤差 (1 画素あたり、--rdo-budget と同じ単位)。"
                             "小さいほど文字や白い面の 8×8 の崩れが減り、データが増える。0 で上限なし (v6.12.0 まで)")
    parser.add_argument("--dither-follow-motion", action=argparse.BooleanOptionalAction, default=False,
                        help="Blue Noise / Ordered のディザ模様を映像の全体の動き (パン) に合わせてずらす。"
                             "パンのデータは大きく減るが、模様が毎フレーム動くので置き直すブロックは増える (既定は無効)")
    parser.add_argument("--flat-areas", default="off", choices=FLAT_AREA_CHOICES,
                        help="色が一定の面 (空・壁など) の塗り方。smooth はムラを優先して模様の少ないブロックで塗り (近いブロックの"
                             "無い色だけ混ぜる)、balance は色の正確さを優先する。off は今までと同じ。Blue Noise と"
                             "ディザなしで効き、CPU で減色する (docs/research/flat_areas.md)")
    parser.add_argument("--perceptual", action=argparse.BooleanOptionalAction, default=True,
                        help="エッジ部のみディザをかける知覚的処理 (--no-perceptual で無効)")
    parser.add_argument("--threads", type=int, default=os.cpu_count() or 4)
    parser.add_argument("--keyframe-interval", type=int, default=30,
                        help="GOP 内のキーフレーム間隔。0 なら各 GOP の先頭のみ")
    parser.add_argument("--device", default="auto", choices=DEVICE_CHOICES,
                        help="減色に使うデバイス。auto は CUDA/ROCm → DirectML → CPU の順に自動選択")
    parser.add_argument("--gpu", action="store_true", help="互換用 (GPU は --device auto で自動使用されます)")
    parser.add_argument("--adaptive-fps", action=argparse.BooleanOptionalAction, default=True,
                        help="変化の少ないフレームを省略する (--no-adaptive-fps で無効)")
    parser.add_argument("--motion", action=argparse.BooleanOptionalAction, default=True,
                        help="動き補償 (パン・スクロールで差分を小さくする)。各フレームで小さくなる場合だけ使う (--no-motion で無効)")
    parser.add_argument("--mv-range", type=int, default=MV_RANGE,
                        help="動きベクトルの探索範囲 (ブロック数, 1〜15)。大きいほど速い動きに強いが変換が遅い "
                             "(立体は 8x8x8 のブリック単位で ±2 に固定)")
    parser.add_argument("--tile-size", default="auto", choices=["auto", "0", "4", "8", "16"],
                        help="タイル辞書のタイルの大きさ (0 で無効)。繰り返し現れる模様を辞書から貼って差分を小さくする。"
                             "auto は 4 と 8 の両方で符号化して小さい方を使う")
    parser.add_argument("--entropy", action=argparse.BooleanOptionalAction, default=True,
                        help="GOP ごとにハフマン符号で圧縮する (varint_rle_v6)。.js が約 3〜5 割、.mcaddon が約 3 割小さくなる。"
                             "v6.5 以前のアドオンでは再生できない (--no-entropy で v5 のまま)")
    parser.add_argument("--entropy-coder", default="range", choices=["range", "huffman"],
                        help="GOP の圧縮のしかた。range (v6.16 から) は確率を学習する区間符号でハフマンより 1〜2 割小さい。"
                             "huffman はゲーム内での展開が数倍速い (とても大きな画面で展開が追いつかないとき用)")
    parser.add_argument("--scene-threshold", type=float, default=0.015,
                        help="adaptive-fps でフレームを省略する変化率のしきい値")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="ffmpeg 実行ファイルのパス")
    parser.add_argument("--lang", default=None, choices=sorted(LOCALES), help="ログの表示言語 (既定は OS の言語)")
    parser.add_argument("--demo-gif", default=None, help="指定されたパスにデモ用GIFを出力する")
    parser.add_argument("--profile", default=DEFAULT_PROFILE, choices=sorted(PROFILES),
                        help="既定値の組。legacy: 今までの convert.py の既定 (64×64・20 fps・39 色・ディザなし。既定) / "
                             "recommended: Windows 版とブラウザ版の画面の既定 (128×128・10 fps・自動パレット・Blue Noise)。"
                             "個別に指定した引数 (--width など) が優先される")
    # プロファイルの値を既定値にしてから読み直す (個別の引数が優先される)
    known, _ = parser.parse_known_args(argv)
    parser.set_defaults(**PROFILES[known.profile])
    args = parser.parse_args(argv)

    # nan・inf はどの比べ方も通ってしまう (nan < 0 も nan > 20 も偽) ので、先に断る (#189 ほか)
    for name, value in vars(args).items():
        if isinstance(value, float) and not math.isfinite(value):
            parser.error(f"--{name.replace('_', '-')} は有限の数にしてください (nan・inf は使えません)")
    if args.width < 1 or args.height < 1:
        parser.error("--width / --height は 1 以上にしてください")
    if args.width > MAX_SCREEN_SIDE or args.height > MAX_SCREEN_SIDE:
        # Windows 版・ブラウザ版の画面の上限と同じ。9999 などは、置けない大きさのアドオンを黙って作っていた (外部テストの NG5)
        parser.error(f"--width / --height は {MAX_SCREEN_SIDE} 以下にしてください")
    if args.threads < 1:
        parser.error("--threads は 1 以上にしてください")
    if not 0 < args.fps <= 20:
        parser.error("--fps は 0 より大きく 20 以下にしてください")
    if args.duration is not None and not 0 < args.duration <= MAX_DURATION_SECONDS:
        # 0 以下は ffmpeg が分かりにくいエラーで止まるか、コマが 1 つも無くなる。とても大きい値は、連番の画像でコマ数の
        # 計算があふれていた (#189)
        parser.error(f"--duration は 0 より大きく {MAX_DURATION_SECONDS} 秒以下にしてください (最後までなら付けない)")
    if not 0 <= args.extrude_threshold <= 1:
        # 範囲の外では、どの画素も立体にならない (空のアドオンを黙って作る) か、全部の画素が立体になる
        parser.error("--extrude-threshold は 0〜1 にしてください")
    if args.keyframe_interval < 0:
        parser.error("--keyframe-interval は 0 以上にしてください")
    if not 1 <= args.mv_range <= 15:
        parser.error("--mv-range は 1〜15 にしてください")
    if args.mode is None:
        args.mode = "vox" if args.input_vox else "screen"
    if (args.mode == "vox") != bool(args.input_vox):
        parser.error("--mode vox には --input-vox を、--input-vox には --mode vox を指定してください")
    if not 2 <= args.depth <= 128:
        parser.error("--depth は 2〜128 にしてください")
    if args.view == "anamorphic" and args.mode == "screen":
        parser.error("--view anamorphic は立体のモード (relief / extrude / inflate / vox) で使えます")
    if args.mask_video and args.mode not in ("extrude", "inflate"):
        parser.error("--mask-video は --mode extrude / inflate でだけ使えます")
    if args.mask_dir and args.mode not in ("extrude", "inflate"):
        parser.error("--mask-dir は --mode extrude / inflate でだけ使えます")
    if args.mask_dir and args.mask_video:
        parser.error("--mask-dir と --mask-video は同時に使えません")
    if args.mask_dir and not Path(args.mask_dir).is_dir():
        parser.error(f"--mask-dir のフォルダがありません: {args.mask_dir}")
    if args.depth_video and args.mode != "relief":
        parser.error("--depth-video は --mode relief でだけ使えます")
    if args.palette_colors != "auto" and args.palette_colors < 2:
        parser.error("--palette-colors は 2 以上か auto にしてください")
    # 上限はデータの形式で決まる (立体は空気に 1 つ使う)。K-Means の後で失敗しないよう、ここで断る
    color_limit = MAX_PALETTE_COLORS - (1 if args.mode in ("relief", "extrude", "inflate", "vox") else 0)
    if args.palette_colors != "auto" and args.palette_colors > color_limit:
        parser.error(f"--palette-colors は {color_limit} 以下にしてください (このモードの上限)")
    # 範囲の外の値は、黙って切り詰められるか、効かなくなっていた (#163)。どれも理由を書いて断る
    if not 0 <= args.temporal_hysteresis <= MAX_RGB_DISTANCE:
        # RGB の距離の最大 (黒と白) より大きいと、どの色も変わらない (止まった絵になる)
        parser.error(f"--temporal-hysteresis は 0〜{MAX_RGB_DISTANCE} にしてください")
    if not 0 <= args.depth_hysteresis <= args.depth:
        # 奥行き (段数) 以上では、最初のコマの奥行きのまま変わらない
        parser.error(f"--depth-hysteresis は 0〜--depth ({args.depth}) にしてください")
    if args.thickness is not None and not 1 <= args.thickness <= args.depth:
        parser.error(f"--thickness は 1〜--depth ({args.depth}) にしてください (既定は奥行き全体)")
    if not 0 <= args.scene_threshold < 1:
        # 変化の割合 (0〜1) なので、1 以上ではキーフレームの他は全部省く (止まった絵になる)
        parser.error("--scene-threshold は 0 以上 1 未満にしてください")
    if args.rdo_block_cap < 0:
        parser.error("--rdo-block-cap は 0 以上にしてください (0 で上限なし)")
    if not 1 <= args.palette_weight <= MAX_PALETTE_WEIGHT:
        # 1 以下は効かない。大きすぎると、重み付けのために画素を何 GB も並べていた (1e6 で 5.7 GiB。#181)
        parser.error(f"--palette-weight は 1〜{MAX_PALETTE_WEIGHT} にしてください (1 で重み付けなし)")
    if args.stage_background is not None and not (SAFE_NAME.fullmatch(args.stage_background)
                                                   and len(args.stage_background) <= MAX_ID_LENGTH):
        parser.error(f"--stage-background は動画 ID (小文字の英数字と _、{MAX_ID_LENGTH} 文字以内) にしてください")
    if args.stage_background is not None and args.view != "anamorphic":
        # 背景の映像はだまし絵の後ろの壁にだけ流す。ほかの見せ方では黙って捨てていた (#193)
        parser.error("--stage-background は --view anamorphic (だまし絵) と一緒に使ってください")
    # 出力を入力と同じファイルにすると、変換の後に元の動画を上書きして消していた (#158)
    output = _resolved(args.output)
    for option, value in (("--input-video", args.input_video), ("--input-vox", args.input_vox),
                          ("--mask-video", args.mask_video), ("--depth-video", args.depth_video),
                          ("--palette-weight-mask", args.palette_weight_mask)):
        if value and _resolved(value) == output:
            parser.error(f"--output が {option} と同じファイルです。別のファイルにしてください (元のファイルを上書きします)")
    if args.block_rdo != "auto" and args.block_rdo < 0:
        parser.error("--block-rdo は 0 以上か auto にしてください")
    if args.rdo_budget < 0:
        parser.error("--rdo-budget は 0 以上にしてください")
    if args.volume_encoding == "planes" and not planes_supported(args.mode, args.depth, args.hollow):
        parser.error("--volume-encoding planes は relief / extrude / inflate で、--hollow なし、"
                     "--depth 127 以下 (relief は 128 以下) のときだけ使えます")
    return args


# --duration の上限 (秒、24 時間)
MAX_DURATION_SECONDS = 86400
# RGB の距離の最大 (黒と白、√(3×255²) を切り上げ)。--temporal-hysteresis の上限
MAX_RGB_DISTANCE = 442
# --palette-weight の上限 (マスクの中の画素をこの倍まで数える)
MAX_PALETTE_WEIGHT = 32
# 動画 ID に使える文字 (pack_builder.SAFE_NAME と同じ)
SAFE_NAME = re.compile(r"[a-z0-9_]+")


def _resolved(path):
    try:
        return Path(path).resolve()
    except OSError:
        return Path(path).absolute()


def palette_colors(text):
    """--palette-colors の値: 整数か auto。"""
    if text == "auto":
        return text
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("整数か auto を指定してください") from None


def block_rdo_strength(text):
    """--block-rdo の値: 数 (強さ) か auto。"""
    if text == "auto":
        return text
    try:
        return float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("数か auto を指定してください") from None


def gpu_self_test(gpu, dither_method, apply_perceptual):
    """選んだ GPU で減色処理が最後まで動くかを小さな入力で確かめる (DirectML の未対応演算などを事前に検出)。"""
    rng = np.random.default_rng(0)
    frames = [rng.integers(0, 256, size=(8, 8, 3), dtype=np.uint8) for _ in range(3)]
    palette_rgb = np.array([item["rgb"] for item in PALETTES["full"]], dtype=np.float64)
    results = list(quantize_frames_gpu(frames, [palette_rgb], [0, len(frames)], 8, 8,
                                       dither_method, apply_perceptual, gpu=gpu))
    if len(results) != len(frames) or any(r.shape != (8, 8) or r.min() < 0 or r.max() >= len(palette_rgb) for r in results):
        raise RuntimeError("GPU quantization returned invalid palette indices")


def select_gpu(preference, dither_method, apply_perceptual):
    """GPU を選び、動作確認に失敗したら CPU にフォールバックする。"""
    if preference == "cpu":
        print(_tr("convert.device_cpu_forced"))
        return None
    gpu = detect_gpu(preference)
    if gpu is None:
        if preference != "auto":
            print(_tr("convert.device_missing", device=preference), file=sys.stderr)
        print(_tr("convert.device_none"))
        return None
    test_dither = dither_method if dither_method in GPU_DITHER_METHODS else "none"
    try:
        gpu_self_test(gpu, test_dither, apply_perceptual)
    except Exception as error:
        print(_tr("convert.gpu_failed", gpu=gpu.describe(), error=error), file=sys.stderr)
        return None
    if dither_method not in GPU_DITHER_METHODS:
        print(_tr("convert.device_cpu_dither", dither=dither_method, gpu=gpu.describe()))
    else:
        print(_tr("convert.device_gpu", gpu=gpu.describe()))
    return gpu


def level_block_specs(palette):
    specs = []
    for item in palette:
        spec = {"block": item["block"]}
        if "states" in item:
            spec["states"] = item["states"]
        specs.append(spec)
    return specs


# 進み具合を知らせる関数 (done, total)。ブラウザ版 (web/worker.js) が進み具合のバーを動かすために設定する
PROGRESS_HOOK = None


# 段階ごとの進み具合を知らせる関数 (段階, 済んだ数, 全体 (分からなければ None))。段階は "analyze" (場面の解析と自動パレット) と
# "convert" (減色と符号化)。ブラウザ版 (web/worker.js) が設定する。Windows 版の画面は、環境変数 STAGE_ENV を "1" にして
# 起動し、STAGE_LINE_PREFIX で始まる機械用の行 (JSON) を読む。どちらも無ければ何も出さない (単体で使うときの出力は同じ)
STAGE_HOOK = None
STAGE_ENV = "BVP_STAGE_PROGRESS"
STAGE_LINE_PREFIX = "@bvp-progress "
# 知らせる間隔 (秒)
STAGE_INTERVAL = 1.0


class StageNotes:
    """1 つの段階の済んだ数を、STAGE_INTERVAL ごとに知らせる (最初と、last=True のときはいつも)。"""

    def __init__(self, stage, total=None, **extra):
        self.stage, self.total = stage, total
        self.lines = os.environ.get(STAGE_ENV) == "1"
        self.next = 0.0
        self(0, last=True, **extra)

    def __call__(self, done, last=False, total=None, **extra):
        if STAGE_HOOK is None and not self.lines:
            return
        now = time.perf_counter()
        if not last and now < self.next:
            return
        self.next = now + STAGE_INTERVAL
        total = self.total if total is None else total
        if STAGE_HOOK is not None:
            STAGE_HOOK(self.stage, done, total)
        if self.lines:
            print(STAGE_LINE_PREFIX + json.dumps({"stage": self.stage, "done": done, "total": total, **extra}), flush=True)


def analyze_with_notes(frames, palette_builder, weight_masks, palette_weight, notes):
    """analyze_gops を、読んだコマの数を notes に知らせながら呼ぶ。自動パレットは場面 (GOP) が終わるたびにまとめて時間が
    かかるので、読んだ数ではなく、パレットまで済んだ所を数える。"""
    read = 0

    def counted():
        nonlocal read
        for frame in frames:
            read += 1
            if palette_builder is None:
                notes(read - 1)
            yield frame

    def build(samples, first_frame):
        palette = palette_builder(samples, first_frame)
        notes(max(0, read - 1))
        return palette

    result = analyze_gops(counted(), build if palette_builder is not None else None, weight_masks, palette_weight)
    notes(read, last=True, total=read)
    return result


class Progress:
    """変換の進み具合を、数秒ごとに 1 行ずつログへ出す (長い動画や立体は数十分かかることがあるため)。
    PROGRESS_HOOK があれば、ログと同じ間隔で (済んだ数, 全体) を渡して呼ぶ。"""

    def __init__(self, total, interval=3.0):
        self.total = max(1, total)
        self.interval = interval
        self.start = time.perf_counter()
        self.last = self.start
        self.notes = StageNotes("convert", self.total)

    def update(self, done):
        self.notes(done, last=done >= self.total)
        now = time.perf_counter()
        if done < self.total and now - self.last < self.interval:
            return
        self.last = now
        elapsed = now - self.start
        fps = done / elapsed if elapsed > 0 else 0.0
        remaining = (self.total - done) / fps if fps > 0 else 0.0
        minutes, seconds = divmod(int(remaining + 0.5), 60)
        print(_tr("convert.progress", done=done, total=self.total, percent=int(100 * done / self.total),
                  fps=f"{fps:.1f}", eta=f"{minutes}:{seconds:02d}"))
        if PROGRESS_HOOK is not None:
            PROGRESS_HOOK(done, self.total)


def build_frame_data(args, width, height, gop_boundaries, palettes, adaptive, encoder, chunks, index, depth=None,
                     solid_rule=None):
    level_blocks = [level_block_specs(pal) for pal in palettes] if adaptive else level_block_specs(palettes[0])
    data = {
        "width": width,
        "height": height,
        "fps": args.fps,
        "frame_count": encoder.stats.total_frames,
        "keyframe_interval": args.keyframe_interval,
        "format": FORMAT_NAME_ENTROPY if encoder.entropy else FORMAT_NAME,
        "mv_block": MV_BLOCK,
        "mv_range": encoder.mv_limit,
        "tile_size": encoder.tile_size,
        "tile_dict_max": encoder.tiles.max_entries if encoder.tiles is not None else 0,
        "gop_boundaries": gop_boundaries,
        "adaptive_palette": adaptive,
        "level_blocks": level_blocks,
        "index": index,
        "chunks": chunks,
    }
    if depth is not None and solid_rule is not None:
        # 2.5D: 符号化したのは (2 × 高さ) 行 × 幅 列の平面 (上が色、下が値)。アドオンが立体に組み立てる
        data.update({"layout": PLANES_LAYOUT, "depth": depth, "air_level": AIR_LEVEL, "solid_rule": solid_rule})
    elif depth is not None:
        # 立体: 盤面は (奥行き × 高さ) 行 × 幅 列。空気は air_level 番で表す
        data.update({"layout": "volume", "depth": depth, "air_level": AIR_LEVEL})
    else:
        data["layout"] = "screen"
    if depth is not None and getattr(args, "view", "blocks") == "anamorphic":
        data["view"] = "anamorphic"
        if getattr(args, "stage_background", None):
            data["stage_background"] = args.stage_background
    return data


def write_frame_data(args, frame_data):
    out_path = Path(args.output)
    # 書き終えてから置き換える (書いている途中で止まっても、前の出力を壊さない。#164)
    write_text_atomic(out_path, f"export const FRAME_DATA = {json.dumps(frame_data, ensure_ascii=False)};\n")
    return out_path


def print_stats(out_path, encoder, num_gops, avg_ssim=0.0, block_rdo=None):
    stats = encoder.stats
    print(f"[MVCodec Benchmark] SSIM: {avg_ssim:.4f}")
    print(f"[MVCodec Benchmark] FileSizeKB: {out_path.stat().st_size / 1024:.2f}")
    print(f"[MVCodec Benchmark] TotalFrames: {stats.total_frames}")
    print(f"[MVCodec Benchmark] SkippedFrames: {stats.skipped_frames}")
    print(f"[MVCodec Benchmark] KeyFrames: {stats.keyframes}")
    print(f"[MVCodec Benchmark] MotionFrames: {stats.motion_frames}")
    print(f"[MVCodec Benchmark] TileFrames: {stats.tile_frames}")
    print(f"[MVCodec Benchmark] TileRefs: {stats.tile_refs}")
    print(f"[MVCodec Benchmark] GOPs: {num_gops}")
    if block_rdo is not None:
        print(f"[MVCodec Benchmark] BlockModes: {json.dumps(block_rdo.stats)}")
        added = np.asarray(block_rdo.added_errors or [0.0])
        print(f"[MVCodec Benchmark] BlockStrengths: {json.dumps(block_rdo.strength_counts)} "
              f"added error mean {added.mean():.2f} p90 {np.percentile(added, 90):.2f}")


class EncoderSet:
    """タイルの大きさだけを変えた複数のエンコーダに同じフレームを流し、一番小さい結果を使う。"""

    def __init__(self, encoders):
        self.encoders = encoders

    def add(self, frame_no, gop_id, frame):
        for encoder in self.encoders:
            encoder.add(frame_no, gop_id, frame)

    def reference(self):
        """アドオンが今表示している盤面 (最後に符号化したフレーム。省略したフレームは含まない)。"""
        return self.encoders[0].reference

    def best(self):
        """一番小さいエンコーダ。最後の GOP も閉じて (入れ物に入れて) から比べる (closing=finish の前に呼ぶ)。"""
        for encoder in self.encoders:
            encoder.close_open_gop()
        return min(self.encoders, key=lambda encoder: encoder.payload_size())


def optimize_colour_plane(block_rdo, planes, source_rgb, palette_rgb, reference, depth, solid_rule):
    """2.5D の立体の色の平面 (上半分) にブロックモードの最適化をかける。値の平面 (下半分) はそのまま。

    色を変えたマスは列の厚みだけブロックを置き直すので、置く費用を厚みで重み付けし、空の列 (厚み 0) は色の誤差に数えない。
    reference は直前に符号化した平面 (2H 行) か None。"""
    height = planes.shape[0] // 2
    colour, values = planes[:height], planes[height:]
    low, high = column_ranges(values, depth, solid_rule)
    thickness = np.maximum(0, high - low + 1)
    previous_colour = None if reference is None else np.asarray(reference).reshape(planes.shape)[:height]
    colour = block_rdo(colour, source_rgb, palette_rgb, previous_colour, place_weight=thickness)
    return np.concatenate([colour, values], axis=0).astype(planes.dtype)


def make_encoder(args, width, rows, gop_boundaries, empty_value, depth=1, change_ratio_fn=None):
    tile_sizes = [4, 8] if args.tile_size == "auto" else [int(args.tile_size)]
    motion_cache = {} if len(tile_sizes) > 1 else None
    return EncoderSet([
        StreamEncoder(
            width=width, rows=rows, gop_boundaries=gop_boundaries, keyframe_interval=args.keyframe_interval,
            adaptive_fps=args.adaptive_fps, scene_threshold=args.scene_threshold, motion=args.motion,
            mv_range=args.mv_range, empty_value=empty_value, tile_size=tile_size, motion_cache=motion_cache,
            depth=depth, change_ratio_fn=change_ratio_fn, entropy=args.entropy,
            entropy_mode=MODE_HUFFMAN if args.entropy_coder == "huffman" else MODE_RANGE,
        )
        for tile_size in tile_sizes
    ])


def convert_vox(args):
    """MagicaVoxel の立体アニメを変換する (減色はブロック色への最近傍対応だけ)。"""
    frames, vox_palettes = load_vox_frames_with_palettes(args.input_vox)
    # .vox はモデルの色にそのまま一番近いブロックを選ぶので、自動のときは全ブロックから選ぶ
    # 立体は横から見るので、ブロックの側面の色で選ぶ
    palette = side_palette(PALETTES["all" if args.palette == "auto" else args.palette])
    block_rgb = np.array([item["rgb"] for item in palette], dtype=np.float64)
    tables = {}

    def color_table(vox_palette):
        """vox の色番号 → ブロックのパレット番号 (ファイルごとにパレットが違うことがあるので、パレットごとに作る)。"""
        key = vox_palette.tobytes()
        if key not in tables:
            table = np.full(256, AIR_LEVEL, dtype=np.int16)
            table[1:] = nearest_levels(vox_palette[:255, :3], block_rgb)  # 色番号 i は palette[i - 1]
            tables[key] = table
        return tables[key]

    depth, height, width = vox_volume_shape(frames)
    total = len(frames)
    gop_boundaries = list(range(0, total, MAX_GOP_SIZE)) + [total]
    encoder = make_encoder(args, width, depth * height, gop_boundaries, AIR_LEVEL, depth)
    gop_ids = iter_gop_ids(gop_boundaries)
    progress = Progress(total)
    # だまし絵は外から見える面だけを写すので、閉じた空洞 (MMD の殻の中など) は埋めてよい (投影が調べる面が減り、速くなる)
    anamorphic = getattr(args, "view", "blocks") == "anamorphic"
    for i, frame in enumerate(frames):
        volume = vox_to_volume(frame, (depth, height, width), color_table(vox_palettes[i]))
        encoder.add(i, next(gop_ids), fill_enclosed_air(volume, AIR_LEVEL) if anamorphic else volume)
        progress.update(i + 1)
    encoder = encoder.best()
    chunks, index = encoder.finish()
    frame_data = build_frame_data(args, width, height, gop_boundaries, [palette], False, encoder, chunks, index, depth)
    out_path = write_frame_data(args, frame_data)
    print_stats(out_path, encoder, len(gop_boundaries) - 1)
    return 0


def needs_ffmpeg(args) -> bool:
    """この変換が ffmpeg を起動するか (動画の入力と、マスク・奥行き・重みの動画)。画像 1 枚 (Pillow で読む)・連番の画像・
    .vox は使わない。"""
    video = args.input_video and Path(args.input_video).suffix.lower() not in IMAGE_EXTENSIONS
    return bool(video or args.mask_video or args.depth_video or args.palette_weight_mask)


def main(argv=None):
    global _tr
    use_utf8_for_pipes()
    args = parse_args(argv)
    _tr = Translator(args.lang or detect_system_language())
    if needs_ffmpeg(args) and not ffmpeg_found(args.ffmpeg):
        # 見つからないと、ffmpeg の名前を出さない FileNotFoundError のトレースバックで止まっていた (リリース前の QA)
        print(_tr("convert.ffmpeg_missing", path=args.ffmpeg), file=sys.stderr)
        return 1
    if args.stage_background:
        # 変換だけではアドオンの中身が分からない。無い ID はアドオンを組み立てるとき (build_addon) に断る (#193)
        print(_tr("convert.stage_background_note", id=args.stage_background))
    if args.mode == "vox":
        return convert_vox(args)

    width, height = args.width, args.height
    volume = args.mode in ("relief", "extrude", "inflate")
    frame_source = make_frame_source(args)
    gpu = select_gpu(args.device, args.dither_method, args.perceptual)

    # --- Pass 1: GOP 分割 (+ 自動パレット) ---
    is_adaptive_palette = args.palette == "auto"
    # 立体は横から見るので、原木などは側面 (樹皮) の色で選ぶ
    # --flat-areas は、自動パレットにも平らな面を塗るブロックを入れる (効くディザのときだけ)
    palette_flat_areas = args.flat_areas if args.dither_method in FLAT_AREA_DITHERS else "off"
    palette_builder = (make_auto_palette_builder(gpu, args.palette_space, args.palette_colors,
                                                 side_palette(AUTO_PALETTE_CANDIDATES) if volume else None,
                                                 palette_flat_areas, args.palette_priority)
                       if is_adaptive_palette else None)
    print(_tr("convert.analyzing"))
    notes = StageNotes("analyze", device="cpu" if gpu is None else "gpu")
    weight_masks = None
    if args.palette_weight_mask and is_adaptive_palette:
        # 人物の範囲などのマスクの動画 (白い所を大事な所とみなす)。色の映像と同じ大きさ・切り取り方で読む
        weight_masks = ffmpeg_frame_generator(args.palette_weight_mask, width, height, args.fps, args.duration,
                                              args.ffmpeg, args.fit)
    gop_boundaries, adaptive_palettes = analyze_with_notes(frame_source(), palette_builder, weight_masks,
                                                           args.palette_weight, notes)
    total_frames = gop_boundaries[-1]
    if total_frames == 0:
        print(_tr("convert.no_frames"), file=sys.stderr)
        return 1
    num_gops = len(gop_boundaries) - 1

    if is_adaptive_palette:
        gop_palettes = adaptive_palettes
    else:
        gop_palettes = [side_palette(PALETTES[args.palette]) if volume else PALETTES[args.palette]] * num_gops
    if max(len(p) for p in gop_palettes) > MAX_PALETTE_COLORS - (1 if volume else 0):
        raise ValueError(f"パレットは最大 {MAX_PALETTE_COLORS} 色までです")
    gop_palettes_rgb = []
    rgb_cache = {}
    for pal in gop_palettes:
        if id(pal) not in rgb_cache:
            rgb_cache[id(pal)] = np.array([item["rgb"] for item in pal], dtype=np.float64)
        gop_palettes_rgb.append(rgb_cache[id(pal)])

    # --- Pass 2: 減色 ---
    # 評価 (SSIM) 用に元フレームを間引いて保持する。減色側が先読みしても番号で取り出せるよう dict にする
    sampled_originals = {}
    # 立体の奥行き (relief) と立体にする範囲 (extrude / inflate) は、減色・ディザ前の元の明るさから決める。
    # ブロック色の明るさを使うと、ディザの粒が奥行きのノイズになり、境目もギザギザになるため
    source_heights = {}
    use_source_heights = volume and not args.depth_video and not args.mask_video and not args.mask_dir
    # ブロックモードの最適化は元の色と比べて選ぶので、元フレームを全部とっておく。平面スクリーンと、2.5D の立体の色の平面にかける
    # (2.5D でない立体 (--volume-encoding voxels / --hollow) にはかけない)
    block_rdo = None
    if args.block_rdo == "auto" or args.block_rdo > 0:
        modes = [mode for mode in BLOCK_MODES if args.motion or mode != "motion"]
        block_rdo = BlockRDO(args.block_rdo, modes=modes, hysteresis=args.temporal_hysteresis, mv_range=args.mv_range,
                             budget=args.rdo_budget, block_cap=args.rdo_block_cap)
    source_frames = {}

    def tee_originals(frames):
        for i, f in enumerate(frames):
            if i % SSIM_SAMPLE_INTERVAL == 0 and i // SSIM_SAMPLE_INTERVAL < SSIM_MAX_SAMPLES:
                sampled_originals[i] = f
            if use_source_heights:
                source_heights[i] = luminance01(f)
            if block_rdo is not None:
                source_frames[i] = f
            yield f

    dither_method = args.dither_method
    pass2_frames = tee_originals(frame_source())
    # --flat-areas は CPU の減色だけにある (GPU 版はまだ無い)。効くディザのときは GPU があっても CPU で減色する
    flat_areas = args.flat_areas if dither_method in FLAT_AREA_DITHERS else "off"
    # 平らな面は、平面スクリーンのブロックモードの最適化 (下の block_rdo) に渡す。使わないときはためない
    flat_masks = {} if flat_areas != "off" and block_rdo is not None and not volume else None
    if gpu is not None and dither_method in GPU_DITHER_METHODS and flat_areas == "off":
        quantized = quantize_frames_gpu(pass2_frames, gop_palettes_rgb, gop_boundaries, width, height,
                                        dither_method, apply_perceptual=args.perceptual, gpu=gpu,
                                        dither_follow_motion=args.dither_follow_motion,
                                        temporal_hysteresis=args.temporal_hysteresis)
    else:
        quantized = quantize_frames_cpu(pass2_frames, gop_palettes, gop_boundaries, width, height,
                                        dither_method, args.perceptual, args.threads, args.dither_follow_motion,
                                        args.temporal_hysteresis, flat_areas, flat_masks)

    # 奥行き (relief) か立体にする範囲 (extrude / inflate) の動画。どちらも明るさを使う
    depth_frames = None
    guide_video = args.depth_video or args.mask_video
    if guide_video:
        # 色の映像と同じ切り取り方 (--fit) にする (違うと、立体の形と色がずれる)
        depth_frames = ffmpeg_frame_generator(guide_video, width, height, args.fps, args.duration, args.ffmpeg, args.fit)
    elif args.mask_dir:
        depth_frames = image_dir_frame_generator(args.mask_dir, width, height, args.fit)
    guide_option = "--depth-video" if args.depth_video else "--mask-video" if args.mask_video else "--mask-dir"

    use_planes = volume and args.volume_encoding != "voxels" and planes_supported(args.mode, args.depth, args.hollow)
    if volume and not use_planes:
        block_rdo = None
    solid_rule = solid_rule_for(args.mode) if use_planes else None
    if volume and args.volume_encoding == "auto" and not use_planes:
        # --hollow や奥行き 128 の extrude / inflate は平面で正確に表せないので、立体のまま送る
        print(_tr("convert.volume_voxels"))
    lifter = VolumeLifter(args.mode, args.depth, threshold=args.extrude_threshold, invert=args.extrude_invert,
                          thickness=args.thickness, make_hollow=args.hollow,
                          hysteresis=args.depth_hysteresis) if volume else None
    if use_planes:
        # 2.5D: 色の平面と値の平面を縦に重ねた 2D 映像として、平面スクリーンと同じ符号化をする
        encoder = make_encoder(args, width, 2 * height, gop_boundaries, -1,
                               change_ratio_fn=volume_change_ratio(width, height, args.depth, solid_rule))
    elif volume:
        encoder = make_encoder(args, width, args.depth * height, gop_boundaries, AIR_LEVEL, args.depth)
    else:
        encoder = make_encoder(args, width, height, gop_boundaries, -1)
    previous_planes = None
    previous_planes_gop = None
    ssim_pairs = []
    gif_frames = []

    progress = Progress(total_frames)
    previous_gop = None
    for i, (frame, gop_id) in enumerate(zip(quantized, iter_gop_ids(gop_boundaries))):
        original = sampled_originals.pop(i, None)
        screen = np.asarray(frame, dtype=np.int32).reshape(height, width)
        reference = None
        if block_rdo is not None:
            # 前の盤面はパレットが同じ間だけ使える (自動パレットで GOP が変わると番号の意味が変わる)
            same_palette = previous_gop is not None and gop_palettes_rgb[gop_id] is gop_palettes_rgb[previous_gop]
            reference = encoder.reference() if same_palette else None
            previous_gop = gop_id
        if block_rdo is not None and not volume:
            screen = block_rdo(screen, source_frames.pop(i), gop_palettes_rgb[gop_id],
                               None if reference is None else reference.reshape(height, width),
                               fresh=flat_masks.pop(i, None) if flat_masks is not None else None)
        if original is not None:
            ssim_pairs.append((original, screen.reshape(-1).copy(), gop_id))
        if args.demo_gif:
            gif_frames.append(gop_palettes_rgb[gop_id].astype(np.uint8)[screen])

        if volume:
            heights = source_heights.pop(i, None)
            if depth_frames is not None:
                depth_frame = next(depth_frames, None)
                if depth_frame is None:
                    raise ValueError(
                        f"{guide_option} のフレームが足りません: {i} フレームしかありませんが、入力は {total_frames} フレームです "
                        f"(どちらも {args.fps} fps で読み込みます)。同じ長さのものを指定してください"
                    )
                heights = luminance01(depth_frame)
            encoded_frame = lifter(screen, gop_palettes_rgb[gop_id], heights)
            if use_planes:
                # 空の列の色は直前の平面のままにするが、自動パレットで GOP が変わると番号の意味が変わり、新しい
                # パレットに無い番号が残ることがある (人物の範囲の動画で、場面が変わって色が減ったときに起きた)
                same_palette = (previous_planes_gop is not None
                                and gop_palettes_rgb[gop_id] is gop_palettes_rgb[previous_planes_gop])
                encoded_frame = volume_to_planes(encoded_frame, solid_rule, previous_planes if same_palette else None)
                previous_planes_gop = gop_id
                if block_rdo is not None:
                    encoded_frame = optimize_colour_plane(block_rdo, encoded_frame, source_frames.pop(i),
                                                          gop_palettes_rgb[gop_id], reference, args.depth, solid_rule)
                previous_planes = encoded_frame
        else:
            encoded_frame = screen
        encoder.add(i, gop_id, encoded_frame)
        progress.update(i + 1)

    if depth_frames is not None:
        extra = sum(1 for _ in depth_frames)
        if extra:
            print(f"warning: {guide_option} has {extra} more frame(s) than the input; they were ignored", file=sys.stderr)
    encoder = encoder.best()
    chunks, index = encoder.finish()
    if encoder.stats.total_frames != total_frames:
        raise RuntimeError(
            f"1パス目と2パス目でフレーム数が一致しません ({total_frames} != {encoder.stats.total_frames})"
        )
    frame_data = build_frame_data(args, width, height, gop_boundaries, gop_palettes, is_adaptive_palette,
                                  encoder, chunks, index, args.depth if volume else None, solid_rule)
    out_path = write_frame_data(args, frame_data)

    # --- 評価 ---
    avg_ssim = 0.0
    if ssim_pairs:
        scores = [
            calculate_ssim_global(orig, gop_palettes_rgb[gop_id].astype(np.uint8)[idx].reshape(height, width, 3))
            for orig, idx, gop_id in ssim_pairs
        ]
        avg_ssim = float(np.mean(scores))

    if args.demo_gif and gif_frames:
        print("Generating demo GIF...")
        images = [Image.fromarray(f).resize((width * 4, height * 4), Image.Resampling.NEAREST) for f in gif_frames]
        images[0].save(args.demo_gif, save_all=True, append_images=images[1:], optimize=True,
                       duration=int(1000 / args.fps), loop=0)
        print(f"Demo GIF saved to {args.demo_gif}")

    print_stats(out_path, encoder, num_gops, avg_ssim, block_rdo)
    if is_adaptive_palette:
        print(f"[MVCodec Benchmark] PaletteColors: {[len(p) for p in gop_palettes]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
