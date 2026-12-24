"""作ったアドオンのすべてのパックに、MIT の LICENSE.txt と、プレイヤー部分の作者が分かる manifest の metadata が入ること。

利用者が作ったアドオンでは、動画の作者が ntk758 に見えないようにする (説明・歓迎文には作者を書かない)。配布するサンプルと
ショーケースだけ by ntk758 を出す。出力ごとに実際の zip を作り、中を読んで確かめる。
"""
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import convert_image_mode  # noqa: E402
import legacy_target  # noqa: E402
import mcworld  # noqa: E402
import pack_builder  # noqa: E402
import pack_metadata  # noqa: E402

FRAMES = 'export const FRAME_DATA = {"width": 8, "height": 4, "frame_count": 1};\n'
URL = "https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player"
MANIFEST = re.compile(r"(.*/)manifest\.json")


def read(source) -> dict:
    with zipfile.ZipFile(io.BytesIO(source) if isinstance(source, bytes) else source) as archive:
        return {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}


def block_addon(pack_name="My Movie", namespace="movie", **options) -> bytes:
    icon = io.BytesIO()
    Image.new("RGB", (16, 16), (200, 40, 40)).save(icon, "PNG")
    video = {"id": "clip", "title": "Clip", "frames_js": FRAMES, "thumbnail": icon.getvalue(), "sounds": [(0, "ogg", b"OggS")]}
    return pack_builder.build_addon_bytes([video], pack_name, namespace, **options)


def legacy_addon() -> bytes:
    return block_addon(main_text=legacy_target.main_text(pack_builder.MAIN_SCRIPT.read_text(encoding="utf-8")),
                       manifest_text=legacy_target.manifest_text(pack_builder.MANIFEST.read_text(encoding="utf-8")),
                       lang_transform=legacy_target.lang_text)


def image_files(sizes=((2, 32, 18),), pack_name="My Movie (Image)", namespace="movie_img") -> dict:
    def sources(width, height):
        frames = (np.full((height, width, 3), 40 * n, np.uint8) for n in range(3))
        return [{"id": "clip", "title": "Clip", "fps": 10, "frames": frames, "audio": lambda _seconds: [(0, "ogg", b"OggS")]}]

    files, _report = convert_image_mode.build_tiered_files(sources, list(sizes), methods=["a"], namespace=namespace,
                                                           pack_name=pack_name, log=lambda _text: None)
    return files


def combined_addon(folder: Path) -> Path:
    block, image = folder / "block.mcaddon", folder / "image.mcaddon"
    block.write_bytes(block_addon())
    image.write_bytes(convert_image_mode.zip_bytes(image_files()))
    return convert_image_mode.combine_addons(block, image, folder / "both.mcaddon")


def packs(files: dict) -> dict:
    """パックのフォルダ (「/」まで) → manifest。"""
    return {match.group(1): json.loads(data) for name, data in files.items() if (match := MANIFEST.fullmatch(name))}


def check_the_license(files: dict, count: int) -> None:
    folders = packs(files)
    assert len(folders) == count
    own = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Copyright (c) 2026 ntk758" in own
    for folder, manifest in folders.items():
        data = files[f"{folder}LICENSE.txt"]
        assert b"\r" not in data, folder
        text = data.decode("utf-8")
        assert text.endswith("\n" + own), folder
        # 前書き: 変換して入れた動画などには、このライセンスが及ばないことが分かる
        scope = text[:-len(own)]
        assert "is for the player in this pack" in scope and "keep the terms set by their own authors" in scope
        assert manifest["format_version"] == 2
        metadata = manifest["metadata"]
        assert metadata["license"] == "MIT (player code, see LICENSE.txt)" and metadata["url"] == URL
        assert metadata["generated_with"] == {"block-image-video-player": [pack_metadata.version_text()]}
        assert set(metadata) == {"authors", "license", "url", "generated_with"}


def check_a_users_addon(files: dict, count: int) -> None:
    """利用者のアドオン: 作者の欄はプレイヤーの部分だけのことだと分かり、説明とゲーム内の文に作者を書かない。"""
    check_the_license(files, count)
    for folder, manifest in packs(files).items():
        assert manifest["metadata"]["authors"] == ["ntk758 (video player code)"], folder
        assert "ntk758" not in manifest["header"]["description"] + manifest["header"]["name"], folder
    assert [name for name, data in files.items() if name.endswith(".lang") and b"ntk758" in data] == []


@pytest.mark.parametrize("make", [block_addon, legacy_addon, lambda: block_addon(addon_language="ja")],
                         ids=["latest", "legacy", "one language"])
def test_a_block_mode_addon_has_the_license(make):
    check_a_users_addon(read(make()), 2)


def test_an_image_mode_addon_has_the_license():
    check_a_users_addon(image_files(), 2)


def test_an_image_mode_addon_from_the_command_line_has_the_license(tmp_path):
    picture, output = tmp_path / "still.png", tmp_path / "image.mcaddon"
    Image.new("RGB", (64, 36), (200, 80, 40)).save(picture)
    assert convert_image_mode.main([str(picture), "-o", str(output), "--width", "32", "--height", "18"]) == 0
    check_a_users_addon(read(output), 2)


