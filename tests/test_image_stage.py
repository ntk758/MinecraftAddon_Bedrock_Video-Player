"""画像モードの会場 (/<接頭辞>_img:stage と、会場つきワールドに最初に入ったとき)。test_image_main.py のモックで動かす。

建てる処理 (stage_runner.js) と形 (stage_builder.js) はブロックモードと同じもの。形の計算は tests/js/stage_builder_test.mjs、
ブロックモードの会場は tests/test_stage_block.py で確かめる。実機の結果は docs/TESTING.md の 12 章。
"""
import shutil
from pathlib import Path

import pytest

import convert_image_mode
from gui_i18n import LOCALES
from test_image_main import EXTRA_SCRIPTS, VIDEOS, run

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

ROOT = Path(__file__).resolve().parent.parent
SCREEN = "bvpimg:video_screen"
# 建て終わって客席に移るまで
BUILT = {"until": "bvp.stage.done"}


def find(out, label, key):
    return next(s[key] for s in out["snaps"] if s["label"] == label and key in s)


def world_of(out, label="end"):
    return {tuple(map(int, at.split(","))): block for at, block, _facing in find(out, label, "blocks")}


def played(out, label="end"):
    return [e for e in find(out, label, "entities") if "bvpimg:screen" in e["tags"]]


def stage(*words):
    return {"cmd": "stage", "arg": " ".join(words)}


END = [{"entities": "end"}, {"blocks": "end"}, {"screens": "end"}]


@pytest.mark.parametrize("kind", ["cinema", "live"])
def test_the_command_builds_a_venue_with_a_64_block_wide_picture(tmp_path, kind):
    out = run(tmp_path, [stage(kind), BUILT, {"settle": 3}, *END])
    blocks = world_of(out)
    [place] = [at for at, block in blocks.items() if block == SCREEN]
    [screen] = played(out)
    # 16×9 の動画が 4 倍 (64×36) で、置いた人の方 (南) を向いて再生される
    assert screen["props"]["bvpimg:scale"] == 4 and screen["props"]["bvpimg:state"] == 1 and screen["yaw"] == 0
    assert screen["location"] == {"x": place[0] + 0.5, "y": place[1] + 1, "z": place[2] + 0.5}
    [record] = find(out, "end", "values").values()
    assert (record["media"], record["scale"], record["state"], record["ambient"], record["renderer"]) == ("demo", 4, "playing", True, "image")
    # 絵のかかるマス (横は真ん中から左右に 32.5 ブロック) と、その 1 つ手前に、会場のブロックが無い
    for x in range(place[0] - 32, place[0] + 33):
        for y in range(place[1] + 1, place[1] + 37):
            assert blocks.get((x, y, place[2])) is None, (x, y)
            assert blocks.get((x, y, place[2] + 1), "minecraft:light_block").startswith("minecraft:light_block")
    # 要る広さは、説明の文書に書いた大きさと同じ (#268)
    width, height, depth = (max(axis) - min(axis) + 1 for axis in zip(*blocks))
    assert f"{width} × {depth} × {height}" in (ROOT / "docs" / "WORLD_EXPORT.md").read_text(encoding="utf-8")
    # 地面より下は使わない。プレイヤー (0, 64, 0) の見ている北に建つ
    assert place[2] < 0 and min(y for _x, y, _z in blocks) == 64
    [move] = out["log"]["teleports"]
    assert move["location"]["z"] > place[2] and move["facing"]["z"] == pytest.approx(place[2] + 0.5)
    assert out["log"]["playerMessages"][-1] == "bvp.stage.done"
    # 建て終わったら、常時読み込みは会場の分を外す
    assert find(out, "end", "areas") == []


@pytest.mark.parametrize("size, scale", [((32, 18), 2), ((21.3, 12), 3), ((40, 22.5), 1), ((128, 72), 1), ((16, 28.4), 2)])
def test_the_picture_is_as_large_as_fits_in_64_blocks(tmp_path, size, scale):
    videos = [{**VIDEOS[0], "screen_blocks": list(size)}]
    out = run(tmp_path, [stage("live"), BUILT, {"settle": 3}, {"entities": "end"}], videos=videos)
    [screen] = played(out)
    assert screen["props"]["bvpimg:scale"] == scale


def test_a_video_can_be_named(tmp_path):
    out = run(tmp_path, [stage("cinema", "second"), BUILT, {"settle": 3}, {"entities": "end"}])
    assert [e["type"] for e in played(out)] == ["bvpimg:screen_second_a"]


