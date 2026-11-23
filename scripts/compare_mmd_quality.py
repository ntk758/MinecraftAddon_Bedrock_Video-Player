"""MMD の見た目の比べ方: 同じモデル・踊り・カメラ・時刻・姿勢で、Block の細かさと Rendered の大きさを並べて比べる。

    python scripts/compare_mmd_quality.py --pmx model.pmx --motion dance.vmd -o out_dir
    python scripts/compare_mmd_quality.py --pmx model.pmx --motion dance.vmd -o out_dir --images-dir docs/images --jobs 4

何を比べるか (詳しくは docs/research/mmd_quality_compare_2026-11.md):
- Block 64〜512: image_mode/rig.py の部品 (ボクセル) を踊りの姿勢どおりに動かし、同じカメラで描いた PC 用の確認の絵。
  Minecraft の中の絵ではない (板の画素・アニメーションのキーの間引き・ゲームの光は入らない)。
- Rendered 720p〜2160p: mvcodec/mmd_render.py が描く 1 コマ (Rendered Mode の動画のコマと同じ描き方・同じ縦横の倍率)。
- 基準 (reference): Rendered を 2160p・縦横 2 倍で描いた絵。同じメッシュを一番細かく描いたもの。Block の基準も同じ絵 (Block が真似るもの)。
  Block は更に Block 512 とも比べる (ボクセルの細かさだけの差)。
出力: 比べる絵 (全身・顔・目・髪・手・シルエット・差)、数値 (PSNR・SSIM・輪郭 F 値・シルエット IoU)、自動の確かめ (形の欠け・壊れた絵・
色のにじみ・ちらつき)、計測 (時間・RAM・機材・版) の JSON。数値は絵を見る代わりにならない。
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mvcodec import image_metrics as im  # noqa: E402

SCHEMA = 1
FPS = 30                                    # 姿勢の間隔 (Rendered Mode の既定 fps と同じ)
BACKGROUND = (32, 36, 48)                   # 絵を並べるときの背景 (Rendered Mode の既定)
NAMED_SIZES = {"480p": (854, 480), "720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440), "2160p": (3840, 2160)}
DEFAULT_BLOCK = (64, 128, 192, 256, 384, 512)
DEFAULT_RENDER = ("720p", "1080p", "1440p", "2160p")
# 確かめの基準。warn・fail の境目 (絵を見る前の目安。docs に書いてある)
THRESHOLDS = {
    "missing": {"warn": 0.02, "fail": 0.08},        # 基準のシルエット (縁を削った芯) のうち、覆っていない割合
    "lost_parts": {"warn": 0, "fail": 2},           # 覆っていない部品 (指・髪の束など) の数 (1 個で warn、3 個以上で fail)
    "bleeding": {"warn": 0.03, "fail": 0.10},       # 領域の中の、その領域の色から遠い画素の割合
    "flicker": {"warn": 2.0, "fail": 4.0},          # 基準の動きに対する、コマ間の差の最大 ÷ 中央値
}
# 領域のラベル: 材質の名前の部分文字列 (小文字にして、上から順に当てる)
LABEL_RULES = [
    ("bangs", ("maegami", "前髪", "bang")),
    ("hair", ("hair", "髪")),
    ("eyes", ("eyehole", "eye", "目", "瞳", "iris", "pupil")),
    ("face", ("face", "顔")),
    ("skin", ("body", "hand", "skin", "肌", "体", "手")),
    ("clothes", ("wear", "scarf", "ribbon", "shoes", "pants", "cloth", "服", "靴", "リボン", "スカート", "skirt", "dress")),
]
EYE_EXCLUDE = ("brush", "brow", "眉", "lash", "まつ")
BLEED_LABELS = ("hair", "face", "skin", "clothes", "eyes")
CROPS = ("face", "eyes", "hair", "hand_l", "hand_r")
MIB = 1024 * 1024


# ---------------------------------------------------------------- 記録 (機材・版・入力)

def _powershell(command: str) -> str:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=40)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _run(cmd: list[str], cwd=None) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, cwd=cwd)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def environment_info() -> dict:
    """機材 (CPU・RAM・GPU) と版 (Python・numpy・Pillow・FFmpeg・git のコミット)。"""
    import psutil

    cpu, gpus = "", []
    if sys.platform == "win32":
        cpu = _powershell("(Get-CimInstance Win32_Processor | Select-Object -First 1).Name")
        gpus = [g.strip() for g in _powershell("(Get-CimInstance Win32_VideoController).Name").splitlines() if g.strip()]
    cpu = cpu or platform.processor() or "unknown"
    memory = psutil.virtual_memory()
    ffmpeg = (_run(["ffmpeg", "-version"]).splitlines() or [""])[0]
    commit = _run(["git", "rev-parse", "HEAD"], cwd=ROOT)
    status = _run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT)
    return {
        "hardware": {"cpu": cpu, "cpu_cores_physical": psutil.cpu_count(logical=False), "cpu_threads": os.cpu_count(),
                     "ram_gib": round(memory.total / 1024 ** 3, 1), "ram_available_gib": round(memory.available / 1024 ** 3, 1),
                     "gpu": gpus or ["unknown"], "os": platform.platform()},
        "software": {"python": sys.version.split()[0], "numpy": np.__version__, "pillow": Image.__version__,
                     "psutil": psutil.__version__, "ffmpeg": ffmpeg or "未確認 (見つからない)",
                     "git_commit": commit or "unknown", "git_dirty": bool(status)},
    }


def file_identity(path) -> dict | None:
    """入力ファイルの名前・パス・大きさ・sha256 の先頭 12 文字。"""
    if not path:
        return None
    p = Path(path)
    digest = hashlib.sha256()
    with open(p, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return {"path": str(path), "name": p.name, "bytes": p.stat().st_size, "sha256_12": digest.hexdigest()[:12]}


def peak_ram_mib() -> float | None:
    try:
        import psutil
        info = psutil.Process().memory_info()
        return round((getattr(info, "peak_wset", None) or info.rss) / MIB, 1)
    except ImportError:
        return None


def jsonable(value):
    """JSON にできる形にする (inf・NaN は文字列、numpy の値は Python の値)。"""
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, (np.floating, float)):
        v = float(value)
        return v if math.isfinite(v) else ("inf" if v > 0 else "-inf" if v < 0 else "nan")
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


# ---------------------------------------------------------------- 設定

def parse_size(text: str) -> tuple[int, int]:
    """'1080p' か '1280x720'。"""
    if text in NAMED_SIZES:
        return NAMED_SIZES[text]
    try:
        w, h = (int(v) for v in text.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"大きさは {', '.join(NAMED_SIZES)} か 幅x高さ: {text}") from None
    if w < 2 or h < 2 or w % 2 or h % 2:
        raise argparse.ArgumentTypeError(f"幅と高さは 2 以上の偶数にしてください: {text}")
    return w, h


def variants_from(block: list[int], render: list[str], sequence_render: list[str], supersample_for) -> list[dict]:
    """比べる絵の一覧。supersample_for(w, h) は Rendered Mode が使う縦横の倍率。"""
    out = []
    for voxels in block:
        out.append({"id": f"block_{voxels}", "track": "block", "label": f"Block {voxels}", "voxels": int(voxels),
                    "sequence": True})
    for name in render:
        w, h = parse_size(name)
        out.append({"id": f"render_{name}", "track": "render", "label": f"Rendered {name}", "size": [w, h],
                    "supersample": supersample_for(w, h), "sequence": name in sequence_render})
    return out


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="MMD の Block と Rendered を、同じ姿勢・カメラで比べます")
    p.add_argument("--pmx", required=True)
    p.add_argument("--motion", required=True, help="踊り (.vmd)")
    p.add_argument("-o", "--output", required=True, help="結果 (report.json と絵) のフォルダー")
    p.add_argument("--images-dir", default=None, help="比べる絵の PNG の置き場 (既定は --output)。docs/images に置くとき")
    p.add_argument("--prefix", default="compare", help="PNG の名前の頭 (compare_t0_body.png など)")
    p.add_argument("--times", default="1.5,4.0,6.5", help="比べる時刻 (秒、カンマ区切り)")
    p.add_argument("--block", default=",".join(map(str, DEFAULT_BLOCK)), help="Block のボクセル (空なら Block なし)")
    p.add_argument("--render", default=",".join(DEFAULT_RENDER), help="Rendered の大きさ (480p…2160p か 幅x高さ。空なら無し)")
    p.add_argument("--canvas", type=parse_size, default=parse_size("1080p"), help="数値を測る共通の大きさ (既定 1080p)")
    p.add_argument("--reference-render", type=parse_size, default=parse_size("2160p"), help="基準を描く大きさ (既定 2160p)")
    p.add_argument("--reference-supersample", type=int, default=2, choices=(1, 2, 3, 4), help="基準の縦横の倍率 (既定 2)")
    p.add_argument("--sequence-frames", type=int, default=8, help="ちらつきを見る連番のコマ数 (最初の時刻から。0 で見ない)")
    p.add_argument("--sequence-render", default="720p,1080p", help="連番も描く Rendered の大きさ。最後が動きの基準")
    p.add_argument("--physics", default="standard", choices=("off", "light", "standard", "full"))
    p.add_argument("--expressions", action="store_true", help="Rendered に表情を付ける (Block には付かない。既定は無表情で揃える)")
    p.add_argument("--jobs", type=int, default=4, help="並べて描くプロセスの数 (既定 4。他の作業と同じ PC なので 4 以下)")
    p.add_argument("--work-dir", default=None, help="コマの作業フォルダー (既定は <output>/work)")
    p.add_argument("--keep-work", action="store_true", help="終わっても作業フォルダーを消さない")
    p.add_argument("--baseline", default=None, help="前の report.json。あれば数値の差 (delta) を入れる")
    p.add_argument("--crop-px", type=int, default=160, help="顔などの crop を並べるときの 1 つの大きさ (画素)")
    p.add_argument("--body-px", type=int, default=480, help="全身を並べるときの高さ (画素)")
    return p.parse_args(argv)


# ---------------------------------------------------------------- 描く (子プロセスでも動く)

_CACHE = {}


def _limit_threads() -> None:
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(name, "1")


def _load(pmx: str, skins_path: str) -> dict:
    """子プロセスの中で 1 回だけ読むもの (モデル・材質・Scene・姿勢)。"""
    key = (pmx, skins_path)
    if _CACHE.get("key") != key:
        from image_mode import rig as rigmod
        from mvcodec import mmd_render

        model, materials = rigmod.load_model(pmx)
        scene = mmd_render.Scene(model, Path(pmx).parent)
        with np.load(skins_path) as data:
            skins = data["skins"]
        _CACHE.clear()
        _CACHE.update(key=key, model=model, materials=materials, scene=scene, skins=skins)
    return _CACHE


def _camera(values):
    from mvcodec import mmd_render
    eye, target, up, fov = values
    return mmd_render.Camera(np.array(eye, np.float64), np.array(target, np.float64), np.array(up, np.float64), float(fov))


def _skin(data: dict, frame: int) -> np.ndarray:
    skins = data["skins"]
    return skins[min(frame, len(skins) - 1)]


def _save(image: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(str(path) + ".tmp")
    Image.fromarray(image, "RGBA" if image.shape[2] == 4 else "RGB").save(temp, "PNG", compress_level=1)
    os.replace(temp, path)


def render_mesh(scene, skin, camera, width: int, height: int, supersample: int, weights=None) -> np.ndarray:
    """メッシュの 1 コマ (背景は透明の RGBA)。Rendered Mode の動画のコマと同じ描き手・同じ設定 (背景だけ透明)。"""
    from mvcodec import mmd_render

    vertices, normals = scene.posed(skin, weights)
    settings = mmd_render.RenderSettings(width, height, supersample=supersample, background=(*BACKGROUND, 0), edges=True)
    return mmd_render.render([(scene, vertices, normals)], camera, settings)


def render_ids(scene, skin, camera, width: int, height: int) -> np.ndarray:
    """材質の番号 + 1 の絵 (0 は何も無い)。材質を 1 色ずつの面にして、縦横 1 倍で描く (混ざらない)。"""
    from mvcodec import mmd_render

    flat = copy.copy(scene)
    count = len(scene.model.materials)
    flat.diffuse = np.zeros((count, 4), np.float32)
    flat.diffuse[:, 3] = 1.0
    flat.ambient = np.zeros((count, 3), np.float32)
    flat.ambient[:, 0] = (np.arange(count) + 1) / 255.0
    flat.specular = np.zeros((count, 3), np.float32)
    flat.shininess = np.zeros(count, np.float32)
    flat.material_texture = [None] * count
    flat.material_sphere = [None] * count
    flat.toon = [None] * count
    flat.may_be_transparent = np.zeros(count, bool)
    vertices, normals = scene.posed(skin)
    settings = mmd_render.RenderSettings(width, height, supersample=1, background=(0, 0, 0, 0), edges=False)
    image = mmd_render.render([(flat, vertices, normals)], camera, settings)
    return np.where(image[..., 3] > 0, image[..., 0], 0).astype(np.uint8)


def _task_render(spec: dict) -> dict:
    """Rendered (と基準) の 1 コマを描いて PNG に書く。"""
    _limit_threads()
    data = _load(spec["pmx"], spec["skins"])
    start = time.perf_counter()
    weights = spec.get("weights")
    image = render_mesh(data["scene"], _skin(data, spec["frame"]), _camera(spec["camera"]), spec["size"][0], spec["size"][1],
                        spec["supersample"], weights)
    _save(image, Path(spec["out"]))
    return {"id": spec["id"], "frame": spec["frame"], "seconds": time.perf_counter() - start, "peak_ram_mib": peak_ram_mib()}


def _task_ids(spec: dict) -> dict:
    _limit_threads()
    data = _load(spec["pmx"], spec["skins"])
    start = time.perf_counter()
    ids = render_ids(data["scene"], _skin(data, spec["frame"]), _camera(spec["camera"]), spec["size"][0], spec["size"][1])
    out = Path(spec["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    np.save(out, ids)
    return {"id": "ids", "frame": spec["frame"], "seconds": time.perf_counter() - start, "peak_ram_mib": peak_ram_mib()}


# --- Block: 部品のボクセルを姿勢どおりに動かして描く ---

NEAR = 0.5
# 面の明るさ (image_mode/planes.py の SHADE と同じ割合): MMD の x 軸の面 0.6・奥行き (z) の面 0.8・上の面 1.0・下の面 0.5
FACE_SHADE = {"x": 0.6, "z": 0.8, "top": 1.0, "bottom": 0.5}


def splat_voxels(points: np.ndarray, rgb: np.ndarray, size: float, camera, width: int, height: int,
                 chunk: int = 3_000_000) -> np.ndarray:
    """ボクセル (中心 points (N, 3) の MMD 座標、色 rgb (N, 3) の 0〜255、1 辺 size) を camera から描いた RGBA。

    ボクセル 1 つは、カメラから見た大きさ (遠近法・横から見える側面の分を含む) の四角で、画素の中心が入る画素を塗る。奥行きは
    手前が勝つ。色は、カメラに一番向いている面の明るさ (FACE_SHADE) を掛ける。アンチエイリアスは無い (Minecraft の板と同じ)。"""
    out = np.zeros((height, width, 4), np.uint8)
    if len(points) == 0:
        return out
    eye = np.asarray(camera.eye, np.float64)
    cam = (np.asarray(points, np.float64) - eye) @ camera.basis().T
    z = cam[:, 2]
    keep = z > NEAR
    cam, z = cam[keep], z[keep]
    rgb = np.asarray(rgb, np.float64)[keep]
    direction = (np.asarray(points, np.float64)[keep] - eye)
    direction /= np.maximum(np.linalg.norm(direction, axis=1, keepdims=True), 1e-12)
    focal = (height / 2) / math.tan(math.radians(camera.fov) / 2)
    sx = width / 2 + cam[:, 0] / z * focal
    sy = height / 2 - cam[:, 1] / z * focal
    half = np.maximum(0.5 * size * focal / z * (1 + np.maximum(np.abs(cam[:, 0]), np.abs(cam[:, 1])) / z), 0.5)
    x0 = np.maximum(np.ceil(sx - half - 0.5), 0).astype(np.int64)
    x1 = np.minimum(np.floor(sx + half - 0.5), width - 1).astype(np.int64)
    y0 = np.maximum(np.ceil(sy - half - 0.5), 0).astype(np.int64)
    y1 = np.minimum(np.floor(sy + half - 0.5), height - 1).astype(np.int64)
    nx, ny = x1 - x0 + 1, y1 - y0 + 1
    visible = (nx > 0) & (ny > 0)
    axis = np.abs(direction).argmax(axis=1)           # 一番向き合っている軸 (MMD の x・y・z)
    shade = np.where(axis == 0, FACE_SHADE["x"], np.where(axis == 2, FACE_SHADE["z"],
                                                          np.where(direction[:, 1] < 0, FACE_SHADE["top"], FACE_SHADE["bottom"])))
    colour = np.clip(rgb * shade[:, None], 0, 255)
    index = np.nonzero(visible)[0]
    counts = (nx * ny)[index]
    zbuf = np.full(width * height, np.inf)
    pixels = np.zeros((width * height, 3), np.float64)
    start = 0
    while start < len(index):
        cum = np.cumsum(counts[start:])
        stop = min(len(index), start + max(1, int(np.searchsorted(cum, chunk, side="right"))))
        sel = index[start:stop]
        n = counts[start:stop]
        owner = np.repeat(sel, n)
        offset = np.arange(int(n.sum())) - np.repeat(np.cumsum(n) - n, n)
        w = nx[owner]
        pix = (y0[owner] + offset // w) * width + x0[owner] + offset % w
        depth = z[owner]
        order = np.lexsort((depth, pix))
        pix_sorted = pix[order]
        first = np.ones(len(order), bool)
        first[1:] = pix_sorted[1:] != pix_sorted[:-1]
        pick = order[first]
        better = depth[pick] < zbuf[pix[pick]]
        pick = pick[better]
        zbuf[pix[pick]] = depth[pick]
        pixels[pix[pick]] = colour[owner[pick]]
        start = stop
    covered = np.isfinite(zbuf).reshape(height, width)
    out[..., :3] = np.clip(np.rint(pixels.reshape(height, width, 3)), 0, 255).astype(np.uint8)
    out[..., 3] = np.where(covered, 255, 0)
    return out


def posed_voxels(rig, skin: np.ndarray, groups=None) -> tuple[np.ndarray, np.ndarray]:
    """部品のボクセルの中心を、姿勢 skin (image_mode.rig.posed_cells と同じ変形) で動かした MMD の点 (M, 3) と色 (M, 3)。"""
    voxels, parts = rig.members_v, rig.members_p
    points = rig.grid.to_mmd(rig.rest.cells[voxels] + 0.5)
    moved = np.empty_like(points)
    groups = groups if groups is not None else [(b, np.flatnonzero(parts == b)) for b in np.unique(parts).tolist()]
    skin = np.asarray(skin, np.float64)
    for bone, sel in groups:
        moved[sel] = points[sel] @ skin[bone, :3, :3].T + skin[bone, :3, 3]
    return moved, rig.rest.rgb[voxels]


def _task_block(spec: dict) -> dict:
    """Block の 1 つの細かさ: 部品を作って (build_rig)、指定のコマを描く。"""
    _limit_threads()
    from image_mode import rig as rigmod

    data = _load(spec["pmx"], spec["skins"])
    start = time.perf_counter()
    built = rigmod.build_rig(data["model"], data["materials"], [], voxels=spec["voxels"], overlap=rigmod.DEFAULT_OVERLAP,
                             posed=[data["skins"]], texels=1)
    build_s = time.perf_counter() - start
    camera = _camera(spec["camera"])
    width, height = spec["size"]
    parts = built.members_p
    groups = [(b, np.flatnonzero(parts == b)) for b in np.unique(parts).tolist()]
    size = 1.0 / built.grid.scale
    frame_s = []
    for frame in spec["frames"]:
        path = Path(spec["dir"]) / f"f{frame:06d}.png"
        if path.exists():
            continue
        t = time.perf_counter()
        points, rgb = posed_voxels(built, _skin(data, frame), groups)
        _save(splat_voxels(points, rgb, size, camera, width, height), path)
        frame_s.append(time.perf_counter() - t)
    return {"id": spec["id"], "build_s": build_s, "frame_s": frame_s, "peak_ram_mib": peak_ram_mib(),
            "voxels_total": int(len(built.rest.cells)), "voxels_surface": int(built.rest.surface.sum()),
            "members": int(len(built.members_v)), "bones": len(built.bones), "poses_checked": int(built.poses_checked)}


def _run_task(spec: dict) -> dict:
    return {"render": _task_render, "ids": _task_ids, "block": _task_block}[spec["kind"]](spec)


# ---------------------------------------------------------------- 領域・crop

def label_of(name: str) -> str:
    """材質の名前 → 領域のラベル (LABEL_RULES)。当たらなければ other。"""
    low = (name or "").lower()
    for label, words in LABEL_RULES:
        if any(w in low for w in words):
            if label == "eyes" and any(x in low for x in EYE_EXCLUDE):
                continue
            return label
    return "other"


def project(points: np.ndarray, camera, width: int, height: int) -> np.ndarray:
    """MMD の点 (N, 3) → 画面の画素 (N, 3: x, y, カメラからの奥行き)。"""
    cam = (np.asarray(points, np.float64) - np.asarray(camera.eye, np.float64)) @ camera.basis().T
    focal = (height / 2) / math.tan(math.radians(camera.fov) / 2)
    z = np.maximum(cam[:, 2], 1e-6)
    return np.stack([width / 2 + cam[:, 0] / z * focal, height / 2 - cam[:, 1] / z * focal, cam[:, 2]], axis=1)


def square_box(xy: np.ndarray, expand: float, min_side: int, width: int, height: int):
    """点の集まり (N, 2) を囲む正方形 (expand 倍、min_side 画素以上) の (x0, y0, x1, y1)。絵からはみ出したらずらす。"""
    lo, hi = xy.min(axis=0), xy.max(axis=0)
    centre = (lo + hi) / 2
    side = int(round(max(float((hi - lo).max()) * expand, min_side)))
    side = min(side, width, height)
    x0 = int(round(centre[0] - side / 2))
    y0 = int(round(centre[1] - side / 2))
    x0 = max(0, min(x0, width - side))
    y0 = max(0, min(y0, height - side))
    return (x0, y0, x0 + side, y0 + side)


def body_box(mask: np.ndarray, margin: float = 0.04):
    """シルエットを囲む長方形 (余白付き)。"""
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return (0, 0, mask.shape[1], mask.shape[0])
    h, w = mask.shape
    pad_x, pad_y = int((xs.max() - xs.min()) * margin) + 2, int((ys.max() - ys.min()) * margin) + 2
    return (max(0, int(xs.min()) - pad_x), max(0, int(ys.min()) - pad_y), min(w, int(xs.max()) + 1 + pad_x),
            min(h, int(ys.max()) + 1 + pad_y))


def crop_boxes(scene, skin, camera, width: int, height: int, bones: dict) -> dict:
    """名前付きの crop (顔・目・髪・手) の長方形 (canvas の画素)。基準のモデルの姿勢から、全部の絵で同じ場所を切る。
    材質のラベル (label_of) で頂点を選ぶ。無い部位は入れない。bones は {"左手首": 骨の番号…}。"""
    model = scene.model
    vertices, _ = scene.posed(skin)
    face_material = scene.face_material
    names = [m.get("name", "") for m in model.materials]
    labels = np.array([label_of(n) for n in names])
    by_label = {}
    for label in set(labels.tolist()):
        faces = np.nonzero(labels[face_material] == label)[0]
        if len(faces):
            by_label[label] = np.unique(model.faces[faces])
    boxes = {}
    min_side = max(24, height // 24)

    def box_of(label, expand, subset=None):
        idx = by_label.get(label)
        if idx is None or len(idx) == 0:
            return None
        pts = vertices[idx]
        if subset is not None:
            pts = subset(pts)
            if len(pts) == 0:
                return None
        return square_box(project(pts, camera, width, height)[:, :2], expand, min_side, width, height)

    if "face" in by_label:
        boxes["face"] = box_of("face", 1.25)
    if "eyes" in by_label:
        boxes["eyes"] = box_of("eyes", 1.8)
    if "bangs" in by_label:
        boxes["hair"] = box_of("bangs", 1.35)
    elif "hair" in by_label:
        def front_top(pts):   # 髪の上 45 % で、前 (-Z) の半分
            return pts[(pts[:, 1] >= np.percentile(pts[:, 1], 55)) & (pts[:, 2] <= np.median(pts[:, 2]))]
        boxes["hair"] = box_of("hair", 1.35, front_top)
    height_model = float(model.positions[:, 1].max() - min(0.0, model.positions[:, 1].min()))
    for key, name in (("hand_l", "左手首"), ("hand_r", "右手首")):
        index = bones.get(name)
        if index is None:
            continue
        rest = np.append(np.asarray(model.bones[index]["position"], np.float64), 1.0)
        centre = (np.asarray(skin[index], np.float64) @ rest)[:3]
        # 手の長さを身長の 1 割として、手首の周りを切る
        r = height_model * 0.07
        corners = centre + np.array([[-r, -r, 0], [r, r, 0]])
        boxes[key] = square_box(project(corners, camera, width, height)[:, :2], 1.0, min_side, width, height)
    if "face" not in boxes and "頭" in bones:   # 顔の材質が無いモデル: 頭のボーンの周り
        rest = np.append(np.asarray(model.bones[bones["頭"]]["position"], np.float64), 1.0)
        centre = (np.asarray(skin[bones["頭"]], np.float64) @ rest)[:3]
        r = height_model * 0.07
        boxes["face"] = square_box(project(centre + np.array([[-r, -r, 0], [r, r, 0]]), camera, width, height)[:, :2], 1.0,
                                   min_side, width, height)
    return {k: v for k, v in boxes.items() if v is not None}


def label_masks(ids: np.ndarray, material_names: list[str]) -> dict:
    """材質の番号の絵 → ラベルごとの領域 (bool)。ids は材質の番号 + 1。"""
    labels = np.array([label_of(n) for n in material_names])
    out = {}
    for label in sorted(set(labels.tolist()) - {"other"}):
        numbers = np.nonzero(labels == label)[0] + 1
        mask = np.isin(ids, numbers)
        if mask.any():
            out[label] = mask
    if "bangs" in out:   # 前髪は髪の一部 (髪の領域に足す)
        out["hair"] = out.get("hair", np.zeros_like(out["bangs"])) | out["bangs"]
        del out["bangs"]
    return out


# ---------------------------------------------------------------- 比べる

def over_background(rgba: np.ndarray, background=BACKGROUND) -> np.ndarray:
    """RGBA (アルファは非乗算) を背景の上に重ねた RGB uint8。"""
    a = rgba[..., 3:4].astype(np.float64) / 255.0
    rgb = rgba[..., :3].astype(np.float64) * a + np.asarray(background, np.float64) * (1 - a)
    return np.clip(np.rint(rgb), 0, 255).astype(np.uint8)


def to_canvas(rgba: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """RGBA を canvas の大きさにする (アルファ乗算済みで、縮めるのは面積平均・広げるのは双三次)。"""
    h, w = rgba.shape[:2]
    if (w, h) == tuple(size):
        return rgba
    method = Image.Resampling.BOX if w * h > size[0] * size[1] else Image.Resampling.BICUBIC
    image = Image.fromarray(rgba, "RGBA").convert("RGBa").resize(size, method).convert("RGBA")
    return np.asarray(image)


def shape_tolerance(height: int) -> int:
    """縁の 1〜2 画素の違い (アンチエイリアス・輪郭線) を数えない幅。1080 の高さで 2 画素。"""
    return max(1, int(round(2 * height / 1080)))


def crop(image: np.ndarray, box) -> np.ndarray:
    x0, y0, x1, y1 = box
    return image[y0:y1, x0:x1]


def evaluate(var: np.ndarray, ref: np.ndarray, boxes: dict, regions: dict | None, config: dict) -> dict:
    """比べる絵 var (RGBA、canvas の大きさ) を基準 ref (同じ大きさ) と比べた数値と確かめ。
    boxes は {"body": box, "face": box…}。regions はラベルごとの領域 (色のにじみ用。None ならにじみは測らない)。"""
    h, w = var.shape[:2]
    tol = shape_tolerance(h)
    edge_threshold = config["edge_threshold"]
    var_rgb, ref_rgb = over_background(var), over_background(ref)
    var_mask, ref_mask = var[..., 3] >= 128, ref[..., 3] >= 128
    result = {"regions": {}}
    for name, box in boxes.items():
        v, r = crop(var_rgb, box), crop(ref_rgb, box)
        ve = im.gradient_edges(im.luma(v), edge_threshold)
        re_ = im.gradient_edges(im.luma(r), edge_threshold)
        result["regions"][name] = {
            "psnr_db": im.psnr(r, v), "ssim": im.ssim(r, v), "edge_f": im.edge_fscore(re_, ve, tol),
            "iou": im.silhouette_iou(crop(var_mask, box), crop(ref_mask, box)),
        }
    core = im.erode(ref_mask, tol)
    grown = im.dilate(ref_mask, tol)
    min_area = max(9, int(config["lost_part_min_area_fraction"] * h * w))
    lost = im.lost_components(core, var_mask, min_area=min_area, min_overlap=0.5)
    result["silhouette"] = {
        "iou": im.silhouette_iou(var_mask, ref_mask), "coverage": im.coverage(var_mask, core),
        "missing": 1.0 - im.coverage(var_mask, core), "extra": im.extra(var_mask, grown),
        "lost_parts": len(lost), "lost_part_list": lost[:8], "min_part_area_px": min_area,
    }
    result["validity"] = im.validity(var, mask=var_mask if var_mask.any() else None, expected_shape=ref.shape)
    if regions is not None:
        erode_px = max(1, int(round(config["region_erode_px_1080"] * h / 1080)))
        bleed = {}
        for label in BLEED_LABELS:
            region = regions.get(label)
            if region is None:
                continue
            inner = im.erode(region, erode_px) & ref_mask
            bleed[label] = im.colour_bleeding(var_rgb, var_mask, ref_rgb, inner)
        result["colour_bleeding"] = bleed
    return result


def status_from(value, thresholds: dict) -> str:
    if value is None:
        return "n/a"
    return "fail" if value > thresholds["fail"] else "warn" if value > thresholds["warn"] else "ok"


def verdicts(entry: dict) -> dict:
    """数値 → ok・warn・fail (THRESHOLDS)。複数の確かめは悪いほうを採る。"""
    order = {"n/a": -1, "ok": 0, "warn": 1, "fail": 2}
    out = {"validity": "ok" if entry["validity"]["ok"] else "fail"}
    sil = entry["silhouette"]
    parts = [status_from(sil["missing"], THRESHOLDS["missing"]), status_from(sil["lost_parts"], THRESHOLDS["lost_parts"])]
    out["missing_geometry"] = max(parts, key=order.get)
    bleed = [status_from(b["fraction"], THRESHOLDS["bleeding"]) for b in entry.get("colour_bleeding", {}).values()]
    out["colour_bleeding"] = max(bleed, key=order.get) if bleed else "n/a"
    flick = entry.get("flicker")
    out["flicker"] = status_from(flick.get("relative_max_over_median", flick["max_over_median"]), THRESHOLDS["flicker"]) if flick else "n/a"
    return out


# ---------------------------------------------------------------- 絵の並べ方

def _font(size: int):
    for name in ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def fit(rgb: np.ndarray, size: tuple[int, int]) -> Image.Image:
    """絵を size (幅, 高さ) にする。広げるときは画素が見えるように最近傍、縮めるときは面積平均。"""
    image = Image.fromarray(rgb, "RGB")
    if image.size == tuple(size):
        return image
    up = size[0] * size[1] > image.size[0] * image.size[1]
    return image.resize(size, Image.Resampling.NEAREST if up else Image.Resampling.BOX)


def heat(diff: np.ndarray, full_scale: float = 96.0) -> np.ndarray:
    """差 (0〜255) → 黒・赤・黄・白の色 (full_scale で白)。"""
    t = np.clip(np.asarray(diff, np.float64) / full_scale, 0, 1)
    stops = [0.0, 0.25, 0.5, 0.75, 1.0]
    colours = np.array([[0, 0, 0], [120, 0, 60], [230, 40, 30], [255, 190, 40], [255, 255, 220]], np.float64)
    return np.stack([np.interp(t, stops, colours[:, c]) for c in range(3)], axis=-1).astype(np.uint8)


def silhouette_overlay(var_mask: np.ndarray, ref_mask: np.ndarray) -> np.ndarray:
    """基準にあって無い所を赤、無くてはみ出した所を青、両方にある所を灰色にした絵。"""
    out = np.zeros(var_mask.shape + (3,), np.uint8)
    out[...] = (24, 26, 34)
    out[var_mask & ref_mask] = (150, 150, 150)
    out[ref_mask & ~var_mask] = (230, 50, 50)
    out[var_mask & ~ref_mask] = (60, 120, 255)
    return out


def sheet(columns: list[str], rows: list[tuple[str, list]], cell: tuple[int, int], row_label_width: int = 90) -> Image.Image:
    """列の名前 (上) と行の名前 (左) の付いた表。rows は (行の名前, [PIL の絵か None…])。"""
    font = _font(14)
    pad = 4
    head = 22
    width = row_label_width + len(columns) * (cell[0] + pad) + pad
    height = head + len(rows) * (cell[1] + pad) + pad
    canvas = Image.new("RGB", (width, height), (16, 17, 22))
    draw = ImageDraw.Draw(canvas)
    for c, name in enumerate(columns):
        draw.text((row_label_width + pad + c * (cell[0] + pad) + 2, 3), name, fill=(225, 225, 235), font=font)
    for r, (label, images) in enumerate(rows):
        y = head + pad + r * (cell[1] + pad)
        draw.text((4, y + 4), label, fill=(190, 190, 205), font=font)
        for c, image in enumerate(images):
            if image is not None:
                canvas.paste(image, (row_label_width + pad + c * (cell[0] + pad), y))
    return canvas


def native_crop(path: Path, box, canvas_size, display: tuple[int, int]) -> Image.Image | None:
    """PNG (Rendered はその大きさのまま) の、canvas の box にあたる所を display の大きさにして返す。"""
    if not path.exists():
        return None
    with Image.open(path) as source:
        rgba = np.asarray(source.convert("RGBA"))
    h, w = rgba.shape[:2]
    sx, sy = w / canvas_size[0], h / canvas_size[1]
    x0, y0, x1, y1 = box
    native = rgba[int(round(y0 * sy)):int(round(y1 * sy)), int(round(x0 * sx)):int(round(x1 * sx))]
    return fit(over_background(native), display)


# ---------------------------------------------------------------- 実行

def _frame_of(t: float) -> int:
    return int(round(t * FPS))


def build_poses(args, log) -> dict:
    """踊りの全部の姿勢を 1 回だけ計算して作業フォルダーに置く (全部の描き方がこの同じ姿勢を使う)。"""
    from image_mode import rig_anim

    last = max(_frame_of(float(t)) for t in args.times.split(","))
    if args.sequence_frames:
        first = _frame_of(float(args.times.split(",")[0]))
        last = max(last, first + args.sequence_frames - 1)
    seconds = (last + 1) / FPS
    start = time.perf_counter()
    dance = rig_anim.PosedDance(args.pmx, args.motion, seconds=seconds, rate=FPS, log=lambda *_: None,
                                expressions=args.expressions, physics=None if args.physics == "off" else args.physics)
    return {"dance": dance, "seconds": seconds, "pose_s": time.perf_counter() - start}


def run(args, log=print) -> dict:
    started = time.perf_counter()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    images_dir = Path(args.images_dir) if args.images_dir else output
    images_dir.mkdir(parents=True, exist_ok=True)
    work = Path(args.work_dir) if args.work_dir else output / "work"
    work.mkdir(parents=True, exist_ok=True)
    times = [float(t) for t in args.times.split(",") if t.strip()]
    block = [int(v) for v in args.block.split(",") if v.strip()]
    render = [v for v in args.render.split(",") if v.strip()]
    sequence_render = [v for v in args.sequence_render.split(",") if v.strip()]
    canvas = tuple(args.canvas)
    jobs = max(1, min(int(args.jobs), os.cpu_count() or 1))
    env = environment_info()
    from mvcodec.mmd_video import VideoJob

    def supersample_for(w, h):
        return VideoJob(pmx="-", width=w, height=h).resolved_supersample()

    variants = variants_from(block, render, sequence_render, supersample_for)
    ref_w, ref_h = args.reference_render
    inputs = {"pmx": file_identity(args.pmx), "motion": file_identity(args.motion)}
    # 作業フォルダーは、入力・設定・コードの版が同じときだけ使い回す (コードを直したら描き直す)
    fingerprint = {"schema": SCHEMA, "inputs": inputs, "times": times, "physics": args.physics, "expressions": args.expressions,
                   "canvas": canvas, "reference": [ref_w, ref_h, args.reference_supersample], "git": env["software"]["git_commit"],
                   "dirty": env["software"]["git_dirty"], "variants": [(v["id"], v.get("size"), v.get("supersample")) for v in variants]}
    fp_path = work / "fingerprint.json"
    try:
        old = json.loads(fp_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = None
    if old != jsonable(fingerprint) or fingerprint["dirty"]:
        for f in list(work.rglob("*.png")) + list(work.rglob("*.npy")):
            f.unlink()
    fp_path.write_text(json.dumps(jsonable(fingerprint), ensure_ascii=False, indent=1), encoding="utf-8")

    log("姿勢を計算します")
    posed = build_poses(args, log)
    dance = posed["dance"]
    skins_path = work / "skins.npz"
    np.savez(skins_path, skins=np.asarray(dance.skins))
    frames_t = [_frame_of(t) for t in times]
    seq_start = frames_t[0] if frames_t else 0
    seq_frames = list(range(seq_start, seq_start + args.sequence_frames)) if args.sequence_frames > 1 else []
    all_frames = sorted(set(frames_t) | set(seq_frames))
    from mvcodec import mmd, mmd_render

    scene = mmd_render.Scene(dance.model, Path(args.pmx).parent)
    # カメラ: 全部の時刻・連番の姿勢が入る、正面の固定のカメラ (全部の描き方で同じ)
    aspect = canvas[0] / canvas[1]
    sample = np.concatenate([scene.posed(dance.skins[min(f, len(dance.skins) - 1)])[0] for f in all_frames])
    camera = mmd_render.framing_camera(sample, aspect)
    cam_values = (camera.eye.tolist(), camera.target.tolist(), camera.up.tolist(), float(camera.fov))

    weights = {}
    if args.expressions and dance.morph_tracks:
        for f in all_frames:
            frame = float(dance.frames[min(f, len(dance.frames) - 1)])
            weights[f] = {n: mmd.sample_morph(k, frame) for n, k in dance.morph_tracks.items()}

    base = {"pmx": str(args.pmx), "skins": str(skins_path), "camera": cam_values}
    tasks = []
    ref_dir = work / "reference"
    for f in frames_t:
        out = ref_dir / f"f{f:06d}.png"
        if not out.exists():
            tasks.append({**base, "kind": "render", "id": "reference", "frame": f, "size": [ref_w, ref_h],
                          "supersample": args.reference_supersample, "out": str(out), "weights": weights.get(f)})
        ids_out = work / "ids" / f"f{f:06d}.npy"
        if not ids_out.exists():
            tasks.append({**base, "kind": "ids", "frame": f, "size": list(canvas), "out": str(ids_out)})
    for v in variants:
        frames = all_frames if v["sequence"] else frames_t
        if v["track"] == "render":
            for f in frames:
                out = work / v["id"] / f"f{f:06d}.png"
                if not out.exists():
                    tasks.append({**base, "kind": "render", "id": v["id"], "frame": f, "size": v["size"],
                                  "supersample": v["supersample"], "out": str(out), "weights": weights.get(f)})
        else:
            todo = [f for f in frames if not (work / v["id"] / f"f{f:06d}.png").exists()]
            if todo:
                tasks.append({**base, "kind": "block", "id": v["id"], "voxels": v["voxels"], "frames": todo,
                              "size": list(canvas), "dir": str(work / v["id"])})
    # 重い仕事 (大きな絵・細かい Block) から先に配る
    def weight(t):
        if t["kind"] == "block":
            return t["voxels"] * len(t["frames"]) / 40
        return t["size"][0] * t["size"][1] * (t.get("supersample") or 1) ** 2 / 1e6
    tasks.sort(key=weight, reverse=True)
    log(f"描く仕事: {len(tasks)} 個、{jobs} プロセス")
    results = []
    render_start = time.perf_counter()
    if jobs == 1 or len(tasks) <= 1:
        results = [_run_task(t) for t in tasks]
    elif tasks:
        for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ.setdefault(name, "1")
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            for n, result in enumerate(pool.map(_run_task, tasks, chunksize=1), 1):
                results.append(result)
                if n % 5 == 0 or n == len(tasks):
                    log(f"  {n}/{len(tasks)}")
    render_s = time.perf_counter() - render_start

    # 計測をまとめる
    timing = {}
    for r in results:
        t = timing.setdefault(r["id"], {"frames": 0, "frame_s": [], "peak_ram_mib": 0.0})
        if "frame_s" in r:
            t["frame_s"] += r["frame_s"]
            t["build_s"] = round(r["build_s"], 2)
            for k in ("voxels_total", "voxels_surface", "members", "bones", "poses_checked"):
                t[k] = r[k]
        else:
            t["frame_s"].append(r["seconds"])
        t["peak_ram_mib"] = max(t["peak_ram_mib"], r.get("peak_ram_mib") or 0.0)
    for t in timing.values():
        s = t.pop("frame_s")
        t["frames_rendered"] = len(s)
        t["frame_s_mean"] = round(float(np.mean(s)), 3) if s else None
        t["frame_s_max"] = round(float(np.max(s)), 3) if s else None

    # --- 数値と絵 ---
    config = {"edge_threshold": 20.0, "lost_part_min_area_fraction": 3e-5, "region_erode_px_1080": 3}
    names = [m.get("name", "") for m in dance.model.materials]
    bones = {b["name"]: i for i, b in enumerate(dance.model.bones)}
    variant_by_id = {v["id"]: v for v in variants}
    columns = ["reference"] + [v["id"] for v in variants]
    report_results = {}
    sheets = []
    block_ref = "block_512" if "block_512" in variant_by_id else (max((v for v in variants if v["track"] == "block"),
                                                                       key=lambda v: v["voxels"])["id"] if block else None)
    for ti, (t, f) in enumerate(zip(times, frames_t)):
        ref_path = ref_dir / f"f{f:06d}.png"
        ref_native = np.asarray(Image.open(ref_path).convert("RGBA"))
        ref = to_canvas(ref_native, canvas)
        ids = np.load(work / "ids" / f"f{f:06d}.npy")
        regions = label_masks(ids, names)
        ref_mask = ref[..., 3] >= 128
        body = body_box(ref_mask)
        boxes = {"body": body, **crop_boxes(scene, dance.skins[min(f, len(dance.skins) - 1)], camera, canvas[0], canvas[1], bones)}
        images = {}
        for v in variants:
            p = work / v["id"] / f"f{f:06d}.png"
            images[v["id"]] = to_canvas(np.asarray(Image.open(p).convert("RGBA")), canvas)
        entry_t = {"time_s": t, "frame": f, "boxes": {k: list(b) for k, b in boxes.items()},
                   "reference_silhouette_px": int(ref_mask.sum()), "variants": {}}
        for v in variants:
            res = evaluate(images[v["id"]], ref, boxes, regions, config)
            res["vs_block_finest"] = None
            if v["track"] == "block" and block_ref and v["id"] != block_ref:
                fine = evaluate(images[v["id"]], images[block_ref], boxes, None, config)
                res["vs_block_finest"] = {"reference": block_ref, "regions": fine["regions"], "silhouette": fine["silhouette"]}
            entry_t["variants"][v["id"]] = res
        report_results[f"t{ti}"] = entry_t
        sheets += make_sheets(args, images_dir, ti, t, work, f, variants, columns, ref_native, ref, images, boxes, canvas,
                              block_ref)
        del images

    # --- ちらつき (連番) ---
    sequence = None
    seq_ids = [v["id"] for v in variants if v["sequence"]] if seq_frames else []
    if seq_ids:
        sequence = flicker_report(work, seq_frames, variants, seq_ids, sequence_render, canvas)
        for ti in range(len(times)):
            for vid, fl in sequence["variants"].items():
                report_results[f"t{ti}"]["variants"][vid]["flicker"] = fl if ti == 0 else None
    for entry_t in report_results.values():
        for vid, res in entry_t["variants"].items():
            res["verdict"] = verdicts(res)

    report = {
        "schema": SCHEMA, "created": time.strftime("%Y-%m-%d %H:%M:%S"), "command": [sys.executable, *sys.argv],
        "environment": env, "inputs": inputs,
        "config": {"times_s": times, "frames": frames_t, "fps": FPS, "physics": args.physics, "expressions": args.expressions,
                   "canvas": list(canvas), "reference": {"render": [ref_w, ref_h], "supersample": args.reference_supersample},
                   "variants": variants, "block_finest": block_ref, "jobs": jobs, "thresholds": THRESHOLDS, "metrics": config,
                   "sequence": {"start_frame": seq_start, "frames": len(seq_frames), "baseline": sequence["baseline"] if sequence else None},
                   "camera": {"eye": cam_values[0], "target": cam_values[1], "up": cam_values[2], "fov": cam_values[3]},
                   "labels": {n: label_of(n) for n in names}},
        "timings": {"pose_s": round(posed["pose_s"], 2), "render_wall_s": round(render_s, 2),
                    "total_wall_s": round(time.perf_counter() - started, 2), "per_variant": timing,
                    "main_peak_ram_mib": peak_ram_mib(),
                    "worker_peak_ram_mib": round(max([t["peak_ram_mib"] for t in timing.values()] or [0.0]), 1)},
        "results": report_results, "sequence": sequence, "sheets": [str(s) for s in sheets],
    }
    if args.baseline:
        report["delta_vs_baseline"] = baseline_delta(report, args.baseline)
    report = jsonable(report)
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (output / "summary.md").write_text(summary_markdown(report), encoding="utf-8")
    if not args.keep_work:
        import shutil
        shutil.rmtree(work, ignore_errors=True)
    return report


def flicker_report(work: Path, frames: list[int], variants: list[dict], ids: list[str], sequence_render: list[str],
                   canvas) -> dict:
    """連番のコマ間の差。基準は、連番を描いた Rendered のうち最後 (一番大きい) の描き方の動き。"""
    baseline_id = None
    for name in reversed(sequence_render):
        if f"render_{name}" in ids:
            baseline_id = f"render_{name}"
            break
    loaded = {}
    for vid in ids:
        loaded[vid] = [to_canvas(np.asarray(Image.open(work / vid / f"f{f:06d}.png").convert("RGBA")), canvas) for f in frames]
    union = np.zeros(canvas[::-1], bool)
    for rgba in loaded[baseline_id or ids[0]]:
        union |= rgba[..., 3] >= 128
    box = body_box(union, 0.05)
    lumas = {vid: [im.luma(crop(over_background(rgba), box)) for rgba in seq] for vid, seq in loaded.items()}
    base = im.flicker(lumas[baseline_id]) if baseline_id else None
    out = {"frames": frames, "region_box": list(box), "baseline": baseline_id, "variants": {}}
    for vid in ids:
        out["variants"][vid] = im.flicker(lumas[vid], baseline=base["diffs"] if base and vid != baseline_id else None)
    return out


def make_sheets(args, images_dir: Path, ti: int, t: float, work: Path, frame: int, variants: list[dict], columns: list[str],
                ref_native: np.ndarray, ref: np.ndarray, images: dict, boxes: dict, canvas, block_ref) -> list[Path]:
    """1 つの時刻の比べる絵 (全身の表・crop の表) を PNG に書く。"""
    paths = []
    body = boxes["body"]
    bw, bh = body[2] - body[0], body[3] - body[1]
    cell = (max(8, int(round(args.body_px * bw / bh))), args.body_px)
    ref_mask = ref[..., 3] >= 128
    over = {"reference": over_background(ref), **{vid: over_background(img) for vid, img in images.items()}}
    ref_rgb = over["reference"]

    def body_cell(arr):
        return fit(crop(arr, body), cell)

    row_image = [body_cell(over[c]) for c in columns]
    row_sil = [body_cell(silhouette_overlay(ref_mask, ref_mask))] + [
        body_cell(silhouette_overlay(images[c][..., 3] >= 128, ref_mask)) for c in columns[1:]]
    diff_ref = [None] + [body_cell(heat(np.abs(over[c].astype(int) - ref_rgb.astype(int)).mean(axis=2))) for c in columns[1:]]
    rows = [("image", row_image), ("silhouette", row_sil), ("diff vs ref", diff_ref)]
    if block_ref:
        fine = over[block_ref]
        rows.append(("diff vs " + block_ref.replace("block_", "B"),
                     [None] + [body_cell(heat(np.abs(over[c].astype(int) - fine.astype(int)).mean(axis=2)))
                               if c.startswith("block_") and c != block_ref else None for c in columns[1:]]))
    path = images_dir / f"{args.prefix}_t{ti}_body.png"
    sheet([c.replace("render_", "R ").replace("block_", "B ") for c in columns], rows, cell).save(path, optimize=True)
    paths.append(path)
    # 名前付きの crop (Rendered は元の大きさから切る)
    display = (args.crop_px, args.crop_px)
    crop_rows = []
    for name in CROPS:
        box = boxes.get(name)
        if box is None:
            continue
        cells = [native_crop(ref_dir_path(work, "reference", frame), box, canvas, display)]
        for c in columns[1:]:
            cells.append(native_crop(work / c / f"f{frame:06d}.png", box, canvas, display))
        crop_rows.append((name, cells))
    if crop_rows:
        path = images_dir / f"{args.prefix}_t{ti}_crops.png"
        sheet([c.replace("render_", "R ").replace("block_", "B ") for c in columns], crop_rows, display).save(path, optimize=True)
        paths.append(path)
    return paths


def ref_dir_path(work: Path, name: str, frame: int) -> Path:
    return work / name / f"f{frame:06d}.png"


# ---------------------------------------------------------------- 前との比較・まとめ

def _flatten(d, prefix=""):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(_flatten(v, f"{prefix}{k}."))
    elif isinstance(d, (int, float)) and not isinstance(d, bool):
        out[prefix[:-1]] = float(d)
    return out


def baseline_delta(report: dict, baseline_path: str) -> dict:
    """前の report.json との、数値 (PSNR・SSIM・輪郭 F・IoU・欠け・にじみ…) の差 (今 − 前)。同じ時刻・描き方だけ。"""
    try:
        old = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"error": f"読めませんでした: {baseline_path}"}
    now_flat = _flatten(jsonable(report["results"]))
    old_flat = _flatten(old.get("results", {}))
    keep = ("psnr_db", "ssim", "edge_f", "iou", "missing", "lost_parts", "fraction", "relative_max_over_median", "max_over_median")
    delta = {k: round(now_flat[k] - old_flat[k], 5) for k in now_flat if k in old_flat and k.rsplit(".", 1)[-1] in keep}
    return {"baseline": baseline_path, "baseline_commit": old.get("environment", {}).get("software", {}).get("git_commit"),
            "delta": delta}


def _fmt(v, digits=3):
    if v is None:
        return "-"
    if isinstance(v, str):
        return v
    return f"{v:.{digits}f}"


def summary_markdown(report: dict) -> str:
    """時刻の平均の表 (docs に貼る)。"""
    results = report["results"]
    variants = report["config"]["variants"]
    lines = []

    def mean(vid, getter):
        values = []
        for entry in results.values():
            try:
                v = getter(entry["variants"][vid])
            except (KeyError, TypeError):
                v = None
            if isinstance(v, (int, float)) or v == "inf":
                values.append(math.inf if v == "inf" else float(v))
        finite = [v for v in values if math.isfinite(v)]
        return float(np.mean(finite)) if finite else (math.inf if values else None)

    lines.append("| 描き方 | PSNR (dB) | SSIM | 輪郭 F | シルエット IoU | 欠け | 欠けた部品 | 状態 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for v in variants:
        vid = v["id"]
        status = "/".join(sorted({e["variants"][vid]["verdict"][k] for e in results.values()
                                  for k in ("validity", "missing_geometry", "colour_bleeding", "flicker")} - {"n/a"})) or "-"
        lines.append(f"| {v['label']} | {_fmt(mean(vid, lambda r: r['regions']['body']['psnr_db']), 1)} | "
                     f"{_fmt(mean(vid, lambda r: r['regions']['body']['ssim']))} | "
                     f"{_fmt(mean(vid, lambda r: r['regions']['body']['edge_f']))} | "
                     f"{_fmt(mean(vid, lambda r: r['silhouette']['iou']))} | "
                     f"{_fmt(mean(vid, lambda r: r['silhouette']['missing']), 3)} | "
                     f"{_fmt(mean(vid, lambda r: r['silhouette']['lost_parts']), 1)} | {status} |")
    lines.append("")
    lines.append("| 描き方 | " + " | ".join(f"{c} SSIM / 輪郭 F" for c in CROPS) + " |")
    lines.append("|---|" + "---|" * len(CROPS))
    for v in variants:
        cells = []
        for c in CROPS:
            s = mean(v["id"], lambda r, c=c: r["regions"][c]["ssim"])
            e = mean(v["id"], lambda r, c=c: r["regions"][c]["edge_f"])
            cells.append(f"{_fmt(s, 2)} / {_fmt(e, 2)}")
        lines.append(f"| {v['label']} | " + " | ".join(cells) + " |")
    lines.append("")
    labels = BLEED_LABELS
    lines.append("| 描き方 | " + " | ".join(f"にじみ {l} (%)" for l in labels) + " | ちらつき (基準比) |")
    lines.append("|---|" + "---|" * (len(labels) + 1))
    for v in variants:
        cells = []
        for l in labels:
            x = mean(v["id"], lambda r, l=l: r["colour_bleeding"][l]["fraction"])
            cells.append(_fmt(None if x is None else x * 100, 1))
        first = next(iter(results.values()))["variants"][v["id"]].get("flicker")
        flick = "-" if not first else _fmt(first.get("relative_max_over_median", first.get("max_over_median")), 2)
        lines.append(f"| {v['label']} | " + " | ".join(cells) + f" | {flick} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")   # Windows のコンソールの文字コードに関係なく日本語を出す
        except (AttributeError, ValueError):
            pass
    args = parse_args(argv)
    report = run(args)
    print(summary_markdown(report))
    print(f"結果: {Path(args.output) / 'report.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
