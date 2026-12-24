"""リリースの道具 (scripts/repack_addon.py・play_addon_mock.py・release_notes.py と .github/workflows/release.yml) のテスト。"""
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pack_builder  # noqa: E402
import play_addon_mock  # noqa: E402
import release_notes  # noqa: E402
import repack_addon  # noqa: E402
import pack_metadata  # noqa: E402
from pack_metadata import version_text  # noqa: E402
from test_main_js import make_scene_frames, run_convert  # noqa: E402


@pytest.fixture(scope="module")
def old_addon(tmp_path_factory):
    """前の版のアドオンの代わり: 古い main.js (印を入れたもの) で作った、音声・一覧に出さない動画・audio_from 付きのアドオン。"""
    tmp = tmp_path_factory.mktemp("old")
    make_scene_frames(tmp / "frames")
    run_convert(tmp / "frames", tmp / "a.js", "--keyframe-interval", "10")
    frames_js = (tmp / "a.js").read_text(encoding="utf-8")
    old_main = (ROOT / "main.js").read_text(encoding="utf-8") + "\n// OLD-VERSION-MARK\n"
    path = tmp / "Old Sample.mcaddon"
    pack_builder.build_addon(path, [
        {"id": "clip", "title": "Clip", "frames_js": frames_js, "thumbnail": b"\x89PNG-icon",
         "sounds": [(0, "ogg", b"OggS-a"), (1, "ogg", b"OggS-b")], "subtitles": [(0, 1000, "字幕")]},
        {"id": "clip_flat", "title": "Clip (2D)", "frames_js": frames_js, "sounds": [], "audio_from": "clip",
         "subtitles_from": "clip"},
        {"id": "clip_bg", "title": "bg", "frames_js": frames_js, "sounds": [], "hidden": True},
    ], "Block Video Player Sample", "badapple", main_text=old_main)
    return path


def test_repack_keeps_the_data_and_replaces_the_addon_code(old_addon, tmp_path):
    new = tmp_path / "new.mcaddon"
    entries = repack_addon.repack(old_addon, new)
    assert [e["id"] for e in entries] == ["clip", "clip_flat", "clip_bg"]
    with zipfile.ZipFile(old_addon) as a, zipfile.ZipFile(new) as b:
        assert set(a.namelist()) == set(b.namelist())
        changed = sorted(n for n in a.namelist() if a.read(n) != b.read(n))
        assert set(changed) <= {"BP/manifest.json", "RP/manifest.json", "BP/scripts/main.js",
                                "BP/CHANGELOG.md", "RP/CHANGELOG.md"}
        assert "BP/scripts/main.js" in changed and b"OLD-VERSION-MARK" not in b.read("BP/scripts/main.js")
        for name in ("BP/manifest.json", "RP/manifest.json"):
            old, now = json.loads(a.read(name))["header"], json.loads(b.read(name))["header"]
            assert old["uuid"] == now["uuid"]  # 同じパック名なので上書きで更新できる
        assert json.loads(b.read("BP/manifest.json"))["header"]["name"] == f"Block Video Player Sample v{version_text()}"
        listing = repack_addon.read_listing(b)
    assert listing[1]["audio_from"] == "clip" and listing[2]["hidden"] is True
    assert listing[1]["subtitles_from"] == "clip"
    # 字幕もそのまま
    assert listing[0]["subtitles"] is True


def test_repack_can_give_the_addon_its_own_prefix(old_addon, tmp_path):
    """sample と sample-3d は接頭辞を分け、同じワールドに入れても両方動くようにする。接頭辞が違えば別のパックになる。"""
    new = tmp_path / "new.mcaddon"
    repack_addon.main([str(old_addon), str(new), "--namespace", "bvpsample"])
    before, after = _read_all(old_addon), _read_all(new)
    with zipfile.ZipFile(new) as z:
        assert repack_addon.namespace_of(z) == "bvpsample"
        assert repack_addon.pack_name_of(z) == "Block Video Player Sample"
    for name in ("BP/manifest.json", "RP/manifest.json"):
        assert json.loads(before[name])["header"]["uuid"] != json.loads(after[name])["header"]["uuid"]
    assert json.loads(after["BP/blocks/video_screen.json"])["minecraft:block"]["description"]["identifier"] == "bvpsample:video_screen"
    # データはそのまま
    assert after["BP/scripts/frames_clip.js"] == before["BP/scripts/frames_clip.js"]
    assert after["RP/sounds/music/clip/chunk_0.ogg"] == before["RP/sounds/music/clip/chunk_0.ogg"]
    # もう一度同じ接頭辞で組み直しても (次のリリース)、同じパックのまま
    again = tmp_path / "again.mcaddon"
    repack_addon.repack(new, again, namespace="bvpsample")
    assert json.loads(_read_all(again)["BP/manifest.json"])["header"]["uuid"] == json.loads(after["BP/manifest.json"])["header"]["uuid"]


