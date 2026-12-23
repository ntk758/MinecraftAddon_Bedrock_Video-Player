"""ブラウザ版の編集 (切り出し・縦横比・字幕): 計算 (web/clip_edit.js)、Python の字幕の直し、変換の流れへのつなぎ。"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from subtitles import MAX_CUE_CHARS, MAX_CUES, edited_cues, trim_cues  # noqa: E402

WEB = ROOT / "web"
CUES = [(0, 1000, "a"), (4000, 6000, "b"), (6000, 8000, "c"), (9500, 12000, "d")]


@pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")
def test_clip_edit_rules():
    result = subprocess.run(["node", "--test", "tests/js/clip_edit_test.mjs"], capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    assert result.returncode == 0, result.stdout + result.stderr


def test_subtitles_follow_the_trimmed_part():
    assert trim_cues(CUES, 5000, 5000) == [(0, 1000, "b"), (1000, 3000, "c"), (4500, 5000, "d")]
    assert trim_cues(CUES, 0, 100000) == CUES
    assert trim_cues(CUES, 8000, 1000) == []
    assert trim_cues([], 0, 10) == []


def test_edited_subtitles_are_checked_like_a_file():
    rows = [[5000, 6000, " second \n"], [1000, 2000, "one\ntwo\nthree"], [3000, 3000, "zero length"], [7000, 8000, "  "],
            [8000.4, 9000.6, "x" * 500], [None, 5, "broken"], "broken"]
    assert edited_cues(rows) == [(1000, 2000, "one\ntwo three"), (5000, 6000, "second"),
                                 (8000, 9001, "x" * (MAX_CUE_CHARS - 1) + "…")]
    # 打った < > は文字のまま (ファイルの字幕のタグとは違う)
    assert edited_cues([[0, 1000, "1 < 2 > 0 {b}"]]) == [(0, 1000, "1 < 2 > 0 {b}")]
    assert edited_cues([[-500, 1000, "early"]]) == [(0, 1000, "early")]
    assert edited_cues([]) is None and edited_cues([[0, 0, "x"]]) is None
    assert len(edited_cues([[n * 10, n * 10 + 5, "x"] for n in range(MAX_CUES + 10)])) == MAX_CUES


def test_the_page_passes_the_edits_to_the_conversion():
    app, worker, html = ((WEB / name).read_text(encoding="utf-8") for name in ("app.js", "worker.js", "index.html"))
    scripts = re.findall(r'<script src="([^"]+)"', html)
    assert scripts.index("clip_edit.js") < scripts.index("audio_only.js")
    assert scripts.index("ui.js") < scripts.index("timeline.js") < scripts.index("app.js")
    # コマ・音声・画像モードの取り直しは、どれも同じ範囲を使う
    assert app.count("ClipEdit.range(v") >= 3
    assert "ClipEdit.subtitleJob(" in app
    assert "subtitles.edited_cues(" in worker and "subtitles.trim_cues(" in worker
    # プレビューの元の動画も、変換した範囲だけを再生する (切り出した動画で、左の動画と右のブロックの時刻がずれていた)
    preview, ui = ((WEB / name).read_text(encoding="utf-8") for name in ("preview.js", "ui.js"))
    assert "Preview.show(msg.previews, videos, (v) => ClipEdit.range(v, durationLimit(buildSettings)))" in app
    assert "ClipEdit.playback(" in preview and "ClipEdit.playback(" in ui and "Preview.clip()" in ui
    timeline = (WEB / "timeline.js").read_text(encoding="utf-8")
    for forbidden in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "http://", "https://", "innerHTML"):
        assert forbidden not in timeline, forbidden
