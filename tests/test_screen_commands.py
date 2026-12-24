"""スクリーンをコマンドで操作する (/<接頭辞>:screen <対象> <操作> [値])。モックの Minecraft、Node が要る。

地図を作る人が、コマンドブロックとレッドストーンからスクリーンブロックを動かす。動画の終わりはスコアボードと、登録した
コマンド (onend) で地図に知らせる (docs/superpowers/specs/2026-11-29-screen-commands-design.md)。
"""
import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_playback_control import drive, scene  # noqa: E402,F401 (scene はフィクスチャ)
from test_screen_block import BLOCK, choose_video, messages_with, screen_record  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

OTHER = {"x": 40, "y": 64, "z": 90}
READY = [{"placeScreen": BLOCK}, {"useScreen": BLOCK, "ui": choose_video()}, {"runUntil": "bvp.screen.playing", "max": 200}]


def cmd(name, *args, **extra):
    """/badapple:<name> <args> (screen・screennear・screenall・screenset)。数はゲームと同じく数の型で渡る。"""
    return {"command": f"badapple:{name}", "args": list(args), **extra}


def syntax_errors(out):
    return [e for e in out["errors"] if "Syntax error" in e]


def state_of(out, label, screen_id="s1"):
    return screen_record(out, label, screen_id)["state"]


