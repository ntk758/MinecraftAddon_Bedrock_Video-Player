"""画像モード: 動画のコマを atlas (シート) の PNG に並べ、テクスチャのメモリ量を見積もる。

ブロックモードの変換 (convert.py) とは独立していて、ffmpeg で取り出した RGB のコマを格子状に並べるだけ。
シート 1 枚の大きさは max_sheet 以内で、最後のシートも縮めずに全シート同じ大きさにする
(uv_anim のオフセットや textures 配列のシートを、1 つの大きさで計算できるように)。
"""
from __future__ import annotations

import math
import os
import subprocess
from pathlib import Path
from typing import Iterable, Iterator

import numpy as np
from PIL import Image

from mvcodec import truncation

# Microsoft Learn「Texture Budgets」(https://learn.microsoft.com/en-us/minecraft/creator/documents/texturebudgets) の
# アドオンのテクスチャ予算。ページの MB は 1024*1024 バイト (MiB) に近いので、ここでは MB = MiB として扱う。
# メモリは「幅 × 高さ × 4 バイト」で数える (Learn の規則)。
MIB = 1024 * 1024
TIER_BUDGETS_MB = {1: 150, 2: 225, 3: 300, 4: 600, 5: 800}
# Learn の推奨: アドオンのテクスチャハンドル (テクスチャの枚数) は 800 未満。上限は 4,000
RECOMMENDED_HANDLES = 800
MAX_HANDLES = 4000
# Tier 2 は多くのスマートフォン・PS4・Xbox One の水準
PHONE_TIER = 2
TOP_TIER = 5
# 1 枚の画像。ffmpeg を使わず Pillow で 1 コマとして読む (convert.py の IMAGE_EXTENSIONS と同じ)。ffmpeg が無いと
# 画像 1 枚でも止まっていた (v6.43.0 の総合テスト)
STILL_IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".ppm")


def is_still_image(path) -> bool:
    return Path(path).suffix.lower() in STILL_IMAGE_SUFFIXES


def _subprocess_kwargs() -> dict:
    """Windows の GUI (EXE) から呼ばれたときにコンソール窓が開かないようにする (convert.py と同じ)。"""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def is_downscale(width: int, height: int, source_size: tuple[int, int] | None, fit: str = "pad") -> bool:
    """元の動画 (source_size = (幅, 高さ)) を width × height に縮めるか。分からなければ False。"""
    if not source_size or source_size[0] <= 0 or source_size[1] <= 0:
        return False
    sx, sy = width / source_size[0], height / source_size[1]
    return (max(sx, sy) if fit == "cover" else min(sx, sy)) < 1


def build_video_filter(width: int, height: int, fps: float, fit: str = "pad",
                       source_size: tuple[int, int] | None = None) -> str:
    """アスペクト比を保って width × height にする ffmpeg フィルタ。pad は黒の余白、cover は中央で切り取る。
    source_size (元の動画の幅・高さ) が分かっていて縮めるときは、面積平均 (flags=area) で縮める
    (bicubic より PSNR +0.3〜0.4 dB。拡大は area だとぼやけるので、今までどおり ffmpeg の既定)。"""
    if fit not in ("pad", "cover"):
        raise ValueError(f"fit は pad か cover にしてください: {fit}")
    flags = ":flags=area" if is_downscale(width, height, source_size, fit) else ""
    # 画素の縦横比 (SAR) が 1:1 でない動画は、表示の大きさに直してから収める (convert.py と同じ。#166)
    filters = [f"fps={fps:g}", "scale=iw*sar:ih,setsar=1"]
    if fit == "cover":
        filters.append(f"scale={width}:{height}:force_original_aspect_ratio=increase{flags}")
        filters.append(f"crop={width}:{height}")
    else:
        filters.append(f"scale={width}:{height}:force_original_aspect_ratio=decrease{flags}")
        filters.append(f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black")
    return ",".join(filters)


def _trim_args(start: float | None, end: float | None) -> list[str]:
    """開始・終了 (秒) を ffmpeg の -ss / -t にする。-i の前に置く (入力側で切るのでコマがずれない)。"""
    if start is not None and start < 0:
        raise ValueError("start は 0 以上にしてください")
    if end is not None and end <= (start or 0):
        raise ValueError("end は start より後にしてください")
    args: list[str] = []
    if start:
        args += ["-ss", f"{start:g}"]
    if end is not None:
        args += ["-t", f"{end - (start or 0):g}"]
    return args


def parse_video_size(ffmpeg_stderr: str) -> tuple[int, int] | None:
    """ffmpeg -i の出力の最初の映像の行 (Stream #0:0: Video: h264 ..., 1920x1080 ...) から幅と高さ。"""
    import re
    for line in ffmpeg_stderr.splitlines():
        if "Video:" in line:
            match = re.search(r"\b(\d{2,5})x(\d{2,5})\b", line)
            if match:
                width, height = int(match.group(1)), int(match.group(2))
                # 画素の縦横比 (SAR) があれば、表示の幅にする (build_video_filter が SAR を直してから縮めるので)
                sar = re.search(r"\[SAR (\d+):(\d+)", line)
                if sar and int(sar.group(1)) > 0 and int(sar.group(2)) > 0:
                    width = max(1, round(width * int(sar.group(1)) / int(sar.group(2))))
                return width, height
    return None


def probe_size(path, ffmpeg: str = "ffmpeg") -> tuple[int, int] | None:
    """動画の幅と高さ。読めなければ None。"""
    if is_still_image(path):
        try:
            with Image.open(path) as image:
                return image.size
        except OSError:
            return None
    try:
        result = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=60, **_subprocess_kwargs())
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_video_size(result.stderr)


