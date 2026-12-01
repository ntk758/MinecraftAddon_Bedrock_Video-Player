"""立体 (3D) の動画を切り替えたときに、前の立体のブロックが残らないかのテスト (実機の確認 2026-12-01: ショーケースで
MMD のブロックの人形の後に別の立体を再生すると、前の人形の最後のコマが残った)。"""
import shutil

import pytest

from test_playback_control import drive
from test_playback_fixes import hooks
from test_volume3d import convert_vox, write_cube_vox

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def solid(out):
    return {tuple(b[:3]): b[3] for b in out["allBlocks"] if "air" not in b[3]}


@pytest.fixture(scope="module")
def cubes(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cubes")
    write_cube_vox(tmp / "big.vox", size=8)
    write_cube_vox(tmp / "small.vox", size=3)
    convert_vox(tmp / "big.vox", tmp / "big.js")
    convert_vox(tmp / "small.vox", tmp / "small.js")
    return {"big": tmp / "big.js", "small": tmp / "small.js"}


@pytest.mark.parametrize("reopen", [False, True], ids=["same_session", "after_reopening"])
def test_switching_volumes_leaves_no_old_blocks(cubes, tmp_path, reopen):
    first = [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "big"}, {"tick": 200}]
    middle = [{"reload": True}] if reopen else []
    second = [{"event": "badapple:play", "message": "small"}, {"tick": 200}]
    out = drive(tmp_path / "w", cubes, first + middle + second, prepare=hooks)
    assert out["errors"] == []
    alone = drive(tmp_path / "s", {"small": cubes["small"]},
                  [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "small"}, {"tick": 200}])
    assert len(solid(alone)) == 27
    assert len(solid(out)) == 27, f"{len(solid(out)) - 27} blocks of the previous volume are left"
