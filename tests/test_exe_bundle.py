"""EXE (PyInstaller) に入れるデータファイルの検査。

v6.41.0 の EXE は screen_system.js・screen_ui.js が入っておらず、GUI では .mcaddon を作れなかった (#195)。
ここでは EXE と同じ並び (Python のモジュールと、build_standalone.bundled_data() のファイルだけ) を作り、
`--self-check` (GUI と同じ組み立て) が通ることを確かめる。
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import build_standalone
import pack_builder

ROOT = Path(__file__).resolve().parent.parent


def test_every_addon_script_is_bundled():
    bundled = {source.resolve() for source, _ in build_standalone.bundled_data()}
    for name in pack_builder.ADDON_SCRIPTS:
        assert (ROOT / name).resolve() in bundled, name
    assert pack_builder.MANIFEST.resolve() in bundled


def test_the_license_is_bundled_where_the_packs_read_it():
    """アドオンに入れる LICENSE.txt の元 (pack_metadata.LICENSE_FILE)。無いと、EXE ではどのアドオンも作れない。"""
    import pack_metadata

    assert (pack_metadata.LICENSE_FILE.resolve(), ".") in {(source.resolve(), target) for source, target in build_standalone.bundled_data()}


def test_every_image_mode_script_is_bundled_where_the_converter_reads_it():
    """画像モードのアドオンに入れるスクリプト (image_main.js・film_shots.js・IMAGE_EXTRA_SCRIPTS) は、EXE の中の
    同じ場所に入る。image_clock.js・image_screens.js を足したとき一覧に足し忘れ、EXE の画面では画像モードの
    アドオンが FileNotFoundError で作れなくなっていた (2026-12-08 の EXE の確認)。"""
    import convert_image_mode

    placed = {(source.resolve(), target) for source, target in build_standalone.bundled_data()}
    for source in (convert_image_mode.IMAGE_MAIN_SCRIPT, convert_image_mode.FILM_SHOTS_SCRIPT,
                   *convert_image_mode.IMAGE_EXTRA_SCRIPTS.values()):
        target = source.parent.resolve().relative_to(ROOT.resolve()).as_posix()
        assert (source.resolve(), target) in placed, source.name


def test_a_missing_image_mode_script_fails_the_self_check(tmp_path, monkeypatch):
    """self-check は画像モードのアドオンに入れるスクリプトも全部読む (image_main.js だけを読んでいて、上の足し忘れを
    リリースのワークフローで見つけられなかった)。"""
    import convert_image_mode
    import video_player_gui

    monkeypatch.setitem(convert_image_mode.IMAGE_EXTRA_SCRIPTS, "image_clock.js", tmp_path / "missing.js")
    assert video_player_gui.run_self_check_mode([]) == 1


def test_the_bundle_layout_can_build_an_addon(tmp_path):
    app = tmp_path / "_internal"
    app.mkdir()
    for path in ROOT.glob("*.py"):
        shutil.copy2(path, app / path.name)
    for package in ("mvcodec", "image_mode"):
        (app / package).mkdir()
        for path in (ROOT / package).glob("*.py"):
            shutil.copy2(path, app / package / path.name)
    for source, target in build_standalone.bundled_data():
        place = app / target
        place.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, place / source.name if target == "." else place, dirs_exist_ok=True)
        else:
            shutil.copy2(source, place / source.name)
    result = subprocess.run([sys.executable, "video_player_gui.py", "--self-check"], cwd=app, capture_output=True,
                            text=True, encoding="utf-8", timeout=300, check=False)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-4000:]
    assert "self-check ok" in result.stdout


def test_a_missing_script_fails_the_self_check(tmp_path, monkeypatch):
    """足りないファイルがあれば、self-check は終了コード 1 になる (リリースのワークフローが止まる)。"""
    import video_player_gui

    monkeypatch.setattr(pack_builder, "SHARED_SCRIPTS", (*pack_builder.SHARED_SCRIPTS, "missing.js"))
    assert video_player_gui.run_self_check_mode([]) == 1


def test_the_release_workflow_runs_the_self_check():
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    exe_job = text[text.index("  exe:\n"):text.index("  ci:\n")]
    assert "'--self-check'" in exe_job
    assert exe_job.index("'--self-check'") < exe_job.index("- name: Zip")


# --- FFmpeg の同梱 (ffmpeg_bundle.py。docs/superpowers/specs/2026-12-02-bundled-ffmpeg-design.md) ---

@pytest.fixture
def fake_build(tmp_path, monkeypatch):
    """PyInstaller と FFmpeg の取得・展開を、呼ばれた順を記録する偽物に差し替える。"""
    import ffmpeg_bundle

    calls = []
    dist = tmp_path / "dist" / "BlockVideoPlayer"
    monkeypatch.setattr(build_standalone, "DIST_DIR", dist)
    monkeypatch.setattr(build_standalone, "FFMPEG_CACHE", tmp_path / "cache")
    # PyInstaller があることにするのは PyInstaller の名前だけ。全部の名前で object() を返すと、ビルドの中の
    # `import torch_directml` が読む torch (torch/__init__.py も find_spec を使う) が壊れ、このファイルだけを
    # 流したときに NameError: name '_C' で落ちていた (全部のテストでは先に torch を読んだ別のテストがあって通っていた)
    real_find_spec = build_standalone.importlib.util.find_spec
    monkeypatch.setattr(build_standalone.importlib.util, "find_spec",
                        lambda name, *rest: object() if name == "PyInstaller" else real_find_spec(name, *rest))

    def pyinstaller(cmd):
        calls.append(("pyinstaller",))
        dist.mkdir(parents=True, exist_ok=True)
        (dist / "BlockVideoPlayer.exe").write_bytes(b"")

    def fetch_build(cache_dir, zip_path=None):
        calls.append(("fetch_build", cache_dir, zip_path))
        return tmp_path / "essentials.zip"

    def install(zip_path, dist_dir):
        calls.append(("install", zip_path, dist_dir))
        return dist_dir / "ffmpeg.exe"

    monkeypatch.setattr(build_standalone.subprocess, "check_call", pyinstaller)
    monkeypatch.setattr(ffmpeg_bundle, "fetch_build", fetch_build)
    monkeypatch.setattr(ffmpeg_bundle, "install", install)
    return calls, dist, tmp_path


def test_build_places_ffmpeg_next_to_the_exe(fake_build):
    calls, dist, tmp_path = fake_build
    assert build_standalone.main([]) == 0
    assert [c[0] for c in calls] == ["fetch_build", "pyinstaller", "install"]
    assert calls[0] == ("fetch_build", tmp_path / "cache", None)
    assert calls[2] == ("install", tmp_path / "essentials.zip", dist)


def test_build_uses_a_local_zip(fake_build):
    calls, _, tmp_path = fake_build
    local = tmp_path / "mine.zip"
    assert build_standalone.main(["--ffmpeg-zip", str(local)]) == 0
    assert calls[0] == ("fetch_build", tmp_path / "cache", local)


def test_no_ffmpeg_skips_it(fake_build, capsys):
    calls, _, _ = fake_build
    assert build_standalone.main(["--no-ffmpeg"]) == 0
    assert [c[0] for c in calls] == ["pyinstaller"]
    assert "FFmpeg は入っていません" in capsys.readouterr().out


def test_no_ffmpeg_and_a_local_zip_conflict(fake_build):
    with pytest.raises(SystemExit):
        build_standalone.main(["--no-ffmpeg", "--ffmpeg-zip", "x.zip"])


def test_build_fails_before_pyinstaller_when_ffmpeg_cannot_be_fetched(fake_build, monkeypatch, capsys):
    import ffmpeg_bundle

    calls, _, _ = fake_build

    def offline(cache_dir, zip_path=None):
        raise ffmpeg_bundle.BundleError("offline")

    monkeypatch.setattr(ffmpeg_bundle, "fetch_build", offline)
    assert build_standalone.main([]) == 1
    assert calls == []
    err = capsys.readouterr().err
    assert "offline" in err and "--ffmpeg-zip" in err and "--no-ffmpeg" in err


def test_the_app_finds_ffmpeg_next_to_the_exe(tmp_path, monkeypatch):
    """build_standalone が ffmpeg.exe を置く場所 (EXE の隣) を、GUI も変換モードも見る。"""
    import video_player_gui
    from mvcodec.resources import ffmpeg_found

    (tmp_path / "BlockVideoPlayer.exe").write_bytes(b"")
    (tmp_path / "ffmpeg.exe").write_bytes(b"")
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "BlockVideoPlayer.exe"))
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setenv("PATH", "")
    monkeypatch.chdir(tmp_path / "elsewhere")
    assert video_player_gui.get_ffmpeg_path() == str(tmp_path / "ffmpeg.exe")
    if os.name == "nt":
        assert ffmpeg_found("ffmpeg")


def test_a_network_error_is_reported_as_an_ffmpeg_problem(fake_build, monkeypatch, capsys):
    import urllib.error

    import ffmpeg_bundle

    def offline(cache_dir, zip_path=None):
        raise urllib.error.URLError("no route")

    monkeypatch.setattr(ffmpeg_bundle, "fetch_build", offline)
    assert build_standalone.main([]) == 1
    assert "--no-ffmpeg" in capsys.readouterr().err


def test_other_build_errors_are_not_blamed_on_ffmpeg(fake_build, monkeypatch, capsys):
    """FFmpeg と関係ない失敗 (PyInstaller・ファイルが無い) を「FFmpeg を用意できませんでした」にしない。"""
    def broken(cmd):
        raise FileNotFoundError("PyInstaller is missing")

    monkeypatch.setattr(build_standalone.subprocess, "check_call", broken)
    with pytest.raises(FileNotFoundError):
        build_standalone.main([])
    assert "FFmpeg" not in capsys.readouterr().err


# --- GPU の描き手 (wgpu-py。MMD の「GPU で速く作る」) の同梱 ---

def _pyinstaller_command(fake_build, monkeypatch, have_wgpu):
    """ビルドで PyInstaller に渡すコマンド。wgpu がビルド環境にあるかを have_wgpu にする。"""
    commands = []
    monkeypatch.setattr(build_standalone.subprocess, "check_call", commands.append)
    find_spec = build_standalone.importlib.util.find_spec
    monkeypatch.setattr(build_standalone.importlib.util, "find_spec",
                        lambda name, *rest: (object() if have_wgpu else None) if name == "wgpu" else find_spec(name, *rest))
    assert build_standalone.main(["--no-ffmpeg"]) == 0
    return commands[0]


def test_build_bundles_wgpu_when_it_is_installed(fake_build, monkeypatch, capsys):
    cmd = _pyinstaller_command(fake_build, monkeypatch, have_wgpu=True)
    assert "wgpu" in [cmd[i + 1] for i, part in enumerate(cmd) if part == "--hidden-import"]
    assert cmd[-1].endswith("video_player_gui.py")
    assert "wgpu" in capsys.readouterr().out


def test_build_without_wgpu_says_the_gpu_renderer_falls_back(fake_build, monkeypatch, capsys):
    cmd = _pyinstaller_command(fake_build, monkeypatch, have_wgpu=False)
    assert "wgpu" not in cmd
    assert "requirements-gpu-render.txt" in capsys.readouterr().out


def test_the_release_exe_has_the_gpu_renderer():
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    exe_job = text[text.index("  exe:\n"):text.index("  ci:\n")]
    install = exe_job[exe_job.index("- name: Install dependencies"):exe_job.index("- name: Build the EXE")]
    assert "requirements-gpu-render.txt" in install
    # wgpu-native の DLL が EXE に入ったことを、zip にする前に確かめる (ランナーには GPU が無いので描けはしない)
    assert "wgpu_native-release.dll" in exe_job
    assert exe_job.index("wgpu_native-release.dll") < exe_job.index("- name: Zip")
