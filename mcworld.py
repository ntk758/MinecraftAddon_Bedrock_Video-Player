"""できたアドオン (.mcaddon) から、アドオンが最初から入ったワールドのファイル (.mcworld) を作る。

ダブルクリックで Minecraft に取り込めるので、「ワールドを作る → パックを有効にする → 置き場所を決める」の手順が要らない。
中身は平らなワールドで、会場 (映画館・ライブの舞台) は最初に入ったとき、アドオンのスクリプト (main.js の buildWorldStage) が
建てて最初の動画を再生する。ワールドのデータ (db) は入れず、Minecraft が開いたときに作る。

    python mcworld.py MyVideo.mcaddon [--stage cinema|live|none] [--output MyVideo.mcworld]

ブラウザ版の worker (Pyodide) からも使うので、標準ライブラリと Pillow だけで動かす。
"""
from __future__ import annotations

import argparse
import io
import json
import re
import struct
import sys
import time
import zipfile
from pathlib import Path, PurePosixPath

# cinema・live は stage_builder.js の STAGE_KINDS。none は会場なし
STAGES = ("cinema", "live", "none")
DEFAULT_STAGE = "cinema"
# 時刻 (止めておく): 映画館は昼、ライブは真夜中 (照明が映える)
STAGE_TIMES = {"cinema": 6000, "live": 18000, "none": 6000}
STORAGE_VERSION = 10
FLAT_LAYERS = {
    "biome_id": 1,
    "block_layers": [{"block_name": "minecraft:bedrock", "count": 1}, {"block_name": "minecraft:dirt", "count": 2},
                     {"block_name": "minecraft:grass_block", "count": 1}],
    "encoding_version": 6, "preset_id": "ClassicFlat", "world_version": "version.post_1_18",
}


# ---- NBT (Bedrock の level.dat。小さい端から並べる) ----
class Tag:
    """型の付いた値。kind は struct の文字 (b・i・q・f)。文字列・辞書・整数のリストはそのまま書ける。"""
    IDS = {"b": 1, "i": 3, "q": 4, "f": 5}

    def __init__(self, kind: str, value):
        self.kind, self.value = kind, value


def byte(value) -> Tag:
    return Tag("b", int(value))


def _payload(value) -> tuple[int, bytes]:
    if isinstance(value, Tag):
        return Tag.IDS[value.kind], struct.pack("<" + value.kind, value.value)
    if isinstance(value, str):
        data = value.encode("utf-8")
        return 8, struct.pack("<H", len(data)) + data
    if isinstance(value, list):
        return 9, struct.pack("<bi", 3, len(value)) + b"".join(struct.pack("<i", v) for v in value)
    if isinstance(value, dict):
        return 10, b"".join(_named(name, item) for name, item in value.items()) + b"\0"
    raise TypeError(type(value))


def _named(name: str, value) -> bytes:
    kind, payload = _payload(value)
    data = name.encode("utf-8")
    return struct.pack("<bH", kind, len(data)) + data + payload


