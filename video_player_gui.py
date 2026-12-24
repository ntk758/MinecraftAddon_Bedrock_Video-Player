"""動画から Minecraft Bedrock 用の .mcaddon を作成する GUI。複数動画搭載・音声同期・多言語対応。"""

from __future__ import annotations

import collections
import contextlib
import json
import multiprocessing
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import build_progress
import conversion_profiles
import gui_progress
import mcworld
from gui_i18n import (
    LOCALES, Translator, available_languages, fit_comboboxes, initial_language, load_settings, save_settings,
)
from subtitles import read_subtitles_for, subtitle_for
from pack_builder import (  # noqa: F401 (stable_pack_uuid などは以前からこのモジュールにあった名前)
    AUDIO_CHUNK_SECONDS,
    BUILD_STAMP_EPOCH,
    FLAT_PAIR_SUFFIX,
    MANIFEST_VERSION_MAX,
    PAIR_TITLE_2D,
    PAIR_TITLE_3D,
    build_addon,
    build_manifest_version,
    flat_pair_dither,
    frame_data_dims,
    shares_default_prefix,
    stable_pack_uuid,
    vox_thumbnail_png,
)
from mvcodec import truncation
from mvcodec.fileio import work_dir
from gui_mmd import normalize_show
from mvcodec.limits import MAX_ID_LENGTH, MAX_NAMESPACE_LENGTH, shorten_id
from mvcodec.stage import stage_geometry
from pack_metadata import PACK_VERSION, RELEASE_NOTES, release_text  # noqa: F401 (PACK_VERSION はテストが使う)


APP_DIR = Path(__file__).resolve().parent
MANIFEST = APP_DIR / "manifest.json"
MAIN_SCRIPT = APP_DIR / "main.js"
CODEC_SCRIPT = APP_DIR / "codec.js"
CONVERTER = APP_DIR / "convert.py"
# EXE 版で自分自身を変換器として起動するための引数
RUN_CONVERTER_FLAG = "--run-converter"
# EXE で人物の切り抜きだけを行う (mvcodec/person.py のコマンドライン。scripts/make_person_videos.py と同じ)
RUN_PERSON_FLAG = "--run-person-split"
# EXE に、アドオンを組み立てるときに読むファイルがそろっているかを確かめる (リリースのワークフローが EXE を作った後に実行する)
SELF_CHECK_FLAG = "--self-check"


class BuildCancelled(Exception):
    """作っている途中で、中止のボタンかウィンドウを閉じて止めた。"""


RENDERED_SUFFIX = "_video"


def rendered_video_id(video_id: str) -> str:
    """MMD を動画に描いたものの動画 ID (<ID>_video)。同じモデルの水槽の人物 (<ID>) と並べられ、MAX_ID_LENGTH に収まる。"""
    return f"{video_id[:MAX_ID_LENGTH - len(RENDERED_SUFFIX)]}{RENDERED_SUFFIX}"


def _hex_colour(text: str | None, default=(32, 36, 48)) -> tuple:
    text = (text or "").lstrip("#")
    try:
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4)) if len(text) == 6 else default
    except ValueError:
        return default


def planned_video_ids(entries: list[dict], mode: str, anamorphic: bool, stage_background: str | None,
                      pair_flat: bool) -> list[str]:
    """アドオンに入る動画 ID (_build_pack が足す、立体と平面のセットの <ID>_flat と、だまし絵の背景の <ID>_bg も)。

    作り終えてから重なりに気づくと、変換の時間がすべて無駄になる (#185) ので、作り始める前に確かめる。"""
    ids = []
    for entry in entries:
        video_id = str(entry["video_id"])
        ids.append(video_id)
        suffix = Path(entry["file_path"]).suffix.lower()
        is_vox = suffix in (VOX_SUFFIX, PMX_SUFFIX)
        three_d = is_vox or mode != "screen"
        background = entry.get("stage_background", stage_background) or (mode in PERSON_MODES and not is_vox)
        if suffix == PMX_SUFFIX and normalize_show(entry.get("glass"))["rendered"]:
            ids.append(rendered_video_id(video_id))  # MMD を描いた見せ場 (画像モード)
        if pair_flat and mode != "screen" and not is_vox:
            ids.append(f"{video_id}{FLAT_PAIR_SUFFIX}")
        if entry.get("anamorphic", anamorphic) and three_d and background:
            ids.append(f"{video_id}_bg")
    return ids


def id_problems(ids: list[str]) -> list[tuple[str, str]]:
    """[(翻訳のキー, 当てはまる ID の並び)]。重なる ID と、長すぎる ID。"""
    problems = []
    duplicates = sorted({video_id for video_id in ids if ids.count(video_id) > 1})
    if duplicates:
        problems.append(("error.id_conflict", ", ".join(duplicates)))
    too_long = sorted({video_id for video_id in ids if len(video_id) > MAX_ID_LENGTH})
    if too_long:
        problems.append(("error.id_too_long", ", ".join(too_long)))
    return problems


def kill_process_tree(process: subprocess.Popen) -> None:
    """子プロセスを、その子 (変換器が起動した ffmpeg など) ごと止める。"""
    if process.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, timeout=15,
                           check=False, **subprocess_kwargs())
        if process.poll() is None:
            process.kill()
    except (OSError, subprocess.SubprocessError):
        pass


def makes_block_video(entry: dict) -> bool:
    """ブロックモードの動画になるか。MMD の行は「ブロックの立体」を選んだときだけ (人物・描いた見せ場は画像モード)。"""
    glass = entry.get("glass")
    if Path(entry["file_path"]).suffix.lower() == PMX_SUFFIX and glass:
        return bool(normalize_show(glass)["block"])
    return True


def _in_image_pack(entry: dict, image_mode: bool) -> bool:
    """画像モードのアドオンに入るか (描いた見せ場・水槽を選んだ MMD・「画像モードも作る」のときの普通の動画)。"""
    suffix = Path(entry["file_path"]).suffix.lower()
    if entry.get("rendered"):
        return True
    if suffix == PMX_SUFFIX:
        return bool(entry.get("glass")) and normalize_show(entry["glass"])["figure"]
    return image_mode and suffix != VOX_SUFFIX


def _cancelled(app) -> bool:
    event = getattr(app, "cancel_event", None)
    return event is not None and event.is_set()


def _check_cancel(app) -> None:
    """中止されていれば BuildCancelled (テストの代わりのオブジェクトには cancel_event が無いので、そのときは何もしない)。"""
    if _cancelled(app):
        raise BuildCancelled()


def _track(app, process) -> None:
    """中止のときに止める子プロセスとして覚える。"""
    lock = getattr(app, "process_lock", None)
    if lock is None:
        return
    with lock:
        app.active_processes.add(process)
    if _cancelled(app):
        kill_process_tree(process)


def _untrack(app, process) -> None:
    lock = getattr(app, "process_lock", None)
    if lock is None:
        return
    with lock:
        app.active_processes.discard(process)


def subprocess_kwargs() -> dict:
    """EXE (windowed) から ffmpeg 等を起動する時にコンソール窓を出さない。"""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def person_command() -> list[str]:
    """人物の切り抜き (mvcodec/person.py のコマンドライン) を起動するコマンドの先頭部分。"""
    if getattr(sys, "frozen", False):
        return [sys.executable, RUN_PERSON_FLAG]
    return [sys.executable, str(APP_DIR / "scripts" / "make_person_videos.py")]


# 人物の切り抜きのログ (子プロセスの出力すべてと統計の JSON) を残す数。新しい順にこれだけ残し、古いものは消す
PERSON_LOG_KEEP = 10
# 人物の切り抜きのまとめに注意を足す条件: 人物が空のフレームがこの割合を超える・予備のモデルがこの割合を超える
PERSON_WARN_EMPTY = 0.10
PERSON_WARN_FALLBACK = 0.50


def logs_dir() -> Path:
    """ログを置くフォルダ。Windows は %LOCALAPPDATA%/BlockVideoPlayer/logs、ほかは ~/.local/state/BlockVideoPlayer/logs。
    環境変数 BVP_LOG_DIR で変えられる。"""
    if os.environ.get("BVP_LOG_DIR"):
        return Path(os.environ["BVP_LOG_DIR"])
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        base = Path(os.environ["LOCALAPPDATA"])
    else:
        base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "BlockVideoPlayer" / "logs"


def new_person_log(keep: int = PERSON_LOG_KEEP) -> Path | None:
    """人物の切り抜きの新しいログのファイル (person-YYYYMMDD-HHMMSS.log) を作り、古いログを消して今回を含め新しい keep 個だけ
    残す (子プロセスが書く統計の person-stats-*.json も、今回の 1 つを足して keep 個になるよう消す)。フォルダやファイルを
    作れなければ None (ログなしで続ける)。"""
    folder = logs_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = folder / f"person-{stamp}.log"
        number = 1
        while path.exists():   # 同じ秒に 2 つ作ったとき
            number += 1
            path = folder / f"person-{stamp}-{number}.log"
        path.touch()
    except OSError:
        return None

    def age(file: Path) -> tuple[float, str]:
        try:
            return file.stat().st_mtime, file.name
        except OSError:
            return 0.0, file.name

    # 今作ったログ (と、これから子プロセスが書く統計) を入れて keep 個になるよう、前のものを keep - 1 個残す
    for pattern in ("person-*.log", "person-stats-*.json"):
        others = [file for file in folder.glob(pattern) if file != path]
        for stale in sorted(others, key=age, reverse=True)[keep - 1:]:
            try:
                stale.unlink()
            except OSError:
                pass
    return path


@contextlib.contextmanager
def open_log(path: Path | None):
    """ログのファイルに 1 行ずつ追記する関数 write(text) を渡す。1 行ごとに書き出す (途中で落ちても残る)。path が None や、
    書けないときは何もしない。"""
    handle = None
    if path is not None:
        try:
            handle = open(path, "a", encoding="utf-8", errors="replace", buffering=1)
        except OSError:
            handle = None

    def write(text: str) -> None:
        if handle is not None:
            try:
                handle.write(text + "\n")
            except OSError:
                pass

    try:
        yield write
    finally:
        if handle is not None:
            handle.close()


def person_summary_lines(tr, stats: dict, log: Path | None) -> list[str]:
    """人物の切り抜きの統計 (mvcodec/person.py が出す「stats <JSON>」) から、処理ログに出すまとめを作る: まとめ 1 行、ログの場所
    1 行 (ログは動画の場所を含み、ユーザー名が入ることがあるので、共有するときの注意を添える)、そして次のどれかに
    当てはまるときだけ注意 1 行: 人物が空のフレームが 10% を超える・予備のモデルが 50% を超える・目立つ物の切り抜き (BiRefNet) を外した。
    予備の結果を検査で退けて空にしたフレームがあれば、まとめの 1 行の終わりにその数を足す。"""
    frames = int(stats.get("frames") or 0)
    sources = stats.get("sources") or {}
    fallback = int(sources.get("matched", 0)) + int(sources.get("fallback", 0))
    empty = int(stats.get("empty_frames") or 0)
    models = stats.get("models") or {}
    providers = (models.get("anime") or models.get("photo") or {}).get("providers") or []
    lines = [tr("build.person_summary", frames=frames, seconds=f"{float(stats.get('wall_s') or 0):.0f}",
                profile=tr(f"profile.{stats.get('profile', 'photo')}"), backend=providers[0] if providers else "?",
                primary=int(sources.get("anime", sources.get("photo", 0))), filled=int(sources.get("filled", 0)),
                fallback=fallback, empty=empty)]
    rejected = int(sources.get("rejected", 0))
    if rejected:
        lines[0] += tr("build.person_rejected", rejected=rejected)
    if log is not None:
        lines.append(tr("build.person_log", path=log))
    warnings = []
    if frames and empty / frames > PERSON_WARN_EMPTY:
        warnings.append(tr("build.person_warn_empty", percent=round(100 * empty / frames)))
    if frames and fallback / frames > PERSON_WARN_FALLBACK:
        warnings.append(tr("build.person_warn_fallback", percent=round(100 * fallback / frames)))
    dropped = stats.get("salient_dropped")
    if dropped:
        reason = dropped.get("reason")
        warnings.append(tr(f"build.person_warn_dropped_{reason if reason in ('oom', 'error') else 'slow'}",
                           frame=dropped.get("frame", "?")))
    if warnings:
        lines.append(tr("build.person_warn", reasons=" / ".join(warnings)))
    return lines


def converter_command() -> list[str]:
    """convert.py を起動するコマンドの先頭部分。EXE 版では自分自身を変換モードで起動する。"""
    if getattr(sys, "frozen", False):
        return [sys.executable, RUN_CONVERTER_FLAG]
    return [sys.executable, str(CONVERTER)]


def default_output_path() -> Path:
    """作るアドオンの既定の保存先。EXE 版は EXE と同じフォルダ (以前は中身の _internal フォルダになっていて見つけにくかった)。"""
    folder = Path(sys.executable).parent if getattr(sys, "frozen", False) else APP_DIR
    return folder / "VideoPlayer.mcaddon"


# 「URL から追加」で取得したファイルを置く一時フォルダ (%TEMP% の下)
URL_DOWNLOAD_DIR = "bvp_url_import"


def get_ffmpeg_path() -> str | None:
    # 1. PyInstaller 内部展開ディレクトリ
    if hasattr(sys, "_MEIPASS"):
        meipass_ffmpeg = Path(getattr(sys, "_MEIPASS")) / "ffmpeg.exe"
        if meipass_ffmpeg.is_file():
            return str(meipass_ffmpeg)
    
    # 2. アプリ実行ファイルと同階層
    app_dir = Path(sys.executable).parent if getattr(sys, 'frozen', False) else APP_DIR
    for name in ("ffmpeg.exe", "ffmpeg"):
        local_ffmpeg = app_dir / name
        if local_ffmpeg.is_file():
            return str(local_ffmpeg)

    # 3. カレントディレクトリ
    for name in ("ffmpeg.exe", "ffmpeg"):
        cwd_ffmpeg = Path.cwd() / name
        if cwd_ffmpeg.is_file():
            return str(cwd_ffmpeg)

    # 4. システム PATH
    return shutil.which("ffmpeg")


_VIDEO_SIZE_PATTERN = re.compile(r"Stream #.*?Video:.*?[ ,](\d{2,5})x(\d{2,5})[ ,\[]")
# スマートフォンの縦動画などは、保存された大きさと別に回転の情報を持つ (ffmpeg は変換時に回転して読む)
_ROTATION_PATTERN = re.compile(r"rotation of (-?\d+(?:\.\d+)?) degrees|rotate\s*:\s*(-?\d+)")


def probe_downloaded_video(path: str | Path) -> tuple[int, int] | None:
    """URL から取り込んだファイルの幅と高さ。ffmpeg が選ぶ形式が動画の入れ物でなければ (HLS・concat など、
    中に書かれた URL やファイルを開く形式なら) None。"""
    import url_import

    ffmpeg = get_ffmpeg_path()
    if not ffmpeg or not url_import.ffmpeg_picks_video_format(Path(path), ffmpeg, **subprocess_kwargs()):
        return None
    return probe_video_size(path, ffmpeg)


def probe_video_size(path: str | Path, ffmpeg: str | None = None) -> tuple[int, int] | None:
    """動画の幅と高さ (画素) を ffmpeg の情報表示から読む。読めなければ None。

    ffprobe は EXE 版に同梱していないので、ffmpeg -i の標準エラー出力の映像ストリームの行を使う。
    90° / 270° の回転の情報があれば、変換時の向き (ffmpeg が自動で回転した後) の幅と高さを返す。
    """
    ffmpeg = ffmpeg or get_ffmpeg_path()
    if not ffmpeg:
        return None
    try:
        result = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=30, **subprocess_kwargs())
    except (OSError, subprocess.SubprocessError):
        return None
    match = _VIDEO_SIZE_PATTERN.search(result.stderr or "")
    if not match:
        return None
    width, height = int(match.group(1)), int(match.group(2))
    if width <= 0 or height <= 0:
        return None
    # 回転の情報は映像ストリームの行の後 (次のストリームの前) にある
    rest = result.stderr[match.end():]
    next_stream = rest.find("Stream #")
    rotation = _ROTATION_PATTERN.search(rest if next_stream < 0 else rest[:next_stream])
    if rotation:
        degrees = round(float(rotation.group(1) or rotation.group(2))) % 180
        if degrees == 90:
            width, height = height, width
    return width, height


def suggest_size(source_width: int, source_height: int, long_side: int, limit: int | None = None) -> tuple[int, int]:
    """元の縦横比のまま、長い辺を long_side ブロックにした幅・高さ (黒帯が出ない大きさ)。

    例: 1920×1080 で long_side 128 → 128×72。どちらの辺も 1〜limit (既定は MAX_SCREEN_SIZE) に収める。
    """
    limit = MAX_SCREEN_SIZE if limit is None else limit
    long_side = max(1, min(limit, int(long_side)))
    if source_width >= source_height:
        width, height = long_side, round(long_side * source_height / source_width)
    else:
        width, height = round(long_side * source_width / source_height), long_side
    return max(1, min(limit, width)), max(1, min(limit, height))


# 1 ブロック置く費用の目安 (µs)。Windows 版の実測 (fillBlocks の箱 0.55〜1.2、1 個ずつ 2.3) の中間
LOAD_US_PER_BLOCK = 1.5
# 全マスが変わったときに 1 tick (50 ms) あたり置くのにかかる時間 (ms) の目安の境目: 軽い / 普通 / それ以上は重い
LOAD_LEVELS = ((8.0, "light"), (25.0, "medium"))
# 立体を置ける高さ (オーバーワールドの建築範囲 Y=-64〜319)
MAX_VOLUME_HEIGHT = 384


def stage_figure_size(width: int, height: int) -> tuple[int, int]:
    """だまし絵にする、動画から作る立体の大きさ (長い辺を STAGE_MAX_SIDE までに縮める。縦横比は保つ)。"""
    scale = min(1.0, STAGE_MAX_SIDE / max(width, height, 1))
    return max(1, round(width * scale)), max(1, round(height * scale))


def estimate_load(width: int, height: int, fps: int, mode: str = "screen", depth: int = 16,
                  anamorphic: bool = False, background: bool = False) -> dict:
    """再生負荷の目安。全マスが毎フレーム変わる最悪の場合に、1 tick あたり何 ms ブロックを置くことになるか。

    実際に変わるのは多くの映像で 1〜3 割なので、普段の負荷はこれより小さい。立体は表面と側面が中心なので、
    盤面全体ではなく奥行き 3 段ぶんを目安にする。だまし絵は立体を縮め (stage_figure_size)、背景の映像があれば
    後ろの壁 (舞台の幅 × 壁の高さ) のマスも足す (人物の切り抜きは、人物を消した映像が背景になる)。
    """
    three_d = mode in VOLUME_MODES
    if anamorphic and three_d:
        width, height = stage_figure_size(width, height)
    cells = width * height * (min(depth, 3) if three_d else 1)
    if anamorphic and three_d and (background or mode in PERSON_MODES):
        from mvcodec.stage import stage_geometry
        geom = stage_geometry(width, height, depth)
        cells += geom["stageWidth"] * geom["wallHeight"]
    blocks_per_second = cells * fps
    ms_per_tick = blocks_per_second * LOAD_US_PER_BLOCK / 1000 / 20
    level = next((name for limit, name in LOAD_LEVELS if ms_per_tick < limit), "heavy")
    return {"cells": cells, "blocks_per_second": blocks_per_second, "ms_per_tick": ms_per_tick, "level": level}


def validate_settings(width, height, fps, duration=None, mode="screen", depth=16) -> list[str]:
    """変換設定の誤りを、エラーメッセージの翻訳キー (error.*) の一覧で返す (空なら問題なし)。"""
    errors = []
    if not (1 <= width <= MAX_SCREEN_SIZE and 1 <= height <= MAX_SCREEN_SIZE):
        errors.append("error.size_range")
    if not MIN_FPS <= fps <= MAX_FPS:
        errors.append("error.fps_range")
    if duration is not None and duration <= 0:
        errors.append("error.duration")
    if mode in VOLUME_MODES:
        if not 2 <= depth <= MAX_DEPTH:
            errors.append("error.depth_range")
        if height > MAX_VOLUME_HEIGHT:
            errors.append("error.volume_height")
    return errors


