"""画像モードのスクリーンブロック (image_mode/image_screens.js) を、test_image_main.py のモックで動かす。

設計: docs/superpowers/specs/2026-12-05-screen-image-mode-block-design.md (案 A)。コマンドで置く画面 (image_main.js) は
そのまま残り、スクリーンブロックの画面はタグ <名前空間>:screen の付いたエンティティとして別に動く。
"""
import shutil

import pytest

from test_image_main import VIDEOS, run

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

TAG = "bvpimg:screen"
# 1 つ目のスクリーンブロック (北向き = 置いた人は南から見ている)。プレイヤーは (0, 64, 0) にいる
A = [0, 64, -6]
B = [20, 64, -6]
# 操作画面の答え: 動画を選ぶ (いちばん上のボタン) → 一覧の 1 本目
CHOOSE_FIRST = [0, 0]
CHOOSE_SECOND = [0, 1]


def place_and_play(block, answers=CHOOSE_FIRST, facing=0):
    return [{"placeBlock": [*block, facing]}, {"settle": 2}, {"answers": answers}, {"useBlock": block}, {"settle": 4}]


def entities(out, label):
    return next(s["entities"] for s in out["snaps"] if s["label"] == label)


def tagged(out, label):
    return [e for e in entities(out, label) if TAG in e["tags"]]


def test_placing_and_choosing_a_video_spawns_a_tagged_screen_that_plays(tmp_path):
    out = run(tmp_path, place_and_play(A) + [{"settle": 25}, {"entities": "after"}])
    screens = tagged(out, "after")
    assert len(screens) == 1
    screen = screens[0]
    assert screen["type"] == "bvpimg:screen_demo_a"
    assert "bvpimg:screen_s1" in screen["tags"]
    # ブロックの上に、置いた人 (南) の方を向いて立つ
    assert screen["location"] == {"x": 0.5, "y": 65, "z": -5.5}
    assert screen["yaw"] == 0
    assert screen["props"]["bvpimg:state"] == 1
    assert screen["props"]["bvpimg:frame"] > 0
    # 最初のチャンクの音が鳴る
    assert any(sound[1] == "bvpimg.img.demo.chunk_0" for sound in out["log"]["sounds"])


def test_two_screens_play_different_videos_independently(tmp_path):
    steps = place_and_play(A) + [{"settle": 30}] + place_and_play(B, CHOOSE_SECOND) + [{"settle": 2}, {"entities": "both"}]
    out = run(tmp_path, steps)
    screens = {e["type"]: e for e in tagged(out, "both")}
    assert set(screens) == {"bvpimg:screen_demo_a", "bvpimg:screen_second_a"}
    # 先に始めた画面のほうが先のコマにいる (時計が別)
    assert screens["bvpimg:screen_demo_a"]["props"]["bvpimg:frame"] > screens["bvpimg:screen_second_a"]["props"]["bvpimg:frame"]
    sounds = {sound[1] for sound in out["log"]["sounds"]}
    assert {"bvpimg.img.demo.chunk_0", "bvpimg.img.second.chunk_0"} <= sounds


def test_command_setup_does_not_remove_a_block_screen(tmp_path):
    steps = place_and_play(A) + [{"cmd": "setup", "arg": ""}, {"settle": 2}, {"entities": "after"}]
    out = run(tmp_path, steps)
    all_screens = entities(out, "after")
    assert len([e for e in all_screens if TAG in e["tags"]]) == 1
    # コマンドの画面も置かれている (タグなし)
    assert len([e for e in all_screens if TAG not in e["tags"]]) == 1


def test_unload_and_load_keeps_the_block_screen(tmp_path):
    steps = place_and_play(A) + [{"unload": True}, {"settle": 2}, {"load": True}, {"settle": 2}, {"entities": "after"}]
    out = run(tmp_path, steps)
    assert len(tagged(out, "after")) == 1