def test_the_released_samples_have_their_own_prefixes_and_the_showcase_keeps_its_own():
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if "python scripts/repack_addon.py" in line]
    prefixes = [re.findall(r"--namespace (\S+)", line) for line in lines]
    assert prefixes == [["bvpsample"], ["bvpsample3d"], []]
    # 配布するものには作者を書く。前のリリース (v6.48.1 まで) には無いので、毎回はっきり指定する
    assert all(" --credit" in line for line in lines)
    assert "showcase" in lines[2]
    # 案内 (10 言語の README) のコマンドも同じ接頭辞
    for page in ["README.md", *(path.name for path in ROOT.glob("README.*.md"))]:
        readme = (ROOT / page).read_text(encoding="utf-8")
        assert "/bvpsample:setup" in readme and "/bvpsample3d:setup" in readme, page


def test_pack_name_strips_the_version():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("BP/manifest.json", json.dumps({"header": {"name": "Block Video Player 3D Sample v6.30.1"}}))
    with zipfile.ZipFile(data) as z:
        assert repack_addon.pack_name_of(z) == "Block Video Player 3D Sample"


@pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")
def test_play_addon_mock_plays_every_listed_video(old_addon):
    results = dict(play_addon_mock.check(old_addon))
    assert set(results) == {"clip", "clip_flat"}  # 一覧に出さない背景の映像は再生しない
    assert results == {"clip": [], "clip_flat": []}


@pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")
def test_play_addon_mock_reports_a_broken_addon(old_addon, tmp_path):
    broken = tmp_path / "broken.mcaddon"
    with zipfile.ZipFile(old_addon) as src, zipfile.ZipFile(broken, "w") as out:
        for info in src.infolist():
            data = src.read(info)
            if info.filename == "BP/scripts/main.js":
                data += b"\nthrow new Error('broken on purpose');\n"
            out.writestr(info, data)
    results = dict(play_addon_mock.check(broken))
    assert all(problems for problems in results.values())


def test_play_addon_mock_points_an_image_mode_addon_to_pack_check(tmp_path):
    # 画像モードだけのアドオン (BP/scripts に main.js が無く、image_main.js がある) はモックで再生できない。
    # 前は FileNotFoundError の生のエラー (一時フォルダーの main.js) で止まっていた
    path = tmp_path / "image_only.mcaddon"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("BP/manifest.json", "{}")
        archive.writestr("BP/scripts/image_main.js", "// image mode")
    [(_name, problems)] = play_addon_mock.check(path)
    assert len(problems) == 1 and "image_mode.pack_check" in problems[0]


def test_release_notes_use_the_changelog_section(tmp_path):
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# Changelog\n\n## v9.9.9\n\n- new thing\n\n## v9.9.8\n\n- old thing\n", encoding="utf-8")
    text = release_notes.notes("v9.9.9", "- checked", changelog)
    assert "- new thing" in text and "old thing" not in text
    assert "BlockVideoPlayer-v9.9.9-windows-x64.zip" in text and "## 確認したこと\n- checked" in text
    with pytest.raises(ValueError):
        release_notes.changelog_section("v1.0.0", changelog)


def test_release_notes_of_a_prerelease(tmp_path):
    """プレリリース (vX.Y.Z-beta.N) は、X.Y.Z の変更点を使い、試すための版だと最初に書く。ファイル名はタグのまま。"""
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# Changelog\n\n## v9.9.9\n\n- new thing\n", encoding="utf-8")
    text = release_notes.notes("v9.9.9-beta.1", "- checked", changelog)
    assert text.startswith("> **プレリリース") and "Pre-release" in text.splitlines()[1] and "releases/latest" in text
    assert "- new thing" in text and "BlockVideoPlayer-v9.9.9-beta.1-windows-x64.zip" in text
    assert "プレリリース" not in release_notes.notes("v9.9.9", "", changelog)


