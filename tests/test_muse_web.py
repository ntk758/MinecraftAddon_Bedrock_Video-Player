"""外部の監査 (muse、2026-11) で見つかったブラウザ版の問題の回帰テスト (ネットワークもブラウザも使わない所)。

切れた動画・中止・1 本の失敗・設定の保存などの動きは、組み立てたサイトをブラウザで動かして確かめた (PR の説明)。
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_pyodide  # noqa: E402
import pack_builder  # noqa: E402

WEB = ROOT / "web"


def test_pyodide_files_are_pinned():
    """サイトに置く Pyodide の本体は SHA-256 を決めてある (#175)。版は worker.js と同じ。"""
    assert set(fetch_pyodide.CORE_FILES) == {"pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip",
                                             "pyodide-lock.json"}
    assert all(re.fullmatch(r"[0-9a-f]{64}", value) for value in fetch_pyodide.CORE_FILES.values())
    worker = (WEB / "worker.js").read_text(encoding="utf-8")
    assert f'const PYODIDE_VERSION = "{fetch_pyodide.PYODIDE_VERSION}";' in worker
    assert 'loadPackage(["numpy", "pillow"])' in worker and set(fetch_pyodide.PACKAGES) == {"numpy", "pillow"}


def test_packages_follow_their_dependencies():
    lock = {"packages": {"numpy": {"file_name": "numpy.whl", "sha256": "a" * 64, "depends": []},
                         "pillow": {"file_name": "pillow.whl", "sha256": "b" * 64, "depends": ["zlib"]},
                         "zlib": {"file_name": "zlib.whl", "sha256": "c" * 64, "depends": []}}}
    assert fetch_pyodide.package_files(lock) == {"numpy.whl": "a" * 64, "pillow.whl": "b" * 64, "zlib.whl": "c" * 64}


def test_a_changed_file_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_pyodide, "fetch", lambda name, cache: b"tampered")
    assert fetch_pyodide.main(["--out", str(tmp_path / "pyodide")]) == 1


def test_the_site_gets_pyodide_and_is_rebuilt_for_the_screen_scripts():
    pages = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "python scripts/fetch_pyodide.py --out web_dist/pyodide" in pages
    assert pages.index("scripts/build_web.py --out web_dist") < pages.index("scripts/fetch_pyodide.py --out web_dist/pyodide")
    for path in ("'image_mode/**'", "'scripts/fetch_pyodide.py'", *(f"'{name}'" for name in pack_builder.ADDON_SCRIPTS)):
        assert path in pages, path


def test_the_worker_clears_old_frames_before_writing():
    """失敗した前の作成のコマが残り、次の作成に混ざっていた (#171・#203)。書く前と、1 本を作り終えた後に消す。"""
    worker = (WEB / "worker.js").read_text(encoding="utf-8")
    job = worker[worker.index("for (const [n, job] of jobs.entries())"):]
    assert job.index("clearWorkDir(pyodide, dir);") < job.index("pyodide.FS.writeFile(`${dir}/frame_")
    assert "} finally {\n        clearWorkDir(pyodide, dir);" in job.replace("\r\n", "\n")


def test_the_worker_keeps_the_frames_that_image_mode_still_needs():
    """画像モードのアドオンは、ブロックモードの変換の後に同じコマから作る (buildImageAddon)。#174 でコマを Pyodide の
    MEMFS に写した直後に手放すようにしてから、画像モードは手放した (null の) コマを読み、動画からは必ず作れなくなっていた
    (v6.41.1〜v6.42.0。リリース前の QA で、組み立てたサイトで実際に作って見つけた)。画像モードのときだけ残す。"""
    worker = (WEB / "worker.js").read_text(encoding="utf-8")
    loop = worker[worker.index("job.frames.forEach((ppm, i) => {"):]
    loop = loop[:loop.index("});")]
    # 高画質の画像モード (web/image_frames.js) で取り直した動画 (job.imageFrames) は、画像モードもこのコマを使わないので手放してよい
    keep = "if (!s.imageMode || job.imageFrames) job.frames[i] = null;"
    assert keep in loop
    assert "job.frames[i] = null;" not in loop.replace(keep, "")


def test_app_limits_match_the_converter():
    from mvcodec import limits

    app = (WEB / "app.js").read_text(encoding="utf-8")
    assert f"const MAX_ID_LENGTH = {limits.MAX_ID_LENGTH};" in app
    assert f"const DEFAULT_ID_LENGTH = {limits.DEFAULT_ID_LENGTH};" in app


def test_a_failed_pages_deploy_is_tried_again():
    """v6.46.0 の公開で deploy-pages が「成果物が見つからない」で一度だけ落ち、サイトが v6.45.0 のまま残った (#241)。
    1 回目が落ちたら少し待ってもう一度だけ公開し、2 回目も落ちたら job を失敗にする。"""
    pages = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    first = pages[pages.index("- id: deployment\n"):]
    first = first[:first.index("\n\n") if "\n\n" in first else len(first)]
    assert "uses: actions/deploy-pages@v4" in first and "continue-on-error: true" in first
    retry = pages[pages.index("- id: deployment_retry"):]
    assert "if: steps.deployment.outcome == 'failure'" in retry
    assert "uses: actions/deploy-pages@v4" in retry and "continue-on-error" not in retry
    assert "sleep" in pages[pages.index("- id: deployment\n"):pages.index("- id: deployment_retry")]
    assert "steps.deployment_retry.outputs.page_url" in pages