def test_pause_from_the_menu_pauses_only_that_screen(tmp_path):
    # 再生中の操作画面: いちばん上が一時停止
    steps = place_and_play(A) + [{"settle": 10}, {"answers": [0]}, {"useBlock": A}, {"settle": 4}, {"entities": "paused"}]
    out = run(tmp_path, steps)
    screen = tagged(out, "paused")[0]
    assert screen["props"]["bvpimg:state"] == 2
    assert any("stopsound" in c and "bvpimg.img.demo.chunk_0" in c for c in out["log"]["commands"])


def test_breaking_the_block_removes_the_screen_and_its_record(tmp_path):
    steps = place_and_play(A) + [{"dynamic": "keys_before"}, {"breakBlock": A}, {"settle": 4}, {"entities": "after"}, {"dynamic": "keys_after"}]
    out = run(tmp_path, steps)
    assert tagged(out, "after") == []
    before = next(s["keys"] for s in out["snaps"] if s["label"] == "keys_before")
    after = next(s["keys"] for s in out["snaps"] if s["label"] == "keys_after")
    assert "bvpimg:screen.s1" in before
    assert "bvpimg:screen.s1" not in after


def test_a_missing_block_is_noticed_and_the_screen_removed(tmp_path):
    # 爆発などでイベントを取りこぼしても、見回り (5 秒ごと) で片付く
    steps = place_and_play(A) + [{"eraseBlock": A}, {"settle": 110}, {"entities": "after"}]
    out = run(tmp_path, steps)
    assert tagged(out, "after") == []


def test_mmd_and_angle_videos_are_refused(tmp_path):
    videos = [VIDEOS[0], {**VIDEOS[1], "id": "dance", "title": "dance", "glass": {"case": True}},
              {**VIDEOS[1], "id": "turn", "title": "turn", "views": 4, "loop": True}]
    steps = [{"placeBlock": [*A, 0]}, {"settle": 2}, {"answers": [0, 1]}, {"useBlock": A}, {"settle": 4},
             {"answers": [0, 2]}, {"useBlock": A}, {"settle": 4}, {"entities": "after"}]
    out = run(tmp_path, steps, videos=videos)
    assert tagged(out, "after") == []
    assert out["log"]["playerMessages"].count("bvp.screen.error.unsupported_video") == 2


def test_the_library_lists_every_video(tmp_path):
    videos = [VIDEOS[0], {**VIDEOS[1], "id": "dance", "title": "dance", "glass": {"case": True}}]
    steps = [{"placeBlock": [*A, 0]}, {"settle": 2}, {"answers": [0]}, {"useBlock": A}, {"settle": 4}, {"forms": True}]
    out = run(tmp_path, steps, videos=videos)
    forms = next(s["forms"] for s in out["snaps"] if s["label"] == "forms")
    menu, library = forms[0], forms[1]
    assert menu["title"] == "bvp.screen.title"
    assert len(library["buttons"]) == 2


def test_facing_east_turns_the_screen(tmp_path):
    out = run(tmp_path, place_and_play(A, facing=1) + [{"entities": "after"}])
    assert tagged(out, "after")[0]["yaw"] == 90


def test_the_screen_stops_on_the_last_frame_at_the_end(tmp_path):
    # 300 コマ / 30 fps = 10 秒 = 200 tick
    out = run(tmp_path, place_and_play(A) + [{"settle": 230}, {"entities": "end"}])
    screen = tagged(out, "end")[0]
    assert screen["props"]["bvpimg:state"] == 2
    assert screen["props"]["bvpimg:frame"] == 299


# --- 演出と連動 (screen_links.js。ブロックモードと同じもの) ---

# 操作画面のいちばん下の「演出と連動」。止まっているときと再生中で、ボタンの数は同じ
EFFECTS_BUTTON = -1
# 赤 (暗め) が 1 秒、そのあと白
AMBIENT = "ff00003" * 2 + "fffffff" * 30


