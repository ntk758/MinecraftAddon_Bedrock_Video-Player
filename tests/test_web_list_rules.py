"""ブラウザ版の一覧と負荷の目安の決まり (web/list_rules.js) のテスト。v6.43.0 の総合テストで見つかった表示の問題:

- 同じファイルをもう一度足すと「一覧に追加しました: 1」と出るのに、一覧は 1 件のままに見えた
- 幅が負・FPS が 0 のとき、負荷の目安が「-0 blocks/s」になった
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pack_builder  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def run(calls):
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "list_rules.mjs"), str(ROOT / "web" / "list_rules.js"),
                             json.dumps(calls)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def file(name, size=100, modified=1):
    return {"name": name, "size": size, "lastModified": modified}


def test_the_same_file_is_not_added_twice():
    out = run([["splitDuplicates", [file("test.mp4")], [file("test.mp4"), file("other.mp4")]]])
    assert out == [{"fresh": ["other.mp4"], "duplicates": ["test.mp4"]}]


def test_a_file_chosen_twice_at_once_is_added_once():
    out = run([["splitDuplicates", [], [file("a.mp4"), file("a.mp4")]]])
    assert out == [{"fresh": ["a.mp4"], "duplicates": ["a.mp4"]}]


def test_a_different_file_with_the_same_name_is_still_added():
    """別のフォルダの同じ名前の動画 (大きさか更新日時が違う) は別の動画 (ID は test_2 などになる)。"""
    out = run([["splitDuplicates", [file("test.mp4")], [file("test.mp4", size=200), file("test.mp4", modified=2)]]])
    assert out == [{"fresh": ["test.mp4", "test.mp4"], "duplicates": []}]


def test_downloads_have_a_readable_file_name():
    """英数字の無いパック名 (日本語だけなど) では、ファイル名が「_.mcaddon」だけになっていた。接頭辞の名前にする。"""
    out = run([["fileName", name, "my_movie"] for name in
               ("Block & Image Video Player", "bad-apple v1.2", "テスト", "ライブ 2026!", "…", "  _x_ ")])
    assert out == ["Block_Image_Video_Player", "bad-apple_v1.2", "my_movie", "2026", "my_movie", "x"]


@pytest.mark.parametrize("settings, blocks", [
    ({"width": 64, "height": 36, "fps": 20, "mode": "screen"}, 46080),
    ({"width": 64, "height": 36, "fps": 20, "mode": "relief"}, 92160),
    ({"width": -5, "height": 36, "fps": 20, "mode": "screen"}, None),
    ({"width": 64, "height": 36, "fps": 0, "mode": "screen"}, None),
    ({"width": 0, "height": 36, "fps": 20, "mode": "screen"}, None),
    ({"width": None, "height": 36, "fps": 20, "mode": "screen"}, None),
])
def test_blocks_per_second_is_only_counted_for_usable_settings(settings, blocks):
    assert run([["blocksPerSecond", settings]]) == [blocks]


@pytest.mark.parametrize("target, chosen, made", [
    ("latest", "cinema", "cinema"), ("latest", "off", "off"), ("legacy", "cinema", "off"), ("legacy", "none", "off"),
])
def test_no_world_file_for_older_versions(target, chosen, made):
    """古い版向けのアドオンはチートと /scriptevent で操作するが、ワールドのファイルはチートなしで、会場も無い (#254)。"""
    assert run([["worldFile", target, chosen]]) == [made]


@pytest.mark.parametrize("pre, shown", [("", "v9.8.7"), ("beta.1", "v9.8.7-beta.1"), ("rc.2", "v9.8.7-rc.2")])
def test_the_version_on_the_page_names_the_prerelease(pre, shown):
    """Windows 版 (pack_metadata.release_text) と同じ。前は PRERELEASE を読まず、正式な版に見えた (#264)。"""
    source = (ROOT / "pack_metadata.py").read_text(encoding="utf-8")
    source = source[:source.index("RELEASE_NOTES")]  # コマンドラインで渡せる長さにする
    source = re.sub(r"(?m)^PACK_VERSION = .*$", "PACK_VERSION = (9, 8, 7)", source)
    source = re.sub(r"(?m)^PRERELEASE = .*$", f'PRERELEASE = "{pre}"', source)
    assert run([["versionText", source], ["versionText", "<html>"]]) == [shown, ""]


@pytest.mark.parametrize("name, namespace, shown", [
    ("My Movie", "badapple", True),
    ("My Movie", "movie", False),
    ("Block & Image Video Player", "badapple", False),
    ("Block Video Player", "badapple", False),   # 前の既定の名前 (UUID は今の既定と同じ)
    ("  ", "badapple", False),                    # 空なら既定の名前で作る
])
def test_a_new_pack_name_with_the_default_prefix_gets_a_hint(name, namespace, shown):
    """名前だけ変えると別のパックになるが、接頭辞が同じなので、1 つのワールドでは片方が動かない。Windows 版と同じ決まり。"""
    assert run([["sharesDefaultPrefix", name, namespace]]) == [shown]
    assert pack_builder.shares_default_prefix(name, namespace) is shown
