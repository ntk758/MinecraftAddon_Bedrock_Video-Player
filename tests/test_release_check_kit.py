"""scripts/release_check_kit.py (リリースごとの 10 分の実機チェックの準備、TODO.md の P0-5) のテスト。"""
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import release_check_kit as kit  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")


def test_record_header_matches_testing_md():
    # 下書きの表の列は、docs/TESTING.md の 2.0 の表と同じ (TESTING.md の列を変えたら下書きも変わる)
    header = kit.record_header()
    assert header.startswith("| 版 | 日付 |") and "EXE (C3)" in header
    testing = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    assert header in testing.splitlines()


def test_checklist_items_come_from_testing_md():
    items = kit.checklist_items()
    ids = [item[0] for item in items]
    assert ids[:8] == [f"B{i}" for i in range(1, 9)]
    assert [i for i in ids if i.startswith("I")] == [f"I{i}" for i in range(1, 8)]
    assert ids[-3:] == ["C1", "C2", "C3"]
    assert all(operation and expected for _id, operation, expected in items)


def test_draft_has_an_empty_row_for_the_version_and_every_item():
    text = kit.draft_markdown("v9.9.9")
    lines = text.splitlines()
    header = kit.record_header()
    row = lines[lines.index(header) + 2]
    assert row.startswith("| v9.9.9 |") and row.count("|") == header.count("|")
    for item_id, _op, _exp in kit.checklist_items():
        assert f"| {item_id} |" in text


def test_image_addon_uses_its_own_namespace(tmp_path, monkeypatch):
    # GUI と同じく画像モードは <接頭辞>_img。同じ名前空間だと、両方入れたときに <接頭辞>:video_screen が
    # ブロックモードのものとぶつかる (2026-12-08 にゲームの中で見つけた)
    calls = []
    monkeypatch.setattr(kit, "_run", lambda args: calls.append([str(a) for a in args]))
    monkeypatch.setattr(kit, "_block_addon", lambda video, out, temp: None)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    kit.build_kit("v9.9.9", tmp_path / "out", video=video)
    image_call = next(c for c in calls if c[1].endswith("convert_image_mode.py"))
    assert image_call[image_call.index("--namespace") + 1] == f"{kit.NAMESPACE}_img"


@needs_ffmpeg
def test_build_kit_makes_both_addons_and_the_draft(tmp_path):
    video = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=192x108:r=10:d=2",
                    "-f", "lavfi", "-i", "sine=f=440:d=2", "-shortest", "-pix_fmt", "yuv420p", str(video)], check=True)
    made = kit.build_kit("v9.9.9", tmp_path / "out", video=video)
    block, image, draft = Path(made["block"]), Path(made["image"]), Path(made["draft"])
    for addon in (block, image):
        with zipfile.ZipFile(addon) as z:
            assert any(name.endswith("manifest.json") for name in z.namelist())
    with zipfile.ZipFile(block) as z:
        assert any("sounds" in name and name.endswith(".ogg") for name in z.namelist())
    assert draft.read_text(encoding="utf-8").count("| v9.9.9 |") == 1


def test_cli_refuses_a_missing_video(tmp_path, capsys):
    assert kit.main(["--version", "v1", "--out", str(tmp_path), "--video", str(tmp_path / "none.mp4")]) == 1
    assert "見つかりません" in capsys.readouterr().err