def effects(block, redstone=1, ambient=False, particles=0, spatial=False):
    """演出の画面を開いて選ぶ (レッドストーン 0 無し・1 合わせる・2 押すたび、粒 0 無し・1 きらめき・2 煙・3 泡)。"""
    return [{"answers": [EFFECTS_BUTTON, [redstone, ambient, particles, spatial]]}, {"useBlock": block}, {"settle": 4}]


def events(out):
    return [e["data"]["type"] for e in out["log"]["scriptEvents"] if e["id"] == "bvpimg:event"]


def test_a_redstone_signal_plays_and_pauses_the_screen(tmp_path):
    steps = [{"settle": 110}] + place_and_play(A) + [
        {"powerBlock": [*A, 15, 0]}, {"settle": 3}, {"powerBlock": [*A, 0, 15]}, {"settle": 3}, {"entities": "off"},
        {"powerBlock": [*A, 7, 0]}, {"settle": 3}, {"entities": "on"}]
    out = run(tmp_path, steps)
    assert tagged(out, "off")[0]["props"]["bvpimg:state"] == 2
    assert tagged(out, "on")[0]["props"]["bvpimg:state"] == 1
    # 状態の変化を、ほかのアドオンに知らせる。自分に戻ってきたものは操作にしない
    assert events(out) == ["play", "pause", "play"]
    assert out["log"]["playerMessages"].count("bvpimg.unknown") == 0 and not any("event" in m for m in out["log"]["messages"])


def test_the_light_follows_the_colours_made_at_conversion(tmp_path):
    videos = [{**VIDEOS[0], "ambient": AMBIENT}, VIDEOS[1]]
    steps = place_and_play(A) + effects(A, ambient=True) + [{"settle": 3}, {"lights": "red"}, {"settle": 40}, {"lights": "white"},
                                                            {"answers": [0]}, {"useBlock": A}, {"settle": 4}, {"lights": "paused"}]
    out = run(tmp_path, steps, videos=videos)
    found = {s["label"]: s["lights"] for s in out["snaps"] if "lights" in s}
    assert found["red"] and {block for _, block in found["red"]} == {"minecraft:light_block_3"}
    # 画面 (z = -6) の 1 ブロック手前
    assert {key.split(",")[2] for key, _ in found["red"]} == {"-5"}
    assert {block for _, block in found["white"]} == {"minecraft:light_block_15"}
    assert found["paused"] == []
    glow = [p for p in out["log"]["particles"] if p["id"] == "bvpimg:ambient_glow"]
    assert glow[0]["color"] == {"red": 1, "green": 0, "blue": 0} and glow[-1]["color"] == {"red": 1, "green": 1, "blue": 1}


def test_a_video_from_an_older_version_has_no_light(tmp_path):
    out = run(tmp_path, place_and_play(A) + effects(A, ambient=True) + [{"settle": 30}, {"lights": "after"}])
    assert next(s["lights"] for s in out["snaps"] if s["label"] == "after") == []


def test_particles_come_from_the_edge_of_the_screen(tmp_path):
    out = run(tmp_path, place_and_play(A) + effects(A, particles=2) + [{"settle": 25}])
    kinds = {p["id"] for p in out["log"]["particles"]}
    assert kinds == {"bvpimg:fx_smoke"}


def test_the_sound_with_a_place_comes_from_the_screen(tmp_path):
    steps = place_and_play(A) + effects(A, spatial=True) + [{"settle": 90}, {"answers": [0]}, {"useBlock": A}, {"settle": 4}]
    out = run(tmp_path, steps)
    places = out["log"]["soundPlaces"]
    assert [p["id"] for p in places] == ["bvpimg.img.demo.chunk_1.pos"]
    # 画面は 16×9。x は -7〜8、y は 65〜73、z = -6
    assert places[0]["location"] == {"x": 1, "y": 69.5, "z": -5.5}
    # 位置のある音も、一時停止で止まる
    assert any(c.endswith("bvpimg.img.demo.chunk_1.pos") and "stopsound" in c for c in out["log"]["commands"])
