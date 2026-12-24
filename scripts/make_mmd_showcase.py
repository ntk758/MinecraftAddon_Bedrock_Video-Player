"""CurseForge で見せる MMD の画像モードのショーケース (.mcaddon) を作る (docs/research/mmd_image_mode_design_2026-11.md の 6 章)。

    python scripts/make_mmd_showcase.py --pmx Alicia_solid.pmx --bvh 94_05.bvh -o dist/mmd_showcase.mcaddon

- ダンス: CMU のモーションキャプチャ (BVH) を、モデルの骨に移し替える (mvcodec/bvh.py)。
- 曲: ショーケースの自作の曲 (scripts/make_demo_video.py の music) を、ダンスの長さで作る。
- 表情: BVH には表情が無いので、まばたきと、曲の拍に合わせた口の開け閉めの VMD をここで作る (モーフ名は --blink・--mouth)。
- カメラ: 踊る人の周りを 1 周 (--orbit-seconds 秒) ゆっくり回り、少し上下するカメラの VMD を作る (/<名前空間>:mmdcamera で見る)。
- 人物: 画像モードのガラスケース、細かさ high、物理 standard (--detail・--physics で変えられる)。

素材の規約 (2026-11-22 に確認):
- CMU Graphics Lab Motion Capture Database: 研究でも商用でも自由に使える。"The data used in this project was obtained
  from mocap.cs.cmu.edu." と書く。BVH にした Bruce Hahne も制限を足していない。
- ニコニ立体ちゃん (Alicia Solid): 個人が作った二次創作物 (このアドオンの板・テクスチャ・アニメーション) は配れる。
  元の PMX は配れない (このスクリプトはアドオンに PMX を入れない)。暴力的な表現・政治・宗教などには使わない。
"""
from __future__ import annotations

import argparse
import math
import struct
import sys
import tempfile
import wave
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import convert_image_mode  # noqa: E402
from mvcodec import bvh, mmd  # noqa: E402

SAMPLE_RATE = 44100
BEAT_SECONDS = 0.5   # 自作の曲は 120 BPM


