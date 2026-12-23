"""スクリーンの演出と連動 (レッドストーン・光・粒・位置のある音・時刻の出来事・知らせ) と、端末・遅れに合わせた再生の結合テスト。

main.js をモックの Minecraft で動かす (Node.js が必要)。計算だけの部分は tests/js/*_test.mjs で確かめる。
実機 (Minecraft) では確かめていない (docs/TESTING.md)。
"""
import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_playback_control import drive, reference_frames, scene  # noqa: E402,F401 (scene はフィクスチャ)
from test_screen_block import (  # noqa: E402
    BLOCK, IDLE_REMOVE, REMOVE, assert_texts_are_translated, choose_video, messages_with, screen_cells, screen_record, shown_board,
    world_of,
)
from test_screen_commands import READY, cmd  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

EFFECTS = REMOVE + 1
FINISHED = {"runUntil": "bvp.screen.finished", "max": 800}
# 演出と連動のフォームの並び: レッドストーン (off・follow・toggle)・光・粒 (none・sparkle・smoke・bubble)・位置のある音
FOLLOW, TOGGLE = 1, 2
AT_SCREEN = f"execute positioned {BLOCK['x']} {BLOCK['y']} {BLOCK['z']} run "


def effects(redstone=FOLLOW, ambient=False, particles=0, spatial=False):
    return {"useScreen": BLOCK, "ui": [{"selection": EFFECTS}, {"formValues": [redstone, ambient, particles, spatial]}]}


def power(level, previous):
    return {"power": BLOCK, "level": level, "previous": previous}


def state(out, label):
    return screen_record(out, label)["state"]


def events(out, *types):
    """ほかのアドオンへ送った知らせ (types があれば、その種類だけ)。"""
    assert all(event_id == "badapple:event" for _, event_id, _ in out["scriptEvents"])
    sent = [json.loads(message) for _, _, message in out["scriptEvents"]]
    return [e for e in sent if not types or e["type"] in types]


# --- 設定の画面 ---

