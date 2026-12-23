"""Windows 版の、作っている間の進み具合: 段階の一覧・作るスレッドからの通知・画面に出す文 (計算は build_progress.py)。

- plan(jobs, options): 設定から、実行する段階を順に並べる (無い段階は入れない)
- Reporter: 作るスレッドが使う。ProgressEvent を画面のキューに入れるだけで、画面には触らない
- texts(tr, snapshot): BuildProgress.tick の値から、画面に出す 2 つの文 (段階, ％と残り)

画面 (video_player_gui.py) から import する。tkinter は使わない。
"""
from __future__ import annotations

import json
import math
import struct
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

# convert.py の STAGE_ENV・STAGE_LINE_PREFIX と同じ (convert.py は numpy などを読むので、画面からは import しない)
STAGE_ENV = "BVP_STAGE_PROGRESS"
STAGE_LINE_PREFIX = "@bvp-progress "
# 同じ段階の「済んだ数」を画面へ送る間隔 (秒)
REPORT_INTERVAL = 0.5
# settings.json の中の履歴の名前
HISTORY_SETTING = "progress_history"

# 履歴が無いときの初期値: 1 単位 (コマ・秒・1 回) あたりの秒。Ryzen 9 (32 スレッド)・RX 9070 XT で測った値で、
# 使うときは今回の速さで補正する (docs/research/progress_eta.md)。(決まった分, 1000 マスあたり)
RATES = {
    "analyze_auto": {"cpu": (0.033, 0.0004), "gpu": (0.055, 0.0)},   # 10 fps のとき
    "analyze": {"cpu": (0.0005, 0.00004), "gpu": (0.0005, 0.00005)},
    "convert": {"cpu": (0.0080, 0.0016), "gpu": (0.0150, 0.00125)},
    "convert_vox": (0.01, 0.00025),
    "check": (0.0045, 0.00017),
    "check_volume": (0.008, 0.0),
    "check_vox": (0.002, 0.00022),                                  # .vox・MMD (立体のマス)
    "clip": {"cpu": (0.0, 0.00035), "gpu": (0.055, 0.0)},            # MMD を 1 枚描く (画素)
    "image": (0.0004, 0.0000078),                                   # 画像モードのシートに 1 コマ並べる (画素)
    "image_sheets": (0.0, 0.000022),                                # シートの書き出し (画素)
    "image_sheets_best": (0.0, 0.0001),                             # PNG を最適化するとき
}
START_SECONDS = {"cpu": 0.35, "gpu": 2.8}
AUDIO_RATE = 0.018
THUMBNAIL_SECONDS = 0.07
PERSON_START_SECONDS = 7.0
PERSON_RATE = 0.13
MMD_POSE_RATE = 0.035
FIGURE_POSE_RATES = {"off": 0.021, "light": 0.028, "standard": 0.065, "full": 0.09}   # 物理の強さごと、1 コマあたり
BATCHED_POSE = 0.65             # 姿勢をまとめて計算するとき (GPU で速く作る) の倍率
MMD_VOXEL_RATE = 0.08
ASSEMBLE_RATE = 0.0002
CLIP_START_SECONDS = {"cpu": 5.0, "gpu": 0.5}
FIGURE_SECONDS = {"standard": 5.0, "high": 9.0, "max": 19.0, "mesh": 20.0}   # 姿勢の後、部品とテクスチャを作る
FIGURE_FPS = 30                # 人物の踊りの姿勢を計算する速さ (image_mode.rig_anim.ANIMATION_RATE)


def _rate(kind, cells):
    def one(pair):
        return pair[0] + pair[1] * cells / 1000
    table = RATES[kind]
    return {name: one(pair) for name, pair in table.items()} if isinstance(table, dict) else one(table)


def _pose_rate(pose):
    physics, device = pose.split(":")
    return FIGURE_POSE_RATES.get(physics, FIGURE_POSE_RATES["standard"]) * (BATCHED_POSE if device == "gpu" else 1)


def frame_total(job, fps):
    """動画 1 本のコマ数。長さが分からなければ None。"""
    if job.get("frames"):
        return job["frames"]
    if job["kind"] == "still":
        return 1
    if job.get("seconds") is None:
        return None
    return max(1, int(job["seconds"] * fps + 1e-6) + (1 if job["kind"] == "mmd" else 0))


