"""PMX・VMD・音声から、MMD を動画 (MP4) に描く (Rendered Mode。docs/research/mmd_dual_path_design_2026-11.md の 3.2)。

1. 姿勢を全部のコマぶん計算する (image_mode.rig_anim.PosedDance。物理は時間の順に 1 回だけ)
2. コマを PNG に描く (mvcodec.mmd_render。プロセスを分けて並べて描く。renderer="gpu" なら mvcodec.mmd_render_gpu で
   このプロセスから GPU で描き、使えなければ CPU に戻る)。カメラの VMD があれば、1 の姿勢ができたコマから描き始める
   (姿勢の計算と描くのを重ねる)。作業フォルダーの frame_000000.png …
   書き終えてから名前を付けるので、途中で止めても書きかけのコマは残らない。もう一度動かすと、
   設定が同じなら、できているコマ (開いて大きさを確かめる) を飛ばして続きから描く
3. FFmpeg で MP4 にする (音声があれば入れて、長さを音声に合わせる)。一時ファイルに書き、長さ・コマ数・音声を
   読み直して確かめてから名前を付ける。FFmpeg が失敗したら止める (成功にしない)
4. 確かめ終えたら、作業フォルダーのコマを消す (keep_frames なら残す)
"""
from __future__ import annotations

import functools
import json
import math
import os
import re
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

# Rendered Mode の段: 名前 → (幅, 高さ, fps)。描いた動画の目標 (Minecraft の中でこの大きさのまま流れるとは限らない)
RENDER_PRESETS = {
    "mobile": (854, 480, 24),
    "standard": (1280, 720, 30),
    "high": (1920, 1080, 30),
    "ultra": (2560, 1440, 30),
    "experimental": (3840, 2160, 30),
}
DEFAULT_PRESET = "standard"
FRAME_PATTERN = "frame_%06d.png"
SETTINGS_FILE = "render.json"
# 縦横 N 倍で描くときの 1 画素あたりのメモリの目安 (バイト。深さ・持ち主・重心座標・色の作業用)。並べるプロセスの数を決める
BYTES_PER_PIXEL = 64
MODEL_BYTES = 400 * 1024 * 1024
RENDERERS = ("cpu", "gpu")
POSES = ("sequential", "batched")
# カメラの VMD があるとき、姿勢の計算と描くのを重ねる (テストで重ねない版と比べるために切れる)
OVERLAP_POSE_AND_RENDER = True
GPU_WRITERS = 4
ENCODERS = ("auto", "h264_amf", "libx264")


class RenderError(RuntimeError):
    pass


class RenderCancelled(RenderError):
    """cancel が真を返したので止めた。描けたコマは作業フォルダーに残る (次は続きから描く)。"""


@dataclass
class VideoJob:
    pmx: str
    motion: str | None = None
    output: str = "mmd.mp4"
    audio: str | None = None
    face_motions: list = field(default_factory=list)
    camera_motion: str | None = None
    stage: str | None = None
    preset: str = DEFAULT_PRESET
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    seconds: float | None = None
    start: float = 0.0                # 曲と踊りの何秒目から描くか (見せ場だけを描く。seconds はその長さ)
    supersample: int | None = None
    physics: str | None = "standard"
    expressions: bool = True
    edges: bool = True
    self_shadow: bool = True          # セルフシャドウ (MMD の既定は入)
    ground_shadow: bool = True        # 地面の影 (MMD の既定は入)
    shadow_quality: str = "standard"  # low | standard | high
    background: tuple = (32, 36, 48)
    background_image: str | None = None
    jobs: int | None = None
    encoder: str = "auto"
    crf: int = 18
    work_dir: str | None = None
    keep_frames: bool = False
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    renderer: str = "cpu"             # cpu | gpu (GPU が使えなければ CPU で描く)
    pose: str = "sequential"          # sequential | batched (姿勢をまとめて計算する。速い。丸めの差だけ違う)

    def size(self) -> tuple[int, int, float]:
        width, height, fps = RENDER_PRESETS[self.preset]
        width, height = self.width or width, self.height or height
        if width % 2 or height % 2:
            raise RenderError(f"幅と高さは偶数にしてください (H.264 の yuv420p): {width}x{height}")
        return width, height, float(self.fps or fps)

    def resolved_supersample(self) -> int:
        if self.supersample:
            return int(self.supersample)
        width, height, _ = self.size()
        return 1 if width * height > 2560 * 1440 else 2


