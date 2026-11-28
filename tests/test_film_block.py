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

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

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
