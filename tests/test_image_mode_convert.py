"""convert_image_mode.py (画像モードのアドオンを作る CLI) のテスト。ffmpeg の合成動画で作る。"""
import io
import json
import math
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import convert_image_mode  # noqa: E402
from image_mode import atlas  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")


def make_video(path, duration=3, audio=True, size="320x240", rate=30):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={rate}:duration={duration}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}", "-c:a", "aac"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-shortest", str(path)]
    subprocess.run(cmd, check=True)
    return path


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    return make_video(tmp_path_factory.mktemp("src") / "clip.mp4")


@pytest.fixture(scope="module")
def silent_video(tmp_path_factory):
    return make_video(tmp_path_factory.mktemp("src") / "silent.mp4", audio=False)


def run(tmp_path, *extra, inputs=None, name="out.mcaddon"):
    output = tmp_path / name
    argv = [str(p) for p in inputs] + ["--output", str(output), *map(str, extra)]
    code = convert_image_mode.main(argv)
    return code, output


def load(output):
    archive = zipfile.ZipFile(output)
    return archive, set(archive.namelist())


def videos_of(archive):
    text = archive.read("BP/scripts/image_videos.js").decode("utf-8")
    body = text.split("export const IMAGE_VIDEOS = ", 1)[1].rsplit(";", 1)[0]
    return json.loads(body)


def test_read_frames_trim_and_fps(video):
    frames = list(atlas.read_frames(video, 64, 36, 10, start=0.5, end=2.5))
    assert len(frames) == 20
    assert frames[0].shape == (36, 64, 3) and frames[0].dtype == np.uint8
    full = list(atlas.read_frames(video, 64, 36, 10))
    assert len(full) == 30
    # 4:3 の元を 16:9 に pad すると左右が黒、cover なら黒い余白がない
    assert frames[0][:, :4].max() == 0
    covered = next(atlas.read_frames(video, 64, 36, 10, fit="cover"))
    assert covered[:, :4].max() > 0


