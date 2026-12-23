"""裂け目と物理の裏返りの測り (benchmark/mmd_mesh_tearing.py。docs/superpowers/plans/2026-12-07-mmd-mesh-tearing-stage1.md の Task 1)。

人形は tests/mmd_fixture.py (実在のモデルは使わない)。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmark"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import mmd_mesh_tearing  # noqa: E402
from mmd_fixture import write_doll  # noqa: E402
from image_mode import rig, rig_mesh  # noqa: E402
from mvcodec import mmd  # noqa: E402
from test_rig_mesh import DANCE  # noqa: E402


def _posed(tmp_path, **options):
    pmx, vmd = write_doll(tmp_path, DANCE, **options)
    model, _materials = rig.load_model(pmx)
    poser = mmd.Poser(model)
    tracks = mmd.read_vmd(vmd)
    skins = np.stack([poser.pose(tracks, float(f)) for f in range(0, 31, 5)])
    return model, tracks, skins


def test_tearing_counts_the_knee_ring_without_joints(tmp_path):
    model, tracks, skins = _posed(tmp_path, knee_ring=True)
    mesh = rig_mesh.build_mesh_rig(model, [tracks], voxels=32, joints=False, pieces=0)
    report = mmd_mesh_tearing.tearing(model, skins, mesh, every=1)
    assert report["total"] == len(mesh.faces)
    assert report["bad"] >= 1
    assert report["max"] >= report["p99"] > 0
    assert sum(n for _share, n in report["by_material"].values()) == len(mesh.faces)


def test_pieces_leave_no_bad_triangles_on_the_knee_ring(tmp_path):
    model, tracks, skins = _posed(tmp_path, knee_ring=True)
    mesh = rig_mesh.build_mesh_rig(model, [tracks], voxels=32)
    assert mesh.pieces and mmd_mesh_tearing.tearing(model, skins, mesh, every=1)["bad"] == 0


def test_flips_is_zero_without_physics_bodies(tmp_path):
    model, _tracks, skins = _posed(tmp_path)
    assert mmd_mesh_tearing.flips(model, skins) == {"count": 0, "worst": []}