def test_an_addon_with_subpacks_has_one_license_for_the_pack():
    files = image_files(sizes=((2, 32, 18), (5, 64, 36)))
    assert len(json.loads(files["RP/manifest.json"])["subpacks"]) == 2
    check_a_users_addon(files, 2)
    assert [name for name in files if name.endswith("LICENSE.txt")] == ["BP/LICENSE.txt", "RP/LICENSE.txt"]


def test_every_pack_of_a_combined_addon_has_the_license(tmp_path):
    files = read(combined_addon(tmp_path))
    assert set(packs(files)) == {"BP/", "RP/", "BP_image/", "RP_image/"}
    check_a_users_addon(files, 4)


def test_the_packs_in_a_world_file_have_the_license(tmp_path):
    world = mcworld.world_from_addon(combined_addon(tmp_path).read_bytes(), "World", "none")
    check_a_users_addon(read(world), 4)


def test_the_license_is_the_same_when_git_checked_it_out_with_crlf(tmp_path, monkeypatch):
    """Windows の core.autocrlf で LICENSE が CRLF になっても、ブラウザ版で作ったものと同じ bytes にする。"""
    before = read(block_addon())["BP/LICENSE.txt"]
    crlf = tmp_path / "LICENSE"
    crlf.write_bytes((ROOT / "LICENSE").read_text(encoding="utf-8").replace("\n", "\r\n").encode("utf-8"))
    monkeypatch.setattr(pack_metadata, "LICENSE_FILE", crlf)
    assert read(block_addon())["BP/LICENSE.txt"] == before


def test_the_packs_keep_their_uuids():
    """公開した v6.48.0 のショーケースと同じ名前・接頭辞なら、同じ UUID (上書きで更新できる)。値は公開したファイルのもの。"""
    block = packs(read(block_addon("Block Video Player", "badapple")))
    image = packs(image_files(pack_name="Block Video Player (Image)", namespace="badapple_img"))

    def uuids(manifest):
        return [manifest["header"]["uuid"], *(module["uuid"] for module in manifest["modules"])]

    assert uuids(block["BP/"]) == ["4095486d-02c8-5c91-aa6c-138dd36893ca", "642c462f-a3fa-5019-bf0a-7568481763f5",
                                   "e99066fe-683c-5985-aa55-c7bec0a14614"]
    assert uuids(block["RP/"]) == ["e6fae3b4-4f35-502d-9f2f-eeeb76a2dcf9", "3fc01f7c-15d8-5ead-9736-3279edac8b88"]
    assert uuids(image["BP/"]) == ["9f50533e-ed8c-5a44-9aba-9014778872b2", "79965e44-0e51-5c1c-aa8f-d2eb8e011bcc"]
    assert uuids(image["RP/"]) == ["f1bcc110-d025-5ab1-921f-7f5f736bcfad", "37edcf4e-f1f6-5856-a178-d2540e876648"]


def test_refreshing_an_old_image_pack_adds_the_license():
    """v6.48.1 までの画像モードのパック (LICENSE.txt も metadata も無い) を今の版にする。"""
    old = {name: data for name, data in image_files().items() if not name.endswith("LICENSE.txt")}
    for name in ("BP/manifest.json", "RP/manifest.json"):
        manifest = json.loads(old[name])
        manifest.pop("metadata", None)
        old[name] = json.dumps(manifest).encode("utf-8")
    check_a_users_addon(convert_image_mode.refresh_image_files(old), 2)


# ブラウザ版の worker.js と同じ呼び方で、サイトに置いたファイル (app/) だけからアドオンを作る
BROWSER_BUILD = """
import sys
from pathlib import Path
import numpy as np
import convert_image_mode, pack_builder
frames = 'export const FRAME_DATA = {"width": 8, "height": 4, "frame_count": 1};'
video = {"id": "clip", "title": "Clip", "frames_js": frames, "thumbnail": None, "sounds": []}
out = Path(sys.argv[1])
(out / "block.mcaddon").write_bytes(pack_builder.build_addon_bytes([video], "My Movie", "movie"))
def sources(width, height):
    return [{"id": "clip", "title": "Clip", "fps": 10.0, "frames": iter([np.zeros((height, width, 3), np.uint8)]), "audio": lambda _s: []}]
files, _ = convert_image_mode.build_tiered_files(sources, [(0, 32, 18)], methods=["a"], namespace="movie_img",
                                                 pack_name="My Movie (Image)", log=lambda _t: None)
(out / "image.mcaddon").write_bytes(convert_image_mode.zip_bytes(files))
"""


def test_the_browser_version_writes_the_same_license(tmp_path):
    """サイトに LICENSE を置き忘れると、ブラウザ版では誰もアドオンを作れなくなる。"""
    import build_web

    site = build_web.build(tmp_path / "site")
    subprocess.run([sys.executable, "-c", BROWSER_BUILD, str(tmp_path)], cwd=site / "app", check=True, timeout=120)
    for name, windows in (("block", read(block_addon())), ("image", image_files())):
        files = read(tmp_path / f"{name}.mcaddon")
        check_a_users_addon(files, 2)
        for folder, manifest in packs(files).items():
            assert files[f"{folder}LICENSE.txt"] == windows[f"{folder}LICENSE.txt"]
            assert manifest["metadata"] == packs(windows)[folder]["metadata"]
