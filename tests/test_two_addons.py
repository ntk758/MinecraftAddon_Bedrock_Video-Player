"""ワールドにアドオンを 2 つ入れたとき (モックの Minecraft、Node が要る)。

コマンド (/<接頭辞>:setup など) とスクリーンのブロックは、ワールドの中で名前が 1 つずつしか登録できない。接頭辞が同じ
アドオンを 2 つ入れると、後から読み込まれたほうが何も登録できず、画面には何も出なかった (コンテンツログだけ)。
モックで確かめているのは、登録に失敗した後の動き。登録に失敗することは、実機の記録 (docs/TESTING.md の 7 の記録、
2026-12-08) による。
"""
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT))

from gui_i18n import LOCALES  # noqa: E402
from pack_builder import build_addon  # noqa: E402
from test_image_main import run as run_image  # noqa: E402
from test_playback_control import scene  # noqa: E402,F401 (scene はフィクスチャ)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

NOTICE = "bvp.screen.prefix_taken"


def load_two(work, frames, first, second, *node_args):
    """接頭辞 first (動画 one) と second (動画 two) のアドオンを組み立てて、同じワールドに読み込む。"""
    for folder, namespace, video_id in (("a", first, "one"), ("b", second, "two")):
        output = work / f"{folder}.mcaddon"
        (work / folder).mkdir(parents=True)
        build_addon(output, [{"id": video_id, "title": f"Video {video_id}", "frames_js": frames.read_text(encoding="utf-8")}],
                    f"Pack {folder}", namespace)
        with zipfile.ZipFile(output) as archive:
            for name in archive.namelist():
                if name.startswith("BP/scripts/"):
                    (work / folder / Path(name).name).write_bytes(archive.read(name))
    for module in ("server", "server-ui"):
        target = work / "node_modules" / "@minecraft" / module
        target.mkdir(parents=True)
        (target / "package.json").write_text(json.dumps({"name": f"@minecraft/{module}", "type": "module", "main": "index.js"}))
        shutil.copy(ROOT / "tests" / "js" / "minecraft_mock" / f"{module}.js", target / "index.js")
    (work / "package.json").write_text('{"type": "module"}')
    shutil.copy(ROOT / "tests" / "js" / "two_addons.mjs", work / "two_addons.mjs")
    result = subprocess.run(["node", "two_addons.mjs", *node_args], cwd=work, capture_output=True, text=True,
                            encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def keys(messages):
    return [(m.get("to"), part["translate"]) for m in messages for part in m["rawtext"] if "translate" in part]


def test_the_second_addon_with_the_same_prefix_says_why_it_does_not_work(scene, tmp_path):
    path, _ = scene
    out = load_two(tmp_path, path, "badapple", "badapple")
    # コマンドは 1 つ目のものだけ。2 つ目の動画は出ない
    assert out["commands"] == out["first"]
    assert "Video one" in out["lists"]["badapple:list"] and "Video two" not in out["lists"]["badapple:list"]
    # 2 つ目は、使えないコマンドの案内 (welcome) の代わりに、理由を出す。1 つ目は今までどおり案内する
    assert sorted(keys(out["onJoin"])) == [("player", NOTICE), ("player", "bvp.welcome")]
    notice = next(m for m in out["onJoin"] if NOTICE in json.dumps(m))
    # 接頭辞と、どのアドオンか分かるように最初の動画の名前
    assert [part["text"] for part in notice["rawtext"][1]["with"]["rawtext"]] == ["badapple", "Video two"]


def test_two_prefixes_work_side_by_side(scene, tmp_path):
    path, _ = scene
    out = load_two(tmp_path, path, "badapple", "movie")
    assert out["warnings"] == []
    assert out["components"] == ["badapple:screen_controller", "movie:screen_controller"]
    assert "Video one" in out["lists"]["badapple:list"] and "Video two" in out["lists"]["movie:list"]
    assert NOTICE not in [key for _, key in keys(out["onJoin"])]


def test_only_operators_see_the_notice(scene, tmp_path):
    """直せるのはワールドの持ち主なので、来た人には出さない。"""
    path, _ = scene
    out = load_two(tmp_path, path, "badapple", "badapple", "guests")
    assert [to for to, key in keys(out["onJoin"]) if key == NOTICE] == ["player"]


@pytest.mark.parametrize("taken", [True, False])
def test_an_image_mode_addon_says_why_too(tmp_path, taken):
    steps = [{"prefixTaken": taken}, {"join": True}, {"settle": 60}]
    out = run_image(tmp_path, steps)
    assert (NOTICE in out["log"]["playerMessages"]) is taken


@pytest.mark.parametrize("language", sorted(LOCALES))
def test_the_notice_names_the_prefix_and_the_addon_in_every_language(language):
    assert set(re.findall(r"%\d", LOCALES[language]["addon.screen.prefix_taken"])) == {"%1", "%2"}