def _file_identity(path) -> dict | None:
    if not path:
        return None
    p = Path(path)
    stat = p.stat()
    return {"name": p.name, "size": stat.st_size, "mtime": int(stat.st_mtime)}


def job_fingerprint(job: VideoJob, renderer: str | None = None) -> dict:
    """作業フォルダーのコマを使い回してよいかを決める、描き方の設定 (出力先・並べる数・エンコードは入れない)。

    renderer は実際に使う描き手 (無ければ頼んだ描き手)。GPU が使えずに CPU で描いたときは "cpu" を渡す。"""
    from mvcodec import mmd_render, mmd_render_gpu
    width, height, fps = job.size()
    renderer = renderer or job.renderer
    version = mmd_render_gpu.RENDERER_VERSION if renderer == "gpu" else mmd_render.RENDERER_VERSION
    return {
        "version": 2, "renderer": f"{renderer}:{version}", "pose": job.pose, "pmx": _file_identity(job.pmx), "motion": _file_identity(job.motion),
        "faces": [_file_identity(f) for f in job.face_motions], "camera": _file_identity(job.camera_motion),
        "stage": _file_identity(job.stage), "audio": _file_identity(job.audio), "width": width, "height": height,
        "fps": fps, "seconds": job.seconds, "start": job.start, "supersample": job.resolved_supersample(), "physics": job.physics,
        "expressions": job.expressions, "edges": job.edges, "background": list(job.background),
        "self_shadow": job.self_shadow, "ground_shadow": job.ground_shadow, "shadow_quality": job.shadow_quality,
        "background_image": _file_identity(job.background_image),
    }


def clip_stamp_path(clip) -> Path:
    """描いた MP4 の隣に置く、描いた設定の記録。"""
    return Path(clip).with_name(Path(clip).name + ".json")


def write_clip_stamp(clip, job: VideoJob, report: dict) -> None:
    """描いた MP4 の設定と、実際に使った描き手 (render_video の結果 report から) を残す。"""
    from mvcodec import mmd_render_gpu

    used = report["renderer_used"]
    stamp = {"fingerprint": job_fingerprint(job, used), "renderer_used": used}
    if job.renderer == "gpu" and used == "cpu":
        # GPU が無くて CPU で描いたのか、GPU はあるのに描けなかった (大きさの上限など) のか
        stamp["gpu_was_available"] = mmd_render_gpu.unavailable_reason() is None
    clip_stamp_path(clip).write_text(json.dumps(stamp, ensure_ascii=False), encoding="utf-8")


def clip_is_current(clip, job: VideoJob) -> bool:
    """描いた MP4 を、描き直さずに使ってよいか。

    同じ設定でも、「GPU で描く」を頼んで GPU が使えずに CPU で描いたものは、GPU が使えるようになったら描き直す (前は頼んだ
    描き手だけを残していたので、いつまでも使い回した)。GPU があるのに描けなかったものは、描き直しても同じなので使う。
    v6.48.0 までの記録 (設定だけ) は、GPU を頼んだものなら、どちらで描いたか分からないので描き直す。"""
    from mvcodec import mmd_render_gpu

    try:
        stamp = json.loads(clip_stamp_path(clip).read_text(encoding="utf-8")) if Path(clip).is_file() else None
    except (OSError, ValueError):
        return False
    if not isinstance(stamp, dict):
        return False
    used, fingerprint = stamp.get("renderer_used"), stamp.get("fingerprint", stamp)
    same = json.loads(json.dumps(job_fingerprint(job, used)))
    if fingerprint != same or (job.renderer == "cpu" and used not in (None, "cpu")):
        return False
    if job.renderer != "gpu" or used == "gpu" or stamp.get("gpu_was_available"):
        return True
    return mmd_render_gpu.unavailable_reason() is not None


