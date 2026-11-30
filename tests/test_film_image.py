"""撮影用のカメラ (/<接頭辞>_img:film) の画像モードの結合テスト (test_image_main.py のモック、Node が要る)。

ブロックモード (tests/test_film_block.py) と同じ場合に加えて、MMD のカメラ (mmdcamera) と取り合わないこと、水槽はケースの外の箱を
撮ること、画像モードのパック (まとめたアドオンでは BP_image/) に film_shots.js が入ることを確かめる。
"""
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_image_main import CAMERA_VIDEO, VIDEOS, run  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

READY = [{"cmd": "setup"}, {"tick": 1}, {"cmd": "start"}, {"tick": 1}]


def sets(out):
    return [c for c in out["log"]["cameras"] if c[0] == "minecraft:free"]


def said(out, key):
    return any(m == f"bvpimg.{key}" for m in out["log"]["playerMessages"])


@needs_node
def test_film_moves_the_camera_and_toggles_off(tmp_path):
    out = run(tmp_path, READY + [{"cmd": "film"}, {"tick": 5}, {"cmd": "film"}, {"tick": 2}])
    moves = sets(out)
    assert len(moves) >= 3
    assert moves[0][1]["easeOptions"]["easeTime"] == pytest.approx(0.08)
    assert moves[0][1]["location"] != moves[-1][1]["location"]
    assert out["log"]["cameras"][-1] == ["clear"]
    assert said(out, "film_on") and said(out, "film_off")


@needs_node
def test_film_clears_the_camera_again_after_the_ease(tmp_path):
    """止めた直後の clear は、直前のイーズ付きの setCamera に上書きされることがある (ブロックモードで実機 1.26.65 で確かめた)。
    イーズが終わった後にもう一度 clear する。"""
    steps = READY + [{"cmd": "film"}, {"tick": 5}, {"cmd": "film"}, {"tick": 1}]
    soon = run(tmp_path / "soon", steps)
    later = run(tmp_path / "later", steps + [{"tick": 10}])
    count = lambda out: sum(1 for c in out["log"]["cameras"] if c == ["clear"])  # noqa: E731
    assert count(later) == count(soon) + 1
    assert later["log"]["cameras"][-1] == ["clear"]


@needs_node
def test_the_second_clear_does_not_end_a_new_film(tmp_path):
    out = run(tmp_path, READY + [{"cmd": "film"}, {"tick": 5}, {"cmd": "film"}, {"tick": 1}, {"cmd": "film"}, {"tick": 10}])
    assert out["log"]["cameras"][-1][0] == "minecraft:free"


@needs_node
def test_mmdcamera_clears_the_camera_again_after_the_ease(tmp_path):
    steps = [{"cmd": "setup"}, {"tick": 1}, {"cmd": "start"}, {"cmd": "mmdcamera"}, {"tick": 10}, {"cmd": "mmdcamera"},
             {"tick": 1}]
    soon = run(tmp_path / "soon", steps, videos=[CAMERA_VIDEO])
    later = run(tmp_path / "later", steps + [{"tick": 10}], videos=[CAMERA_VIDEO])
    count = lambda out: sum(1 for c in out["log"]["cameras"] if c == ["clear"])  # noqa: E731
    assert count(later) == count(soon) + 1
    assert later["log"]["cameras"][-1] == ["clear"]


@needs_node
def test_film_looks_at_the_screen_from_the_front(tmp_path):
    """プレイヤー (0, 64, 0) は北を見て setup: 画面は北へ 16 ブロック、下端が足元。注視点は画面の中心、カメラは南 (手前) 側。"""
    out = run(tmp_path, READY + [{"cmd": "film"}, {"tick": 1}])
    pose = sets(out)[0][1]
    aim = pose["facingLocation"]
    assert aim["x"] == pytest.approx(0, abs=1e-6)
    assert aim["z"] == pytest.approx(-16, abs=1e-6)
    assert aim["y"] == pytest.approx(64 + 9 / 2)
    assert pose["location"]["z"] > aim["z"]


@needs_node
def test_a_glass_case_is_framed_by_its_box(tmp_path):
    """水槽はケースの外の箱 (glass.box = 幅・奥行き・高さ) を撮る: 注視点はケースの高さの半分。"""
    video = json.loads(json.dumps(CAMERA_VIDEO))
    video["glass"]["box"] = [3, 2, 5]
    out = run(tmp_path, READY + [{"cmd": "film"}, {"tick": 1}], videos=[video])
    pose = sets(out)[0][1]
    aim = pose["facingLocation"]
    assert aim["y"] == pytest.approx(64 + 5 / 2)
    distance = math.dist([pose["location"][k] for k in "xyz"], [aim[k] for k in "xyz"])
    fit = 5 / (2 * math.tan(math.radians(35))) * 1.2
    assert fit * 0.84 <= distance <= fit * 1.001