def test_read_frames_failure_raises(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    with pytest.raises(RuntimeError):
        list(atlas.read_frames(bad, 64, 36, 10))


def test_audio_chunks(video, silent_video, tmp_path):
    chunks = atlas.extract_audio_chunks(video, tmp_path / "a", chunk_seconds=1, ffmpeg="ffmpeg", max_seconds=3)
    assert [c[0] for c in chunks] == [0, 1, 2]
    assert all(kind == "ogg" and data[:4] == b"OggS" for _, kind, data in chunks)
    trimmed = atlas.extract_audio_chunks(video, tmp_path / "b", chunk_seconds=1, start=0.5, end=2.5)
    assert len(trimmed) == 2
    assert atlas.extract_audio_chunks(silent_video, tmp_path / "c") == []


def test_audio_chunks_never_start_after_the_end(video, tmp_path):
    """映像の終わりより後に始まるチャンクは入れない。長さがチャンクのちょうど倍数だと、数 ms だけのチャンクが 1 つ増える
    ことがあり (ffmpeg 9.0.1、AAC の音声)、数えると終わり近くへのシークが最後のコマへ飛ぶ。"""
    # 1 秒ごと・2 秒まで: ffmpeg がその後ろに何を書いても、0 秒と 1 秒のチャンクだけ
    chunks = atlas.extract_audio_chunks(video, tmp_path / "a", chunk_seconds=1, max_seconds=2)
    assert [c[0] for c in chunks] == [0, 1]
    # 切れ端のファイルも残さない
    extra = tmp_path / "b"
    extra.mkdir()
    chunks = atlas.extract_audio_chunks(video, extra, chunk_seconds=1, max_seconds=2.04)
    assert [c[0] for c in chunks] == [0, 1]
    assert sorted(f.name for f in extra.glob("chunk_*.ogg")) == ["chunk_0.ogg", "chunk_1.ogg"]


def test_trim_and_frame_count(video, tmp_path):
    code, output = run(tmp_path, "--start", 0.5, "--end", 2.5, "--fps", 10, "--width", 64, "--height", 36,
                       inputs=[video])
    assert code == 0
    archive, names = load(output)
    [info] = videos_of(archive)
    assert info["frame_count"] == 20
    assert info["fps"] == 10 and (info["width"], info["height"]) == (64, 36)
    # 音声は 2 秒なので既定の 4 秒チャンクが 1 つ
    assert info["audio_chunks"] == 1 and info["audio_chunk_seconds"] == 4
    assert info["screen_blocks"] == [16, 9]
    assert info["memory"]["bytes"] == info["memory"]["texels"] * 4


def test_all_files_present(video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, "--audio-chunk-seconds", 1,
                       "--method", "both", inputs=[video])
    assert code == 0
    archive, names = load(output)
    [info] = videos_of(archive)
    assert info["id"] == "clip" and info["frame_count"] == 30 and info["audio_chunks"] == 3
    expected = {
        "BP/manifest.json", "RP/manifest.json", "BP/pack_icon.png", "RP/pack_icon.png",
        "BP/scripts/image_main.js", "BP/scripts/image_videos.js",
        "BP/entities/screen_clip_a.json", "BP/entities/screen_clip_c.json",
        "RP/entity/screen_clip_a.entity.json", "RP/entity/screen_clip_c.entity.json",
        "RP/models/entity/screen_clip_a.geo.json", "RP/models/entity/screen_clip_c.geo.json",
        "RP/render_controllers/screen_clip_a.render_controllers.json",
        "RP/render_controllers/screen_clip_c.render_controllers.json",
        "RP/materials/entity.material", "RP/sounds/sound_definitions.json",
        "RP/texts/en_US.lang", "RP/texts/ja_JP.lang", "RP/texts/languages.json",
        "RP/textures/bvp_image/clip/sheet_0.png",
        "RP/sounds/bvp_image/clip/chunk_0.ogg", "RP/sounds/bvp_image/clip/chunk_1.ogg",
        "RP/sounds/bvp_image/clip/chunk_2.ogg",
    }
    assert expected <= names
    # ブロックモードのファイルは入らない
    assert not {n for n in names if n.endswith(("main.js", "codec.js", "videos.js")) and "image" not in n}
    # 中身はリポジトリの image_main.js。改行は LF にそろえて入れる (Windows で CRLF で取り出しても同じ。AUD2-10)
    script = Path(convert_image_mode.IMAGE_MAIN_SCRIPT).read_text(encoding="utf-8")
    assert archive.read("BP/scripts/image_main.js") == script.encode("utf-8")
    definitions = json.loads(archive.read("RP/sounds/sound_definitions.json"))
    assert definitions["format_version"] == "1.14.0"
    sound = definitions["sound_definitions"]["bvpimg.img.clip.chunk_0"]
    assert sound["category"] == "ui" and sound["sounds"][0]["stream"] is True
    assert sound["sounds"][0]["name"] == "sounds/bvp_image/clip/chunk_0"
    sheet = archive.open("RP/textures/bvp_image/clip/sheet_0.png")
    from PIL import Image
    assert Image.open(sheet).size == (info["sheet_width"], info["sheet_height"])
    assert Image.open(archive.open("RP/pack_icon.png")).size == (256, 256)


def test_the_ambient_track_has_a_colour_every_half_second():
    """スクリーンのまわりの光 (screen_effects.js の colorFromHex) が読む色の列。"""
    from image_mode.ambient import AMBIENT_SECONDS, AmbientTrack

    red = np.zeros((4, 8, 3), np.uint8)
    red[:, :4] = (255, 0, 0)  # 半分が赤、半分が黒。色は鮮やかな所から、明るさは全体から
    white = np.full((4, 8, 3), 255, np.uint8)
    track = AmbientTrack(fps=7.5)
    frames = [red] * 4 + [white] * 6  # 1.33 秒 = 0・0.5・1.0 秒の 3 つ
    assert [id(f) for f in track(iter(frames))] == [id(f) for f in frames]
    assert len(track.text) == 7 * 3
    color, light = track.text[:6], int(track.text[6], 16)
    assert int(color[:2], 16) > 230 and color[2:] == "0000" and 0 < light < 15
    assert track.text[7:] == "fffffff" * 2
    # ゲーム内のスクリプトと同じ間隔・同じ計算
    script = (Path(convert_image_mode.APP_DIR) / "screen_effects.js").read_text(encoding="utf-8")
    assert f"AMBIENT_SECONDS = {AMBIENT_SECONDS};" in script


def test_the_ambient_track_is_in_the_video_list(video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, inputs=[video])
    assert code == 0
    [info] = videos_of(load(output)[0])
    assert re.fullmatch(r"(?:[0-9a-f]{7})+", info["ambient"])
    assert len(info["ambient"]) // 7 == math.ceil(info["frame_count"] / info["fps"] / 0.5)


def test_entity_properties_match_frame_count(video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, "--method", "both", inputs=[video])
    archive, _ = load(output)
    [info] = videos_of(archive)
    for method in ("a", "c"):
        entity = json.loads(archive.read(f"BP/entities/screen_clip_{method}.json"))
        assert entity["format_version"] == "1.26.0"
        description = entity["minecraft:entity"]["description"]
        assert description["identifier"] == f"bvpimg:screen_clip_{method}"
        assert description["is_spawnable"] is False and description["is_summonable"] is True
        properties = description["properties"]
        assert properties["bvpimg:state"]["range"] == [0, 2]
        assert properties["bvpimg:frame"]["range"] == [0, info["frame_count"] - 1]
        assert properties["bvpimg:seq"]["range"] == [0, 1023]
        # 大きさ (scale) だけ小数
        assert {name: p["type"] for name, p in properties.items()} == {
            "bvpimg:state": "int", "bvpimg:frame": "int", "bvpimg:seq": "int", "bvpimg:scale": "float"}
        assert all(p["client_sync"] is True for p in properties.values())
        components = entity["minecraft:entity"]["components"]
        assert components["minecraft:physics"] == {"has_gravity": False, "has_collision": False}
        assert components["minecraft:pushable"]["is_pushable"] is False
        assert "minecraft:persistent" in components
        # 体の向きを頭に合わせる (無いと setRotation の後、板が約 1 秒横を向いた)。format_version 1.21.90 から
        assert components["minecraft:body_rotation_always_follows_head"] == {}


def test_both_methods_share_textures(video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, "--method", "both", inputs=[video])
    archive, names = load(output)
    [info] = videos_of(archive)
    assert info["methods"] == ["a", "c"]
    textures = []
    for method in ("a", "c"):
        client = json.loads(archive.read(f"RP/entity/screen_clip_{method}.entity.json"))
        description = client["minecraft:client_entity"]["description"]
        assert description["identifier"] == f"bvpimg:screen_clip_{method}"
        textures.append(description["textures"])
    assert textures[0] == textures[1]
    assert sorted(textures[0].values()) == info["texture_paths"]
    for path in info["texture_paths"]:
        assert f"RP/{path}.png" in names
    assert "RP/materials/entity.material" in names


def test_method_a_only_has_no_material(video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, "--method", "a", inputs=[video])
    archive, names = load(output)
    assert "RP/materials/entity.material" not in names
    assert "BP/entities/screen_clip_a.json" in names and "BP/entities/screen_clip_c.json" not in names
    assert videos_of(archive)[0]["methods"] == ["a"]


def test_method_c_only(video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, "--method", "c", inputs=[video])
    archive, names = load(output)
    assert "RP/materials/entity.material" in names
    assert "BP/entities/screen_clip_a.json" not in names and "BP/entities/screen_clip_c.json" in names


def test_manifests(video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, "--pack-name", "Test Pack",
                       inputs=[video])
    archive, _ = load(output)
    bp = json.loads(archive.read("BP/manifest.json"))
    rp = json.loads(archive.read("RP/manifest.json"))
    assert bp["format_version"] == 2 and rp["format_version"] == 2
    assert bp["header"]["min_engine_version"] == [1, 26, 10]
    assert bp["modules"][0]["entry"] == "scripts/image_main.js"
    dependencies = {d.get("module_name"): d["version"] for d in bp["dependencies"] if "module_name" in d}
    # リモコン (フォーム) に server-ui を使う (ブロックモードと同じ版)
    assert dependencies == {"@minecraft/server": "2.6.0", "@minecraft/server-ui": "2.0.0"}
    assert {"uuid": rp["header"]["uuid"], "version": rp["header"]["version"]} in bp["dependencies"]
    assert rp["modules"][0]["type"] == "resources"
    assert rp["dependencies"] == [{"uuid": bp["header"]["uuid"], "version": bp["header"]["version"]}]
    # 作るたびに版が上がる (ブロックモードと同じ build_manifest_version。同じ UUID でも新しい版として読み込ませる)
    from pack_builder import build_manifest_version
    assert bp["header"]["version"][0] == build_manifest_version()[0] and len(bp["header"]["version"]) == 3
    # 同じ入力なら UUID は同じ。ブロックモードのパックとは別の UUID
    from pack_builder import stable_pack_uuid
    assert bp["header"]["uuid"] == convert_image_mode.pack_uuid("bvpimg", "Test Pack", "bp")
    assert bp["header"]["uuid"] != stable_pack_uuid("bvpimg", "Test Pack", "bp")


def test_report_and_lang_keys(video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, inputs=[video])
    report = json.loads((tmp_path / "out.report.json").read_text(encoding="utf-8"))
    assert report["videos"][0]["id"] == "clip"
    assert report["memory"]["bytes"] == report["videos"][0]["memory"]["bytes"]
    assert report["memory"]["handles"] == 1
    assert set(report["lang_keys"]) == {"en", "ja"}
    assert report["lang_keys"]["en"]["bvpimg.paused"] == "Paused"
    assert report["lang_keys"]["ja"]["bvpimg.paused"] == "一時停止しました"
    # 既定は方式 a だけ (実機の確認で a に決めた)
    assert report["videos"][0]["methods"] == ["a"]
    archive, names = load(output)
    assert sorted(report["files"]) == sorted(names)
    en = archive.read("RP/texts/en_US.lang").decode("utf-8")
    assert "bvpimg.paused=Paused" in en
    languages = json.loads(archive.read("RP/texts/languages.json"))
    # ブロックモードと同じ 10 言語 (地域違いを含めて 14 のゲームの言語)
    assert {"en_US", "ja_JP", "zh_CN", "zh_TW", "ko_KR", "es_ES", "pt_BR", "fr_FR", "de_DE", "ru_RU"} <= set(languages)
    # スクリプトが使うメッセージは、どの言語のファイルにもある
    script = Path(convert_image_mode.IMAGE_MAIN_SCRIPT).read_text(encoding="utf-8")
    used = set(re.findall(r'(?:notify|tr)\("([a-z_.]+)"', script)) | set(re.findall(r"bvpimg\.([a-z_.]*[a-z])", script))
    used |= set(re.findall(r'"(state_[a-z]+|screen_[a-z]+)"', script))
    assert {"stats", "seek_usage", "volume_set", "wall_not_found"} <= used
    for code in languages:
        text = archive.read(f"RP/texts/{code}.lang").decode("utf-8")
        missing = [key for key in used if f"bvpimg.{key}=" not in text]
        assert not missing, (code, missing)


def test_report_path_option(video, tmp_path):
    report_path = tmp_path / "sub" / "r.json"
    code, _ = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, "--report", report_path, inputs=[video])
    assert code == 0 and report_path.is_file()


