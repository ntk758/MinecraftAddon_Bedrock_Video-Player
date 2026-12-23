"""スクリーンの演出と連動に要るパックの中身: レッドストーンの受け口・粒の定義と絵・位置のある音 (<ID>.pos)。

ゲームが実際に読むかは、実機でないと分からない (docs/TESTING.md)。ここでは、スクリプトが名指すものがパックにあることと形を確かめる。
"""
import io
import json
import re
import struct
import zipfile
from pathlib import Path

import pytest

import pack_builder
from pack_builder import screen_block_files, with_spatial_sounds

ROOT = Path(__file__).resolve().parent.parent
FRAMES = ('const FRAME_DATA = {"format": "v3", "width": 2, "height": 2, "fps": 10, "frame_count": 1, "level_blocks": [], '
          '"frames": []};\nexport { FRAME_DATA };\n')


@pytest.fixture(scope="module")
def addon():
    videos = [{"id": "clip", "title": "Clip", "frames_js": FRAMES, "sounds": [(0, "ogg", b"OggS"), (1, "ogg", b"OggS")]}]
    archive = zipfile.ZipFile(io.BytesIO(pack_builder.build_addon_bytes(videos, "Pack", "movie")))
    return {name: archive.read(name) for name in archive.namelist()}


def particle_names():
    """screen_links.js が出す粒の名前 (接頭辞の後ろ)。"""
    kinds = re.search(r"PARTICLE_KINDS = Object\.freeze\(\[(.*?)\]\)", (ROOT / "screen_effects.js").read_text(encoding="utf-8")).group(1)
    return {"ambient_glow"} | {f"fx_{kind}" for kind in re.findall(r'"(\w+)"', kinds) if kind != "none"}


@pytest.mark.parametrize("name", ["video_screen", "projector"])
def test_screen_blocks_receive_the_redstone_signal(addon, name):
    definition = json.loads(addon[f"BP/blocks/{name}.json"])
    # minecraft:redstone_consumer は、ブロックの format_version 1.26.0 から実験なしで使える
    version = tuple(int(n) for n in definition["format_version"].split("."))
    assert version >= (1, 26, 0)
    assert version <= tuple(json.loads(addon["BP/manifest.json"])["header"]["min_engine_version"])
    components = definition["minecraft:block"]["components"]
    assert components["minecraft:redstone_consumer"] == {"min_power": 0, "propagates_power": False}
    assert "onRedstoneUpdate(" in addon["BP/scripts/main.js"].decode("utf-8")


def test_every_particle_the_script_spawns_is_in_the_pack(addon):
    found = {}
    for path, data in addon.items():
        if path.startswith("RP/particles/"):
            effect = json.loads(data)
            assert effect["format_version"] == "1.10.0"
            description = effect["particle_effect"]["description"]
            found[description["identifier"]] = effect["particle_effect"]
    assert set(found) == {f"movie:{name}" for name in particle_names()}
    for identifier, effect in found.items():
        texture = effect["description"]["basic_render_parameters"]["texture"]
        png = addon[f"RP/{texture}.png"]
        size = struct.unpack(">II", png[16:24])
        assert png.startswith(b"\x89PNG") and size == (16, 16)
        # 接頭辞の違うアドオンを一緒に入れても、絵の名前がぶつからない
        assert "movie" in texture
        components = effect["components"]
        assert components["minecraft:emitter_lifetime_once"] and components["minecraft:emitter_rate_instant"]["num_particles"] == 1
        assert components["minecraft:particle_appearance_billboard"]["uv"]["texture_width"] == 16
    tint = found["movie:ambient_glow"]["components"]["minecraft:particle_appearance_tinting"]["color"]
    assert tint[:3] == ["variable.color.r", "variable.color.g", "variable.color.b"]


def test_each_sound_also_has_a_version_with_a_place(addon):
    sounds = json.loads(addon["RP/sounds/sound_definitions.json"])["sound_definitions"]
    assert set(sounds) == {"movie.clip.chunk_0", "movie.clip.chunk_0.pos", "movie.clip.chunk_1", "movie.clip.chunk_1.pos"}
    flat, spatial = sounds["movie.clip.chunk_0"], sounds["movie.clip.chunk_0.pos"]
    # 今までの音は変えない。位置のある方は同じファイルを、位置を持つ種類 (record) で鳴らす
    assert flat == {"category": "ui", "sounds": [{"name": "sounds/music/clip/chunk_0", "stream": True, "load_on_low_memory": True}]}
    assert spatial["category"] == "record" and spatial["sounds"] == flat["sounds"]
    # 距離で小さくするのは main.js。音を置く距離 (SOUND_REACH) まで、ゲームでは小さくしない
    reach = int(re.search(r"SOUND_REACH = (\d+);", (ROOT / "screen_effects.js").read_text(encoding="utf-8")).group(1))
    assert reach <= spatial["min_distance"] < spatial["max_distance"]


def test_sounds_with_a_place_are_not_added_twice():
    once = with_spatial_sounds({"a.chunk_0": {"category": "ui", "sounds": []}})
    assert with_spatial_sounds(once) == once and set(once) == {"a.chunk_0", "a.chunk_0.pos"}


def test_a_pack_without_screen_blocks_has_no_effects():
    """旧版向けの出力 (legacy_target.py) にはスクリーンブロックが無いので、粒も位置のある音も入れない。"""
    videos = [{"id": "clip", "title": "Clip", "frames_js": FRAMES, "sounds": [(0, "ogg", b"OggS")]}]
    main_text = (ROOT / "main.js").read_text(encoding="utf-8").replace(pack_builder.SCREEN_BLOCK_MARKER, "//")
    archive = zipfile.ZipFile(io.BytesIO(pack_builder.build_addon_bytes(videos, "Pack", "movie", main_text=main_text)))
    assert not [n for n in archive.namelist() if n.startswith(("RP/particles/", "RP/textures/particle/"))]
    assert set(json.loads(archive.read("RP/sounds/sound_definitions.json"))["sound_definitions"]) == {"movie.clip.chunk_0"}


def test_particle_files_are_made_the_same_every_time():
    assert screen_block_files("movie", "Pack") == screen_block_files("movie", "Pack")