def probe_duration(path, ffmpeg: str = "ffmpeg") -> float | None:
    """動画の長さ (秒)。ffmpeg -i の Duration の行から読む (ffprobe が無い環境でも動くように)。読めなければ None。"""
    return truncation.probe_duration(path, ffmpeg)


def read_frames(path, width: int, height: int, fps: float, start: float | None = None, end: float | None = None,
                fit: str = "pad", ffmpeg: str = "ffmpeg", warn=None) -> Iterator[np.ndarray]:
    """動画を width × height・fps に直して、H×W×3 (uint8) のコマを 1 枚ずつ返す。start / end は秒。
    warn (1 行の文を受け取る関数) があれば、映像が短い・壊れた所があるなどの注意を渡す (mvcodec/truncation.py)。
    1 枚の画像は Pillow で読んで 1 コマにする (ブロックモードと同じ。ffmpeg の fps のフィルターは 1 枚の画像を落とす)。"""
    if is_still_image(path):
        from convert import still_image_frame_generator

        yield from still_image_frame_generator(path, width, height, fit)
        return
    cmd = [ffmpeg, "-v", "error", *_trim_args(start, end), "-i", str(path), "-an",
           "-vf", build_video_filter(width, height, fps, fit, probe_size(path, ffmpeg)),
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_subprocess_kwargs())
    # stderr は別のスレッドで読み続ける。最後にまとめて読んでいたので、エラーを多く書く壊れた動画でパイプが詰まり、
    # ffmpeg とこちらが待ち合って止まっていた (#160)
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
        # 末尾の欠けた動画は ffmpeg が 0 で終わるので、読めた長さとエラーの文で見つける (mvcodec/truncation.py)
        truncation.check_complete(path, frames, fps,
                                  truncation.expected_seconds(probe_duration(path, ffmpeg), start=start, end=end),
                                  collector.for_check, warn=warn)


# 1 枚のマスの数の上限。方式 a はマスの数だけボーンと part_visibility の式を持ち、その負荷は文書に無い (実機で未確認)
# ので、小さなコマでも増えすぎないようにする (64x36 を 2048 のシートに詰めると 1705 マスになっていた)
MAX_CELLS = 128