def test_silent_video_has_no_sounds(silent_video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, inputs=[silent_video])
    archive, names = load(output)
    assert videos_of(archive)[0]["audio_chunks"] == 0
    assert "RP/sounds/sound_definitions.json" not in names
    assert not any(n.startswith("RP/sounds/") for n in names)


def test_multiple_videos_with_ids_and_titles(video, silent_video, tmp_path):
    code, output = run(tmp_path, "--fps", 5, "--width", 64, "--height", 36, "--method", "a",
                       "--ids", "one", "two", "--titles", "First", "Second", inputs=[video, silent_video])
    assert code == 0
    archive, names = load(output)
    infos = videos_of(archive)
    assert [(v["id"], v["title"]) for v in infos] == [("one", "First"), ("two", "Second")]
    assert "BP/entities/screen_one_a.json" in names and "BP/entities/screen_two_a.json" in names
    report = json.loads((tmp_path / "out.report.json").read_text(encoding="utf-8"))
    assert report["memory"]["handles"] == 2
    assert report["memory"]["texels"] == sum(v["memory"]["texels"] for v in infos)


def test_multiple_sheets(video, tmp_path):
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, "--max-sheet", 140, inputs=[video])
    archive, names = load(output)
    [info] = videos_of(archive)
    # 64x36 + gutter 1 → 140 四方に 2 x 3 = 6 コマ。30 コマで 5 枚
    assert (info["cols"], info["rows"], info["cells_per_sheet"]) == (2, 3, 6)
    assert info["sheets"] == 5 and len(info["texture_paths"]) == 5
    for path in info["texture_paths"]:
        assert f"RP/{path}.png" in names
    client = json.loads(archive.read("RP/entity/screen_clip_a.entity.json"))
    assert len(client["minecraft:client_entity"]["description"]["textures"]) == 5


