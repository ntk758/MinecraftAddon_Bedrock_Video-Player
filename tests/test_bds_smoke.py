"""scripts/bds_smoke.py (専用サーバー BDS でアドオンが読み込めるかの起動の確認、TODO.md の P1-1) のテスト。

BDS は使わない。決まった行を出して stop で終わる小さな Python の偽物で、起動の読み取りを確かめる。
"""
import io
import json
import sys
import zipfile

import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bds_smoke as bds  # noqa: E402

FAKE = r'''
import sys, time
print("[2026-12-07 21:00:00:000 INFO] Starting Server", flush=True)
print("[2026-12-07 21:00:01:000 WARN] [Scripting] Plugin [Video] - deprecated API", flush=True)
print("[2026-12-07 21:00:01:000 ERROR] [Scripting] TypeError: x is not a function", flush=True)
if "--hang" in sys.argv:
    time.sleep(30)
print("[2026-12-07 21:00:02:000 INFO] Server started.", flush=True)
for line in sys.stdin:
    if line.strip() == "stop":
        print("[2026-12-07 21:00:03:000 INFO] Server stop requested.", flush=True)
        break
'''


def addon_bytes(bp_uuid="11111111-1111-1111-1111-111111111111", rp_uuid="22222222-2222-2222-2222-222222222222"):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("BP/manifest.json", json.dumps({"header": {"uuid": bp_uuid, "version": [1, 2, 3]},
                                                   "modules": [{"type": "script"}, {"type": "data"}]}))
        z.writestr("BP/scripts/main.js", "// main")
        z.writestr("RP/manifest.json", json.dumps({"header": {"uuid": rp_uuid, "version": [1, 2, 3]},
                                                   "modules": [{"type": "resources"}]}))
    return buffer.getvalue()


def bds_dir(tmp_path):
    root = tmp_path / "bds"
    root.mkdir()
    (root / "server.properties").write_text("server-name=x\nlevel-name=Bedrock level\ntexturepack-required=false\n",
                                            encoding="utf-8")
    return root


def test_install_registers_both_packs_and_sets_the_world(tmp_path):
    root = bds_dir(tmp_path)
    addon = tmp_path / "a.mcaddon"
    addon.write_bytes(addon_bytes())
    packs = bds.install_packs(root, "smoke", addon)
    assert {p["type"] for p in packs} == {"behavior", "resource"}
    world = root / "worlds" / "smoke"
    behavior = json.loads((world / "world_behavior_packs.json").read_text(encoding="utf-8"))
    assert behavior == [{"pack_id": "11111111-1111-1111-1111-111111111111", "version": [1, 2, 3]}]
    assert (world / "behavior_packs" / "a_BP" / "scripts" / "main.js").is_file()
    props = (root / "server.properties").read_text(encoding="utf-8")
    assert "level-name=smoke" in props and "texturepack-required=true" in props
    assert (root / "server.properties.bak").is_file()


def test_installing_again_replaces_the_same_pack(tmp_path):
    root = bds_dir(tmp_path)
    addon = tmp_path / "a.mcaddon"
    addon.write_bytes(addon_bytes())
    bds.install_packs(root, "smoke", addon)
    bds.install_packs(root, "smoke", addon)
    resource = json.loads((root / "worlds" / "smoke" / "world_resource_packs.json").read_text(encoding="utf-8"))
    assert len(resource) == 1


def test_smoke_collects_scripting_errors_and_stops(tmp_path):
    fake = tmp_path / "fake.py"
    fake.write_text(FAKE, encoding="utf-8")
    result = bds.run_smoke(tmp_path, timeout_s=20, command=[sys.executable, str(fake)])
    assert result["started"] is True
    assert result["errors"] == ["[2026-12-07 21:00:01:000 ERROR] [Scripting] TypeError: x is not a function"]
    assert len(result["warnings"]) == 1 and "deprecated" in result["warnings"][0]


def test_smoke_times_out(tmp_path):
    fake = tmp_path / "fake.py"
    fake.write_text(FAKE, encoding="utf-8")
    result = bds.run_smoke(tmp_path, timeout_s=2, command=[sys.executable, str(fake), "--hang"])
    assert result["started"] is False and result["seconds"] < 10


def test_cli_without_bds_asks_for_the_folder(tmp_path, capsys):
    assert bds.main(["--addon", str(tmp_path / "a.mcaddon")]) == 1
    assert "--bds" in capsys.readouterr().err


def test_addon_with_a_path_outside_is_refused(tmp_path):
    root = bds_dir(tmp_path)
    addon = tmp_path / "evil.mcaddon"
    with zipfile.ZipFile(addon, "w") as z:
        z.writestr("BP/manifest.json", json.dumps({"header": {"uuid": "x", "version": [1, 0, 0]}, "modules": []}))
        z.writestr("../outside.txt", "x")
    try:
        bds.install_packs(root, "smoke", addon)
    except ValueError as error:
        assert "外へ出る" in str(error)
    else:
        raise AssertionError("refused expected")
    assert not (tmp_path / "outside.txt").exists()


@pytest.mark.parametrize("name", [r"BP/C:\outside.txt", "BP/C:/outside.txt", "BP/sub/D:x.txt"])
def test_a_drive_letter_inside_the_path_is_refused(tmp_path, name):
    # 先頭でない部分のドライブ名 (BP/C:/x) は、Windows では target / "C:/x" が C: の直下になる
    root = bds_dir(tmp_path)
    addon = tmp_path / "evil.mcaddon"
    with zipfile.ZipFile(addon, "w") as z:
        z.writestr("BP/manifest.json", json.dumps({"header": {"uuid": "x", "version": [1, 0, 0]}, "modules": []}))
        z.writestr(name, "x")
    with pytest.raises(ValueError, match="外へ出る"):
        bds.install_packs(root, "smoke", addon)
