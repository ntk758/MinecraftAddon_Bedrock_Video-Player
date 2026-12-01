"""プレビュー動画の書き出し (Windows 版): ゲームと同じ規則で復元したプレビュー (mvcodec.preview) を、宣伝に使える MP4 にする。

形は横 16:9 (1920×1080) と縦 9:16 (1080×1920、Shorts・TikTok)。ブロックの絵は、入る一番大きい整数倍で最近傍に拡大して
真ん中に置き、まわりを暗い色 (BACKGROUND) で埋める。枠より大きい絵 (MMD を描いた見せ場など) は、縦横比を保って縮める。
クレジット (任意の 1 行) は、縦なら下の余白、横なら右下に小さく。文字は Pillow で描く (ffmpeg の drawtext はフォントの都合で
使わない)。エンコーダーは GPU (h264_amf) を先に試し、使えなければ libx264 (mmd_video と同じ選び方)。
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from mvcodec.mmd_video import _encode_args, probe_media

ASPECTS = {"16:9": (1920, 1080), "9:16": (1080, 1920)}
BACKGROUND = (16, 18, 24)
ENCODERS = ("h264_amf", "libx264")
QUALITY = 18  # h264_amf の qp・libx264 の crf
CREDIT_COLOUR = (235, 238, 245)
CREDIT_SHADOW = (0, 0, 0)


class PreviewVideoError(RuntimeError):
    """書き出せなかった (ffmpeg が失敗した・できた動画がおかしい・コマが無い)。"""


def _canvas_size(aspect: str) -> tuple[int, int]:
    if aspect not in ASPECTS:
        raise ValueError(f"形は {', '.join(ASPECTS)} のどれか: {aspect}")
    return ASPECTS[aspect]


# クレジットの文字のフォント。日本語・中国語・韓国語も描けるものを先に探す (Pillow の既定のフォントには無く、四角になる)
CREDIT_FONTS = (
    "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/msgothic.ttc",
    "C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/msyh.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
)
CREDIT_MARGIN = 40
CREDIT_MIN_SIZE = 14


def credit_font_path() -> str | None:
    """日本語の入ったフォントの場所 (無ければ None。そのときは Pillow の既定のフォント)。"""
    return next((path for path in CREDIT_FONTS if Path(path).is_file()), None)


def _credit_font(size: int):
    from PIL import ImageFont

    path = credit_font_path()
    if path is not None:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


@lru_cache(maxsize=8)
def _credit_layer(aspect: str, credit: str):
    """クレジットの文字 (影つき) を描いた部分: (上, 左, RGB, 不透明度 0〜1)。枠の幅 (両端の余白の内側) に入るまで
    文字を小さくし、それでも入らなければ後ろを … で切る。"""
    from PIL import Image, ImageDraw

    width, height = _canvas_size(aspect)
    vertical = height > width
    room = width - 2 * CREDIT_MARGIN
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    pad = 4

    def measure(text, font):
        left, top, right, bottom = (int(v) for v in probe.textbbox((0, 0), text, font=font))
        return left, top, right - left + pad * 2 + 2, bottom - top + pad * 2 + 2

    size = 44 if vertical else 34
    font = _credit_font(size)
    while measure(credit, font)[2] > room and size > CREDIT_MIN_SIZE:
        size -= 2
        font = _credit_font(size)
    text = credit
    while measure(text, font)[2] > room and len(text) > 1:
        text = text[:-2] + "…"
    left, top, layer_w, layer_h = measure(text, font)
    layer = Image.new("RGBA", (layer_w, layer_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.text((pad - left + 2, pad - top + 2), text, font=font, fill=(*CREDIT_SHADOW, 200))
    draw.text((pad - left, pad - top), text, font=font, fill=(*CREDIT_COLOUR, 255))
    if vertical:
        # 縦: 下の余白の、下から 1/16 の高さの所に真ん中寄せ
        x = (width - layer.width) // 2
        y = height - height // 16 - layer.height
    else:
        x = width - CREDIT_MARGIN - layer.width
        y = height - CREDIT_MARGIN - layer.height
    x, y = max(0, x), max(0, y)
    array = np.asarray(layer, dtype=np.float32)[:height - y, :width - x]
    return y, x, array[..., :3], array[..., 3:] / 255.0


def place_frame(rgb: np.ndarray, aspect: str, credit: str | None) -> np.ndarray:
    """1 コマ (高さ, 幅, 3 の uint8) を、その形の枠 (1920×1080 か 1080×1920) に置いた RGB を返す。"""
    width, height = _canvas_size(aspect)
    h, w = rgb.shape[:2]
    canvas = np.empty((height, width, 3), np.uint8)
    canvas[:] = BACKGROUND
    scale = min(width // w, height // h)
    if scale >= 1:
        picture = np.repeat(np.repeat(rgb, scale, axis=0), scale, axis=1) if scale > 1 else rgb
    else:
        from PIL import Image

        factor = min(width / w, height / h)
        size = (max(1, min(width, round(w * factor))), max(1, min(height, round(h * factor))))
        picture = np.asarray(Image.fromarray(rgb).resize(size, Image.Resampling.LANCZOS))
    ph, pw = picture.shape[:2]
    top, left = (height - ph) // 2, (width - pw) // 2
    canvas[top:top + ph, left:left + pw] = picture
    if credit:
        y, x, colour, alpha = _credit_layer(aspect, credit)
        region = canvas[y:y + colour.shape[0], x:x + colour.shape[1]]
        colour, alpha = colour[:region.shape[0], :region.shape[1]], alpha[:region.shape[0], :region.shape[1]]
        region[:] = np.clip(region * (1 - alpha) + colour * alpha + 0.5, 0, 255).astype(np.uint8)
    return canvas


def _finish(temp: Path, output: Path, width: int, height: int, ffprobe: str, ffmpeg: str, frames: int | None) -> Path:
    """できた動画を確かめてから名前を付ける。おかしければ捨てる。"""
    try:
        info = probe_media(temp, ffprobe, ffmpeg)
    except Exception as error:  # noqa: BLE001 (読めない動画は捨てて、理由を伝える)
        temp.unlink(missing_ok=True)
        raise PreviewVideoError(f"できた動画を読めませんでした: {error}") from error
    problems = []
    if (info.get("width"), info.get("height")) != (width, height):
        problems.append(f"大きさが {info.get('width')}x{info.get('height')} (期待 {width}x{height})")
    if frames is not None and abs(info.get("frames", 0) - frames) > 1:
        problems.append(f"コマが {info.get('frames')} (期待 {frames})")
    if problems:
        temp.unlink(missing_ok=True)
        raise PreviewVideoError("できた動画がおかしいので捨てました: " + "、".join(problems))
    os.replace(temp, output)
    return output


def _temp_of(output: Path) -> Path:
    return output.with_name(output.stem + ".part" + output.suffix)


def write_preview_video(preview, output, aspect: str = "16:9", credit: str | None = None, audio=None,
                        ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> Path:
    """プレビュー (frames・fps) を MP4 にする。audio (元の動画など、音のあるファイル) があれば、その音を映像の長さだけ入れる。"""
    output = Path(output)
    width, height = _canvas_size(aspect)
    if not preview.frames:
        raise PreviewVideoError("プレビューにコマがありません")
    seconds = len(preview.frames) / preview.fps
    temp = _temp_of(output)
    errors = []
    for encoder in ENCODERS:
        cmd = [ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
               "-framerate", f"{preview.fps:g}", "-i", "-"]
        if audio:
            # 音の無いファイルでも失敗しないよう、音声は「あれば」使う (0:v と 1:a?)
            cmd += ["-i", str(audio), "-map", "0:v:0", "-map", "1:a:0?", "-c:a", "aac", "-b:a", "192k", "-ar", "44100"]
        cmd += [*_encode_args(encoder, QUALITY), "-pix_fmt", "yuv420p", "-t", f"{seconds:.6f}", "-movflags", "+faststart",
                str(temp)]
        try:
            process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as error:
            raise PreviewVideoError(f"FFmpeg を起動できませんでした ({ffmpeg}): {error}") from error
        try:
            for frame in preview.frames:
                process.stdin.write(place_frame(frame, aspect, credit).tobytes())
        except (BrokenPipeError, OSError):
            pass  # エンコーダーが途中で止まった (次を試す。理由は stderr に出る)
        finally:
            try:
                process.stdin.close()
            except OSError:
                pass
        stderr = process.stderr.read().decode("utf-8", "replace")
        if process.wait() == 0:
            return _finish(temp, output, width, height, ffprobe, ffmpeg, len(preview.frames))
        errors.append(f"{encoder}: {stderr.strip()[-400:]}")
        temp.unlink(missing_ok=True)
    raise PreviewVideoError("FFmpeg で動画にできませんでした: " + " / ".join(errors))


def reframe_video(source, output, aspect: str = "9:16", credit: str | None = None, ffmpeg: str = "ffmpeg",
                  ffprobe: str = "ffprobe", sound: bool = True) -> Path:
    """MP4 (MMD を描いた見せ場など) を、縦横比を保ってその形の枠に入れ直す。音は sound が真ならそのまま (あれば) 入れる。"""
    output = Path(output)
    width, height = _canvas_size(aspect)
    colour = "0x{:02x}{:02x}{:02x}".format(*BACKGROUND)
    fit = (f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,"
           f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={colour},setsar=1")
    temp = _temp_of(output)
    with tempfile.TemporaryDirectory() as work:
        inputs = ["-i", str(source)]
        if credit:
            from PIL import Image

            y, x, rgb, alpha = _credit_layer(aspect, credit)
            layer = np.zeros((height, width, 4), np.uint8)
            layer[y:y + rgb.shape[0], x:x + rgb.shape[1], :3] = rgb.astype(np.uint8)
            layer[y:y + rgb.shape[0], x:x + rgb.shape[1], 3] = (alpha[..., 0] * 255).astype(np.uint8)
            credit_png = Path(work) / "credit.png"
            Image.fromarray(layer, "RGBA").save(credit_png)
            inputs += ["-i", str(credit_png)]
            graph = f"{fit}[fit];[fit][1:v]overlay=0:0:format=auto[v]"
        else:
            graph = f"{fit}[v]"
        errors = []
        for encoder in ENCODERS:
            audio = ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "192k"] if sound else ["-an"]
            cmd = [ffmpeg, "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", "[v]", *audio,
                   *_encode_args(encoder, QUALITY), "-pix_fmt", "yuv420p",
                   "-movflags", "+faststart", str(temp)]
            try:
                result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            except OSError as error:
                raise PreviewVideoError(f"FFmpeg を起動できませんでした ({ffmpeg}): {error}") from error
            if result.returncode == 0:
                return _finish(temp, output, width, height, ffprobe, ffmpeg, None)
            errors.append(f"{encoder}: {result.stderr.strip()[-400:]}")
            temp.unlink(missing_ok=True)
    raise PreviewVideoError("FFmpeg で動画にできませんでした: " + " / ".join(errors))
