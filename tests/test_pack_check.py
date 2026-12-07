"""image_mode/pack_check.py (アドオンの中身を構造だけ確かめる) のテスト。Minecraft では動かさない。

確かめるのは、JSON が読めること・client entity が名指すものが揃っていること・テクスチャの数と大きさの数え方。
実機で読み込めるかは確かめない。
"""
import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import convert_image_mode  # noqa: E402
from image_mode import pack_check  # noqa: E402


def png(width, height):
    buffer = io.BytesIO()
    Image.new("RGBA", (width, height), (1, 2, 3, 255)).save(buffer, "PNG")
    return buffer.getvalue()


def dump(value):
    return json.dumps(value).encode("utf-8")


def client_entity(identifier="t:e", textures=None, geometry="geometry.t.e", controller="controller.render.t.e"):
    return {"format_version": "1.10.0", "minecraft:client_entity": {"description": {
        "identifier": identifier, "materials": {"default": "entity"},
        "textures": textures if textures is not None else {"a": "textures/t/a"},
        "geometry": {"default": geometry}, "render_controllers": [controller]}}}


def good_files():
    return {
        "RP/manifest.json": dump({"format_version": 2}),
        "RP/entity/e.json": dump(client_entity()),
        "RP/models/entity/e.geo.json": dump({"format_version": "1.12.0", "minecraft:geometry": [
            {"description": {"identifier": "geometry.t.e"}, "bones": []}]}),
        "RP/render_controllers/e.json": dump({"format_version": "1.10.0", "render_controllers": {"controller.render.t.e": {}}}),
        "RP/textures/t/a.png": png(8, 4),
        "BP/entities/e.json": dump({"minecraft:entity": {"description": {"identifier": "t:e"}}}),
    }


def test_a_consistent_pack_has_no_problems():
    assert pack_check.check_files(good_files()) == []


def test_broken_json_is_reported_with_the_file_name():
    files = good_files()
    files["RP/entity/e.json"] = b"{not json"
    problems = pack_check.check_files(files)
    assert any("RP/entity/e.json" in p for p in problems)


def test_missing_texture_geometry_and_render_controller_are_reported():
    files = good_files()
    del files["RP/textures/t/a.png"]
    del files["RP/models/entity/e.geo.json"]
    del files["RP/render_controllers/e.json"]
    problems = "\n".join(pack_check.check_files(files))
    assert "textures/t/a" in problems and "geometry.t.e" in problems and "controller.render.t.e" in problems


def test_texture_may_be_png_tga_or_jpg():
    for extension in ("png", "tga", "jpg"):
        files = good_files()
        del files["RP/textures/t/a.png"]
        files[f"RP/textures/t/a.{extension}"] = png(8, 4) if extension != "tga" else b"tga"
        assert pack_check.check_files(files) == [], extension


def test_a_behavior_entity_without_a_client_entity_is_reported():
    files = good_files()
    files["BP/entities/x.json"] = dump({"minecraft:entity": {"description": {"identifier": "t:lonely"}}})
    assert any("t:lonely" in p for p in pack_check.check_files(files))


def test_missing_sound_file_is_reported():
    files = good_files()
    files["RP/sounds/sound_definitions.json"] = dump({"format_version": "1.14.0", "sound_definitions": {
        "t.s": {"sounds": [{"name": "sounds/t/chunk_0"}]}}})
    assert any("sounds/t/chunk_0" in p for p in pack_check.check_files(files))
    files["RP/sounds/t/chunk_0.ogg"] = b"ogg"
    assert pack_check.check_files(files) == []


