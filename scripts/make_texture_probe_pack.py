"""テクスチャを「いつ読み込み、いつ手放すか」を、Task Manager のメモリで測るための試験用アドオンを作る。

    python scripts/make_texture_probe_pack.py -o out/texture_probe.mcaddon [--count 6] [--size 2048]
    python scripts/make_texture_probe_pack.py --check out/alicia_720p_7s_full.mcaddon   (どのアドオンの中身も確かめる)

知りたいこと (docs/research/rendered_mmd_runtime_2026-11.md): 画像モードは動画の全部のシートを 1 つの client entity が名指す。
Minecraft は、パックを読んだ時・エンティティが出た時・描いた時のどれで、名指されたテクスチャを読み込むのか。
読み込まないシートを後から読み込む (遅延する) のなら、時間で区切ったエンティティで長い動画を流せる。

入っているもの (名前空間 bvpprobe、スクリプトなし):
- solo_a, solo_b ...: テクスチャを 1 枚ずつ名指す client entity (count 個。それぞれ別の絵、size × size)
- multi: count 枚の別のテクスチャを全部名指し、Molang が switch_seconds 秒ごとに次の 1 枚を選ぶ (画像モードと同じ作り)
- BP/functions/probe/*.mcfunction: /function probe/spawn_a (自分の前 6 ブロックに出す)・behind_a (後ろ 6 ブロック。
  南を向いて立てば、後ろは描かれない)・spawn_multi・behind_multi・remove_all (全部消す)
板は表と裏の両面に絵を貼るので、どの向きからでも見える。メモリを測る手順と結果の表は docs の文書にある。
"""
from __future__ import annotations

import argparse
import colorsys
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from convert_image_mode import MIN_ENGINE_VERSION, pack_uuid  # noqa: E402
from image_mode import pack_check  # noqa: E402
from mvcodec.resources import use_utf8_for_pipes  # noqa: E402
from pack_builder import build_manifest_version, write_file_atomic  # noqa: E402

NAMESPACE = "bvpprobe"
FAMILY = "bvp_probe"
MAX_COUNT = 26            # a〜z
MIN_SIZE, MAX_SIZE = 16, 8192
MIB = 1024 * 1024
# 板の大きさ (ブロック)。geometry の単位は 1/16 ブロック
PLANE_BLOCKS = 6
DISTANCE = 6
TIER5_BUDGET_MB = 800


def planned_bytes(count: int, size: int) -> int:
    """全部のテクスチャのメモリの見積もり (画素 × 4 バイト)。1 枚ずつの count 枚と、multi が名指す count 枚。"""
    return 2 * count * size * size * 4


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:   # 古い Pillow は大きさを選べない
        return ImageFont.load_default()


