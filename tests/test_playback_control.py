"""再生操作の結合テスト: シーク中の再開、置けなかったマスのクリア、動画の切り替え、tickingarea の後片付け。

main.js をモックの Minecraft (tests/js/minecraft_mock) で手順どおりに操作する (tests/js/drive_main.mjs)。
"""
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mvcodec.decode import iter_decoded_frames  # noqa: E402
from test_codec_v4 import HEIGHT, WIDTH, make_scene_frames, run_convert  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def drive(work, videos, steps, prepare=None, listing_extra=None, subtitles=None):
    """videos ({動画ID: frames_*.js}) を収録したアドオンを、steps のとおりに操作した結果を返す。
    prepare(work) があれば、アドオン一式を work に置いた後、動かす前に呼ぶ (main.js・codec.js を書き換えて計測を足すときなど)。
    listing_extra: {動画ID: {項目: 値}} を VIDEO_LIST のその動画に足す (audio_chunks など)。
    subtitles: {動画ID: [(始まりのミリ秒, 終わりのミリ秒, 文)]} があれば、pack_builder と同じく subs_<ID>.js と SUBTITLES を書く
    (無ければ videos.js に SUBTITLES は無い。古いアドオンと同じ)。
    """
    work.mkdir(parents=True)
    for name in ("main.js", "codec.js", "screen_system.js", "screen_ui.js", "film_shots.js"):
        shutil.copy(ROOT / name, work / name)
    shutil.copy(ROOT / "tests" / "js" / "drive_main.mjs", work / "drive_main.mjs")
    imports, entries, listing = [], [], []
    for n, (video_id, path) in enumerate(videos.items()):
        shutil.copy(path, work / f"frames_{video_id}.js")
        imports.append(f'import {{ FRAME_DATA as v{n} }} from "./frames_{video_id}.js";')
        entries.append(f'"{video_id}": v{n}')
        extra = "".join(f", {key}: {json.dumps(value)}" for key, value in (listing_extra or {}).get(video_id, {}).items())
        listing.append(f'{{ id: "{video_id}", title: "{video_id}", frame_count: v{n}.frame_count, '
                       f'width: v{n}.width, height: v{n}.height{extra} }}')
    subtitle_lines = ""
    if subtitles is not None:
        from pack_builder import subtitles_js

        for video_id, cues in subtitles.items():
            (work / f"subs_{video_id}.js").write_text(subtitles_js(cues), encoding="utf-8")
            imports.append(f'import {{ SUBTITLES as subs_{video_id} }} from "./subs_{video_id}.js";')
        subtitle_lines = "export const SUBTITLES = { " + ", ".join(f'"{v}": subs_{v}' for v in subtitles) + " };\n"
    (work / "videos.js").write_text(
        "\n".join(imports) + f"\nexport const VIDEOS = {{ {', '.join(entries)} }};\n"
        f"export const VIDEO_LIST = [{', '.join(listing)}];\n" + subtitle_lines, encoding="utf-8")
    for module, source in (("server", "server.js"), ("server-ui", "server-ui.js")):
        target = work / "node_modules" / "@minecraft" / module
        target.mkdir(parents=True)
        (target / "package.json").write_text(json.dumps({"name": f"@minecraft/{module}", "type": "module", "main": "index.js"}))
        shutil.copy(ROOT / "tests" / "js" / "minecraft_mock" / source, target / "index.js")
    (work / "package.json").write_text(json.dumps({"type": "module"}))
    if prepare:
        prepare(work)
    result = subprocess.run(["node", "drive_main.mjs", json.dumps(steps)], cwd=work, capture_output=True, text=True,
                            encoding="utf-8", timeout=600)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def reference_frames(data):
    blocks = [spec["block"] for spec in data["level_blocks"]]
    return [[blocks[i] for i in board.reshape(-1)] for board, _ in iter_decoded_frames(data)]


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    """キーフレームが少ない (先頭と各シーンの先頭だけ) 動画: シーク先は差分フレームになる。"""
    tmp = tmp_path_factory.mktemp("scene")
    make_scene_frames(tmp / "frames")
    data = run_convert(tmp / "frames", tmp / "scene.js", "--keyframe-interval", "1000")
    return tmp / "scene.js", data


