"""画像モードのパックのスクリーンブロック (<接頭辞>_img:video_screen) のファイル (設計:
docs/superpowers/specs/2026-12-05-screen-image-mode-block-design.md)。"""
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import convert_image_mode  # noqa: E402
import pack_builder  # noqa: E402
from test_image_mode_convert import make_video  # noqa: E402
from test_screen_system import check_block_shape  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")
SCRIPTS = {"image_clock.js": ROOT / "image_mode" / "image_clock.js", "image_screens.js": ROOT / "image_mode" / "image_screens.js",
           "screen_system.js": ROOT / "screen_system.js", "screen_ui.js": ROOT / "screen_ui.js",
           "playback_tuning.js": ROOT / "playback_tuning.js", "screen_events.js": ROOT / "screen_events.js",
           "screen_effects.js": ROOT / "screen_effects.js", "screen_links.js": ROOT / "screen_links.js"}


@pytest.fixture(scope="module")
def addon(tmp_path_factory):
    work = tmp_path_factory.mktemp("img")
    video = make_video(work / "clip.mp4", duration=1)
    output = work / "out.mcaddon"
    assert convert_image_mode.main([str(video), "--output", str(output), "--fps", "10", "--width", "64", "--height", "36",
                                    "--namespace", "demo_img"]) == 0
    return zipfile.ZipFile(output)


def test_the_screen_scripts_are_in_the_pack(addon):
    for name, source in SCRIPTS.items():
        assert addon.read(f"BP/scripts/{name}") == source.read_text(encoding="utf-8").encode("utf-8"), name


def test_the_pack_has_a_screen_block_and_a_monitor_but_no_projector(addon):
    names = set(addon.namelist())
    block = json.loads(addon.read("BP/blocks/video_screen.json"))["minecraft:block"]
    assert block["description"]["identifier"] == "demo_img:video_screen"
    assert "demo_img:screen_controller" in block["components"]
    assert "BP/blocks/projector.json" not in names and "BP/recipes/projector.json" not in names
    assert json.loads(addon.read("BP/recipes/video_screen.json"))["minecraft:recipe_shaped"]["result"]["item"] == "demo_img:video_screen"
    terrain = json.loads(addon.read("RP/textures/terrain_texture.json"))
    assert set(terrain["texture_data"]) == {"demo_img_video_screen", "demo_img_monitor"}
    check_block_shape(addon, block, terrain)
    monitor = json.loads(addon.read("BP/blocks/monitor.json"))["minecraft:block"]
    assert monitor["description"]["identifier"] == "demo_img:monitor" and "demo_img:screen_controller" in monitor["components"]
    check_block_shape(addon, monitor, terrain)
    recipe = json.loads(addon.read("BP/recipes/monitor.json"))["minecraft:recipe_shaped"]
    assert recipe["result"]["item"] == "demo_img:monitor" and recipe["pattern"] == ["IPI", "IRI", " I "]
    assert {key: item["item"] for key, item in recipe["key"].items()} == {
        "I": "minecraft:iron_ingot", "P": "minecraft:glass_pane", "R": "minecraft:redstone"}


def test_the_block_mode_pack_has_no_monitor():
    # 画面の幅が 1.8 ブロックなので、ブロックでは絵にならない
    assert not any("monitor" in path for path in pack_builder.screen_block_files("demo", "Demo"))


def test_the_block_mode_identifiers_do_not_collide(addon):
    block_mode = pack_builder.screen_block_files("demo", "Demo")
    image_block = json.loads(addon.read("BP/blocks/video_screen.json"))["minecraft:block"]["description"]["identifier"]
    ids = {json.loads(block_mode[f"BP/blocks/{n}.json"])["minecraft:block"]["description"]["identifier"] for n in ("video_screen", "projector")}
    assert image_block not in ids


def test_the_lang_has_the_block_name_and_the_screen_texts(addon):
    ja = addon.read("RP/texts/ja_JP.lang").decode("utf-8").splitlines()
    assert "tile.demo_img:video_screen.name=ビデオスクリーン" in ja
    assert "tile.demo_img:monitor.name=モニター" in ja
    assert not any(line.startswith("tile.demo_img:projector") for line in ja)
    assert any(line.startswith("bvp.screen.title=") for line in ja)
    assert any(line.startswith("bvpimg.") for line in ja)
    assert len(ja) == len(set(line.split("=", 1)[0] for line in ja))