def _key(kind, method="-", size="-", dither="-", device="-"):
    return f"{kind}|{method}|{size}|{dither}|{device}"


def plan(jobs, options) -> list[dict]:
    """作る順に並べた段階の一覧 (build_progress.BuildProgress の stages)。

    jobs の 1 つは {"id", "kind": video・still・vox・mmd, "seconds" (分からなければ None), "frames", "block": ブロックモードで
    作るか, "width", "height", "mode", "depth", "size" (.vox・MMD の大きさの名前), "cells" (.vox のマスの数), "anamorphic",
    "person": 切り抜きのモデル, "person_late": 切り抜くのは色を選ぶためだけ (自動パレットのとき、音声の後), "audio", "song", "flat": 2D 版も, "background": {"seconds", "width", "height"},
    "clip_frames": MMD を描くコマ数, "clip_poses": そのために姿勢を計算するコマ数, "clip": 描く段, "clip_size", "clip_device": cpu か gpu,
    "figure": MMD の人物の細かさ, "figure_seconds", "pose": 姿勢の計算の仕方 (物理:cpu か gpu)}。
    options は {"fps", "palette", "dither", "flat_dither", "device", "extra": 履歴を分ける設定の印, "image": {"width",
    "height", "frames", "rounds", "method"} か None}。
    """
    stages = []
    fps, dither, palette = options["fps"], options["dither"], options["palette"]
    device = "cpu" if options["device"] == "cpu" else "auto"
    extra = options.get("extra", "")

    def add(name, kind, units, default, key, label=None, video=None, group="python", frames=False, device_from="convert"):
        stages.append({"id": name, "kind": kind, "label": label or kind, "video": video, "units": units, "key": key,
                       "default": default, "group": group, "frames": frames, "device_from": device_from})

    def person(job, video, count):
        # モデルの読み込みは動画の長さに関係ないので、切り抜きとは別に数える (最初の知らせまで)
        add(f"{job['id']}:person_start", "person_start", 1, PERSON_START_SECONDS, _key("person_start", job["person"]), "person", video, "ai")
        add(f"{job['id']}:person", "person", count, PERSON_RATE, _key("person", job["person"]), video=video, group="ai", frames=True)

    def converter(job, video, prefix, label, count, mode, width, height, colours, marks=""):
        size = job.get("size", "-") if mode == "vox" else f"{width}x{height}"
        if mode not in ("vox", "screen"):
            size += f"x{job['depth']}"
        method = f"{mode}:{palette}{extra}{marks}"
        name = f"{job['id']}:{prefix}"
        if mode == "vox":
            # .vox の変換は GPU を使わない (convert.py の convert_vox)
            add(name + "start", "start", 1, START_SECONDS["cpu"], _key("start", "vox"), "start", video, "start")
            add(name + "convert", "convert", count, _rate("convert_vox", job.get("cells") or 40_000), _key("convert", method, size),
                label, video, frames=True)
            return
        cells = width * height
        add(name + "start", "start", 1, dict(START_SECONDS), _key("start", device=device), label or "start", video, "start")
        # 自動パレットは場面ごとに作るので、時間はコマの数より動画の長さで決まる (1 コマあたりは fps に反比例)
        auto = palette == "auto"
        rates = {used: rate * 10 / fps for used, rate in _rate("analyze_auto", cells).items()} if auto else _rate("analyze", cells)
        add(name + "analyze", "analyze", count, rates,
            _key("analyze", f"{method}@{fps:g}" if auto else method, size, colours, device), label, video,
            "palette" if auto else "python", frames=True)
        add(name + "convert", "convert", count, _rate("convert", cells),
            _key("convert", method, size, colours, device), label, video, frames=True)

    counts = [frame_total(job, fps) for job in jobs]
    for video, (job, count) in enumerate(zip(jobs, counts), 1):
        if not job["block"]:
            continue
        name, mode = job["id"], job["mode"]
        seconds = job.get("seconds")
        if job["kind"] == "mmd":
            height = _key("mmd", size=job.get("size", "-"))
            add(f"{name}:mmd", "mmd", count, MMD_POSE_RATE, height, video=video, frames=True)
            add(f"{name}:mmd_voxels", "mmd_voxels", count, MMD_VOXEL_RATE, height.replace("mmd", "mmd_voxels", 1), video=video,
                frames=True)
        add(f"{name}:thumbnail", "thumbnail", 1, THUMBNAIL_SECONDS, _key("thumbnail"), video=video, group="ffmpeg")
        late = job.get("person_late", False)
        cut_out = job.get("person") and (not late or palette == "auto")
        if cut_out and not late:
            person(job, video, count)
        if job.get("audio", True) and job["kind"] == "video" and not job.get("background"):
            add(f"{name}:audio", "audio", seconds, AUDIO_RATE, _key("audio"), video=video, group="ffmpeg")
        if cut_out and late:
            person(job, video, count)
        marks = (":stage" if job.get("anamorphic") else "") + (":weight" if cut_out and mode == "screen" else "")
        converter(job, video, "", None, count, mode, job["width"], job["height"], dither, marks)
        if job.get("song"):
            add(f"{name}:audio", "audio", seconds, AUDIO_RATE, _key("audio"), video=video, group="ffmpeg")
        if job.get("flat"):
            width, height = job.get("flat_size", (job["width"], job["height"]))
            converter(job, video, "flat.", "flat", count, "screen", width, height, options.get("flat_dither", dither))
        background = job.get("background")
        if background:
            length = background["seconds"]
            frames = None if length is None else max(1, int(length * fps + 1e-6))
            add(f"{name}:bg.audio", "audio", length, AUDIO_RATE, _key("audio"), "background", video, "ffmpeg")
            before = len(stages)
            converter(job, video, "bg.", "background", frames, "screen", background["width"], background["height"], dither)
            for stage in stages[before:]:
                stage["frames"] = False   # 背景の映像のコマ数は、人物の動画とは別
    if any(job["block"] for job in jobs):
        used = [(job, count) for job, count in zip(jobs, counts) if job["block"]]
        # 確かめるもの (コマの数, 1 コマあたりの秒)。長さの分からない動画は数えない (読めない動画が 1 本あっても、ほかの
        # 動画の残り時間は出す)
        shown = []
        for job, count in used:
            cells = job["width"] * job["height"]
            shown.append((count or 0, _rate("check_vox", job.get("cells") or 40_000) if job["mode"] == "vox"
                          else _rate("check" if job["mode"] == "screen" else "check_volume", cells)))
            if job.get("flat"):
                shown.append((count or 0, _rate("check", cells)))
        total = sum(count for count, _ in shown) or None
        rate = sum(count * each for count, each in shown) / total if total else shown[0][1]
        modes = {job["mode"] for job, _ in used}
        kind = "vox" if "vox" in modes else "volume" if modes != {"screen"} else "screen"
        largest = max(used, key=lambda pair: pair[0]["width"] * pair[0]["height"])[0]
        size = f"{largest['width']}x{largest['height']}"
        add("assemble", "assemble", total, ASSEMBLE_RATE, _key("assemble", kind, size))
        add("check", "check", total, rate, _key("check", kind, size))
    for video, job in enumerate(jobs, 1):
        if job.get("clip_frames"):
            add(f"{job['id']}:clip_pose", "clip_pose", job.get("clip_poses"), _pose_rate(job["pose"]),
                _key("clip_pose", job["pose"]), "clip", video, "mmd")
            add(f"{job['id']}:clip", "clip", job["clip_frames"],
                {used: rate + CLIP_START_SECONDS[used] / job["clip_frames"]
                 for used, rate in _rate("clip", math.prod(job["clip_size"])).items()},
                _key("clip", job["clip"], device=job["clip_device"]), video=video, group="mmd", device_from="clip")
    for video, job in enumerate(jobs, 1):
        if job.get("figure"):
            length = job.get("figure_seconds")
            add(f"{job['id']}:figure_pose", "figure_pose", None if length is None else round(length * FIGURE_FPS) + 1,
                _pose_rate(job["pose"]), _key("figure_pose", job["pose"]), "figure", video, "mmd")
            add(f"{job['id']}:figure", "figure", 1, FIGURE_SECONDS.get(job["figure"], 9.0), _key("figure", job["figure"]), video=video, group="mmd")
    image = options.get("image")
    if image:
        size, pixels = f"{image['width']}x{image['height']}", image["width"] * image["height"]
        sheets = "image_sheets_best" if image.get("optimize") else "image_sheets"
        for number in range(1, image["rounds"] + 1):
            add(f"image:{number}:frames", "image", image["frames"], _rate("image", pixels), _key("image", image["method"], size))
            add(f"image:{number}:sheets", "image_sheets", image["frames"], _rate(sheets, pixels),
                _key("image_sheets", image["method"], size))
    return stages


