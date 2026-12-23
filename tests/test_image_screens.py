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


# --- 大きさ (エンティティの scale) とモニター ---

# 動画のあるスクリーンの操作画面: 再生/一時停止・停止・位置・動画・プレイリスト・設定・削除・演出
SETTINGS_BUTTON = 5
MONITOR = "bvpimg:monitor"


def resize(block, index):
    """設定の「大きさ」で index 番目 (0 = 1 倍) を選ぶ。"""
    return [{"answers": [SETTINGS_BUTTON, [100, False, index]]}, {"useBlock": block}, {"settle": 4}]


def saved(out, label):
    return next(s["values"] for s in out["snaps"] if s["label"] == label)


def test_a_screen_can_be_shown_up_to_four_times_as_large(tmp_path):
    steps = place_and_play(A) + [{"settle": 45}] + resize(A, 2) + [{"settle": 2}, {"entities": "big"}, {"screens": "saved"}, {"forms": True}]
    out = run(tmp_path, steps)
    [screen] = tagged(out, "big")
    assert screen["props"]["bvpimg:scale"] == 3
    # 同じ所に立ち、続きから再生する
    assert screen["location"] == {"x": 0.5, "y": 65, "z": -5.5} and screen["props"]["bvpimg:state"] == 1
    assert screen["props"]["bvpimg:frame"] >= 60
    record = saved(out, "saved")["s1"]
    assert (record["scale"], record["w"], record["h"]) == (3, 48, 27)
    # 前の大きさの範囲を、後片付けの残りとして持ち続けない
    assert record["pending"] == []
    settings = next(f for f in reversed(next(s["forms"] for s in out["snaps"] if s["label"] == "forms")) if f["kind"] == "modal")
    assert settings["dropdowns"] == [4]
    assert "bvp.screen.scale_set" in out["log"]["playerMessages"]


def test_the_size_stays_when_the_video_changes(tmp_path):
    steps = place_and_play(A) + resize(A, 1) + [{"answers": [3, 1]}, {"useBlock": A}, {"settle": 6}, {"entities": "second"}]
    out = run(tmp_path, steps)
    [screen] = tagged(out, "second")
    assert screen["type"] == "bvpimg:screen_second_a" and screen["props"]["bvpimg:scale"] == 2


def test_the_size_is_kept_after_the_world_is_reopened(tmp_path):
    steps = place_and_play(A) + resize(A, 1) + [{"reload": 0}, {"settle": 3}, {"entities": "after"}, {"answers": [0]}, {"useBlock": A},
                                                {"settle": 3}, {"entities": "playing"}]
    out = run(tmp_path, steps)
    after = tagged(out, "after")[0]["props"]
    # 再生していた画面は、止めた絵を見せたまま待つ (状態 0 だと何も映らない)
    assert after["bvpimg:scale"] == 2 and after["bvpimg:state"] == 2
    assert tagged(out, "playing")[0]["props"] | {"bvpimg:scale": 2, "bvpimg:state": 1} == tagged(out, "playing")[0]["props"]


def test_a_pack_from_an_older_version_still_shows_the_picture(tmp_path):
    out = run(tmp_path, [{"noScale": True}] + place_and_play(A) + [{"settle": 5}, {"entities": "old"}])
    [screen] = tagged(out, "old")
    assert screen["props"]["bvpimg:state"] == 1 and "bvpimg:scale" not in screen["props"]


def place_monitor(block, answers=CHOOSE_FIRST, facing=0):
    return [{"placeBlock": [*block, facing, MONITOR]}, {"settle": 2}, {"answers": answers}, {"useBlock": block}, {"settle": 4}]


def test_the_monitor_shows_the_picture_inside_its_frame(tmp_path):
    out = run(tmp_path, place_monitor(A) + [{"settle": 25}, {"entities": "on"}, {"forms": True}])
    [screen] = tagged(out, "on")
    # 画面は 28.8×16.2 (1/16 ブロック)。16×9 の動画はちょうど入る
    assert screen["props"]["bvpimg:scale"] == pytest.approx(1.8 / 16)
    # 置いた人 (南) の方の、ガラスの少し手前
    assert screen["location"] == pytest.approx({"x": 0.5, "y": 64 + 7.6 / 16, "z": -5.5 + 0.8 / 16})
    assert screen["yaw"] == 0 and screen["props"]["bvpimg:state"] == 1
    assert any(sound[1] == "bvpimg.img.demo.chunk_0" for sound in out["log"]["sounds"])
    menu, library, *_ = next(s["forms"] for s in out["snaps"] if s["label"] == "forms")
    assert menu["title"] == "bvp.screen.title"
    # 動画を選ぶ画面の説明は、ブロックの上に出る画面ではなく、モニターのもの
    assert library["title"] == "bvp.screen.library.title" and library["body"] == "bvp.screen.library.body_monitor"