@pytest.mark.parametrize("wait_ticks", [0, 1, 40])
def test_resume_during_seek_shows_the_right_frames(scene, tmp_path, wait_ticks):
    """シークの描画が終わる前に再生を押しても、壊れた画面にならず例外も出ない。"""
    path, data = scene
    frames = reference_frames(data)
    steps = [{"event": "badapple:setup"}, {"event": "badapple:start"}, {"tick": 65},
             {"ui": [{"selection": 0}]},                       # 一時停止
             {"ui": [{"selection": 5}, {"formValues": [6]}]},  # 6 秒 (60 フレーム目) へシーク
             {"tick": wait_ticks},
             {"ui": [{"selection": 0}]},                       # すぐに再生
             {"tick": 3}, {"snap": "after_resume"},
             {"until": "bvp.playback_finished"}, {"snap": "final"}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    after_resume, final = out["snaps"]
    assert after_resume["board"] in frames[60:64]
    assert final["board"] == frames[-1]


def test_seek_places_only_the_target_frame(scene, tmp_path):
    """シークでは途中のフレームを置かず、目的のフレームとの差だけを置く。"""
    path, data = scene
    frames = reference_frames(data)
    steps = [{"event": "badapple:setup"}, {"event": "badapple:start"}, {"tick": 30},
             {"ui": [{"selection": 0}]}, {"tick": 2},
             {"ui": [{"selection": 5}, {"formValues": [6]}]}, {"until": "bvp.seek_done"}, {"snap": "seek"}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    assert out["snaps"][0]["board"] == frames[60]


def selected_in_remote(form):
    """リモコンの本文の【選択中】に出ている動画 ID。"""
    return re.search(r'remote\.selected".*?"text":"(\w+)"', json.dumps(form["body"], separators=(",", ":"))).group(1)


def test_next_video_moves_on_each_press_and_plays_at_once(scene, tmp_path):
    """再生中に「次の動画」を続けて押すと 1 本ずつ進み、表示・画面・シークがどれも選んだ動画になる。"""
    path, data = scene
    frames = reference_frames(data)
    steps = [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "a"}, {"tick": 30},
             {"ui": [{"selection": 2}, {"selection": 2}]}, {"tick": 2},
             {"ui": [{"selection": 5}, {"formValues": [6]}]}, {"until": "bvp.seek_done"}, {"snap": "seek"}]
    out = drive(tmp_path / "addon", {"a": path, "b": path, "c": path}, steps)
    assert out["errors"] == []
    selected = [m for m in out["messages"] if "bvp.video_selected" in m]
    assert ['"a"' in selected[0], '"b"' in selected[1], '"c"' in selected[2]] == [True] * 3
    remotes = [f for f in out["forms"] if f["kind"] == "action"]
    assert [selected_in_remote(f) for f in remotes] == ["a", "b", "c", "c"]
    assert out["snaps"][0]["board"] == frames[60]


def test_library_marks_and_plays_the_chosen_video(scene, tmp_path):
    """動画リストで選ぶとすぐ再生し、次に開いたリストの [選択中] も選んだ動画に付く。"""
    path, _ = scene
    steps = [{"event": "badapple:setup"}, {"event": "badapple:play", "message": "a"}, {"tick": 10},
             {"ui": [{"selection": 6}, {"selection": 1}]}, {"tick": 2},
             {"ui": [{"selection": 6}]}]
    out = drive(tmp_path / "addon", {"a": path, "b": path}, steps)
    assert out["errors"] == []
    assert sum("bvp.starting" in m for m in out["messages"]) == 2
    library = [f for f in out["forms"] if f["kind"] == "action" and "library.title" in json.dumps(f["title"])][-1]
    tagged = ["selected_tag" in json.dumps(b) for b in library["buttons"]]
    assert tagged == [False, True]


def test_choosing_a_video_before_setup_only_asks_for_setup(scene, tmp_path):
    """setup の前にリモコンで選んでも失敗せず、setup を促して選んだ動画を覚える。"""
    path, _ = scene
    steps = [{"ui": [{"selection": 2}]}]
    out = drive(tmp_path / "addon", {"a": path, "b": path}, steps)
    assert out["errors"] == []
    assert any("no_anchor" in m for m in out["messages"])
    assert selected_in_remote(out["forms"][-1]) == "b"


def test_cells_that_failed_to_clear_are_placed_again(tmp_path):
    """停止時の塗りつぶしで置けなかったマス (読み込まれていないチャンク) は、次の再生で必ず置き直す。"""
    (tmp_path / "frames").mkdir()
    for i in range(20):
        arr = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        arr[:] = (255, 255, 255) if i < 10 else (230, 40, 40)
        Image.fromarray(arr).save(tmp_path / "frames" / f"frame_{i:04d}.png")
    data = run_convert(tmp_path / "frames", tmp_path / "f.js", "--keyframe-interval", "10", "--no-adaptive-fps")
    frames = reference_frames(data)
    steps = [{"event": "badapple:setup"}, {"event": "badapple:start"}, {"until": "bvp.playback_finished"},
             {"failZ": 92}, {"event": "badapple:stop"}, {"until": "bvp.clear_done"}, {"snap": "after_clear"},
             {"failZ": None}, {"event": "badapple:start"}, {"tick": 8}, {"snap": "second_run"}]
    out = drive(tmp_path / "addon", {"demo": tmp_path / "f.js"}, steps)
    after_clear, second_run = out["snaps"]
    assert len(Counter(after_clear["board"])) == 2  # 半分は塗れていない (前提の確認)
    assert second_run["board"] == frames[0]


def test_switching_to_a_volume_refits_position_and_ticking_area(scene, tmp_path):
    """平面で setup した後に立体の動画へ切り替えても、建築限界を超えず、立体用の位置と常時読み込みになる。"""
    from test_volume3d import convert_vox, write_cube_vox

    plane_path, _ = scene
    write_cube_vox(tmp_path / "cube.vox", size=6)
    cube = convert_vox(tmp_path / "cube.vox", tmp_path / "cube.js")
    steps = [{"y": 318}, {"event": "badapple:setup"}, {"event": "badapple:play", "message": "cube"}, {"tick": 200},
             {"snap": "cube", "video": "cube"}]
    out = drive(tmp_path / "addon", {"plane": plane_path, "cube": tmp_path / "cube.js"}, steps)
    assert out["errors"] == []
    assert max(y for _x, y, _z, _id in out["allBlocks"]) <= 319
    snap = out["snaps"][0]
    assert snap["anchor"]["y"] == 320 - cube["height"]
    assert sum(1 for block in snap["board"] if block not in (None, "minecraft:air")) == 6 ** 3
    # 立体は奥行きの範囲 (z 方向に depth) を常時読み込みにする
    adds = [c for c in out["commands"] if c.startswith("tickingarea add")]
    _x0, _y0, z0, _x1, _y1, z1 = map(int, adds[-1].split()[2:8])
    assert z1 - z0 + 1 == cube["depth"]


def test_setup_elsewhere_removes_previous_ticking_areas(scene, tmp_path):
    """別の場所でもう一度 setup すると、前の場所で登録した常時読み込みの区画をすべて外す (このパックの枠を使い切らない)。"""
    path, _ = scene
    steps = [{"event": "badapple:setup"}, {"y": 70}, {"event": "badapple:setup"}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    alive = {}
    for command in out["commands"]:
        m = re.match(r"tickingarea (add|remove) (?:(-?\d+) (-?\d+) .* )?(\S+)$", command)
        if not m:
            continue
        name = m.group(4)
        if m.group(1) == "add":
            alive[name] = int(m.group(3))  # 区画の高さ (y)
        else:
            alive.pop(name, None)
    # 残っているのは 2 回目の setup (高さ 70) の区画だけ
    assert alive and set(alive.values()) == {70}, alive


def test_legacy_command_ticking_areas_are_removed(scene, tmp_path):
    """以前の版 (v6.31.0 まで) が tickingarea コマンドで登録した区画 (名前をワールドに保存) を、setup で外す。"""
    path, _ = scene

    def prepare(work):
        main = (work / "main.js").read_text(encoding="utf-8")
        # 以前の版が保存した名前の一覧を、最初の setup の前に入れておく
        main += '\nimport { world as __w } from "@minecraft/server";\n' \
                '__w.setDynamicProperty("badapple:ticking_areas", JSON.stringify(["badapple_area_0_64_100_0"]));\n'
        (work / "main.js").write_text(main, encoding="utf-8")

    out = drive(tmp_path / "addon", {"demo": path}, [{"event": "badapple:setup"}], prepare=prepare)
    assert "tickingarea remove badapple_area_0_64_100_0" in out["commands"]


def test_ticking_areas_come_back_after_reopening_the_world(scene, tmp_path):
    """TickingAreaManager の区画は一時的 (ワールドを開き直すと消えることがある) なので、再生を始めるときに無ければ登録し直す。"""
    path, _ = scene
    steps = [{"event": "badapple:setup"}, {"forgetTicking": True}, {"event": "badapple:start"}, {"tick": 5}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    adds = [c for c in out["commands"] if c.startswith("tickingarea add")]
    assert len(adds) >= 2  # setup のときと、再生を始めるときの 2 回


def test_ticking_areas_respect_the_pack_capacity(scene, tmp_path):
    """このパックの枠 (maxChunkCount) に入る分だけ登録し、入らない分は数を知らせる。"""
    path, _ = scene

    def prepare(work):
        server = work / "node_modules" / "@minecraft" / "server" / "index.js"
        server.write_text(server.read_text(encoding="utf-8").replace("options.tickingChunks = 1000;",
                                                                     "options.tickingChunks = 0;"), encoding="utf-8")

    out = drive(tmp_path / "addon", {"demo": path}, [{"event": "badapple:setup"}], prepare=prepare)
    assert not [c for c in out["commands"] if c.startswith("tickingarea add")]
    assert any("tickingarea_partial" in m for m in out["messages"])


def chunks_spanned(start, size):
    return (start + size - 1) // 16 - start // 16 + 1


@pytest.mark.parametrize("x, z", [(5, 100), (-7, 37)])
def test_setup_align_lines_the_screen_up_with_chunks(scene, tmp_path, x, z):
    """setup align は、スクリーンがまたぐチャンクが一番少なくなるよう最大 15 ブロックずらし、再生はそこで行う。"""
    path, data = scene
    frames = reference_frames(data)
    steps = [{"x": x, "z": z}, {"event": "badapple:setup", "message": "align"}, {"event": "badapple:start"},
             {"until": "bvp.playback_finished"}, {"snap": "final"}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    final = out["snaps"][0]
    anchor = final["anchor"]
    width, height = data["width"], data["height"]
    best = min(chunks_spanned(a, width) for a in range(anchor["x"] - 15, anchor["x"] + 16))
    assert chunks_spanned(anchor["x"], width) == best
    best = min(chunks_spanned(a, height) for a in range(anchor["z"] - 15, anchor["z"] + 16))
    assert chunks_spanned(anchor["z"], height) == best
    assert abs(anchor["x"] - x) <= 15
    assert any("bvp.setup_aligned" in m for m in out["messages"])
    assert final["board"] == frames[-1]


def test_playback_waits_until_the_screen_chunks_are_loaded(scene, tmp_path):
    """setup の直後でスクリーンの一部のチャンクがまだ読み込まれていなければ、読み込まれるまで再生を始めない。
    以前はすぐ始めて、最初の画面に置けなかった穴が開き、「置けなかった」の知らせが出ていた (お試し版の録画)。"""
    path, data = scene
    frames = reference_frames(data)
    steps = [{"event": "badapple:setup"}, {"unloadedZ": 92}, {"event": "badapple:start"}, {"tick": 60},
             {"snap": "waiting"}, {"unloadedZ": None}, {"until": "bvp.playback_finished"}, {"snap": "final"}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    waiting, final = out["snaps"]
    assert all(block is None for block in waiting["board"])
    assert final["board"] == frames[-1]
    assert not any("bvp.place_failed" in m for m in out["messages"])


def test_playback_starts_anyway_if_the_chunks_never_load(scene, tmp_path):
    """読み込まれないまま 10 秒たったら始める (置けなかったブロックは今までどおり知らせる)。"""
    path, data = scene
    steps = [{"event": "badapple:setup"}, {"unloadedZ": 92}, {"event": "badapple:start"},
             {"until": "bvp.playback_finished"}, {"snap": "final"}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    anchor, board = out["snaps"][0]["anchor"], out["snaps"][0]["board"]
    width = data["width"]
    # 読み込まれている側には置いた (待つのをやめて最後まで再生した)
    assert any(board[p] is not None for p in range(len(board)) if anchor["z"] + p // width < 92)
    assert sum(1 for m in out["messages"] if "bvp.place_failed" in m) == 1


def test_blocks_that_cannot_be_placed_are_reported_once_in_chat(tmp_path):
    """置けなかったブロックは再生ごとに 1 回だけチャットで知らせる (理由のエラーも)。以前はコンテンツログだけで、
    実機で前の場面のブロックが残ったときに原因が分からなかった。"""
    (tmp_path / "frames").mkdir()
    for i in range(20):
        arr = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        arr[:] = (255, 255, 255) if i % 2 else (230, 40, 40)
        Image.fromarray(arr).save(tmp_path / "frames" / f"frame_{i:04d}.png")
    data = run_convert(tmp_path / "frames", tmp_path / "f.js", "--keyframe-interval", "10", "--no-adaptive-fps")
    steps = [{"event": "badapple:setup"}, {"failZ": 92}, {"event": "badapple:start"}, {"until": "bvp.playback_finished"},
             {"failZ": None}, {"event": "badapple:start"}, {"until": "bvp.playback_finished"}]
    out = drive(tmp_path / "addon", {"demo": tmp_path / "f.js"}, steps)
    notices = [m for m in out["messages"] if "bvp.place_failed" in m]
    assert len(notices) == 1
    assert "UnloadedChunksError" in notices[0]
    assert data["frame_count"] == 20


def test_stats_after_stop_and_clear_keep_the_real_drift(scene, tmp_path):
    """停止・クリアで再生位置が 0 に戻った後に stats を見ても、映像の遅れは止めた時点で計算する
    (実機で、クリアの後に見た遅れが再生時間ぶん (4.69 秒) と表示されていた)。モックの tick は一瞬で進むので、
    遅れの値そのものではなく、止める前と後で同じになることを確かめる。"""
    path, _ = scene
    steps = [{"event": "badapple:setup"}, {"event": "badapple:start"}, {"tick": 60}, {"ui": [{"selection": 0}]},
             {"event": "badapple:stats"}, {"event": "badapple:stop"}, {"until": "bvp.clear_done"},
             {"event": "badapple:stats"}]
    out = drive(tmp_path / "addon", {"demo": path}, steps)
    assert out["errors"] == []
    drifts = [float(json.loads(m)["rawtext"][1]["with"]["rawtext"][5]["text"])
              for m in out["messages"] if "bvp.stats_play" in m]
    assert len(drifts) == 2
    assert abs(drifts[1] - drifts[0]) < 0.2