def test_over_budget_is_an_error_unless_allowed(video, tmp_path, monkeypatch, capsys):
    # 予算を小さくして、超過の扱いだけを調べる (実際に 800 MiB のテクスチャは作らない)
    monkeypatch.setattr(atlas, "TIER_BUDGETS_MB", {1: 150, 2: 225, 3: 300, 4: 600, 5: 0.1})
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, inputs=[video])
    assert code == 1 and not output.exists()
    captured = capsys.readouterr()
    assert "Tier 5" in captured.out and "--allow-over-budget" in captured.err
    code, output = run(tmp_path, "--fps", 10, "--width", 64, "--height", 36, "--allow-over-budget", inputs=[video])
    assert code == 0 and output.exists()
    report = json.loads((tmp_path / "out.report.json").read_text(encoding="utf-8"))
    assert any("Tier 5" in w for w in report["warnings"])


@pytest.mark.parametrize("extra", [
    ["--fps", 0], ["--fps", 61], ["--namespace", "minecraft"], ["--namespace", "Bad-NS"], ["--gutter", -1],
    ["--ids", "BAD"], ["--start", 2, "--end", 1], ["--sheet-format", "webp"], ["--jpeg-quality", 0], ["--jpeg-quality", 96],
])
def test_invalid_arguments(video, tmp_path, extra):
    with pytest.raises(SystemExit) as raised:
        argv = [str(video), "--output", str(tmp_path / "x.mcaddon"), *map(str, extra)]
        code = convert_image_mode.main(argv)
        raise SystemExit(code)
    assert raised.value.code != 0