@pytest.mark.parametrize("facing, step", [(0, (0, 1)), (1, (-1, 0)), (2, (0, -1)), (3, (1, 0))])
def test_the_monitor_faces_whoever_placed_it(tmp_path, facing, step):
    out = run(tmp_path, place_monitor(A, facing=facing) + [{"entities": "on"}])
    [screen] = tagged(out, "on")
    assert screen["location"]["x"] == pytest.approx(0.5 + step[0] * 0.05)
    assert screen["location"]["z"] == pytest.approx(-5.5 + step[1] * 0.05)
    assert screen["yaw"] == [0, 90, 180, -90][facing]


@pytest.mark.parametrize("size", [(9, 16), (16, 16), (32, 9), (128, 72), (1, 1)])
def test_other_shapes_of_video_fit_in_the_middle_of_the_monitor(tmp_path, size):
    videos = [{**VIDEOS[0], "screen_blocks": list(size)}, VIDEOS[1]]
    out = run(tmp_path, place_monitor(A) + [{"entities": "on"}], videos=videos)
    [screen] = tagged(out, "on")
    factor = screen["props"]["bvpimg:scale"]
    width, height = size[0] * factor, size[1] * factor
    assert width <= 1.8 + 1e-9 and height <= 1.0125 + 1e-9
    assert width == pytest.approx(1.8) or height == pytest.approx(1.0125)
    # 上下の余りが同じ
    below = screen["location"]["y"] - (64 + 7.6 / 16)
    assert below == pytest.approx(1.0125 - height - below)


def test_the_monitor_has_no_size_setting(tmp_path):
    steps = place_monitor(A) + [{"answers": [SETTINGS_BUTTON, [50, True]]}, {"useBlock": A}, {"settle": 4}, {"forms": True}, {"screens": "saved"}]
    out = run(tmp_path, steps)
    settings = next(f for f in reversed(next(s["forms"] for s in out["snaps"] if s["label"] == "forms")) if f["kind"] == "modal")
    assert settings["dropdowns"] == []
    record = saved(out, "saved")["s1"]
    assert record["mount"] == "monitor" and record["volume"] == 0.5 and record["loop"] is True


@pytest.mark.parametrize("gone", [[{"breakBlock": A}, {"settle": 4}], [{"eraseBlock": A}, {"settle": 110}]])
def test_a_broken_monitor_leaves_no_picture(tmp_path, gone):
    out = run(tmp_path, place_monitor(A) + gone + [{"entities": "after"}, {"screens": "saved"}])
    assert tagged(out, "after") == [] and saved(out, "saved") == {}


def test_monitors_side_by_side_and_a_screen_work_on_their_own(tmp_path):
    beside = [2, 64, -6]
    steps = place_monitor(A) + place_monitor(beside, CHOOSE_SECOND) + place_and_play(B) + [
        {"answers": [0]}, {"useBlock": A}, {"settle": 4}, {"entities": "all"}]
    out = run(tmp_path, steps)
    screens = {(e["type"], round(e["location"]["x"], 1)): e["props"] for e in tagged(out, "all")}
    assert {key: (p["bvpimg:state"], round(p["bvpimg:scale"], 4)) for key, p in screens.items()} == {
        ("bvpimg:screen_demo_a", 0.5): (2, 0.1125), ("bvpimg:screen_second_a", 2.5): (1, 0.1125), ("bvpimg:screen_demo_a", 20.5): (1, 1)}


def test_the_monitor_works_after_the_world_is_reopened(tmp_path):
    steps = place_monitor(A) + [{"reload": 0}, {"settle": 3}, {"entities": "after"}, {"answers": [0]}, {"useBlock": A}, {"settle": 3},
                                {"entities": "playing"}, {"powerBlock": [*A, 15, 0]}, {"settle": 120}, {"entities": "still"}]
    out = run(tmp_path, steps)
    assert tagged(out, "after")[0]["props"]["bvpimg:state"] == 2
    [screen] = tagged(out, "playing")
    assert screen["props"]["bvpimg:state"] == 1 and screen["props"]["bvpimg:scale"] == pytest.approx(0.1125)
    # 見回りが、モニターのブロックを「スクリーンが無くなった」と間違えない
    assert len(tagged(out, "still")) == 1