def test_a_building_in_the_way_is_left_alone(tmp_path):
    out = run(tmp_path, [{"setBlock": [0, 66, -20, "minecraft:stone"]}, stage("cinema"), {"until": "bvp.stage.blocked"}, {"settle": 3}, *END])
    assert world_of(out) == {(0, 66, -20): "minecraft:stone"} and played(out) == [] and out["log"]["teleports"] == []
    assert out["log"]["playerMessages"][-1] == "bvp.stage.blocked" and find(out, "end", "areas") == []


def test_wrong_words_and_videos_build_nothing(tmp_path):
    figure = {**VIDEOS[1], "id": "dance", "title": "dance", "glass": {"case": True}}
    steps = [stage("castle"), {"settle": 2}, stage("live", "nothing"), {"settle": 2}, stage("live", "dance"), {"settle": 5}, *END]
    out = run(tmp_path, steps, videos=[VIDEOS[0], figure])
    assert world_of(out) == {} and played(out) == []
    assert out["log"]["playerMessages"] == ["bvp.stage.usage", "bvpimg.video_not_found", "bvp.screen.error.unsupported_video"]


def test_an_addon_with_only_figures_says_why_it_builds_nothing(tmp_path):
    figure = {**VIDEOS[1], "id": "dance", "title": "dance", "glass": {"case": True}}
    out = run(tmp_path, [stage("live"), {"settle": 5}, *END], videos=[figure])
    assert world_of(out) == {} and out["log"]["playerMessages"] == ["bvp.stage.no_flat_video"]


def test_too_tall_a_venue_is_refused(tmp_path):
    out = run(tmp_path, [{"y": 300}, stage("live"), {"settle": 5}, *END])
    assert world_of(out) == {} and out["log"]["playerMessages"] == ["bvp.stage.too_tall"]


def test_a_venue_does_not_go_over_a_screen_or_monitor(tmp_path):
    out = run(tmp_path, [{"placeBlock": [0, 64, -20, 0, "bvpimg:monitor"]}, {"settle": 2}, stage("live"), {"settle": 5}, *END])
    assert world_of(out) == {(0, 64, -20): "bvpimg:monitor"} and out["log"]["playerMessages"] == ["bvp.stage.overlaps"]


@pytest.mark.parametrize("kind", ["cinema", "live"])
def test_the_world_file_builds_it_once_on_the_first_visit(tmp_path, kind):
    steps = [{"join": True}, BUILT, {"settle": 3}, *END, {"reload": 0}, {"join": True}, {"settle": 120}, {"entities": "second"}, {"blocks": "second"}]
    out = run(tmp_path, steps, extra_videos_js=f'export const WORLD_STAGE = "{kind}";\n')
    assert [e["type"] for e in played(out)] == ["bvpimg:screen_demo_a"]
    assert out["log"]["playerMessages"].count("bvp.stage.done") == 1 and len(out["log"]["teleports"]) == 1
    assert world_of(out, "second") == world_of(out) and len(played(out, "second")) == 1
    # 次からは会場の客席に出る
    assert out["log"]["defaultSpawn"] == {k: int(v // 1) for k, v in out["log"]["teleports"][0]["location"].items()}


def test_an_ordinary_addon_builds_nothing_on_joining(tmp_path):
    out = run(tmp_path, [{"join": True}, {"settle": 120}, *END])
    assert world_of(out) == {} and out["log"]["playerMessages"] == []


def test_the_commands_and_texts_are_in_the_pack():
    out_of = convert_image_mode.lang_files("demo_img")
    for language in ("ja_JP", "en_US"):
        keys = {line.split("=", 1)[0] for line in out_of[f"texts/{language}.lang"].splitlines()}
        for name in ("usage", "building", "done", "busy", "blocked", "not_loaded", "too_tall", "overlaps", "failed", "no_flat_video",
                     "partial", "left_over"):
            assert f"bvp.stage.{name}" in keys, (language, name)
    assert all("addon.stage.no_flat_video" in texts for texts in LOCALES.values())
    # 画像モードのパックに入るスクリプトは、このモックが動かすものと同じ
    packed = {source.name for source in convert_image_mode.IMAGE_EXTRA_SCRIPTS.values()}
    assert packed == {source.name for source in EXTRA_SCRIPTS}


def test_the_command_is_registered_with_words(tmp_path):
    out = run(tmp_path, [{"defs": True}])
    assert find(out, "defs", "defs")["bvpimg:stage"] == ["String"] * 4