def level_dat(name: str, engine_version: list[int], stage: str = DEFAULT_STAGE, now: int | None = None) -> bytes:
    """平らなワールド・クリエイティブ・チートなし・実験なしの level.dat。並びと値は、Minecraft 1.26 が書いたものに合わせる。"""
    engine = [*engine_version[:3], 0, 0]
    root = {
        "BiomeOverride": "", "CenterMapsToOrigin": byte(0), "ConfirmedPlatformLockedContent": byte(0),
        "Difficulty": Tag("i", 0),
        "FlatWorldLayers": json.dumps(FLAT_LAYERS, separators=(",", ":")) + "\n",
        "ForceGameType": byte(0), "GameType": Tag("i", 1), "Generator": Tag("i", 2),
        "InventoryVersion": ".".join(str(v) for v in engine_version[:3]),
        "IsHardcore": byte(0), "LANBroadcast": byte(1), "LANBroadcastIntent": byte(1),
        "LastPlayed": Tag("q", int(time.time()) if now is None else now),
        "LevelName": name,
        "LimitedWorldOriginX": Tag("i", 0), "LimitedWorldOriginY": Tag("i", 32767), "LimitedWorldOriginZ": Tag("i", 0),
        "MinimumCompatibleClientVersion": engine,
        "MultiplayerGame": byte(1), "MultiplayerGameIntent": byte(1), "NetherScale": Tag("i", 8),
        "PlatformBroadcastIntent": Tag("i", 2), "RandomSeed": Tag("q", 758),
        "SpawnV1Villagers": byte(0), "SpawnX": Tag("i", 0), "SpawnY": Tag("i", 32767), "SpawnZ": Tag("i", 0),
        "StorageVersion": Tag("i", STORAGE_VERSION), "Time": Tag("q", STAGE_TIMES[stage]), "WorldVersion": Tag("i", 1),
        "XBLBroadcastIntent": Tag("i", 2), "baseGameVersion": "*",
        "bonusChestEnabled": byte(0), "bonusChestSpawned": byte(0),
        "cheatsEnabled": byte(0), "commandsEnabled": byte(0), "commandblocksenabled": byte(1), "commandblockoutput": byte(0),
        "currentTick": Tag("q", 0), "daylightCycle": Tag("i", 1),
        "dodaylightcycle": byte(0), "doweathercycle": byte(0), "domobspawning": byte(0), "doinsomnia": byte(0),
        "dofiretick": byte(0), "mobgriefing": byte(0), "tntexplodes": byte(0), "keepinventory": byte(1),
        "eduOffer": Tag("i", 0), "educationFeaturesEnabled": byte(0),
        "experiments": {"experiments_ever_used": byte(0), "saved_with_toggled_experiments": byte(0)},
        "hasBeenLoadedInCreative": byte(1), "hasLockedBehaviorPack": byte(0), "hasLockedResourcePack": byte(0),
        "immutableWorld": byte(0), "isFromLockedTemplate": byte(0), "isFromWorldTemplate": byte(0),
        "isSingleUseWorld": byte(0), "isWorldTemplateOptionLocked": byte(0),
        "lastOpenedWithVersion": engine,
        "lightningLevel": Tag("f", 0.0), "lightningTime": Tag("i", 100000), "rainLevel": Tag("f", 0.0), "rainTime": Tag("i", 100000),
        "limitedWorldDepth": Tag("i", 16), "limitedWorldWidth": Tag("i", 16),
        "permissionsLevel": Tag("i", 0), "playerPermissionsLevel": Tag("i", 1),
        "requiresCopiedPackRemovalCheck": byte(0), "serverChunkTickRange": Tag("i", 4), "spawnMobs": byte(0),
        "spawnradius": Tag("i", 0), "startWithMapEnabled": byte(0), "texturePacksRequired": byte(0),
        "useMsaGamertagsOnly": byte(0), "world_policies": {},
    }
    data = _named("", root)
    return struct.pack("<II", STORAGE_VERSION, len(data)) + data


# ---- アドオンからワールドへ ----
def _pack_kind(manifest: dict) -> str:
    kinds = {module.get("type") for module in manifest.get("modules", [])}
    return "resource" if "resources" in kinds else "behavior"


def _safe(name: str) -> bool:
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts and "\\" not in name and ":" not in name


def _has_flat_video(videos_js: bytes) -> bool:
    """画像モードの動画の一覧に、会場で流せる平面の動画があるか。"""
    from convert_image_mode import read_image_videos_js
    from image_mode.rp import resizable

    _namespace, videos = read_image_videos_js(videos_js.decode("utf-8"))
    return any(resizable(video) for video in videos)


def _venue_script(names: set[str], read, folders: list[str]) -> str | None:
    """最初に入ったときの会場を建てるスクリプトの、動画の一覧のファイル (そこに会場の印を足す)。無ければ None。

    両方のモードを入れたアドオンでも、建てるのは 1 つだけ。画像モードを先に選び、平面の動画が無ければブロックモード。
    """
    marker = b"VIDEO_MODULE.WORLD_STAGE"
    for script, videos in (("image_screens.js", "image_videos.js"), ("main.js", "videos.js")):
        for folder in folders:
            path = f"{folder}scripts/{videos}"
            runner = f"{folder}scripts/{script}"
            if path not in names or runner not in names or marker not in read(runner):
                continue
            if videos == "videos.js" or _has_flat_video(read(path)):
                return path
    return None


def world_from_addon(addon: bytes, name: str, stage: str = DEFAULT_STAGE, now: int | None = None) -> bytes:
    """.mcaddon (zip の bytes) から .mcworld (zip の bytes) を作る。会場はスクリーンブロックのあるアドオンだけ。

    パックの中身は 1 つずつ読んで写す。全部を同時に持つと、ブラウザ版の 32 ビットのメモリが足りなくなる (#256)。
    """
    if stage not in STAGES:
        raise ValueError(f"stage は {', '.join(STAGES)} のどれか / unknown stage: {stage}")
    with zipfile.ZipFile(io.BytesIO(addon)) as archive:
        return _world_from_archive(archive, name, stage, now)


# アドオンの独自のコマンドとスクリーンブロックは、この版からのアドオンにだけ入る (legacy_target.py の latest)
OPERABLE_ENGINE = [1, 26, 10]