def test_a_prerelease_does_not_become_the_latest_release():
    """公開の「最新のリリース」(README・サンプルの元) は、正式な版のまま。"""
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    create = text[text.index("- name: Create the release"):]
    create = create[:create.index("\n\n")]
    assert "--prerelease --latest=false" in create and "*-*" in create
    assert "pack_metadata.release_text()" in text
    # 版の枝でも CI が動く (リリースのワークフローは、そのコミットの CI の成功を確かめる)
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "branches: [ main, master, 'release/**' ]" in ci[:ci.index("pull_request:")]
    # サイトは main からだけ公開する
    pages = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "release/" not in pages[:pages.index("jobs:")]


def test_the_release_text_names_the_prerelease(monkeypatch):
    monkeypatch.setattr(pack_metadata, "PACK_VERSION", (9, 9, 9))
    monkeypatch.setattr(pack_metadata, "PRERELEASE", "")
    assert pack_metadata.release_text() == pack_metadata.version_text() == "9.9.9"
    monkeypatch.setattr(pack_metadata, "PRERELEASE", "beta.1")
    assert pack_metadata.release_text() == "9.9.9-beta.1" and pack_metadata.version_text() == "9.9.9"


def test_release_notes_say_the_windows_zip_includes_ffmpeg():
    """Windows の zip には FFmpeg を同梱している (v6.45.0 から)。ダウンロードの節が「別に必要」のままだった (#237)。"""
    line = next(line for line in release_notes.downloads("v9.9.9").splitlines() if "windows-x64.zip" in line)
    assert "FFmpeg 同梱" in line and "別に必要" not in line


def test_current_version_has_a_changelog_section():
    assert release_notes.changelog_section(f"v{version_text()}")


def test_release_workflow_runs_the_tools():
    yaml = pytest.importorskip("yaml")
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))
    triggers = workflow.get("on") or workflow.get(True)  # YAML 1.1 では on が True になる
    assert triggers["push"]["tags"] == ["v*"]
    assert triggers["workflow_dispatch"]["inputs"]["tag"]["required"] is True
    assert '--target "$GITHUB_SHA"' in (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    for needed in ("build_standalone.py", "scripts/repack_addon.py", "scripts/play_addon_mock.py",
                   "scripts/release_notes.py", "SHA256SUMS.txt", "--run-converter"):
        assert needed in text, needed
    assert set(workflow["jobs"]["release"]["needs"]) == {"ci", "exe", "samples"}
    # Windows のランナーは cp1252 なので、日本語を出力するスクリプトのために UTF-8 にする
    assert workflow["jobs"]["exe"]["env"]["PYTHONUTF8"] == "1"


def test_release_stops_when_the_mock_playback_or_the_ci_failed():
    """モックの再生の失敗 (tee に流すので pipefail が要る) と、CI が成功していないコミットでは、リリースを作らない。"""
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    step = text[text.index("- name: Play every video in the mock"):]
    step = step[:step.index("\n\n")]
    assert "| tee" in step and "shell: bash" in step
    assert "needs: [ ci, exe, samples ]" in text
    check = text[text.index("  ci:\n"):text.index("  samples:\n")]
    assert "--workflow ci.yml" in check and '--commit "$GITHUB_SHA"' in check and "exit 1" in check



def _workflow():
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))


def test_release_checks_the_bundled_ffmpeg():
    """同梱の FFmpeg だけで (PATH に別の FFmpeg が無い状態で) EXE が動画 1 本を変換できること、zip に案内が入ること。"""
    steps = _workflow()["jobs"]["exe"]["steps"]
    names = [step.get("name", "") for step in steps]
    index = next(i for i, name in enumerate(names) if "bundled FFmpeg" in name)
    run = steps[index]["run"]
    for needed in ("ffmpeg.exe", "testsrc", "libx264", "--run-converter", "smoke.mp4", "$env:PATH", "NOTICE.txt", "LICENSE"):
        assert needed in run, needed
    assert "'--ffmpeg'" not in run and "--ffmpeg " not in run  # 同梱のものを自分で見つけること
    assert names.index("Build the EXE") < index < names.index("Zip")


def test_release_attaches_the_ffmpeg_source():
    """FFmpeg 本体のソースを取ってきて確かめ、チェックサムに入れてリリースに添付する。"""
    steps = _workflow()["jobs"]["release"]["steps"]
    run = "\n".join(step.get("run", "") for step in steps)
    assert "python ffmpeg_bundle.py source artifacts" in run
    sums = next(line for line in run.splitlines() if "sha256sum" in line)
    assert "ffmpeg-*.tar.xz" in sums
    create = run[run.index("gh release create"):]
    assert "artifacts/ffmpeg-*.tar.xz" in create
    assert "同梱の FFmpeg" in run
    assert run.index("ffmpeg_bundle.py source") < run.index("sha256sum")


