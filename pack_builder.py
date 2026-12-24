"""変換したデータ・サムネイル・音声から .mcaddon を組み立てる (GUI とブラウザ版で共通)。

tkinter・ffmpeg を使わないので、ブラウザの中の Python (Pyodide、web/) でも動く。
動画の変換・サムネイル・音声の切り出しは呼び出し側が行い、ここではファイルを並べて zip にするだけ。
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import struct
import time
import uuid
import zipfile
import zlib
from pathlib import Path

from block_models import KINDS, geometry, texture as block_texture
from gui_i18n import FALLBACK_LANGUAGE, LOCALES, MINECRAFT_LOCALES, addon_lang_files
from mvcodec.fileio import write_file_atomic  # noqa: F401 (前からこのモジュールにあった名前。GUI・画像モードが使う)
from mvcodec.limits import MAX_ID_LENGTH, MAX_NAMESPACE_LENGTH, clean_title, pack_name_problem
from pack_metadata import (CREDIT, PACK_VERSION, changelog_markdown, credited_description, license_files, manifest_description, manifest_metadata,
                           version_text)

APP_DIR = Path(__file__).resolve().parent
MANIFEST = APP_DIR / "manifest.json"
MAIN_SCRIPT = APP_DIR / "main.js"
CODEC_SCRIPT = APP_DIR / "codec.js"
# アドオンの scripts/ に入れるファイル (テストもこの一覧でモックの作業フォルダに並べる)
# main.js と screen_system.js がいつも import するもの。旧版向けの出力にも入れる
SHARED_SCRIPTS = ("screen_system.js", "film_shots.js", "playback_tuning.js", "screen_events.js", "screen_effects.js")
# スクリーンブロックのときだけ import するもの (main.js の legacy:screen_imports の範囲)
# 会場 (映画館・ライブの舞台)。画像モードのパック (convert_image_mode.py) にも入れる
STAGE_SCRIPTS = ("world_area.js", "stage_runner.js", "stage_builder.js", "venue_shapes.js", "venue_cinema.js", "venue_live.js")
SCREEN_BLOCK_SCRIPTS = ("screen_ui.js", "screen_links.js", "block_colors.js", *STAGE_SCRIPTS)
ADDON_SCRIPTS = ("main.js", "codec.js", *SHARED_SCRIPTS, *SCREEN_BLOCK_SCRIPTS)
# main.js にこの印があれば、スクリーンブロック (BP/blocks・テクスチャ・ブロック名) も入れる。旧版向けの出力
# (legacy_target.py) は印の範囲ごと消すので、ブロックも入れない (カスタムコンポーネント V2 は Script API 2.x から)
SCREEN_BLOCK_MARKER = "// <legacy:screens>"
# カスタムブロックの定義の版。minecraft:redstone_consumer を実験なしで使えるのは 1.26.0 から (Microsoft の Update 1.26.0)。
# アドオンの min_engine_version (1.26.10) より古い
SCREEN_BLOCK_FORMAT = "1.26.0"
# スクリーンブロックのレシピの定義の版 (Microsoft の Troubleshooting Add-Ons にある minecraft:recipe_shaped の例と同じ)
RECIPE_FORMAT = "1.21.40"

BUILD_STAMP_EPOCH = 1704067200  # 2024-01-01T00:00:00Z
# 再ビルドしたパックをワールドが「新しい版」と認識できるよう、ビルド日時をバージョン番号に使う。
# Bedrock はバージョン番号の各要素を 16bit (0〜65535) で扱う。超えるとマニフェストが不正になりインポートできない
MANIFEST_VERSION_MAX = 65535
# main.js の AUDIO_CHUNK_SECONDS と一致させること
AUDIO_CHUNK_SECONDS = 10


# 動画 ID とコマンドの接頭辞に使える文字。動画 ID は videos.js の名前・zip の中のパス (frames_<ID>.js など) に、接頭辞は
# main.js の文字列とコマンドの名前 (/<接頭辞>:setup) にそのまま入るので、ここで確かめる (呼び出し側の検査が漏れても壊さない)
SAFE_NAME = re.compile(r"[a-z0-9_]+")
# Minecraft のコマンドの名前空間なので、独自のコマンドを登録できない
RESERVED_NAMESPACES = {"minecraft"}
# 変換の出力 (frames_*.js) の、だまし絵の背景の映像の動画 ID
STAGE_BACKGROUND = re.compile(r'"stage_background":\s*"([^"]*)"')
# main.js の中の、接頭辞を差し替える行
NAMESPACE_LINE = 'const EVENT_NAMESPACE = "badapple";'


def check_names(ids, namespace: str) -> None:
    """動画 ID と接頭辞が SAFE_NAME だけでできていて、長さの上限 (mvcodec/limits.py) 以内で、接頭辞が予約された名前でない
    ことを確かめる (違えば ValueError)。"""
    bad = sorted({video_id for video_id in ids if not SAFE_NAME.fullmatch(str(video_id))})
    if bad:
        raise ValueError(f"動画 ID は小文字の英数字と _ だけにしてください / video IDs may only use a-z, 0-9 and _: "
                         f"{', '.join(map(repr, bad))}")
    # アドオンのスクリプトは長い ID を保存から読み戻せず (#199)、パックの中のパスも長くなりすぎる (#186)
    long_ids = sorted({video_id for video_id in ids if len(str(video_id)) > MAX_ID_LENGTH})
    if long_ids:
        raise ValueError(f"動画 ID は {MAX_ID_LENGTH} 文字以内にしてください / video IDs must be at most {MAX_ID_LENGTH} "
                         f"characters: {', '.join(map(repr, long_ids))}")
    if not SAFE_NAME.fullmatch(str(namespace)) or namespace in RESERVED_NAMESPACES:
        raise ValueError(f"コマンドの接頭辞は小文字の英数字と _ だけで、minecraft 以外にしてください / "
                         f"the command prefix may only use a-z, 0-9 and _ and must not be minecraft: {namespace!r}")
    if len(namespace) > MAX_NAMESPACE_LENGTH:
        raise ValueError(f"コマンドの接頭辞は {MAX_NAMESPACE_LENGTH} 文字以内にしてください / the command prefix must be at "
                         f"most {MAX_NAMESPACE_LENGTH} characters: {namespace!r}")


def check_pack_name(pack_name: str) -> None:
    """パック名に改行などの制御文字があれば ValueError (manifest の名前・UUID の元・テクスチャの一覧に入る。#187・#194)。"""
    problem = pack_name_problem(pack_name)
    if problem:
        raise ValueError(f"{problem}: {pack_name!r}")


# 製品名を "Block Video Player" から変えた (v6.36.0)。既定のパック名のまま作り直した人のパックが別のパックに
# ならないよう、新しい既定の名前は前の名前と同じ UUID にする
RENAMED_PACK_NAMES = {"Block & Image Video Player": "Block Video Player"}


# 変換ツールの既定の値 (GUI・ブラウザ版の入力欄と同じ)
DEFAULT_PACK_NAME = "Block & Image Video Player"
DEFAULT_NAMESPACE = "badapple"


def shares_default_prefix(pack_name: str, namespace: str) -> bool:
    """パック名だけを変えて、接頭辞が既定のままか (変換ツールが、接頭辞も変えるように知らせる)。

    別のパックになるので同じワールドに 2 つ入れられるが、コマンドとブロックの名前が同じなので、片方が動かない。
    ブラウザ版の web/list_rules.js の sharesDefaultPrefix と同じ決まり。"""
    name = pack_name.strip() or DEFAULT_PACK_NAME
    return namespace == DEFAULT_NAMESPACE and RENAMED_PACK_NAMES.get(name, name) != RENAMED_PACK_NAMES[DEFAULT_PACK_NAME]


def stable_pack_uuid(namespace: str, pack_name: str, role: str) -> str:
    """同じパック名・接頭辞なら毎回同じ UUID にする (再ビルドしても別パック扱いにならない)。"""
    pack_name = RENAMED_PACK_NAMES.get(pack_name, pack_name)
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"block-video-player/{namespace}/{pack_name}/{role}"))