# ---- 作るスレッドからの通知

@dataclass(frozen=True)
class ProgressEvent:
    """画面のキューに入れる進捗の知らせ。タプルは「作り終えた」の知らせ (video_player_gui の _drain_messages) なので使わない。"""
    build: int      # 何回目の作成か (前の作成の遅れて届いた知らせを捨てる)
    op: str         # build_progress.BuildProgress のメソッドの名前
    args: tuple


class Reporter:
    """作るスレッドで、今の段階と済んだ数を知らせる。段階の名前は「<動画 ID>:<prefix><種類>」(video が None なら種類だけ)。"""

    def __init__(self, put, build, clock=time.monotonic):
        self._put, self._build, self._clock = put, build, clock
        self.video: str | None = None
        self.prefix = ""
        self.converting = False
        self._sent: dict[str, float] = {}
        self._running: str | None = None

    def _send(self, op, *args):
        self._put(ProgressEvent(self._build, op, args))

    def _name(self, kind):
        return f"{self.video}:{self.prefix}{kind}" if self.video is not None else kind

    def begin(self, kind):
        self._running = self._name(kind)
        self._send("begin", self._running, self._clock())

    def end(self, kind=None):
        name = self._running if kind is None else self._name(kind)
        if name is not None:
            self._send("end", name, self._clock())
        self._running = None

    def report(self, kind, done, total=None):
        name, now = self._name(kind), self._clock()
        if done != total and now - self._sent.get(name, -math.inf) < REPORT_INTERVAL:
            return
        self._sent[name] = now
        self._send("report", name, done, total, now)

    def device(self, name, source="convert"):
        """処理 source が実際に使った CPU/GPU (変換は convert.py、"clip" は MMD を動画に描く処理)。"""
        self._send("device", name, source)

    def update(self, stage):
        """長さを調べて分かった量・条件を、段階に入れる。"""
        self._send("update", stage["id"], {key: stage[key] for key in ("units", "key", "default")})

    def drop(self, video_number):
        """動画 1 本 (何本目か) が作れなかった。残りの段階を外す。"""
        self._running = None
        self._send("drop_video", video_number, self._clock())

    @contextmanager
    def part(self, prefix):
        """prefix の付いた段階 (2D 版 "flat."・背景の映像 "bg.")。"""
        before, self.prefix = self.prefix, prefix
        try:
            yield
        finally:
            self.prefix = before

    @contextmanager
    def converter(self):
        """convert.py を起動している間。_run が機械用の行を頼み、converter_line に渡す。"""
        self.begin("start")
        self.converting = True
        try:
            yield
            self.end()
        finally:
            self.converting = False

    def converter_line(self, line) -> bool:
        """convert.py の出力の 1 行。機械用の行なら知らせて真 (ログには出さない)。"""
        if not line.startswith(STAGE_LINE_PREFIX):
            return False
        try:
            note = json.loads(line[len(STAGE_LINE_PREFIX):])
            stage, done, total = str(note["stage"]), note["done"], note["total"]
        except (ValueError, KeyError, TypeError):
            return True   # 途中で切れた行。次の知らせで追いつく
        if note.get("device"):
            self.device(str(note["device"]))
        if done == 0:
            self.begin(stage)
            if not total:
                return True
        self.report(stage, done, total)
        return True


