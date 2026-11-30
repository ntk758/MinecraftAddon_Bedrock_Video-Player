"""スクリーンブロックのプレイリストの画面 (screen_ui.js)。動画は 2 本 (a・b)。"""
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_playback_control import drive, scene  # noqa: E402,F401 (scene はフィクスチャ)
from test_screen_block import (  # noqa: E402
    BLOCK, IDLE_PLAYLIST, assert_texts_are_translated, messages_with, screen_record,
)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

# プレイリストの画面のボタン: 並びが空なら [動画を足す]。空でなければ [最初から再生, 動画を足す, 1 本目, 2 本目, …, 全部消す]
EMPTY_ADD = 0
PLAY_ALL, ADD, FIRST_ITEM = 0, 1, 2
# 1 本の画面: [ここから再生, 上へ (最初でないとき), 下へ (最後でないとき), 外す]
# 並びから再生しているときの操作画面: [一時停止, 停止, 前へ, 次へ, …]
PREV, NEXT = 2, 3


def two(path):
    return {"a": path, "b": path}


ADD_A_AND_B = [
    {"placeScreen": BLOCK},
    {"useScreen": BLOCK, "ui": [{"selection": IDLE_PLAYLIST}, {"selection": EMPTY_ADD}, {"selection": 0}]}, {"run": 2},
    {"useScreen": BLOCK, "ui": [{"selection": IDLE_PLAYLIST}, {"selection": ADD}, {"selection": 1}]}, {"run": 2},
    {"dp": "listed"},
]
PLAY_ALL_STEPS = [{"useScreen": BLOCK, "ui": [{"selection": IDLE_PLAYLIST}, {"selection": PLAY_ALL}]},
                  {"runUntil": "bvp.screen.list_playing", "max": 200}, {"run": 2}, {"dp": "playing"}]


def test_videos_are_added_from_the_library_and_the_list_plays(scene, tmp_path):
    path, _ = scene
    out = drive(tmp_path / "addon", two(path), ADD_A_AND_B + PLAY_ALL_STEPS)
    assert out["errors"] == []
    assert screen_record(out, "listed")["list"] == ["a", "b"]
    assert screen_record(out, "listed")["media"] is None
    playing = screen_record(out, "playing")
    assert (playing["media"], playing["item"], playing["state"]) == ("a", 0, "playing")
    assert messages_with(out, "bvp.screen.list_added")
    assert_texts_are_translated(out)


def test_next_and_previous_appear_while_playing_the_list(scene, tmp_path):
    path, _ = scene
    steps = ADD_A_AND_B + PLAY_ALL_STEPS + [
        {"useScreen": BLOCK, "ui": [{"selection": NEXT}]}, {"runUntil": "bvp.screen.list_playing", "count": 2, "max": 200},
        {"run": 2}, {"dp": "next"},
        {"useScreen": BLOCK, "ui": [{"selection": PREV}]}, {"runUntil": "bvp.screen.list_playing", "count": 3, "max": 200},
        {"run": 2}, {"dp": "prev"},
    ]
    out = drive(tmp_path / "addon", two(path), steps)
    assert out["errors"] == []
    assert screen_record(out, "next")["item"] == 1
    assert screen_record(out, "prev")["item"] == 0
    assert_texts_are_translated(out)


def test_items_move_and_go_and_the_list_can_be_cleared(scene, tmp_path):
    path, _ = scene
    second = FIRST_ITEM + 1
    # 2 本目 (最後) の画面: [ここから再生, 上へ, 外す]
    steps = ADD_A_AND_B + [
        {"useScreen": BLOCK, "ui": [{"selection": IDLE_PLAYLIST}, {"selection": second}, {"selection": 1}]}, {"run": 2},
        {"dp": "moved"},
        # 1 本目 (最初) の画面: [ここから再生, 下へ, 外す]
        {"useScreen": BLOCK, "ui": [{"selection": IDLE_PLAYLIST}, {"selection": FIRST_ITEM}, {"selection": 2}]}, {"run": 2},
        {"dp": "removed"},
        # 1 本だけ: [最初から再生, 動画を足す, 1 本目, 全部消す] → 確かめで「はい」
        {"useScreen": BLOCK, "ui": [{"selection": IDLE_PLAYLIST}, {"selection": FIRST_ITEM + 1}, {"selection": 0}]}, {"run": 2},
        {"dp": "cleared"},
    ]
    out = drive(tmp_path / "addon", two(path), steps)
    assert out["errors"] == []
    assert screen_record(out, "moved")["list"] == ["b", "a"]
    assert screen_record(out, "removed")["list"] == ["a"]
    assert screen_record(out, "cleared")["list"] == []
    assert messages_with(out, "bvp.screen.list_cleared")
    assert_texts_are_translated(out)
