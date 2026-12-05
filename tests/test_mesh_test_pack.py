"""実機で cube の回転と poly_mesh の決まりを見るための試験用アドオン (scripts/make_mesh_test_pack.py) のテスト。"""
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import make_mesh_test_pack  # noqa: E402
from image_mode import mesh_geom  # noqa: E402


def _files(tmp_path):
    out = tmp_path / "t.mcaddon"
    assert make_mesh_test_pack.main([str(out)]) == 0
    with zipfile.ZipFile(out) as z:
        return {name: z.read(name) for name in z.namelist()}


def _find(files, suffix):
    found = [name for name in files if name.endswith(suffix)]
    assert len(found) == 1, (suffix, sorted(files)[:20])
    return json.loads(files[found[0]])


def _bones(geo):
    return geo["minecraft:geometry"][0]["bones"]


def test_rotation_test_has_one_octahedron_per_candidate(tmp_path):
    files = _files(tmp_path)
    geo = _find(files, "screen_rot_test_a.geo.json")
    plates = [cube for bone in _bones(geo) for cube in bone.get("cubes", []) if "rotation" in cube]
    assert len(plates) == len(mesh_geom.CONVENTIONS) * 8
    assert all(list(cube["uv"]) == ["north"] for cube in plates)


def test_each_poly_variant_has_one_poly_mesh_and_a_reference_plate(tmp_path):
    files = _files(tmp_path)
    assert len(make_mesh_test_pack.POLY_VARIANTS) == 4
    for number in range(len(make_mesh_test_pack.POLY_VARIANTS)):
        bones = _bones(_find(files, f"screen_poly_{number}_a.geo.json"))
        meshes = [bone["poly_mesh"] for bone in bones if "poly_mesh" in bone]
        assert len(meshes) == 1
        mesh = meshes[0]
        assert mesh["normalized_uvs"] is False
        assert len(mesh["positions"]) == len(mesh["normals"]) == len(mesh["uvs"])
        assert all(len(poly) == 4 and poly[3] == poly[2] for poly in mesh["polys"])
        assert any(cube.get("uv", {}).get("north") for bone in bones for cube in bone.get("cubes", []))
        # 1 回目の実機の確かめでは、cube と同じボーンに入れた 3 頂点の poly_mesh が描かれなかった。ボーンを分ける
        assert not any("cubes" in bone for bone in bones if "poly_mesh" in bone)


def test_the_triangle_check_keeps_three_corner_polys_in_a_bone_of_their_own(tmp_path):
    files = _files(tmp_path)
    bones = _bones(_find(files, "screen_poly_tri_a.geo.json"))
    meshes = [bone for bone in bones if "poly_mesh" in bone]
    assert len(meshes) == 1 and "cubes" not in meshes[0]
    assert all(len(poly) == 3 for poly in meshes[0]["poly_mesh"]["polys"])


def test_poly_variants_differ_only_in_their_convention(tmp_path):
    files = _files(tmp_path)
    meshes = []
    for number in range(4):
        bones = _bones(_find(files, f"screen_poly_{number}_a.geo.json"))
        meshes.append(next(bone["poly_mesh"] for bone in bones if "poly_mesh" in bone))
    model_down, model_up, bone_down, _bone_up = meshes
    assert model_down["positions"] != bone_down["positions"]
    assert model_down["uvs"] != model_up["uvs"]
    assert model_down["positions"] == model_up["positions"]


def test_light_test_uses_the_world_light(tmp_path):
    files = _files(tmp_path)
    bones = _bones(_find(files, "screen_poly_light_a.geo.json"))
    assert any("poly_mesh" in bone for bone in bones)
    controllers = _find(files, "screen_poly_light_a.render_controllers.json")["render_controllers"]
    assert all("ignore_lighting" not in c for c in controllers.values())
    other = _find(files, "screen_rot_test_a.render_controllers.json")["render_controllers"]
    assert all(c.get("ignore_lighting") for c in other.values())


def test_poly_checks_show_the_poly_bone_too(tmp_path):
    files = _files(tmp_path)
    for video_id in ["poly_0", "poly_3", "poly_tri"]:
        controllers = _find(files, f"screen_{video_id}_a.render_controllers.json")["render_controllers"]
        rules = [rule for c in controllers.values() for rule in c.get("part_visibility", [])]
        assert rules and all(set(rule) == {"*"} and rule["*"] is not False for rule in rules)