def grid_size(width: int, height: int, max_sheet: int, gutter: int, max_cells: int = MAX_CELLS) -> tuple[int, int]:
    """シート 1 枚 (max_sheet 四方以内、max_cells マス以内) に入るマスの列数・行数。マスの間だけに gutter を入れる。"""
    cols = (max_sheet + gutter) // (width + gutter)
    rows = (max_sheet + gutter) // (height + gutter)
    cols = min(cols, max_cells)
    rows = min(rows, max(1, max_cells // max(cols, 1)))
    if cols < 1 or rows < 1:
        raise ValueError(
            f"1 コマ ({width}x{height}) が max_sheet ({max_sheet}x{max_sheet}) のシートに入りません。"
            "コマの大きさを小さくするか --max-sheet を大きくしてください")
    return cols, rows


def _put_cell(sheet: np.ndarray, frame: np.ndarray, index: int, cols: int, width: int, height: int, gutter: int) -> None:
    """マス index にコマを置く。右と下の gutter は、そのコマの端の画素を繰り返して埋める
    (拡大縮小・補間のときに隣のコマの色が混ざらないように。黒で空けておくと縁に黒い線が出る)。"""
    x = (index % cols) * (width + gutter)
    y = (index // cols) * (height + gutter)
    sheet_h, sheet_w = sheet.shape[:2]
    sheet[y:y + height, x:x + width] = frame
    if gutter:
        # 右端・下端のマスは gutter の分がシートの外になるので、はみ出さない範囲だけ書く
        gx = min(gutter, sheet_w - (x + width))
        gy = min(gutter, sheet_h - (y + height))
        if gx > 0:
            sheet[y:y + height, x + width:x + width + gx] = frame[:, -1:, :]
        if gy > 0:
            sheet[y + height:y + height + gy, x:x + width] = frame[-1:, :, :]
        if gx > 0 and gy > 0:
            sheet[y + height:y + height + gy, x + width:x + width + gx] = frame[-1, -1, :]


def pack_sheets(frames: Iterable[np.ndarray], width: int, height: int, max_sheet: int = 2048,
                gutter: int = 1, max_cells: int = MAX_CELLS) -> tuple[list[Image.Image], dict]:
    """コマを左上から右へ、行ごとに下へ、シートが埋まったら次のシートへ並べる。

    マス i の左上は x = (i % cols) * (width + gutter)、y = (i // cols) * (height + gutter)。
    シートが 2 枚以上になるときは全シート max_sheet 以内でマスを最大に詰めた同じ大きさ (最後のシートも縮めない)。
    コマが 1 シートに収まるときだけ、無駄なメモリを使わないよう、コマの数に合わせてシートを小さくする。
    戻り値は (PIL の RGB 画像のリスト, layout)。layout は sheet_width / sheet_height / cols / rows / cells_per_sheet /
    sheets / frame_count (と width / height / gutter)。
    """
    if width < 1 or height < 1:
        raise ValueError("width と height は 1 以上にしてください")
    if gutter < 0:
        raise ValueError("gutter は 0 以上にしてください")
    max_cols, max_rows = grid_size(width, height, max_sheet, gutter, max_cells)
    full_cells = max_cols * max_rows

    iterator = iter(frames)
    first: list[np.ndarray] = []
    channels = None  # 3 (RGB) か 4 (RGBA。インポスターの透明な背景)。最初のコマに合わせ、全部のコマで同じにする
    for frame in iterator:
        frame = _check_frame(frame, width, height, channels)
        channels = frame.shape[2]
        first.append(frame)
        if len(first) == full_cells:
            break
    if not first:
        raise ValueError("コマが 1 枚もありません")

    sheets: list[Image.Image] = []
    count = len(first)
    if count < full_cells:
        # 読み終わった (full_cells に達していない) = 1 シートに収まる: コマの数に合わせた小さいシートにする (行はなるべく少なく、列は最大)
        cols = min(max_cols, count)
        rows = math.ceil(count / cols)
        sheet = _blank_sheet(cols, rows, width, height, gutter, channels)
        for index, frame in enumerate(first):
            _put_cell(sheet, frame, index, cols, width, height, gutter)
        sheets.append(Image.fromarray(sheet, _MODES[channels]))
        return sheets, _layout(sheet, cols, rows, count, 1, count, width, height, gutter)

    # 2 枚以上: 最大の格子のシートを同じ大きさで作る。ここまでで読んだ 1 枚ぶんの先頭 + 続き
    cols, rows = max_cols, max_rows
    pending = first  # 先頭の full_cells 枚 (続きは iterator にある)
    sheet = _blank_sheet(cols, rows, width, height, gutter, channels)
    in_sheet = 0
    count = 0

    def flush() -> None:
        nonlocal sheet, in_sheet
        sheets.append(Image.fromarray(sheet, _MODES[channels]))
        sheet = _blank_sheet(cols, rows, width, height, gutter, channels)
        in_sheet = 0

    def add(frame: np.ndarray) -> None:
        nonlocal in_sheet, count
        _put_cell(sheet, frame, in_sheet, cols, width, height, gutter)
        in_sheet += 1
        count += 1
        if in_sheet == full_cells:
            flush()

    for frame in pending:
        add(frame)
    for frame in iterator:
        add(_check_frame(frame, width, height, channels))
    if in_sheet:
        sheets.append(Image.fromarray(sheet, _MODES[channels]))
    return sheets, _layout(np.asarray(sheets[0]), cols, rows, full_cells, len(sheets), count, width, height, gutter)


def cells_in_order(sheets: list[Image.Image], layout: dict, slots: list[int]) -> Iterable[np.ndarray]:
    """並べたシートから、slots の順にマスの絵を取り出す (まとめたコマを元の順に並べ直すとき)。"""
    cols, per_sheet = layout["cols"], layout["cells_per_sheet"]
    width, height, gutter = layout["width"], layout["height"], layout["gutter"]
    for slot in slots:
        sheet, index = divmod(slot, per_sheet)
        x, y = (index % cols) * (width + gutter), (index // cols) * (height + gutter)
        yield np.asarray(sheets[sheet].crop((x, y, x + width, y + height)), dtype=np.uint8)


_MODES = {3: "RGB", 4: "RGBA"}


def _check_frame(frame: np.ndarray, width: int, height: int, channels: int | None = None) -> np.ndarray:
    """コマは (height, width, 3) か (height, width, 4) の uint8。channels を渡したら、その数にそろっていること。"""
    frame = np.asarray(frame)
    allowed = (channels,) if channels else (3, 4)
    if (frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[:2] != (height, width)
            or frame.shape[2] not in allowed):
        want = "x".join(str(n) for n in (height, width)) + "x" + "|".join(str(c) for c in allowed)
        raise ValueError(f"コマは {want} の uint8 にしてください: {frame.shape} {frame.dtype}")
    return frame


def _blank_sheet(cols: int, rows: int, width: int, height: int, gutter: int, channels: int = 3) -> np.ndarray:
    return np.zeros((rows * (height + gutter) - gutter, cols * (width + gutter) - gutter, channels), dtype=np.uint8)


def _layout(sheet: np.ndarray, cols: int, rows: int, cells: int, sheets: int, frame_count: int,
            width: int, height: int, gutter: int) -> dict:
    return {"sheet_width": int(sheet.shape[1]), "sheet_height": int(sheet.shape[0]), "cols": cols, "rows": rows,
            "cells_per_sheet": cols * rows, "sheets": sheets, "frame_count": frame_count,
            "width": width, "height": height, "gutter": gutter}


def memory_report(layout: dict | list[dict], allow_over_budget: bool = False) -> dict:
    """シートのテクスチャが使うメモリの見積もりと、アドオンの予算 (Tier 別) に対する警告。

    texels = 全シートの画素数、bytes = texels * 4 (Learn の規則)、handles = シートの枚数。
    Tier 2 の予算を超えると warning (多くのスマートフォン・PS4・Xbox One)、Tier 5 を超えると error
    (allow_over_budget なら warning にとどめる)、ハンドルが 800 を超えると warning (4,000 超は error)。
    layout は 1 つの動画の layout か、その list (アドオンに入れる全動画。予算はアドオン全体に対する値なので合計する)。
    """
    layouts = layout if isinstance(layout, list) else [layout]
    texels = sum(item["sheet_width"] * item["sheet_height"] * item["sheets"] for item in layouts)
    nbytes = texels * 4
    handles = sum(item["sheets"] for item in layouts)
    budgets = {f"tier{tier}": {"mib": mb, "bytes": mb * MIB, "over": nbytes > mb * MIB}
               for tier, mb in TIER_BUDGETS_MB.items()}
    warnings: list[str] = []
    errors: list[str] = []
    mib = nbytes / MIB
    if nbytes > TIER_BUDGETS_MB[TOP_TIER] * MIB:
        message = (f"テクスチャが {mib:.0f} MiB で、アドオンの最大の予算 Tier {TOP_TIER} "
                   f"({TIER_BUDGETS_MB[TOP_TIER]} MB) を超えます")
        (warnings if allow_over_budget else errors).append(message)
    elif nbytes > TIER_BUDGETS_MB[PHONE_TIER] * MIB:
        warnings.append(f"テクスチャが {mib:.0f} MiB で、Tier {PHONE_TIER} の予算 ({TIER_BUDGETS_MB[PHONE_TIER]} MB: "
                        "多くのスマートフォン・PS4・Xbox One) を超えます。これらの端末では読み込めない・落ちることがあります")
    if handles > MAX_HANDLES:
        (warnings if allow_over_budget else errors).append(
            f"テクスチャハンドルが {handles} 個で、上限の {MAX_HANDLES} を超えます")
    elif handles > RECOMMENDED_HANDLES:
        warnings.append(f"テクスチャハンドルが {handles} 個で、推奨の {RECOMMENDED_HANDLES} 未満を超えます")
    report = {"texels": texels, "bytes": nbytes, "mib": round(mib, 2), "handles": handles,
              "sheet_sizes": sorted({(item["sheet_width"], item["sheet_height"]) for item in layouts}),
              "budgets": budgets, "warnings": warnings, "errors": errors}
    report["table"] = format_memory_report(report)
    return report


def format_memory_report(report: dict) -> str:
    """memory_report の結果を表示用の複数行の文字列にする。"""
    sizes = ", ".join(f"{w}x{h}" for w, h in report["sheet_sizes"])
    lines = [
        f"テクスチャ: {report['handles']} 枚 ({sizes}) = "
        f"{report['texels']:,} 画素 = {report['bytes']:,} バイト ({report['bytes'] / MIB:.1f} MiB)",
        "予算 (Microsoft Learn Texture Budgets のアドオン):",
    ]
    for name, budget in report["budgets"].items():
        used = report["bytes"] / budget["bytes"] * 100
        lines.append(f"  {name.replace('tier', 'Tier ')}: {budget['mib']:>4} MB  {used:6.1f}%  {'超過' if budget['over'] else 'OK'}")
    lines.append(f"ハンドル: {report['handles']} (推奨 {RECOMMENDED_HANDLES} 未満、上限 {MAX_HANDLES})")
    for message in report["warnings"]:
        lines.append(f"警告: {message}")
    for message in report["errors"]:
        lines.append(f"エラー: {message}")
    return "\n".join(lines)


# 映像の終わりまでこの秒数より短い所から始まる音声のチャンクは入れない (鳴らしても聞こえない切れ端)
AUDIO_TAIL_SECONDS = 0.05


def extract_audio_chunks(path, out_dir, chunk_seconds: float = 4, start: float | None = None,
                         end: float | None = None, ffmpeg: str = "ffmpeg",
                         max_seconds: float | None = None, warn=None) -> list[tuple[int, str, bytes]]:
    """音声を chunk_seconds 秒ごとの .ogg (44.1kHz ステレオ) に切り出す。音声のない動画なら []。

    ffmpeg の設定は Windows アプリ (video_player_gui.py の _extract_audio) と同じ。
    戻り値は [(チャンクの番号, "ogg", bytes), ...] (番号順)。out_dir に chunk_<n>.ogg も残る。
    max_seconds があれば、音声をその秒数 (映像の長さ) で切る。音声のほうがわずかに長い動画で、ffmpeg の版によって
    最後にごく短いチャンクが 1 つ増えるのを防ぐ。1 枚の画像には音声が無いので、ffmpeg を起動しない。
    """
    if is_still_image(path):
        return []
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("chunk_*.ogg"):
        old.unlink()
    limit = ["-t", f"{max_seconds:g}"] if max_seconds else []
    cmd = [ffmpeg, "-y", "-v", "error", *_trim_args(start, end), "-i", str(path), *limit,
           "-f", "segment", "-segment_time", f"{chunk_seconds:g}",
           "-vn", "-acodec", "libvorbis", "-ar", "44100", "-ac", "2", "-q:a", "3",
           str(out_dir / "chunk_%d.ogg")]
    result = subprocess.run(cmd, capture_output=True, **_subprocess_kwargs())
    files = sorted(out_dir.glob("chunk_*.ogg"), key=lambda f: int(f.stem.split("_")[1]))
    if max_seconds:
        # 映像の終わりより後に始まるチャンクは捨てる。長さがチャンクのちょうど倍数 (8 秒を 4 秒ごとなど) だと、-t で切っても
        # 数 ms だけのチャンクが 1 つ増えることがある (ffmpeg 9.0.1 で確認)。数えると、終わり近くへのシークが
        # その「最後のチャンクの頭」= 最後のコマへ飛んでしまう
        late = [f for f in files if int(f.stem.split("_")[1]) * chunk_seconds >= max_seconds - AUDIO_TAIL_SECONDS]
        for f in late:
            f.unlink()
        files = [f for f in files if f not in late]
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace")
        # 音声のない動画は「出力に stream がない」で終わる。それは無音として扱う
        if not files and ("does not contain any stream" in message or "Stream map" in message):
            return []
        # チャンクが一部できていても、ffmpeg が失敗したなら音声は途中までしか無い (黙って受け取っていた。#178)
        raise RuntimeError(f"音声の切り出しに失敗しました (code {result.returncode}): {message.strip()[-2000:]}")
    if warn is not None and max_seconds and files:
        # 音声が映像より明らかに短ければ知らせる (音声だけ途中で切れた動画で、アドオンの音が途中で消えていた。#178)
        truncation.check_audio_length(truncation.audio_seconds(files, chunk_seconds, ffmpeg), max_seconds, warn)
    return [(int(f.stem.split("_")[1]), "ogg", f.read_bytes()) for f in files]