class ImageNotes:
    """convert_image_mode.build の progress: シートに並べたコマ・書き出したコマ・人物を、段階の知らせにする。
    サブパック (Tier ごと) は、並べる → 書き出すを Tier の数だけくり返す。"""

    def __init__(self, notes):
        self.notes, self.round, self.phase, self.done = notes, 0, None, 0

    def __call__(self, phase, amount, total=None):
        if phase == "figure":
            self.notes.video = amount
            self.notes.begin("figure_pose")
            return
        if phase == "pose":
            self.notes.report("figure_pose", amount, total)
            if amount == total:
                self.notes.begin("figure")   # 残りは、人物の部品とテクスチャを作る所 (数えられない)
            return
        self.notes.video = None
        if phase != self.phase:
            if phase == "frames":
                self.round += 1
            self.phase, self.done = phase, 0
            self.notes.begin(f"image:{self.round}:{phase}")
        self.done += amount
        self.notes.report(f"image:{self.round}:{phase}", self.done)


class _Silent(Reporter):
    """画面が無いとき (テスト・スクリプトの代わりのオブジェクト)。何も知らせない。"""

    def __init__(self):
        super().__init__(lambda _event: None, 0)

    @contextmanager
    def converter(self):
        yield


def reporter_of(app) -> Reporter:
    """app の作成の Reporter。無ければ何もしないもの。"""
    return getattr(app, "progress_notes", None) or _Silent()