def test_notes_can_be_rebuilt_keeping_the_checks(tmp_path):
    """公開済みの説明文を作り直すとき、「確認したこと」はそのまま使い、実機の行だけ差し替える。"""
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# Changelog\n\n## v9.9.9\n\n### 新しいこと\n\n- fixed text\n\n## v9.9.8\n\n- old\n",
                         encoding="utf-8")
    old = release_notes.notes("v9.9.9", "- CI ok\n- 実機 (Minecraft) では **未確認**。", changelog).replace(
        "### 新しいこと\n\n- fixed text", "- wrong text")
    checks = release_notes.checks_of(old)
    assert checks == "- CI ok\n- 実機 (Minecraft) では **未確認**。"
    rebuilt = release_notes.notes("v9.9.9", release_notes.replace_device_line(checks, "PC で確認"), changelog)
    assert "### 新しいこと\n\n- fixed text" in rebuilt and "wrong text" not in rebuilt
    assert rebuilt.endswith("## 確認したこと\n- CI ok\n- 実機: PC で確認\n")
    assert release_notes.replace_device_line("- CI ok", "") == "- CI ok\n- 実機 (Minecraft) では **未確認**。"
    assert release_notes.checks_of("no checks here") == ""


def test_release_workflow_can_rewrite_only_the_notes():
    yaml = pytest.importorskip("yaml")
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))
    triggers = workflow.get("on") or workflow.get(True)
    assert triggers["workflow_dispatch"]["inputs"]["notes_only"]["type"] == "boolean"
    jobs = workflow["jobs"]
    # 説明文だけのときは EXE とサンプルを作らない (release は needs で一緒に飛ばされる)
    assert jobs["exe"]["if"] == jobs["samples"]["if"] == "${{ !inputs.notes_only }}"
    assert jobs["notes"]["if"] == "${{ inputs.notes_only }}"
    script = "\n".join(step.get("run", "") for step in jobs["notes"]["steps"])
    assert "--checks-from-notes" in script and "gh release edit" in script


def test_v6_32_0_notes_do_not_contradict_the_device_check():
    """v6.32.0 の実機の確認で、動画 ID は入力の候補に出なかった。"""
    section = release_notes.changelog_section("v6.32.0")
    assert "候補に出る" not in section and "候補に出ません" in section


# --- オールインワンの showcase (ブロックのパック + 画像モードのパック BP_image/・RP_image/) ---

def _read_all(path):
    with zipfile.ZipFile(path) as archive:
        return {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}