def test_missing_block_texture_named_by_terrain_texture_is_reported():
    """画像モードのパックにはスクリーンブロックがある (terrain_texture.json がブロックのテクスチャを名指す)。"""
    files = good_files()
    files["RP/textures/terrain_texture.json"] = dump({"texture_name": "atlas.terrain", "texture_data": {
        "t_side": {"textures": "textures/blocks/t_side"}, "t_top": {"textures": ["textures/blocks/t_top"]}}})
    problems = "\n".join(pack_check.check_files(files))
    assert "textures/blocks/t_side" in problems and "textures/blocks/t_top" in problems
    files["RP/textures/blocks/t_side.png"] = png(4, 4)
    files["RP/textures/blocks/t_top.png"] = png(4, 4)
    assert pack_check.check_files(files) == []


def test_oversized_sheet_is_reported_but_the_limit_can_change():
    files = good_files()
    files["RP/textures/t/a.png"] = png(300, 10)
    assert any("300" in p for p in pack_check.check_files(files, max_side=256))
    assert pack_check.check_files(files, max_side=512) == []


def test_subpack_entity_uses_its_own_texture_then_the_shared_one():
    files = good_files()
    del files["RP/entity/e.json"]
    del files["RP/textures/t/a.png"]
    files["RP/subpacks/tier2/entity/e.json"] = dump(client_entity(textures={"a": "textures/t/a"}))
    # サブパックの絵が無く本体にも無い → 足りない
    assert any("textures/t/a" in p for p in pack_check.check_files(files))
    files["RP/subpacks/tier2/textures/t/a.png"] = png(8, 4)
    assert pack_check.check_files(files) == []
    # 別の Tier の絵では足りない
    del files["RP/subpacks/tier2/textures/t/a.png"]
    files["RP/subpacks/tier5/textures/t/a.png"] = png(8, 4)
    assert any("textures/t/a" in p for p in pack_check.check_files(files))


def test_manifest_subpack_without_files_is_reported():
    files = good_files()
    files["RP/manifest.json"] = dump({"subpacks": [{"folder_name": "tier2", "name": "x", "memory_tier": 0}]})
    assert any("tier2" in p for p in pack_check.check_files(files))
    files["RP/subpacks/tier2/textures/t/b.png"] = png(2, 2)
    assert pack_check.check_files(files) == []


def test_texture_stats_counts_texels_times_four_and_ignores_the_icon():
    files = good_files()
    files["RP/pack_icon.png"] = png(256, 256)
    files["RP/textures/t/b.png"] = png(10, 10)
    stats = pack_check.texture_stats(files)
    assert stats["count"] == 2 and stats["texels"] == 8 * 4 + 100 and stats["bytes"] == stats["texels"] * 4
    assert stats["max_side"] == 10 and stats["by_subpack"] == {}


def test_texture_stats_adds_the_shared_textures_to_each_subpack():
    files = {"RP/textures/shared.png": png(10, 10), "RP/subpacks/tier2/textures/a.png": png(10, 10),
             "RP/subpacks/tier5/textures/a.png": png(20, 20), "RP/subpacks/tier5/textures/b.png": png(20, 20)}
    stats = pack_check.texture_stats(files)
    assert stats["by_subpack"]["tier2"]["texels"] == 200 and stats["by_subpack"]["tier2"]["count"] == 2
    assert stats["by_subpack"]["tier5"]["texels"] == 100 + 800 and stats["by_subpack"]["tier5"]["count"] == 3
    # 全体は 1 つのパックとして足した数ではなく、全部のファイルの数
    assert stats["count"] == 4