def test_pause_play_and_stop_by_number(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screen", "1", "pause"), {"run": 3}, {"dp": "paused"}, cmd("screen", "1", "play"), {"run": 3}, {"dp": "playing"},
                     cmd("screen", "1", "stop"), {"run": 3}, {"dp": "stopped"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert [state_of(out, k) for k in ("paused", "playing", "stopped")] == ["paused", "playing", "stopped"]


def test_near_from_a_command_block_picks_the_closest_screen(scene, tmp_path):
    path, _ = scene
    steps = [{"x": 20}, {"placeScreen": BLOCK}, {"placeScreen": OTHER},
             {"useScreen": BLOCK, "ui": choose_video()}, {"runUntil": "bvp.screen.playing", "max": 200},
             {"useScreen": OTHER, "ui": choose_video()}, {"runUntil": "bvp.screen.playing", "max": 200, "count": 2},
             cmd("screennear", "pause", fromBlock={"x": 38, "y": 64, "z": 92}), {"run": 3}, {"dp": "after"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert state_of(out, "after", "s1") == "playing" and state_of(out, "after", "s2") == "paused"


def test_all_stops_every_screen(scene, tmp_path):
    path, _ = scene
    steps = [{"x": 20}, {"placeScreen": BLOCK}, {"placeScreen": OTHER},
             {"useScreen": BLOCK, "ui": choose_video()}, {"runUntil": "bvp.screen.playing", "max": 200},
             {"useScreen": OTHER, "ui": choose_video()}, {"runUntil": "bvp.screen.playing", "max": 200, "count": 2},
             cmd("screenall", "stop"), {"run": 3}, {"dp": "after"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert state_of(out, "after", "s1") == "stopped" and state_of(out, "after", "s2") == "stopped"


def test_an_unknown_screen_is_refused_without_errors(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screen", "9", "play"), {"run": 2}, cmd("screennear", "play", fromBlock={"x": 0, "y": 200, "z": 90}),
                     cmd("screen", "9", "play", fromBlock={"x": 0, "y": 64, "z": 95}), {"run": 2}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    # プレイヤーには断りの文。コマンドブロックからは Content Log (console.warn) だけ
    assert len(messages_with(out, "bvp.screen.error.no_screen")) == 1
    assert any("no_screen" in w for w in out["warnings"])


def test_values_reach_the_screen(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screen", "1", "volume", "50"), cmd("screenset", "1", "loop", "on"), {"run": 2}, {"dp": "a"},
                     cmd("screen", "1", "loop"), cmd("screen", "1", "seek", "1.5"), {"run": 3}, {"dp": "b"},
                     cmd("screenset", "1", "select", "a"), {"runUntil": "bvp.screen.ready", "count": 2, "max": 300}, {"dp": "c"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    a, b = screen_record(out, "a"), screen_record(out, "b")
    assert a["volume"] == pytest.approx(0.5) and a["loop"] is True
    assert b["loop"] is False and b["at"] == pytest.approx(1.5, abs=0.2)
    assert screen_record(out, "c")["media"] == "a"


def test_onend_is_stored_limited_and_cleared(scene, tmp_path):
    path, _ = scene
    steps = READY + [cmd("screenset", "1", "onend", "say done"), {"run": 2}, {"dp": "set"},
                     cmd("screenset", "1", "onend", "x" * 257), {"run": 2}, {"dp": "long"},
                     cmd("screenset", "1", "onend", "clear"), {"run": 2}, {"dp": "cleared"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert screen_record(out, "set")["onend"] == "say done"
    assert screen_record(out, "long")["onend"] == "say done"
    assert messages_with(out, "bvp.screen.error.on_end_too_long")
    assert screen_record(out, "cleared")["onend"] is None
    assert messages_with(out, "bvp.screen.onend_set") and messages_with(out, "bvp.screen.onend_cleared")


def test_info_tells_the_player(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, READY + [cmd("screen", "1", "info"), {"run": 2}])
    assert out["errors"] == []
    assert messages_with(out, "bvp.screen.info")


def test_bad_words_are_refused(scene, tmp_path):
    """知らない操作・省いた操作・数でない番号は、ゲームの入力の段階で構文エラー。型の合う値で意味の無いものは使い方の知らせ。"""
    path, _ = scene
    for i, args in enumerate([("screen", "1", "dance"), ("screen", "1"), ("screen", "near", "play"), ("screen", "1", "seek", "soon"),
                              ("screenset", "1", "select")]):
        out = drive(tmp_path / f"bad{i}", {"a": path}, READY + [cmd(*args)])
        assert syntax_errors(out), args
    out = drive(tmp_path / "usage", {"a": path}, READY + [cmd("screenset", "1", "loop", "maybe"), cmd("screen", "1", "listplay", "2.5"), {"run": 2}])
    assert out["errors"] == []
    assert len(messages_with(out, "bvp.screen.command_usage")) == 2


def test_numbers_are_typed(scene, tmp_path):
    """数だけの語は数の型で受ける (実機 1.26.65 では String の引数に入れると構文エラーだった)。volume 50.0 は 50。
    onend の引用符の中の数はそのまま。"""
    path, _ = scene
    steps = READY + [cmd("screen", "1", "volume", "50.0"), cmd("screen", "1", "seek", "1"), {"run": 3}, {"dp": "a"},
                     cmd("screenset", "1", "onend", "say 10"), {"run": 2}, {"dp": "b"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert screen_record(out, "a")["volume"] == pytest.approx(0.5)
    assert screen_record(out, "b")["onend"] == "say 10"


def test_screen_zero_and_a_missing_screen_are_told(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, READY + [cmd("screen", "0", "play"), cmd("screen", "99", "play"), {"run": 2}])
    assert out["errors"] == []
    assert len(messages_with(out, "bvp.screen.error.no_screen")) == 2


def test_scriptevent_works_like_the_command(scene, tmp_path):
    """旧版向けの出力には独自のコマンドが無いので、/scriptevent <接頭辞>:screen でも同じに使える。"""
    path, _ = scene
    steps = READY + [{"event": "badapple:screen", "message": "1 pause"}, {"run": 3}, {"dp": "paused"},
                     {"event": "badapple:screen", "message": '1 onend "say hi there"'}, {"run": 2}, {"dp": "onend"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert state_of(out, "paused") == "paused"
    assert screen_record(out, "onend")["onend"] == "say hi there"


def test_scriptevent_takes_the_joined_list_words(scene, tmp_path):
    """使い方の知らせは新しいコマンドの書き方 (listadd・listplay) なので、/scriptevent でも同じ語が使える (list add も今までどおり)。"""
    path, _ = scene
    steps = READY + [{"event": "badapple:screen", "message": "1 listadd a"}, {"event": "badapple:screen", "message": "1 list add a"},
                     {"run": 2}, {"dp": "added"}, {"event": "badapple:screen", "message": "1 listclear"}, {"run": 2}, {"dp": "cleared"}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert screen_record(out, "added")["list"] == ["a", "a"]
    assert screen_record(out, "cleared")["list"] == []


def test_the_screen_command_is_registered(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, [])
    commands = {c["name"]: c for c in out["customCommands"]}
    def types(name):
        c = commands[f"badapple:{name}"]
        assert c["cheatsRequired"] is False and c["permissionLevel"] == 1
        return ([p["type"] for p in c.get("mandatoryParameters", [])], [p["type"] for p in c.get("optionalParameters", [])])

    # 数は数の型 (String の引数に数だけを入れると、実機 1.26.65 では構文エラー)
    assert types("screen") == (["Integer", "Enum"], ["Float"])
    assert types("screennear") == (["Enum"], ["Float"])
    assert types("screenall") == (["Enum"], ["Float"])
    assert types("screenset") == (["Integer", "Enum", "String"], [])
    assert out["customEnums"]["badapple:screen_action"] == [
        "play", "pause", "stop", "info", "next", "prev", "loop", "seek", "volume", "list", "listplay", "listremove", "listclear",
        "cues", "cuedel", "cueclear"]
    assert out["customEnums"]["badapple:screen_set_action"] == [
        "select", "listadd", "onend", "loop", "cue", "redstone", "ambient", "particles", "spatial"]


# --- スコアボードと、終わったときのコマンド (動画は 7.5 秒 = 150 tick) ---

def score(out, objective, name="screen1"):
    return out["scores"].get(objective, {}).get(name)


def test_the_state_is_written_to_the_scoreboard(scene, tmp_path):
    path, _ = scene
    steps = READY + [{"run": 2}, {"mark": "x"}]
    playing = drive(tmp_path / "a", {"a": path}, steps)
    assert playing["errors"] == []
    assert score(playing, "badapple_screen") == 1
    paused = drive(tmp_path / "b", {"a": path}, READY + [cmd("screen", "1", "pause"), {"run": 2}])
    assert score(paused, "badapple_screen") == 2
    stopped = drive(tmp_path / "c", {"a": path}, READY + [cmd("screen", "1", "stop"), {"run": 2}])
    assert score(stopped, "badapple_screen") == 3


def test_every_end_is_counted_and_runs_the_on_end_command(scene, tmp_path):
    path, _ = scene
    setblock = "setblock 5 64 95 minecraft:redstone_block"
    setblock = f"execute positioned {BLOCK['x']} {BLOCK['y']} {BLOCK['z']} run {setblock}"
    once = drive(tmp_path / "a", {"a": path}, READY + [cmd("screenset", "1", "onend", "setblock 5 64 95 minecraft:redstone_block"),
                                                      {"runUntil": "bvp.screen.finished", "max": 600}, {"run": 3}])
    assert once["errors"] == []
    assert score(once, "badapple_ends") == 1
    assert once["commands"].count(setblock) == 1
    looped = drive(tmp_path / "b", {"a": path}, READY + [cmd("screenset", "1", "onend", "/setblock 5 64 95 minecraft:redstone_block"),
                                                        cmd("screenset", "1", "loop", "on"), {"run": 400}])
    assert looped["errors"] == []
    assert score(looped, "badapple_ends") == 2
    assert looped["commands"].count(setblock) == 2
    assert score(looped, "badapple_screen") == 1


def test_a_failing_on_end_command_keeps_playing_and_is_told_once(scene, tmp_path):
    path, _ = scene
    steps = READY + [{"failCommands": [f"execute positioned {BLOCK['x']} {BLOCK['y']} {BLOCK['z']} run nonsense"]}, cmd("screenset", "1", "onend", "nonsense here"), cmd("screenset", "1", "loop", "on"), {"run": 400}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert score(out, "badapple_ends") == 2
    assert len(messages_with(out, "bvp.screen.onend_failed")) == 1
    assert any("nonsense" in w for w in out["warnings"])


def test_removing_the_screen_clears_its_scores(scene, tmp_path):
    path, _ = scene
    finished = READY + [{"runUntil": "bvp.screen.finished", "max": 600}, {"run": 5}]
    kept = drive(tmp_path / "kept", {"a": path}, finished)
    assert score(kept, "badapple_screen") == 2 and score(kept, "badapple_ends") == 1
    out = drive(tmp_path / "addon", {"a": path}, finished + [{"breakScreen": BLOCK}, {"run": 5}])
    assert out["errors"] == []
    assert score(out, "badapple_screen") is None and score(out, "badapple_ends") is None


# --- プレイリスト (動画は 2 本、どちらも 7.5 秒 = 150 tick) ---
def two(path):
    return {"a": path, "b": path}


LISTED = READY + [cmd("screenset", "1", "listadd", "a"), cmd("screenset", "1", "listadd", "b"), {"run": 2}]


def test_a_playlist_plays_on_and_counts_its_item(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", two(path), LISTED + [cmd("screen", "1", "listplay"), {"run": 3}, {"dp": "first"},
                                                         {"run": 200}, {"dp": "second"}])
    assert out["errors"] == []
    first, second = screen_record(out, "first"), screen_record(out, "second")
    assert (first["media"], first["item"], first["list"]) == ("a", 0, ["a", "b"])
    assert (second["media"], second["item"], second["state"]) == ("b", 1, "playing")
    assert score(out, "badapple_item") == 2
    assert score(out, "badapple_screen") == 1
    states = [value for objective, name, value in out["scoreWrites"] if objective == "badapple_screen"]
    assert 3 not in states[states.index(1):], states
    assert messages_with(out, "bvp.screen.list_playing")


def test_next_and_prev_move_along_the_playlist(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", two(path), LISTED + [cmd("screen", "1", "next"), {"run": 3}, cmd("screen", "1", "listplay"), {"run": 3},
                                                         cmd("screen", "1", "next"), {"run": 3}, {"dp": "next"},
                                                         cmd("screen", "1", "prev"), {"run": 3}, {"dp": "prev"}])
    assert out["errors"] == []
    assert messages_with(out, "bvp.screen.error.not_in_playlist")
    assert screen_record(out, "next")["item"] == 1
    assert screen_record(out, "prev")["item"] == 0


def test_the_playlist_can_be_shown_edited_and_refuses_bad_input(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", two(path), READY + [cmd("screen", "1", "list"), {"run": 2},
                                                        cmd("screenset", "1", "listadd", "nothere"), cmd("screenset", "1", "listadd", "a"),
                                                        cmd("screenset", "1", "listadd", "b"), {"run": 2}, cmd("screen", "1", "list"),
                                                        cmd("screen", "1", "listremove", "9"), cmd("screen", "1", "listremove", "1"), {"run": 2},
                                                        {"dp": "removed"}, cmd("screen", "1", "listclear"), {"run": 2}, {"dp": "cleared"},
                                                        cmd("screen", "1", "listremove", "2.5"), {"run": 2}])
    assert out["errors"] == []
    assert messages_with(out, "bvp.screen.list_empty")
    assert messages_with(out, "bvp.screen.list_show")
    assert messages_with(out, "bvp.screen.error.no_media")
    assert messages_with(out, "bvp.screen.error.playlist_bad_index")
    assert screen_record(out, "removed")["list"] == ["b"]
    assert screen_record(out, "cleared")["list"] == []
    assert messages_with(out, "bvp.screen.command_usage")


def test_a_video_gone_from_the_add_on_is_skipped_and_told_once(scene, tmp_path):
    path, _ = scene
    first = drive(tmp_path / "a", two(path), LISTED + [{"dp": "listed"}])
    record = screen_record(first, "listed")
    record["list"] = ["gone", "b"]
    steps = LISTED + [{"setDp": {"badapple:screen.s1": json.dumps(record)}}, {"restart": True}, {"worldLoad": True},
                      cmd("screen", "1", "listplay"), {"run": 5}, {"dp": "after"}]
    out = drive(tmp_path / "b", two(path), steps)
    assert screen_record(out, "after")["media"] == "b"
    assert len(messages_with(out, "bvp.screen.skipped")) == 1
    assert any("gone" in w for w in out["warnings"])


def test_breaking_the_screen_clears_its_item_score(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", two(path), LISTED + [cmd("screen", "1", "listplay"), {"run": 3}, {"breakScreen": BLOCK}, {"run": 5}])
    assert ["badapple_item", "screen1", 1] in out["scoreWrites"]
    assert "screen1" not in out["scores"].get("badapple_item", {})


def test_list_play_takes_a_number_as_its_own_word(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", two(path), LISTED + [cmd("screen", "1", "listplay", "2"), {"run": 5}, {"dp": "second"}])
    assert out["errors"] == []
    assert screen_record(out, "second")["item"] == 1


def test_changing_the_size_keeps_the_screen_in_its_playlist(scene, tmp_path):
    path, _ = scene
    settings = 7  # 並びから再生中 (2 本): 一時停止・停止・前へ・次へ・シーク・動画を選ぶ・プレイリスト・設定・取り外す
    steps = LISTED + [cmd("screen", "1", "listplay"), {"runUntil": "bvp.screen.list_playing", "max": 200},
                      {"useScreen": BLOCK, "ui": [{"selection": settings}, {"formValues": [100, False, 1]}]},
                      {"runUntil": "bvp.screen.scale_set", "max": 300}, {"run": 2}, {"dp": "bigger"}]
    out = drive(tmp_path / "addon", two(path), steps)
    assert out["errors"] == []
    bigger = screen_record(out, "bigger")
    assert (bigger["scale"], bigger["item"]) == (2, 0)


def test_the_usage_in_the_content_log_shows_the_new_commands(scene, tmp_path):
    """コマンドブロックから打った使い方の誤りは Content Log に出る。そこも今の書き方 (screenset など) で知らせる。"""
    path, _ = scene
    out = drive(tmp_path / "addon", {"a": path}, READY + [cmd("screen", "1", "listremove", fromBlock={"x": 0, "y": 64, "z": 95}),
                                                         {"run": 2}])
    assert out["errors"] == []
    usage = [w for w in out["warnings"] if "screen command" in w]
    assert usage and "screenset" in usage[0] and "listplay" in usage[0] and "near|all" not in usage[0]


def test_loop_takes_1_and_0(scene, tmp_path):
    """screen の引数は数なので、loop の後に 1 (オン)・0 (オフ) と打てる。前はどちらも使い方が出るだけだった。
    同じ数を 2 回打っても切り替わらない。ほかの数は今までどおり使い方を出す。"""
    path, _ = scene
    steps = READY + [cmd("screen", "1", "loop", "1"), {"run": 2}, cmd("screen", "1", "loop", "1"), {"run": 2}, {"dp": "on"},
                     cmd("screenall", "loop", "0"), {"run": 2}, {"dp": "off"}, cmd("screen", "1", "loop", "2"), {"run": 2}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == []
    assert screen_record(out, "on", "s1")["loop"] is True and screen_record(out, "off", "s1")["loop"] is False
    assert len(messages_with(out, "bvp.screen.command_usage")) == 1