# ---- 画面に出す文

def remaining_text(tr, minutes: int) -> str:
    if minutes < 1:
        return tr("progress.less")
    if minutes < 60:
        return tr("progress.minutes", minutes=minutes)
    hours, rest = divmod(minutes, 60)
    return tr("progress.hours", hours=hours, minutes=rest) if rest else tr("progress.hours_even", hours=hours)


def elapsed_text(tr, seconds: float) -> str:
    total = max(1, math.floor(seconds + 0.5))
    hours, minutes, rest = total // 3600, total // 60 % 60, total % 60
    if hours:
        return tr("progress.time_hours", hours=hours, minutes=minutes, seconds=rest)
    return tr("progress.time_minutes", minutes=minutes, seconds=rest) if minutes else tr("progress.time_seconds", seconds=rest)


def texts(tr, snapshot) -> tuple[str, str]:
    """(段階の文, ％と残りの文)。"""
    stage = ""
    if snapshot["label"]:
        stage = tr(f"progress.stage.{snapshot['label']}")
        if snapshot["video"] and snapshot["videos"] > 1:
            stage = tr("progress.of_videos", stage=stage, index=snapshot["video"], total=snapshot["videos"])
    state = snapshot["state"]
    if state == "running":
        return stage, tr("progress.status", percent=snapshot["percent"], remaining=remaining_text(tr, snapshot["minutes"]))
    if state == "calculating":
        return stage, tr("progress.calculating")
    return stage, tr("progress.done", time=elapsed_text(tr, snapshot["elapsed"])) if state == "done" else ""


# ---- 長さを調べる (作るのを待たせないよう、画面とは別のスレッドで呼ぶ)

def vmd_seconds(path) -> float | None:
    """踊り (.vmd) の最後のキーの秒。全部のキーを読まずに、フレーム番号だけを見る。読めなければ None。"""
    import numpy as np

    try:
        data = Path(path).read_bytes()
        if not data.startswith(b"Vocaloid Motion Data"):
            return None
        start = 30 + (20 if b"0002" in data[:30] else 10)
        count = struct.unpack_from("<I", data, start)[0]
        keys = np.frombuffer(data, np.dtype([("name", "S15"), ("frame", "<u4"), ("rest", "V92")]), count, start + 4)
        return float(keys["frame"].max()) / 30 if count else 0.0
    except (OSError, ValueError, struct.error):
        return None


def vox_info(path) -> tuple[int, tuple[int, int, int]] | None:
    """.vox の (コマ数, 最初のモデルの大きさ)。読めなければ None。"""
    try:
        data = Path(path).read_bytes()
        mark = b"SIZE" + struct.pack("<II", 12, 0)
        count, first = data.count(mark), data.find(mark)
        return (count, struct.unpack_from("<3I", data, first + len(mark))) if count else None
    except (OSError, struct.error):
        return None