# 選択肢の値 (convert.py に渡す値)。表示名は locales/*.json の "<種類>.<値>" キー
PALETTE_VALUES = ("auto", "all", "full", "expanded", "concrete", "glass")
DITHER_VALUES = ("none", "blue_noise", "ordered", "floyd", "atkinson", "burkes", "sierra")
DEVICE_VALUES = ("auto", "cuda", "directml", "cpu")
# person: 動画の人物を AI で切り抜いて、丸くふくらませた立体にする (変換は inflate + 人物の範囲の動画)。
# person_anime は同じことをアニメ・イラスト向けのモデルで行う
MODE_VALUES = ("screen", "relief", "extrude", "inflate", "person", "person_anime")
VOLUME_MODES = ("relief", "extrude", "inflate", "person", "person_anime")
# 人物を切り抜くモード → 切り抜きのモデル (mvcodec/person.py の SEGMENTERS)
PERSON_MODES = {"person": "photo", "person_anime": "anime"}
# 「人物の色を優先する (AI)」で、人物の画素を何倍に数えるか (docs/research/phase7x.md の 30 章)
PALETTE_AI_WEIGHT = 8
MAX_SCREEN_SIZE = 512
# オーバーワールドの建築できる高さ (−64〜319)。これより高い平面は、ゲームで壁に立てると上が切れるので置かれない
WORLD_HEIGHT = 384
MAX_DEPTH = 64
DEFAULT_MODE = "screen"
DEFAULT_DEPTH = 16
VOX_SUFFIX = ".vox"
# 画像モードのアドオン (convert_image_mode.py) のファイル名・コマンドの接頭辞の末尾。ブロックモードのアドオンと
# 別のファイル・別のコマンドにする (同じ接頭辞だとコマンドの名前がぶつかる)。ブラウザ版 (web/app.js) と同じ
IMAGE_MODE_SUFFIX = "_image"
IMAGE_NAMESPACE_SUFFIX = "_img"
# 画像モードの fps。テクスチャがアドオンの予算を超えたら、順に下げて作り直す
# 画像モードで予算を超えるとき何を守るか (image_mode/budget.py)。既定は画質 (画像モードならではの高画質を活かす)
IMAGE_PRIORITIES = ("quality", "smooth", "length")
DEFAULT_IMAGE_PRIORITY = "quality"
# 収める予算の Tier: 2 = 多くのスマートフォン・PS4・Xbox One でも、5 = PC だけ、both = 両方のシートを入れて端末が選ぶ
# (--subpack-tiers 2,5。パックは大きくなる。TODO.md の P2-3)
IMAGE_TIERS = ("2", "5", "both")
BOTH_TIERS = "both"
# 「JPEG のシート」を選んだときの品質 (convert_image_mode.py の --jpeg-quality。TODO.md の P2-4 の設計で 92)
IMAGE_JPEG_QUALITY = 92
# 画像モードの明るさ (convert_image_mode.py --lighting)。bright は周りの光で暗くならない
IMAGE_LIGHTINGS = ("bright", "world")
DEFAULT_IMAGE_LIGHTING = "bright"
DEFAULT_IMAGE_TIER = "2"
# アドオン入りのワールド (mcworld.py) も作るか。off = 作らない、ほかは最初に入ったときに建てる会場 (none = 会場なし)
WORLD_CHOICES = ("off", *mcworld.STAGES)
DEFAULT_WORLD = "off"
IMAGE_MODE_FPS = 30
# 画像モードの 1 コマの横の画素数 (convert_image_mode.py の既定と同じ)。縦は画面の縦横比から
IMAGE_MODE_WIDTH = 512


def image_target_tier(tier_key: str) -> int:
    """予算を数えるときの Tier の数。「両方」は小さいほう (2) で数える (Tier 2 のシートが入るかで決まるので)。"""
    return 2 if tier_key == BOTH_TIERS else int(tier_key)


def image_extra_args(tier_key: str, priority: str, figures: bool, dedup: bool = False,
                     jpeg: bool = False) -> tuple[list[str], str | None]:
    """画像モードの優先・Tier・重なったコマ・JPEG のシートを convert_image_mode.py の引数にする。

    返すのは (引数, 知らせる文言の鍵か None)。「両方」は --subpack-tiers 2,5 にする。ただし人物 (ガラスケース) が
    あると convert_image_mode.py がサブパックを作れないので、Tier 2 で作り、その理由の鍵を返す。
    「両方」の優先はいつも smooth (コマの大きさだけを Tier ごとに変える)。サブパックは fps と長さが Tier で同じでないと
    作れず (_build_subpacks)、画質 (fps を下げる)・長さ (切る) の優先では、10 秒を超える動画で必ず失敗していた。
    重なったコマ (--dedup near) と JPEG のシートは選んだときだけ付ける (既定の出力は今と同じ)。
    """
    note = None
    tiers = []
    if tier_key == BOTH_TIERS:
        if figures:
            note = "build.image_tier_both_refused"
        else:
            if priority != "smooth":
                note = "build.image_tier_both_smooth"
                priority = "smooth"
            tiers = ["--subpack-tiers", "2,5"]
    args = ["--priority", priority, "--target-tier", str(image_target_tier(tier_key)), *tiers]
    if dedup:
        args += ["--dedup", "near"]
    if jpeg:
        args += ["--sheet-format", "jpeg", "--jpeg-quality", str(IMAGE_JPEG_QUALITY)]
    return args, note


def image_mode_size(width: int, height: int) -> tuple[int, int]:
    """画像モードの 1 コマの画素数。横は IMAGE_MODE_WIDTH、縦はブロックの画面と同じ縦横比 (偶数、2 以上)。"""
    tex_height = max(2, round(IMAGE_MODE_WIDTH * height / max(1, width) / 2) * 2)
    return IMAGE_MODE_WIDTH, min(tex_height, IMAGE_MODE_WIDTH * 4)
# MMD のモデル。追加するときに踊り (.vmd) も選び、作るときに立体のアニメ (.vox) にする
PMX_SUFFIX = ".pmx"
# 止まった画像 (ブロックアート) の拡張子 (動画リストの「種類」の欄)
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
# MMD の人物の高さ (ブロック) の上限。高すぎると重い (実機で高さ 56 は 10 fps、96 は重すぎた)
MMD_MAX_HEIGHT = 64
# だまし絵のときの上限。MMD のモデルは表面だけの殻で、髪やスカートの薄い板が多く、見える面が同じ高さの手作りの
# 立体の約 2.6 倍ある (実在のモデルで、高さ 56 は実機で 1 フレーム約 90 ms の見込み。40 で約 42 ms)
MMD_STAGE_MAX_HEIGHT = 40
# 「MMD を高解像度で (エクストリーム)」のときの上限。重いので、作るときに 1 フレームの見込みと勧める fps を出す
MMD_EXTREME_MAX_HEIGHT = 128
MMD_EXTREME_STAGE_MAX_HEIGHT = 80
# だまし絵の MMD の 1 フレームのスクリプト時間の見込み: 実機で高さ 40 は 44 ms (2026-10-24)、80 は 217 ms (2026-10-25、
# 4.9 倍) だったので、高さの 2.3 乗に比例するとみなす (モックでは 64 が 3.1 倍、80 が 5.6 倍)
MMD_STAGE_MS_AT_40 = 44.0
MMD_STAGE_COST_EXPONENT = 2.3


def mmd_height_limit(anamorphic: bool, extreme: bool = False) -> int:
    """MMD の人物の高さ (ブロック) の上限。"""
    if anamorphic:
        return MMD_EXTREME_STAGE_MAX_HEIGHT if extreme else MMD_STAGE_MAX_HEIGHT
    return MMD_EXTREME_MAX_HEIGHT if extreme else MMD_MAX_HEIGHT


def mmd_stage_frame_ms(height: int) -> float:
    """だまし絵の MMD の、1 フレームのスクリプト時間の見込み (ms)。"""
    return MMD_STAGE_MS_AT_40 * (height / 40) ** MMD_STAGE_COST_EXPONENT


def mmd_stage_max_fps(height: int) -> int:
    """だまし絵の MMD が遅れずに再生できる fps の目安 (1 フレームの見込みの時間に 1 割の余裕を見る)。"""
    return max(1, int(1000 / (mmd_stage_frame_ms(height) * 1.1)))
# だまし絵にする、動画から作る立体 (レリーフ・押し出し・ふくらませ・人物) の長い辺の上限。舞台 (と背景の映像) は
# 立体の大きさに比例して広がる (実機で人物 128 × 128 + 背景の映像 320 × 192 は 1 フレーム平均 238 ms、5 fps の
# 目標に 3 fps)。80 × 45 なら背景は 160 × 68
STAGE_MAX_SIDE = 80
# 画質プリセット: キー -> (幅, 高さ, fps)
# 画質のプリセット (幅, 高さ, fps) と既定は conversion_profiles.py (ブラウザ版・convert.py の --profile と共通)
QUALITY_PRESETS: dict[str, tuple[int, int, int]] = dict(conversion_profiles.QUALITY_PRESETS)
# fps スライダーの範囲 (Minecraft は 1 秒 20 tick なので 20 fps が上限)
MIN_FPS, MAX_FPS = 1, 20
# 失敗の原因を見分けるのに使う、直前のログの行数
RECENT_LOG_LINES = 60
# ゲーム内の表示言語: all = 各プレイヤーのゲーム言語 (10 言語) / fixed = この画面の言語に固定 (言語ファイル 1 個)
ADDON_LANG_VALUES = ("all", "fixed")
DEFAULT_PRESET = conversion_profiles.DEFAULT_PRESET
# 画面の「平らな面のムラを減らす」で渡す --flat-areas の値 (benchmark/flat_bench.py の比較。docs/research/flat_areas.md)
FLAT_AREAS_CHOICE = "smooth"
# 自動: 全ブロックの候補からシーンごとに最大 64 色を選ぶ (全ブロックとほぼ同じ画質でデータが少ない。docs/research/palette_space.md)
DEFAULT_PALETTE = conversion_profiles.DEFAULT_PALETTE
DEFAULT_DITHER = conversion_profiles.DEFAULT_DITHER
# 立体の表示モードで使うディザ。立体は形 (奥行き) が主役で、ディザの粒は表面の白い点々のノイズになるので使わない
VOLUME_DITHER = "none"


def dither_after_mode_change(old_mode: str, new_mode: str, dither: str, auto_set: bool) -> tuple[str, bool]:
    """表示モードを切り替えたときのディザと「自動で変えたか」の印を返す。

    平面 → 立体で、ディザが既定 (Blue Noise) のままなら「なし」にする。立体 → 平面で、自動で「なし」にしたままなら
    既定に戻す。利用者が自分で選んだディザは変えない。
    """
    if old_mode == "screen" and new_mode != "screen" and dither == DEFAULT_DITHER:
        return VOLUME_DITHER, True
    if old_mode != "screen" and new_mode == "screen" and auto_set and dither == VOLUME_DITHER:
        return DEFAULT_DITHER, False
    return dither, auto_set and new_mode != "screen"
DEFAULT_DEVICE = "auto"


def option_labels(tr: Translator, kind: str, values) -> dict[str, str]:
    """{表示名: 値} (コンボボックス用、表示順を保つ)"""
    return {tr(f"{kind}.{value}"): value for value in values}


def _all_language_labels(kind: str, values) -> dict[str, str]:
    labels = {}
    for language in LOCALES:
        labels.update(option_labels(Translator(language), kind, values))
    return labels


# 日本語の表示名 -> 値 (互換用)
PALETTE_OPTIONS: dict[str, str] = option_labels(Translator("ja"), "palette", PALETTE_VALUES)
DITHER_OPTIONS: dict[str, str] = option_labels(Translator("ja"), "dither", DITHER_VALUES)
DEVICE_OPTIONS: dict[str, str] = option_labels(Translator("ja"), "device", DEVICE_VALUES)


def resolve_device(device_text: str) -> str:
    """デバイス表示文字列 (どの言語でも可) から convert.py 用の値を判定する。"""
    return _all_language_labels("device", DEVICE_VALUES).get(device_text, "auto")


def build_converter_args(
    video: Path, output: Path, ffmpeg: str, width: int, height: int, fps: float,
    palette: str, dither_method: str, keyframe_interval: int, device: str,
    perceptual: bool, duration: float | None, language: str = "en",
    mode: str = DEFAULT_MODE, depth: int = DEFAULT_DEPTH, anamorphic: bool = False,
) -> list[str]:
    """convert.py に渡す引数 (起動コマンド部分を除く)。.vox は立体アニメとして変換する。
    anamorphic なら、立体 (立体のモードと .vox) を視点に合わせただまし絵で表示する (平面スクリーンには使わない)。"""
    if Path(video).suffix.lower() == VOX_SUFFIX:
        source = ["--input-vox", str(video), "--mode", "vox"]
        three_d = True
    else:
        source = ["--input-video", str(video), "--mode", "inflate" if mode in PERSON_MODES else mode]
        three_d = mode != "screen"
        if three_d:
            source += ["--depth", str(depth)]
    if anamorphic and three_d:
        source += ["--view", "anamorphic"]
    args = [
        *source,
        "--ffmpeg", ffmpeg,
        "--fps", str(float(fps)),
        "--output", str(output), "--width", str(width), "--height", str(height),
        "--palette", palette,
        "--dither-method", dither_method,
        "--keyframe-interval", str(keyframe_interval),
        "--device", device,
        "--lang", language,
    ]
    if not perceptual:
        args.append("--no-perceptual")
    if duration is not None:
        args.extend(["--duration", str(duration)])
    return args


def write_vox_thumbnail(vox_path: Path, png_path: Path, size: int = 256, palette: str = "auto") -> None:
    """MagicaVoxel の最初のフレームを斜め上から見た立体の画像をサムネイルにする (ブラウザ版と共通)。"""
    Path(png_path).write_bytes(vox_thumbnail_png(vox_path, size, palette))


def resolve_palette(pal_text: str) -> str:
    """パレット表示文字列 (どの言語でも可) から convert.py 用の引数名を判定する。"""
    labels = _all_language_labels("palette", PALETTE_VALUES)
    if pal_text in labels:
        return labels[pal_text]
    if pal_text.startswith("自動"):
        return "auto"
    elif pal_text.startswith("全ブロック"):
        return "all"
    elif pal_text.startswith("全39"):
        return "full"
    elif pal_text.startswith("拡張"):
        return "expanded"
    else:
        return "concrete"


def resolve_dither(dither_text: str) -> str:
    """ディザ表示文字列 (どの言語でも可) から convert.py 用の引数名を判定する。"""
    labels = _all_language_labels("dither", DITHER_VALUES)
    if dither_text in labels:
        return labels[dither_text]
    if dither_text.startswith("Floyd"):
        return "floyd"
    elif dither_text.startswith("Atkinson"):
        return "atkinson"
    elif dither_text.startswith("Burkes"):
        return "burkes"
    elif dither_text.startswith("Sierra"):
        return "sierra"
    elif dither_text.startswith("Ordered"):
        return "ordered"
    elif dither_text.startswith("Blue Noise"):
        return "blue_noise"
    else:
        return "none"


def signed_exit_code(code: int) -> int:
    """Windows は負の終了コード (ffmpeg の −22 など) を符号なしの 32 bit で返す (4294967274)。読める負の数に戻す。"""
    return code - 2 ** 32 if code > 0x7FFFFFFF else code


def has_audio_stream(ffmpeg: str, video) -> bool | None:
    """動画に音声のストリームがあるか (ffmpeg -i の表示で見る)。調べられなければ None。"""
    try:
        result = subprocess.run([ffmpeg, "-hide_banner", "-i", str(video)], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=60, **subprocess_kwargs())
    except (OSError, subprocess.SubprocessError):
        return None
    streams = [line for line in result.stderr.splitlines() if line.lstrip().startswith("Stream #")]
    if not streams:
        return None
    return any(" Audio:" in line for line in streams)


# 窓の高さは「画面の高さ − これ」まで (タスクバーと題名の帯の分)。内容がもっと高いときは、上の設定をスクロールで見る
SCREEN_MARGIN = 100
# 選択肢・数の欄は、ホイールで値を変えない (設定の欄をスクロールしているつもりで値が変わらないように)
WHEEL_FREE_CLASSES = ("TCombobox", "TSpinbox")