def build_manifest_version(now: float | None = None) -> list[int]:
    """[major, 2024-01-01 からの日数, その日の分 (0〜1439)]。

    UUID が同じでも新しいビルドを「新しい版」として読み込ませるため、ビルドごとに必ず大きくなる値にする。
    どの要素も MANIFEST_VERSION_MAX 以下 (日数は約 179 年分まで収まる)。
    """
    now = time.time() if now is None else now
    minutes = max(0, int(now - BUILD_STAMP_EPOCH) // 60)
    days, minute_of_day = divmod(minutes, 24 * 60)
    return [PACK_VERSION[0], min(days, MANIFEST_VERSION_MAX), minute_of_day]


def frame_data_dims(frames_js: str) -> dict:
    """変換結果 (frames_*.js の文字列) から frame_count / width / height / depth を読む。"""
    dims = {}
    for key in ("frame_count", "width", "height", "depth"):
        match = re.search(rf'"{key}":\s*(\d+)', frames_js)
        if match:
            dims[key] = int(match.group(1))
    return dims


def vox_thumbnail_png(vox_path, size: int = 256, palette: str = "auto") -> bytes:
    """MagicaVoxel の最初のフレームを斜め上から見た立体の画像 (PNG の bytes)。.vox のサムネイルに使う。

    ブロックの選び方は変換 (convert.convert_vox) と同じ: 自動のときは全ブロックから、側面の色で一番近いものを選ぶ。
    上面はブロックの上面の色、正面と側面は側面の色で塗る。
    """
    import numpy as np
    from PIL import Image

    from mvcodec.color import PALETTES, side_palette
    from mvcodec.volume import AIR_LEVEL, iso_view, load_vox_frames, nearest_levels, vox_to_volume, vox_volume_shape

    blocks = PALETTES["all" if palette == "auto" else palette]
    top_rgb = np.array([item["rgb"] for item in blocks], dtype=np.float64)
    side_rgb = np.array([item["rgb"] for item in side_palette(blocks)], dtype=np.float64)
    frames, vox_palette = load_vox_frames(vox_path)
    color_to_level = np.full(256, AIR_LEVEL, dtype=np.int16)
    color_to_level[1:] = nearest_levels(vox_palette[:255, :3], side_rgb)
    volume = vox_to_volume(frames[0], vox_volume_shape(frames), color_to_level)
    table = np.vstack([top_rgb, np.zeros((256, 3))])
    side_table = np.vstack([side_rgb, np.zeros((256, 3))])
    image = Image.fromarray(iso_view(volume, rgb=table[volume], side_rgb=side_table[volume], background=(0, 0, 0)))
    if max(image.size) > size:
        image.thumbnail((size, size), Image.Resampling.LANCZOS)
    else:
        scale = size // max(image.size)
        image = image.resize((image.width * scale, image.height * scale), Image.Resampling.NEAREST)
    canvas = Image.new("RGB", (size, size))
    canvas.paste(image, ((size - image.width) // 2, (size - image.height) // 2))
    out = io.BytesIO()
    canvas.save(out, format="PNG")
    return out.getvalue()


def subtitles_js(cues) -> str:
    """1 本の動画の字幕 (subs_<ID>.js)。[[始まりのミリ秒, 終わりのミリ秒, "文"], ...] を JSON で書く。"""
    rows = [[int(start), int(end), str(text)] for start, end, text in cues]
    return f"export const SUBTITLES = {json.dumps(rows, ensure_ascii=False, separators=(',', ':'))};" + chr(10)


def videos_js(entries: list[dict], subtitled_ids=()) -> str:
    """動画の一覧 (videos.js)。字幕のある動画は、その字幕も SUBTITLES に入れる (無ければ空の {})。"""
    lines = [f'import {{ FRAME_DATA as video_{e["id"]} }} from "./frames_{e["id"]}.js";' for e in entries]
    lines += [f'import {{ SUBTITLES as subs_{video_id} }} from "./subs_{video_id}.js";' for video_id in subtitled_ids]
    lines.append("")
    members = ", ".join(f'"{e["id"]}": video_{e["id"]}' for e in entries)
    lines.append(f"export const VIDEOS = {{ {members} }};")
    subtitle_members = ", ".join(f'"{video_id}": subs_{video_id}' for video_id in subtitled_ids)
    lines.append(f"export const SUBTITLES = {{ {subtitle_members} }};" if subtitled_ids else "export const SUBTITLES = {};")
    lines.append("")
    lines.append(f"export const VIDEO_LIST = {json.dumps(entries, ensure_ascii=False, separators=(',', ':'))};")
    lines.append("")
    return "\n".join(lines)


# 同じ動画の立体版と平面版をセットで入れるとき: 平面版の動画 ID の末尾と、一覧に出す名前の印
FLAT_PAIR_SUFFIX = "_flat"
PAIR_TITLE_3D = "{title} (3D)"
PAIR_TITLE_2D = "{title} (2D)"


def flat_pair_dither(dither_method: str) -> str:
    """平面版のディザ。立体のモードではディザを「なし」にする (粒が立体の表面のノイズになる) ので、そのときは平面の
    既定の Blue Noise にする。ほかのディザを選んでいれば、それを使う。"""
    return "blue_noise" if dither_method == "none" else dither_method


def _png_rgba(pixels: list[list[tuple[int, int, int, int]]]) -> bytes:
    """RGBA の画素 (行のリスト) を PNG にする (Pillow を使わない。ブラウザ版でも同じバイト列になる)。"""
    height, width = len(pixels), len(pixels[0])
    raw = b"".join(b"\x00" + bytes(c for px in row for c in px) for row in pixels)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _round_texture(alpha) -> bytes:
    """白い粒の絵 (16x16)。alpha(真ん中からの距離 0〜1) が不透明度 (0〜1)。色は粒の定義で付ける。"""
    rows = []
    for y in range(16):
        distances = [min(1.0, math.hypot(x - 7.5, y - 7.5) / 8) for x in range(16)]
        rows.append([(255, 255, 255, round(255 * max(0.0, min(1.0, alpha(d))))) for d in distances])
    return _png_rgba(rows)


def _sparkle_texture() -> bytes:
    """きらめきの絵 (16x16)。真ん中が明るい十字の光。"""
    rows = []
    for y in range(16):
        across = [(abs(x - 7.5) / 8, abs(y - 7.5) / 8) for x in range(16)]
        rows.append([(255, 255, 255, round(255 * max(0.0, 1 - 9 * a * b - max(a, b)))) for a, b in across])
    return _png_rgba(rows)


def _particle(identifier: str, texture: str, material: str, lifetime, size, color: list, speed=0, direction=None,
              acceleration=None) -> dict:
    """粒を 1 つ出して終わる粒の定義 (Microsoft の Smoke_particle の例と同じ形)。出す場所と数は screen_links.js が決める。"""
    components = {
        "minecraft:emitter_rate_instant": {"num_particles": 1},
        "minecraft:emitter_lifetime_once": {"active_time": 1},
        "minecraft:emitter_shape_point": {"direction": direction or [0, 1, 0]},
        "minecraft:particle_initial_speed": speed,
        "minecraft:particle_lifetime_expression": {"max_lifetime": lifetime},
        "minecraft:particle_motion_dynamic": {"linear_acceleration": acceleration or [0, 0, 0]},
        "minecraft:particle_appearance_billboard": {
            "size": size, "facing_camera_mode": "lookat_xyz",
            "uv": {"texture_width": 16, "texture_height": 16, "uv": [0, 0], "uv_size": [16, 16]},
        },
        "minecraft:particle_appearance_tinting": {"color": color},
    }
    return {"format_version": "1.10.0", "particle_effect": {
        "description": {"identifier": identifier, "basic_render_parameters": {"material": material, "texture": texture}},
        "components": components}}


def screen_particle_files(namespace: str) -> dict:
    """スクリーンの演出の粒 (screen_links.js が <接頭辞>:ambient_glow と <接頭辞>:fx_<種類> を出す) の定義と絵。"""
    age = "variable.particle_age / variable.particle_lifetime"
    fade = f"math.sin(180 * {age})"  # 出るときも消えるときも、ゆっくり
    drift = ["math.random(-1, 1)", 1, "math.random(-1, 1)"]
    kinds = {
        # 画面の平均の色の、ぼんやりした光。色は variable.color.r / g / b で受け取る (MolangVariableMap.setColorRGB)
        "ambient_glow": (_round_texture(lambda d: (1 - d) ** 2), dict(
            material="particles_add", lifetime=1.6, size=[1.1, 1.1],
            color=["variable.color.r", "variable.color.g", "variable.color.b", f"0.35 * {fade}"])),
        "fx_sparkle": (_sparkle_texture(), dict(
            material="particles_add", lifetime="math.random(0.6, 1.2)", size=[f"0.18 * {fade}", f"0.18 * {fade}"],
            color=[1, 0.95, 0.7, fade], speed=0.3, direction=drift)),
        "fx_smoke": (_round_texture(lambda d: 0.8 * (1 - d)), dict(
            material="particles_blend", lifetime="math.random(1.5, 2.5)", size=[f"0.3 + 0.4 * {age}", f"0.3 + 0.4 * {age}"],
            color=[0.8, 0.8, 0.85, f"0.35 * (1 - {age})"], speed=0.25, direction=drift, acceleration=[0, 0.15, 0])),
        "fx_bubble": (_round_texture(lambda d: 0 if d >= 1 else 0.15 + max(0, 1 - abs(d - 0.8) * 6)), dict(
            material="particles_blend", lifetime="math.random(1.5, 3)", size=[0.12, 0.12],
            color=[0.75, 0.92, 1, 0.8], speed=0.35, direction=drift, acceleration=[0, 0.3, 0])),
    }
    files = {}
    for kind, (png, look) in kinds.items():
        texture = f"textures/particle/{namespace}_{kind}"
        files[f"RP/{texture}.png"] = png
        files[f"RP/particles/{namespace}_{kind}.json"] = json.dumps(
            _particle(f"{namespace}:{kind}", texture, **look), ensure_ascii=False, indent=2) + "\n"
    return files


def with_spatial_sounds(sound_definitions: dict) -> dict:
    """音の定義に、位置のある音 (<ID>.pos。同じファイル) を足したもの。スクリーンの「位置のある音」だけが使う。

    ui の音には位置が無いので、record で鳴らす。画面からの距離で音を小さくするのは main.js なので、main.js が音を置く
    距離 (screen_effects.js の SOUND_REACH) までは、ゲームでは小さくならないようにする。"""
    result = dict(sound_definitions)
    for key, definition in sound_definitions.items():
        if not key.endswith(".pos"):
            result[f"{key}.pos"] = {**definition, "category": "record", "min_distance": 16.0, "max_distance": 64.0}
    return result


def projector_block_recipe(block_id: str) -> dict:
    """プロジェクターの作業台のレシピ (鉄インゴット 7・ガラス 1・レッドストーン 1)。スクリーンブロックと並びを変える。"""
    return {
        "format_version": RECIPE_FORMAT,
        "minecraft:recipe_shaped": {
            "description": {"identifier": block_id},
            "tags": ["crafting_table"],
            "pattern": ["III", "GRI", "III"],
            "key": {
                "I": {"item": "minecraft:iron_ingot"},
                "G": {"item": "minecraft:glass"},
                "R": {"item": "minecraft:redstone"},
            },
            "unlock": [{"item": "minecraft:iron_ingot"}],
            "result": {"item": block_id, "count": 1},
        },
    }


def screen_block_recipe(block_id: str) -> dict:
    """スクリーンブロックの作業台のレシピ。バニラの素材だけで、サバイバルの序盤から中盤に作れるもの
    (鉄インゴット 4・板ガラス 4・レッドストーン 1)。レシピ本には鉄インゴットを手に入れると出る。
    形式は Microsoft の minecraft:recipe_shaped (Troubleshooting Add-Ons の例と同じ形)。"""
    return {
        "format_version": RECIPE_FORMAT,
        "minecraft:recipe_shaped": {
            "description": {"identifier": block_id},
            "tags": ["crafting_table"],
            "pattern": ["IPI", "PRP", "IPI"],
            "key": {
                "I": {"item": "minecraft:iron_ingot"},
                "P": {"item": "minecraft:glass_pane"},
                "R": {"item": "minecraft:redstone"},
            },
            "unlock": [{"item": "minecraft:iron_ingot"}],
            "result": {"item": block_id, "count": 1},
        },
    }


def monitor_block_recipe(block_id: str) -> dict:
    """モニターの作業台のレシピ (鉄インゴット 5・板ガラス 1・レッドストーン 1)。"""
    return {
        "format_version": RECIPE_FORMAT,
        "minecraft:recipe_shaped": {
            "description": {"identifier": block_id},
            "tags": ["crafting_table"],
            "pattern": ["IPI", "IRI", " I "],
            "key": {
                "I": {"item": "minecraft:iron_ingot"},
                "P": {"item": "minecraft:glass_pane"},
                "R": {"item": "minecraft:redstone"},
            },
            "unlock": [{"item": "minecraft:iron_ingot"}],
            "result": {"item": block_id, "count": 1},
        },
    }


# minecraft:cardinal_direction (置いた人が見ていた方向) → 形の手前 (-z = 北) をその方向へ向ける回し方。
# Microsoft の multi_block・placement_direction の例と同じ
FACING_TURNS = {"north": 0, "west": 90, "south": 180, "east": 270}


def _screen_like_block(block_id: str, namespace: str, name: str, texture: str) -> dict:
    """スクリーンブロック・プロジェクター・モニターの定義 (同じカスタムコンポーネントと向き。形と絵は block_models.py)。"""
    model = KINDS[name]
    turned = 180 if model.front == "viewer" else 0

    def box(part: tuple) -> dict:
        return {"origin": list(part[0]), "size": list(part[1])}

    return {
        "format_version": SCREEN_BLOCK_FORMAT,
        "minecraft:block": {
            "description": {
                "identifier": block_id,
                "menu_category": {"category": "items"},
                # minecraft:cardinal_direction = 置いた人が見ていた方向。スクリーンブロックは画面がその方向に
                # (置いた人の方を向いて) 立つ。プロジェクターはその方向の先の壁を探し、壁の手前に同じ向きで画面を立てる
                "traits": {"minecraft:placement_direction": {"enabled_states": ["minecraft:cardinal_direction"]}},
            },
            "components": {
                # main.js の SCREEN_COMPONENT_ID。使う・置く・壊すと main.js が呼ばれる
                f"{namespace}:screen_controller": {},
                # 0 = 信号が消えたときも onRedstoneUpdate を呼ぶ (消えたら止める連動に要る)
                "minecraft:redstone_consumer": {"min_power": 0, "propagates_power": False},
                "minecraft:destructible_by_mining": {"seconds_to_destroy": 0.5},
                "minecraft:destructible_by_explosion": {"explosion_resistance": 6},
                "minecraft:map_color": model.map_color,
                "minecraft:light_emission": model.light,
                # 立方体ではないので、まわりの光をさえぎらない
                "minecraft:light_dampening": 0,
                "minecraft:collision_box": box(model.collision),
                "minecraft:selection_box": box(model.selection),
                # material_instances だけでは Minecraft が「Block needs both a geometry and material instances component」で
                # 定義ごと読まない (ブロックが無くなる。PC の実機で確認)
                "minecraft:geometry": f"geometry.{namespace}.{name}",
                # 1 つのブロックの中の render_method は 1 種類だけ。光る所 (glow) は、影と向きの暗さを付けない
                "minecraft:material_instances": {
                    "*": {"texture": texture, "render_method": model.render_method, "face_dimming": True, "ambient_occlusion": 1.0},
                    "glow": {"texture": texture, "render_method": model.render_method, "face_dimming": False, "ambient_occlusion": 0.0},
                },
            },
            "permutations": [
                {"condition": f"q.block_state('minecraft:cardinal_direction') == '{facing}'",
                 "components": {"minecraft:transformation": {"rotation": [0, (angle + turned) % 360, 0]}}}
                for facing, angle in FACING_TURNS.items()],
        },
    }


# ブロックの種類 → (レシピ, 名前の翻訳のキー)。どれをパックに入れるかは呼び出し側が決める
SCREEN_BLOCK_KINDS = {
    "video_screen": (screen_block_recipe, "addon.screen.block_name"),
    "projector": (projector_block_recipe, "addon.screen.projector_name"),
    "monitor": (monitor_block_recipe, "addon.screen.monitor_name"),
}
# ブロックモードのパックに入るもの。画像モードは IMAGE_BLOCK_KINDS (プロジェクターは画像モードにはまだ無い。
# モニターの画面は幅 1.8 ブロックで、ブロックでは絵にならない)
BLOCK_MODE_KINDS = ("video_screen", "projector")
IMAGE_BLOCK_KINDS = ("video_screen", "monitor")


def screen_block_files(namespace: str, pack_name: str, kinds: tuple = BLOCK_MODE_KINDS) -> dict:
    """映像ブロック (<接頭辞>:video_screen・projector・monitor) の定義・形・テクスチャ・レシピ。
    識別子とテクスチャの名前は接頭辞ごとに別にする (同じワールドに 2 つのアドオンを入れても、名前がぶつからない)。
    プロジェクターは置いた向きの先の壁に画面を立てる (main.js の projectorLayoutFor、SCREEN_SYSTEM.md の Phase 4)。
    スクリーンの演出の粒も、ここで一緒に入れる。"""
    files, texture_data = screen_particle_files(namespace), {}
    for name in kinds:
        recipe, _key = SCREEN_BLOCK_KINDS[name]
        block_id, texture = f"{namespace}:{name}", f"{namespace}_{name}"
        documents = {
            f"BP/blocks/{name}.json": _screen_like_block(block_id, namespace, name, texture),
            f"BP/recipes/{name}.json": recipe(block_id),
            f"RP/models/blocks/{texture}.geo.json": geometry(name, f"geometry.{namespace}.{name}"),
        }
        files.update({path: json.dumps(document, ensure_ascii=False, indent=2) + "\n" for path, document in documents.items()})
        files[f"RP/textures/blocks/{texture}.png"] = _png_rgba(block_texture(name)[2])
        texture_data[texture] = {"textures": f"textures/blocks/{texture}"}
    terrain = {"resource_pack_name": pack_name, "texture_name": "atlas.terrain", "texture_data": texture_data}
    files["RP/textures/terrain_texture.json"] = json.dumps(terrain, ensure_ascii=False, indent=2) + "\n"
    return files


def screen_block_lang_line(namespace: str, language: str, kinds: tuple = BLOCK_MODE_KINDS) -> str:
    """ブロックの名前の翻訳の行 (tile.<識別子>.name=...)。kinds はパックに入れるブロック。"""
    texts = LOCALES.get(language) or LOCALES[FALLBACK_LANGUAGE]
    names = {name: SCREEN_BLOCK_KINDS[name][1] for name in kinds}
    return "".join(f"tile.{namespace}:{name}.name={texts.get(key) or LOCALES[FALLBACK_LANGUAGE][key]}\n" for name, key in names.items())


def _language_of_lang_file(relative_path: str, addon_language) -> str:
    """texts/<コード>.lang がどの言語の文か (言語を固定したときは、その言語)。"""
    if addon_language is not None:
        return addon_language if addon_language in LOCALES else FALLBACK_LANGUAGE
    code = relative_path[len("texts/"):-len(".lang")]
    return next((language for language, codes in MINECRAFT_LOCALES.items() if code in codes), FALLBACK_LANGUAGE)


def credited_lang(text: str) -> str:
    """翻訳の .lang の、ワールドに入ったときの案内 (bvp.welcome) の製品名の後に作者を足す。ほかの行は変えない。"""
    line = re.search(r"^bvp\.welcome=.*$", text, re.M)
    if line is None or DEFAULT_PACK_NAME not in line.group():
        raise ValueError(f"作者を足せません: bvp.welcome に {DEFAULT_PACK_NAME!r} がありません / no product name in bvp.welcome")
    welcome = line.group().replace(DEFAULT_PACK_NAME, f"{DEFAULT_PACK_NAME} ({CREDIT})", 1)
    return text[:line.start()] + welcome + text[line.end():]


def build_addon(output, videos: list[dict], pack_name: str, namespace: str, addon_language: str | None = None,
                manifest_text: str | None = None, main_text: str | None = None, codec_text: str | None = None,
                lang_transform=None, credited: bool = False) -> list[dict]:
    """.mcaddon を output (パスか書き込みできるファイル) に書き、動画の一覧 (videos.js の VIDEO_LIST) を返す。

    videos の各要素:
        id          動画 ID
        title       表示名
        frames_js   convert.py の出力 (frames_*.js の文字列)
        thumbnail   サムネイルの PNG (bytes)。最初の動画のものをパックのアイコンにする。無ければ None
        sounds      [(チャンクの番号, 拡張子 ("ogg" / "wav"), bytes), ...] (AUDIO_CHUNK_SECONDS ごと)。無ければ []
        width / height  変換時の大きさ (frames_js に無いとき用)
        hidden      True なら、ゲーム内の動画の一覧とリモコンの「次の動画」に出さない (だまし絵の背景の映像)
        audio_from  ほかの動画の ID。その動画の音声を鳴らす (同じ動画の立体版と平面版をセットで入れるとき、音声を
                    2 回入れない)。この動画の sounds は使わない
        subtitles_from  ほかの動画の ID。その動画の字幕を出す (立体版と平面版のセットの平面版。だまし絵では
                    audio_from が背景の映像になるので、字幕の元ははっきり書く)

    lang_transform: 翻訳の .lang の文字列を書き換える関数 (ブラウザ版の旧版向けの出力。legacy_target.lang_text)
    credited: このプロジェクトが配布するサンプルとショーケースのとき True。説明と、入ったときの案内に作者 (by ntk758) を出す。
              利用者が作るアドオンでは使わない (動画の作者に見えるため)
    """
    manifest_text = manifest_text if manifest_text is not None else MANIFEST.read_text(encoding="utf-8")
    main_text = main_text if main_text is not None else MAIN_SCRIPT.read_text(encoding="utf-8")
    codec_text = codec_text if codec_text is not None else CODEC_SCRIPT.read_text(encoding="utf-8")
    # スクリーンブロックを入れるか (main.js に印があるか。旧版向けの出力は印ごと消してある)
    with_screen_block = SCREEN_BLOCK_MARKER in main_text
    files: dict[str, bytes] = {}

    def put(path: str, content) -> None:
        files[path] = content.encode("utf-8") if isinstance(content, str) else bytes(content)

    ids = [video["id"] for video in videos]
    check_names(ids, namespace)
    check_pack_name(pack_name)
    if NAMESPACE_LINE not in main_text:
        # 差し替えられないと、接頭辞が badapple のままのアドオンを黙って作ってしまう
        raise ValueError(f"main.js に接頭辞の行がありません / main.js has no line: {NAMESPACE_LINE}")
    duplicates = sorted({video_id for video_id in ids if ids.count(video_id) > 1})
    if duplicates:
        # 同じ ID が 2 つあると videos.js の import がぶつかり、アドオン全体が読み込めなくなる
        raise ValueError(f"動画 ID が重複しています / duplicate video IDs: {', '.join(duplicates)}")
    entries = []
    subtitled_ids = []
    sound_definitions = {}
    icon = None
    for video in videos:
        video_id = video["id"]
        dims = frame_data_dims(video["frames_js"])
        # だまし絵の背景の映像の ID は、同じアドオンの動画でなければならない (無い ID をそのまま入れていた。#193)。
        # 変換の出力では stage_background は chunks の後の最後のキーなので、先頭だけでなく全体を探す
        background = STAGE_BACKGROUND.search(video["frames_js"])
        if background and background.group(1) not in ids:
            raise ValueError(f"だまし絵の背景の映像の動画がありません / the stage background video is not in the pack: "
                             f"{video_id} -> {background.group(1)}")
        entry = {"id": video_id, "title": clean_title(video.get("title", video_id)), "frame_count": dims.get("frame_count", 0),
                 "width": dims.get("width", video.get("width", 0)), "height": dims.get("height", video.get("height", 0))}
        if "depth" in dims:
            entry["depth"] = dims["depth"]
        # 音声の区切りの数。0 ならゲーム内で再生するときに「音声が入っていない」と知らせる
        entry["audio_chunks"] = len(video.get("sounds") or [])
        audio_from = video.get("audio_from")
        if audio_from:
            source = next((v for v in videos if v["id"] == audio_from), None)
            if source is None:
                raise ValueError(f"audio_from の動画がありません: {video_id} -> {audio_from}")
            entry["audio_from"] = audio_from
            entry["audio_chunks"] = len(source.get("sounds") or [])
        if video.get("hidden"):
            # だまし絵の背景の映像など、人物の動画と一緒に再生するので一覧に出さない
            entry["hidden"] = True
        subtitles_from = video.get("subtitles_from")
        if subtitles_from:
            if not any(v["id"] == subtitles_from for v in videos):
                raise ValueError(f"subtitles_from の動画がありません: {video_id} -> {subtitles_from}")
            entry["subtitles_from"] = subtitles_from
        # 字幕 (subtitles.load_subtitles の並び)。ある動画だけ subs_<ID>.js を入れる
        cues = video.get("subtitles") or []
        if cues:
            entry["subtitles"] = True
            subtitled_ids.append(video_id)
            put(f"BP/scripts/subs_{video_id}.js", subtitles_js(cues))
        entries.append(entry)
        put(f"BP/scripts/frames_{video_id}.js", video["frames_js"])
        if icon is None and video.get("thumbnail"):
            icon = video["thumbnail"]
        for index, ext, data in sorted([] if audio_from else (video.get("sounds") or []), key=lambda item: item[0]):
            put(f"RP/sounds/music/{video_id}/chunk_{index}.{ext}", data)
            # パスは拡張子なしで書く (.ogg / .wav のどちらでもゲームが探す)
            sound_definitions[f"{namespace}.{video_id}.chunk_{index}"] = {
                "category": "ui",
                # load_on_low_memory: メモリの少ない端末 (スマートフォンなど) でも読み込ませる
                "sounds": [{"name": f"sounds/music/{video_id}/chunk_{index}", "stream": True, "load_on_low_memory": True}],
            }

    if with_screen_block:
        sound_definitions = with_spatial_sounds(sound_definitions)
    if sound_definitions:
        put("RP/sounds/sound_definitions.json", json.dumps(
            {"format_version": "1.14.0", "sound_definitions": sound_definitions}, ensure_ascii=False, indent=2))
    # ゲーム内表示の翻訳 (既定は各プレイヤーのゲーム言語。固定なら GUI の言語だけ)
    for relative_path, content in addon_lang_files(addon_language).items():
        text = content
        if lang_transform is not None and relative_path.endswith(".lang"):
            text = lang_transform(text)
        if credited and relative_path.endswith(".lang"):
            text = credited_lang(text)
        if with_screen_block and relative_path.endswith(".lang"):
            text += screen_block_lang_line(namespace, _language_of_lang_file(relative_path, addon_language))
        put(f"RP/{relative_path}", text)
    put("BP/scripts/videos.js", videos_js(entries, subtitled_ids))

    bp_uuid = stable_pack_uuid(namespace, pack_name, "bp")
    rp_uuid = stable_pack_uuid(namespace, pack_name, "rp")
    version = build_manifest_version()
    description = credited_description(manifest_description(namespace)) if credited else manifest_description(namespace)
    bp_manifest = json.loads(manifest_text)
    bp_manifest["header"].update({"name": f"{pack_name} v{version_text()}", "description": description,
                                  "uuid": bp_uuid, "version": version})
    bp_manifest["modules"][0].update({"uuid": stable_pack_uuid(namespace, pack_name, "bp-script"), "version": version})
    if with_screen_block:
        # ブロックの定義 (BP/blocks) を読ませる data モジュール。前からある UUID (パック・スクリプト) は変えない
        bp_manifest["modules"].append({"description": "Screen block", "type": "data",
                                       "uuid": stable_pack_uuid(namespace, pack_name, "bp-data"), "version": version})
    bp_manifest.setdefault("dependencies", []).append({"uuid": rp_uuid, "version": version})
    bp_manifest["metadata"] = manifest_metadata(credited)
    put("BP/manifest.json", json.dumps(bp_manifest, ensure_ascii=False, indent=2) + "\n")
    rp_manifest = {
        "format_version": 2,
        "header": {"name": f"{pack_name} Res v{version_text()}", "description": description, "uuid": rp_uuid,
                   "version": version, "min_engine_version": bp_manifest["header"]["min_engine_version"]},
        "modules": [{"description": "Resources", "type": "resources",
                     "uuid": stable_pack_uuid(namespace, pack_name, "rp-resources"), "version": version}],
        "dependencies": [{"uuid": bp_uuid, "version": version}],
        "metadata": manifest_metadata(credited),
    }
    put("RP/manifest.json", json.dumps(rp_manifest, ensure_ascii=False, indent=2) + "\n")
    # 再生速度は各動画データの fps から決まるので、main.js は接頭辞だけ差し替える
    put("BP/scripts/main.js", main_text.replace(NAMESPACE_LINE, f'const EVENT_NAMESPACE = "{namespace}";'))
    put("BP/scripts/codec.js", codec_text)
    # 旧版向けの出力でも、main.js が import するものは入れる (スクリーンブロックを使わなくても読み込みに要る)
    for name in SHARED_SCRIPTS + (SCREEN_BLOCK_SCRIPTS if with_screen_block else ()):
        put(f"BP/scripts/{name}", (APP_DIR / name).read_text(encoding="utf-8"))
    if with_screen_block:
        for path, content in screen_block_files(namespace, pack_name).items():
            put(path, content)
    if icon is not None:
        put("RP/pack_icon.png", icon)
        put("BP/pack_icon.png", icon)
    put("BP/CHANGELOG.md", changelog_markdown(pack_name))
    put("RP/CHANGELOG.md", changelog_markdown(pack_name))
    for path, content in license_files().items():
        put(path, content)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.writestr(path, files[path])
    if isinstance(output, (str, Path)):
        # 書き終えてから置き換える (作り直しの途中で失敗しても、前の .mcaddon を壊さない)
        write_file_atomic(output, buffer.getvalue())
    else:
        output.write(buffer.getvalue())
    return entries


def build_addon_bytes(videos: list[dict], pack_name: str, namespace: str, **kwargs) -> bytes:
    """build_addon の結果を bytes で返す (ブラウザ版でダウンロードさせる用)。"""
    buffer = io.BytesIO()
    build_addon(buffer, videos, pack_name, namespace, **kwargs)
    return buffer.getvalue()