def _world_from_archive(addon: zipfile.ZipFile, name: str, stage: str, now: int | None) -> bytes:
    names = {info.filename for info in addon.infolist() if not info.is_dir()}
    unsafe = next((path for path in sorted(names) if not _safe(path)), None)
    if unsafe is not None:
        raise ValueError(f"アドオンの中のファイル名が正しくありません / bad file name in the add-on: {unsafe}")
    folders = sorted(path[:-len("manifest.json")] for path in names if re.fullmatch(r"[^/]+/manifest\.json", path))
    if not folders:
        raise ValueError("アドオンの中に manifest.json がありません / no manifest.json in the add-on")
    venue = _venue_script(names, addon.read, folders) if stage != "none" else None
    # ワールドの中のパス → 中身。str はアドオンの中のパスで、書くときに読む
    files: dict[str, bytes | str] = {}
    enabled: dict[str, list] = {"behavior": [], "resource": []}
    engine = [1, 21, 0]
    icon = None
    for folder in folders:
        manifest = json.loads(addon.read(f"{folder}manifest.json"))
        header = manifest["header"]
        kind = _pack_kind(manifest)
        needs = list(header.get("min_engine_version", engine))
        if kind == "behavior" and needs < OPERABLE_ENGINE:
            raise ValueError("古い版 (1.21.80〜1.26.0) 向けのアドオンからは、ワールドを作れません。操作に /scriptevent が要り、チートなしのワールドでは"
                             "動かせないためです。1.26.10 以降向けに作り直してください / cannot make a world from an add-on for older versions "
                             "(1.21.80-1.26.0): it is controlled with /scriptevent, which needs cheats. Build it again for 1.26.10 or later")
        engine = max(engine, needs)
        # パックのフォルダの名前は短く (ゲーム機では、パックの中のパスの長さに上限がある)
        target = f"{kind}_packs/pack{len(enabled[kind])}/"
        enabled[kind].append({"pack_id": header["uuid"], "version": header["version"]})
        if not icon and f"{folder}pack_icon.png" in names:
            icon = addon.read(f"{folder}pack_icon.png")
        files.update({target + path[len(folder):]: path for path in names if path.startswith(folder)})
        if venue and venue.startswith(folder):
            files[target + venue[len(folder):]] = addon.read(venue).rstrip() + f'\nexport const WORLD_STAGE = "{stage}";\n'.encode()
    for kind, packs in enabled.items():
        files[f"world_{kind}_packs.json"] = json.dumps(packs, indent=2).encode()
    files["levelname.txt"] = name.encode("utf-8")
    files["level.dat"] = level_dat(name, engine, stage, now)
    if icon:
        files["world_icon.jpeg"] = _world_icon(icon)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as world:
        for path in sorted(files):
            content = files[path]
            world.writestr(path, addon.read(content) if isinstance(content, str) else content)
    return buffer.getvalue()


def _world_icon(png: bytes) -> bytes:
    """パックのアイコンを、ワールドの一覧の絵 (16:9) にする。余りは暗い色。"""
    from PIL import Image

    size = (800, 450)
    canvas = Image.new("RGB", size, (16, 17, 22))
    icon = Image.open(io.BytesIO(png)).convert("RGBA")
    icon = icon.resize((size[1], size[1]), Image.Resampling.LANCZOS)
    canvas.paste(icon, ((size[0] - size[1]) // 2, 0), icon)
    out = io.BytesIO()
    canvas.save(out, "JPEG", quality=88)
    return out.getvalue()


def pack_title(addon: bytes) -> str:
    """アドオンの名前 (最初のパックの manifest の名前。末尾の「 BP」と版の番号は外す)。"""
    with zipfile.ZipFile(io.BytesIO(addon)) as archive:
        path = min((n for n in archive.namelist() if re.fullmatch(r"[^/]+/manifest\.json", n)), default=None)
        if path is None:
            raise ValueError("アドオンの中に manifest.json がありません / no manifest.json in the add-on")
        name = str(json.loads(archive.read(path))["header"]["name"])
    return re.sub(r"\s+v\d+(\.\d+)+$", "", re.sub(r"\s+(BP|RP)$", "", name))


def write_world(addon_path, output=None, name: str | None = None, stage: str = DEFAULT_STAGE) -> Path:
    """アドオンのファイルから、隣 (か output) にワールドのファイルを書く。"""
    from mvcodec.fileio import write_file_atomic

    source = Path(addon_path)
    data = source.read_bytes()
    target = Path(output) if output else source.with_suffix(".mcworld")
    write_file_atomic(target, world_from_addon(data, name or pack_title(data), stage))
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="アドオン (.mcaddon) から、アドオン入りのワールド (.mcworld) を作る")
    parser.add_argument("addon", help="元の .mcaddon")
    parser.add_argument("--output", "-o", help="出力 (既定は元のファイルの隣の .mcworld)")
    parser.add_argument("--name", help="ワールドの名前 (既定はアドオンの名前)")
    parser.add_argument("--stage", choices=STAGES, default=DEFAULT_STAGE,
                        help="最初に入ったときに建てる会場 (cinema = 映画館、live = ライブの舞台、none = 無し)")
    args = parser.parse_args(argv)
    try:
        print(f"ワールドを作りました: {write_world(args.addon, args.output, args.name, args.stage)}")
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
