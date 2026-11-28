"""scripts/make_texture_probe_pack.py (テクスチャを読み込む時機を、Task Manager で測るための試験用アドオン) のテスト。

アドオンの構造だけ確かめる。Minecraft の中でメモリがどう動くかは実機で人が見る (docs/research/rendered_mmd_runtime_2026-11.md)。
"""
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import make_texture_probe_pack as probe  # noqa: E402
from image_mode import pack_check  # noqa: E402


@pytest.fixture(scope="module")
def small():
    files, info = probe.build_files(count=3, size=64)
    return files, info


def test_the_pack_is_consistent_and_every_texture_is_square_and_distinct(small):
    files, info = small
    assert pack_check.check_files(files) == []
    textures = {p: d for p, d in files.items() if p.startswith("RP/textures/")}
    assert len(textures) == 6          # 1 つずつのエンティティ 3 + 1 つのエンティティが全部名指す 3
    images = set()
    for data in textures.values():
        image = Image.open(io.BytesIO(data))
        assert image.size == (64, 64)
        images.add(data)
    assert len(images) == 6            # 同じ絵が 2 つあると、エンティティが同じテクスチャを共有しかねない
    stats = pack_check.texture_stats(files)
    assert stats["bytes"] == 6 * 64 * 64 * 4 == info["bytes"]


def test_each_solo_entity_names_one_texture_and_the_multi_entity_names_all_its_own(small):
    files, _ = small
    solo = json.loads(files["RP/entity/solo_b.json"])["minecraft:client_entity"]["description"]
    assert solo["identifier"] == "bvpprobe:solo_b"
    assert solo["textures"] == {"default": "textures/bvp_probe/solo_b"}
    multi = json.loads(files["RP/entity/multi.json"])["minecraft:client_entity"]["description"]
    assert multi["identifier"] == "bvpprobe:multi"
    assert multi["textures"] == {f"sheet_{n}": f"textures/bvp_probe/multi_{c}" for n, c in enumerate("abc")}
    # 1 つのエンティティが全部を名指し、Molang が 1 枚を選ぶ (画像モードと同じ作り)。ほかのエンティティの絵は使わない
    assert not set(multi["textures"].values()) & {"textures/bvp_probe/solo_a", "textures/bvp_probe/solo_b"}
    controller = json.loads(files["RP/render_controllers/probe.json"])["render_controllers"]
    picked = controller["controller.render.bvpprobe.multi"]
    assert picked["arrays"]["textures"]["Array.sheets"] == ["Texture.sheet_0", "Texture.sheet_1", "Texture.sheet_2"]
    assert picked["textures"] == ["Array.sheets[v.sheet]"]
    assert any("v.sheet" in line and "q.life_time" in line for line in multi["scripts"]["pre_animation"])


def test_switch_seconds_goes_into_the_molang(small):
    files, _ = small
    multi = json.loads(files["RP/entity/multi.json"])["minecraft:client_entity"]["description"]
    assert any("/ 5" in line for line in multi["scripts"]["pre_animation"])
    other, _ = probe.build_files(count=2, size=16, switch_seconds=12)
    lines = json.loads(other["RP/entity/multi.json"])["minecraft:client_entity"]["description"]["scripts"]["pre_animation"]
    assert any("/ 12" in line for line in lines)


def test_functions_spawn_one_at_a_time_and_remove(small):
    files, _ = small
    assert files["BP/functions/probe/spawn_a.mcfunction"].decode().strip() == "summon bvpprobe:solo_a ~ ~ ~6"
    assert files["BP/functions/probe/behind_c.mcfunction"].decode().strip() == "summon bvpprobe:solo_c ~ ~ ~-6"
    assert "summon bvpprobe:multi ~ ~ ~6" in files["BP/functions/probe/spawn_multi.mcfunction"].decode()
    assert "summon bvpprobe:multi ~ ~ ~-6" in files["BP/functions/probe/behind_multi.mcfunction"].decode()
    removal = files["BP/functions/probe/remove_all.mcfunction"].decode()
    assert "kill @e[family=bvp_probe]" in removal
    # 全部の BP のエンティティは同じ family を持つ
    for letter in "abc":
        entity = json.loads(files[f"BP/entities/solo_{letter}.json"])["minecraft:entity"]
        assert entity["components"]["minecraft:type_family"]["family"] == ["bvp_probe"]
        assert entity["description"]["is_summonable"] is True
    assert not any(p.startswith("BP/scripts/") for p in files)   # スクリプトを入れない (読み込みの測定を邪魔しない)


