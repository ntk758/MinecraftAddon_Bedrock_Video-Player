"""ブラウザ版の「URL から追加」(web/url_fetch.js、スクリーンシステムの Phase 5 の案 A) のテスト。

node で偽の fetch を渡して動かす。ネットワークは使わない。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def run(query):
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "url_fetch.mjs"), str(ROOT / "web" / "url_fetch.js")],
                            input=json.dumps({"validate": [], "fetch": [], **query}), capture_output=True, text=True,
                            encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_urls_are_checked_like_the_windows_version():
    good = ["https://example.com/a.mp4", "http://example.com/a.mp4", " https://example.com/a.mp4 "]
    bad = ["file:///C:/a.mp4", "ftp://example.com/a.mp4", "javascript:alert(1)", "", "https://example.com/a b.mp4",
           "https://example.com/a\n.mp4", "example.com/a.mp4", "https://example.com/" + "a" * 2030,
           "data:video/mp4;base64,AAAA", "blob:https://example.com/1"]
    out = run({"validate": good + bad})["validate"]
    assert [o.get("ok") for o in out[:3]] == [g.strip() for g in good]
    assert all(o.get("key") == "web.url_bad" for o in out[3:])


def video(**response):
    return {"url": "https://example.com/clip.mp4", "response": {"status": 200, **response}}


def test_a_video_becomes_a_file_with_our_own_name():
    out = run({"fetch": [video(type="video/mp4", length=3000, chunks=[1000, 2000])]})["fetch"][0]
    assert out["name"] == "download_20261207_010203.mp4" and out["size"] == 3000 and out["type"] == "video/mp4"
    assert out["progress"][-1] == [3000, 3000]
    # 送るのは URL だけ (クッキーなどの資格情報は付けない)
    assert out["seen"] == [{"url": "https://example.com/clip.mp4", "credentials": "omit", "redirect": "follow"}]


def test_the_extension_falls_back_to_the_url_then_bin():
    out = run({"fetch": [video(type="application/octet-stream", chunks=[10]),
                         {"url": "https://example.com/x", "response": {"status": 200, "chunks": [10]}}]})["fetch"]
    assert out[0]["name"].endswith(".mp4") and out[1]["name"].endswith(".bin")


def test_a_site_that_does_not_allow_it_says_so():
    """CORS で読めない (fetch が TypeError) ときは「保存してから選んでください」の知らせ。"""
    assert run({"fetch": [video(throws=True)]})["fetch"][0]["key"] == "web.url_cors"


@pytest.mark.parametrize("response, key", [
    ({"status": 404}, "web.url_failed"),
    ({"type": "text/html", "chunks": [10]}, "web.url_not_video"),
    ({"type": "video/mp4", "length": 5000, "chunks": [5000]}, "web.url_too_big"),
    ({"type": "video/mp4", "chunks": [3000, 3000]}, "web.url_too_big"),
])
def test_failures_have_their_own_message(response, key):
    out = run({"fetch": [{**video(**response), "maxBytes": 4000}]})["fetch"][0]
    assert out.get("key") == key


def test_a_connection_cut_while_reading_is_a_failed_fetch():
    """読んでいる途中で切れた (ブラウザは TypeError を出す) ら web.url_failed。以前は key の無い TypeError がそのまま出ていた。"""
    out = run({"fetch": [video(type="video/mp4", chunks=[1000, 1000], cutAfter=1)]})["fetch"][0]
    assert out.get("key") == "web.url_failed"


def test_stopping_while_reading_stays_a_stop():
    """止めた (AbortError) ときは失敗の知らせに変えない (取得の始めで止めたときと同じ)。"""
    out = run({"fetch": [video(type="video/mp4", chunks=[1000, 1000], cutAfter=1, cutName="AbortError")]})["fetch"][0]
    assert out.get("name") == "AbortError" and out.get("key") is None


def run_ui(responses):
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "url_fetch_ui.mjs"), str(ROOT / "web" / "url_fetch.js")],
                            input=json.dumps(responses), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_a_failure_is_announced_as_an_alert_and_progress_as_a_status():
    """失敗の知らせは role="alert" (すぐ読み上げる)、取得中と取り込めたときは role="status" (premium-vanilla-ui の決まり)。
    読み上げに間に合うよう、役割は文字を入れる前に変える。"""
    failed, fetched = run_ui([{"status": 404}, {"status": 200, "type": "video/mp4", "chunks": [10]}])
    assert failed["said"] == [{"text": "web.url_fetching", "role": "status", "live": "polite"},
                              {"text": "web.url_failed", "role": "alert", "live": "assertive"}]
    assert failed["files"] == 0
    assert fetched["said"][0] == {"text": "web.url_fetching", "role": "status", "live": "polite"}
    assert fetched["said"][-1] == {"text": "", "role": "status", "live": "polite"}
    assert fetched["files"] == 1


def test_a_bad_url_is_refused_before_fetching():
    out = run({"fetch": [{"url": "file:///C:/a.mp4", "response": {"status": 200}}]})["fetch"][0]
    assert out["key"] == "web.url_bad" and out["seen"] == []


def test_fetching_needs_the_rights_check_and_a_url():
    out = run({"canFetch": [["https://example.com/a.mp4", True], ["https://example.com/a.mp4", False], [" ", True]]})
    assert out["canFetch"] == [True, False, False]


def test_the_page_has_the_url_form():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    for element_id in ("urlBox", "urlInput", "urlRights", "urlFetch", "urlStatus"):
        assert f'id="{element_id}"' in html
    assert html.index('src="url_fetch.js"') < html.index('src="app.js"')