_TIME_PATTERN = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
_FRAME_PATTERN = re.compile(r"frame=\s*(\d+)")
_DURATION_PATTERN = re.compile(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)")
_VIDEO_STREAM = re.compile(r"Stream #\S+.*?Video: (\w+).*?[ ,](\d{2,5})x(\d{2,5})[ ,\[]")
_AUDIO_STREAM = re.compile(r"Stream #\S+.*?Audio: (\w+).*?, (\d+) Hz")


def _seconds(match) -> float:
    return int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))


def _probe_with_ffmpeg(path, ffmpeg: str) -> dict:
    """ffprobe が無いとき (Windows 版の EXE には同梱していない) に、ffmpeg で最後まで読んで同じ値を出す。"""
    def run(stream: str):
        result = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path), "-map", stream, "-f", "null", "-"],
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
        return result.returncode, result.stderr or ""

    code, text = run("0:v:0")
    if code != 0:
        raise RenderError(f"できた動画を読めませんでした ({path}): {text.strip()[-500:]}")
    duration = _DURATION_PATTERN.search(text)
    out = {"duration": _seconds(duration) if duration else 0.0}
    video = _VIDEO_STREAM.search(text)
    if video:
        frames = _FRAME_PATTERN.findall(text)
        times = list(_TIME_PATTERN.finditer(text))
        out.update({"video_codec": video.group(1), "width": int(video.group(2)), "height": int(video.group(3)),
                    "frames": int(frames[-1]) if frames else 0,
                    "video_duration": _seconds(times[-1]) if times else 0.0})
    audio = _AUDIO_STREAM.search(text)
    if audio:
        code, audio_text = run("0:a:0")
        times = list(_TIME_PATTERN.finditer(audio_text)) if code == 0 else []
        out.update({"audio_codec": audio.group(1), "audio_duration": _seconds(times[-1]) if times else 0.0,
                    "sample_rate": int(audio.group(2))})
    return out