def texture_png(kind: str, letter: str, index: int, total: int, size: int) -> bytes:
    """1 枚ごとに違う絵 (色相・文字・格子)。同じ絵だと、同じテクスチャとして共有されかねないので全部変える。"""
    hue = (index + (0.5 if kind == "multi" else 0.0)) / (total + 0.5)
    base = np.array(colorsys.hsv_to_rgb(hue % 1.0, 0.75, 0.9)) * 255
    ramp = np.linspace(0.45, 1.0, size, dtype=np.float32)
    pixels = np.empty((size, size, 4), np.uint8)
    pixels[..., :3] = (ramp[None, :, None] * ramp[:, None, None] * base[None, None, :]).astype(np.uint8)
    pixels[..., 3] = 255
    step = max(size // 8, 2)
    pixels[::step, :, :3] = 255
    pixels[:, ::step, :3] = 255
    image = Image.fromarray(pixels, "RGBA")
    draw = ImageDraw.Draw(image)
    draw.text((size * 0.08, size * 0.02), letter.upper(), fill=(255, 255, 255, 255), font=_font(max(size // 2, 8)))
    draw.text((size * 0.08, size * 0.62), f"{kind} {letter.upper()} {size}", fill=(0, 0, 0, 255), font=_font(max(size // 10, 8)))
    buffer = io.BytesIO()
    image.save(buffer, "PNG", compress_level=1)
    return buffer.getvalue()


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def entity_json(identifier: str, namespace: str) -> dict:
    """BP のエンティティ: 動かない・落ちない・押されない。/summon で出し、family で /kill できる。"""
    return {
        "format_version": "1.26.0",
        "minecraft:entity": {
            "description": {"identifier": f"{namespace}:{identifier}", "is_spawnable": False, "is_summonable": True,
                            "is_experimental": False},
            "components": {
                "minecraft:type_family": {"family": [FAMILY]},
                "minecraft:physics": {"has_gravity": False, "has_collision": False},
                "minecraft:pushable": {"is_pushable": False, "is_pushable_by_piston": False},
                "minecraft:collision_box": {"width": 0.1, "height": 0.1},
                "minecraft:persistent": {},
                "minecraft:knockback_resistance": {"value": 1},
                "minecraft:health": {"value": 1000, "max": 1000},
            },
        },
    }


def geometry_json(size: int, namespace: str) -> dict:
    """表と裏に size × size の絵を貼った、厚み 0 の板 (全部のエンティティが共有)。"""
    units = PLANE_BLOCKS * 16
    face = {"uv": [0, 0], "uv_size": [size, size]}
    return {
        "format_version": "1.12.0",
        "minecraft:geometry": [{
            "description": {"identifier": f"geometry.{namespace}.plane", "texture_width": size, "texture_height": size,
                            "visible_bounds_width": PLANE_BLOCKS * 2, "visible_bounds_height": PLANE_BLOCKS * 2,
                            "visible_bounds_offset": [0, PLANE_BLOCKS / 2, 0]},
            "bones": [{"name": "plane", "pivot": [0, 0, 0], "cubes": [
                {"origin": [-units // 2, 0, 0], "size": [units, units, 0], "uv": {"north": face, "south": face}}]}],
        }],
    }


def render_controllers_json(count: int, namespace: str) -> dict:
    sheets = [f"Texture.sheet_{n}" for n in range(count)]
    common = {"geometry": "Geometry.default", "materials": [{"*": "Material.default"}], "ignore_lighting": True}
    return {
        "format_version": "1.10.0",
        "render_controllers": {
            f"controller.render.{namespace}.solo": {**common, "textures": ["Texture.default"]},
            f"controller.render.{namespace}.multi": {**common, "arrays": {"textures": {"Array.sheets": sheets}},
                                                      "textures": ["Array.sheets[v.sheet]"]},
        },
    }


def client_entity_json(identifier: str, textures: dict, controller: str, namespace: str, scripts: dict | None = None) -> dict:
    description = {
        "identifier": f"{namespace}:{identifier}",
        "materials": {"default": "entity"},
        "textures": textures,
        "geometry": {"default": f"geometry.{namespace}.plane"},
        "render_controllers": [f"controller.render.{namespace}.{controller}"],
    }
    if scripts:
        description["scripts"] = scripts
    return {"format_version": "1.10.0", "minecraft:client_entity": {"description": description}}


def _number(value: float):
    return int(value) if float(value) == int(value) else value


def build_files(count: int = 6, size: int = 2048, switch_seconds: float = 5, namespace: str = NAMESPACE,
                pack_name: str = "BVP Texture Probe") -> tuple[dict, dict]:
    """アドオンのファイル (パス → bytes) と、数の情報を作る。"""
    letters = "abcdefghijklmnopqrstuvwxyz"[:count]
    files: dict[str, bytes] = {}

    def put(path: str, content) -> None:
        files[path] = content.encode("utf-8") if isinstance(content, str) else bytes(content)

    version = build_manifest_version()
    bp_uuid, rp_uuid = pack_uuid(namespace, pack_name, "bp"), pack_uuid(namespace, pack_name, "rp")
    description = f"Texture loading probe: {count} x {size}x{size} textures, one at a time or all in one entity"
    put("BP/manifest.json", _dump({
        "format_version": 2,
        "header": {"name": pack_name, "description": description, "uuid": bp_uuid, "version": version,
                   "min_engine_version": MIN_ENGINE_VERSION},
        "modules": [{"description": "Data", "type": "data", "uuid": pack_uuid(namespace, pack_name, "bp-data"),
                     "version": version}],
        "dependencies": [{"uuid": rp_uuid, "version": version}]}))
    put("RP/manifest.json", _dump({
        "format_version": 2,
        "header": {"name": f"{pack_name} Res", "description": description, "uuid": rp_uuid, "version": version,
                   "min_engine_version": MIN_ENGINE_VERSION},
        "modules": [{"description": "Resources", "type": "resources", "uuid": pack_uuid(namespace, pack_name, "rp-resources"),
                     "version": version}],
        "dependencies": [{"uuid": bp_uuid, "version": version}]}))
    put("RP/models/entity/plane.geo.json", _dump(geometry_json(size, namespace)))
    put("RP/render_controllers/probe.json", _dump(render_controllers_json(count, namespace)))

    total = count * 2
    for index, letter in enumerate(letters):
        put(f"RP/textures/bvp_probe/solo_{letter}.png", texture_png("solo", letter, index, total, size))
        put(f"RP/textures/bvp_probe/multi_{letter}.png", texture_png("multi", letter, count + index, total, size))
        put(f"BP/entities/solo_{letter}.json", _dump(entity_json(f"solo_{letter}", namespace)))
        put(f"RP/entity/solo_{letter}.json", _dump(client_entity_json(
            f"solo_{letter}", {"default": f"textures/bvp_probe/solo_{letter}"}, "solo", namespace)))
        put(f"BP/functions/probe/spawn_{letter}.mcfunction", f"summon {namespace}:solo_{letter} ~ ~ ~{DISTANCE}\n")
        put(f"BP/functions/probe/behind_{letter}.mcfunction", f"summon {namespace}:solo_{letter} ~ ~ ~-{DISTANCE}\n")

    seconds = _number(switch_seconds)
    put("BP/entities/multi.json", _dump(entity_json("multi", namespace)))
    put("RP/entity/multi.json", _dump(client_entity_json(
        "multi", {f"sheet_{n}": f"textures/bvp_probe/multi_{letter}" for n, letter in enumerate(letters)}, "multi", namespace,
        scripts={"pre_animation": [f"v.sheet = math.mod(math.floor(q.life_time / {seconds}), {count});"]})))
    put("BP/functions/probe/spawn_multi.mcfunction", f"summon {namespace}:multi ~ ~ ~{DISTANCE}\n")
    put("BP/functions/probe/behind_multi.mcfunction", f"summon {namespace}:multi ~ ~ ~-{DISTANCE}\n")
    put("BP/functions/probe/remove_all.mcfunction", f"kill @e[family={FAMILY}]\n")

    bytes_total = planned_bytes(count, size)
    return files, {"count": count, "size": size, "texture_count": total, "bytes": bytes_total, "mib": bytes_total / MIB,
                   "switch_seconds": seconds}


def check_command(path: Path) -> int:
    """アドオンの構造を確かめて、テクスチャの数とメモリの見積もりを出す (どのアドオンでもよい)。0 = 問題なし。"""
    files = pack_check.read_addon(path)
    problems = pack_check.check_files(files)
    stats = pack_check.texture_stats(files)
    print(f"{path}")
    print(f"テクスチャ {stats['count']} 枚、{stats['texels']:,} 画素 = {stats['bytes']:,} バイト ({stats['mib']} MiB)、"
          f"一番大きい一辺 {stats['max_side']}")
    for name, sub in stats["by_subpack"].items():
        print(f"  サブパック {name}: {sub['count']} 枚、{sub['mib']} MiB (本体の分を含む)")
    if problems:
        print(f"問題 {len(problems)} 件:")
        for problem in problems:
            print(f"  {problem}")
        return 1
    print("構造の問題はありません (実機で読み込めるかは確かめていません)")
    return 0


def _bounded_int(low: int, high: int):
    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError as error:
            raise argparse.ArgumentTypeError(f"整数にしてください: {text}") from error
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"{low}〜{high} にしてください: {text}")
        return value
    return parse


def _positive(text: str) -> float:
    try:
        value = float(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"数にしてください: {text}") from error
    if not 0 < value <= 3600:
        raise argparse.ArgumentTypeError(f"0 より大きく 3600 以下にしてください: {text}")
    return value


def main(argv=None) -> int:
    use_utf8_for_pipes()
    parser = argparse.ArgumentParser(description="テクスチャの読み込みを測るための試験用アドオンを作る")
    parser.add_argument("--output", "-o", default="texture_probe.mcaddon", help="出力の .mcaddon")
    parser.add_argument("--count", type=_bounded_int(1, MAX_COUNT), default=6, help="エンティティの数 (1〜26、既定 6)")
    parser.add_argument("--size", type=_bounded_int(MIN_SIZE, MAX_SIZE), default=2048,
                        help="テクスチャの一辺 (画素、既定 2048 = 1 枚 16 MiB)")
    parser.add_argument("--switch-seconds", type=_positive, default=5, help="multi が次の絵へ切り替える間隔 (秒、既定 5)")
    parser.add_argument("--namespace", default=NAMESPACE, help=f"名前空間 (既定 {NAMESPACE})")
    parser.add_argument("--pack-name", default="BVP Texture Probe")
    parser.add_argument("--check", default=None, metavar="ADDON", help="作らずに、このアドオンの構造とテクスチャの数・メモリを確かめる")
    args = parser.parse_args(argv)
    if args.check:
        return check_command(Path(args.check))
    files, info = build_files(args.count, args.size, args.switch_seconds, args.namespace, args.pack_name)
    problems = pack_check.check_files(files, max_side=max(args.size, 1))
    if problems:   # 作り方の間違い。出さない
        print("エラー: 作ったアドオンの中身がそろっていません:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.writestr(path, files[path])
    write_file_atomic(output, buffer.getvalue())
    print(f"出力: {output} ({output.stat().st_size / MIB:.1f} MiB)")
    print(f"テクスチャ {info['texture_count']} 枚 ({args.count} 枚ずつ 2 組、{args.size}x{args.size}) = {info['mib']:.0f} MiB "
          f"(Tier 5 の予算 {TIER5_BUDGET_MB} MB の {info['mib'] * MIB / (TIER5_BUDGET_MB * 1_000_000) * 100:.0f} %)")
    print(f"1 組 (solo の全部、または multi の全部) = {info['mib'] / 2:.0f} MiB。全部を読み込むと、読み込む前より 1 組ぶん増える見込み (実機で確かめる)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