def test_the_effects_form_saves_the_choices_and_shows_them_again(scene, tmp_path):
    path, _ = scene
    steps = READY + [effects(TOGGLE, True, 2, True), {"dp": "set"},
                     {"useScreen": BLOCK, "ui": [{"selection": EFFECTS}]}, {"dp": "same"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    record = screen_record(out, "set")
    assert (record["redstone"], record["ambient"], record["particles"], record["spatial"]) == ("toggle", True, "smoke", True)
    # 変えた 4 つを、その人に知らせる
    assert len(messages_with(out, "bvp.screen.effect_set")) == 4
    form = out["forms"][-1]
    assert [d["defaultValueIndex"] for d in form["dropdowns"]] == [2, 2]
    assert [t["defaultValue"] for t in form["toggles"]] == [True, True]
    assert_texts_are_translated(out)


def test_the_effects_button_is_last_so_the_old_buttons_keep_their_places(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [{"placeScreen": BLOCK}, {"useScreen": BLOCK, "ui": []}] + READY[1:]
                + [{"useScreen": BLOCK, "ui": []}])
    assert out["errors"] == []
    menus = [f["buttons"] for f in out["forms"] if "bvp.screen.title" in json.dumps(f["title"])]
    for buttons, remove in ((menus[0], IDLE_REMOVE), (menus[-1], REMOVE)):
        assert "bvp.screen.remove" in json.dumps(buttons[remove]) and "bvp.screen.effects" in json.dumps(buttons[remove + 1])
        assert len(buttons) == remove + 2


# --- レッドストーン ---

def test_a_new_screen_follows_the_redstone_signal(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screen", "1", "pause"), {"run": 3}, power(15, 0), {"run": 3}, {"dp": "on"}, power(12, 15), {"run": 2},
                     power(0, 12), {"run": 3}, {"dp": "off"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert state(out, "on") == "playing" and state(out, "off") == "paused"


def test_a_screen_placed_by_an_older_version_ignores_the_signal(scene, tmp_path):
    path, _ = scene
    placed = drive(tmp_path / "old", {"a": path}, READY + [cmd("screen", "1", "pause"), {"run": 3}, {"dp": "old"}])["dps"]["old"]
    record = json.loads(placed["badapple:screen.s1"])
    for key in ("redstone", "ambient", "particles", "spatial", "signal", "cues", "lights"):
        record.pop(key)
    steps = [{"setBlock": {**BLOCK, "id": "badapple:video_screen"}},
             {"setDp": {"badapple:screens": placed["badapple:screens"], "badapple:screen.s1": json.dumps(record)}},
             {"worldLoad": True}, {"run": 200}, power(15, 0), {"run": 3}, {"dp": "after"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert state(out, "after") == "paused"
    assert screen_record(out, "after")["media"] == "a"


# --- 光と粒 ---

def test_the_light_follows_the_picture_and_is_cleared_when_it_pauses(scene, tmp_path):
    path, _ = scene
    steps = READY + [effects(ambient=True), {"run": 25}, {"world": "playing"}, {"dp": "playing"}, cmd("screen", "1", "pause"), {"run": 3},
                     {"world": "paused"}, {"dp": "paused"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    lights = {p: b for p, b in world_of(out, "playing").items() if b.startswith("minecraft:light_block_")}
    # 画面 (z = 90) の手前 (見る人の側) の 1 列だけ
    assert lights and {z for _, _, z in lights} == {91}
    assert sorted(map(list, lights)) == sorted(screen_record(out, "playing")["lights"])
    glow = [p for p in out["particleLog"] if p["effectName"] == "badapple:ambient_glow"]
    assert glow and all(len(p["variables"]["variable.color"]) == 3 for p in glow)
    assert not [b for b in world_of(out, "paused").values() if b.startswith("minecraft:light_block_")]
    assert screen_record(out, "paused")["lights"] == []


def test_the_light_has_the_colour_of_the_frame(scene, tmp_path):
    path, data = scene
    from mvcodec.color import BLOCK_SIDE_RGB

    steps = READY + [effects(ambient=True), {"runUntil": "bvp.screen.finished", "max": 800}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    last = [p for p in out["particleLog"] if p["effectName"] == "badapple:ambient_glow"][-1]["variables"]["variable.color"]
    colors = [BLOCK_SIDE_RGB[b] for b in reference_frames(data)[-1]]
    # screen_effects.js の averageColor と同じ重み (鮮やかなブロックを重く、2 乗の平均)
    weights = [0.1 + (max(c) - min(c)) / 255 for c in colors]
    mean = [(sum(w * c[i] ** 2 for w, c in zip(weights, colors)) / sum(weights)) ** 0.5 / 255 for i in range(3)]
    assert last == pytest.approx(mean, abs=0.04)


def test_the_chosen_particles_appear_while_the_video_plays(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, READY + [effects(particles=3), {"run": 25}])
    assert out["errors"] == []
    assert {p["effectName"] for p in out["particleLog"]} == {"badapple:fx_bubble"}


# --- 位置のある音 ---

def test_spatial_sound_plays_at_the_screen_and_is_stopped_by_its_own_name(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screen", "1", "stop"), effects(spatial=True), cmd("screen", "1", "play"), {"run": 60},
                     cmd("screen", "1", "pause"), {"run": 3}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    spatial = [s for s in out["soundPlaces"] if s["id"].endswith(".pos")]
    # 画面 (24×16、x は -12〜11、y は 65〜80、z = 90) の真ん中。音量は、位置の無い音と同じ (画面からの距離で小さくする)
    assert spatial == [{"to": "player", "id": "badapple.a.chunk_0.pos", "location": {"x": 0, "y": 73, "z": 90.5}}]
    flat = drive(tmp_path / "flat", {"a": path}, [s for s in steps if s != effects(spatial=True)])
    volume = {v["id"]: v["volume"] for run in (out, flat) for v in run["soundVolumes"]}
    assert volume["badapple.a.chunk_0.pos"] == volume["badapple.a.chunk_0"] > 0
    assert "Steve: stopsound @s badapple.a.chunk_0.pos" in out["commands"]


@pytest.mark.parametrize("ticks,heard", [(10, 1), (60, 0)])
def test_someone_who_walks_up_hears_the_sound_only_at_the_start_of_a_part(scene, tmp_path, ticks, heard):
    """途中から鳴らす API が無いので、音の区切りの始まりの 1 秒のうちに来た人にだけ鳴らす (遅れて鳴ると映像とずれる)。"""
    path, _ = scene
    steps = READY + [cmd("screen", "1", "stop"), {"x": 300}, cmd("screen", "1", "play"), {"run": ticks}, {"x": 0}, {"run": 40}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert out["sounds"].count("badapple.a.chunk_0") == heard


# --- 時刻の出来事 ---

def test_a_cue_runs_once_in_every_lap(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screenset", "1", "cue", "2.5 say half"), cmd("screenset", "1", "cue", "7.4 /say end"), cmd("screenset", "1", "loop", "on"),
                     {"run": 330}, {"dp": "after"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    said = [c.removeprefix(AT_SCREEN) for c in out["commands"] if c.startswith(AT_SCREEN)]
    assert said == ["say half", "say end", "say half", "say end"]
    assert screen_record(out, "after")["cues"] == [[2.5, "say half"], [7.4, "say end"]]
    assert [(e["index"], e["at"]) for e in events(out, "cue")] == [(0, 2.5), (1, 7.4)] * 2


def test_sync_does_not_run_a_cue_twice(scene, tmp_path):
    # /sync は音の区切りの頭まで戻す。戻った所から今までの出来事が、もう一度実行されていた (#253)
    path, _ = scene
    steps = [{"clock": 50}] + READY + [cmd("screenset", "1", "cue", "1 say once"), cmd("screenset", "1", "cue", "6 say later"),
                                       {"runUntil": "say once", "max": 1}, {"run": 60}, cmd("sync"), FINISHED, {"run": 3}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert messages_with(out, "bvp.sync_done")
    assert [e["index"] for e in events(out, "cue")] == [0, 1]


def test_cues_are_listed_removed_and_checked(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screen", "1", "cues"), cmd("screenset", "1", "cue", "3 say b"), cmd("screenset", "1", "cue", "1 say a"),
                     cmd("screen", "1", "cues"), cmd("screen", "1", "cuedel", "1"), {"run": 2}, {"dp": "one"},
                     cmd("screen", "1", "cuedel", "9"), cmd("screenset", "1", "cue", "soon say no"), cmd("screen", "1", "cueclear"), {"run": 2},
                     {"dp": "none"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert messages_with(out, "bvp.screen.cue_empty") and len(messages_with(out, "bvp.screen.cue_added")) == 2
    assert "1. 1 say a, 2. 3 say b" in messages_with(out, "bvp.screen.cue_list")[0]
    assert screen_record(out, "one")["cues"] == [[3, "say b"]] and screen_record(out, "none")["cues"] == []
    assert messages_with(out, "bvp.screen.error.cue_bad_index") and messages_with(out, "bvp.screen.error.invalid_cue")
    assert_texts_are_translated(out)


def test_a_failing_cue_tells_the_owner_once_and_the_video_goes_on(scene, tmp_path):
    path, data = scene
    steps = READY + [{"failCommands": [AT_SCREEN + "nonsense"]}, cmd("screenset", "1", "cue", "1 nonsense"),
                     cmd("screenset", "1", "cue", "2 nonsense"), FINISHED, {"run": 3}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert len(messages_with(out, "bvp.screen.cue_failed")) == 1
    assert shown_board(world_of(out), screen_cells(BLOCK, "north", data["width"], data["height"])) == reference_frames(data)[-1]


def test_effects_can_be_set_by_command(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screenset", "1", "redstone", "toggle"), cmd("screenset", "1", "ambient", "on"), cmd("screenset", "1", "particles", "sparkle"),
                     cmd("screenset", "1", "spatial", "on"), {"run": 2}, {"dp": "on"}, cmd("screenset", "1", "ambient", "off"),
                     cmd("screenset", "1", "particles", "fire"), cmd("screenset", "1", "spatial", "maybe"), {"run": 2}, {"dp": "off"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    on, off = screen_record(out, "on"), screen_record(out, "off")
    assert (on["redstone"], on["ambient"], on["particles"], on["spatial"]) == ("toggle", True, "sparkle", True)
    assert (off["ambient"], off["particles"], off["spatial"]) == (False, "sparkle", True)
    assert len(messages_with(out, "bvp.screen.error.invalid_effect")) == 1
    assert len(messages_with(out, "bvp.screen.command_usage")) == 1


# --- ほかのアドオンへの知らせ ---

def test_other_add_ons_hear_what_the_screen_does(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screen", "1", "pause"), {"run": 3}, cmd("screen", "1", "play"), FINISHED, {"run": 2}, {"breakScreen": BLOCK}, {"run": 3}]
    out = drive(tmp_path / "addon", {"a": path}, steps, subtitles={"a": [(1000, 2000, "hello"), (3000, 3500, "bye")]})
    assert out["errors"] == []
    heard = events(out)
    assert [e["type"] for e in heard if e["type"] != "subtitle"] == ["play", "pause", "play", "ended", "removed"]
    assert all(e["v"] == 1 and e["screen"] == 1 and e["video"] == "a" for e in heard)
    assert [e["text"] for e in events(out, "subtitle")] == ["hello", "", "bye", ""]


# --- 端末と遅れに合わせる ---

def counted(work):
    """描いたコマの数を数える (main.js の applyFrameJob の呼び出し)。"""
    text = (work / "main.js").read_text(encoding="utf-8")
    line = "      this.frameIterator = this.applyFrameJob(this.currentFrame);\n"
    assert text.count(line) == 1
    text = text.replace(line, line + "      (globalThis.__bvpProbe ??= []).push(this.currentFrame);\n")
    (work / "main.js").write_text(text, encoding="utf-8")


def play_on(tmp_path, scene, name, *before, after=()):
    path, data = scene
    out = drive(tmp_path / name, {"a": path}, [{"clock": 50}, *before] + READY + [{"tickMark": "start"}, FINISHED, {"tickMark": "end"}, {"run": 3}, *after],
                prepare=counted)
    assert out["errors"] == []
    assert shown_board(world_of(out), screen_cells(BLOCK, "north", data["width"], data["height"])) == reference_frames(data)[-1]
    return out


def test_a_weak_device_nearby_gets_fewer_redraws_of_the_same_video(scene, tmp_path):
    everyone = play_on(tmp_path, scene, "strong", {"memoryTier": 4})
    weak = play_on(tmp_path, scene, "weak", {"memoryTier": 0})
    off = play_on(tmp_path, scene, "off", {"memoryTier": 0}, cmd("quality", "off"))
    assert len(everyone["probe"]) == 75 == len(off["probe"])
    # 10 fps の動画が 5 fps になる。長さと音は同じ
    assert 36 <= len(weak["probe"]) <= 40
    assert abs((weak["tickMarks"]["end"] - weak["tickMarks"]["start"]) - (everyone["tickMarks"]["end"] - everyone["tickMarks"]["start"])) <= 4
    assert weak["sounds"] == everyone["sounds"]


def test_a_weak_device_far_away_changes_nothing(scene, tmp_path):
    out = play_on(tmp_path, scene, "far", {"secondPlayer": "join"}, {"memoryTier": 4}, {"memoryTier": 0, "by": 2})
    assert len(out["probe"]) == 75


def test_the_picture_keeps_up_with_the_real_time_when_the_server_is_slow(scene, tmp_path):
    slow = play_on(tmp_path, scene, "slow", {"clock": 100})
    # 1 tick が 100 ミリ秒 (10 TPS)。7.5 秒の動画は約 75 tick で終わる
    assert 70 <= slow["tickMarks"]["end"] - slow["tickMarks"]["start"] <= 85
    off = play_on(tmp_path, scene, "off", {"clock": 100}, cmd("quality", "off"))
    assert off["tickMarks"]["end"] - off["tickMarks"]["start"] >= 140


def test_quality_is_saved_and_bad_words_are_told(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [cmd("quality", "low"), {"run": 2}, {"dp": "low"}, cmd("quality", "best"), {"run": 2}, {"dp": "same"},
                                                  cmd("quality"), {"run": 2}])
    assert out["errors"] == []
    assert out["dps"]["low"]["badapple:quality"] == "low" == out["dps"]["same"]["badapple:quality"]
    assert len(messages_with(out, "bvp.quality_set")) == 1 and len(messages_with(out, "bvp.quality_usage")) == 2
    assert_texts_are_translated(out)


def test_sync_reports_the_delay_and_plays_the_sound_again(scene, tmp_path):
    path, _ = scene
    steps = [{"clock": 100}] + READY + [{"run": 30}, cmd("sync"), {"run": 3}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    message = messages_with(out, "bvp.sync_done")
    assert len(message) == 1 and '"10.0"' in message[0]
    assert out["sounds"].count("badapple.a.chunk_0") == 2
    assert "Steve: stopsound @s badapple.a.chunk_0" in out["commands"]
    assert_texts_are_translated(out)