class ScrollArea(ttk.Frame):
    """縦にスクロールできる欄。中身は body に置く。canvas の高さは中身の高さか max_height の低い方。"""

    def __init__(self, master) -> None:
        super().__init__(master)
        self.max_height: int | None = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        background = ttk.Style(self).lookup("TFrame", "background")
        if background:
            # 欄の地の色を、まわりの ttk の枠と同じにする
            self.canvas.configure(background=background)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.body = ttk.Frame(self.canvas)
        self.body.columnconfigure(0, weight=1)
        self._window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _event: self.refresh())
        # 中身の幅は canvas の幅に合わせる (横に広げた窓で、欄が左に寄ったままにならないように)
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(self._window, width=event.width))

    def refresh(self) -> None:
        width, height = self.body.winfo_reqwidth(), self.body.winfo_reqheight()
        shown = height if self.max_height is None else min(height, self.max_height)
        self.canvas.configure(scrollregion=(0, 0, width, height), width=width, height=shown)

    def contains(self, widget) -> bool:
        path, own = str(widget), str(self)
        return path == own or path.startswith(own + ".")

    def scroll(self, event) -> None:
        if self.body.winfo_reqheight() <= self.canvas.winfo_height():
            return
        if getattr(event, "num", None) in (4, 5):
            steps = -1 if event.num == 4 else 1
        else:
            steps = -max(1, abs(event.delta) // 120) if event.delta > 0 else max(1, abs(event.delta) // 120)
        self.canvas.yview_scroll(steps, "units")


class PackBuilderApp(tk.Tk):
    def __init__(self, language: str | None = None) -> None:
        super().__init__()
        self.settings = load_settings()
        self.tr = Translator(language or initial_language(self.settings))
        # 動画ごとに選んだ字幕 (動画のパスの文字列 → ファイル、None は外した)。無ければ同じ名前の .srt・.vtt を使う
        self.subtitle_choices: dict = {}
        self.title(self.tr("app.title"))
        self.minsize(780, 480)
        self.columnconfigure(0, weight=1)
        # ホイールは、ポインターの下の設定の欄をスクロールする。選択肢・数の欄の上で回しても値は変えない
        # (値はクリックとキーで変える。X11 の Tk 8.6 はホイールを Button-4・5 で送る)
        x11 = self.tk.call("tk", "windowingsystem") == "x11"
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>") if x11 else ("<MouseWheel>",):
            for name in WHEEL_FREE_CLASSES:
                self.unbind_class(name, sequence)
            self.bind_all(sequence, self._on_wheel)
        self.messages = queue.Queue()
        self.building = False
        # 作っている途中の中止 (中止のボタン・ウィンドウを閉じる)。動いている子プロセス (ffmpeg・変換器・人物の切り抜き)
        self.cancel_event = threading.Event()
        self.active_processes: set = set()
        self.process_lock = threading.Lock()
        self.closed_while_building = False
        # 作っている間の進み具合 (build_progress.py)。計算と表示はメインスレッドだけで、作るスレッドは progress_notes で知らせる
        self.build_number = 0
        self.build_progress: build_progress.BuildProgress | None = None
        self.progress_notes: gui_progress.Reporter | None = None
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.output_var = tk.StringVar(value=str(default_output_path()))
        self.pack_name_var = tk.StringVar(value="Block & Image Video Player")
        self.namespace_var = tk.StringVar(value="badapple")
        self.width_var = tk.IntVar(value=64)
        self.height_var = tk.IntVar(value=64)
        self.fps_var = tk.IntVar(value=10)
        self.addon_lang_var = tk.StringVar()
        self.duration_var = tk.StringVar(value="")
        self.keyframe_interval_var = tk.IntVar(value=30)
        self.perceptual_var = tk.BooleanVar(value=True)
        # コンボボックスは表示名を持つので、言語切替時に値から表示名を作り直す
        self.language_var = tk.StringVar()
        self.quality_var = tk.StringVar()
        self.palette_var = tk.StringVar()
        self.dither_var = tk.StringVar()
        self.device_var = tk.StringVar()
        self.mode_var = tk.StringVar()
        self.depth_var = tk.IntVar(value=DEFAULT_DEPTH)
        # 立体を、見ている人の目の位置に合わせて床と壁に描くだまし絵にする
        self.anamorphic_var = tk.BooleanVar(value=False)
        # MMD を高解像度で (エクストリーム: 人物の高さの上限を上げる。重い)
        self.mmd_extreme_var = tk.BooleanVar(value=False)
        # 立体のモードのとき、同じ動画の平面版もセットで入れる (音声は共通。pack_builder の audio_from)
        self.pair_flat_var = tk.BooleanVar(value=False)
        # 自動パレットで、AI で切り抜いた人物の色を重く数える (mvcodec/person.py の切り抜き + convert.py --palette-weight-mask)
        self.palette_ai_var = tk.BooleanVar(value=False)
        # 平らな面のムラを減らす (convert.py の --flat-areas FLAT_AREAS_CHOICE。既定は切る)
        self.flat_areas_var = tk.BooleanVar(value=False)
        # 自動パレットを速さ重視で計算する (convert.py --palette-priority speed。既定は切る = 大きさ重視の今の出力)
        self.palette_speed_var = tk.BooleanVar(value=False)
        # 画像モード (テクスチャ再生方式、convert_image_mode.py) のアドオンも隣に作る。ブロックモードのアドオンとは別ファイル
        self.image_mode_var = tk.BooleanVar(value=False)
        self.image_priority_key = DEFAULT_IMAGE_PRIORITY
        self.image_tier_key = DEFAULT_IMAGE_TIER
        self.image_priority_var = tk.StringVar()
        # 画像モードのアドオンを、ブロックモードのアドオンと同じ 1 つのファイルにまとめる (中のパックは別々)
        self.image_combine_var = tk.BooleanVar(value=False)
        self.image_tier_var = tk.StringVar()
        # 画像モードの明るさ・シートに多く詰める (--snap)・PNG の最適化 (convert_image_mode.py)
        self.image_lighting_key = DEFAULT_IMAGE_LIGHTING
        self.image_lighting_var = tk.StringVar()
        self.world_key = DEFAULT_WORLD
        self.world_var = tk.StringVar()
        self.image_snap_var = tk.BooleanVar(value=True)
        self.image_png_optimize_var = tk.BooleanVar(value=False)
        # 同じ絵のコマをまとめて長く入れる (--dedup near、P1-4)・シートを JPEG にする (P2-4)。どちらも既定は切る
        self.image_dedup_var = tk.BooleanVar(value=False)
        self.image_jpeg_var = tk.BooleanVar(value=False)
        # MMD のモデル (.pmx のパス) → 踊り (.vmd のパス)
        self.mmd_motions: dict[str, str] = {}
        # 「URL から追加」で取得したファイル [(パス, 残すか)]。残すにしなかったものは画面を閉じるときに消す
        self.url_downloads: list[tuple[Path, bool]] = []
        # MMD のモデル (.pmx のパス) → 画像モードのガラスケースの人物にもするときの {"audio": 曲, "case_image": 奥の壁の絵}
        self.mmd_glass: dict[str, dict] = {}
        # だまし絵の後ろの壁に流す背景の映像 (空なら壁は単色)
        self.stage_background_var = tk.StringVar(value="")
        self.preset_key = DEFAULT_PRESET
        # 最後に作ったアドオン (保存先を開く・Minecraft に読み込むボタン用) と、はじめてガイドの画面
        self.building_output: Path | None = None
        self.last_output: Path | None = None
        # 作ったアドオンのプレビューの GIF (mvcodec/preview.py)。building_previews は作っている途中の分
        self.last_previews: list[Path] = []
        self.building_previews: list[Path] = []
        # 書き出せる動画 (gui_preview_export の source: ブロックの動画のプレビューと、MMD を描いた見せ場)
        self.last_exports: list[dict] = []
        self.building_exports: list[dict] = []
        self.wizard = None
        self._set_option_labels(DEFAULT_PALETTE, DEFAULT_DITHER, DEFAULT_DEVICE, DEFAULT_MODE)
        for variable in (self.namespace_var, self.pack_name_var):
            variable.trace_add("write", lambda *_: self._update_command_hint())
        for variable in (self.width_var, self.height_var, self.depth_var, self.anamorphic_var,
                         self.stage_background_var):
            variable.trace_add("write", lambda *_: self._update_load_hint())

        self._build_ui()
        self._apply_quality_preset()
        self.after(100, self._drain_messages)
        # 初めて起動したときは、はじめてガイドを開く
        if not self.settings.get("wizard_shown"):
            self.settings["wizard_shown"] = True
            save_settings(self.settings)
            self.after(300, self._open_wizard)

    # --- 言語 ---
    def _preset_labels(self) -> dict[str, str]:
        return {self.tr(f"preset.{key}"): key for key in QUALITY_PRESETS}

    def _on_image_option_selected(self) -> None:
        """画像モードの優先と Tier の表示名から、言語に関係ないキーを覚える (言語を変えても選んだものが残る)。"""
        priorities = option_labels(self.tr, "image.priority", IMAGE_PRIORITIES)
        tiers = option_labels(self.tr, "image.tier", IMAGE_TIERS)
        self.image_priority_key = priorities.get(self.image_priority_var.get(), self.image_priority_key)
        self.image_tier_key = tiers.get(self.image_tier_var.get(), self.image_tier_key)
        lightings = option_labels(self.tr, "image.lighting", IMAGE_LIGHTINGS)
        self.image_lighting_key = lightings.get(self.image_lighting_var.get(), self.image_lighting_key)
        worlds = option_labels(self.tr, "world", WORLD_CHOICES)
        self.world_key = worlds.get(self.world_var.get(), self.world_key)

    def _selected_values(self) -> tuple[str, str, str, str]:
        """現在の言語の表示名から (パレット, ディザ, デバイス, 表示モード) の値を得る。"""
        palette = option_labels(self.tr, "palette", PALETTE_VALUES).get(self.palette_var.get(), DEFAULT_PALETTE)
        dither = option_labels(self.tr, "dither", DITHER_VALUES).get(self.dither_var.get(), DEFAULT_DITHER)
        device = option_labels(self.tr, "device", DEVICE_VALUES).get(self.device_var.get(), DEFAULT_DEVICE)
        mode = option_labels(self.tr, "mode", MODE_VALUES).get(self.mode_var.get(), DEFAULT_MODE)
        return palette, dither, device, mode

    def _on_mode_selected(self) -> None:
        """表示モードを選び直したとき、立体ならディザを「なし」にする (dither_after_mode_change)。"""
        palette, dither, device, mode = self._selected_values()
        old_mode = getattr(self, "_last_mode", DEFAULT_MODE)
        new_dither, self._dither_auto_set = dither_after_mode_change(
            old_mode, mode, dither, getattr(self, "_dither_auto_set", False))
        self._last_mode = mode
        if new_dither != dither:
            self.dither_var.set(self.tr(f"dither.{new_dither}"))
        self._update_load_hint()

    def _addon_language(self) -> str | None:
        """ゲーム内の表示言語を固定するなら GUI の言語コード、各プレイヤーの言語なら None。"""
        choice = option_labels(self.tr, "addon_lang", ADDON_LANG_VALUES).get(self.addon_lang_var.get(), "all")
        self._addon_lang_choice = choice
        return self.tr.language if choice == "fixed" else None

    def _set_option_labels(self, palette: str, dither: str, device: str, mode: str = DEFAULT_MODE) -> None:
        self.palette_var.set(self.tr(f"palette.{palette}"))
        self.dither_var.set(self.tr(f"dither.{dither}"))
        self.device_var.set(self.tr(f"device.{device}"))
        self.mode_var.set(self.tr(f"mode.{mode}"))
        self._last_mode = mode
        self.addon_lang_var.set(self.tr(f"addon_lang.{getattr(self, '_addon_lang_choice', 'all')}"))
        self.quality_var.set(self.tr(f"preset.{self.preset_key}"))
        self.image_priority_var.set(self.tr(f"image.priority.{self.image_priority_key}"))
        self.image_tier_var.set(self.tr(f"image.tier.{self.image_tier_key}"))
        self.image_lighting_var.set(self.tr(f"image.lighting.{self.image_lighting_key}"))
        self.world_var.set(self.tr(f"world.{self.world_key}"))
        self.language_var.set(dict(available_languages())[self.tr.language])

    def change_language(self, language: str) -> None:
        """表示言語を切り替える。入力内容・動画リスト・ログは引き継ぐ。"""
        if language == self.tr.language or self.building:
            return
        values = self._selected_values()
        videos = [self._row(iid) for iid in self.video_tree.get_children()]
        log_text = self.log.get("1.0", "end-1c")

        self.tr = Translator(language)
        self._set_option_labels(*values)
        # はじめてのガイドもこのウィンドウの子なので一緒に消える。開いていたら新しい言語で開き直す
        reopen_wizard = self.wizard is not None and self.wizard.window.winfo_exists()
        for child in self.winfo_children():
            child.destroy()
        self.wizard = None
        self._build_ui()
        for row in videos:
            # 「種類」の欄は新しい言語で書き直す
            self.video_tree.insert("", "end", values=(*row[:3], self._kind_label(row[1])))
        if log_text:
            self._append_log(log_text)
        self.title(self.tr("app.title"))
        if reopen_wizard:
            self._open_wizard()

        self.settings["language"] = language
        save_settings(self.settings)

    def _on_language_selected(self) -> None:
        names = {name: code for code, name in available_languages()}
        self.change_language(names.get(self.language_var.get(), self.tr.language))

    def _build_ui(self) -> None:
        tr = self.tr
        pad = {"padx": 10, "pady": 4}

        # --- 言語選択 ---
        top_bar = ttk.Frame(self)
        top_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 0))
        top_bar.columnconfigure(0, weight=1)
        top_left = ttk.Frame(top_bar)
        top_left.grid(row=0, column=0, sticky="w")
        ttk.Button(top_left, text=tr("wizard.open"), command=self._open_wizard).pack(side="left")
        # 動作の報告 (OS・GPU・DirectML) をクリップボードに写す。端末の報告 (GitHub の Issue) に貼る用 (P2-5)
        ttk.Button(top_left, text=tr("help.device_report"), command=self._copy_device_report).pack(
            side="left", padx=(6, 0))
        ttk.Label(top_bar, text=tr("language.label")).grid(row=0, column=1, padx=(0, 6))
        language_box = ttk.Combobox(
            top_bar, textvariable=self.language_var, state="readonly", width=20,
            values=tuple(name for _code, name in available_languages()),
        )
        language_box.grid(row=0, column=2)
        language_box.bind("<<ComboboxSelected>>", lambda _event: self._on_language_selected())
        self.language_box = language_box

        # --- ここから説明の文までは、スクロールできる欄に入れる。窓が画面より低くても (高さ 1080 の画面など)、下の作る
        # ボタン・進み具合・ログはいつも窓の中に見える (前は窓が内容の高さのまま開き、作るボタンが画面の外に出ていた) ---
        self.scroll_area = ScrollArea(self)
        self.scroll_area.grid(row=1, column=0, sticky="nsew")
        self.rowconfigure(1, weight=1)
        body = self.scroll_area.body

        # --- 動画リストセクション ---
        video_frame = ttk.LabelFrame(body, text=tr("videos.frame"))
        video_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=(6, 4))
        video_frame.columnconfigure(0, weight=1)
        video_frame.rowconfigure(0, weight=1)

        cols = ("video_id", "file_path", "thumb_sec", "kind")
        self.video_tree = ttk.Treeview(video_frame, columns=cols, show="headings", height=5)
        self.video_tree.heading("video_id", text=tr("videos.col_id"))
        self.video_tree.heading("file_path", text=tr("videos.col_path"))
        self.video_tree.heading("thumb_sec", text=tr("videos.col_thumb"))
        self.video_tree.heading("kind", text=tr("videos.col_kind"))
        self.video_tree.column("video_id", width=120, minwidth=80)
        self.video_tree.column("file_path", width=360, minwidth=200)
        self.video_tree.column("thumb_sec", width=80, minwidth=60)
        self.video_tree.column("kind", width=170, minwidth=90)
        # MMD の行を 2 回クリックすると、「MMD のダンス」の画面で選び直せる
        self.video_tree.bind("<Double-1>", self._on_tree_double_click)
        self.video_tree.grid(row=0, column=0, sticky="nsew", padx=(10, 0), pady=6)

        tree_scroll = ttk.Scrollbar(video_frame, orient="vertical", command=self.video_tree.yview)
        tree_scroll.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 10))
        self.video_tree.configure(yscrollcommand=tree_scroll.set)

        btn_frame = ttk.Frame(video_frame)
        btn_frame.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 6))
        # 追加するものの種類ごとのボタン (ファイルを選ぶ画面の欄で種類を選ばなくてよいように)
        ttk.Button(btn_frame, text=tr("videos.add_video"), command=lambda: self._add_files("video")).pack(
            side="left", padx=(0, 4))
        ttk.Button(btn_frame, text=tr("videos.add_image"), command=lambda: self._add_files("image")).pack(
            side="left", padx=4)
        ttk.Button(btn_frame, text=tr("videos.add_vox"), command=lambda: self._add_files("vox")).pack(
            side="left", padx=4)
        ttk.Button(btn_frame, text=tr("videos.add_mmd"), command=self._add_mmd).pack(side="left", padx=4)
        # 動画のファイルを直接指す URL から取り込む (スクリーンシステムの Phase 5、案 A。権利の確認を毎回求める)
        ttk.Button(btn_frame, text=tr("url.button"), command=self._add_from_url).pack(side="left", padx=4)
        ttk.Button(btn_frame, text=tr("videos.remove"), command=self._remove_selected).pack(side="left", padx=4)
        ttk.Button(btn_frame, text=tr("videos.edit_id"), command=self._edit_video_id).pack(side="left", padx=4)
        ttk.Button(btn_frame, text=tr("videos.edit_thumb"), command=self._edit_thumb_sec).pack(side="left", padx=4)
        # 字幕 (.srt・.vtt): 選んだ動画の字幕を選ぶ・外す。下に今の字幕を出す
        ttk.Button(btn_frame, text=tr("videos.subtitle_choose"), command=self._choose_subtitle).pack(side="left", padx=4)
        ttk.Button(btn_frame, text=tr("videos.subtitle_remove"), command=self._remove_subtitle).pack(side="left", padx=4)
        self.subtitle_var = tk.StringVar(value="")
        ttk.Label(video_frame, textvariable=self.subtitle_var).grid(row=2, column=0, columnspan=2, sticky="w", padx=10,
                                                                    pady=(0, 6))
        self.video_tree.bind("<<TreeviewSelect>>", lambda _event: self._show_subtitle())

        # --- 出力先 ---
        out_frame = ttk.Frame(body)
        out_frame.grid(row=2, column=0, sticky="ew", padx=10, pady=4)
        out_frame.columnconfigure(1, weight=1)
        ttk.Label(out_frame, text=tr("output.label")).grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Entry(out_frame, textvariable=self.output_var).grid(row=0, column=1, sticky="ew", padx=(0, 6))
        ttk.Button(out_frame, text=tr("output.browse"), command=self._select_output).grid(row=0, column=2)

        # --- パック基本設定 ---
        pack_settings = ttk.LabelFrame(body, text=tr("pack.frame"))
        pack_settings.grid(row=3, column=0, sticky="ew", padx=10, pady=4)
        pack_settings.columnconfigure(1, weight=1)
        ttk.Label(pack_settings, text=tr("pack.name")).grid(row=0, column=0, padx=(10, 4), pady=6, sticky="w")
        ttk.Entry(pack_settings, textvariable=self.pack_name_var).grid(row=0, column=1, padx=(0, 10), pady=6, sticky="ew")
        ttk.Label(pack_settings, text=tr("pack.namespace")).grid(row=1, column=0, padx=(10, 4), pady=(0, 6), sticky="w")
        ttk.Entry(pack_settings, textvariable=self.namespace_var).grid(row=1, column=1, padx=(0, 10), pady=(0, 6), sticky="ew")
        self.command_hint = ttk.Label(pack_settings, text="", foreground="#555555", wraplength=720, justify="left")
        self.command_hint.grid(row=2, column=0, columnspan=2, padx=10, pady=(0, 6), sticky="w")
        self._update_command_hint()
        # ゲーム内のメッセージ・リモコン画面の言語
        ttk.Label(pack_settings, text=tr("pack.addon_language")).grid(row=3, column=0, padx=(10, 4), pady=(0, 6), sticky="w")
        addon_lang_box = ttk.Combobox(
            pack_settings, textvariable=self.addon_lang_var, state="readonly", width=46,
            values=tuple(option_labels(tr, "addon_lang", ADDON_LANG_VALUES)),
        )
        addon_lang_box.grid(row=3, column=1, padx=(0, 10), pady=(0, 6), sticky="w")
        # 選んだ値を覚えておく (表示言語を切り替えて画面を作り直しても選択を保つ)
        addon_lang_box.bind("<<ComboboxSelected>>", lambda _event: self._addon_language())

        # --- 変換・再生設定 ---
        settings = ttk.LabelFrame(body, text=tr("settings.frame"))
        settings.grid(row=4, column=0, sticky="ew", padx=10, pady=4)
        for index, (key, variable, maximum) in enumerate((
            ("settings.width", self.width_var, 512),
            ("settings.height", self.height_var, 512),
        )):
            ttk.Label(settings, text=tr(key)).grid(row=0, column=index * 2, padx=(10, 4), pady=6)
            ttk.Spinbox(settings, from_=1, to=maximum, textvariable=variable, width=7).grid(
                row=0, column=index * 2 + 1, padx=(0, 10), pady=6
            )
        # fps: 1〜20 のスライダー (整数に丸める) と、選んだ値の表示
        ttk.Label(settings, text=tr("settings.fps")).grid(row=0, column=4, padx=(10, 4), pady=6)
        fps_box = ttk.Frame(settings)
        fps_box.grid(row=0, column=5, padx=(0, 10), pady=6, sticky="w")
        self.fps_label = ttk.Label(fps_box, width=7)
        ttk.Scale(
            fps_box, from_=MIN_FPS, to=MAX_FPS, orient="horizontal", length=110, variable=self.fps_var,
            command=lambda _value: self._on_fps_changed(),
        ).grid(row=0, column=0)
        self.fps_label.grid(row=0, column=1, padx=(4, 0))
        self._on_fps_changed()
        ttk.Label(settings, text=tr("settings.keyframe")).grid(row=0, column=6, padx=(10, 4), pady=6)
        ttk.Spinbox(settings, from_=0, to=300, textvariable=self.keyframe_interval_var, width=7).grid(row=0, column=7, padx=(0, 10), pady=6)

        ttk.Label(settings, text=tr("settings.preset")).grid(row=1, column=0, padx=(10, 4), pady=(0, 6))
        preset = ttk.Combobox(
            settings, textvariable=self.quality_var, state="readonly", width=28,
            values=tuple(self._preset_labels()),
        )
        preset.grid(row=1, column=1, columnspan=2, padx=(0, 10), pady=(0, 6), sticky="w")
        preset.bind("<<ComboboxSelected>>", lambda _event: self._apply_quality_preset())

        # パレット選択
        ttk.Label(settings, text=tr("settings.palette")).grid(row=1, column=3, padx=(10, 4), pady=(0, 6))
        ttk.Combobox(
            settings, textvariable=self.palette_var, state="readonly", width=46,
            values=tuple(option_labels(tr, "palette", PALETTE_VALUES)),
        ).grid(row=1, column=4, columnspan=4, padx=(0, 10), pady=(0, 6), sticky="w")

        # ディザリング選択 (全7種対応)
        ttk.Label(settings, text=tr("settings.dither")).grid(row=2, column=0, padx=(10, 4), pady=(0, 6))
        ttk.Combobox(
            settings, textvariable=self.dither_var, state="readonly", width=46,
            values=tuple(option_labels(tr, "dither", DITHER_VALUES)),
        ).grid(row=2, column=1, columnspan=3, padx=(0, 10), pady=(0, 6), sticky="w")
        # 動画の縦横比に合わせた幅・高さにする (黒帯のぶんのブロックを無駄にしない)
        ttk.Button(settings, text=tr("settings.fit_aspect"), command=self._fit_to_aspect).grid(
            row=2, column=4, columnspan=4, padx=(10, 10), pady=(0, 6), sticky="w"
        )

        # 知覚最適化(エッジ減衰)オプション
        ttk.Checkbutton(
            settings, text=tr("settings.perceptual"), variable=self.perceptual_var
        ).grid(row=3, column=0, columnspan=3, padx=(10, 4), pady=(0, 6), sticky="w")

        # 変換デバイス (GPU: CUDA / ROCm / DirectML)
        ttk.Label(settings, text=tr("settings.device")).grid(row=3, column=3, padx=(10, 4), pady=(0, 6))
        ttk.Combobox(
            settings, textvariable=self.device_var, state="readonly", width=46,
            values=tuple(option_labels(tr, "device", DEVICE_VALUES)),
        ).grid(row=3, column=4, columnspan=4, padx=(0, 10), pady=(0, 6), sticky="w")

        # 表示モード (平面 / 立体) と立体の奥行き
        ttk.Label(settings, text=tr("settings.mode")).grid(row=4, column=0, padx=(10, 4), pady=(0, 6))
        mode_box = ttk.Combobox(
            settings, textvariable=self.mode_var, state="readonly", width=34,
            values=tuple(option_labels(tr, "mode", MODE_VALUES)),
        )
        mode_box.grid(row=4, column=1, columnspan=3, padx=(0, 10), pady=(0, 6), sticky="w")
        mode_box.bind("<<ComboboxSelected>>", lambda _event: self._on_mode_selected())
        ttk.Label(settings, text=tr("settings.depth")).grid(row=4, column=4, padx=(10, 4), pady=(0, 6))
        ttk.Spinbox(settings, from_=2, to=MAX_DEPTH, textvariable=self.depth_var, width=7).grid(
            row=4, column=5, padx=(0, 10), pady=(0, 6), sticky="w"
        )
        ttk.Checkbutton(settings, text=tr("settings.anamorphic"), variable=self.anamorphic_var).grid(
            row=4, column=6, columnspan=2, padx=(0, 10), pady=(0, 6), sticky="w"
        )
        # だまし絵の背景の映像
        ttk.Label(settings, text=tr("settings.stage_background")).grid(row=5, column=0, padx=(10, 4), pady=(0, 6))
        ttk.Entry(settings, textvariable=self.stage_background_var).grid(
            row=5, column=1, columnspan=5, padx=(0, 6), pady=(0, 6), sticky="ew"
        )
        ttk.Button(settings, text=tr("settings.stage_background_browse"), command=self._select_stage_background).grid(
            row=5, column=6, columnspan=2, padx=(0, 10), pady=(0, 6), sticky="w"
        )
        ttk.Checkbutton(
            settings, text=tr("settings.mmd_extreme", height=MMD_EXTREME_MAX_HEIGHT, stage=MMD_EXTREME_STAGE_MAX_HEIGHT),
            variable=self.mmd_extreme_var,
        ).grid(row=6, column=0, columnspan=8, padx=10, pady=(0, 6), sticky="w")
        ttk.Checkbutton(settings, text=tr("settings.pair_flat"), variable=self.pair_flat_var).grid(
            row=8, column=0, columnspan=8, padx=10, pady=(0, 6), sticky="w")
        # 人物の色を優先 (AI) と、平らな面のムラを減らす (--flat-areas) を同じ行の枠に縦に並べる
        color_options = ttk.Frame(settings)
        color_options.grid(row=9, column=0, columnspan=8, padx=10, pady=(0, 6), sticky="w")
        ttk.Checkbutton(color_options, text=tr("settings.palette_ai"), variable=self.palette_ai_var).grid(
            row=0, column=0, sticky="w")
        ttk.Checkbutton(color_options, text=tr("settings.flat_areas"), variable=self.flat_areas_var).grid(
            row=1, column=0, pady=(4, 0), sticky="w")
        ttk.Checkbutton(color_options, text=tr("settings.palette_speed"), variable=self.palette_speed_var).grid(
            row=2, column=0, pady=(4, 0), sticky="w")
        ttk.Checkbutton(settings, text=tr("settings.image_mode"), variable=self.image_mode_var).grid(
            row=10, column=0, columnspan=8, padx=10, pady=(0, 6), sticky="w")
        # 画像モードで予算を超えるとき、何を守るか (画質・なめらかさ・長さ) と、どの端末の予算に収めるか
        image_options = ttk.Frame(settings)
        image_options.grid(row=11, column=0, columnspan=8, padx=28, pady=(0, 6), sticky="w")
        ttk.Label(image_options, text=tr("image.priority_label")).grid(row=0, column=0, padx=(0, 6))
        priority_box = ttk.Combobox(image_options, textvariable=self.image_priority_var, state="readonly", width=26,
                                    values=tuple(tr(f"image.priority.{key}") for key in IMAGE_PRIORITIES))
        priority_box.grid(row=0, column=1)
        priority_box.bind("<<ComboboxSelected>>", lambda _event: self._on_image_option_selected())
        ttk.Label(image_options, text=tr("image.tier_label")).grid(row=0, column=2, padx=(12, 6))
        tier_box = ttk.Combobox(image_options, textvariable=self.image_tier_var, state="readonly", width=30,
                                values=tuple(tr(f"image.tier.{key}") for key in IMAGE_TIERS))
        tier_box.grid(row=0, column=3)
        tier_box.bind("<<ComboboxSelected>>", lambda _event: self._on_image_option_selected())
        ttk.Checkbutton(image_options, text=tr("image.combine"), variable=self.image_combine_var).grid(
            row=1, column=0, columnspan=4, pady=(4, 0), sticky="w")
        ttk.Label(image_options, text=tr("image.lighting_label")).grid(row=2, column=0, padx=(0, 6), pady=(4, 0))
        lighting_box = ttk.Combobox(image_options, textvariable=self.image_lighting_var, state="readonly", width=26,
                                    values=tuple(tr(f"image.lighting.{key}") for key in IMAGE_LIGHTINGS))
        lighting_box.grid(row=2, column=1, pady=(4, 0), sticky="w")
        lighting_box.bind("<<ComboboxSelected>>", lambda _event: self._on_image_option_selected())
        ttk.Checkbutton(image_options, text=tr("image.snap"), variable=self.image_snap_var).grid(
            row=3, column=0, columnspan=4, pady=(4, 0), sticky="w")
        ttk.Checkbutton(image_options, text=tr("image.png_optimize"), variable=self.image_png_optimize_var).grid(
            row=4, column=0, columnspan=4, pady=(4, 0), sticky="w")
        for row, (key, variable) in enumerate((("image.dedup", self.image_dedup_var),
                                               ("image.jpeg", self.image_jpeg_var)), start=5):
            ttk.Checkbutton(image_options, text=tr(key), variable=variable).grid(
                row=row, column=0, columnspan=2, pady=(4, 0), sticky="w")
            ttk.Label(image_options, text=tr(f"{key}_hint"), foreground="gray", wraplength=360).grid(
                row=row, column=2, columnspan=2, padx=(12, 0), pady=(4, 0), sticky="w")
        # アドオン入りのワールドのファイル (.mcworld) も作るか
        world_options = ttk.Frame(settings)
        world_options.grid(row=12, column=0, columnspan=8, padx=10, pady=(0, 6), sticky="w")
        ttk.Label(world_options, text=tr("world.label")).grid(row=0, column=0, padx=(0, 6))
        world_box = ttk.Combobox(world_options, textvariable=self.world_var, state="readonly", width=34,
                                 values=tuple(tr(f"world.{key}") for key in WORLD_CHOICES))
        world_box.grid(row=0, column=1)
        world_box.bind("<<ComboboxSelected>>", lambda _event: self._on_image_option_selected())
        # 再生負荷の目安 (幅・高さ・fps・表示モード・奥行きを変えるたびに更新)
        self.load_label = ttk.Label(settings, wraplength=720)
        self.load_label.grid(row=7, column=0, columnspan=8, padx=10, pady=(0, 6), sticky="w")
        self._update_load_hint()

        # --- 説明文 ---
        ttk.Label(body, text=tr("info.description"), wraplength=740).grid(row=5, column=0, sticky="w", **pad)

        version_info = tr("info.version", version=release_text())
        if tr.language == "ja":
            # リリースノートは日本語のみ
            version_info += "  |  " + " / ".join(RELEASE_NOTES[:2])
        ttk.Label(body, text=version_info, wraplength=740, foreground="#555555").grid(row=6, column=0, sticky="w", **pad)

        build_bar = ttk.Frame(self)
        build_bar.grid(row=7, column=0, pady=6)
        self.build_button = ttk.Button(build_bar, text=tr("build.button"), command=self._start_build)
        self.build_button.grid(row=0, column=0, padx=(0, 4))
        # 作っている間だけ押せる (以前は止める方法が無く、閉じても裏で最後まで作っていた。#196)
        self.cancel_button = ttk.Button(build_bar, text=tr("build.cancel_button"), command=self._cancel_build,
                                        state="normal" if self.building else "disabled")
        self.cancel_button.grid(row=0, column=1, padx=(0, 12))
        # できたアドオン: 保存先を開く・Minecraft に読み込む・再生のしかた (作り終わるまで押せない)
        after_state = "normal" if self.last_output else "disabled"
        self.after_buttons = [
            ttk.Button(build_bar, text=tr("after.open_folder"), command=self.open_output_folder, state=after_state),
            ttk.Button(build_bar, text=tr("after.import"), command=self.import_output, state=after_state),
            ttk.Button(build_bar, text=tr("after.guide_button"), command=self._show_play_guide, state=after_state),
            ttk.Button(build_bar, text=tr("after.export"), command=self.export_preview_video,
                       state="normal" if self.last_exports else "disabled"),
            ttk.Button(build_bar, text=tr("after.preview"), command=self.open_preview,
                       state="normal" if self.last_previews else "disabled"),
        ]
        for column, button in enumerate(self.after_buttons, start=2):
            button.grid(row=0, column=column, padx=3)
        # 進み具合: 段階の文・％と残り時間・バー (残り時間を計算できるまでは、動くだけのバー)
        progress_box = ttk.Frame(self)
        progress_box.grid(row=8, column=0, sticky="ew", padx=10, pady=4)
        progress_box.columnconfigure(0, weight=1)
        self.progress_stage = ttk.Label(progress_box)
        self.progress_stage.grid(row=0, column=0, sticky="w")
        self.progress_status = ttk.Label(progress_box)
        self.progress_status.grid(row=0, column=1, sticky="e")
        self.progress = ttk.Progressbar(progress_box, mode="determinate", maximum=100)  # 作り始めたら _start_progress が変える
        self.progress.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0))

        ttk.Label(self, text=tr("log.label")).grid(row=9, column=0, sticky="w", padx=10, pady=(4, 0))
        self.log = tk.Text(self, height=12, state="disabled", wrap="word")
        self.log.grid(row=10, column=0, sticky="nsew", padx=10, pady=(0, 10))
        # 窓を低くしても、ログは数行見えるまでは縮めない (縮めるのは上の設定の欄から)
        self.rowconfigure(10, weight=1, minsize=120)
        # 選択肢の文字が切れない幅に (全角の文字や長い翻訳で、文字数で決めた幅では切れていた)
        fit_comboboxes(self)
        self._fit_to_screen()

        if self.building:
            self.build_button.configure(state="disabled")
            language_box.configure(state="disabled")

    def _fit_to_screen(self) -> None:
        """設定の欄の高さを、窓が画面に収まるまでに抑える (残りはスクロールで見る)。"""
        self.update_idletasks()
        area = self.scroll_area
        others = self.winfo_reqheight() - area.winfo_reqheight()
        area.max_height = max(160, self.winfo_screenheight() - SCREEN_MARGIN - others)
        area.refresh()

    def _on_wheel(self, event) -> None:
        area = getattr(self, "scroll_area", None)
        # ほかの窓 (MMD の画面など) の上では何もしない。動画の一覧とログは自分でスクロールする
        if area is None or not area.winfo_exists() or not area.contains(event.widget):
            return
        if isinstance(event.widget, (ttk.Treeview, tk.Text)):
            return
        # tkinter の知らない部品 (開いた Combobox の一覧など、Tk が中で作るもの) は名前の文字列で来る。
        # 一覧が自分でスクロールするので、後ろの設定の欄は動かさない
        if not isinstance(event.widget, tk.Misc):
            return
        area.scroll(event)

    # --- 動画リスト操作 ---
    # 追加のボタンの種類 → (ファイルを選ぶ画面の題名のキー, 種類の名前のキー, 拡張子)
    ADD_KINDS = {
        "video": ("dialog.select_videos_title", "dialog.video_files", "*.mp4 *.mkv *.avi *.mov *.webm"),
        "image": ("dialog.select_images_title", "dialog.image_files", "*.png *.jpg *.jpeg *.webp *.bmp"),
        "vox": ("dialog.select_vox_title", "dialog.vox_files", "*.vox"),
    }

    def _add_files(self, kind: str) -> None:
        """「動画を追加」「画像を追加」「立体 (.vox) を追加」。選ぶ画面には、その種類のファイルだけを出す。"""
        title, types, patterns = PackBuilderApp.ADD_KINDS[kind]
        paths = filedialog.askopenfilenames(
            title=self.tr(title),
            filetypes=[(self.tr(types), patterns), (self.tr("dialog.all_files"), "*.*")],
        )
        for path in paths:
            if Path(path).suffix.lower() == PMX_SUFFIX:
                # MMD は「MMD のダンスを追加」から (ダンスなどを一緒に選ぶ)
                self._add_mmd({"pmx": str(path)})
                continue
            self.add_video_path(path)

    def _add_from_url(self) -> None:
        """「URL から追加」: URL と権利の確認を聞いて取得し、映像があれば動画リストに足す。"""
        from gui_url import UrlImportDialog
        url_dir = Path(tempfile.gettempdir()) / URL_DOWNLOAD_DIR
        dialog = UrlImportDialog(self, self.tr, url_dir, probe=probe_downloaded_video)
        self.wait_window(dialog)
        if dialog.result is not None:
            import url_import
            path, keep = dialog.result
            self.add_downloaded_video(path, keep=keep, host=url_import.host_for_log(dialog.url_var.get()))

    def add_downloaded_video(self, path: Path, keep: bool, host: str) -> str:
        """取得したファイルを動画リストに足して覚える。ログには URL のホストだけを書く。"""
        self.url_downloads.append((Path(path), bool(keep)))
        video_id = self.add_video_path(path)
        self.messages.put(self.tr("url.added", name=Path(path).name, host=host))
        return video_id

    def cleanup_url_downloads(self) -> None:
        """「URL から追加」で取得し、残すにしなかったファイルを消す (画面を閉じるとき)。"""
        import url_import
        url_import.cleanup_downloads(self.url_downloads)
        self.url_downloads = [(p, keep) for p, keep in self.url_downloads if keep]

    def _add_mmd(self, initial: dict | None = None, iid: str | None = None) -> None:
        """「MMD のダンスを追加」の画面を開き、選んだものを動画リストに足す (iid があれば、その行を選び直す)。"""
        from gui_mmd import MmdDialog
        dialog = MmdDialog(self, self.tr, initial, tier=image_target_tier(self.image_tier_key),
                           priority=self.image_priority_key,
                           ffmpeg=get_ffmpeg_path())
        self.wait_window(dialog)
        if dialog.result is not None:
            self.apply_mmd_settings(dialog.result, iid)

    def apply_mmd_settings(self, settings: dict, iid: str | None = None) -> str:
        """「MMD のダンス」の画面で選んだもの (gui_mmd の設定) を、動画リストの行にする。動画 ID を返す。"""
        from gui_mmd import glass_settings
        model = str(Path(settings["pmx"]))
        self.mmd_motions[model] = settings["motion"]
        self.mmd_glass[model] = glass_settings(settings)
        if iid is not None and iid in self.video_tree.get_children():
            values = self._row(iid)
            self.video_tree.item(iid, values=(values[0], model, values[2], self._kind_label(model)))
            return values[0]
        return self.add_video_path(model)

    def _on_tree_double_click(self, event) -> None:
        iid = self.video_tree.identify_row(event.y)
        if not iid:
            return
        path = self._row(iid)[1]
        if Path(path).suffix.lower() != PMX_SUFFIX:
            return
        from gui_mmd import normalize_show
        glass = normalize_show(self.mmd_glass.get(path))
        initial = {"pmx": path, "motion": self.mmd_motions.get(path, ""), **glass}
        self._add_mmd(initial, iid)

    def _kind_label(self, path) -> str:
        """動画リストの「種類」の欄 (動画・画像・立体・MMD: 選んだ見せ方 (水槽・動画・ブロック))。"""
        suffix = Path(path).suffix.lower()
        if suffix == PMX_SUFFIX:
            from gui_mmd import kind_key
            glass = getattr(self, "mmd_glass", {}).get(str(Path(path)))
            return "MMD: " + " + ".join(self.tr(key) for key in kind_key(glass))
        if suffix == VOX_SUFFIX:
            return self.tr("kind.vox")
        if suffix in IMAGE_SUFFIXES:
            return self.tr("kind.image")
        return self.tr("kind.video")

    def _row(self, iid) -> list[str]:
        """動画リストの 1 行 (動画 ID・パス・サムネイルの秒) を文字列のまま返す。Treeview.item()["values"] は数字に見える
        文字列を数にしてしまい ("007" が 7、"123" が int)、同じ ID の確かめをすり抜けていた。"""
        return [str(v) for v in self.tk.splitlist(self.tk.call(self.video_tree, "item", iid, "-values"))]

    def _video_ids(self, exclude=None) -> list[str]:
        return [self._row(iid)[0] for iid in self.video_tree.get_children() if iid != exclude]

    def add_video_path(self, path: str | Path) -> str:
        """動画リストに 1 本足し、付けた動画 ID を返す (はじめてガイドからも使う)。"""
        p = Path(path)
        # ブラウザ版 (web/app.js) と同じ規則: 使えない文字の並びを _ 1 つにし、前後の _ を取る。何も残らなければ video
        # (日本語だけのファイル名が「______」になり、コマンドで打ちにくかった)
        # 長いファイル名は切る (動画 ID は MAX_ID_LENGTH 文字まで。_flat・_bg・番号を足しても収まるように。#186)
        video_id = shorten_id(re.sub(r"[^a-z0-9_]+", "_", p.stem.lower()).strip("_") or "video")
        existing_ids = self._video_ids()
        if video_id in existing_ids:
            suffix = 2
            while f"{video_id}_{suffix}" in existing_ids:
                suffix += 1
            video_id = f"{video_id}_{suffix}"
        self.video_tree.insert("", "end", values=(video_id, str(p), "0", self._kind_label(p)))
        # 最初の 1 本を選んでおく (「動画の縦横比に合わせる」がそのまま使える)
        if len(self.video_tree.get_children()) == 1:
            self.video_tree.selection_set(self.video_tree.get_children()[0])
        return video_id

    def _selected_row_path(self) -> Path | None:
        """字幕を付ける、選んでいる行のパス。何も選んでいない・MMD の行なら None。

        MMD の行の字幕は、作るときに読まない (作った一時的な .vox のパスで探すので、選んだ字幕に届かない) ので付けない。
        .vox の行は、作るときにその .vox のパスで字幕を読むので付けられる。
        前は下の _selected_video_path (選んでいなければ一覧の先頭) と同じ名前で、後ろの定義に隠れていたので、
        何も選ばずに「字幕を選ぶ」を押すと、一覧の先頭の動画に黙って付いていた。"""
        selected = self.video_tree.selection()
        if not selected:
            return None
        path = Path(self._row(selected[0])[1])
        return None if path.suffix.lower() == PMX_SUFFIX else path

    def _show_subtitle(self) -> None:
        """選んだ動画の字幕を、動画の一覧の下に出す。"""
        video = self._selected_row_path()
        if video is None:
            self.subtitle_var.set("")
            return
        path = subtitle_for(video, self.subtitle_choices)
        if path is None:
            key = "videos.subtitle_removed" if self.subtitle_choices.get(str(video), False) is None else "videos.subtitle_none"
            self.subtitle_var.set(self.tr(key))
        elif str(video) in self.subtitle_choices:
            self.subtitle_var.set(self.tr("videos.subtitle_chosen", name=path.name))
        else:
            self.subtitle_var.set(self.tr("videos.subtitle_auto", name=path.name))

    def _choose_subtitle(self) -> None:
        video = self._selected_row_path()
        if video is None:
            messagebox.showwarning(self.tr("warn.select_title"), self.tr("warn.select_subtitle"))
            return
        path = filedialog.askopenfilename(
            title=self.tr("dialog.subtitle_title"),
            filetypes=[(self.tr("dialog.subtitle_files"), "*.srt *.vtt"), (self.tr("dialog.all_files"), "*.*")],
        )
        if path:
            self.subtitle_choices[str(video)] = Path(path)
        self._show_subtitle()

    def _remove_subtitle(self) -> None:
        video = self._selected_row_path()
        if video is None:
            messagebox.showwarning(self.tr("warn.select_title"), self.tr("warn.select_subtitle"))
            return
        self.subtitle_choices[str(video)] = None
        self._show_subtitle()

    def _remove_selected(self) -> None:
        selected = self.video_tree.selection()
        if not selected:
            messagebox.showwarning(self.tr("warn.select_title"), self.tr("warn.select_remove"))
            return
        for iid in selected:
            self.video_tree.delete(iid)

    def _edit_video_id(self) -> None:
        selected = self.video_tree.selection()
        if not selected:
            messagebox.showwarning(self.tr("warn.select_title"), self.tr("warn.select_edit_id"))
            return
        iid = selected[0]
        values = self._row(iid)
        from tkinter import simpledialog
        new_id = simpledialog.askstring(
            self.tr("edit_id.title"), self.tr("edit_id.prompt", current=values[0]), initialvalue=values[0], parent=self
        )
        if new_id and new_id in self._video_ids(exclude=iid):
            messagebox.showerror(self.tr("edit_id.invalid_title"), self.tr("error.duplicate_id", id=new_id))
        elif new_id and re.fullmatch(r"[a-z0-9_]+", new_id):
            self.video_tree.item(iid, values=(new_id, *values[1:]))
        elif new_id:
            messagebox.showerror(self.tr("edit_id.invalid_title"), self.tr("edit_id.invalid"))

    def _edit_thumb_sec(self) -> None:
        selected = self.video_tree.selection()
        if not selected:
            messagebox.showwarning(self.tr("warn.select_title"), self.tr("warn.select_edit_thumb"))
            return
        iid = selected[0]
        values = self._row(iid)
        from tkinter import simpledialog
        new_sec = simpledialog.askstring(
            self.tr("edit_thumb.title"), self.tr("edit_thumb.prompt", current=values[2]), initialvalue=str(values[2]), parent=self
        )
        if new_sec is not None:
            try:
                float(new_sec)
                self.video_tree.item(iid, values=(values[0], values[1], new_sec, *values[3:]))
            except ValueError:
                messagebox.showerror(self.tr("edit_thumb.invalid_title"), self.tr("edit_thumb.invalid"))

    def _update_command_hint(self) -> None:
        if not hasattr(self, "command_hint") or not self.command_hint.winfo_exists():
            return
        namespace = self.namespace_var.get().strip() or self.tr("pack.namespace_placeholder")
        text = self.tr("pack.hint", ns=namespace)
        if shares_default_prefix(self.pack_name_var.get(), namespace):
            # パック名だけを変えると、ほかのアドオンと同じワールドで片方が動かない
            text += "\n" + self.tr("pack.shared_prefix", ns=namespace)
        self.command_hint.configure(text=text)

    def _apply_quality_preset(self) -> None:
        self.preset_key = self._preset_labels().get(self.quality_var.get(), self.preset_key)
        width, height, fps = QUALITY_PRESETS[self.preset_key]
        self.width_var.set(width)
        self.height_var.set(height)
        self.fps_var.set(fps)
        self._on_fps_changed()

    def _selected_video_path(self) -> str | None:
        """選択中の動画 (無ければ一覧の先頭から) のパス。.vox は縦横比の対象外。"""
        items = list(self.video_tree.selection()) or list(self.video_tree.get_children())
        for iid in items:
            path = str(self._row(iid)[1])
            if not path.lower().endswith((VOX_SUFFIX, PMX_SUFFIX)):
                return path
        return None

    def _fit_to_aspect(self) -> None:
        """動画の縦横比を読み、今の幅・高さの長い辺はそのままで黒帯の出ない大きさにする。"""
        path = self._selected_video_path()
        if path is None:
            messagebox.showwarning(self.tr("warn.select_title"), self.tr("warn.fit_aspect_no_video"))
            return
        size = probe_video_size(path)
        if size is None:
            messagebox.showerror(self.tr("error.probe_title"), self.tr("error.probe", path=path))
            return
        try:
            long_side = max(int(self.width_var.get()), int(self.height_var.get()))
        except (tk.TclError, ValueError):
            long_side = QUALITY_PRESETS[DEFAULT_PRESET][0]
        width, height = suggest_size(*size, long_side)
        self.width_var.set(width)
        self.height_var.set(height)
        self.messages.put(self.tr("settings.fit_aspect_done", src_w=size[0], src_h=size[1], width=width, height=height))

    def _update_load_hint(self) -> None:
        if not hasattr(self, "load_label") or not self.load_label.winfo_exists():
            return
        try:
            width, height = int(self.width_var.get()), int(self.height_var.get())
            fps = int(round(float(self.fps_var.get())))
            depth = int(self.depth_var.get())
        except (tk.TclError, ValueError):
            self.load_label.configure(text="")
            return
        mode = self._selected_values()[3]
        load = estimate_load(width, height, fps, mode, depth, self.anamorphic_var.get(),
                             bool(self.stage_background_var.get().strip()))
        self.load_label.configure(text=self.tr(
            "settings.load", blocks=f"{load['blocks_per_second']:,}", ms=f"{load['ms_per_tick']:.0f}",
            level=self.tr(f"load.{load['level']}"),
        ))

    def _on_fps_changed(self) -> None:
        """スライダーの値を 1〜20 の整数に丸めて表示する。"""
        try:
            fps = int(round(float(self.fps_var.get())))
        except (tk.TclError, ValueError):
            fps = 10
        fps = max(MIN_FPS, min(MAX_FPS, fps))
        if self.fps_var.get() != fps:
            self.fps_var.set(fps)
        if hasattr(self, "fps_label"):
            self.fps_label.configure(text=self.tr("settings.fps_value", fps=fps))
        self._update_load_hint()

    def _select_stage_background(self) -> None:
        path = filedialog.askopenfilename(
            title=self.tr("settings.stage_background"),
            filetypes=[(self.tr("dialog.video_files"), "*.mp4 *.mkv *.avi *.mov *.webm"), (self.tr("dialog.all_files"), "*.*")],
        )
        if path:
            self.stage_background_var.set(path)

    def _select_output(self) -> None:
        path = filedialog.asksaveasfilename(
            title=self.tr("dialog.save_title"),
            defaultextension=".mcaddon",
            filetypes=[("Minecraft Addon", "*.mcaddon")],
        )
        if path:
            self.output_var.set(path)

    def _start_build(self) -> None:
        video_entries = []
        for iid in self.video_tree.get_children():
            vals = self._row(iid)
            video_entries.append({
                "video_id": str(vals[0]),
                "file_path": str(vals[1]),
                "thumb_sec": str(vals[2]),
            })
            if str(vals[1]) in self.mmd_motions:
                video_entries[-1]["motion"] = self.mmd_motions[str(vals[1])]
            if str(vals[1]) in getattr(self, "mmd_glass", {}):
                video_entries[-1]["glass"] = self.mmd_glass[str(vals[1])]

        if not video_entries:
            messagebox.showerror(self.tr("error.no_videos_title"), self.tr("error.no_videos"))
            return

        output = Path(self.output_var.get().strip())
        if not output.name:
            messagebox.showerror(self.tr("error.no_output_title"), self.tr("error.no_output"))
            return
        if output.suffix.lower() != ".mcaddon":
            output = output.with_suffix(".mcaddon")
            self.output_var.set(str(output))

        for entry in video_entries:
            if not Path(entry["file_path"]).is_file():
                messagebox.showerror(self.tr("error.file_missing_title"), self.tr("error.file_missing", path=entry["file_path"]))
                return

        palette, dither_method, device, mode = self._selected_values()
        try:
            width = int(self.width_var.get())
            height = int(self.height_var.get())
            fps = int(round(float(self.fps_var.get())))
            # 奥行きは立体のときだけ使う (平面では欄が空でも作れる)
            depth = int(self.depth_var.get()) if mode in VOLUME_MODES else DEFAULT_DEPTH
            duration = float(self.duration_var.get()) if self.duration_var.get().strip() else None
            # キーフレームの間隔は変換の直前に読むので、ここで確かめる (空欄・負の値で、切り抜きなどの後に失敗していた)
            if int(self.keyframe_interval_var.get()) < 0:
                raise ValueError("keyframe")
        except (tk.TclError, ValueError):
            messagebox.showerror(self.tr("error.settings_title"), self.tr("error.settings"))
            return
        errors = validate_settings(width, height, fps, duration, mode, depth)
        if errors:
            text = "\n".join(self.tr(key, max_size=MAX_SCREEN_SIZE, min_fps=MIN_FPS, max_fps=MAX_FPS,
                                      max_depth=MAX_DEPTH, max_height=MAX_VOLUME_HEIGHT) for key in errors)
            messagebox.showerror(self.tr("error.settings_title"), text)
            return
        # 重い設定は、そのまま作るか確かめる (ゲームが重くなる・映像が遅れる)。ブロックを置く負荷なので、ブロックモードの
        # 動画を作るときだけ (MMD の人物だけのときにも、使わない幅・高さから聞いていた。v6.43.0 の総合テスト)
        block_videos = any(makes_block_video(entry) for entry in video_entries)
        load = estimate_load(width, height, fps, mode, depth, self.anamorphic_var.get(),
                             bool(self.stage_background_var.get().strip()))
        if block_videos and load["level"] == "heavy" and not messagebox.askyesno(
            self.tr("warn.heavy_title"), self.tr("warn.heavy", ms=f"{load['ms_per_tick']:.0f}")
        ):
            return
        # 高さが世界 (オーバーワールドは 384 ブロック) より大きい平面は、壁 (setup wall) に立てられない。床なら置ける
        if block_videos and mode == "screen" and height > WORLD_HEIGHT and not messagebox.askyesno(
            self.tr("warn.heavy_title"), self.tr("warn.too_tall", height=height, world=WORLD_HEIGHT)
        ):
            return

        pack_name = self.pack_name_var.get().strip()
        namespace = self.namespace_var.get().strip()
        problems = id_problems(planned_video_ids(video_entries, mode, self.anamorphic_var.get(),
                                                 self.stage_background_var.get().strip() or None,
                                                 self.pair_flat_var.get()))
        if problems:
            messagebox.showerror(self.tr("error.settings_title"),
                                 "\n".join(self.tr(key, ids=ids, max=MAX_ID_LENGTH) for key, ids in problems))
            return

        if not pack_name:
            messagebox.showerror(self.tr("error.pack_name_title"), self.tr("error.pack_name"))
            return
        # コマンドの名前 (/<接頭辞>:setup) に使える文字だけ。ブラウザ版と同じ (- や . では独自のコマンドが登録されない)
        if not re.fullmatch(r"[a-z0-9_]+", namespace) or namespace == "minecraft":
            messagebox.showerror(self.tr("error.namespace_title"), self.tr("error.namespace"))
            return
        # 長さは組み立て (check_names) でも見るが、それでは変換を全部終えてから止まる (#186)
        if len(namespace) > MAX_NAMESPACE_LENGTH:
            messagebox.showerror(self.tr("error.namespace_title"),
                                 self.tr("error.namespace_too_long", max=MAX_NAMESPACE_LENGTH))
            return

        self.building = True
        self.cancel_event.clear()
        self.building_previews = []
        self.building_output = output
        self.build_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.language_box.configure(state="disabled")
        self._guard_progress(self._start_progress, video_entries, width, height, fps, duration, palette, dither_method,
                             device, mode, depth)
        threading.Thread(
            target=self._build_pack,
            args=(video_entries, output, pack_name, namespace, width, height, fps, duration, palette, dither_method,
                  device, mode, depth, self._addon_language(), self.anamorphic_var.get(),
                  self.stage_background_var.get().strip() or None, self.mmd_extreme_var.get(), self.pair_flat_var.get(),
                  self.image_mode_var.get()),
            daemon=True,
        ).start()

    # --- 進み具合 (計算は build_progress.py、段階の一覧と文は gui_progress.py) ---
    def _progress_jobs(self, entries: list[dict], width: int, height: int, duration: float | None, mode: str,
                       depth: int) -> list[dict]:
        """作る動画の一覧を、gui_progress.plan の jobs にする (_build_pack と同じ分かれ方。長さはまだ入れない)。"""
        anamorphic, background = self.anamorphic_var.get(), self.stage_background_var.get().strip()
        jobs = []
        for entry in entries:
            suffix = Path(entry["file_path"]).suffix.lower()
            kind = ("mmd" if suffix == PMX_SUFFIX else "vox" if suffix == VOX_SUFFIX
                    else "still" if suffix in IMAGE_SUFFIXES else "video")
            job = {"id": entry["video_id"], "kind": kind, "path": entry["file_path"], "motion": entry.get("motion"),
                   "seconds": None, "block": makes_block_video(entry), "width": width, "height": height,
                   "mode": "vox" if kind in ("mmd", "vox") else mode, "depth": depth, "anamorphic": anamorphic}
            if kind in ("mmd", "vox"):
                if kind == "mmd":
                    figure = min(height, mmd_height_limit(anamorphic, self.mmd_extreme_var.get()))
                    # 人物の立体の大きさは踊りを計算するまで分からないので、高さから見込む (幅と奥行きは高さの約 0.7 倍)
                    job.update(size=f"h{figure}", cells=round(figure ** 3 * 0.5))
                    show = normalize_show(entry.get("glass"))
                    job["song"] = show.get("audio") if entry.get("glass") else None
                    used = "gpu" if show.get("gpu_fast") else "cpu"
                    job["pose"] = f"{show.get('physics', 'standard')}:{used}"
                    if entry.get("glass") and show["rendered"]:
                        from mvcodec.mmd_video import RENDER_PRESETS
                        preset = show.get("render_preset", "standard")
                        *size, fps = RENDER_PRESETS[preset]
                        frames = max(1, round(float(show.get("clip_seconds", 15.0)) * fps))
                        # 姿勢は、見せ場の前も踊りの初めから計算する
                        job.update(clip_frames=frames, clip=preset, clip_size=tuple(size), clip_device=used,
                                   clip_poses=round(float(show.get("clip_start", 0.0)) * fps) + frames + 1)
                    if entry.get("glass") and show["figure"]:
                        job["figure"] = str(show.get("detail"))
            else:
                if anamorphic and mode != "screen":
                    job["width"], job["height"] = stage_figure_size(width, height)
                # 人物を切り抜く表示モードは音声の前、色を選ぶためだけなら音声の後 (_palette_weight_mask) に人物を探す
                job["person_late"] = mode not in PERSON_MODES
                job["person"] = PERSON_MODES.get(mode) or ("photo" if self.palette_ai_var.get() else None)
                job["flat"] = self.pair_flat_var.get() and mode != "screen"
                job["flat_size"] = (width, height)
            if anamorphic and job["mode"] != "screen" and (background or mode in PERSON_MODES):
                geometry = stage_geometry(job["width"], job["height"], depth)
                job["background"] = {"path": background or entry["file_path"], "seconds": None,
                                     "width": geometry["stageWidth"], "height": geometry["wallHeight"]}
            jobs.append(job)
        return jobs

    def _progress_plan(self, jobs: list[dict], options: dict, duration: float | None, ffmpeg: str | None,
                       measure: bool) -> list[dict]:
        """段階の一覧。measure なら、ファイルの長さを調べて量も入れる (時間がかかるので、画面とは別のスレッドで呼ぶ)。"""
        def seconds_of(path):
            length = truncation.probe_duration(path, ffmpeg or "ffmpeg") if path else None
            return length if length is None or duration is None else min(length, duration)

        if measure:
            jobs = [dict(job) for job in jobs]
            for job in jobs:
                if job["kind"] == "video":
                    job["seconds"] = seconds_of(job["path"])
                elif job["kind"] == "mmd":
                    length = gui_progress.vmd_seconds(job["motion"]) if job["motion"] else None
                    job["seconds"] = length if length is None or duration is None else min(length, duration)
                    if job.get("figure"):
                        # 人物は、作る長さの設定に関係なく、曲 (無ければ踊り) の終わりまで動く
                        song = truncation.probe_duration(job["song"], ffmpeg or "ffmpeg") if job.get("song") else None
                        job["figure_seconds"] = song or length or 0.0
                elif job["kind"] == "vox":
                    info = gui_progress.vox_info(job["path"])
                    if info:
                        job.update(frames=info[0], size="x".join(map(str, info[1])),
                                   cells=info[1][0] * info[1][1] * info[1][2])
                if job.get("background"):
                    job["background"] = {**job["background"], "seconds": seconds_of(job["background"]["path"])}
        return gui_progress.plan(jobs, {**options, "image": self._progress_image(jobs, options, duration)})

    def _progress_image(self, jobs: list[dict], options: dict, duration: float | None) -> dict | None:
        """画像モードの段階の量 (_build_image_pack と同じ大きさ・fps・予算)。普通の動画も描いた見せ場も無ければ None。"""
        sources = [job.get("seconds") for job in jobs if job["kind"] == "video" and options["image_mode"]]
        clips = [job for job in jobs if job.get("clip_frames")]
        if not sources and not clips:
            return None
        lengths = [seconds for seconds in sources if seconds is not None]   # 読めない動画は数えない
        width, height = image_mode_size(*options["size"])
        fps, tier, priority = IMAGE_MODE_FPS, options["image_tier"], options["image_priority"]
        rounds = 2 if tier == BOTH_TIERS and not any(job.get("figure") for job in jobs) else 1
        frames = sum(job["clip_frames"] for job in clips)
        if sources and not lengths:
            frames = None
        elif sources:
            from image_mode import budget
            plan = budget.plan(lengths, width, height, fps,
                               "smooth" if rounds == 2 else priority, image_target_tier(tier))
            width, height = plan["width"], plan["height"]
            frames += sum(max(1, int(seconds * plan["fps"])) for seconds in plan["seconds"])
        return {"width": width, "height": height, "frames": frames, "rounds": rounds, "method": options["image_method"],
                "optimize": ":best" in options["image_method"]}

    def _guard_progress(self, action, *args) -> None:
        """進み具合の処理を呼ぶ。失敗しても作るのは止めず、進み具合だけをやめて、理由をログに出す。"""
        try:
            action(*args)
        except Exception as error:  # noqa: BLE001 (表示のための計算で、作る処理や画面の更新を止めない)
            self.build_progress = self.progress_notes = None
            self._append_log(self.tr("progress.unavailable", error=f"{type(error).__name__}: {error}"))

    def _start_progress(self, entries: list[dict], width: int, height: int, fps: int, duration: float | None, palette: str,
                        dither: str, device: str, mode: str, depth: int) -> None:
        """作り始めるときの進み具合の用意。長さは別のスレッドで調べ、分かったら量を入れる (作るのを待たせない)。"""
        self.build_number += 1
        extra = "".join(mark for on, mark in (
            (self.flat_areas_var.get(), ":flat"), (self.palette_speed_var.get(), ":speed"),
            (not self.perceptual_var.get(), ":raw"), (self.palette_ai_var.get(), ":ai")) if on)
        options = {"fps": fps, "palette": palette, "dither": dither, "flat_dither": flat_pair_dither(dither), "device": device,
                   "extra": extra, "size": (width, height), "image_mode": self.image_mode_var.get(),
                   "image_tier": self.image_tier_key, "image_priority": self.image_priority_key,
                   "image_method": ":".join([self.image_priority_key, "jpeg" if self.image_jpeg_var.get() else "png",
                                             *(["best"] if self.image_png_optimize_var.get() else []),
                                             *(["near"] if self.image_dedup_var.get() else [])])}
        jobs = self._progress_jobs(entries, width, height, duration, mode, depth)
        notes = gui_progress.Reporter(self.messages.put, self.build_number)
        self.progress_notes = notes
        self.build_progress = build_progress.BuildProgress(
            self._progress_plan(jobs, options, duration, None, measure=False),
            self.settings.get(gui_progress.HISTORY_SETTING), time.monotonic(), len(entries))
        ffmpeg = get_ffmpeg_path()

        def measure() -> None:
            for stage in self._progress_plan(jobs, options, duration, ffmpeg, measure=True):
                notes.update(stage)

        threading.Thread(target=measure, daemon=True).start()
        self.progress.configure(mode="indeterminate", value=0)
        self.progress.start(12)
        self._show_progress()

    def _show_progress(self) -> None:
        """今の進み具合を、メインの画面とウィザードに出す (1 秒ごと。_drain_messages と同じメインスレッド)。"""
        if self.build_progress is None:
            return
        snapshot = self.build_progress.tick(time.monotonic())
        # 失敗・中止したら、バーも空にする
        percent = 0 if snapshot["state"] == "stopped" else snapshot["percent"]
        if percent is not None:
            self.progress.stop()
            self.progress.configure(mode="determinate", value=percent)
        stage, status = gui_progress.texts(self.tr, snapshot)
        self.progress_stage.configure(text=stage)
        self.progress_status.configure(text=status)
        if self.wizard is not None:
            self.wizard.show_progress(percent, stage, status)
        if snapshot["state"] in ("calculating", "running"):
            self.after(1000, self._tick_progress, self.build_number)

    def _tick_progress(self, number: int) -> None:
        if number == self.build_number and self.building:
            self._guard_progress(self._show_progress)

    def _finish_progress(self, done: bool) -> None:
        """作り終えた (done)・失敗した・止めた。終わった段階の時間を履歴に残す。"""
        self.progress.stop()
        progress, self.progress_notes = self.build_progress, None
        if progress is None:
            return
        now = time.monotonic()
        if done:
            progress.finish(now)
        else:
            progress.stop(now)
        self._show_progress()
        self.build_progress = None
        history = build_progress.add_records(self.settings.get(gui_progress.HISTORY_SETTING), progress.records())
        self.settings[gui_progress.HISTORY_SETTING] = history
        save_settings(self.settings)

    def _progress_event(self, event: gui_progress.ProgressEvent) -> None:
        """作るスレッドからの知らせ。前の作成の、遅れて届いた知らせは捨てる。"""
        if event.build == self.build_number and self.build_progress is not None:
            getattr(self.build_progress, event.op)(*event.args)

    def _flat_areas_args(self) -> list[str]:
        """「平らな面のムラを減らす」を選んでいれば convert.py に足す引数 (選んでいなければ何も足さず、今までと同じ出力)。"""
        variable = getattr(self, "flat_areas_var", None)
        return ["--flat-areas", FLAT_AREAS_CHOICE] if variable is not None and variable.get() else []

    def _palette_priority_args(self) -> list[str]:
        """「自動パレットを速く計算する」を選んでいれば convert.py に足す引数 (選んでいなければ何も足さず、今までと同じ出力)。"""
        variable = getattr(self, "palette_speed_var", None)
        return ["--palette-priority", "speed"] if variable is not None and variable.get() else []

    def _mmd_to_vox(self, model: Path, motion: str | None, output: Path, height: int, fps: float,
                    duration: float | None) -> Path:
        """MMD のモデル (.pmx) と踊り (.vmd) から、立体のアニメ (.vox) を作る (mvcodec/mmd.py)。"""
        from mvcodec.mmd import mmd_to_vox
        if not motion or not Path(motion).is_file():
            raise RuntimeError(self.tr("build.mmd_no_motion", path=model))
        if Path(motion).suffix.lower() == ".bvh":
            from mvcodec import bvh
            motion = str(bvh.ensure_vmd(motion, model, output.parent, log=lambda text: self.messages.put("  " + text)))
        self.messages.put(self.tr("build.mmd", height=height))
        notes = gui_progress.reporter_of(self)
        notes.begin("mmd")

        def progress(done, total):
            notes.report("mmd", done, total)
            if done % 50 == 0 or done == total:
                self.messages.put(self.tr("build.mmd_progress", done=done, total=total))

        mmd_to_vox(model, motion, output, height=height, fps=fps, duration=duration, progress=progress,
                   voxel_progress=lambda done, total: notes.report("mmd_voxels", done, total))
        notes.end("mmd_voxels")
        return output

    def _palette_weight_mask(self, video, video_id, mask_video, is_vox, palette, temp, width, height, fps, duration,
                             ffmpeg):
        """「人物の色を優先する (AI)」のときの、人物の範囲の動画。人物を切り抜く表示モードなら、その切り抜きを使い回す。
        切り抜きに失敗しても止めずに、ログに書いて今のパレットの選び方で続ける (モデルが無い・メモリが足りないなど)。"""
        variable = getattr(self, "palette_ai_var", None)
        if variable is None or not variable.get() or palette != "auto" or is_vox:
            return None
        if mask_video:
            return mask_video
        try:
            mask, _background = self._split_person(video, temp / f"palette_person_{video_id}", width, height, fps,
                                                   duration, ffmpeg, "photo")
            return mask
        except Exception as error:  # noqa: BLE001 (どの失敗でも、色の選び方を今のままにして続ける)
            self.messages.put(self.tr("build.palette_ai_failed", error=str(error)[:200]))
            return None

    def _split_person(self, video: Path, work: Path, width: int, height: int, fps: float, duration: float | None,
                      ffmpeg: str, model: str = "photo") -> tuple[Path, Path]:
        """動画から人物を AI で切り抜き、(人物の範囲の動画, 人物を消した背景の動画) を作る (mvcodec/person.py)。
        model は "photo" (実写向き) か "anime" (アニメ・イラスト向き)。

        切り抜きは別のプロセスで行う (AI のモデルは GPU のメモリと RAM を大きく使い、同じプロセスだと作り終わっても
        解放されない。メモリ不足で落ちても GUI は止まらない)。空きメモリから一番重い段階を選び、メモリ不足で止まったら
        軽い段階でやり直す (mvcodec/person.py の profile_ladder)。入力の動画を読めない (終了コード 4) ときは、軽い段階にしても
        直らないので、やり直さずにその理由を知らせる。モデルをダウンロードできない (終了コード 5) ときは、アニメ向けなら
        gpu・cpu を飛ばして photo の段階 (別のモデル。写真向けの DeepLab) で続け、photo の段階でもだめなら理由を知らせる。

        子プロセスの出力すべてと統計は、ログのファイル (new_person_log。やり直した分も続けて 1 つ) に書く。全部の段階でだめなら、
        そのログの場所を失敗の知らせに書く。"""
        from mvcodec.person import EXIT_INPUT_ERROR, EXIT_MODEL_ERROR, EXIT_OUT_OF_MEMORY, profile_ladder
        from mvcodec.resources import GIB, gpu_memory, system_memory

        self.messages.put(self.tr("build.person_anime" if model == "anime" else "build.person"))
        notes = gui_progress.reporter_of(self)
        notes.begin("person_start")   # 最初の「済んだコマ」の知らせで "person" に移る
        ram, vram = system_memory(), gpu_memory()
        ladder = profile_ladder(model, ram and ram[1], vram and vram[1])
        self.messages.put(self.tr(
            "build.memory_check", ram=f"{ram[1] / GIB:.1f}" if ram else "?", vram=f"{vram[1] / GIB:.1f}" if vram else "?",
            profile=self.tr(f"profile.{ladder[0]}")))
        work.mkdir(parents=True, exist_ok=True)
        mask, background = work / "mask.mp4", work / "background.mp4"
        # 子プロセスの出力すべてと統計を、やり直した分も続けて 1 つのログに書く (失敗の知らせにその場所を出す)
        log = self.person_log = new_person_log()
        with open_log(log) as write_log:
            write_log(f"{datetime.now():%Y-%m-%d %H:%M:%S} person cutout ({model}): {video}")
        why = "auto"   # 段階を選んだ理由 (最初は空きメモリから。やり直しはその前の段階がどうなったか)
        # 測った空きメモリは子プロセスに渡す (子で測り直すと、VRAM は約 2.6 秒かかる)。測れなかった (-1) ときも測り直さない
        free = ["--free-ram", str(ram[1] if ram else -1), "--free-vram", str(vram[1] if vram else -1)]
        step = 0
        while step < len(ladder):
            profile = ladder[step]
            argv = [str(video), str(mask), str(background), "--fps", str(fps), "--ffmpeg", ffmpeg,
                    "--model", model, "--profile", profile, "--profile-reason", why, *free]
            if duration is not None:
                argv += ["--duration", str(duration)]
            if log is not None:   # 統計はログのフォルダにも書く (標準出力を読めなくても残る)
                argv += ["--stats", str(log.parent)]
            code, output = self._person_process(argv)
            if code == 0:
                notes.end("person")
                return mask, background
            if "No module named" in output or "ImportError" in output:
                key = "build.person_anime_missing" if model == "anime" else "build.person_missing"
                raise RuntimeError(self.tr(key, error=output.strip().splitlines()[-1] if output.strip() else code))
            if code in (EXIT_INPUT_ERROR, EXIT_MODEL_ERROR):
                key = "build.person_input_error" if code == EXIT_INPUT_ERROR else "build.person_model_error"
                prefix = "input error: " if code == EXIT_INPUT_ERROR else "model error: "
                lines = [line for line in output.splitlines() if line.startswith(prefix)]
                detail = lines[-1][len(prefix):] if lines else output.strip()[-400:]
                if code == EXIT_MODEL_ERROR and model == "anime" and profile != "photo" and "photo" in ladder:
                    # アニメ向けのモデル (Hugging Face) を取得できなくても、photo の段階は別のモデル (写真向け) なので動く
                    step, why = ladder.index("photo"), "retry_model"
                    self.messages.put(self.tr("build.person_retry_model", detail=detail))
                    continue
                raise RuntimeError(self.tr(key, detail=detail))
            if step + 1 < len(ladder):
                reason = "memory" if code == EXIT_OUT_OF_MEMORY else "crash"
                why = f"retry_{reason}"
                self.messages.put(self.tr(f"build.person_retry_{reason}", profile=self.tr(f"profile.{ladder[step + 1]}")))
            step += 1
        raise RuntimeError(self.tr("build.person_failed", detail=output.strip()[-400:], log=log if log is not None else "-"))

    def _person_process(self, argv: list[str]) -> tuple[int, str]:
        """人物の切り抜きを別のプロセスで行い、(終了コード, 出力の最後の部分) を返す。進み具合を処理ログへ流す。

        出力はすべて person_log (_split_person が作る) に書く。子プロセスが最後に出す「stats <JSON>」の行は、そのまま
        流さずに、終了コード 0 のとき 1〜2 行のまとめと (条件に当てはまれば) 注意にして流す (person_summary_lines)。"""
        command = [*person_command(), *argv]
        _check_cancel(self)
        self.messages.put("$ " + subprocess.list2cmdline(command))
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", **subprocess_kwargs(),
        )
        _track(self, process)
        tail: list[str] = []
        last_download = -1
        stats = None
        log = getattr(self, "person_log", None)
        with open_log(log) as write_log:
            write_log("$ " + subprocess.list2cmdline(command))
            for raw in process.stdout:
                write_log(raw.rstrip("\r\n"))
                line = raw.strip()
                if not line:
                    continue
                words = line.split()
                if line.startswith("stats {"):   # 統計の JSON (1 行。文字列の中に空白がある)
                    try:
                        stats = json.loads(line[len("stats "):])
                        continue
                    except ValueError:
                        pass
                tail = (tail + [line])[-30:]
                if len(words) == 2 and words[1] == "frames" and words[0].isdigit():
                    gui_progress.reporter_of(self).report("person", int(words[0]))
                    if int(words[0]) % 50 == 0:
                        self.messages.put(self.tr("build.person_progress", count=int(words[0])))
                elif len(words) == 3 and words[0] == "download" and words[1].isdigit() and words[2].isdigit():
                    done, total = int(words[1]) >> 20, int(words[2]) >> 20
                    if done // 16 != last_download or done == total:
                        last_download = done // 16
                        self.messages.put(self.tr("build.model_download", done=done, total=total))
                elif words[0] == "profile":
                    self.messages.put(self.tr("build.person_profile", profile=self.tr(f"profile.{words[1]}")))
                elif words[0] == "sources":
                    pass   # まとめに入る (ログには書いた)
                elif "W:onnxruntime" not in line:
                    self.messages.put("  " + line)
            code = process.wait()
            _untrack(self, process)
            write_log(f"exit code {code}")
        _check_cancel(self)
        if code == 0 and isinstance(stats, dict):
            for text in person_summary_lines(self.tr, stats, log):
                self.messages.put(text)
        return code, "\n".join(tail)

    def _extract_audio(self, ffmpeg: str, video: Path, sounds_dir: Path,
                       duration: float | None = None) -> list[tuple[int, str, bytes]]:
        """音声を AUDIO_CHUNK_SECONDS 秒ごとの .ogg (44.1kHz ステレオ) に切り出す。無音の動画やエラーなら []。
        duration (長さの指定) があれば、音声もその秒数で切る (切らないと、映像が終わった後も最後のチャンクの残りが鳴り、
        使わない音声がアドオンに入る)。"""
        sounds_dir.mkdir(parents=True, exist_ok=True)
        gui_progress.reporter_of(self).begin("audio")
        # 音声の無い動画は、切り出しを試さずに知らせる (試すと ffmpeg が失敗し、「終了コード 4294967274」と出ていた)
        if has_audio_stream(ffmpeg, video) is False:
            self.messages.put(self.tr("build.no_audio"))
            return []
        self.messages.put(self.tr("build.audio", sec=AUDIO_CHUNK_SECONDS))
        try:
            self._run([
                ffmpeg, "-y", "-i", str(video), *(["-t", f"{duration:g}"] if duration else []),
                "-f", "segment", "-segment_time", str(AUDIO_CHUNK_SECONDS),
                "-vn", "-acodec", "libvorbis",
                "-ar", "44100", "-ac", "2", "-q:a", "3",
                str(sounds_dir / "chunk_%d.ogg")
            ])
        except Exception as e:
            self.messages.put(self.tr("build.audio_skipped", error=e))
            self.messages.put(self.tr("hint.audio"))
        chunks = [(int(f.stem.split("_")[1]), f) for f in sounds_dir.glob("chunk_*.ogg")]
        # 長さがチャンクのちょうど倍数だと、-t で切っても数 ms だけのチャンクが 1 つ増えることがある。終わりより後のものは入れない
        if duration:
            chunks = [(n, f) for n, f in chunks if n * AUDIO_CHUNK_SECONDS < duration - 0.05]
        return [(n, "ogg", f.read_bytes()) for n, f in chunks]

    def _convert_stage_background(
        self, source: Path, background_id: str, figure_js: str, temp: Path, ffmpeg: str, fps: float, palette: str,
        dither_method: str, device: str, duration: float | None,
    ) -> dict:
        """だまし絵の背景の映像を、後ろの壁と同じ大きさの平面の動画に変換する (画面を埋めるように切り取る)。"""
        if not source.is_file():
            raise RuntimeError(self.tr("build.missing_file", path=source))
        dims = frame_data_dims(figure_js)
        geom = stage_geometry(dims["width"], dims["height"], dims["depth"])
        self.messages.put(self.tr("build.stage_background", width=geom["stageWidth"], height=geom["wallHeight"]))
        notes = gui_progress.reporter_of(self)
        with notes.part("bg."):
            sounds = self._extract_audio(ffmpeg, source, temp / "sounds" / background_id, duration)
        output = temp / f"frames_{background_id}.js"
        argv = build_converter_args(
            source, output, ffmpeg, geom["stageWidth"], geom["wallHeight"], fps, palette, dither_method,
            self.keyframe_interval_var.get(), device, self.perceptual_var.get(), duration, self.tr.language,
        )
        with notes.part("bg."), notes.converter():
            self._run([*converter_command(), *argv, *PackBuilderApp._flat_areas_args(self),
                       *PackBuilderApp._palette_priority_args(self), "--fit", "cover"])
        return {"id": background_id, "title": source.stem, "frames_js": output.read_text(encoding="utf-8"),
                "thumbnail": None, "sounds": sounds, "hidden": True}

    def _run(self, command: list[str]) -> None:
        _check_cancel(self)
        self.messages.put("$ " + subprocess.list2cmdline(command))
        # 変換 (convert.py) のときだけ、進み具合の機械用の行も頼む (環境変数なので、ログに出るコマンドは今までと同じ)
        notes = gui_progress.reporter_of(self)
        environment = {"env": {**os.environ, gui_progress.STAGE_ENV: "1"}} if notes.converting else {}
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", **subprocess_kwargs(), **environment,
        )
        _track(self, process)
        try:
            assert process.stdout is not None
            for line in process.stdout:
                if notes.converting and notes.converter_line(line):
                    continue
                self.messages.put(line.rstrip())
            process.wait()
        finally:
            _untrack(self, process)
        _check_cancel(self)
        if process.returncode != 0:
            raise RuntimeError(self.tr("build.cmd_failed", code=signed_exit_code(process.returncode)))

    def _build_pack(
        self, video_entries: list[dict], output: Path, pack_name: str, namespace: str,
        width: int, height: int, fps: float, duration: float | None, palette: str, dither_method: str,
        device: str, mode: str = DEFAULT_MODE, depth: int = DEFAULT_DEPTH, addon_language: str | None = None,
        anamorphic: bool = False, stage_background: str | None = None, mmd_extreme: bool = False,
        pair_flat: bool = False, image_mode: bool = False,
    ) -> None:
        self.building_exports = []
        self.image_failure = None    # 画像モードのアドオンを作れなかった理由 (_build_image_pack)
        notes = gui_progress.reporter_of(self)
        try:
            ffmpeg = get_ffmpeg_path()
            if not ffmpeg:
                raise RuntimeError(self.tr("build.ffmpeg_missing"))
            required_files = [MANIFEST, MAIN_SCRIPT, CODEC_SCRIPT]
            if not getattr(sys, "frozen", False):
                required_files.append(CONVERTER)
            for required in required_files:
                if not required.is_file():
                    raise RuntimeError(self.tr("build.missing_file", path=required))

            with work_dir("block-video-player-") as temp_dir:
                temp = Path(temp_dir)
                videos = []
                total_videos = len(video_entries)
                failures = []
                for vi, entry in enumerate(video_entries, 1):
                    _check_cancel(self)
                    video_id = entry["video_id"]
                    notes.video = str(video_id)
                    checkpoint = len(videos)
                    try:
                        video = Path(entry["file_path"])
                        video_id = entry["video_id"]
                        thumb_sec = entry["thumb_sec"]

                        self.messages.put(self.tr("build.processing", index=vi, total=total_videos, id=video_id))

                        generated_data = temp / f"frames_{video_id}.js"
                        thumbnail = temp / f"thumb_{video_id}.png"

                        glass = entry.get("glass")
                        if not makes_block_video(entry):
                            # MMD は画像モードの人物が主。ブロックモードの立体は、選んだときだけ作る
                            self.messages.put(self.tr("build.mmd_image_only", id=video_id))
                            continue
                        # MMD で選んだ曲。立体にした後の .vox には音声が無いので、ここで覚えておく
                        mmd_song = (normalize_show(glass).get("audio")
                                    if video.suffix.lower() == PMX_SUFFIX and glass else None)
                        if video.suffix.lower() == PMX_SUFFIX:
                            # MMD: モデルと踊りから立体のアニメ (.vox) を作り、あとは .vox と同じに変換する
                            on_stage = entry.get("anamorphic", anamorphic)
                            extreme = entry.get("mmd_extreme", mmd_extreme)
                            mmd_height = min(height, mmd_height_limit(on_stage, extreme))
                            if extreme and on_stage:
                                self.messages.put(self.tr("build.mmd_extreme_stage", height=mmd_height,
                                                          ms=f"{mmd_stage_frame_ms(mmd_height):.0f}",
                                                          fps=mmd_stage_max_fps(mmd_height)))
                            elif extreme:
                                self.messages.put(self.tr("build.mmd_extreme", height=mmd_height))
                            video = self._mmd_to_vox(video, entry.get("motion"), temp / f"mmd_{video_id}.vox",
                                                     mmd_height, fps, duration)
                        is_vox = video.suffix.lower() == VOX_SUFFIX
                        # サムネイル生成 (.vox は立体を正面から見た画像)
                        notes.begin("thumbnail")
                        if is_vox:
                            self.messages.put(self.tr("build.vox_preview"))
                            write_vox_thumbnail(video, thumbnail, palette=palette)
                        else:
                            self.messages.put(self.tr("build.thumbnail", sec=thumb_sec))
                            self._run([
                                ffmpeg, "-y", "-ss", str(thumb_sec), "-i", str(video), "-frames:v", "1", "-update", "1",
                                "-vf", "scale=256:256:force_original_aspect_ratio=decrease,pad=256:256:(ow-iw)/2:(oh-ih)/2:black",
                                str(thumbnail),
                            ])
                        if not thumbnail.is_file() or thumbnail.stat().st_size == 0:
                            raise RuntimeError(self.tr("build.thumbnail_failed", id=video_id))

                        # だまし絵と背景の映像は、動画ごとの指定 (サンプルを作るスクリプト用) があればそれを使う
                        video_anamorphic = entry.get("anamorphic", anamorphic)
                        video_background = entry.get("stage_background", stage_background)

                        # だまし絵にする、動画から作る立体は縮める (舞台と背景の映像が立体に比例して広がり、重くなる)
                        video_width, video_height = width, height
                        if video_anamorphic and mode != "screen" and not is_vox:
                            video_width, video_height = stage_figure_size(width, height)
                            if (video_width, video_height) != (width, height):
                                self.messages.put(self.tr("build.stage_size", width=video_width, height=video_height,
                                                          max=STAGE_MAX_SIDE))
                        # 人物を切り抜く: 人物の範囲の動画を立体の形に使い、だまし絵なら人物を消した映像を背景にする
                        mask_video = None
                        if mode in PERSON_MODES and not is_vox:
                            mask_video, person_background = self._split_person(
                                video, temp / f"person_{video_id}", video_width, video_height, fps, duration, ffmpeg,
                                PERSON_MODES[mode])
                            if video_anamorphic and not video_background:
                                video_background = str(person_background)
                        # だまし絵の背景の映像 (立体のときだけ。人物の動画 ID + "_bg" の、一覧に出さない平面の動画にする)
                        three_d = is_vox or mode != "screen"
                        background_id = f"{video_id}_bg" if video_anamorphic and three_d and video_background else None
                        # 背景の映像があれば、その音声を鳴らす (人物の動画の音声は入れない)
                        sounds = [] if is_vox or background_id else self._extract_audio(
                            ffmpeg, video, temp / "sounds" / video_id, duration)

                        # ブロックデータ変換
                        self.messages.put(self.tr("build.converting"))
                        argv = build_converter_args(
                            video, generated_data, ffmpeg, video_width, video_height, fps, palette, dither_method,
                            self.keyframe_interval_var.get(), device, self.perceptual_var.get(), duration,
                            self.tr.language, mode, depth, video_anamorphic,
                        )
                        argv += PackBuilderApp._flat_areas_args(self) + PackBuilderApp._palette_priority_args(self)
                        if background_id:
                            argv += ["--stage-background", background_id]
                        if mask_video:
                            argv += ["--mask-video", str(mask_video)]
                        weight_mask = PackBuilderApp._palette_weight_mask(self, video, video_id, mask_video, is_vox, palette, temp,
                                                                video_width, video_height, fps, duration, ffmpeg)
                        if weight_mask:
                            argv += ["--palette-weight-mask", str(weight_mask), "--palette-weight", str(PALETTE_AI_WEIGHT)]
                        with notes.converter():
                            self._run([*converter_command(), *argv])
                        frames_js = generated_data.read_text(encoding="utf-8")
                        if mmd_song and not background_id:
                            # MMD の人形にも選んだ曲を入れる (以前は音声無しだった: 実機 2026-12-01)。人形の長さで切る
                            dims = frame_data_dims(frames_js)
                            length = dims["frame_count"] / fps if dims.get("frame_count") and fps else duration
                            sounds = self._extract_audio(ffmpeg, Path(mmd_song), temp / "sounds" / video_id, length)
                        if sounds:
                            dims = frame_data_dims(frames_js)
                            if dims.get("frame_count") and fps:
                                chunk_files = sorted((temp / "sounds" / video_id).glob("chunk_*.ogg"),
                                                     key=lambda f: int(f.stem.split("_")[1]))
                                truncation.check_audio_length(
                                    truncation.audio_seconds(chunk_files, AUDIO_CHUNK_SECONDS, ffmpeg),
                                    dims["frame_count"] / fps, lambda text: self.messages.put("  " + text))
                        # 立体版と平面版をセットにする (動画・画像を立体にするときだけ。.vox と MMD には元の平面の映像が無い)
                        pair = pair_flat and mode != "screen" and not is_vox
                        videos.append({
                            "id": video_id, "title": PAIR_TITLE_3D.format(title=video.stem) if pair else video.stem,
                            "frames_js": frames_js, "thumbnail": thumbnail.read_bytes(), "sounds": sounds,
                            "width": video_width, "height": video_height,
                            # 字幕 (同じ名前の .srt・.vtt か、選んだもの)。平面版はゲームの中で subtitles_from (立体版) の字幕を使う
                            "subtitles": read_subtitles_for(video, getattr(self, "subtitle_choices", {}),
                                                            lambda text: self.messages.put("  " + text)),
                        })
                        if pair:
                            flat_id = f"{video_id}{FLAT_PAIR_SUFFIX}"
                            self.messages.put(self.tr("build.pair_flat", id=flat_id))
                            flat_data = temp / f"frames_{flat_id}.js"
                            with notes.part("flat."), notes.converter():
                                self._run([*converter_command(), *build_converter_args(
                                    video, flat_data, ffmpeg, width, height, fps, palette, flat_pair_dither(dither_method),
                                    self.keyframe_interval_var.get(), device, self.perceptual_var.get(), duration,
                                    self.tr.language, "screen", depth, False,
                                ), *PackBuilderApp._flat_areas_args(self),
                                    *PackBuilderApp._palette_priority_args(self)])
                            # 音声は立体版 (だまし絵なら背景の映像) のものを鳴らし、2 回入れない
                            videos.append({
                                "id": flat_id, "title": PAIR_TITLE_2D.format(title=video.stem),
                                "frames_js": flat_data.read_text(encoding="utf-8"), "thumbnail": thumbnail.read_bytes(),
                                "sounds": [], "audio_from": background_id or video_id, "subtitles_from": video_id,
                                "width": width, "height": height,
                            })
                        if background_id:
                            videos.append(self._convert_stage_background(
                                Path(video_background), background_id, frames_js, temp, ffmpeg, fps, palette,
                                dither_method, device, duration,
                            ))
                    except BuildCancelled:
                        raise
                    except Exception as failure:  # noqa: BLE001 (1 本の失敗で、ほかの動画を捨てない。#197)
                        del videos[checkpoint:]
                        failures.append((video_id, failure))
                        notes.drop(vi)
                        self.messages.put(self.tr("build.video_failed", id=video_id, error=str(failure)))
                if failures and not videos:
                    # 全部だめなら、最初の失敗をそのまま伝える (よくある失敗の 1 行の説明が出るように)
                    raise failures[0][1]

                # ブロックモードの動画が 1 本も無い (MMD の人物だけ) なら、画像モードのアドオンだけを作る
                block_needed = bool(videos)
                video_index_entries = []
                image_output = None
                notes.video = None
                if block_needed:
                    notes.begin("assemble")
                    self.messages.put(self.tr("build.videos_index"))
                    video_index_entries = build_addon(output, videos, pack_name, namespace, addon_language)
                    self.building_previews = self._write_previews(output, videos)
                    # 書き出せるもの: 一覧に出す動画。音は元の動画から (2D 版の対などは音を借りる動画の元から)
                    sources = {str(entry["video_id"]): entry["file_path"] for entry in video_entries}
                    self.building_exports += [
                        {"kind": "preview", "id": v["id"], "frames_js": v["frames_js"],
                         "audio": sources.get(v["id"]) or sources.get(v.get("audio_from"))}
                        for v in videos if not v.get("hidden")]

            # MMD の人物 (画像モードのガラスケース) があれば、画面の「画像モードも作る」が無くても画像モードを作る
            if image_mode or any(entry.get("glass") for entry in video_entries):
                # 別ファイルなので、失敗してもブロックモードのアドオンはそのまま。作れなかった動画は入れない
                _check_cancel(self)
                failed_ids = {video_id for video_id, _ in failures}
                image_entries = [entry for entry in video_entries if entry["video_id"] not in failed_ids]
                # MMD の「動画に描く」: 見せ場を MP4 に描き、普通の動画として同じ画像モードのアドオンに入れる
                for entry in list(image_entries):
                    glass = entry.get("glass")
                    if Path(entry["file_path"]).suffix.lower() != PMX_SUFFIX or not normalize_show(glass)["rendered"]:
                        continue
                    clip_id = rendered_video_id(str(entry["video_id"]))
                    notes.video = str(entry["video_id"])
                    try:
                        clip = self._render_mmd_clip(entry, output, ffmpeg)
                    except BuildCancelled:
                        raise
                    except Exception as failure:  # noqa: BLE001 (描けなくても、ほかの見せ方と動画は作る。#197 と同じ)
                        failures.append((clip_id, failure))
                        self.messages.put(self.tr("build.mmd_render_failed", id=clip_id, error=str(failure)))
                        continue
                    self.building_exports.append({"kind": "clip", "id": clip_id, "path": str(clip)})
                    from mvcodec.mmd_video import RENDER_PRESETS
                    clip_width, clip_height, clip_fps = RENDER_PRESETS[normalize_show(glass).get("render_preset", "standard")]
                    # 題名はモデルの名前 (クリップのファイルは出力の名前から付くので、「<出力>_<ID>」になっていた)
                    image_entries.append({"file_path": str(clip), "video_id": clip_id, "rendered": True,
                                          "render_size": (clip_width, clip_height), "render_fps": clip_fps,
                                          "title": Path(entry["file_path"]).stem})
                image_output = self._build_image_pack(image_entries, output, pack_name, namespace, width, height,
                                                      duration, ffmpeg, image_mode)
                if image_output and not block_needed:
                    # 画像モードだけ: 選んだ出力の名前にする (レポートも同じ名前に)
                    image_output.replace(output)
                    report = image_output.with_suffix(".report.json")
                    if report.exists():
                        # 中の output も新しい名前に (前は名前を変える前の「<出力>_image.mcaddon」のままだった)
                        data = json.loads(report.read_text(encoding="utf-8"))
                        data["output"] = str(output)
                        output.with_suffix(".report.json").write_text(
                            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                        report.unlink()
                    self.messages.put(self.tr("build.image_only", output=output))
                    video_index_entries = [{"id": entry["video_id"]} for entry in image_entries
                                           if _in_image_pack(entry, image_mode)]
                elif image_output and self.image_combine_var.get():
                    self._combine_image_pack(output, image_output)
                elif not block_needed:
                    # 何も作れなかった。画像モードのアドオンか、描くのに失敗していれば、その理由を伝える
                    if self.image_failure is not None:
                        raise self.image_failure
                    if failures:
                        raise failures[-1][1]
                    raise RuntimeError(self.tr("build.image_none"))
            # できたときの文と「再生のしかた」の案内は、実際にアドオンに入れた分で作る。画像モードだけなら
            # /<接頭辞>_img: のコマンド、作れずに外した動画は出さない (#221・#222)。
            # 数も並べた動画の数にする (前は一覧の行の数で、2D 版・動画に描いた MMD・一覧に出さない背景の映像とずれていた)
            guide_namespace = namespace if block_needed else f"{namespace}{IMAGE_NAMESPACE_SUFFIX}"
            extra = []
            if image_output and block_needed:
                # 両方のモードを作ったときは、画像モードのファイルとコマンドも出す (1 つにまとめたら、まとめたファイル)
                file = image_output if image_output.exists() else output
                extra.append(self.tr("build.image_done", output=file, ns=f"{namespace}{IMAGE_NAMESPACE_SUFFIX}",
                                     mib=f"{file.stat().st_size / 1024 / 1024:.1f}"))
            problems = []
            if block_needed and self.image_failure is not None:
                problems.append(self.tr("build.image_failed", output=output.with_name(f"{output.stem}{IMAGE_MODE_SUFFIX}.mcaddon"),
                                        error=str(self.image_failure)))
            world, world_made = self._build_world(output, pack_name)
            shown_ids = [e["id"] for e in video_index_entries if not e.get("hidden")]
            self.building_guide = {"namespace": guide_namespace, "ids": shown_ids, "extra": extra + [world] * world_made}
            text = self.tr("build.success", output=output, videos=", ".join(shown_ids), count=len(shown_ids),
                           ns=guide_namespace)
            if failures:
                text += "\n" + self.tr("build.some_failed", count=len(failures),
                                       ids=", ".join(video_id for video_id, _ in failures))
            text = "\n".join([text, *extra, *problems, *([world] if world else [])])
            self.messages.put(("success", text))
        except BuildCancelled:
            self.messages.put(("cancelled", self.tr("build.cancelled")))
        except Exception as error:
            if _cancelled(self):
                self.messages.put(("cancelled", self.tr("build.cancelled")))
            else:
                self.messages.put(("error", str(error)))

    def _render_mmd_clip(self, entry: dict, output: Path, ffmpeg: str) -> Path:
        """MMD の見せ場を、出力の隣の <出力の名前>_<ID>.mp4 に描く。中止なら BuildCancelled、失敗なら例外のまま。"""
        from mvcodec import mmd_video

        glass = normalize_show(entry.get("glass"))
        clip = output.with_name(f"{output.stem}_{entry['video_id']}.mp4")
        stamp = clip.with_name(clip.name + ".json")  # 描いた設定。同じなら描き直さない
        job = mmd_video.VideoJob(
            pmx=str(entry["file_path"]), motion=entry.get("motion"), output=str(clip), audio=glass.get("audio"),
            face_motions=list(glass.get("face_motions") or []), camera_motion=glass.get("camera_motion"),
            preset=glass.get("render_preset", "standard"), seconds=float(glass.get("clip_seconds", 15.0)),
            start=float(glass.get("clip_start", 0.0)), physics=glass.get("physics", "standard"),
            expressions=bool(glass.get("expressions", True)), edges=bool(glass.get("edges", True)),
            self_shadow=bool(glass.get("shadows", True)), ground_shadow=bool(glass.get("shadows", True)),
            background=_hex_colour(glass.get("background")), ffmpeg=ffmpeg,
            renderer="gpu" if glass.get("gpu_fast") else "cpu", pose="batched" if glass.get("gpu_fast") else "sequential")
        fingerprint = json.loads(json.dumps(mmd_video.job_fingerprint(job)))
        try:
            same = clip.is_file() and json.loads(stamp.read_text(encoding="utf-8")) == fingerprint
        except (OSError, ValueError):
            same = False
        if same:
            self.messages.put(self.tr("build.mmd_render_reused", path=clip))
            return clip
        stamp.unlink(missing_ok=True)
        notes = gui_progress.reporter_of(self)
        notes.begin("clip_pose")   # 踊りの姿勢の計算。描き始めると "clip" に移る
        self.messages.put(self.tr("build.mmd_rendering", id=entry["video_id"],
                                  seconds=f"{float(glass.get('clip_seconds', 15.0)):g}"))
        try:
            mmd_video.render_video(job, log=lambda text: self.messages.put("  " + str(text)),
                                   cancel=lambda: _cancelled(self),
                                   progress=lambda phase, done, total: notes.report(
                                       "clip_pose" if phase == "pose" else "clip", done, total),
                                   renderer_chosen=lambda used: notes.device(used, "clip"))
        except mmd_video.RenderCancelled:
            raise BuildCancelled() from None
        stamp.write_text(json.dumps(fingerprint, ensure_ascii=False), encoding="utf-8")
        notes.end("clip")
        return clip

    def _build_world(self, output: Path, pack_name: str) -> tuple[str, bool]:
        """選んでいれば、できたアドオンの隣にワールドのファイル (.mcworld) を作る。失敗してもアドオンはそのまま。

        (できたときの知らせに足す 1 行、作れたか) を返す。作れなかったときの行は理由、選んでいなければ空。作れたときの行は
        「再生のしかた」にも出す (前は処理ログの途中に出るだけだった)。"""
        choice = getattr(self, "world_key", DEFAULT_WORLD)
        if choice == DEFAULT_WORLD:
            return "", False
        try:
            world = mcworld.write_world(output, name=pack_name, stage=choice)
        except Exception as failure:  # noqa: BLE001
            return self.tr("build.world_failed", error=str(failure)), False
        return self.tr("build.world_done", output=world), True

    def _combine_image_pack(self, output: Path, image_output: Path) -> None:
        """画像モードのアドオンをブロックモードのファイルに入れ、別のファイルは消す。失敗しても別ファイルのまま残す。"""
        import convert_image_mode as image_mode
        try:
            image_mode.combine_addons(output, image_output)
            image_output.unlink()
            report = image_output.with_suffix(".report.json")
            if report.exists():
                report.unlink()
        except Exception as failure:  # noqa: BLE001
            self.messages.put(self.tr("build.image_combine_failed", output=image_output, error=str(failure)))
            return
        self.messages.put(self.tr("build.image_combined", output=output))

    def _build_image_pack(self, video_entries: list[dict], output: Path, pack_name: str, namespace: str,
                          width: int, height: int, duration: float | None, ffmpeg: str,
                          include_videos: bool = True) -> Path | None:
        """画像モードのアドオン (convert_image_mode.py) を、ブロックモードの出力の隣に作る。

        .vox と MMD は元の映像のコマが無いので使わない。ただし MMD のモデル (entry の "glass"。「MMD のダンスを追加」で
        足したもの) は、骨で動かす人物にして同じアドオンに入れる (convert_image_mode.build の figures)。
        include_videos が偽 (画面の「画像モードも作る」を選んでいない) なら、普通の動画は入れず MMD の人物だけにする。
        テクスチャが予算 (選んだ Tier) を超えるときは、選んだ優先 (画質・なめらかさ・長さ) に合わせて、fps・コマの大きさ・
        長さを image_mode/budget.py が決める (人物とケースのテクスチャを先に引いた残りで)。
        作れなかったときはログに理由を出して None を返す (ブロックモードのアドオンはもうできている)。
        """
        import convert_image_mode as image_mode
        image_output = output.with_name(f"{output.stem}{IMAGE_MODE_SUFFIX}.mcaddon")
        sources = []
        figures = []
        for entry in video_entries:
            path = Path(entry["file_path"])
            if entry.get("rendered"):
                # MMD を描いた見せ場の動画は、「画像モードも作る」を選んでいなくても入れる
                sources.append((path, str(entry["video_id"]), entry.get("title") or path.stem))
            elif path.suffix.lower() == PMX_SUFFIX and entry.get("glass") and not normalize_show(entry["glass"])["figure"]:
                continue  # 水槽を選んでいない (動画に描く・ブロックだけ)
            elif path.suffix.lower() == PMX_SUFFIX and entry.get("glass"):
                glass = entry["glass"]
                figures.append({"id": str(entry["video_id"]), "title": path.stem, "pmx": str(path),
                                "motion": entry.get("motion"), "audio": glass.get("audio"),
                                "case_image": glass.get("case_image"), "face_motions": glass.get("face_motions"),
                                "physics": glass.get("physics"), "expressions": glass.get("expressions"),
                                "detail": glass.get("detail"), "camera_motion": glass.get("camera_motion"),
                                "mesh_writer": glass.get("mesh_writer"), "case": glass.get("case", True),
                                "pose": "batched" if glass.get("gpu_fast") else None})
                self.messages.put(self.tr("build.image_mmd", id=entry["video_id"]))
            elif path.suffix.lower() in (VOX_SUFFIX, PMX_SUFFIX):
                self.messages.put(self.tr("build.image_skipped", id=entry["video_id"]))
            elif path.suffix.lower() in IMAGE_SUFFIXES:
                # v6.43.0 より前は、画像モードの変換が 1 枚の画像を読めず、画像モードのアドオン全体が「動画の長さを
                # 読めませんでした」で作れなかった (リリース前の QA)。変換は v6.43.1 で画像を読めるようになったが、
                # Windows 版は今まで通り画像を外して知らせ、ほかの動画と人物で作る
                if include_videos:
                    self.messages.put(self.tr("build.image_still_skipped", id=entry["video_id"]))
            elif not include_videos:
                continue
            else:
                sources.append((path, str(entry["video_id"]), path.stem))
        if not sources and not figures:
            self.messages.put(self.tr("build.image_none"))
            return None
        tex_width, tex_height = image_mode_size(width, height)
        fps = IMAGE_MODE_FPS
        rendered = [entry for entry in video_entries if entry.get("render_size")]
        if rendered:
            # 描いた見せ場は、描いた大きさと fps で入れる (予算の計算がさらに縮めることはある)。同じアドオンの普通の動画も
            # この大きさ・fps になる (コマの大きさと fps はアドオンで 1 つ)。前は fps を画像モードの 30 に直していたので、
            # 24 fps で描いた見せ場のコマが増え、MMD の画面の見込みと合わなかった (v6.43.0 の総合テスト)
            largest = max(rendered, key=lambda entry: entry["render_size"][0] * entry["render_size"][1])
            tex_width, tex_height = largest["render_size"]
            fps = largest.get("render_fps", IMAGE_MODE_FPS)
        image_namespace = f"{namespace}{IMAGE_NAMESPACE_SUFFIX}"
        priority, tier = self.image_priority_key, self.image_tier_key
        # 明るさ・--snap・PNG の最適化 (画面に無い古い呼び出し元では既定)
        lighting = getattr(self, "image_lighting_key", DEFAULT_IMAGE_LIGHTING)
        snap_var, optimize_var = getattr(self, "image_snap_var", None), getattr(self, "image_png_optimize_var", None)
        snap = snap_var.get() if snap_var is not None else True
        png_optimize = optimize_var.get() if optimize_var is not None else False
        dedup_var, jpeg_var = getattr(self, "image_dedup_var", None), getattr(self, "image_jpeg_var", None)
        extra, note = image_extra_args(tier, priority, figures=bool(figures),
                                       dedup=dedup_var.get() if dedup_var is not None else False,
                                       jpeg=jpeg_var.get() if jpeg_var is not None else False)
        if note:
            self.messages.put(self.tr(note))
        self.messages.put(self.tr("build.image_start", output=image_output, width=tex_width, height=tex_height,
                                  fps=fps))
        named = ["--ids", *[video_id for _, video_id, _ in sources], "--titles", *[title for _, _, title in sources]]
        args = image_mode.parse_args([
            *[str(path) for path, _, _ in sources], *(named if sources else []), "-o", str(image_output),
            "--width", str(tex_width), "--height", str(tex_height), "--fps", str(fps),
            "--namespace", image_namespace, "--pack-name", f"{pack_name} (Image)", "--ffmpeg", ffmpeg,
            *extra, "--lighting", lighting,
            "--snap" if snap else "--no-snap", *(["--png-optimize"] if png_optimize else []),
            *(["--end", str(duration)] if duration else []),
        ], allow_no_inputs=bool(figures))
        args.progress = gui_progress.ImageNotes(gui_progress.reporter_of(self))
        try:
            report = image_mode.build(args, log=lambda text: self.messages.put("  " + text) if text.startswith("注意") else None,
                                      figures=figures or None)
        except Exception as failure:  # noqa: BLE001 (別のアドオンなので、どんな失敗でもブロックモードを止めない)
            self.image_failure = failure
            self.messages.put(self.tr("build.image_failed", output=image_output, error=str(failure)))
            return None
        plan = report.get("plan") or {}
        if plan.get("subpacks"):
            # 「両方」: 端末が選ぶサブパックごとの大きさ (fps と長さはどれも同じ)
            self.messages.put(self.tr("build.image_subpacks", sizes=", ".join(
                f"Tier {entry['tier']} {entry['width']}×{entry['height']}" for entry in plan["subpacks"]),
                fps=f"{plan['subpacks'][0]['fps']:g}"))
        if plan.get("changed"):
            cut = [f"{seconds:.0f}" for seconds in plan["seconds"]] if "length" in plan["changed"] else []
            self.messages.put(self.tr(
                "build.image_plan", priority=self.tr(f"image.priority.{priority}"), tier=image_target_tier(tier),
                width=plan["width"], height=plan["height"], fps=plan["fps"],
                length=self.tr("build.image_plan_cut", seconds=", ".join(cut)) if cut else self.tr("build.image_plan_full")))
        self.messages.put(self.tr("build.image_done", output=image_output, ns=image_namespace,
                                  mib=f"{report['size_bytes'] / 1024 / 1024:.1f}"))
        return image_output


    def _cancel_build(self) -> None:
        """作っている途中で止める。動いている子プロセスを止め、作る側 (_build_pack) は次の区切りで止まる。"""
        if not self.building or self.cancel_event.is_set():
            return
        self.cancel_event.set()
        self._append_log(self.tr("build.cancelling"))
        self.cancel_button.configure(state="disabled")
        with self.process_lock:
            processes = list(self.active_processes)
        for process in processes:
            kill_process_tree(process)

    def _on_close(self) -> None:
        """作っている途中なら、中止して閉じるかを聞く (聞かずに閉じると、裏で最後まで作り続けていた。#196)。"""
        if self.building:
            if not messagebox.askyesno(self.tr("dialog.close_building_title"), self.tr("dialog.close_building")):
                return
            self._cancel_build()
            self.closed_while_building = True
        self.cleanup_url_downloads()
        self.destroy()

    def _drain_messages(self) -> None:
        try:
            while True:
                message = self.messages.get_nowait()
                if isinstance(message, gui_progress.ProgressEvent):
                    self._guard_progress(self._progress_event, message)
                    continue
                if isinstance(message, tuple):
                    self.building = False
                    self._guard_progress(self._finish_progress, message[0] == "success")
                    self.build_button.configure(state="normal")
                    if getattr(self, "cancel_button", None) is not None:
                        self.cancel_button.configure(state="disabled")
                    self.language_box.configure(state="readonly")
                    kind, text = message
                    if kind == "cancelled":
                        self._append_log(text)
                        if self.wizard is not None:
                            self.wizard.build_finished(self.last_output, False)
                        continue
                    ok = kind == "success"
                    if ok:
                        self.last_output = self.building_output
                        self.last_guide = getattr(self, "building_guide", None)
                        self.last_previews = list(self.building_previews)
                        self.last_exports = list(getattr(self, "building_exports", []))
                        for button in self.after_buttons:
                            button.configure(state="normal")
                        if not self.last_previews:
                            self.after_buttons[-1].configure(state="disabled")
                        if not self.last_exports:
                            self.after_buttons[-2].configure(state="disabled")
                        self._append_log(text)
                        self._append_log(self.play_guide_text())
                    else:
                        self._append_log(self.tr("log.error_prefix") + text)
                        # よくある失敗なら、原因と直し方を 1 行で足す (エラーの文と直前のログから見分ける)
                        from gui_wizard import failure_hint

                        hint = failure_hint(text, *getattr(self, "recent_log", ()))
                        if hint:
                            text = f"{text}\n\n{self.tr(hint)}"
                            self._append_log(self.tr(hint))
                    if self.wizard is not None:
                        self.wizard.build_finished(self.last_output, ok)
                    # 親をメインの窓にすると、知らせを閉じたときにガイドがその後ろに隠れる
                    guide = self.wizard is not None and self.wizard.window.winfo_exists()
                    parent = self.wizard.window if guide else self
                    if ok:
                        messagebox.showinfo(self.tr("build.done_title"), text + "\n" + self.tr("build.import_hint"),
                                            parent=parent)
                    else:
                        messagebox.showerror(self.tr("build.failed_title"), text, parent=parent)
                else:
                    self._append_log(message)
                    # 失敗したときに原因を見分けるため、直前のログを少し覚えておく
                    if not hasattr(self, "recent_log"):
                        self.recent_log = collections.deque(maxlen=RECENT_LOG_LINES)
                    self.recent_log.append(str(message))
        except queue.Empty:
            pass
        self.after(100, self._drain_messages)

    # --- はじめてガイド・できたアドオン ---
    def _copy_device_report(self) -> None:
        """動作の報告を別のスレッドで作り (PowerShell と DirectML の推論で数秒かかる)、できたらクリップボードに写す。"""
        holder: dict[str, str] = {}
        worker = threading.Thread(target=lambda: holder.setdefault("text", device_report_text()), daemon=True)
        worker.start()

        def finish() -> None:
            if worker.is_alive():
                self.after(200, finish)
                return
            text = holder.get("text", "")
            self.clipboard_clear()
            self.clipboard_append(text)
            messagebox.showinfo(self.tr("help.device_report"), self.tr("help.device_report_copied") + "\n\n" + text)

        self.after(200, finish)

    def _open_wizard(self) -> None:
        from gui_wizard import SetupWizard

        if self.wizard is not None and self.wizard.window.winfo_exists():
            self.wizard.window.lift()
            return
        self.wizard = SetupWizard(self)

    def ffmpeg_path(self) -> str | None:
        return get_ffmpeg_path()

    def probe_size(self, path: str | Path) -> tuple[int, int] | None:
        return probe_video_size(path)

    def suggest_size(self, source_width: int, source_height: int, long_side: int) -> tuple[int, int]:
        return suggest_size(source_width, source_height, long_side)

    def apply_recommended(self, settings: dict) -> None:
        """はじめてガイドの勧める設定 (幅・高さ・fps) にする。"""
        self.width_var.set(settings["width"])
        self.height_var.set(settings["height"])
        self.fps_var.set(settings["fps"])
        self._on_fps_changed()
        self.messages.put(self.tr("wizard.applied", **settings))

    def start_build_from_wizard(self) -> None:
        if not self.building:
            self._start_build()

    def video_ids(self) -> list[str]:
        return self._video_ids()

    def play_guide_text(self) -> str:
        """作ったアドオンを Minecraft に入れて再生するまでの案内。作った後は、そのアドオンに入れた動画と接頭辞で書く
        (_build_pack の building_guide。動画の一覧の行や画面の接頭辞は、パックの中身と違うことがある。#221・#222)。"""
        from gui_wizard import play_commands

        guide = getattr(self, "last_guide", None)
        if guide:
            namespace, video_ids = guide["namespace"], guide["ids"]
        else:
            namespace, video_ids = self.namespace_var.get().strip() or "badapple", self.video_ids()
        commands = "\n".join("  " + command for command in play_commands(namespace, video_ids or ["<ID>"]))
        text = self.tr("after.guide", output=self.last_output or "", commands=commands, ns=namespace)
        return "\n".join([text, *(guide or {}).get("extra", [])])

    def open_output_folder(self) -> None:
        from gui_wizard import open_folder

        if self.last_output is None:
            return
        target = self.last_output if self.last_output.exists() else self.last_output.parent
        open_folder(target)

    def _write_previews(self, output: Path, videos: list[dict]) -> list[Path]:
        """できたアドオンの隣に、ゲームと同じ規則で描いたプレビューの GIF を書く (作れなくても作る処理は止めない)。"""
        from mvcodec.preview import write_preview_gifs

        def failed(video_id, error):
            self.messages.put(self.tr("build.preview_failed", id=video_id, error=error))

        notes = gui_progress.reporter_of(self)
        notes.begin("check")
        written = write_preview_gifs(output, videos, log=failed,
                                     progress=lambda done, total: notes.report("check", done, total))
        for path in written:
            self.messages.put(self.tr("build.preview", path=path))
        return written

    def export_preview_video(self) -> None:
        """「動画を書き出す」: 書き出すもの・形・クレジットを選び、保存先を決めて、別のスレッドで MP4 にする。"""
        from tkinter import filedialog

        from gui_preview_export import ExportDialog, default_output

        if not self.last_exports or self.last_output is None:
            messagebox.showinfo(self.tr("export.title"), self.tr("export.none"))
            return
        dialog = ExportDialog(self, self.tr, self.last_exports)
        self.wait_window(dialog)
        if not dialog.result:
            return
        choice = dialog.result
        suggested = default_output(self.last_output, choice["source"], choice["aspect"])
        target = filedialog.asksaveasfilename(
            title=self.tr("export.title"), initialdir=str(suggested.parent), initialfile=suggested.name,
            defaultextension=".mp4", filetypes=[("MP4", "*.mp4")])
        if not target:
            return
        ffmpeg = get_ffmpeg_path()
        if not ffmpeg:
            messagebox.showerror(self.tr("export.title"), self.tr("build.ffmpeg_missing"))
            return
        self._export_in_background(choice["source"], Path(target), choice["aspect"], choice["credit"], ffmpeg,
                                   sound=choice.get("sound", True))

    def _export_in_background(self, source: dict, output: Path, aspect: str, credit: str, ffmpeg: str,
                              sound: bool = True):
        """書き出しを別のスレッドで行い、始めた・できた・失敗したをログ (messages の文字) に出す。スレッドを返す。"""
        import gui_preview_export

        def work():
            self.messages.put(self.tr("export.running", id=source["id"], path=output))
            try:
                written = gui_preview_export.export_source(source, output, aspect=aspect, credit=credit, ffmpeg=ffmpeg,
                                                           sound=sound)
            except Exception as error:  # noqa: BLE001 (書き出せなくても、アドオンと画面はそのまま使える)
                self.messages.put(self.tr("export.failed", id=source["id"], error=error))
                return
            self.messages.put(self.tr("export.done", path=written))

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        return thread

    def open_preview(self) -> None:
        from gui_wizard import open_file

        if self.last_previews:
            open_file(self.last_previews[0])

    def import_output(self) -> None:
        from gui_wizard import import_to_minecraft

        if self.last_output is None:
            return
        if not import_to_minecraft(self.last_output):
            messagebox.showwarning(self.tr("after.import"), self.tr("after.import_failed", path=self.last_output))

    def _show_play_guide(self) -> None:
        messagebox.showinfo(self.tr("after.guide_button"), self.play_guide_text())

    def _append_log(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")


def _attach_parent_console() -> bool:
    """コマンドプロンプトなどからウィンドウ版の EXE を起動したとき、親のコンソールに出力をつなぐ。

    ウィンドウ版の EXE には標準出力が無く (sys.stdout が None)、以前は何も出さずに捨てていたので、`--run-converter --help`
    が何も表示しなかった (外部テストの NG1)。GUI から起動したときはパイプがあるので、ここには来ない。"""
    if os.name != "nt":
        return False
    try:
        import ctypes

        if not ctypes.windll.kernel32.AttachConsole(-1):  # ATTACH_PARENT_PROCESS
            return False
        console = open("CONOUT$", "w", encoding="utf-8", errors="replace")
    except (OSError, AttributeError):
        return False
    sys.stdout = console
    sys.stderr = console
    return True


def _prepare_output_streams() -> None:
    """標準出力・標準エラーが無ければ (ウィンドウ版の EXE)、親のコンソールか、無ければ捨てる先につなぐ。"""
    if sys.stdout is None and not _attach_parent_console():
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = sys.stdout


def _run_without_crash_dialog(entry, argv: list[str]) -> int:
    """entry(argv) を実行する。想定外の例外は、理由を標準エラーに書いて終了コード 1 で返す。

    ウィンドウ版の EXE で例外が外まで出ると、PyInstaller が「Unhandled exception in script」のダイアログを出し、閉じるまで
    プロセスが終わらなかった (外部テストの NG2。GUI から起動した変換も、ダイアログで止まっていた)。
    引数の間違い (argparse の SystemExit) は、そのまま終了コード 2 で終わる。"""
    import traceback

    try:
        return entry(argv)
    except KeyboardInterrupt:
        return 130
    except Exception as error:  # noqa: BLE001 (何が起きても、ダイアログを出さずに終わる)
        traceback.print_exc(file=sys.stderr)
        print(f"error: {error}", file=sys.stderr)
        return 1


def run_converter_mode(argv: list[str]) -> int:
    """EXE 版の変換モード。GUI から `BlockVideoPlayer.exe --run-converter ...` として起動される。"""
    _prepare_output_streams()
    import convert

    return _run_without_crash_dialog(convert.main, argv)


def run_person_mode(argv: list[str]) -> int:
    """EXE 版の人物の切り抜きモード (`BlockVideoPlayer.exe --run-person-split ...`)。"""
    _prepare_output_streams()
    from mvcodec.person import main as person_main

    return _run_without_crash_dialog(person_main, argv)


def device_report_text() -> str:
    """動作の報告の Markdown の表 (mvcodec/device_report.py)。作れなければ、その理由の 1 行。例外は出さない。"""
    try:
        from mvcodec import device_report

        return device_report.report_markdown(device_report.collect(release_text()))
    except Exception as error:  # noqa: BLE001 (報告は付け足し。呼び出し元の結果を変えない)
        return f"device report: unavailable ({error})\n"


def self_check(argv: list[str]) -> int:
    """GUI と同じ組み立て (ブロックモード・旧版向け・画像モードのスクリプト・GUI の翻訳) を、ファイルに書かずに一通り行う。

    v6.41.0 の EXE は screen_system.js・screen_ui.js が入っておらず、GUI では .mcaddon を作れなかった (#195)。
    変換だけを試す `--run-converter` では、組み立て (pack_builder) を通らないので見つからなかった。"""
    del argv
    import convert_image_mode
    import legacy_target
    from gui_i18n import LOCALES
    from pack_builder import build_addon_bytes

    video = {"id": "check", "title": "check", "thumbnail": None, "sounds": [],
             "frames_js": 'export const FRAME_DATA = {"frame_count":1,"width":1,"height":1};'}
    build_addon_bytes([video], "Self check", "selfcheck")
    main_text = legacy_target.main_text(MAIN_SCRIPT.read_text(encoding="utf-8"))
    manifest_text = legacy_target.manifest_text(MANIFEST.read_text(encoding="utf-8"))
    build_addon_bytes([video], "Self check", "selfcheck", main_text=main_text, manifest_text=manifest_text,
                      lang_transform=legacy_target.lang_text)
    # 画像モードのアドオンのどれにも入るファイル (スクリプト全部・スクリーンブロック・翻訳・マニフェスト)。
    # 以前は image_main.js だけを読んでいて、EXE に image_clock.js・image_screens.js が無いことを見つけられなかった
    image_files: dict = {}
    convert_image_mode._common_files(image_files.__setitem__, [], "selfcheck_img", "Self check", None, {})
    if not LOCALES:
        raise FileNotFoundError("locales")
    # 動作の報告 (OS・GPU・DirectML、TODO.md の P2-5)。リリースのワークフローは終了コードだけを見るが、最後の行は
    # 今まで通り「self-check ok」にする。報告が作れなくても、自己診断の結果は変えない
    # 報告には日本語 (GPU の描き手が使えない理由など) が入ることがある。英語の Windows のコンソール (cp1252) では
    # そのまま書くと UnicodeEncodeError で落ちるので、書けない文字は ? にして書く
    report = device_report_text()
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(report.encode(encoding, "replace").decode(encoding), end="")
    print(f"self-check ok (v{release_text()})")
    return 0


def run_self_check_mode(argv: list[str]) -> int:
    """`BlockVideoPlayer.exe --self-check`。足りないファイルがあれば、理由を書いて終了コード 1。"""
    _prepare_output_streams()
    return _run_without_crash_dialog(self_check, argv)


if __name__ == "__main__":
    # EXE で MMD を描く子プロセス (ProcessPoolExecutor) が、画面をもう 1 つ開かずに描く処理だけを動かすように
    multiprocessing.freeze_support()
    if len(sys.argv) > 1 and sys.argv[1] == SELF_CHECK_FLAG:
        sys.exit(run_self_check_mode(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == RUN_CONVERTER_FLAG:
        sys.exit(run_converter_mode(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == RUN_PERSON_FLAG:
        sys.exit(run_person_mode(sys.argv[2:]))
    app = PackBuilderApp()
    app.mainloop()
    if app.closed_while_building:
        # 作る側のスレッドが残っていても、プロセスを終える (ウィンドウの無いまま動き続けていた。#196)。
        # 残った作業フォルダは、次に作るときに片付ける (mvcodec/fileio.py)
        os._exit(0)