def test_refreshing_an_old_pack_adds_the_screen_block(addon):
    old = {name: addon.read(name) for name in addon.namelist()
           if not name.startswith(("BP/blocks/", "BP/recipes/", "RP/models/blocks/", "RP/textures/blocks/", "RP/textures/terrain",
                                   "RP/textures/particle/", "RP/particles/"))
           and Path(name).name not in SCRIPTS}
    sounds = json.loads(old["RP/sounds/sound_definitions.json"])
    before = {key: value for key, value in sounds["sound_definitions"].items() if not key.endswith(".pos")}
    old["RP/sounds/sound_definitions.json"] = json.dumps({**sounds, "sound_definitions": before}).encode("utf-8")
    # v6.47 までのスクリーンブロックの絵 (立方体の横と上)。もう使わないので残さない
    cube = [f"RP/textures/blocks/demo_img_video_screen_{side}.png" for side in ("side", "top")]
    old.update({path: b"old" for path in cube})
    new = convert_image_mode.refresh_image_files(old)
    assert not set(cube) & set(new)
    # 演出の粒と、位置のある音 (前からの音はそのまま)
    assert {n for n in addon.namelist() if n.startswith("RP/particles/")} <= set(new)
    after = json.loads(new["RP/sounds/sound_definitions.json"])["sound_definitions"]
    assert set(after) == set(before) | {f"{key}.pos" for key in before} and all(after[key] == before[key] for key in before)
    for name in SCRIPTS:
        assert f"BP/scripts/{name}" in new
    assert "BP/blocks/video_screen.json" in new and "RP/textures/terrain_texture.json" in new
    assert {"BP/blocks/monitor.json", "RP/models/blocks/demo_img_monitor.geo.json", "RP/textures/blocks/demo_img_monitor.png"} <= set(new)


def test_the_browser_version_ships_every_extra_script():
    """ブラウザ版 (Pyodide) でも画像モードのパックを作れるよう、パックに入れるスクリプトを全部写す。"""
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_web  # noqa: E402

    for source in convert_image_mode.IMAGE_EXTRA_SCRIPTS.values():
        relative = str(source.relative_to(ROOT)).replace("\\", "/")
        assert relative in build_web.APP_FILES, relative


def test_the_screen_entity_has_a_size_that_the_client_reads(addon):
    """大きさのプロパティ (BP) と、それを読む scale (RP)。モニター (縮める) と会場・大きさの設定 (広げる) が使う。"""
    [path] = [n for n in addon.namelist() if n.startswith("BP/entities/screen_")]
    properties = json.loads(addon.read(path))["minecraft:entity"]["description"]["properties"]
    size = properties["demo_img:scale"]
    assert size == {"type": "float", "range": [0.001, 16.0], "default": 1.0, "client_sync": True}
    [path] = [n for n in addon.namelist() if n.startswith("RP/entity/")]
    scripts = json.loads(addon.read(path))["minecraft:client_entity"]["description"]["scripts"]
    assert scripts["scale"] == "q.property('demo_img:scale')"


def test_refreshing_an_old_pack_adds_the_size(addon):
    old = {name: addon.read(name) for name in addon.namelist()}
    entities = [n for n in old if n.startswith(("BP/entities/screen_", "RP/entity/", "RP/models/entity/"))]
    assert len(entities) == 3
    for path in entities:
        document = json.loads(old[path])
        if path.startswith("BP/"):
            del document["minecraft:entity"]["description"]["properties"]["demo_img:scale"]
        elif path.startswith("RP/models/"):
            # カリングの範囲も、4 倍の絵を覆う大きさにする
            document["minecraft:geometry"][0]["description"].update(
                visible_bounds_width=21, visible_bounds_height=21, visible_bounds_offset=[0, 4.5, 0])
        else:
            del document["minecraft:client_entity"]["description"]["scripts"]["scale"]
        old[path] = json.dumps(document).encode("utf-8")
    new = convert_image_mode.refresh_image_files(old)
    for path in entities:
        assert json.loads(new[path]) == json.loads(addon.read(path)), path
    # 大きさのある版をもう一度直しても、変わらない
    again = convert_image_mode.refresh_image_files(new)
    assert all(again[path] == new[path] for path in entities)


def test_figures_and_glass_cases_have_no_size():
    # スクリーンブロックで選べないもの (角度で絵が変わる立体・ガラスケース) には足さない
    video = {"id": "turn", "frame_count": 8, "views": 4}
    description = convert_image_mode.entity_json(video, "a", "demo_img")["minecraft:entity"]["description"]
    assert "demo_img:scale" not in description["properties"]
    glass = convert_image_mode.entity_json({"id": "dance", "frame_count": 8, "glass": {"case": True}}, "a", "demo_img")
    assert "demo_img:scale" not in glass["minecraft:entity"]["description"]["properties"]
