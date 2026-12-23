"""会場 (映画館・ライブの舞台) を建てて再生する (/<接頭辞>:stage と、ワールドのファイルに入れたとき)。モックの Minecraft、Node が要る。

建てる形の計算は tests/js/stage_builder_test.mjs で確かめる。実機の結果は docs/TESTING.md の 10 章。
"""
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PIL import Image  # noqa: E402

from test_codec_v4 import run_convert  # noqa: E402
from test_playback_control import drive, scene  # noqa: E402,F401 (scene はフィクスチャ)
from test_screen_block import assert_texts_are_translated, messages_with, world_of  # noqa: E402
from test_screen_commands import cmd  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

ROOT = Path(__file__).resolve().parent.parent
SCREEN = "badapple:video_screen"
DONE = {"runUntil": "bvp.stage.done", "max": 900}


def screens(out, label):
    saved = next(d for d in out["dps"].items() if d[0] == label)[1]
    return [json.loads(value) for key, value in saved.items() if key.startswith("badapple:screen.")]


def world_with(kind):
    def prepare(work):
        text = (work / "videos.js").read_text(encoding="utf-8")
        (work / "videos.js").write_text(text + f'export const WORLD_STAGE = "{kind}";\n', encoding="utf-8")
    return prepare


@pytest.mark.parametrize("kind", ["cinema", "live"])
def test_the_command_builds_a_venue_and_plays_the_video(scene, tmp_path, kind):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [cmd("stage", kind), DONE, {"run": 5}, {"dp": "end"}])
    assert out["errors"] == []
    blocks = world_of(out)
    [place] = [at for at, block in blocks.items() if block == SCREEN]
    [record] = screens(out, "end")
    assert record["media"] == "a" and record["state"] == "playing" and record["ambient"] is True
    # プレイヤー (0, 64, 100) が見ている北に、地面より下を使わずに建つ
    assert place[2] < 100 and min(y for _x, y, _z in blocks) == 64
    assert ("minecraft:shroomlight" if kind == "live" else "minecraft:mangrove_stairs") in blocks.values()
    # 客席に移る。画面の方を向く
    [move] = out["teleports"]
    assert move["location"]["z"] > place[2] and move["facing"]["z"] == pytest.approx(place[2] + 0.5)
    # 建て終わったら、常時読み込みは会場の分を外す
    assert not any("bvp_stage" in name for name in out["tickingAreas"])
    assert_texts_are_translated(out)


@pytest.mark.parametrize("kind", ["cinema", "live"])
def test_the_files_of_the_venues_are_in_every_build(kind):
    # アドオン (EXE も pack_builder を使う)・ブラウザ版のどちらにも入る
    import pack_builder
    for name in (f"venue_{kind}.js", "venue_shapes.js", "stage_builder.js"):
        assert name in pack_builder.ADDON_SCRIPTS
        assert f'"{name}"' in (ROOT / "scripts" / "build_web.py").read_text(encoding="utf-8")


def test_a_large_venue_is_not_built_one_box_per_tick(scene, tmp_path):
    # 会場は 1000〜5000 個の箱でできている。1 tick に 1 個ずつでは何分もかかる
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [cmd("stage", "live"), {"runUntil": "bvp.stage.done", "max": 200}, {"run": 5}])
    assert out["errors"] == []
    assert len(messages_with(out, "bvp.stage.done")) == 1


@pytest.mark.parametrize("kind", ["cinema", "live"])
def test_every_block_of_the_venue_exists_in_the_game(scene, tmp_path, kind):
    # モックはどんな名前でも置ける。実機では minecraft:note_block (Java 版の名前) で止まり、ライブの会場が建たなかった
    known = set((ROOT / "tests/data/bedrock_blocks.txt").read_text(encoding="utf-8").splitlines())
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [cmd("stage", kind), DONE, {"run": 5}])
    assert {b for b in world_of(out).values() if b.startswith("minecraft:")} - known == set()