def test_frame_larger_than_sheet_is_an_error(video, tmp_path, capsys):
    code, output = run(tmp_path, "--width", 64, "--height", 36, "--max-sheet", 32, inputs=[video])
    assert code == 1 and not output.exists()
    assert "max_sheet" in capsys.readouterr().err


def test_missing_input(tmp_path, capsys):
    code, _ = run(tmp_path, inputs=[tmp_path / "nothing.mp4"])
    assert code == 1


def test_default_id_from_file_name(tmp_path):
    used = set()
    assert convert_image_mode.default_id(Path("My Clip (1).mp4"), used) == "my_clip_1"
    used.add("my_clip_1")
    assert convert_image_mode.default_id(Path("my_clip_1.mov"), used) == "my_clip_1_2"
    assert convert_image_mode.default_id(Path("動画.mp4"), set()) == "video"


@pytest.fixture(scope="module")
def noisy_video(tmp_path_factory):
    """実写のように細かい模様のある映像 (JPEG のほうが PNG より小さくなる)。"""
    path = tmp_path_factory.mktemp("src") / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=3,noise=alls=40:allf=t",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "aac", "-c:v", "libx264", "-crf", "12",
                    "-pix_fmt", "yuv420p", "-shortest", str(path)], check=True)
    return path


def test_jpeg_falls_back_to_png_for_sheets_that_png_stores_smaller(video, tmp_path):
    """図形だけの映像は PNG のほうが小さいので、jpeg を選んでもそのシートは PNG にする (大きくなって劣化するだけなので)。"""
    code, out = run(tmp_path, "--width", 64, "--height", 36, "--fps", 10, "--sheet-format", "jpeg", inputs=[video])
    assert code == 0
    _archive, names = load(out)
    assert "RP/textures/bvp_image/clip/sheet_0.png" in names and not any(n.endswith(".jpg") for n in names)
    report = json.loads(Path(out).with_suffix(".report.json").read_text(encoding="utf-8"))
    assert report["sheet_format"] == "jpeg" and report["sheet_files"] == {"png": 1}


