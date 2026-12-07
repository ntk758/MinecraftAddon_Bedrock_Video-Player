"""画像モードのアドオン (BP + RP) の中身を、Minecraft で動かさずに構造だけ確かめる。

確かめること (どれも「ファイルの上で」合っているかだけ。実機で読み込めるか・映るかは確かめられない):
- JSON が読める
- client entity が名指すテクスチャ・geometry・render controller がある (サブパックの中のエンティティは、そのサブパックと本体から探す)
- BP のエンティティごとに、同じ ID の client entity がある (無いと実機では何も映らない)
- sound_definitions が名指す音のファイルがある
- manifest のサブパックのフォルダにファイルがある
- テクスチャの一辺が max_side 以内 (既定 2048。Microsoft Learn の手作りアトラスの目安)

texture_stats は Texture Budgets と同じ数え方 (画素数 × 4 バイト。pack_icon などテクスチャのフォルダの外は数えない)。
標準ライブラリだけで動く (画像の大きさは PNG の頭から読み、PNG でなければ Pillow があれば使う)。
"""
from __future__ import annotations

import json
import struct
import zipfile


MIB = 1024 * 1024
MAX_SIDE = 2048
TEXTURE_EXTENSIONS = (".png", ".tga", ".jpg", ".jpeg")
SOUND_EXTENSIONS = (".ogg", ".wav", ".mp3", ".fsb")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SUBPACKS = "RP/subpacks/"


def read_addon(path) -> dict[str, bytes]:
    """.mcaddon (zip) の中身 (パス → bytes)。フォルダの項目は含めない。"""
    with zipfile.ZipFile(path) as archive:
        return {info.filename: archive.read(info) for info in archive.infolist() if not info.is_dir()}


def image_size(data: bytes) -> tuple[int, int] | None:
    """画像の (幅, 高さ)。読めなければ None。PNG は頭の 24 バイトだけ見る。"""
    if data[:8] == PNG_SIGNATURE and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    try:
        import io

        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            return image.size
    except Exception:  # noqa: BLE001 - 読めない画像は None にする
        return None


def _scope(path: str) -> str:
    """ファイルが本体 ("") かサブパック ("tier2") のどちらにあるか。RP の外は None 相当の "?"。"""
    if path.startswith(SUBPACKS):
        return path[len(SUBPACKS):].split("/", 1)[0]
    return "" if path.startswith("RP/") else "?"


def _inside(path: str) -> str:
    """RP/ または RP/subpacks/<名前>/ を取った、パックの中のパス。"""
    if path.startswith(SUBPACKS):
        return path[len(SUBPACKS):].split("/", 1)[1] if "/" in path[len(SUBPACKS):] else ""
    return path[3:] if path.startswith("RP/") else path


def _texture_files(files: dict[str, bytes]) -> dict[str, dict[str, bytes]]:
    """範囲 ("" か "tier2") → {パックの中のパス: bytes}。テクスチャのフォルダの中の画像だけ。"""
    found: dict[str, dict[str, bytes]] = {}
    for path, data in files.items():
        scope = _scope(path)
        inside = _inside(path)
        if scope == "?" or not inside.startswith("textures/") or not inside.lower().endswith(TEXTURE_EXTENSIONS):
            continue
        found.setdefault(scope, {})[inside] = data
    return found


def _has_file(files: dict[str, bytes], scope: str, name: str, extensions: tuple[str, ...]) -> bool:
    """name (拡張子なし) のファイルが、サブパック scope か本体にあるか。"""
    prefixes = ["RP/"] if scope == "" else [f"{SUBPACKS}{scope}/", "RP/"]
    return any(f"{prefix}{name}{extension}" in files for prefix in prefixes for extension in extensions)