def test_nothing_is_left_behind_when_a_block_is_unknown(scene, tmp_path):
    path, _ = scene
    steps = [{"unknownBlocks": ["minecraft:iron_bars", "minecraft:spruce_leaves"]}, cmd("stage", "live"), {"runUntil": "bvp.stage.failed", "max": 900},
             {"run": 5}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert world_of(out) == {}
    assert len(messages_with(out, "bvp.stage.failed")) == 1


def venue_of(blocks):
    """会場のブロック (画面のある面は、動画の絵が変わるので除く)。置いた順。"""
    [screen] = [at for at, block in blocks.items() if block == SCREEN]
    return {at: block for at, block in blocks.items() if at[2] != screen[2] and block != "minecraft:air"}


@pytest.mark.parametrize("kind", ["cinema", "live"])
def test_a_block_placed_while_the_venue_is_built_is_kept(scene, tmp_path, kind):
    # 空いているかを調べた後、置き終わるまでの間に置かれたブロックを上書きしていた (#258)
    path, _ = scene
    whole = world_of(drive(tmp_path / "whole", {"a": path}, [cmd("stage", kind), DONE, {"run": 5}]))
    at = list(venue_of(whole))[-1]
    steps = [cmd("stage", kind), {"untilBlocks": 1}, {"setBlock": {"x": at[0], "y": at[1], "z": at[2], "id": "minecraft:diamond_block"}},
             {"runUntil": "bvp.stage.done", "max": 900}, {"run": 5}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == [] and len(messages_with(out, "bvp.stage.done")) == 1
    # ほかの所は、いつもと同じ会場
    assert venue_of(world_of(out)) == {**venue_of(whole), at: "minecraft:diamond_block"}


@pytest.mark.parametrize("kind, other", [("cinema", "minecraft:red_concrete"), ("live", "minecraft:white_concrete")])
def test_a_block_of_the_same_kind_as_the_venue_is_kept_too(scene, tmp_path, kind, other):
    # 会場の部品と同じ種類のブロックは、会場のブロックと見分けずに上書きしていた (#265)
    path, _ = scene
    whole = world_of(drive(tmp_path / "whole", {"a": path}, [cmd("stage", kind), DONE, {"run": 5}]))
    at = list(venue_of(whole))[-1]
    assert other in whole.values() and whole[at] != other
    steps = [cmd("stage", kind), {"untilBlocks": 1}, {"setBlock": {"x": at[0], "y": at[1], "z": at[2], "id": other}},
             {"runUntil": "bvp.stage.done", "max": 900}, {"run": 5}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == [] and venue_of(world_of(out)) == {**venue_of(whole), at: other}


@pytest.mark.parametrize("same_as_the_part", [False, True])
def test_taking_the_venue_away_leaves_blocks_of_the_same_kind(scene, tmp_path, same_as_the_part):
    # 途中で止まったとき、会場が置かずによけた所のブロックは、部品と同じ種類でも残す (#265)
    path, _ = scene
    whole = world_of(drive(tmp_path / "whole", {"a": path}, [cmd("stage", "cinema"), DONE, {"run": 5}]))
    cells = list(venue_of(whole))
    at = next(cell for cell in cells[len(cells) * 9 // 10:] if whole[cell] != "minecraft:red_concrete")
    other = whole[at] if same_as_the_part else "minecraft:red_concrete"
    steps = [cmd("stage", "cinema"), {"untilBlocks": 1}, {"world": "early"}, {"setBlock": {"x": at[0], "y": at[1], "z": at[2], "id": other}},
             {"untilBlocks": len(cells) * 95 // 100}, {"failFills": 1}, {"runUntil": "bvp.stage.failed", "max": 900}, {"run": 5}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert at not in {tuple(place[:3]) for place in out["worlds"][0]["blocks"]}
    assert messages_with(out, "bvp.stage.left_over") == []
    assert {k: v for k, v in world_of(out).items() if v != "minecraft:air"} == {at: other}


@pytest.mark.parametrize("block", ["minecraft:diamond_block", "minecraft:red_concrete"])
def test_a_block_where_the_screen_goes_is_never_replaced(scene, tmp_path, block):
    path, _ = scene
    whole = world_of(drive(tmp_path / "whole", {"a": path}, [cmd("stage", "cinema"), DONE, {"run": 5}]))
    [at] = [k for k, v in whole.items() if v == SCREEN]
    steps = [cmd("stage", "cinema"), {"untilBlocks": 1}, {"setBlock": {"x": at[0], "y": at[1], "z": at[2], "id": block}},
             {"runUntil": "bvp.stage.blocked", "max": 900}, {"run": 5}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert {k: v for k, v in world_of(out).items() if v != "minecraft:air"} == {at: block}


def without_lights(work):
    """見えない光だけを抜いた会場にする。"""
    path = work / "stage_builder.js"
    text = path.read_text(encoding="utf-8")
    assert text.count("export function stagePlan(") == 1
    text = text.replace("export function stagePlan(", "function planWithLights(")
    path.write_text(text + """
export function stagePlan(kind, screen) {
  const plan = planWithLights(kind, screen);
  return { ...plan, parts: plan.parts.filter((part) => !part.block.startsWith("minecraft:light_block")) };
}
""", encoding="utf-8")


@pytest.mark.parametrize("kind", ["cinema", "live"])
@pytest.mark.parametrize("size", [(16, 9), (64, 36)])
def test_the_hidden_lights_make_no_holes(tmp_path, kind, size):
    # 明かりが後から同じ所に置かれて、映画館の前庭の塀に左右 1 つずつ穴が空いていた
    frames = tmp_path / "frames"
    frames.mkdir()
    for t in range(3):
        Image.new("RGB", size, (40 * t, 90, 200)).save(frames / f"f{t}.png")
    path = tmp_path / "small.js"
    run_convert(frames, path, "--width", str(size[0]), "--height", str(size[1]), "--fps", "10")
    steps = [cmd("stage", kind), DONE, {"run": 5}]
    lit = world_of(drive(tmp_path / "lit", {"a": path}, steps))
    dark = world_of(drive(tmp_path / "dark", {"a": path}, steps, prepare=without_lights))
    assert any(block.startswith("minecraft:light_block") for block in lit.values())
    assert venue_of(dark).items() <= venue_of(lit).items()


BUILDING = "bvp_stage_building"


def test_only_one_addon_builds_a_venue_at_a_time(scene, tmp_path):
    # ブロックモードと画像モードは別のパックなので、変数では互いに分からない。スコアボードの印で知らせ合う (#270)
    path, _ = scene
    out = drive(tmp_path / "busy", {"a": path}, [{"objective": BUILDING}, cmd("stage", "live"), {"run": 20}])
    assert out["errors"] == [] and world_of(out) == {} and len(messages_with(out, "bvp.stage.busy")) == 1
    # 建て終わったら印を外す。途中で止まったときも同じ
    out = drive(tmp_path / "addon", {"a": path}, [cmd("stage", "live"), {"run": 2}, {"objectives": "during"}, DONE, {"run": 5}, {"objectives": "after"}])
    assert BUILDING in out["objectives"]["during"] and BUILDING not in out["objectives"]["after"]
    steps = [cmd("stage", "cinema"), {"untilBlocks": 3000}, {"failFills": 1}, {"runUntil": "bvp.stage.failed", "max": 900}, {"run": 5}, {"objectives": "after"}]
    assert BUILDING not in drive(tmp_path / "failed", {"a": path}, steps)["objectives"]["after"]


def test_a_mark_left_by_a_world_that_closed_halfway_is_removed(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [{"objective": BUILDING}, {"worldLoad": True}, {"run": 2}, cmd("stage", "live"), DONE, {"run": 5}])
    assert out["errors"] == [] and len(messages_with(out, "bvp.stage.done")) == 1


def test_a_block_placed_where_the_screen_goes_stops_the_building(scene, tmp_path):
    path, _ = scene
    whole = world_of(drive(tmp_path / "whole", {"a": path}, [cmd("stage", "live"), DONE, {"run": 5}]))
    [at] = [k for k, v in whole.items() if v == SCREEN]
    steps = [cmd("stage", "live"), {"untilBlocks": 1}, {"setBlock": {"x": at[0], "y": at[1], "z": at[2], "id": "minecraft:diamond_block"}},
             {"runUntil": "bvp.stage.blocked", "max": 900}, {"run": 5}, {"dp": "end"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert len(messages_with(out, "bvp.stage.blocked")) == 1
    assert {k: v for k, v in world_of(out).items() if v != "minecraft:air"} == {at: "minecraft:diamond_block"}
    assert screens(out, "end") == [] and out["teleports"] == []


@pytest.mark.parametrize("fails", [1, 40])
def test_a_venue_that_stops_halfway_is_taken_away_again(scene, tmp_path, fails):
    path, _ = scene
    steps = [{"setBlock": {"x": 200, "y": 64, "z": 0, "id": "minecraft:stone"}}, cmd("stage", "cinema"), {"untilBlocks": 3000}, {"failFills": fails},
             {"runUntil": "bvp.stage.failed", "max": 900}, {"run": 5}, {"dp": "end"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert len(messages_with(out, "bvp.stage.failed")) == 1 and messages_with(out, "bvp.stage.left_over") == []
    assert {k: v for k, v in world_of(out).items() if v != "minecraft:air"} == {(200, 64, 0): "minecraft:stone"}
    assert screens(out, "end") == [] and not any("bvp_stage" in name for name in out["tickingAreas"])


def test_what_could_not_be_taken_away_is_told(scene, tmp_path):
    path, _ = scene
    steps = [cmd("stage", "cinema"), {"untilBlocks": 3000}, {"failFills": 100000}, {"runUntil": "bvp.stage.left_over", "max": 2000}, {"run": 5}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    left = [at for at, block in world_of(out).items() if block != "minecraft:air"]
    assert len(left) >= 3000
    [message] = messages_with(out, "bvp.stage.left_over")
    corners = [int(number) for number in re.findall(r'"text": ?"(-?\d+)"', message)]
    assert corners == [min(at[i] for at in left) for i in range(3)] + [max(at[i] for at in left) for i in range(3)]
    assert_texts_are_translated(out)


def test_too_few_ticking_areas_are_told_before_the_building(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [{"tickingChunks": 3}, cmd("stage", "live"), DONE, {"run": 5}])
    assert out["errors"] == [] and len(messages_with(out, "bvp.stage.partial")) == 1
    assert_texts_are_translated(out)


def test_a_building_in_the_way_is_left_alone(scene, tmp_path):
    path, _ = scene
    steps = [{"setBlock": {"x": 0, "y": 66, "z": 80, "id": "minecraft:stone"}}, cmd("stage", "cinema"),
             {"runUntil": "bvp.stage.blocked", "max": 900}, {"run": 5}, {"dp": "end"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert world_of(out) == {(0, 66, 80): "minecraft:stone"}
    assert screens(out, "end") == [] and out["teleports"] == []


def test_a_wrong_word_shows_how_to_write_it(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [cmd("stage", "castle"), {"run": 3}, cmd("stage"), {"run": 3},
                                                  cmd("stage", "live", "nothing"), {"run": 3}])
    assert out["errors"] == [] and world_of(out) == {}
    assert len(messages_with(out, "bvp.stage.usage")) == 2
    assert len(messages_with(out, "bvp.video_not_found")) == 1


def test_too_tall_a_venue_is_refused(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [{"y": 305}, cmd("stage", "live"), {"run": 5}])
    assert out["errors"] == [] and world_of(out) == {}
    assert len(messages_with(out, "bvp.stage.too_tall")) == 1


def test_the_world_file_builds_it_once_on_the_first_visit(scene, tmp_path):
    path, _ = scene
    steps = [{"spawn": True}, DONE, {"run": 5}, {"dp": "first"}, {"world": "first"},
             {"worldLoad": True}, {"spawn": True}, {"run": 100}, {"dp": "second"}, {"world": "second"}]
    out = drive(tmp_path / "addon", {"a": path}, steps, prepare=world_with("cinema"))
    assert out["errors"] == []
    assert len(messages_with(out, "bvp.stage.done")) == 1
    assert [s["media"] for s in screens(out, "first")] == ["a"]
    assert len(out["teleports"]) == 1 and len(screens(out, "second")) == 1
    # 次からは会場の客席に出る
    assert out["defaultSpawn"] == {k: int(v // 1) for k, v in out["teleports"][0]["location"].items()}


def test_the_world_file_waits_until_the_texts_are_loaded(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [{"spawn": True}, {"run": 10}], prepare=world_with("cinema"))
    assert out["errors"] == [] and messages_with(out, "bvp.stage.building") == []


def test_an_ordinary_addon_builds_nothing_on_joining(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [{"spawn": True}, {"run": 200}])
    assert out["errors"] == [] and world_of(out) == {} and out["teleports"] == []