def test_jpeg_sheets(noisy_video, tmp_path, monkeypatch):
    video = noisy_video
    """--sheet-format jpeg: シートは .jpg (テクスチャのパスは拡張子なしのまま)、レポートに形式と品質。ほかのファイルは PNG と同じ
    (TODO.md の P2-4)。"""
    from PIL import Image

    # manifest の版はビルドした時刻の分で決まる。2 回のビルドが別の分になると manifest だけが違って落ちるので、版を固定して比べる
    monkeypatch.setattr(convert_image_mode, "build_manifest_version", lambda: [6, 1000, 0])
    common = ("--fps", 10, "--width", 64, "--height", 36)
    code, png_out = run(tmp_path / "png", *common, inputs=[video])
    assert code == 0
    code, jpg_out = run(tmp_path / "jpg", *common, "--sheet-format", "jpeg", inputs=[video])
    assert code == 0
    png_archive, png_names = load(png_out)
    jpg_archive, jpg_names = load(jpg_out)
    assert "RP/textures/bvp_image/clip/sheet_0.jpg" in jpg_names and not any(n.endswith("sheet_0.png") for n in jpg_names)
    assert {n.replace(".jpg", ".png") for n in jpg_names} == png_names
    sheet = Image.open(jpg_archive.open("RP/textures/bvp_image/clip/sheet_0.jpg"))
    assert sheet.format == "JPEG"
    [info] = videos_of(jpg_archive)
    assert sheet.size == (info["sheet_width"], info["sheet_height"])
    # 描画の定義は形式によらず同じ (拡張子なしのパス)
    for name in png_names:
        if name.endswith((".json", ".js", ".lang")) and "sound" not in name:
            assert jpg_archive.read(name) == png_archive.read(name), name
    report = json.loads(Path(jpg_out).with_suffix(".report.json").read_text(encoding="utf-8"))
    assert report["sheet_format"] == "jpeg" and report["jpeg_quality"] == convert_image_mode.DEFAULT_JPEG_QUALITY
    assert report["sheet_files"] == {"jpg": 1}
    png_report = json.loads(Path(png_out).with_suffix(".report.json").read_text(encoding="utf-8"))
    assert png_report["sheet_format"] == "png" and "jpeg_quality" not in png_report


def test_jpeg_sheets_keep_the_colors_close(tmp_path):
    """jpeg のシートは、PNG のシートと色がほぼ同じ (4:4:4 なのでマスの縁でも大きくずれない)。"""
    import io

    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(0)
    image = Image.fromarray(np.kron(rng.integers(0, 256, (16, 16, 3), dtype=np.uint8), np.ones((8, 8, 1), np.uint8)))
    decoded = np.asarray(Image.open(io.BytesIO(convert_image_mode.sheet_bytes(image, "jpeg"))), np.float64)
    mse = ((decoded - np.asarray(image, np.float64)) ** 2).mean()
    assert 10 * np.log10(255 ** 2 / mse) >= 30


def test_the_command_line_works_when_the_console_cannot_show_japanese(video, tmp_path):
    """ログは日本語。パイプの文字コードが cp1252 (Windows の英語などの環境) でも、止まらずに作る (以前は UnicodeEncodeError)。"""
    import os
    import subprocess
    import sys

    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    result = subprocess.run([sys.executable, str(Path(convert_image_mode.__file__)), str(video), "-o", str(tmp_path / "x.mcaddon"),
                             "--width", "64", "--height", "36", "--fps", "10"], capture_output=True, env=env, timeout=120)
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert (tmp_path / "x.mcaddon").is_file()


def test_both_sizes_go_into_subpacks_without_ffmpeg():
    """ブラウザ版の「両方のシートを入れる」。コマは大きい方だけを取り、小さい方は縮めて作る。"""
    rng = np.random.default_rng(1)
    picture = [rng.integers(0, 255, (36, 64, 3), np.uint8) for _ in range(5)]

    def sources(width, height):
        frames = [np.asarray(Image.fromarray(f).resize((width, height), Image.Resampling.BOX)) for f in picture]
        return [{"id": "clip", "title": "Clip", "fps": 10, "frames": frames, "audio": lambda _s: [(0, "ogg", b"OggS")]}]

    options = {"methods": ["a"], "namespace": "demo_img", "pack_name": "Demo", "log": lambda _t: None}
    files, report = convert_image_mode.build_tiered_files(sources, [(2, 32, 18), (5, 64, 36)], **options)
    manifest = json.loads(files["RP/manifest.json"])
    assert [(p["folder_name"], p["memory_tier"]) for p in manifest["subpacks"]] == [("tier2", 0), ("tier5", 32)]
    sheet = "textures/bvp_image/clip/sheet_0.png"
    sizes = {t: Image.open(io.BytesIO(files[f"RP/subpacks/{t}/{sheet}"])).size for t in ("tier2", "tier5")}
    assert sizes["tier5"][0] > sizes["tier2"][0] and f"RP/{sheet}" not in files
    assert [n for n in files if n.endswith(".ogg")] == ["RP/sounds/bvp_image/clip/chunk_0.ogg"]
    assert [s["tier"] for s in report["subpacks"]] == [2, 5]
    # 1 つの大きさだけなら、ふつうのアドオンと同じ (サブパック無し)
    single, _ = convert_image_mode.build_tiered_files(sources, [(2, 64, 36)], **options)
    assert "subpacks" not in json.loads(single["RP/manifest.json"]) and f"RP/{sheet}" in single
