"""ブラウザ版の worker (web/worker.js) が、出来たファイルを画面に渡す順番のテスト (#254・#256)。

ブロックモードのアドオンは、出来たらすぐに渡す。その後の画像モードのアドオンとワールドでメモリが足りなくなって
worker が止まっても、出来ていたアドオンは保存できる。"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def deliver(image="ok", world="ok", **settings):
    options = {"settings": {"packName": "Demo", "imageMode": True, "worldFile": "cinema", "target": "latest", **settings},
               "image": image, "world": world}
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "web_worker.mjs"), str(ROOT / "web"), json.dumps(options)],
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def files(messages):
    return [(m["kind"], m["bytes"]) for m in messages if m["type"] == "file"]


def test_each_file_is_sent_as_soon_as_it_is_made():
    messages = deliver()
    assert files(messages) == [("addon", "ADDON"), ("imageAddon", "IMAGE"), ("world", "WORLD")]
    first = messages[0]
    # 先に渡すものだけで、画面は保存の欄とプレビューを出せる
    assert (first["kind"], first["previews"], first["skipped"], first["moved"]) == ("addon", ["preview"], ["skipped"], 1)
    assert messages[-1]["type"] == "done" and not messages[-1].get("restart")


def test_a_world_that_fails_leaves_the_other_files():
    messages = deliver(world="fails")
    assert files(messages) == [("addon", "ADDON"), ("imageAddon", "IMAGE")]
    assert [m["key"] for m in messages if m["type"] == "log" and m.get("key")] == ["build.world_failed"]
    assert messages[-1]["type"] == "done"


def test_a_python_that_died_is_started_again_for_the_next_build():
    """メモリが足りずに Python が止まると、その後の作成はページを読み込み直すまで全部失敗する。画面に起動し直してもらう。"""
    messages = deliver(world="dies")
    assert files(messages) == [("addon", "ADDON"), ("imageAddon", "IMAGE")]
    assert messages[-1]["type"] == "done" and messages[-1]["restart"] is True


@pytest.mark.parametrize("settings", [{"worldFile": "off"}, {"target": "legacy"}])
def test_no_world_when_it_is_not_wanted_or_cannot_work(settings):
    assert files(deliver(**settings)) == [("addon", "ADDON"), ("imageAddon", "IMAGE")]


def test_the_page_keeps_the_files_when_the_worker_stops():
    """worker が落ちたとき (onerror・onmessageerror)、アドオンが届いていれば失敗にせず、届いた分で終える。"""
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    start = app[app.index("function startWorker()"):app.index("function restartWorker()")]
    assert start.count("workerLost(") == 2 and "web.worker_crashed" not in start
    lost = app[app.index("function workerLost("):]
    lost = lost[:lost.index("\n}")]
    assert 'stopped(error, t("web.worker_crashed", { error }))' in lost
    # worker が失敗を知らせてきたときも同じ
    assert 'msg.type === "error") { stopped(msg.text, msg.text)' in start
    lost = app[app.index("function stopped("):]
    lost = lost[:lost.index("\n}")]
    # 前に作ったときのファイルを、今回できたものとして出さない
    begin = app[app.index("  building = true;"):]
    assert "built = {};" in begin[:begin.index("await")]
    assert "built.addon" in lost and "finish()" in lost and "web.rest_stopped" in lost and "failed(reason)" in lost