def write_song(path: Path, seconds: float) -> None:
    from make_demo_video import music
    audio = (music(duration=seconds, rate=SAMPLE_RATE) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(audio.tobytes())


def face_vmd(path: Path, seconds: float, blink: str, mouth: str) -> None:
    """まばたき (4 秒ごと) と、拍に合わせた口の開け閉め (表と裏で大きさを変える) の表情の VMD。"""
    keys = []
    frames = int(seconds * 30)
    for start in range(60, frames, 120):
        keys += [(blink, start, 0.0), (blink, start + 3, 1.0), (blink, start + 6, 0.0)]
    beat = int(BEAT_SECONDS * 30)
    for n, start in enumerate(range(0, frames, beat)):
        open_ = 0.8 if n % 2 == 0 else 0.4
        keys += [(mouth, start, 0.0), (mouth, start + beat // 3, open_), (mouth, start + beat - 2, 0.0)]
    out = bytearray(b"Vocaloid Motion Data 0002".ljust(30, b"\0") + b"showcase".ljust(20, b"\0"))
    out += struct.pack("<I", 0)
    out += struct.pack("<I", len(keys))
    for name, frame, weight in keys:
        out += name.encode("shift_jis").ljust(15, b"\0") + struct.pack("<I", frame) + struct.pack("<f", weight)
    out += struct.pack("<I", 0) * 3
    path.write_bytes(bytes(out))


def camera_vmd(path: Path, seconds: float, orbit_seconds: float, height: float, distance: float) -> None:
    """踊る人の周りを回るカメラの VMD (1 秒 2 個のキー、間は直線)。注視点は胸の高さ、少し見下ろす。"""
    keys = []
    for n in range(int(seconds * 2) + 1):
        t = n / 2
        turn = 2 * math.pi * t / orbit_seconds
        # 上から少し見下ろす (mvcodec.mmd.camera_eye の向きでは、x が負のとき目が注視点より上)
        tilt = -math.radians(10 + 6 * math.sin(2 * math.pi * t / (orbit_seconds / 2)))
        keys.append((int(round(t * 30)), -distance, (0.0, height, 0.0), (tilt, turn, 0.0), 30))
    out = bytearray(b"Vocaloid Motion Data 0002".ljust(30, b"\0") + b"showcase".ljust(20, b"\0"))
    out += struct.pack("<I", 0) + struct.pack("<I", 0)
    out += struct.pack("<I", len(keys))
    linear = bytes([20, 107, 20, 107] * 6)
    for frame, dist, centre, rotation, fov in keys:
        out += struct.pack("<I", frame) + struct.pack("<f", dist) + struct.pack("<3f", *centre)
        out += struct.pack("<3f", *rotation) + linear + struct.pack("<I", fov) + bytes([0])
    out += struct.pack("<I", 0) * 2
    path.write_bytes(bytes(out))


MMD_ID = "mmd"
MMD_TITLES = {"block": "MMD: Block figure", "figure": "MMD: Glass case figure", "video": "MMD: Rendered video"}
CREDITS = """Block & Image Video Player - showcase credits

Model: Alicia Solid (ニコニ立体ちゃん). Rules: https://3d.nicovideo.jp/alicia/rule.html
  This add-on contains only what was made from the model (voxels, textures, animation), not the model file.
Dance: CMU Graphics Lab Motion Capture Database.
  The data used in this project was obtained from mocap.cs.cmu.edu.
Music: made for this add-on.
"""


class _Headless:
    """Windows 版の作る処理 (PackBuilderApp._build_pack) を、画面を作らずに呼ぶための代わり。
    showcase を、利用者が Windows 版で作るものと同じ道で作る (tests/test_gui_mmd_rendered.py と同じ形)。"""

    def __init__(self):
        import queue
        import threading

        from gui_i18n import Translator

        class Var:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

        self.tr = Translator("en")
        self.messages = queue.Queue()
        self.keyframe_interval_var = Var(30)
        self.perceptual_var = Var(True)
        self.image_combine_var = Var(False)
        self.namespace_var = Var("")
        self.image_priority_key, self.image_tier_key = "quality", "2"
        self.cancel_event = threading.Event()
        self.active_processes = set()
        self.process_lock = threading.Lock()

    def __getattr__(self, name):
        import video_player_gui
        return getattr(video_player_gui.PackBuilderApp, name).__get__(self)


def _prepare_motion(pmx: Path, motion: Path, temp: Path, seconds: float, blink: str, mouth: str,
                    orbit_seconds: float, camera: bool) -> tuple[Path, float, Path, Path, Path | None]:
    """ダンス (BVH なら VMD に移し替える)・曲・表情・カメラの VMD を作る。戻り値は (ダンス, 秒, 曲, 表情, カメラ)。"""
    model = mmd.read_pmx(str(pmx))
    names = {m["name"] for m in model.morphs}
    for morph in (blink, mouth):
        if morph not in names:
            print(f"注意: モデルにモーフ {morph!r} がありません (表情はその分だけ動きません)", file=sys.stderr)
    if motion.suffix.lower() == ".bvh":
        skeleton = bvh.read_bvh(motion)
        seconds = min(seconds, (len(skeleton.motion) - 1) * skeleton.frame_time)
        motion = bvh.bvh_to_vmd(motion, str(pmx), temp / "dance.vmd", max_seconds=seconds)
    song = temp / "song.wav"
    write_song(song, seconds)
    face = temp / "face.vmd"
    face_vmd(face, seconds, blink, mouth)
    camera_path = None
    if camera:
        height = float(model.positions[:, 1].max())
        camera_path = temp / "camera.vmd"
        camera_vmd(camera_path, seconds, orbit_seconds, height * 0.6, height * 1.6)
    return Path(motion), seconds, song, face, camera_path


def build_showcase(base: Path, pmx: Path, motion: Path, output: Path, *, seconds: float, render_preset: str,
                   clip_seconds: float, detail: str, physics: str, block_height: int, block_fps: float = 10,
                   blink: str = "まばたき", mouth: str = "あ", orbit_seconds: float = 20.0, camera: bool = True,
                   log=print) -> dict:
    """前の showcase (base) のブロックの動画に、MMD の 3 つの見せ方を足したオールインワンの .mcaddon を作る。

    - ブロックのパック: base の動画 + MMD のブロックの立体 (ID mmd)。パック名・名前空間は base と同じ (UUID も同じ)。
    - 画像モードのパック (BP_image/・RP_image/、名前空間 <base の名前空間>_img): 水槽の人物 (ID mmd) + 描いた見せ場 (mmd_video)。
    - BP/credits.txt・BP_image/credits.txt にクレジット。元の PMX・VMD・MP4 は入れない。
    - どのパックの説明と metadata にも、作者 (by ntk758) を書く。
    戻り値: {"bytes", "block_ids", "image_ids"}。"""
    import gui_mmd
    import repack_addon
    import video_player_gui
    from pack_builder import build_addon, write_file_atomic

    base, pmx, motion, output = Path(base), Path(pmx), Path(motion), Path(output)
    with zipfile.ZipFile(base) as archive:
        base_videos = repack_addon.videos_of(archive)
        namespace = repack_addon.namespace_of(archive)
        pack_name = repack_addon.pack_name_of(archive)
    with tempfile.TemporaryDirectory(prefix="mmd-showcase-") as temp:
        temp = Path(temp)
        dance, seconds, song, face, camera_path = _prepare_motion(pmx, motion, temp, seconds, blink, mouth,
                                                                   orbit_seconds, camera)
        settings = {**gui_mmd.default_settings(), "pmx": str(pmx), "motion": str(dance), "audio": str(song),
                    "face_motions": [str(face)], "camera_motion": str(camera_path) if camera_path else None,
                    "render_preset": render_preset, "clip_start": 0.0, "clip_seconds": clip_seconds,
                    "detail": detail, "physics": physics, "figure": True, "rendered": False, "block": True}
        # 動画に描く見せ場は別の行にして、回るカメラ (人物の mmdcamera 用。近くて見下ろす) を渡さない。渡すと頭が
        # 切れた (実機の確認、2026-12-01)。カメラ無しなら、全身が入る固定のカメラ (mmd_render.framing_camera) で描く
        rendered = {**settings, "camera_motion": None, "figure": False, "rendered": True, "block": False}
        entries = [{"file_path": str(pmx), "video_id": MMD_ID, "thumb_sec": 0, "motion": str(dance),
                    "glass": gui_mmd.glass_settings(show)} for show in (settings, rendered)]
        app = _Headless()
        mmd_out = temp / "mmd.mcaddon"
        width = max(2, round(block_height * 16 / 9))
        video_player_gui.PackBuilderApp._build_pack(app, entries, mmd_out, pack_name, namespace, width, block_height,
                                                    block_fps, None, "full", "none", "cpu")
        messages = []
        while not app.messages.empty():
            messages.append(app.messages.get())
        for message in messages:
            if not isinstance(message, tuple):
                log(str(message))
        kind, text = [m for m in messages if isinstance(m, tuple)][-1]
        if kind != "success":
            raise RuntimeError(f"MMD の部分を作れませんでした: {text}")
        with zipfile.ZipFile(mmd_out) as archive:
            mmd_videos = repack_addon.videos_of(archive)
        for video in mmd_videos:
            video["title"] = MMD_TITLES["block"]
        image_path = mmd_out.with_name(f"{mmd_out.stem}{video_player_gui.IMAGE_MODE_SUFFIX}.mcaddon")
        with zipfile.ZipFile(image_path) as archive:
            image = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
        image_namespace, image_videos = convert_image_mode.read_image_videos_js(
            image["BP/scripts/image_videos.js"].decode("utf-8"))
        for video in image_videos:
            video["title"] = MMD_TITLES["video" if video["id"].endswith("_video") else "figure"]
        image["BP/scripts/image_videos.js"] = convert_image_mode.image_videos_js(image_videos, image_namespace).encode("utf-8")
        image["BP/credits.txt"] = CREDITS.encode("utf-8")
        image = convert_image_mode.refresh_image_files(image, credited=True)
        block_path = temp / "block.mcaddon"
        build_addon(block_path, base_videos + mmd_videos, pack_name, namespace, credited=True)
        with zipfile.ZipFile(block_path) as archive:
            files = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
    files["BP/credits.txt"] = CREDITS.encode("utf-8")
    for name, data in image.items():
        prefix = next((p for p in convert_image_mode.COMBINED_FOLDERS if name.startswith(p)), None)
        files[convert_image_mode.COMBINED_FOLDERS[prefix] + name[len(prefix):] if prefix else f"image/{name}"] = data
    write_file_atomic(output, convert_image_mode.zip_bytes(files))
    return {"bytes": output.stat().st_size, "block_ids": [v["id"] for v in base_videos + mmd_videos],
            "image_ids": [v["id"] for v in image_videos]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="MMD の画像モードのショーケースを作ります")
    parser.add_argument("--pmx", required=True, help="モデル (.pmx)")
    parser.add_argument("--bvh", required=True, help="ダンス (CMU などの .bvh)。.vmd でもよい")
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--seconds", type=float, default=40.0, help="長さ (秒。ダンスが短ければその長さ)")
    parser.add_argument("--detail", default="high", choices=tuple(convert_image_mode.FIGURE_DETAILS))
    parser.add_argument("--physics", default="standard", choices=convert_image_mode.PHYSICS_CHOICES)
    parser.add_argument("--blink", default="まばたき", help="まばたきのモーフの名前")
    parser.add_argument("--mouth", default="あ", help="口を開けるモーフの名前")
    parser.add_argument("--orbit-seconds", type=float, default=20.0, help="カメラが 1 周する秒数")
    parser.add_argument("--no-camera", action="store_true", help="カメラを入れない")
    parser.add_argument("--id", default="alicia_dance")
    parser.add_argument("--namespace", default="mmdshow")
    parser.add_argument("--pack-name", default="Block & Image Video Player MMD Showcase")
    parser.add_argument("--base", default=None,
                        help="前のリリースの showcase (.mcaddon)。指定すると、そのブロックの動画に MMD の 3 つの見せ方 "
                             "(水槽の人物・動画に描く・ブロックの立体) を足したオールインワンを作る (パック名・名前空間は前のまま)")
    parser.add_argument("--render-preset", default="standard", help="動画に描く大きさ (--base のとき。mmd_video.RENDER_PRESETS)")
    parser.add_argument("--clip-seconds", type=float, default=15.0, help="動画に描く秒数 (--base のとき)")
    parser.add_argument("--block-height", type=int, default=56, help="ブロックの立体の高さ (ブロック、--base のとき)")
    parser.add_argument("--block-fps", type=float, default=10.0, help="ブロックの立体の fps (--base のとき)")
    args = parser.parse_args(argv)
    if args.base:
        result = build_showcase(Path(args.base), Path(args.pmx), Path(args.bvh), Path(args.output), seconds=args.seconds,
                                render_preset=args.render_preset, clip_seconds=args.clip_seconds, detail=args.detail,
                                physics=args.physics, block_height=args.block_height, block_fps=args.block_fps,
                                blink=args.blink, mouth=args.mouth, orbit_seconds=args.orbit_seconds,
                                camera=not args.no_camera)
        print(f"{args.output}: {result['bytes'] / 1024 / 1024:.1f} MiB, block {result['block_ids']}, "
              f"image {result['image_ids']}")
        return 0
    model = mmd.read_pmx(args.pmx)
    names = {m["name"] for m in model.morphs}
    for morph in (args.blink, args.mouth):
        if morph not in names:
            print(f"注意: モデルにモーフ {morph!r} がありません (表情はその分だけ動きません)", file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="mmd-showcase-") as temp:
        temp = Path(temp)
        motion = Path(args.bvh)
        if motion.suffix.lower() == ".bvh":
            skeleton = bvh.read_bvh(motion)
            seconds = min(args.seconds, (len(skeleton.motion) - 1) * skeleton.frame_time)
            motion = bvh.bvh_to_vmd(motion, args.pmx, temp / "dance.vmd", max_seconds=seconds)
        else:
            seconds = args.seconds
        song = temp / f"{args.id}.wav"
        write_song(song, seconds)
        face = temp / "face.vmd"
        face_vmd(face, seconds, args.blink, args.mouth)
        camera = []
        if not args.no_camera:
            height = float(model.positions[:, 1].max())
            camera_vmd(temp / "camera.vmd", seconds, args.orbit_seconds, height * 0.6, height * 1.6)
            camera = ["--camera-motion", str(temp / "camera.vmd")]
        code = convert_image_mode.main([
            args.pmx, "--motion", str(motion), "--face-motion", str(face), "--audio", str(song), "--case", *camera,
            "--figure-detail", args.detail, "--physics", args.physics, "--ids", args.id,
            "--namespace", args.namespace, "--pack-name", args.pack_name, "-o", args.output])
    if code == 0:
        from pack_builder import write_file_atomic

        with zipfile.ZipFile(args.output) as archive:
            files = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
        write_file_atomic(Path(args.output), convert_image_mode.zip_bytes(
            convert_image_mode.refresh_image_files(files, credited=True)))
    return code


if __name__ == "__main__":
    sys.exit(main())
