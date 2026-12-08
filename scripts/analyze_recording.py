"""OBS の録画 (Minecraft の画面) から、スクリーンの絵の更新・止まり・音・目印の時刻を数える。

    python scripts/analyze_recording.py rec.mkv [--region x,y,w,h] [--border x,y,w,h] [--threshold 1.0]
        [--start 秒] [--end 秒] [--marker 名前=x,y,w,h,r,g,b ...] [--json out.json]

2026-11-23 の実機の確認 (docs/research/mmd_dual_path_benchmark_2026-11.md の 3 章) で使った方法を、そのまま道具にしたもの:
**プレイヤーが止まっている (周りが変わらない) 秒に、スクリーンの所の絵が変わったコマを数える。**

- 更新: コマ i の画面の領域 (--region。既定は真ん中の縦横それぞれ半分) が、前のコマと平均の絶対差 (0〜255) で --threshold (既定 1.0) を
  超えて違えば「更新」。60 fps の録画で 30 fps の動画なら、1 秒に約 30 回
- 止まっている秒: その秒の全コマで、周り (--border の外側の長方形から画面の領域を除いた枠。既定は画面を縦横 10 % 広げたもの) の
  平均の絶対差が --border-threshold (既定 0.5) 以下。視点が動いた秒の更新は、動画のコマではないかもしれないので数えない
- 止まり: 更新と更新の間のコマの数 (60 fps で 30 fps の動画なら普通は 2)。一番長い止まりと、止まっている秒だけのコマの数の分布を出す
- 音: ffprobe が見つけた音声トラックごとに、全部 0 か (OBS が音を録れていないとき)・1 秒ごとの音量 (dBFS、実効値)・音が出始めた時刻
- 目印: --marker で、領域の平均の色が指定の色に近い (最大の差が --marker-tolerance 以下) 最初のコマの時刻。2 つ以上あれば、最初の 2 つの間の秒数
- 映像の動き始め (最初の更新) と音の出始めの差 = audio_minus_video_s (音声の同期の目安)

scripts/make_sync_test_video.py の試験用の動画を再生した録画には、次の 2 つも使える (指定したときだけ動く):
- --flash x,y,w,h: 領域の平均の明るさが (中央値 + 最大) / 2 を下から超えたコマを光の時刻、音が 0.2 秒以上の無音の後に出始めた時刻を
  クリックの時刻とし、光ごとに一番近いクリック (0.5 秒以内) との差 (音 − 映像、秒) を出す
- --frame-code x,y,w,h: コマごとに下の端の符号を読み (decode_frame_code)、続けて同じ番号を 1 つにまとめた列から、
  後ろへの飛び (番号が減った) と前への飛び (2 つ以上進んだ) の回数と最大の幅、読めなかったコマの数を出す

時刻は録画の先頭からの秒 (--start を付けても、録画の先頭が 0)。fps は ffprobe の avg_frame_rate (可変フレームレートの録画では目安)。
しきい値は録画の画質で変わるので、止まっている画面の録画で一度 --threshold の下限 (差の中央値) を見てから決める。
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mvcodec.resources import use_utf8_for_pipes  # noqa: E402

MAX_DECODE_WIDTH = 640
BORDER_MARGIN = 0.10
AUDIO_RATE = 16000
ONSET_WINDOW_SECONDS = 0.01
FLOOR_DB = -120.0
CHUNK_FRAMES = 128
CODE_BITS = 11                 # scripts/make_sync_test_video.py の CODE_BITS と同じ
CODE_MIN_CONTRAST = 24.0       # 四角の左右の明るさの差の中央値がこれ未満なら、符号の帯が映っていない
CODE_AMBIGUOUS = 0.4           # 左右の差が中央値のこの割合未満の四角は読めない
FLASH_MIN_RISE = 30.0          # 光る所の明るさの (最大 − 中央値) がこれ未満なら、光は無い
CLICK_QUIET_SECONDS = 0.2      # クリックとみなすには、この秒だけ前が無音
PAIR_SECONDS = 0.5             # 光とクリックを組にする最大の差


def parse_region(text: str) -> tuple[int, int, int, int]:
    """"x,y,w,h" → (x, y, w, h)。"""
    try:
        values = [int(v) for v in str(text).split(",")]
    except ValueError as error:
        raise ValueError(f"領域は x,y,w,h の整数 4 つにしてください: {text}") from error
    if len(values) != 4 or values[2] <= 0 or values[3] <= 0 or values[0] < 0 or values[1] < 0:
        raise ValueError(f"領域は x,y,w,h (x・y は 0 以上、w・h は 1 以上) にしてください: {text}")
    return tuple(values)


def parse_marker(text: str) -> tuple[str, tuple[int, int, int, int], tuple[int, int, int]]:
    """"名前=x,y,w,h,r,g,b" → (名前, 領域, 色)。"""
    name, _, rest = str(text).partition("=")
    parts = rest.split(",")
    if not name or len(parts) != 7:
        raise ValueError(f"目印は 名前=x,y,w,h,r,g,b にしてください: {text}")
    region = parse_region(",".join(parts[:4]))
    try:
        colour = tuple(int(v) for v in parts[4:])
    except ValueError as error:
        raise ValueError(f"目印の色は整数 3 つにしてください: {text}") from error
    if any(not 0 <= c <= 255 for c in colour):
        raise ValueError(f"目印の色は 0〜255 にしてください: {text}")
    return name, region, colour


def _run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, check=False, **kwargs)


def probe(path: Path) -> dict:
    """ffprobe で、映像の大きさ・fps と、音声トラックの数。"""
    if shutil.which("ffprobe") is None or shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg と ffprobe が PATH に必要です")
    result = _run(["ffprobe", "-v", "error", "-show_entries",
                   "stream=index,codec_type,width,height,avg_frame_rate,r_frame_rate", "-of", "json", str(path)])
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe が読めません: {result.stderr.decode('utf-8', 'replace').strip()}")
    streams = json.loads(result.stdout or b"{}").get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise RuntimeError("映像のトラックがありません")
    rate = video.get("avg_frame_rate") or "0/0"
    if rate in ("0/0", "0"):
        rate = video.get("r_frame_rate", "0/0")
    fps = float(Fraction(rate)) if rate not in ("0/0", "0") else 0.0
    if fps <= 0:
        raise RuntimeError("fps が分かりません")
    return {"width": int(video["width"]), "height": int(video["height"]), "fps": fps,
            "audio_tracks": sum(1 for s in streams if s.get("codec_type") == "audio")}


def _seek_args(start: float) -> list[str]:
    return ["-ss", f"{start:.6f}"] if start > 0 else []


def _decode_gray(path: Path, outer: tuple[int, int, int, int], scale: int, start: float, count: int | None, fps: float):
    """録画の外側の長方形を scale 分の 1 にした灰色のコマを、(n, h, w) の uint8 で 128 コマずつ出す。"""
    x, y, w, h = outer
    out_w, out_h = w // scale, h // scale
    vf = f"crop={out_w * scale}:{out_h * scale}:{x}:{y},scale={out_w}:{out_h}:flags=area,format=gray"
    cmd = ["ffmpeg", "-v", "error", *_seek_args(start), "-i", str(path), "-an", "-fps_mode", "passthrough", "-vf", vf]
    if count is not None:
        cmd += ["-frames:v", str(count)]
    cmd += ["-f", "rawvideo", "-pix_fmt", "gray", "-"]
    # ffmpeg の警告 (録画の時刻の丸めで dts の警告が毎コマ出ることがある) でパイプが詰まらないよう、stderr はファイルへ
    errors = tempfile.TemporaryFile()
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors)
    size = out_w * out_h
    try:
        while True:
            data = process.stdout.read(size * CHUNK_FRAMES)
            if not data:
                break
            # 読み込みが途中で切れても、コマの整数倍にそろえる (残りは次の読み込みへ)
            while len(data) % size:
                more = process.stdout.read(size - len(data) % size)
                if not more:
                    data = data[: len(data) - len(data) % size]
                    break
                data += more
            if data:
                yield np.frombuffer(data, np.uint8).reshape(-1, out_h, out_w)
    finally:
        process.stdout.close()
        code = process.wait()
        errors.seek(0)
        error = errors.read().decode("utf-8", "replace").strip()[-500:]
        errors.close()
        if code != 0:
            raise RuntimeError(f"ffmpeg が映像を読めません: {error}")


def _diffs(path: Path, outer, region, scale: int, start: float, count: int | None, fps: float):
    """コマごとの (画面の領域の平均の差, 周りの枠の平均の差)。最初のコマの差は 0。"""
    ox, oy, ow, oh = outer
    rx, ry, rw, rh = region
    sx0, sy0 = (rx - ox) // scale, (ry - oy) // scale
    sx1, sy1 = sx0 + max(rw // scale, 1), sy0 + max(rh // scale, 1)
    out_w, out_h = ow // scale, oh // scale
    region_pixels = (sy1 - sy0) * (sx1 - sx0)
    ring_pixels = out_w * out_h - region_pixels
    region_diff: list[np.ndarray] = []
    border_diff: list[np.ndarray] = []
    previous = None
    for chunk in _decode_gray(path, outer, scale, start, count, fps):
        stacked = chunk.astype(np.int16) if previous is None else np.concatenate([previous[None], chunk]).astype(np.int16)
        delta = np.abs(np.diff(stacked, axis=0))
        if previous is None:
            delta = np.concatenate([np.zeros((1, out_h, out_w), np.int16), delta])
        region_sum = delta[:, sy0:sy1, sx0:sx1].sum(axis=(1, 2), dtype=np.float64)
        total = delta.sum(axis=(1, 2), dtype=np.float64)
        region_diff.append(region_sum / region_pixels)
        border_diff.append((total - region_sum) / ring_pixels if ring_pixels > 0 else np.zeros(len(delta)))
        previous = chunk[-1]
    if not region_diff:
        raise RuntimeError("映像のコマが 1 つも読めませんでした")
    return np.concatenate(region_diff), np.concatenate(border_diff)


def _marker_times(path: Path, marker, tolerance: int, start: float, frames: int, fps: float) -> float | None:
    name, (x, y, w, h), colour = marker
    cmd = ["ffmpeg", "-v", "error", *_seek_args(start), "-i", str(path), "-an", "-fps_mode", "passthrough", "-vf",
           f"crop={w}:{h}:{x}:{y},scale=1:1:flags=area,format=rgb24", "-frames:v", str(frames), "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-"]
    result = _run(cmd)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg が目印 {name} を読めません: {result.stderr.decode('utf-8', 'replace').strip()}")
    pixels = np.frombuffer(result.stdout[: len(result.stdout) // 3 * 3], np.uint8).reshape(-1, 3).astype(np.int16)
    near = np.abs(pixels - np.array(colour, np.int16)).max(axis=1) <= tolerance
    hits = np.flatnonzero(near)
    return float(start + hits[0] / fps) if len(hits) else None


def _audio(path: Path, tracks: int, start: float, end: float | None, seconds: int, onset_db: float) -> list[dict]:
    report = []
    for index in range(tracks):
        cmd = ["ffmpeg", "-v", "error", *_seek_args(start), "-i", str(path)]
        if end is not None:
            cmd += ["-t", f"{end - start:.6f}"]
        cmd += ["-map", f"0:a:{index}", "-vn", "-ac", "1", "-ar", str(AUDIO_RATE), "-f", "s16le", "-"]
        result = _run(cmd)
        data = result.stdout[: len(result.stdout) // 2 * 2]
        samples = np.frombuffer(data, np.int16).astype(np.float64)
        if result.returncode != 0 or len(samples) == 0:
            report.append({"index": index, "present": False, "all_zero": False, "peak_db": None, "onset_s": None,
                           "loudness_db": []})
            continue
        report.append(_track_report(index, samples, start, seconds, onset_db))
    return report


def _samples(path: Path, index: int, start: float, end: float | None) -> np.ndarray | None:
    cmd = ["ffmpeg", "-v", "error", *_seek_args(start), "-i", str(path)]
    if end is not None:
        cmd += ["-t", f"{end - start:.6f}"]
    cmd += ["-map", f"0:a:{index}", "-vn", "-ac", "1", "-ar", str(AUDIO_RATE), "-f", "s16le", "-"]
    result = _run(cmd)
    data = result.stdout[: len(result.stdout) // 2 * 2]
    if result.returncode != 0 or not data:
        return None
    return np.frombuffer(data, np.int16).astype(np.float64)


def click_times(samples: np.ndarray, start: float, onset_db: float) -> list[float]:
    """音が CLICK_QUIET_SECONDS 以上の無音の後に onset_db を超えた時刻 (秒、10 ms 刻み)。"""
    window = int(AUDIO_RATE * ONSET_WINDOW_SECONDS)
    usable = len(samples) // window * window
    if not usable:
        return []
    rms = np.sqrt((samples[:usable].reshape(-1, window) ** 2).mean(axis=1))
    above = rms > 32768 * 10 ** (onset_db / 20)
    quiet = round(CLICK_QUIET_SECONDS / ONSET_WINDOW_SECONDS)
    times = []
    for i in np.flatnonzero(above):
        if not above[max(0, i - quiet):i].any():
            times.append(round(start + float(i) * ONSET_WINDOW_SECONDS, 3))
    return times


def flash_times(levels: np.ndarray, start: float, fps: float) -> list[float]:
    """明るさ (コマごとの平均) が (中央値 + 最大) / 2 を下から超えたコマの時刻。"""
    if len(levels) == 0 or levels.max() - np.median(levels) < FLASH_MIN_RISE:
        return []
    line = (np.median(levels) + levels.max()) / 2
    bright = levels > line
    rising = bright & ~np.concatenate([[False], bright[:-1]])
    return [round(start + float(i) / fps, 6) for i in np.flatnonzero(rising)]


def pair_offsets(flashes: list[float], clicks: list[float]) -> list[float]:
    """光ごとに、一番近いクリック (PAIR_SECONDS 以内) との差 (クリック − 光、秒)。組にならない光は飛ばす。"""
    offsets = []
    for flash in flashes:
        if not clicks:
            break
        nearest = min(clicks, key=lambda c: abs(c - flash))
        if abs(nearest - flash) <= PAIR_SECONDS:
            offsets.append(round(nearest - flash, 3))
    return offsets


def decode_frame_code(gray: np.ndarray, region: tuple[int, int, int, int], bits: int = CODE_BITS) -> int | None:
    """灰色のコマの region (x,y,w,h) にあるコマの符号を読む。四角 bits 個、左が上の桁、四角の左半分が右半分より明るければ 1。
    帯が映っていない (左右の差の中央値が CODE_MIN_CONTRAST 未満)・左右の差が小さい四角がある (CODE_AMBIGUOUS) なら None。"""
    x, y, w, h = region
    cell = w / bits
    rows = slice(int(y + 0.25 * h), max(int(y + 0.75 * h), int(y + 0.25 * h) + 1))
    diffs = []
    for i in range(bits):
        left = gray[rows, int(x + (i + 0.15) * cell):max(int(x + (i + 0.4) * cell), int(x + (i + 0.15) * cell) + 1)]
        right = gray[rows, int(x + (i + 0.6) * cell):max(int(x + (i + 0.85) * cell), int(x + (i + 0.6) * cell) + 1)]
        diffs.append(float(left.mean()) - float(right.mean()))
    diffs = np.array(diffs)
    contrast = float(np.median(np.abs(diffs)))
    if contrast < CODE_MIN_CONTRAST or (np.abs(diffs) < CODE_AMBIGUOUS * contrast).any():
        return None
    value = 0
    for d in diffs:
        value = value * 2 + int(d > 0)
    return value


def code_jumps(codes: list[int], bits: int = CODE_BITS) -> tuple[dict, dict]:
    """番号の列 (続けて同じ番号はまとめたもの) の (後ろへの飛び, 前への飛び)。それぞれ {"count", "max"}。
    番号は 2 ** bits で 0 に戻るので、差は -半分〜半分 に直してから見る。"""
    modulo = 2 ** bits
    backward, forward = {"count": 0, "max": 0}, {"count": 0, "max": 0}
    for a, b in zip(codes[:-1], codes[1:]):
        delta = (b - a) % modulo
        if delta >= modulo // 2:
            delta -= modulo
        if delta < 0:
            backward["count"] += 1
            backward["max"] = max(backward["max"], -delta)
        elif delta >= 2:
            forward["count"] += 1
            forward["max"] = max(forward["max"], delta)
    return backward, forward


def _region_frames(path: Path, region, start: float, frames: int, fps: float):
    """録画の region を灰色で読み、(縮めた倍率, コマの塊) を出す。"""
    scale = max(1, math.ceil(region[2] / MAX_DECODE_WIDTH))
    return scale, _decode_gray(path, region, scale, start, frames, fps)


def _check_inside(name: str, region, width: int, height: int) -> None:
    x, y, w, h = region
    if x + w > width or y + h > height or w < 1 or h < 1:
        raise ValueError(f"{name} の領域が録画 ({width}x{height}) からはみ出します: {x},{y},{w},{h}")


def _db(rms: float) -> float:
    return FLOOR_DB if rms <= 0 else max(FLOOR_DB, 20 * math.log10(rms / 32768))


def _track_report(index: int, samples: np.ndarray, start: float, seconds: int, onset_db: float) -> dict:
    peak = float(np.abs(samples).max())
    all_zero = peak == 0
    loudness = []
    for second in range(seconds):
        part = samples[second * AUDIO_RATE:(second + 1) * AUDIO_RATE]
        loudness.append(round(_db(float(np.sqrt(np.mean(part ** 2)))) if len(part) else FLOOR_DB, 1))
    window = int(AUDIO_RATE * ONSET_WINDOW_SECONDS)
    onset = None
    usable = len(samples) // window * window
    if usable and not all_zero:
        rms = np.sqrt((samples[:usable].reshape(-1, window) ** 2).mean(axis=1))
        above = np.flatnonzero(rms > 32768 * 10 ** (onset_db / 20))
        if len(above):
            onset = round(start + float(above[0]) * ONSET_WINDOW_SECONDS, 3)
    return {"index": index, "present": True, "all_zero": all_zero, "peak_db": round(_db(peak), 1), "onset_s": onset,
            "loudness_db": loudness}


def default_regions(width: int, height: int, region=None, border=None) -> tuple[tuple, tuple]:
    """(画面の領域, 周りの外側の長方形)。領域の既定は真ん中の縦横それぞれ半分、外側の既定は領域を縦横 10 % 広げたもの。"""
    if region is None:
        region = (width // 4, height // 4, width // 2, height // 2)
    x, y, w, h = region
    if x + w > width or y + h > height:
        raise ValueError(f"領域が録画 ({width}x{height}) からはみ出します: {x},{y},{w},{h}")
    if border is None:
        dx, dy = round(width * BORDER_MARGIN), round(height * BORDER_MARGIN)
        left, top = max(0, x - dx), max(0, y - dy)
        border = (left, top, min(width, x + w + dx) - left, min(height, y + h + dy) - top)
    bx, by, bw, bh = border
    if bx > x or by > y or bx + bw < x + w or by + bh < y + h or bx + bw > width or by + bh > height:
        raise ValueError(f"周りの長方形は、画面の領域を含み、録画の中に収まるようにしてください: {bx},{by},{bw},{bh}")
    return tuple(region), tuple(border)


def analyze(path, *, region=None, border=None, threshold: float = 1.0, border_threshold: float = 0.5, start: float = 0.0,
            end: float | None = None, fps: float | None = None, markers=(), marker_tolerance: int = 40, top: int = 5,
            onset_db: float = -50.0, flash=None, frame_code=None, code_bits: int = CODE_BITS) -> dict:
    """録画を調べて、数と時刻の dict を返す (キーは docs/research/rendered_mmd_runtime_2026-11.md と --json の中身)。"""
    path = Path(path)
    info = probe(path)
    fps = fps or info["fps"]
    width, height = info["width"], info["height"]
    region, outer = default_regions(width, height, region, border)
    scale = max(1, math.ceil(outer[2] / MAX_DECODE_WIDTH))
    # 前のコマ (差を取る相手) を 1 つ多く読む。-ss は指定より後ろのコマから出すので、1.5 コマ前から始めて最初の 1 コマを捨てる
    decode_start = max(0.0, start - 1.5 / fps) if start > 0 else 0.0
    wanted = None if end is None else max(1, round((end - start) * fps))
    count = None if wanted is None else wanted + (1 if start > 0 else 0)
    region_diff, border_diff = _diffs(path, outer, region, scale, decode_start, count, fps)
    if start > 0:
        region_diff, border_diff = region_diff[1:], border_diff[1:]
    frames = len(region_diff)
    if frames == 0:
        raise RuntimeError("指定の範囲に映像のコマがありません")
    times = start + np.arange(frames) / fps
    updates = region_diff > threshold
    updates[0] = False if start == 0 else updates[0]
    seconds_first = int(math.floor(start))
    seconds_last = int(math.floor(times[-1]))
    update_frames = np.flatnonzero(updates)
    first_update = float(times[update_frames[0]]) if len(update_frames) else None
    last_update = float(times[update_frames[-1]]) if len(update_frames) else None

    per_second = []
    for second in range(seconds_first, seconds_last + 1):
        mask = (times >= second) & (times < second + 1)
        border_max = float(border_diff[mask].max()) if mask.any() else 0.0
        per_second.append({"second": second, "updates": int(updates[mask].sum()), "border_max": round(border_max, 3),
                           "still": border_max <= border_threshold})

    # 止まり: 更新と更新の間のコマの数。止まっている = その間の全コマで周りが変わっていない
    stalls = []
    histogram: dict[int, int] = {}
    for a, b in zip(update_frames[:-1], update_frames[1:]):
        gap = int(b - a)
        still = bool((border_diff[a + 1:b + 1] <= border_threshold).all())
        stalls.append({"start_s": round(float(times[a]), 6), "frames": gap, "seconds": gap / fps, "still": still})
        if still:
            histogram[gap] = histogram.get(gap, 0) + 1
    stalls.sort(key=lambda s: (-s["frames"], s["start_s"]))

    # 動画が流れていた秒 (最初の更新から最後の更新までにかかる秒) のうち、止まっている秒の更新の数
    active = [s for s in per_second if first_update is not None and s["second"] + 1 > first_update
              and s["second"] <= last_update and s["still"]]
    counts = [s["updates"] for s in active]
    summary = {
        "still_seconds": sum(1 for s in per_second if s["still"]),
        "updates_in_active_still_seconds": counts,
        "median_updates_per_second": float(np.median(counts)) if counts else 0,
        "min_updates_per_second": min(counts) if counts else 0,
        "max_updates_per_second": max(counts) if counts else 0,
        "region_diff_median": round(float(np.median(region_diff)), 4),
        "border_diff_median": round(float(np.median(border_diff)), 4),
    }

    marker_specs = [parse_marker(m) for m in markers]
    found = {}
    for spec in marker_specs:
        _name, (mx, my, mw, mh), _colour = spec
        if mx + mw > width or my + mh > height:
            raise ValueError(f"目印 {spec[0]} が録画からはみ出します")
        found[spec[0]] = _marker_times(path, spec, marker_tolerance, start, frames, fps)
    marker_delta = (list(found.values())[1] - list(found.values())[0]
                    if len(found) >= 2 and all(t is not None for t in list(found.values())[:2]) else None)

    audio = _audio(path, info["audio_tracks"], start, end, int(math.ceil(frames / fps)), onset_db)
    onset = next((t["onset_s"] for t in audio if t["onset_s"] is not None), None)
    extra = {}
    if flash is not None:
        _check_inside("光", flash, width, height)
        _scale, chunks = _region_frames(path, flash, start, frames, fps)
        levels = np.concatenate([c.reshape(len(c), -1).mean(axis=1) for c in chunks])
        flashes = flash_times(levels, start, fps)
        track = next((t["index"] for t in audio if t["present"] and not t["all_zero"]), None)
        samples = None if track is None else _samples(path, track, start, end)
        clicks = [] if samples is None else click_times(samples, start, onset_db)
        offsets = pair_offsets(flashes, clicks)
        extra.update({"flashes": flashes, "clicks": clicks, "sync_offsets_s": offsets,
                      "sync_offset_max_s": max(offsets, key=abs) if offsets else None})
    if frame_code is not None:
        _check_inside("コマの符号", frame_code, width, height)
        scale, chunks = _region_frames(path, frame_code, start, frames, fps)
        small = (0, 0, frame_code[2] // scale, frame_code[3] // scale)
        read = [decode_frame_code(g.astype(np.float64), small, code_bits) for c in chunks for g in c]
        codes = []
        for value in read:
            if value is not None and (not codes or codes[-1] != value):
                codes.append(value)
        backward, forward = code_jumps(codes, code_bits)
        extra.update({"frame_codes": codes, "backward_jumps": backward, "forward_jumps": forward,
                      "unreadable_frames": sum(1 for v in read if v is None)})
    return {**extra,
        "file": str(path), "fps": fps, "size": [width, height], "frames": frames, "start_s": start,
        "duration_s": frames / fps, "region": list(region), "border_outer": list(outer), "downscale": scale,
        "threshold": threshold, "border_threshold": border_threshold,
        "per_second": per_second, "summary": summary, "stalls": stalls[:top],
        "gap_histogram_still": {str(k): histogram[k] for k in sorted(histogram)},
        "first_update_s": first_update, "last_update_s": last_update,
        "audio": audio, "audio_onset_s": onset,
        "audio_minus_video_s": (onset - first_update) if onset is not None and first_update is not None else None,
        "markers": found, "marker_delta_s": marker_delta,
    }


def format_report(r: dict) -> str:
    lines = [f"{r['file']}",
             f"録画: {r['size'][0]}x{r['size'][1]}、{r['fps']:.3f} fps、{r['frames']} コマ、{r['duration_s']:.2f} 秒 "
             f"(範囲 {r['start_s']:.2f} 秒から)",
             f"画面の領域 x,y,w,h = {','.join(map(str, r['region']))}、周りの外側 = {','.join(map(str, r['border_outer']))}、"
             f"更新のしきい値 {r['threshold']}、周りのしきい値 {r['border_threshold']}",
             f"差の中央値: 画面 {r['summary']['region_diff_median']}、周り {r['summary']['border_diff_median']} "
             "(止まっている画面の録画なら、しきい値はこれより上にする)",
             "", "1 秒あたりの更新 (止まっている = 周りが変わっていない秒):"]
    for s in r["per_second"]:
        lines.append(f"  {s['second']:4d} 秒: {s['updates']:3d} 回  周りの最大の差 {s['border_max']:6.3f}  "
                     + ("止まっている" if s["still"] else "視点が動いた (数えない)"))
    s = r["summary"]
    lines += ["", f"止まっている秒 {s['still_seconds']} 秒。流れていた秒の更新: {s['updates_in_active_still_seconds']} "
              f"(中央値 {s['median_updates_per_second']:g}、最小 {s['min_updates_per_second']}、最大 {s['max_updates_per_second']})"]
    if r["first_update_s"] is not None:
        lines.append(f"最初の更新 {r['first_update_s']:.3f} 秒、最後の更新 {r['last_update_s']:.3f} 秒")
    lines.append("一番長い止まり (更新と更新の間。60 fps の録画で 30 fps なら普通は 2 コマ):")
    for stall in r["stalls"]:
        lines.append(f"  {stall['start_s']:.3f} 秒から {stall['frames']} コマ ({stall['seconds']:.3f} 秒)"
                     + ("" if stall["still"] else "  視点が動いていた"))
    if not r["stalls"]:
        lines.append("  (更新が 2 回以上ありません)")
    if r["gap_histogram_still"]:
        lines.append("止まっている秒の、更新の間隔 (コマ: 回数): "
                     + ", ".join(f"{k}: {v}" for k, v in r["gap_histogram_still"].items()))
    lines.append("")
    if not r["audio"]:
        lines.append("音声トラックなし")
    for track in r["audio"]:
        label = f"音声トラック {track['index']}: "
        if not track["present"]:
            lines.append(label + "音のデータがありません")
        elif track["all_zero"]:
            lines.append(label + "全部 0 (無音。OBS が音を録れていない)")
        else:
            onset = "なし" if track["onset_s"] is None else f"{track['onset_s']:.3f} 秒"
            lines.append(label + f"音あり、ピーク {track['peak_db']} dBFS、音の出始め {onset}")
            lines.append("  1 秒ごとの音量 (dBFS): " + " ".join(f"{v:g}" for v in track["loudness_db"]))
    if r["audio_minus_video_s"] is not None:
        lines.append(f"音の出始め - 映像の最初の更新 = {r['audio_minus_video_s']:+.3f} 秒")
    for name, time in r["markers"].items():
        lines.append(f"目印 {name}: " + ("見つかりません" if time is None else f"{time:.3f} 秒"))
    if r["marker_delta_s"] is not None:
        names = list(r["markers"])
        lines.append(f"目印 {names[1]} - {names[0]} = {r['marker_delta_s']:.3f} 秒")
    if "flashes" in r:
        lines.append(f"光 {len(r['flashes'])} 回、クリック {len(r['clicks'])} 回、組になった {len(r['sync_offsets_s'])} 組")
        if r["sync_offsets_s"]:
            lines.append(f"音 − 映像 (秒): 絶対値の最大 {r['sync_offset_max_s']:+.3f}  一覧 "
                         + " ".join(f"{v:+.3f}" for v in r["sync_offsets_s"]))
        else:
            lines.append("音 − 映像: 組になる光とクリックがありません (領域・音を確かめてください)")
    if "frame_codes" in r:
        b, f = r["backward_jumps"], r["forward_jumps"]
        first_last = f"{r['frame_codes'][0]}〜{r['frame_codes'][-1]}" if r["frame_codes"] else "なし"
        lines.append(f"コマの符号: 番号 {len(r['frame_codes'])} 個 ({first_last})、読めなかったコマ {r['unreadable_frames']}")
        lines.append(f"後ろへの飛び {b['count']} 回 (最大 {b['max']} コマ)、前への飛び (2 つ以上) {f['count']} 回 (最大 {f['max']} コマ)")
    return "\n".join(lines)


def main(argv=None) -> int:
    use_utf8_for_pipes()
    parser = argparse.ArgumentParser(description="OBS の録画から、スクリーンの更新・止まり・音・目印を数える")
    parser.add_argument("video", help="録画のファイル")
    parser.add_argument("--region", default=None, help="スクリーンの領域 x,y,w,h (画素。既定は真ん中の縦横それぞれ半分)")
    parser.add_argument("--border", default=None, help="周りの外側の長方形 x,y,w,h (画面の領域を含むこと。既定は領域を 10 %% 広げたもの)")
    parser.add_argument("--threshold", type=float, default=1.0, help="更新とみなす平均の絶対差 (0〜255、既定 1.0)")
    parser.add_argument("--border-threshold", type=float, default=0.5, help="周りが止まっているとみなす平均の絶対差 (既定 0.5)")
    parser.add_argument("--start", type=float, default=0.0, help="調べ始める秒")
    parser.add_argument("--end", type=float, default=None, help="調べ終わる秒")
    parser.add_argument("--fps", type=float, default=None, help="録画の fps (既定は ffprobe の値)")
    parser.add_argument("--marker", action="append", default=[], metavar="名前=x,y,w,h,r,g,b",
                        help="目印 (領域の平均の色が r,g,b に近くなる最初のコマの時刻)。2 つ以上で最初の 2 つの間の秒数も出す")
    parser.add_argument("--marker-tolerance", type=int, default=40, help="目印の色の許す差 (各色の最大、既定 40)")
    parser.add_argument("--top", type=int, default=5, help="出す止まりの数 (既定 5)")
    parser.add_argument("--audio-onset-db", type=float, default=-50.0, help="音が出始めたとみなす音量 (dBFS、既定 -50)")
    parser.add_argument("--flash", default=None, metavar="x,y,w,h",
                        help="試験用の動画の光る所。光とクリックの時刻の差 (音 − 映像) を 1 秒ごとに出す")
    parser.add_argument("--frame-code", default=None, metavar="x,y,w,h",
                        help="試験用の動画のコマの符号の帯。コマの番号の列と、後ろ・前への飛びを出す")
    parser.add_argument("--code-bits", type=int, default=CODE_BITS, help=f"コマの符号の四角の数 (既定 {CODE_BITS})")
    parser.add_argument("--json", default=None, help="結果を JSON で書くパス")
    args = parser.parse_args(argv)
    video = Path(args.video)
    if not video.is_file():
        print(f"エラー: 録画が見つかりません: {video}", file=sys.stderr)
        return 1
    try:
        report = analyze(video, region=parse_region(args.region) if args.region else None,
                         border=parse_region(args.border) if args.border else None, threshold=args.threshold,
                         border_threshold=args.border_threshold, start=args.start, end=args.end, fps=args.fps,
                         markers=args.marker, marker_tolerance=args.marker_tolerance, top=args.top,
                         onset_db=args.audio_onset_db, flash=parse_region(args.flash) if args.flash else None,
                         frame_code=parse_region(args.frame_code) if args.frame_code else None,
                         code_bits=args.code_bits)
    except (ValueError, RuntimeError) as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1
    print(format_report(report))
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
