"""ブラウザ版の人物の切り抜き (web/cutout.js) のテスト。

AI のモデルと実行部品 (onnxruntime-web) は scripts/fetch_cutout.py が取ってくる (リポジトリには置かない)。ここではモックで、
モデルに渡す形・範囲の動画の作り方・部品の無いサイトでの動きを確かめる。本物のモデルの出来はここでは分からない。
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build_web  # noqa: E402
import fetch_cutout  # noqa: E402
import gui_i18n  # noqa: E402
from mvcodec import person  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")
APP = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
WORKER = (ROOT / "web" / "worker.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
GREY = [90, 90, 90]
LEFT = {"box": [0, 0, 0.5, 1], "value": 1}
NOBODY = {"box": [0, 0, 0, 0], "value": 0}


def run(query):
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "cutout.mjs"), str(ROOT / "web" / "cutout.js")],
                            input=json.dumps(query), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def track(**options):
    return run({"tracks": [{"width": 8, "height": 4, "colours": [GREY], "answers": [LEFT], **options}]})["tracks"][0]


@needs_node
def test_the_smoothing_matches_the_windows_version():
    assert run({})["constants"] == {"smoothing": person.MASK_SMOOTHING, "follow": person.MASK_FOLLOW,
                                    "cut": person.SCENE_CUT_DIFF, "minArea": person.ANIME_MIN_AREA}


@needs_node
def test_the_mode_is_offered_only_when_the_site_has_the_files():
    assert run({"config": {"goatcounter": ""}})["available"] is False
    assert run({"config": {"cutout": True}})["available"] is True


@needs_node
def test_the_model_gets_a_square_rgb_picture_from_0_to_1():
    out = track(colours=[[255, 51, 0]])
    side = run({})["size"]
    assert out["log"]["runs"] == [{"type": "float32", "dims": [1, 3, side, side], "first": [1, pytest.approx(0.2), 0]}]
    assert out["log"]["disposed"] == 2    # 入力と出力。Wasm のメモリを毎コマ返す


@needs_node
def test_the_mask_is_shrunk_to_the_size_of_the_frames():
    mask = np.array(track()["masks"][0]).reshape(4, 8)
    assert (mask[:, :4] == 255).all() and (mask[:, 4:] == 0).all()
    # 半分だけかかるマスは、面積の割合になる
    half = np.array(track(width=5)["masks"][0]).reshape(4, 5)
    assert half[0].tolist() == [255, 255, pytest.approx(128, abs=2), 0, 0]


@needs_node
def test_the_files_come_from_the_same_site_and_are_loaded_once():
    out = track(colours=[GREY] * 3, attempts=2)
    assert out["log"]["scripts"] == ["https://example.test/tool/cutout/ort.wasm.min.js"]
    assert out["log"]["sessions"] == [["https://example.test/tool/cutout/person.onnx", {"executionProviders": ["wasm"]}]]
    assert out["wasm"] == {"wasmPaths": "https://example.test/tool/cutout/", "numThreads": 1}
    assert len(out["masks"]) == 6


@needs_node
def test_a_failed_load_is_reported_and_can_be_tried_again():
    out = track(failures=1, attempts=2)
    assert out["errors"] == ["no wasm"] and len(out["masks"]) == 1
    assert track(noScript=True)["errors"] == ["404"]


@needs_node
def test_small_flicker_is_smoothed_but_a_real_change_is_followed():
    near = {"box": [0, 0, 1, 1], "value": 0.8}
    out = track(colours=[GREY] * 2, answers=[{"box": [0, 0, 1, 1], "value": 0.9}, near])
    keep = person.MASK_SMOOTHING * (1 - 0.1 / person.MASK_FOLLOW)
    assert out["masks"][1][0] == pytest.approx(255 * (keep * 0.9 + (1 - keep) * 0.8), abs=1)
    far = track(colours=[GREY] * 2, answers=[LEFT, NOBODY])
    assert max(far["masks"][1]) == 0


@needs_node
def test_a_new_scene_does_not_keep_the_old_shape():
    answers = [{"box": [0, 0, 1, 1], "value": 0.9}, {"box": [0, 0, 1, 1], "value": 0.8}]
    out = track(colours=[[0, 0, 0], [200, 200, 200]], answers=answers)
    assert out["masks"][1][0] == pytest.approx(255 * 0.8, abs=1)


@needs_node
def test_frames_without_a_person_are_counted():
    out = track(colours=[GREY] * 4, answers=[LEFT, NOBODY, NOBODY, LEFT])
    assert out["summary"] == {"frames": 4, "empty": 2}


# --- 画面と worker ---

def test_the_page_offers_the_same_mode_as_the_windows_version():
    mode = HTML[HTML.index('<select id="mode">'):]
    mode = mode[:mode.index("</select>")]
    assert re.search(r'<option value="person" data-i18n="mode\.person">', mode)
    scripts = re.findall(r'<script src="([^"]+)"', HTML)
    assert scripts.index("config.js") < scripts.index("cutout.js") < scripts.index("app.js")


def test_the_mode_is_removed_before_the_saved_settings_are_restored():
    assert "Cutout.available()" in APP
    assert APP.index('option[value="person"]') < APP.rindex("restoreSettings();")


def test_the_worker_turns_the_masks_into_an_inflated_shape():
    args = WORKER[WORKER.index("function convertArgs"):WORKER.index("function convertBackground")]
    assert '"--mask-dir"' in args and '"inflate"' in args


def test_the_background_video_is_never_cut_out():
    background = APP[APP.index("async function extractBackground"):]
    assert 'mode: "screen"' in background[:background.index("\n}")]


def test_every_language_has_the_messages():
    for path in sorted((ROOT / "locales").glob("*.json")):
        texts = json.loads(path.read_text(encoding="utf-8"))
        for key, names in {"web.cutout_loading": (), "web.cutout_failed": ("error",), "web.cutout_none": (),
                           "web.cutout_some": ("percent",)}.items():
            assert all("{" + name + "}" in texts[key] for name in names), (path.name, key)
    assert len(gui_i18n.LANGUAGE_ORDER) == len(list((ROOT / "locales").glob("*.json")))


# --- 部品を取ってくる ---

def test_the_files_are_pinned_by_version_and_checksum():
    assert set(fetch_cutout.FILES) == {"ort.wasm.min.js", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm", "person.onnx"}
    for url, checksum in fetch_cutout.FILES.values():
        assert re.fullmatch(r"[0-9a-f]{64}", checksum)
        assert re.search(r"@\d+\.\d+\.\d+/|/resolve/[0-9a-f]{40}/", url), url    # 中身が後から変わらない場所


def test_a_changed_download_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_cutout, "fetch", lambda url: b"tampered")
    assert fetch_cutout.main(["--out", str(tmp_path / "cutout")]) == 1
    assert not (tmp_path / "cutout").exists()
    assert "SHA-256" in capsys.readouterr().err


def test_a_folder_with_other_files_is_never_emptied(tmp_path, monkeypatch, capsys):
    """--out に作業中のフォルダを渡しても、中のファイルを消さない。"""
    monkeypatch.setattr(fetch_cutout, "fetch", lambda url: b"x")
    monkeypatch.setattr(fetch_cutout, "FILES", {"person.onnx": ("https://example.invalid/m", fetch_cutout.sha256(b"x"))})
    (tmp_path / "notes.txt").write_text("mine", encoding="utf-8")
    assert fetch_cutout.main(["--out", str(tmp_path)]) == 1
    assert "notes.txt" in capsys.readouterr().err
    assert [p.name for p in tmp_path.iterdir()] == ["notes.txt"]
    (tmp_path / "notes.txt").unlink()
    assert fetch_cutout.main(["--out", str(tmp_path)]) == 0
    assert fetch_cutout.main(["--out", str(tmp_path)]) == 0  # 前に取ってきたものは入れ替える


def test_the_site_gets_the_files_with_their_licences(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_cutout, "fetch", lambda url: url.encode())
    monkeypatch.setattr(fetch_cutout, "FILES", {name: (url, fetch_cutout.sha256(url.encode()))
                                                for name, (url, _sum) in fetch_cutout.FILES.items()})
    files = tmp_path / "files"
    assert fetch_cutout.main(["--out", str(files)]) == 0
    notice = (files / "LICENSES.txt").read_text(encoding="utf-8")
    assert "Copyright (c) Microsoft Corporation" in notice and "Apache License" in notice and "MediaPipe" in notice
    site = build_web.build(tmp_path / "site", cutout=files)
    assert '"cutout": true' in (site / "config.js").read_text(encoding="utf-8")
    assert {p.name for p in (site / "cutout").iterdir()} == {*fetch_cutout.FILES, "LICENSES.txt"}
    plain = build_web.build(tmp_path / "plain")
    assert "cutout" not in (plain / "config.js").read_text(encoding="utf-8") and not (plain / "cutout").exists()


def test_an_incomplete_folder_is_refused_before_the_site_is_built(tmp_path):
    (tmp_path / "files").mkdir()
    with pytest.raises(ValueError, match="person.onnx"):
        build_web.build(tmp_path / "site", cutout=tmp_path / "files")
    assert not (tmp_path / "site").exists()
