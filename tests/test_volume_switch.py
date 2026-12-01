"""立体 (3D) の動画を切り替えたときに、前の立体のブロックが残らないかのテスト (実機の確認 2026-12-01: ショーケースで
MMD のブロックの人形の後に別の立体を再生すると、前の人形の最後のコマが残った)。"""
import shutil

import pytest

from test_playback_control import drive
from test_playback_fixes import hooks
from test_volume3d import convert_vox, make_depth_walk, write_cube_vox

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def solid(out):
    return {tuple(b[:3]): b[3] for b in out["allBlocks"] if "air" not in b[3]}


@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cubes")
    write_cube_vox(tmp / "big.vox", size=8)
    write_cube_vox(tmp / "small.vox", size=3)
    convert_vox(tmp / "big.vox", tmp / "big.js")
    convert_vox(tmp / "small.vox", tmp / "small.js")
    # だまし絵の舞台 (壁と床と人物。範囲の箱の中に、描かないマスがある)
    convert_vox(make_depth_walk(tmp), tmp / "stage.js", "--view", "anamorphic")
    return {"big": tmp / "big.js", "small": tmp / "small.js", "stage": tmp / "stage.js"}


@pytest.mark.parametrize("second", ["small", "stage"])
@pytest.mark.parametrize("reopen", [False, True], ids=["same_session", "after_reopening"])
def test_switching_volumes_leaves_no_old_blocks(clips, tmp_path, reopen, second):
    first = [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "big"}, {"tick": 200}]
    middle = [{"reload": True}] if reopen else []
    then = [{"event": "badapple:play", "message": second}, {"tick": 300}]
    out = drive(tmp_path / "w", {"big": clips["big"], second: clips[second]}, first + middle + then, prepare=hooks)
    assert out["errors"] == []
    alone = drive(tmp_path / "s", {"big": clips["big"], second: clips[second]},
                  [{"event": "badapple:setup"}, {"event": "badapple:play", "message": second}, {"tick": 300}])
    expected = solid(alone)
    assert expected
    left = {pos: block for pos, block in solid(out).items() if pos not in expected}
    assert left == {}, f"{len(left)} blocks of the previous volume are left"


def write_bar_vox(path, length=48):
    """横に長い棒 (複数のチャンクにまたがる)。"""
    import numpy as np
    from mvcodec.volume import write_vox

    palette = np.zeros((256, 4), np.uint8)
    palette[0] = (230, 40, 40, 255)
    bar = [[x, y, z, 1] for x in range(length) for y in range(3) for z in range(3)]
    path.write_bytes(write_vox([((length, 3, 3), np.array(bar, np.uint8))], palette))


@pytest.mark.parametrize("reopen", [False, True], ids=["same_session", "after_reopening"])
def test_switching_clears_the_previous_volume_outside_the_new_ticking_area(clips, tmp_path, reopen):
    """プレイヤーが遠くにいて、前の立体が常時読み込みの区画でしか読み込まれていないときも、切り替えで前の立体を片付ける。
    以前は先に区画を新しい動画へ付け替えたので、前の立体の外側のチャンクに置けなかった (LocationInUnloadedChunkError、
    実機 2026-12-01)。"""
    write_bar_vox(tmp_path / "bar.vox")
    convert_vox(tmp_path / "bar.vox", tmp_path / "bar.js")
    videos = {"bar": tmp_path / "bar.js", "small": clips["small"]}
    first = [{"tickingOnly": True}, {"event": "badapple:setup"}, {"event": "badapple:play", "message": "bar"},
             {"tick": 200}, {"x": 500, "z": 500}]
    # 開き直すと、スクリプトで作った常時読み込みの区画も無くなる
    middle = [{"reload": True}, {"forgetTicking": True}] if reopen else []
    then = [{"event": "badapple:play", "message": "small"}, {"tick": 300}]
    out = drive(tmp_path / "w", videos, first + middle + then, prepare=hooks)
    assert out["errors"] == []
    blocks = solid(out)
    assert len(blocks) == 27, f"{len(blocks) - 27} blocks of the previous volume are left"


def test_volume_ui_after_reopening_does_not_skip_the_clear(clips, tmp_path):
    """開き直した後にリモコンの音量を先に開いても、次の切り替えで前の立体を片付ける (最終レビューの指摘: 音量・シークの
    画面が作るプレイヤーは描いた動画を知らず、片付けを飛ばしていた)。"""
    videos = {"big": clips["big"], "small": clips["small"]}
    steps = [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "big"}, {"tick": 200},
             {"reload": True}, {"ui": [{"selection": 4}, {"formValues": [30]}]},
             {"event": "badapple:play", "message": "small"}, {"tick": 300}]
    out = drive(tmp_path / "w", videos, steps, prepare=hooks)
    assert out["errors"] == []
    assert any("bvp.volume_set" in m for m in out["messages"]), "音量の画面が開いていない (前提の確認)"
    left = len(solid(out)) - 27
    assert left == 0, f"{left} blocks of the previous volume are left"


def test_two_quick_switches_leave_nothing_of_the_first_video(clips, tmp_path):
    """描いた立体から別の動画へ切り替え、その動画が 1 コマも描かないうちにもう一度切り替えても、最初の立体は残らない。"""
    videos = {"big": clips["big"], "small": clips["small"], "stage": clips["stage"]}
    steps = [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "big"}, {"tick": 200},
             {"event": "badapple:play", "message": "small"}, {"event": "badapple:play", "message": "stage"},
             {"tick": 300}]
    out = drive(tmp_path / "w", videos, steps, prepare=hooks)
    assert out["errors"] == []
    alone = drive(tmp_path / "s", videos,
                  [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "stage"}, {"tick": 300}])
    expected = solid(alone)
    left = {pos: block for pos, block in solid(out).items() if pos not in expected}
    assert left == {}, f"{len(left)} blocks of the first volume are left"
