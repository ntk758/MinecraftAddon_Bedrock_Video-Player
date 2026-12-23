"""ワールドのファイル (.mcworld): アドオンが最初から入った平らなワールド。会場は最初に入ったとき main.js が建てる。

Minecraft で開けることは、ここでは確かめられない (docs/TESTING.md)。level.dat は、書いたものを別の読み取りで読み戻す。
"""
import io
import json
import struct
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import mcworld  # noqa: E402
import pack_builder  # noqa: E402


def read_nbt(data):
    """小さい端から並べる NBT の読み取り (mcworld.py の書き出しとは別に書いた)。値は型を捨てる。"""
    version, length = struct.unpack("<II", data[:8])
    assert length == len(data) - 8
    at = 8

    def take(fmt):
        nonlocal at
        [value] = struct.unpack_from("<" + fmt, data, at)
        at += struct.calcsize("<" + fmt)
        return value

    def text():
        nonlocal at
        size = take("H")
        at += size
        return data[at - size:at].decode("utf-8")

    def value(kind):
        if kind in (1, 2, 3, 4, 5, 6):
            return take(" bhiqfd"[kind])
        if kind == 8:
            return text()
        if kind == 9:
            inner = take("b")
            return [value(inner) for _ in range(take("i"))]
        assert kind == 10, kind
        result = {}
        while (inner := take("b")) != 0:
            name = text()
            result[name] = value(inner)
        return result

    assert take("b") == 10 and text() == ""
    root = value(10)
    assert at == len(data)
    return version, root


def addon(tmp_path, **changes):
    icon = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 40, 40)).save(icon, "PNG")
    video = {"id": "clip", "title": "Clip", "frames_js": 'export const FRAME_DATA = {"width": 8, "height": 4, "frame_count": 1};\n',
             "thumbnail": icon.getvalue(), "sounds": [], "width": 8, "height": 4}
    path = tmp_path / "demo.mcaddon"
    pack_builder.build_addon(path, [video], "Demo Pack", "demo", **changes)
    return path


def names(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {n: archive.read(n) for n in archive.namelist()}


def test_the_world_has_the_packs_turned_on(tmp_path):
    source = addon(tmp_path)
    files = names(mcworld.world_from_addon(source.read_bytes(), "Demo Pack"))
    for kind, word in (("behavior", "BP"), ("resource", "RP")):
        manifest = json.loads(zipfile.ZipFile(source).read(f"{word}/manifest.json"))
        [entry] = json.loads(files[f"world_{kind}_packs.json"])
        assert entry == {"pack_id": manifest["header"]["uuid"], "version": manifest["header"]["version"]}
        assert json.loads(files[f"{kind}_packs/pack0/manifest.json"]) == manifest
    assert files["levelname.txt"].decode("utf-8") == "Demo Pack"
    # アドオンの中身はそのまま (会場の印を足した videos.js だけが違う)
    with zipfile.ZipFile(source) as archive:
        for name in archive.namelist():
            folder = {"BP": "behavior_packs", "RP": "resource_packs"}[name[:2]]
            inside = files[f"{folder}/pack0/{name[3:]}"]
            assert inside == archive.read(name) or name == "BP/scripts/videos.js"
    assert Image.open(io.BytesIO(files["world_icon.jpeg"])).format == "JPEG"
    # Windows のエクスプローラーで開いたとき用の余分なフォルダに包まない
    assert "level.dat" in files


def test_level_dat_is_a_flat_creative_world_without_cheats_or_experiments(tmp_path):
    files = names(mcworld.world_from_addon(addon(tmp_path).read_bytes(), "デモ", now=1_800_000_000))
    version, level = read_nbt(files["level.dat"])
    assert version == level["StorageVersion"] == 10
    assert level["LevelName"] == "デモ" and level["LastPlayed"] == 1_800_000_000
    assert level["Generator"] == 2 and level["GameType"] == 1
    assert [b["count"] for b in json.loads(level["FlatWorldLayers"])["block_layers"]] == [1, 2, 1]
    # 実績を使えなくする設定も、実験も入れない (アドオンのコマンドはチート無しで使える)
    assert level["cheatsEnabled"] == level["commandsEnabled"] == 0
    assert level["experiments"] == {"experiments_ever_used": 0, "saved_with_toggled_experiments": 0}
    # 版は、パックの min_engine_version から
    minimum = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))["header"]["min_engine_version"]
    assert level["MinimumCompatibleClientVersion"][:3] == level["lastOpenedWithVersion"][:3] == minimum
    assert level["domobspawning"] == level["dodaylightcycle"] == level["doweathercycle"] == 0


@pytest.mark.parametrize("stage", mcworld.STAGES)
def test_the_stage_is_written_where_main_js_reads_it(tmp_path, stage):
    files = names(mcworld.world_from_addon(addon(tmp_path).read_bytes(), "Demo", stage=stage))
    text = files["behavior_packs/pack0/scripts/videos.js"].decode("utf-8")
    assert (f'export const WORLD_STAGE = "{stage}";' in text) == (stage != "none")
    assert "VIDEO_MODULE.WORLD_STAGE" in (ROOT / "main.js").read_text(encoding="utf-8")
    _, level = read_nbt(files["level.dat"])
    assert level["Time"] == (18000 if stage == "live" else 6000)