def test_manifests_have_no_script_module_and_link_the_two_packs(small):
    files, _ = small
    bp, rp = json.loads(files["BP/manifest.json"]), json.loads(files["RP/manifest.json"])
    assert [m["type"] for m in bp["modules"]] == ["data"] and [m["type"] for m in rp["modules"]] == ["resources"]
    assert bp["header"]["uuid"] != rp["header"]["uuid"]
    assert {d["uuid"] for d in bp["dependencies"]} == {rp["header"]["uuid"]}


def test_planned_memory_is_two_sets_of_textures():
    assert probe.planned_bytes(6, 2048) == 2 * 6 * 2048 * 2048 * 4
    assert probe.planned_bytes(6, 2048) / 1024 / 1024 == 192
    assert probe.planned_bytes(1, 16) == 2 * 16 * 16 * 4


def test_bad_settings_are_refused(tmp_path):
    out = str(tmp_path / "p.mcaddon")
    for argv in (["--count", "0"], ["--count", "27"], ["--size", "8"], ["--size", "9000"], ["--switch-seconds", "0"]):
        with pytest.raises(SystemExit):
            probe.main([*argv, "-o", out])
    assert not Path(out).exists()


def test_main_writes_an_addon_and_check_reads_it_back(tmp_path, capsys):
    out = tmp_path / "p.mcaddon"
    assert probe.main(["--count", "2", "--size", "32", "-o", str(out)]) == 0
    with zipfile.ZipFile(out) as z:
        assert "RP/entity/solo_a.json" in z.namelist()
    assert probe.main(["--check", str(out)]) == 0
    text = capsys.readouterr().out
    assert "4" in text and "テクスチャ" in text


def test_check_fails_for_a_pack_that_misses_a_texture(tmp_path, capsys):
    files, _ = probe.build_files(count=2, size=32)
    del files["RP/textures/bvp_probe/solo_a.png"]
    broken = tmp_path / "broken.mcaddon"
    with zipfile.ZipFile(broken, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    assert probe.main(["--check", str(broken)]) == 1
    assert "solo_a" in capsys.readouterr().out


DOC = ROOT / "docs" / "research" / "rendered_mmd_runtime_2026-11.md"


def test_the_manual_names_only_functions_and_commands_that_exist(small):
    import re

    files, _ = small
    text = DOC.read_text(encoding="utf-8")
    # 手順書の /function probe/<名前> は、探り用のパックにある (a〜c は count=3 の小さな版。名前の形で見る)
    names = set(re.findall(r"/function probe/(\w+)", text))
    assert {"spawn_a", "behind_a", "spawn_multi", "behind_multi", "remove_all"} <= names
    full, _ = probe.build_files(count=6, size=16)
    for name in names:
        assert f"BP/functions/probe/{name}.mcfunction" in full, name
    # /bvpimg:<操作> は image_main.js の COMMANDS にある
    script = (ROOT / "image_mode" / "image_main.js").read_text(encoding="utf-8")
    commands = set(re.findall(r'^  \["(\w+)",', script, re.M))
    for command in set(re.findall(r"/bvpimg:(\w+)", text)):
        assert command in commands, command


def test_the_manual_result_tables_have_no_unsourced_results():
    text = DOC.read_text(encoding="utf-8")
    results = text.split("## 8. 結果の表", 1)[1].split("## 9.", 1)[0]
    rows = [line for line in results.splitlines() if line.startswith("| ") and not line.startswith("| ---")]
    assert rows
    for row in rows:
        # 結果の欄に数字だけを書いてしまわない (人が実機で測るまで、未確認)。予想の列の数 (+192 など) だけは書いてある
        cells = [c.strip() for c in row.strip("|").split("|")]
        # 実機の結果を書いた行は、その録画のファイルを名指す (2026-11-23 の C1・C2)
        assert "未確認" in row or all(not c for c in cells[1:]) or cells[0].startswith(("番号", "行")) \
            or "—" in cells or ".mp4" in row, row