def _json_files(files: dict[str, bytes], problems: list[str]) -> dict[str, object]:
    parsed: dict[str, object] = {}
    for path, data in sorted(files.items()):
        if not path.lower().endswith(".json"):
            continue
        try:
            parsed[path] = json.loads(data.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            problems.append(f"JSON が読めません: {path} ({error})")
    return parsed


def _geometry_ids(document) -> set[str]:
    ids: set[str] = set()
    if isinstance(document, dict):
        for entry in document.get("minecraft:geometry") or []:
            identifier = (entry.get("description") or {}).get("identifier") if isinstance(entry, dict) else None
            if identifier:
                ids.add(identifier)
        ids.update(key for key in document if str(key).startswith("geometry."))
    return ids


def _available(parsed: dict[str, object], folder: str, scope: str, extract) -> set[str]:
    """RP の folder (例 "models/") の JSON から extract が取り出した名前。サブパック scope なら、そのサブパックと本体の分。"""
    prefixes = ["RP/"] if scope == "" else [f"{SUBPACKS}{scope}/", "RP/"]
    names: set[str] = set()
    for path, document in parsed.items():
        if any(path.startswith(f"{prefix}{folder}") for prefix in prefixes):
            names.update(extract(document))
    return names


def check_files(files: dict[str, bytes], *, max_side: int = MAX_SIDE) -> list[str]:
    """問題のリスト (日本語の 1 行ずつ)。空なら構造は合っている。"""
    problems: list[str] = []
    parsed = _json_files(files, problems)

    client_ids: set[str] = set()
    for path, document in parsed.items():
        if not (path.startswith("RP/") and _inside(path).startswith("entity/") and isinstance(document, dict)):
            continue
        description = (document.get("minecraft:client_entity") or {}).get("description")
        if not isinstance(description, dict):
            continue
        scope = _scope(path)
        client_ids.add(description.get("identifier", ""))
        for key, texture in sorted((description.get("textures") or {}).items()):
            if not _has_file(files, scope, texture, TEXTURE_EXTENSIONS):
                problems.append(f"テクスチャが無い: {texture} ({path} の textures.{key})")
        for geometry in (description.get("geometry") or {}).values():
            known = _available(parsed, "models/", scope, _geometry_ids)
            if geometry not in known:
                problems.append(f"geometry が無い: {geometry} ({path})")
        for controller in description.get("render_controllers") or []:
            name = controller if isinstance(controller, str) else next(iter(controller), "")
            known = _available(parsed, "render_controllers/", scope,
                               lambda d: set(d.get("render_controllers") or {}) if isinstance(d, dict) else set())
            if name not in known:
                problems.append(f"render controller が無い: {name} ({path})")

    for path, document in parsed.items():
        if path.startswith("BP/entities/") and isinstance(document, dict):
            identifier = ((document.get("minecraft:entity") or {}).get("description") or {}).get("identifier")
            if identifier and identifier not in client_ids:
                problems.append(f"client entity が無い (BP のエンティティだけ): {identifier} ({path})")

    # ブロックのテクスチャ (画像モードのスクリーンブロック)。textures は 1 つの名前か、名前 ({"path": …} も) の並び
    terrain = parsed.get("RP/textures/terrain_texture.json")
    if isinstance(terrain, dict):
        for key, entry in sorted((terrain.get("texture_data") or {}).items()):
            names = entry.get("textures") if isinstance(entry, dict) else None
            for name in names if isinstance(names, list) else [names]:
                name = name.get("path") if isinstance(name, dict) else name
                if isinstance(name, str) and not _has_file(files, "", name, TEXTURE_EXTENSIONS):
                    problems.append(f"テクスチャが無い: {name} (terrain_texture.json の {key})")

    definitions = parsed.get("RP/sounds/sound_definitions.json")
    if isinstance(definitions, dict):
        for key, definition in sorted((definitions.get("sound_definitions") or {}).items()):
            for sound in definition.get("sounds") or []:
                name = sound if isinstance(sound, str) else sound.get("name", "")
                if not any(f"RP/{name}{extension}" in files for extension in SOUND_EXTENSIONS):
                    problems.append(f"音のファイルが無い: {name} (sound_definitions の {key})")

    manifest = parsed.get("RP/manifest.json")
    if isinstance(manifest, dict):
        for subpack in manifest.get("subpacks") or []:
            folder = subpack.get("folder_name", "")
            if not any(path.startswith(f"{SUBPACKS}{folder}/") for path in files):
                problems.append(f"サブパックのフォルダにファイルが無い: {folder} (RP/manifest.json)")

    for scope, textures in sorted(_texture_files(files).items()):
        for inside, data in sorted(textures.items()):
            size = image_size(data)
            if size is None:
                if not inside.lower().endswith(".tga"):
                    problems.append(f"画像が読めません: {inside}")
            elif max(size) > max_side:
                where = "RP/" if scope == "" else f"{SUBPACKS}{scope}/"
                problems.append(f"テクスチャの一辺が {max_side} を超えています: {where}{inside} ({size[0]}x{size[1]})")
    return problems


def _tally(textures: dict[str, bytes]) -> dict:
    texels = 0
    max_side = 0
    for data in textures.values():
        size = image_size(data)
        if size:
            texels += size[0] * size[1]
            max_side = max(max_side, *size)
    return {"count": len(textures), "texels": texels, "bytes": texels * 4, "mib": round(texels * 4 / MIB, 1),
            "max_side": max_side}


def texture_stats(files: dict[str, bytes]) -> dict:
    """テクスチャの数・画素数・メモリの見積もり (画素 × 4 バイト)。サブパックがあれば Tier ごと (本体の分 + そのサブパックの分)。"""
    by_scope = _texture_files(files)
    everything = {f"{scope}|{inside}": data for scope, textures in by_scope.items() for inside, data in textures.items()}
    result = _tally(everything)
    shared = by_scope.get("", {})
    result["by_subpack"] = {scope: _tally({**shared, **textures}) for scope, textures in sorted(by_scope.items())
                            if scope != ""}
    return result


COMBINED_PREFIXES = {"BP_image/": "BP/", "RP_image/": "RP/"}


def image_part(files: dict[str, bytes]) -> dict[str, bytes]:
    """アドオンの画像モードの部分 (BP/・RP/ の名前)。オールインワン (convert_image_mode.combine_addons) なら BP_image/・
    RP_image/ を BP/・RP/ に戻したもの、画像モードだけのアドオンならそのまま、画像モードが無ければ空。"""
    part = {}
    for name, data in files.items():
        for prefix, inner in COMBINED_PREFIXES.items():
            if name.startswith(prefix):
                part[inner + name[len(prefix):]] = data
    if part:
        return part
    return dict(files) if "BP/scripts/image_main.js" in files else {}


def main(argv=None) -> int:
    """python -m image_mode.pack_check <addon>...: 画像モードの部分を確かめ、問題があれば 1 行ずつ出して 1 で終わる。"""
    import argparse

    parser = argparse.ArgumentParser(description="画像モードのアドオン (オールインワンなら画像モードの部分) を確かめる")
    parser.add_argument("addons", nargs="+")
    # 一辺の上限は、変換 (convert_image_mode.MAX_SHEET_SIDE) が書くときに確かめるのと同じ 4096 (MMD の人物のシート)
    parser.add_argument("--max-side", type=int, default=4096)
    args = parser.parse_args(argv)
    failed = False
    for path in args.addons:
        part = image_part(read_addon(path))
        if not part:
            print(f"{path}: no image mode part")
            continue
        problems = check_files(part, max_side=args.max_side)
        for problem in problems:
            print(f"{path}: {problem}")
        print(f"{path}: image mode part, {len(problems)} problems")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