def test_an_addon_without_screen_blocks_gets_a_plain_world(tmp_path):
    import legacy_target

    changes = {"manifest_text": legacy_target.manifest_text((ROOT / "manifest.json").read_text(encoding="utf-8")),
               "main_text": legacy_target.main_text((ROOT / "main.js").read_text(encoding="utf-8"))}
    files = names(mcworld.world_from_addon(addon(tmp_path, **changes).read_bytes(), "Old", stage="cinema"))
    assert "WORLD_STAGE" not in files["behavior_packs/pack0/scripts/videos.js"].decode("utf-8")


def test_a_combined_addon_keeps_all_four_packs(tmp_path):
    source = addon(tmp_path)
    both = io.BytesIO()
    with zipfile.ZipFile(source) as archive, zipfile.ZipFile(both, "w") as target:
        for name in archive.namelist():
            data = archive.read(name)
            target.writestr(name, data)
            if name.endswith("manifest.json"):
                other = json.loads(data)
                other["header"]["uuid"] = other["header"]["uuid"][::-1]
                data = json.dumps(other).encode()
            target.writestr(name.replace("BP/", "BP_image/").replace("RP/", "RP_image/"), data)
    files = names(mcworld.world_from_addon(both.getvalue(), "Both"))
    assert len(json.loads(files["world_behavior_packs.json"])) == len(json.loads(files["world_resource_packs.json"])) == 2
    assert "resource_packs/pack1/manifest.json" in files


def test_bad_files_are_refused(tmp_path):
    empty = io.BytesIO()
    with zipfile.ZipFile(empty, "w") as archive:
        archive.writestr("readme.txt", "x")
    with pytest.raises(ValueError, match="manifest.json"):
        mcworld.world_from_addon(empty.getvalue(), "Demo")
    with pytest.raises(ValueError, match="stage"):
        mcworld.world_from_addon(addon(tmp_path).read_bytes(), "Demo", stage="castle")
    # パックの外へ出る名前は入れない
    sneaky = io.BytesIO(addon(tmp_path / "x").read_bytes()) if (tmp_path / "x").mkdir() is None else None
    with zipfile.ZipFile(sneaky, "a") as archive:
        archive.writestr("BP/../../evil.txt", "x")
    with pytest.raises(ValueError, match="evil"):
        mcworld.world_from_addon(sneaky.getvalue(), "Demo")


def test_the_command_writes_the_file_next_to_the_addon(tmp_path, capsys):
    source = addon(tmp_path)
    assert mcworld.main([str(source), "--stage", "live"]) == 0
    output = tmp_path / "demo.mcworld"
    assert str(output) in capsys.readouterr().out
    assert names(output.read_bytes())["levelname.txt"] == b"Demo Pack"
    assert mcworld.main([str(tmp_path / "missing.mcaddon")]) == 2


# --- 入口 (Windows 版・ブラウザ版) ---

def test_the_windows_app_writes_the_world_next_to_the_addon(tmp_path):
    pytest.importorskip("tkinter")
    import queue
    from types import SimpleNamespace

    import video_player_gui as gui
    from gui_i18n import Translator

    source = addon(tmp_path)
    app = SimpleNamespace(tr=Translator("en"), messages=queue.Queue(), world_key="live")
    line = gui.PackBuilderApp._build_world(app, source, "My videos")
    files = names((tmp_path / "demo.mcworld").read_bytes())
    assert files["levelname.txt"] == b"My videos"
    assert b'WORLD_STAGE = "live"' in files["behavior_packs/pack0/scripts/videos.js"]
    # できたときの知らせと「再生のしかた」に出す 1 行 (前は処理ログの途中に出るだけで、できたことに気づけなかった)
    assert "demo.mcworld" in line and app.building_world == line
    # 作れなくても、アドオンはできているので止めない
    broken = tmp_path / "broken.mcaddon"
    broken.write_bytes(b"not a zip")
    line = gui.PackBuilderApp._build_world(app, broken, "x")
    assert "world" in line and app.building_world == "" and not (tmp_path / "broken.mcworld").exists()
    # 既定では作らない
    assert gui.DEFAULT_WORLD == "off" and gui.WORLD_CHOICES == ("off", *mcworld.STAGES)
    app.world_key = gui.DEFAULT_WORLD
    (tmp_path / "demo.mcworld").unlink()
    assert gui.PackBuilderApp._build_world(app, source, "x") == ""
    assert not (tmp_path / "demo.mcworld").exists() and app.building_world == ""
    # 案内: ワールドを作ったときだけ、最後にその 1 行を足す
    app.last_output, app.last_guide = source, {"namespace": "badapple", "ids": ["a"], "world": "World file: demo.mcworld"}
    assert gui.PackBuilderApp.play_guide_text(app).endswith("\nWorld file: demo.mcworld")
    app.last_guide["world"] = ""
    assert "World file" not in gui.PackBuilderApp.play_guide_text(app)


def test_the_web_page_offers_the_same_choices_and_makes_none_by_default():
    import re

    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    select = re.search(r'<select id="worldFile">(.*?)</select>', html, re.S).group(1)
    assert re.findall(r'value="(\w+)"', select) == ["off", *mcworld.STAGES] and "selected" not in select
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert '"worldFile"' in app[app.index("const SAVED_FIELDS"):app.index("const SAVED_FIELDS") + 460]
    worker = (ROOT / "web" / "worker.js").read_text(encoding="utf-8")
    assert "mcworld.world_from_addon(" in worker
    from scripts.build_web import APP_FILES

    assert "mcworld.py" in APP_FILES
    assert "- 'mcworld.py'" in (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