def test_read_addon_reads_a_zip(tmp_path):
    path = tmp_path / "x.mcaddon"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("RP/a.json", "{}")
        z.writestr("RP/dir/", "")
    assert pack_check.read_addon(path) == {"RP/a.json": b"{}"}


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")
def test_a_pack_made_by_convert_image_mode_is_consistent(tmp_path):
    video = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=30:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "aac", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-shortest", str(video)], check=True)
    out = tmp_path / "a.mcaddon"
    code = convert_image_mode.main([str(video), "--width", "160", "--height", "90", "--method", "both", "-o", str(out)])
    assert code == 0
    files = pack_check.read_addon(out)
    assert pack_check.check_files(files) == []
    stats = pack_check.texture_stats(files)
    assert stats["count"] >= 1 and stats["bytes"] > 0
    # 音のチャンクもそろっている
    assert any(name.startswith("RP/sounds/bvp_image/") for name in files)
    # サブパック: 720p 30 fps 2 秒 (約 211 MiB) は Tier 1 (150 MB) に縮めないと入らないので、Tier 1 と 5 の 2 つに分かれる
    big = tmp_path / "big.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(big)], check=True)
    out2 = tmp_path / "b.mcaddon"
    code = convert_image_mode.main([str(big), "--width", "1280", "--height", "720", "--priority", "smooth",
                                    "--subpack-tiers", "1,5", "--target-tier", "5", "-o", str(out2)])
    assert code == 0
    files2 = pack_check.read_addon(out2)
    assert pack_check.check_files(files2) == []
    assert set(pack_check.texture_stats(files2)["by_subpack"]) == {"tier1", "tier5"}


def test_write_output_refuses_a_pack_whose_entity_names_a_missing_texture(tmp_path):
    import argparse

    files = good_files()
    del files["RP/textures/t/a.png"]
    args = argparse.Namespace(output=str(tmp_path / "x.mcaddon"), report=None, plan=None)
    report = {"namespace": "t", "pack_name": "p"}
    with pytest.raises(convert_image_mode.ConvertError, match="textures/t/a"):
        convert_image_mode._write_output(args, files, report, log=lambda *_: None)
    # 壊れたアドオンは書かない
    assert not (tmp_path / "x.mcaddon").exists()
    # 揃っていれば書く
    good = good_files()
    args.output = str(tmp_path / "y.mcaddon")
    convert_image_mode._write_output(args, good, dict(report), log=lambda *_: None)
    assert (tmp_path / "y.mcaddon").exists()


# --- オールインワン (ブロックのパック + 画像モードのパック BP_image/・RP_image/) の画像モードの部分 ---

def _combined(tmp_path):
    picture = tmp_path / "still.png"
    Image.new("RGB", (64, 36), (200, 80, 40)).save(picture)
    image = tmp_path / "image.mcaddon"
    assert convert_image_mode.main([str(picture), "-o", str(image), "--width", "32", "--height", "18"]) == 0
    block = tmp_path / "block.mcaddon"
    block.write_bytes(convert_image_mode.zip_bytes({"BP/manifest.json": b"{}", "RP/manifest.json": b"{}"}))
    return convert_image_mode.combine_addons(block, image, tmp_path / "all.mcaddon")


def test_a_combined_addon_is_checked_by_its_image_part(tmp_path, capsys):
    combined = _combined(tmp_path)
    files = pack_check.read_addon(combined)
    part = pack_check.image_part(files)
    assert "BP/scripts/image_main.js" in part and not any(n.startswith(("BP_image/", "RP_image/")) for n in part)
    assert pack_check.main([str(combined)]) == 0
    texture = next(n for n in files if n.startswith("RP_image/textures/") and n.endswith(".png"))
    del files[texture]
    broken = tmp_path / "broken.mcaddon"
    broken.write_bytes(convert_image_mode.zip_bytes(files))
    capsys.readouterr()
    assert pack_check.main([str(broken)]) == 1
    assert texture.split("/")[-1].rsplit(".", 1)[0] in capsys.readouterr().out


def test_a_block_only_addon_has_no_image_part(tmp_path, capsys):
    block = tmp_path / "block.mcaddon"
    block.write_bytes(convert_image_mode.zip_bytes({"BP/manifest.json": b"{}", "BP/scripts/main.js": b""}))
    assert pack_check.image_part(pack_check.read_addon(block)) == {}
    assert pack_check.main([str(block)]) == 0
    assert "no image" in capsys.readouterr().out.lower()
