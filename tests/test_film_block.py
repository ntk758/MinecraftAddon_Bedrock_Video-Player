"""撮影用のカメラ (/<接頭辞>:film) のブロックモードの結合テスト (モックの Minecraft、Node が要る)。

打った人の視点を決まったカメラワークで動かし (player.camera.setCamera "minecraft:free")、もう一度打つ・stop・世界を出た・
時間が過ぎたときに元に戻す (clear)。ショットの計算そのものは tests/js/film_shots_test.mjs。
"""
import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_playback_control import drive, scene  # noqa: E402,F401 (scene はフィクスチャ)
from test_anamorphic import START, busy, setup_anchor  # noqa: E402,F401 (busy はフィクスチャ)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

NL = chr(10)
SETUP = [{"command": "badapple:setup"}, {"tick": 1}, {"command": "badapple:play", "args": ["demo"]}, {"tick": 2}]


def sets(out):
    return [c for c in out["cameraCalls"] if c["op"] == "set"]


def clears(out):
    return [c for c in out["cameraCalls"] if c["op"] == "clear"]


def said(out, key):
    return any(f"bvp.{key}" in m for m in out["messages"])


def test_film_moves_the_camera_and_toggles_off(scene, tmp_path):
    path, _ = scene
    steps = SETUP + [{"command": "badapple:film"}, {"tick": 5}, {"mark": "moving"}, {"command": "badapple:film"}, {"tick": 2}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    moves = sets(out)
    assert len(moves) >= 3
    assert all(c["preset"] == "minecraft:free" for c in moves)
    first = moves[0]["options"]
    assert set(first) >= {"location", "facingLocation", "easeOptions"}
    assert first["easeOptions"]["easeTime"] == pytest.approx(0.08)
    # 視点は動く (毎 tick 同じ位置に置き直すだけではない)
    assert moves[0]["options"]["location"] != moves[-1]["options"]["location"]
    assert out["cameraCalls"][-1] == {"op": "clear"}
    assert said(out, "film_on") and said(out, "film_off")


def test_film_clears_the_camera_again_after_the_ease(scene, tmp_path):
    """止めた直後の clear は、直前のイーズ付きの setCamera に上書きされて効かないことがある (実機 1.26.65 で、止めても視点が
    最後のカメラの位置のまま固まった。2026-11-30 の実機テスト)。イーズが終わった後にもう一度 clear する。"""
    path, _ = scene
    steps = SETUP + [{"command": "badapple:film"}, {"tick": 5}, {"command": "badapple:film"}, {"tick": 1}, {"mark": "now"}]
    soon = drive(tmp_path / "soon", {"demo": path}, steps)
    later = drive(tmp_path / "later", {"demo": path}, steps + [{"tick": 10}])
    assert soon["errors"] == [] and later["errors"] == []
    assert len(clears(later)) == len(clears(soon)) + 1
    assert later["cameraCalls"][-1] == {"op": "clear"}
    assert len(sets(later)) == len(sets(soon))


def test_the_second_clear_does_not_end_a_new_film(scene, tmp_path):
    """止めてすぐ撮り直したら、前の撮影の遅れた clear で新しい撮影を消さない。"""
    path, _ = scene
    steps = SETUP + [{"command": "badapple:film"}, {"tick": 5}, {"command": "badapple:film"}, {"tick": 1},
                     {"command": "badapple:film"}, {"tick": 10}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    assert out["cameraCalls"][-1]["op"] == "set"


def test_film_looks_at_the_screen(scene, tmp_path):
    """注視点は画面の箱の中心、カメラは画面の手前 (setup の向きの、見る人の側) の上から始まる。"""
    path, data = scene
    out = drive(tmp_path / "addon", {"demo": path}, SETUP + [{"command": "badapple:film"}, {"tick": 1}, {"dp": "d"}])
    assert out["errors"] == []
    anchor = out["dps"]["d"]["badapple:anchor"]
    pose = sets(out)[0]["options"]
    aim = pose["facingLocation"]
    # 北向きの床の画面: x は anchor から右へ幅、行は手前 (z+) へ高さ
    assert aim["x"] == pytest.approx(anchor["x"] + data["width"] / 2)
    assert aim["z"] == pytest.approx(anchor["z"] + data["height"] / 2)
    assert aim["y"] == pytest.approx(anchor["y"] + 0.5)
    # 上から見下ろし (60° 起こした向き)、見る人の側 (南、z の大きい側) に立つ
    rise = pose["location"]["y"] - aim["y"]
    back = pose["location"]["z"] - aim["z"]
    assert rise > 0 and back > 0
    assert rise / back == pytest.approx(3 ** 0.5, rel=0.01)
    assert pose["location"]["x"] == pytest.approx(aim["x"])


def test_film_without_a_screen_says_so(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"demo": path}, [{"command": "badapple:film"}, {"tick": 3}])
    assert out["errors"] == []
    assert sets(out) == []
    assert said(out, "film_none")


def test_stop_ends_the_film(scene, tmp_path):
    path, _ = scene
    steps = SETUP + [{"command": "badapple:film"}, {"tick": 3}, {"command": "badapple:stop"}, {"tick": 3}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    assert clears(out), out["cameraCalls"][-3:]
    last_clear = max(i for i, c in enumerate(out["cameraCalls"]) if c["op"] == "clear")
    assert all(c["op"] == "clear" for c in out["cameraCalls"][last_clear:])


def test_a_player_who_left_is_dropped(scene, tmp_path):
    path, _ = scene
    steps = SETUP + [{"command": "badapple:film"}, {"tick": 3}, {"firstPlayerGone": True}, {"tick": 5},
                     {"intervals": "after"}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    count = len(sets(out))
    steps_more = steps + [{"tick": 20}]
    out_more = drive(tmp_path / "addon2", {"demo": path}, steps_more)
    assert out_more["errors"] == []
    # 出た後は動かさない (同じ数のまま)
    assert len(sets(out_more)) == count


def test_going_to_another_dimension_ends_the_film(scene, tmp_path):
    path, _ = scene
    steps = SETUP + [{"command": "badapple:film"}, {"tick": 3}, {"dimensionId": "minecraft:nether"}, {"tick": 5}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    assert out["cameraCalls"][-1] == {"op": "clear"}
    assert len(sets(out)) <= 5


def test_film_ends_by_itself(scene, tmp_path):
    """秒 (5 秒 = 100 tick) が過ぎたら元の視点に戻して知らせる。"""
    path, _ = scene
    steps = SETUP + [{"command": "badapple:film", "args": ["1", "5"]}, {"tick": 110}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    assert out["cameraCalls"][-1] == {"op": "clear"}
    assert said(out, "film_done")
    assert 90 <= len(sets(out)) <= 101


def test_film_is_a_registered_command(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"demo": path}, [])
    commands = {c["name"]: c for c in out["customCommands"]}
    assert commands["badapple:film"]["cheatsRequired"] is False
    assert [p["type"] for p in commands["badapple:film"]["optionalParameters"]][:2] == ["String", "String"]


def build(**kwargs):
    import pack_builder

    video = {"id": "demo", "title": "demo", "frames_js": 'export const FRAME_DATA = {"frame_count":1,"width":1,"height":1};',
             "thumbnail": None, "sounds": []}
    return zipfile.ZipFile(io.BytesIO(pack_builder.build_addon_bytes([video], "P", "ns", **kwargs)))


def test_the_addon_carries_film_shots():
    """main.js が import する film_shots.js を、ふつうの出力にも旧版向けの出力にも入れる (EXE の同梱の一覧も同じ表から)。"""
    import legacy_target
    import pack_builder

    assert "film_shots.js" in pack_builder.ADDON_SCRIPTS
    names = set(build().namelist())
    assert "BP/scripts/film_shots.js" in names
    legacy = build(main_text=legacy_target.main_text(pack_builder.MAIN_SCRIPT.read_text(encoding="utf-8")),
                   manifest_text=legacy_target.manifest_text(pack_builder.MANIFEST.read_text(encoding="utf-8")),
                   lang_transform=legacy_target.lang_text)
    assert "BP/scripts/film_shots.js" in set(legacy.namelist())
    assert 'from "./film_shots.js"' in legacy.read("BP/scripts/main.js").decode("utf-8")


def test_film_texts_are_translated():
    for path in sorted((ROOT / "locales").glob("*.json")):
        texts = json.loads(path.read_text(encoding="utf-8"))
        for key in ("film_on", "film_off", "film_none", "film_done"):
            assert texts.get(f"addon.{key}"), f"{path.name}: addon.{key}"


def record_stage_eyes(work):
    """drive の prepare: だまし絵を描いた目の位置 (舞台の内側の座標) を globalThis.__bvpProbe に残す。"""
    main = work / "main.js"
    text = main.read_text(encoding="utf-8")
    line = "    this.lastEye = eye;" + NL
    assert text.count(line) == 1
    main.write_text(text.replace(line, line + "    (globalThis.__bvpProbe ??= []).push({ ...eye });" + NL), encoding="utf-8")


def test_trick_art_is_drawn_from_the_film_camera(busy, tmp_path):
    """だまし絵は、撮っている人の体 (頭) ではなく、撮影のカメラの位置から見た絵を描く (崩れた絵を撮らない)。"""
    path, data, _volumes = busy[1]
    steps = [dict(START), {"event": "badapple:setup"}, {"event": "badapple:start"}, {"tick": 3},
             {"command": "badapple:film"}, {"tick": 40}]
    out = drive(tmp_path / "addon", {"stage": path}, steps, prepare=record_stage_eyes)
    assert out["errors"] == []
    anchor = setup_anchor(data)
    cameras = [c["options"]["location"] for c in out["cameraCalls"] if c["op"] == "set"]
    assert cameras
    # setup の向きは北 (回していない)。舞台の内側の座標は、横が anchor から 1 マス (側壁) 内側
    expected = [(c["x"] - anchor["x"] - 1, c["y"] - anchor["y"], c["z"] - anchor["z"]) for c in cameras]
    eyes = [(e["x"], e["y"], e["z"]) for e in out["probe"] or []]
    matched = [e for e in eyes if any(all(abs(a - b) < 1e-6 for a, b in zip(e, x)) for x in expected)]
    assert len(matched) >= 3, (eyes[-3:], expected[-3:])


def test_film_after_stop_is_refused_until_it_plays_again(scene, tmp_path):
    """stop で消した画面は撮らない (断る)。もう一度再生すれば撮れる。"""
    path, _ = scene
    steps = SETUP + [{"command": "badapple:stop"}, {"tick": 2}, {"command": "badapple:film"}, {"tick": 3}, {"mark": "x"}]
    out = drive(tmp_path / "a", {"demo": path}, steps)
    assert out["errors"] == []
    assert sets(out) == [] and said(out, "film_none")
    again = drive(tmp_path / "b", {"demo": path}, steps + [{"command": "badapple:play", "args": ["demo"]}, {"tick": 2},
                                                           {"command": "badapple:film"}, {"tick": 3}])
    assert again["errors"] == []
    assert sets(again)


def test_a_ceiling_screen_is_not_filmed_from_under_the_floor(scene, tmp_path):
    """天井の画面は下から見上げる。カメラは撮り始めた人の目の高さより下へ行かない (地面の中から撮らない)。"""
    path, _ = scene
    steps = [{"command": "badapple:setup", "args": ["ceiling"]}, {"tick": 1}, {"command": "badapple:play", "args": ["demo"]},
             {"tick": 2}, {"command": "badapple:film"}, {"tick": 60}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    moves = sets(out)
    assert moves
    eye = 64 + 1.62
    assert min(m["options"]["location"]["y"] for m in moves) >= eye - 1e-6
    # 見上げる (注視点はカメラより上)
    first = moves[0]["options"]
    assert first["facingLocation"]["y"] > first["location"]["y"]