@needs_node
def test_film_without_a_screen_says_so(tmp_path):
    out = run(tmp_path, [{"cmd": "film"}, {"tick": 3}])
    assert sets(out) == []
    assert said(out, "film_none")


@needs_node
def test_stop_ends_the_film(tmp_path):
    out = run(tmp_path, READY + [{"cmd": "film"}, {"tick": 3}, {"cmd": "stop"}, {"tick": 3}])
    cameras = out["log"]["cameras"]
    assert ["clear"] in cameras
    last_clear = max(i for i, c in enumerate(cameras) if c == ["clear"])
    assert all(c == ["clear"] for c in cameras[last_clear:])


@needs_node
def test_a_player_who_left_or_respawned_is_dropped(tmp_path):
    base = READY + [{"cmd": "film"}, {"tick": 3}, {"gone": True}, {"tick": 2}]
    count = len(sets(run(tmp_path / "a", base)))
    later = run(tmp_path / "b", base + [{"gone": False}, {"tick": 10}])
    # 出た後は撮っていた人から外れ、戻ってきても勝手に動かさない
    assert len(sets(later)) == count
    respawned = run(tmp_path / "c", READY + [{"cmd": "film"}, {"tick": 3}, {"respawn": True}, {"tick": 5}])
    assert respawned["log"]["cameras"][-1] == ["clear"]


@needs_node
def test_going_to_another_dimension_ends_the_film(tmp_path):
    out = run(tmp_path, READY + [{"cmd": "film"}, {"tick": 3}, {"dim": "minecraft:nether"}, {"tick": 5}])
    assert out["log"]["cameras"][-1] == ["clear"]
    assert len(sets(out)) <= 5


@needs_node
def test_film_after_stop_is_refused(tmp_path):
    out = run(tmp_path, READY + [{"cmd": "stop"}, {"tick": 1}, {"cmd": "film"}, {"tick": 3}])
    assert sets(out) == []
    assert said(out, "film_none")


@needs_node
def test_film_ends_by_itself(tmp_path):
    out = run(tmp_path, READY + [{"cmd": "film", "arg": "1 5"}, {"tick": 110}])
    assert out["log"]["cameras"][-1] == ["clear"]
    assert said(out, "film_done")
    assert 90 <= len(sets(out)) <= 101


@needs_node
def test_film_and_the_mmd_camera_take_turns(tmp_path):
    """film を始めると mmdcamera は止まり (もう一度 mmdcamera を打つと「始めた」になる)、mmdcamera を始めると film は止まる。"""
    out = run(tmp_path, READY + [{"cmd": "mmdcamera"}, {"tick": 3}, {"cmd": "film"}, {"tick": 3}, {"cmd": "mmdcamera"},
                                 {"tick": 3}, {"cmd": "film"}, {"tick": 1}], videos=[CAMERA_VIDEO])
    messages = [m.removeprefix("bvpimg.") for m in out["log"]["playerMessages"]]
    assert messages == ["camera_on", "film_on", "camera_on", "film_on"]


@needs_node
def test_film_is_a_registered_command(tmp_path):
    out = run(tmp_path, [{"defs": True}])
    defs = out["snaps"][0]["defs"]
    # 速さ・秒は数の型 (String だと /<ns>_img:film 1 3 が構文エラー。実機 1.26.65、2026-11-30)
    assert defs["bvpimg:film"] == ["Float", "Float"]


def test_the_image_pack_carries_film_shots():
    import convert_image_mode as cim

    frames = [np.zeros((36, 64, 3), np.uint8)]
    part = cim.build_files([{"id": "v", "title": "v", "fps": 10, "frames": iter(frames)}], width=64, height=36,
                           methods=["a"], namespace="ns", pack_name="p", log=lambda _t: None)
    other = cim.build_files([{"id": "w", "title": "w", "fps": 10, "frames": iter(frames)}], width=64, height=36,
                            methods=["a"], namespace="ns", pack_name="p", log=lambda _t: None)
    source = (ROOT / "film_shots.js").read_text(encoding="utf-8").encode("utf-8")
    assert part[0]["BP/scripts/film_shots.js"] == source
    merged, _report = cim.merge_image_files([part, other], namespace="ns", log=lambda _t: None)
    assert merged["BP/scripts/film_shots.js"] == source


def test_film_texts_are_translated():
    for path in sorted((ROOT / "locales").glob("*.json")):
        texts = json.loads(path.read_text(encoding="utf-8"))
        for key in ("film_on", "film_off", "film_none", "film_done"):
            assert texts.get(f"imgaddon.{key}"), f"{path.name}: imgaddon.{key}"


def test_videos_fixture_is_unchanged():
    # 画像モードの既定の動画 (VIDEOS) は 16×9 ブロックの画面 (上の注視点の計算の前提)
    assert VIDEOS[0]["screen_blocks"] == [16, 9]