@pytest.fixture(scope="module")
def combined_addon(old_addon, tmp_path_factory):
    """前の版のオールインワンの代わり: ブロック (old_addon) + 画像モード (1 枚の画像、Tier 1・2 のサブパック付き) +
    credits.txt。画像モードのスクリプトと版は古くしておく。"""
    from PIL import Image

    import convert_image_mode

    tmp = tmp_path_factory.mktemp("combined")
    picture = tmp / "still.png"
    Image.new("RGB", (64, 36), (200, 80, 40)).save(picture)
    image = tmp / "image.mcaddon"
    assert convert_image_mode.main([str(picture), "-o", str(image), "--width", "32", "--height", "18",
                                    "--namespace", "badapple_img", "--pack-name", "Block Video Player Sample",
                                    ]) == 0
    files = _read_all(image)
    # Tier ごとのサブパック (本物は大きな動画でしか分かれないので、manifest とフォルダを足して代わりにする)
    manifest = json.loads(files["RP/manifest.json"])
    manifest["subpacks"] = [{"folder_name": "tier1", "name": "Tier 1: 16x8", "memory_tier": 0},
                            {"folder_name": "tier2", "name": "Tier 2: 32x18", "memory_tier": 1}]
    files["RP/manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    files["RP/subpacks/tier1/textures/bvp_image/sheet.png"] = b"PNG-tier1"
    files["RP/subpacks/tier2/textures/bvp_image/sheet.png"] = b"PNG-tier2"
    files["BP/scripts/image_main.js"] += b"\n// OLD-IMAGE-MARK\n"
    for name in ("BP/manifest.json", "RP/manifest.json"):
        files[name] = files[name].replace(f"v{version_text()}".encode(), b"v6.0.0")
    files["BP/credits.txt"] = b"image credits mocap.cs.cmu.edu\n"
    image.write_bytes(convert_image_mode.zip_bytes(files))
    block = tmp / "block.mcaddon"
    block_files = _read_all(old_addon)
    block_files["BP/credits.txt"] = b"block credits mocap.cs.cmu.edu\n"
    block.write_bytes(convert_image_mode.zip_bytes(block_files))
    return convert_image_mode.combine_addons(block, image, tmp / "Old Showcase.mcaddon")


def test_repack_refreshes_both_packs_of_a_combined_addon(combined_addon, tmp_path):
    new = tmp_path / "new.mcaddon"
    repack_addon.repack(combined_addon, new)
    before, after = _read_all(combined_addon), _read_all(new)
    assert b"OLD-IMAGE-MARK" not in after["BP_image/scripts/image_main.js"]
    assert after["BP_image/scripts/image_main.js"] == (ROOT / "image_mode" / "image_main.js").read_bytes().replace(b"\r\n", b"\n")
    for name, title in (("BP_image/manifest.json", "Block Video Player Sample"),
                        ("RP_image/manifest.json", "Block Video Player Sample Res")):
        old, now = json.loads(before[name])["header"], json.loads(after[name])["header"]
        assert now["uuid"] == old["uuid"] and now["name"] == f"{title} v{version_text()}"
    subpacks = json.loads(before["RP_image/manifest.json"])["subpacks"]
    assert len(subpacks) == 2 and json.loads(after["RP_image/manifest.json"])["subpacks"] == subpacks
    data = [n for n in before if n.startswith("RP_image/") and ("textures/" in n or "subpacks/" in n)]
    assert data and all(after[n] == before[n] for n in data)
    assert after["BP_image/scripts/image_videos.js"] == before["BP_image/scripts/image_videos.js"]
    assert after["BP/credits.txt"] == before["BP/credits.txt"]
    assert after["BP_image/credits.txt"] == before["BP_image/credits.txt"]
    assert b"OLD-VERSION-MARK" not in after["BP/scripts/main.js"]


def test_repack_of_a_block_only_addon_has_no_image_part(old_addon, tmp_path):
    new = tmp_path / "new.mcaddon"
    repack_addon.repack(old_addon, new)
    assert not any(n.startswith(("BP_image/", "RP_image/")) for n in _read_all(new))


def test_release_prefers_the_showcase_source_and_checks_its_image_part():
    """showcase は専用の pre-release (showcase-source) の元から作り直す (MMD の素材は CI に無いので手元で作る)。
    無ければ今まで通り前のリリースから。画像モードの部分も確かめ、問題があればリリースを止める。"""
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    step = text[text.index("- name: Rebuild the samples from the previous release"):]
    step = step[:step.index("\n\n")]
    assert "gh release download showcase-source" in step
    assert '"BlockVideoPlayer-$PREV-showcase.mcaddon"' in step  # 無いときの戻り道
    check = text[text.index("- name: Check the image mode part"):]
    check = check[:check.index("\n\n")]
    assert "python -m image_mode.pack_check out/*.mcaddon" in check
    assert text.index("- name: Check the image mode part") < text.index("- uses: actions/upload-artifact@v6\n        with:\n          name: samples")


def test_links_in_the_notes_open_on_the_release_page(tmp_path):
    """リリースのページでは相対のリンクが開かないので、そのタグのファイルへの URL にする (#261)。"""
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# Changelog\n\n## v9.9.9\n\n- [a](docs/A.md#top) [b](./README.md) [c](https://example.com/x) "
                         "[d](#here) `[e](docs/E.md)`\n", encoding="utf-8")
    text = release_notes.notes("v9.9.9-beta.2", "- [f](docs/TESTING.md)", changelog)
    base = "https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/blob/v9.9.9-beta.2/"
    assert f"[a]({base}docs/A.md#top) [b]({base}README.md) [c](https://example.com/x) [d](#here)" in text
    assert "`[e](docs/E.md)`" in text and f"- [f]({base}docs/TESTING.md)" in text
    # 作り直しても (notes_only)、もう直してあるリンクは変わらない
    assert release_notes.absolute_links(text, "v9.9.9-beta.2") == text


def test_every_link_of_the_current_changelog_section_exists():
    """今の版の部分のリンク先のファイルが、リポジトリにあること。"""
    section = release_notes.changelog_section(f"v{pack_metadata.version_text()}")
    links = [link for link in re.findall(r"\]\(([^)\s]+)\)", section) if "://" not in link and not link.startswith("#")]
    assert links and not [link for link in links if not (ROOT / link.split("#")[0]).is_file()]


def test_repack_refuses_to_change_only_half_of_a_combined_addon(combined_addon, tmp_path):
    with pytest.raises(ValueError, match="画像モード"):
        repack_addon.repack(combined_addon, tmp_path / "new.mcaddon", namespace="other")
