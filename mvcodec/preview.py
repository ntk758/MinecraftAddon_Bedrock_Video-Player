"""変換したデータ (FRAME_DATA) から、ゲーム内でどう見えるかのプレビューの絵を作る。

復元はゲームと同じ規則の参照デコーダ (mvcodec.decode.iter_decoded_frames) で行う。平面はブロックの色をそのまま
1 ブロック = 1 画素で、立体 (レリーフ・押し出し・ふくらみ・.vox・だまし絵の人物) は南東の斜め上から見た等角投影
(mvcodec.volume.iso_view) で描く。ブラウザ版の「できあがりのプレビュー」と、Windows 版のプレビューの GIF が使う。

render_preview は全部のフレームの絵を先に作ってメモリに置くので、長い動画ではフレームを間引く (step) と合計の大きさ
(max_bytes) で上限を決める (Windows 版の GIF)。ブラウザ版は絵を先に作らず、再生しながら 1 コマずつゲームと同じ
codec.js で復元して描く (web/block_preview.js)。そのための色の表などは preview_spec が作る。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

from mvcodec.decode import iter_decoded_frames, parse_index
from mvcodec.decode import gop_palettes
from mvcodec.volume import AIR_LEVEL, _iso_sprite, iso_view

# プレビューの絵の合計の上限 (バイト)。全部のフレームの絵をメモリに置くので控えめにする
DEFAULT_MAX_BYTES = 64 * 1024 * 1024
# 立体の等角投影は 1 枚に時間がかかるので、枚数の上限を別に決める
DEFAULT_MAX_VOLUME_FRAMES = 240
# 等角投影の絵の長い辺の目安 (画素)
VOLUME_TARGET_SIDE = 480


@dataclass
class Preview:
    width: int
    height: int
    fps: float  # プレビューの 1 秒あたりの枚数 (元の fps ÷ step)
    step: int  # 何フレームごとに描いたか
    total_frames: int  # 元のフレーム数
    volume: bool
    frames: list = field(default_factory=list)  # (高さ, 幅, 3) の uint8

    def packed(self) -> bytes:
        """全フレームを続けた RGB のバイト列 (ブラウザへ 1 回で渡す)。"""
        return b"".join(np.ascontiguousarray(f).tobytes() for f in self.frames)


def is_volume(data) -> bool:
    return data.get("layout") in ("volume", "heightfield")


def volume_unit(data) -> int:
    """等角投影の 1 ブロックの画素数。立体が大きいほど小さくして、絵の長い辺を VOLUME_TARGET_SIDE 前後にする。"""
    span = data["width"] + data.get("depth", 1) + data["height"]
    return max(1, min(6, VOLUME_TARGET_SIDE // max(1, span)))


def frame_count(data) -> int:
    """フレーム数 (変換の出力の frame_count。無ければ索引の数)。"""
    if data.get("frame_count"):
        return int(data["frame_count"])
    return len(parse_index(data))


def choose_step(total: int, frame_bytes: int, volume: bool,
                max_bytes: int = DEFAULT_MAX_BYTES, max_volume_frames: int = DEFAULT_MAX_VOLUME_FRAMES) -> int:
    """合計が max_bytes (立体は枚数も max_volume_frames) に収まる、一番小さい間引きの幅。"""
    if total <= 0:
        return 1
    limit = max(1, max_bytes // max(1, frame_bytes))
    if volume:
        limit = min(limit, max_volume_frames)
    return max(1, math.ceil(total / limit))


def render_preview(data, max_bytes: int = DEFAULT_MAX_BYTES, max_volume_frames: int = DEFAULT_MAX_VOLUME_FRAMES,
                   progress=None) -> Preview:
    """data (load_frame_data の結果) のプレビュー。progress(done, total) を数十フレームごとに呼ぶ。"""
    volume = is_volume(data)
    fps = float(data.get("fps") or 10)
    unit = volume_unit(data) if volume else 1
    frames = []
    total = None
    step = None
    sides = iter_decoded_frames(data, face="side") if volume else None
    count = 0
    for i, (index, rgb) in enumerate(iter_decoded_frames(data)):
        side_rgb = next(sides)[1] if volume else None
        count = i + 1
        if step is None:
            # 1 枚目の大きさから間引きの幅を決める (フレーム数は索引から分かる)
            first = iso_view(index, rgb=rgb, unit=unit, side_rgb=side_rgb) if volume else rgb
            total = frame_count(data) or 1
            step = choose_step(total, first.nbytes, volume, max_bytes, max_volume_frames)
            frames.append(first)
            continue
        if i % step == 0:
            frames.append(iso_view(index, rgb=rgb, unit=unit, side_rgb=side_rgb) if volume else rgb.copy())
        if progress is not None and i % 20 == 0:
            progress(i, total)
    if not frames:
        raise ValueError("プレビューにするフレームがありません")
    height, width = frames[0].shape[:2]
    return Preview(width=width, height=height, fps=fps / (step or 1), step=step or 1,
                   total_frames=count, volume=volume, frames=frames)


PALETTE_ROWS = 128  # パレット番号は 7 ビット (立体の空気 127 を含む)


def _palette_bytes(tables) -> bytes:
    """GOP ごとの RGB の表を、どれも 128 色に広げて (足りない分は黒) 続けたバイト列。"""
    out = []
    for table in tables:
        padded = np.zeros((PALETTE_ROWS, 3), np.uint8)
        table = np.asarray(table, dtype=np.uint8)[:PALETTE_ROWS]
        padded[:len(table)] = table
        out.append(padded.tobytes())
    return b"".join(out)


def preview_spec(data) -> dict:
    """ブラウザ版のプレビュー (web/block_preview.js) が、再生しながら 1 コマずつ描くのに要るもの。

    盤面の復元はブラウザでゲームと同じ codec.js が行う。ここではブロックの色 (GOP ごとの上面・側面の表) と、
    立体の等角投影の立方体の形 (iso_view と同じ) を渡す。描く規則は render_preview とそろえてある。
    """
    volume = is_volume(data)
    spec = {"volume": volume, "fps": float(data.get("fps") or 10), "frame_count": frame_count(data),
            "top": _palette_bytes(gop_palettes(data, "up"))}
    if volume:
        unit = volume_unit(data)
        sx, sy, faces, (hw, hh, vh) = _iso_sprite(unit)
        spec.update({"side": _palette_bytes(gop_palettes(data, "side")), "air": AIR_LEVEL,
                     "sprite_x": [int(v) for v in sx], "sprite_y": [int(v) for v in sy],
                     "sprite_face": [int(v) for v in faces], "hw": hw, "hh": hh, "vh": vh})
    return spec


def save_gif(preview: Preview, path, scale: int | None = None, max_side: int = 480) -> None:
    """プレビューを GIF に保存する (Windows 版)。平面は max_side に収まるよう整数倍に拡大する。"""
    from PIL import Image

    if scale is None:
        scale = 1 if preview.volume else max(1, max_side // max(preview.width, preview.height))
    images = []
    for frame in preview.frames:
        image = Image.fromarray(frame)
        if scale > 1:
            image = image.resize((preview.width * scale, preview.height * scale), Image.Resampling.NEAREST)
        images.append(image)
    duration = max(20, round(1000 / preview.fps))
    images[0].save(path, save_all=True, append_images=images[1:], duration=duration, loop=0, optimize=False)


# Windows 版のプレビューの GIF は大きくなりすぎないよう、上限を小さくする
GIF_MAX_BYTES = 16 * 1024 * 1024
GIF_MAX_VOLUME_FRAMES = 120


def preview_gif_paths(output, video_ids):
    """アドオン output の隣に置くプレビューの GIF の場所 (動画が 1 本なら <名前>_preview.gif)。"""
    from pathlib import Path

    output = Path(output)
    if len(video_ids) == 1:
        return {video_ids[0]: output.with_name(f"{output.stem}_preview.gif")}
    return {vid: output.with_name(f"{output.stem}_preview_{vid}.gif") for vid in video_ids}


def _text_frame_count(text) -> int:
    """frames_*.js の文字列のコマ数 (全体を JSON として読まずに、"frame_count" だけを探す。分からなければ 0)。"""
    match = re.search(r'"frame_count":\s*(\d+)', text)
    return int(match.group(1)) if match else 0


def write_preview_gifs(output, videos, log=None, progress=None):
    """組み立てたアドオンの各動画 (pack_builder の videos、一覧に出さない背景の映像は除く) のプレビューの GIF を書く。

    作れなかった動画は飛ばす (アドオンはできているので、作る処理は止めない)。書いた GIF の場所の一覧を返す。
    progress は (済んだコマ, 全部の動画のコマ) で呼ぶ。
    """
    import json

    shown = [v for v in videos if not v.get("hidden")]
    paths = preview_gif_paths(output, [v["id"] for v in shown])
    written = []
    counts = [_text_frame_count(v["frames_js"]) for v in shown] if progress is not None else []
    for number, video in enumerate(shown):
        text = video["frames_js"]
        before = sum(counts[:number])
        report = None if progress is None else (lambda done, _total, before=before: progress(before + done, sum(counts)))
        try:
            data = json.loads(text[text.index("{"):text.rindex("}") + 1])
            preview = render_preview(data, max_bytes=GIF_MAX_BYTES, max_volume_frames=GIF_MAX_VOLUME_FRAMES, progress=report)
            save_gif(preview, paths[video["id"]])
            written.append(paths[video["id"]])
        except Exception as error:  # noqa: BLE001 (プレビューが作れなくてもアドオンは使える)
            if log is not None:
                log(video["id"], error)
        if progress is not None:
            progress(before + counts[number], sum(counts))
    return written