def probe_media(path, ffprobe: str = "ffprobe", ffmpeg: str = "ffmpeg") -> dict:
    """ffprobe で、動画の長さ・コマ数・大きさと、音声の長さを読む。ffprobe が無ければ ffmpeg で読む。"""
    cmd = [ffprobe, "-v", "error", "-count_frames", "-show_entries",
           "stream=codec_type,codec_name,width,height,nb_read_frames,duration,r_frame_rate,sample_rate:format=duration",
           "-of", "json", str(path)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return _probe_with_ffmpeg(path, ffmpeg)
    if result.returncode != 0:
        raise RenderError(f"できた動画を読めませんでした ({path}): {result.stderr.strip()[-500:]}")
    data = json.loads(result.stdout or "{}")
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    out = {"duration": float(data.get("format", {}).get("duration", 0) or 0)}
    if video:
        out.update({"video_codec": video.get("codec_name"), "width": int(video.get("width", 0)),
                    "height": int(video.get("height", 0)), "frames": int(video.get("nb_read_frames", 0) or 0),
                    "video_duration": float(video.get("duration", 0) or 0)})
    if audio:
        out.update({"audio_codec": audio.get("codec_name"), "audio_duration": float(audio.get("duration", 0) or 0),
                    "sample_rate": int(audio.get("sample_rate", 0) or 0)})
    return out


def frame_is_valid(path: Path, width: int, height: int) -> bool:
    """できているコマか (PNG として壊れていず、大きさが合う)。"""
    try:
        with Image.open(path) as image:
            if image.size != (width, height) or image.format != "PNG":
                return False
            image.verify()
        return True
    except (OSError, ValueError, SyntaxError):
        return False


# --- 子プロセス (コマを描く) ---

_WORKER = {}


def _worker_init(pmx: str, stage: str | None, settings: dict, background_image: str | None) -> None:
    from mvcodec import mmd, mmd_render

    model = mmd.read_pmx(pmx)
    scenes = {"model": mmd_render.Scene(model, Path(pmx).parent)}
    static = None
    if stage:
        stage_model = mmd.read_pmx(stage)
        stage_scene = mmd_render.Scene(stage_model, Path(stage).parent)
        rest = mmd.Poser(stage_model).pose({}, 0)
        static = (stage_scene, *stage_scene.posed(rest))
    image = None
    if background_image:
        with Image.open(background_image) as source:
            image = np.asarray(source.convert("RGB"), np.float32) / 255.0
    _WORKER.update(scenes=scenes, static=static,
                   settings=mmd_render.RenderSettings(**settings, background_image=image))


def _render_one(task) -> tuple[int, float, int]:
    from mvcodec import mmd_render

    index, path, skin, weights, camera = task
    start = time.perf_counter()
    scene = _WORKER["scenes"]["model"]
    vertices, normals = scene.posed(skin, weights)
    meshes = [(scene, vertices, normals)]
    if _WORKER["static"]:
        meshes.append(_WORKER["static"])
    eye, target, up, fov = camera
    image = mmd_render.render(meshes, mmd_render.Camera(np.array(eye), np.array(target), np.array(up), fov),
                              _WORKER["settings"])
    temp = Path(str(path) + ".tmp")
    Image.fromarray(image[..., :3], "RGB").save(temp, "PNG", compress_level=1)
    os.replace(temp, path)
    peak = 0
    try:
        import psutil
        info = psutil.Process().memory_info()
        peak = getattr(info, "peak_wset", None) or info.rss
    except ImportError:
        pass
    return index, time.perf_counter() - start, peak


class _GpuDrawer:
    """このプロセスで GPU の描き手を使って描く (子プロセスの _worker_init・_render_one と同じ場面・同じ PNG)。"""

    def __init__(self, job: "VideoJob", settings: dict, log):
        from mvcodec import mmd, mmd_render, mmd_render_gpu

        self.scene = mmd_render.Scene(mmd.read_pmx(job.pmx), Path(job.pmx).parent, log=log)
        scenes, self.static = [self.scene], None
        if job.stage:
            stage_model = mmd.read_pmx(job.stage)
            stage_scene = mmd_render.Scene(stage_model, Path(job.stage).parent)
            self.static = stage_scene.posed(mmd.Poser(stage_model).pose({}, 0))
            scenes.append(stage_scene)
        image = None
        if job.background_image:
            with Image.open(job.background_image) as source:
                image = np.asarray(source.convert("RGB"), np.float32) / 255.0
        self.renderer = mmd_render_gpu.GpuRenderer(scenes, mmd_render.RenderSettings(**settings, background_image=image))

    def fits(self) -> bool:
        return self.renderer.fits()

    def render_one(self, task, writer):
        """1 コマを描き、PNG の書き出しを writer (スレッド) に渡す。(番号, 秒, 0, 書き出しの future) を返す。"""
        from mvcodec import mmd_render

        index, path, skin, weights, camera = task
        start = time.perf_counter()
        posed = [self.scene.posed(skin, weights)]
        if self.static is not None:
            posed.append(self.static)
        eye, target, up, fov = camera
        image = self.renderer.render(posed, mmd_render.Camera(np.array(eye), np.array(target), np.array(up), fov))
        return index, time.perf_counter() - start, 0, writer.submit(_write_png, image, path)


def _write_png(image: np.ndarray, path) -> None:
    temp = Path(str(path) + ".tmp")
    Image.fromarray(image[..., :3], "RGB").save(temp, "PNG", compress_level=1)
    os.replace(temp, path)


def _gpu_drawer(job: "VideoJob", settings: dict, log) -> tuple["_GpuDrawer | None", str | None]:
    """GPU の描き手と、使えないときの理由 (どちらかが None)。"""
    from mvcodec import mmd_render_gpu

    reason = mmd_render_gpu.unavailable_reason()
    if reason is not None:
        return None, reason
    try:
        drawer = _GpuDrawer(job, settings, log)
    except Exception as error:   # wgpu の準備の失敗 (シェーダー・デバイス) は CPU で描けば済む
        return None, f"GPU の準備に失敗しました ({type(error).__name__}: {error})"
    if not drawer.fits():
        return None, "描く大きさ (縦横 N 倍) が GPU のテクスチャの上限を超えます"
    return drawer, None


# --- 親 ---

def default_jobs(width: int, height: int, supersample: int) -> int:
    """並べて描くプロセスの数: CPU の数と、空いているメモリの 6 割に入る数の小さいほう。"""
    cpus = os.cpu_count() or 1
    try:
        import psutil
        available = psutil.virtual_memory().available
    except ImportError:
        available = 8 * 1024 ** 3
    per = width * height * supersample * supersample * BYTES_PER_PIXEL + MODEL_BYTES
    return max(1, min(cpus - 1 if cpus > 2 else cpus, int(available * 0.6 // per)))


def _vmd_camera(keys, index: int, fps: float) -> tuple:
    from mvcodec import mmd_render

    c = mmd_render.camera_from_vmd(keys, index / fps * 30)
    return c.eye.tolist(), c.target.tolist(), c.up.tolist(), float(c.fov)


def _cameras(dance, count: int, fps: float, aspect: float, scene_for_framing, log) -> list[tuple]:
    from mvcodec import mmd_render

    if dance.camera_keys:
        return [_vmd_camera(dance.camera_keys, i, fps) for i in range(count)]
    # カメラの VMD が無ければ、踊りの全部の姿勢が入る正面の固定のカメラ
    step = max(1, len(dance.skins) // 24)
    points = np.concatenate([scene_for_framing.posed(dance.skins[k])[0] for k in range(0, len(dance.skins), step)])
    c = mmd_render.framing_camera(points, aspect)
    log("カメラ: VMD のカメラが無いので、踊り全体が入る正面の固定のカメラにします")
    return [(c.eye.tolist(), c.target.tolist(), c.up.tolist(), float(c.fov))] * count


def _choose_encoder(job: VideoJob) -> list[str]:
    if job.encoder != "auto":
        return [job.encoder]
    return ["h264_amf", "libx264"]


def _encode_args(encoder: str, crf: int) -> list[str]:
    if encoder == "h264_amf":
        # AMD の GPU。品質を固定 (qp) にする
        return ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf)]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf)]


def encode(frames_dir: Path, fps: float, output: Path, job: VideoJob, seconds: float, log) -> dict:
    """コマを MP4 にする。音声があれば AAC で入れ、長さを seconds (音声の長さ) にそろえる。確かめてから名前を付ける。"""
    temp = output.with_name(output.stem + ".part" + output.suffix)
    errors = []
    for encoder in _choose_encoder(job):
        cmd = [job.ffmpeg, "-y", "-v", "error", "-framerate", f"{fps:g}", "-i", str(frames_dir / FRAME_PATTERN)]
        if job.audio:
            cmd += [*(["-ss", f"{job.start:.6f}"] if job.start else []), "-i", str(job.audio), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-ar", "44100"]
        cmd += [*_encode_args(encoder, job.crf), "-pix_fmt", "yuv420p", "-r", f"{fps:g}", "-t", f"{seconds:.6f}",
                "-movflags", "+faststart", str(temp)]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode == 0:
            break
        errors.append(f"{encoder}: {result.stderr.strip()[-400:]}")
        log(f"エンコーダー {encoder} が使えませんでした。次を試します")
        temp.unlink(missing_ok=True)
    else:
        raise RenderError("FFmpeg で動画にできませんでした: " + " / ".join(errors))
    info = probe_media(temp, job.ffprobe, job.ffmpeg)
    expected = int(round(seconds * fps))
    problems = []
    width, height, _ = job.size()
    if (info.get("width"), info.get("height")) != (width, height):
        problems.append(f"大きさが {info.get('width')}x{info.get('height')} (期待 {width}x{height})")
    if abs(info.get("frames", 0) - expected) > 1:
        problems.append(f"コマが {info.get('frames')} (期待 {expected})")
    if job.audio and "audio_duration" not in info:
        problems.append("音声がありません")
    if problems:
        temp.unlink(missing_ok=True)
        raise RenderError("できた動画がおかしいので捨てました: " + "、".join(problems))
    os.replace(temp, output)
    info["encoder"] = encoder
    return info


def render_video(job: VideoJob, log=print, cancel=None, progress=None, renderer_chosen=None) -> dict:
    """VideoJob どおりに MP4 を作り、計測と確かめの結果 (dict) を返す。

    job.start があれば、曲と踊りのその秒から job.seconds (無ければ終わりまで) だけを描く。cancel (引数なしで真偽を返す関数) が
    真になったら RenderCancelled を投げる。progress は、踊りの姿勢を計算している間は ("pose", 済んだコマ, 全部のコマ)、描いている間は
    ("frames", 描いたコマ, 描くコマ) で呼ぶ。renderer_chosen は、描き始める前に、実際に使う描き手 ("cpu" か "gpu") で 1 回呼ぶ。描けたコマは作業フォルダーに残すので、同じ設定でもう一度呼ぶと続きから描く。
    """
    def check_cancel():
        if cancel is not None and cancel():
            raise RenderCancelled("描くのを中止しました")

    from image_mode import rig_anim
    from mvcodec import mmd, mmd_render

    for label, path in (("モデル", job.pmx), ("モーション", job.motion), ("曲", job.audio),
                        ("カメラ", job.camera_motion), ("ステージ", job.stage), ("背景", job.background_image),
                        *[("表情", f) for f in job.face_motions]):
        if path and not Path(path).is_file():
            raise RenderError(f"{label}のファイルがありません: {path}")
    if job.preset not in RENDER_PRESETS:
        raise RenderError(f"段は {', '.join(RENDER_PRESETS)} のどれか: {job.preset}")
    if job.shadow_quality not in mmd_render.SHADOW_QUALITIES:
        raise RenderError(f"影の品質は {', '.join(mmd_render.SHADOW_QUALITIES)} のどれか: {job.shadow_quality}")
    if job.renderer not in RENDERERS:
        raise RenderError(f"描き手は {', '.join(RENDERERS)} のどれか: {job.renderer}")
    if job.pose not in POSES:
        raise RenderError(f"姿勢の計算は {', '.join(POSES)} のどれか: {job.pose}")
    width, height, fps = job.size()
    supersample = job.resolved_supersample()
    output = Path(job.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    work = Path(job.work_dir) if job.work_dir else output.with_name(output.stem + ".frames")
    work.mkdir(parents=True, exist_ok=True)
    report = {"preset": job.preset, "width": width, "height": height, "fps": fps, "supersample": supersample,
              "start": job.start}
    if job.start < 0:
        raise RenderError(f"始まりの秒は 0 以上: {job.start}")
    timings = {}

    seconds = job.seconds
    if job.audio:
        from image_mode import atlas
        audio_seconds = atlas.probe_duration(job.audio, job.ffmpeg)
        if audio_seconds is None:
            raise RenderError(f"曲の長さを読めませんでした: {job.audio}")
        if job.start >= audio_seconds:
            raise RenderError(f"始まり ({job.start:g} 秒) が曲の長さ ({audio_seconds:.2f} 秒) を超えています")
        left = audio_seconds - job.start
        if seconds and seconds > left:
            log(f"区間が曲の終わりを超えるので、曲の終わりまで ({left:.2f} 秒) を描きます")
        seconds = min(seconds, left) if seconds else left
    motion = job.motion
    temp_motion = None
    if motion and Path(motion).suffix.lower() == ".bvh":
        from mvcodec import bvh
        temp_motion = work / "motion_from_bvh.vmd"
        motion = str(bvh.ensure_vmd(motion, job.pmx, work, log=log))

    # 描き手を先に決める。CPU と GPU の画素は少し違うので、前と描き手が違えば、下でコマを描き直す
    settings = {"width": width, "height": height, "supersample": supersample,
                "background": (*job.background[:3], 255), "edges": job.edges, "self_shadow": job.self_shadow,
                "ground_shadow": job.ground_shadow, "shadow_quality": job.shadow_quality}
    gpu = None
    if job.renderer == "gpu":
        gpu, reason = _gpu_drawer(job, settings, log)
        if gpu is None:
            log(f"GPU の描き手を使えないので CPU で描きます: {reason}")
            report["renderer_fallback"] = reason
    report["renderer_used"] = "gpu" if gpu is not None else "cpu"
    if renderer_chosen is not None:
        renderer_chosen(report["renderer_used"])

    fingerprint = job_fingerprint(job, report["renderer_used"])
    settings_path = work / SETTINGS_FILE
    old = None
    if settings_path.exists():
        try:
            old = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = None
    if old != fingerprint:
        stale = sorted(work.glob("frame_*.png"))
        if stale:
            log(f"作業フォルダーのコマ ({len(stale)} 枚) は設定が違うので描き直します")
            for f in stale:
                f.unlink()
        settings_path.write_text(json.dumps(fingerprint, ensure_ascii=False, indent=1), encoding="utf-8")
    for leftover in work.glob("frame_*.png.tmp"):
        leftover.unlink()

    jobs = 1 if gpu is not None else (job.jobs or default_jobs(width, height, supersample))
    report["jobs"] = jobs
    offset = int(round(job.start * fps))

    def frame_paths(count):
        return [work / (FRAME_PATTERN % i) for i in range(count)]

    def missing_frames(frames):
        return [i for i, path in enumerate(frames) if not (path.exists() and frame_is_valid(path, width, height))]

    def weights_at(dance, i):
        frame = float(dance.frames[min(offset + i, len(dance.frames) - 1)])
        return {name: mmd.sample_morph(keys, frame) for name, keys in dance.morph_tracks.items()}

    # カメラの VMD があり、長さが先に分かり、使い回すコマが無く、別に描く者 (子プロセスか GPU のスレッド) がいるなら、
    # 姿勢ができたコマから描き始める (固定のカメラは全部の姿勢から決めるので重ねられない)
    count = max(1, int(math.ceil(seconds * fps - 1e-9))) if seconds is not None else None
    frames = frame_paths(count) if count is not None else None
    overlap = bool(OVERLAP_POSE_AND_RENDER and count is not None and (gpu is not None or jobs > 1)
                   and rig_anim.camera_keys_for(motion, job.face_motions, job.camera_motion)[0]
                   and len(missing_frames(frames)) == count)
    report["render_overlapped"] = overlap

    executor = writer = None
    futures = {}

    def start_drawing(todo_count):
        nonlocal executor, writer
        log(f"コマを描きます: {todo_count} 枚、{width}x{height} (縦横 {supersample} 倍で描いて縮める)、"
            + ("GPU" if gpu is not None else f"{jobs} プロセス") + ("、姿勢の計算と重ねる" if overlap else ""))
        if gpu is not None:
            executor, writer = ThreadPoolExecutor(max_workers=1), ThreadPoolExecutor(max_workers=GPU_WRITERS)
        elif jobs > 1:
            # 子プロセスの numpy が CPU の数だけスレッドを作ると、プロセスを並べたときに取り合って遅くなる
            for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
                os.environ.setdefault(name, "1")
            executor = ProcessPoolExecutor(max_workers=jobs, initializer=_worker_init,
                                           initargs=(job.pmx, job.stage, settings, job.background_image))
        else:
            _worker_init(job.pmx, job.stage, settings, job.background_image)

    def submit(i, task):
        # map ではなく submit: 中止のとき、まだ始まっていないコマを捨てられるように
        if gpu is not None:
            futures[i] = executor.submit(gpu.render_one, task, writer)
        elif executor is not None:
            futures[i] = executor.submit(_render_one, task)
        else:
            futures[i] = task      # 1 プロセス: 結果を読むときにこのプロセスで描く

    def results(todo):
        for i in todo:
            item = futures[i]
            if executor is None:
                yield _render_one(item)
                continue
            result = item.result()
            if len(result) == 4:
                result[3].result()   # PNG を書き終えるまで待つ
            yield result[:3]

    frame_times, peaks = [], []
    cpu = None
    cancelled = False
    callback_s = 0.0
    try:
        render_start = time.perf_counter()
        if overlap:
            check_cancel()
            start_drawing(count)

        def on_frame(dance, number, skin):
            nonlocal callback_s
            began = time.perf_counter()
            i = number - offset
            if 0 <= i < count:
                check_cancel()
                submit(i, (i, str(frames[i]), skin.copy(), weights_at(dance, i), _vmd_camera(dance.camera_keys, offset + i, fps)))
            callback_s += time.perf_counter() - began

        start = time.perf_counter()
        dance = rig_anim.PosedDance(job.pmx, motion, seconds=None if seconds is None else job.start + seconds, rate=fps,
                                    log=log, face_vmds=job.face_motions, expressions=job.expressions,
                                    physics=None if job.physics == "off" else job.physics,
                                    camera_vmd=job.camera_motion, batched=job.pose == "batched",
                                    on_frame=on_frame if overlap else None,
                                    progress=None if progress is None else functools.partial(progress, "pose"))
        timings["pose_s"] = round(time.perf_counter() - start - callback_s, 2)
        if seconds is None:
            seconds = (len(dance.frames) - 1) / fps - job.start
            if seconds <= 0:
                raise RenderError(f"始まり ({job.start:g} 秒) が踊りの長さを超えています")
            count = max(1, int(math.ceil(seconds * fps - 1e-9)))
            frames = frame_paths(count)
        report.update(seconds=round(seconds, 4), frames=count)

        todo = list(range(count)) if overlap else missing_frames(frames)
        reused = count - len(todo)
        if reused:
            log(f"できているコマ {reused} 枚を使い、残り {len(todo)} 枚を描きます")
        report["frames_reused"] = reused
        model_scene = gpu.scene if gpu is not None else mmd_render.Scene(dance.model, Path(job.pmx).parent, log=log)
        report["warnings"] = list(model_scene.warnings)
        cameras = _cameras(dance, offset + count, fps, width / height, model_scene, log)[offset:]

        def task(i):
            return (i, str(frames[i]), dance.skins[min(offset + i, len(dance.skins) - 1)], weights_at(dance, i), cameras[i])

        if todo:
            try:
                import psutil
                psutil.cpu_percent(None)
            except ImportError:
                psutil = None
            if not overlap:
                render_start = time.perf_counter()
                check_cancel()
                start_drawing(len(todo))
            for i in todo:
                if i not in futures:   # 重ねたとき: 踊りより後のコマ (最後の姿勢のまま) はここで
                    submit(i, task(i))
            step = max(1, len(todo) // 20)
            done = 0
            for _, took, peak in results(todo):
                frame_times.append(took)
                peaks.append(peak)
                done += 1
                if progress is not None:
                    progress("frames", done, len(todo))
                if done % step == 0 or done == len(todo):
                    log(f"  {done}/{len(todo)} 枚")
                if done < len(todo):
                    check_cancel()
            if psutil:
                cpu = psutil.cpu_percent(None)
        timings["render_s"] = round(time.perf_counter() - render_start, 2)
    except RenderCancelled:
        cancelled = True
        raise
    finally:
        for pool in (executor, writer):
            if pool is not None:
                pool.shutdown(wait=not cancelled, cancel_futures=True)
    if frame_times:
        timings["frame_s_mean"] = round(float(np.mean(frame_times)), 3)
        timings["frame_s_max"] = round(float(np.max(frame_times)), 3)
    report["worker_peak_ram_mib"] = round(max(peaks) / 1024 ** 2, 1) if peaks and max(peaks) else None
    report["cpu_percent_system"] = cpu
    missing = [i for i, path in enumerate(frames) if not frame_is_valid(path, width, height)]
    if missing:
        raise RenderError(f"描けなかったコマがあります: {missing[:10]}")
    start = time.perf_counter()
    info = encode(work, fps, output, job, seconds, log)
    timings["encode_s"] = round(time.perf_counter() - start, 2)
    report["output"] = str(output)
    report["output_bytes"] = output.stat().st_size
    report["frames_bytes"] = sum(p.stat().st_size for p in frames)
    report["probe"] = info
    if job.audio:
        report["av_offset_s"] = round(abs(info.get("video_duration", 0) - info.get("audio_duration", 0)), 4)
    try:
        import psutil
        memory = psutil.Process().memory_info()
        report["main_peak_ram_mib"] = round((getattr(memory, "peak_wset", None) or memory.rss) / 1024 ** 2, 1)
    except ImportError:
        pass
    report["timings"] = timings
    if not job.keep_frames:
        for path in frames:
            path.unlink(missing_ok=True)
        settings_path.unlink(missing_ok=True)
        if temp_motion is not None:
            temp_motion.unlink(missing_ok=True)
        try:
            work.rmdir()
        except OSError:
            pass  # ほかのファイルがあれば残す
    log(f"動画: {output} ({report['output_bytes'] / 1024 ** 2:.1f} MiB、{count} コマ、{seconds:.2f} 秒、"
        f"エンコーダー {info['encoder']})")
    return report


def job_to_dict(job: VideoJob) -> dict:
    return asdict(job)
