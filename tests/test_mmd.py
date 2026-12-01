"""MMD (.pmx + .vmd) から立体のアニメ (.vox) を作るテスト (mvcodec/mmd.py)。

モデルと踊りは tests/mmd_fixture.py が一から書き出す箱の人形 (実在のモデルは使わない)。
"""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mmd_fixture import BONES, BOXES, INDEX, write_doll  # noqa: E402
from mvcodec.mmd import Poser, _bezier, mmd_to_vox, read_pmx, read_vmd, sample_track, skin_vertices  # noqa: E402
from mvcodec.volume import load_vox_frames  # noqa: E402

S45, C45 = math.sin(math.pi / 4), math.cos(math.pi / 4)


def bone_position(model, skin, name):
    i = INDEX[name]
    return skin[i, :3, :3] @ model.bones[i]["position"] + skin[i, :3, 3]


@pytest.fixture
def doll(tmp_path):
    keys = [("左腕", 0, (0, 0, 0), (0, 0, 0, 1)), ("左腕", 30, (0, 0, 0), (0, 0, S45, C45)),
            ("左足ＩＫ", 0, (0, 0, 0), (0, 0, 0, 1)), ("左足ＩＫ", 30, (0, 3, -1), (0, 0, 0, 1)),
            ("センター", 0, (0, 0, 0), (0, 0, 0, 1)), ("センター", 30, (0, 0, 0), (0, 0, 0, 1))]
    pmx, vmd = write_doll(tmp_path, keys)
    return read_pmx(pmx), read_vmd(vmd), pmx, vmd


def test_reads_model_and_motion(doll):
    model, tracks, _, _ = doll
    assert len(model.positions) == 8 * len(BOXES)
    assert len(model.faces) == 12 * len(BOXES)
    assert [b["name"] for b in model.bones] == [b[0] for b in BONES]
    assert model.bones[INDEX["左足ＩＫ"]]["ik"]["target"] == INDEX["左足首"]
    assert model.bones[INDEX["左ひざD"]]["append_parent"] == INDEX["左ひざ"]
    assert set(tracks) == {"左腕", "左足ＩＫ", "センター"}


def test_rest_pose_does_not_move_vertices(doll):
    model, _, _, _ = doll
    skin = Poser(model).pose({}, 0)
    assert np.allclose(skin_vertices(model, skin), model.positions, atol=1e-5)


def test_rotation_moves_the_child_bone(doll):
    """左腕を Z 軸まわりに 90 度回すと、ひじが肩の真上へ来る。途中のフレームは補間 (直線の補間曲線)。"""
    model, tracks, _, _ = doll
    poser = Poser(model)
    assert np.allclose(bone_position(model, poser.pose(tracks, 30), "左ひじ"), (2, 17, 0), atol=1e-4)
    halfway = bone_position(model, poser.pose(tracks, 15), "左ひじ")
    assert np.allclose(halfway, (2 + 3 * math.cos(math.pi / 4), 14 + 3 * math.sin(math.pi / 4), 0), atol=1e-3)


def test_leg_ik_reaches_the_target_and_bends_the_knee_forward(doll):
    model, tracks, _, _ = doll
    skin = Poser(model).pose(tracks, 30)
    assert np.linalg.norm(bone_position(model, skin, "左足首") - (1, 3.5, -1)) < 0.01
    knee = bone_position(model, skin, "左ひざ")
    assert knee[2] < -1  # 膝は正面 (-Z) へ曲がる
    # 付与: 「左ひざD」は左ひざと同じに回る
    assert np.allclose(skin[INDEX["左ひざD"]], skin[INDEX["左ひざ"]], atol=1e-6)
    # 右足は動かない
    assert np.allclose(bone_position(model, skin, "右足首"), (-1, 0.5, 0), atol=1e-4)


def test_bezier_interpolation():
    assert _bezier(20, 20, 107, 107, 0.3) == pytest.approx(0.3)
    # ゆっくり始まる曲線は、前半は直線より遅い
    assert _bezier(127, 0, 127, 127, 0.3) < 0.3
    keys = [(0, np.zeros(3), np.array([0, 0, 0, 1.0]), bytes([20] * 8 + [107] * 8) * 4),
            (10, np.array([10.0, 0, 0]), np.array([0, 0, 0, 1.0]), bytes([20] * 8 + [107] * 8) * 4)]
    position, _ = sample_track(keys, 4)
    assert position[0] == pytest.approx(4)


def test_mmd_to_vox_makes_a_front_facing_animation(doll, tmp_path):
    _, _, pmx, vmd = doll
    frames, size = mmd_to_vox(pmx, vmd, tmp_path / "doll.vox", height=40, fps=10)
    assert frames == 11  # 30 フレーム (1 秒) を 10 fps で
    vox_frames, palette = load_vox_frames(tmp_path / "doll.vox")
    assert len(vox_frames) == frames
    first = vox_frames[0]
    # load_vox_frames は (大きさ, ボクセル (x, y, z, 色)) を返す
    (sx, sy, sz), voxels = first
    assert (sx, sy, sz) == size
    heights = voxels[:, 2]
    assert 38 <= heights.max() - heights.min() + 1 <= 42  # 人形の高さは 40 ブロックくらい
    # 顔の目印 (赤) は頭の正面 = y の小さい側にある
    rgb = palette[voxels[:, 3] - 1, :3].astype(int)
    red = (rgb[:, 0] > 180) & (rgb[:, 1] < 80)
    head = voxels[:, 2] >= heights.max() - 6
    assert red.any()
    assert voxels[red, 1].mean() < voxels[head & ~red, 1].mean()


def test_dances_in_place_unless_asked_to_travel(tmp_path):
    """踊りがステージを歩き回っても、既定ではその場で踊らせる (立体の範囲が広がらない)。上下の動きは残す。"""
    # 体 (センター) と両足 (IK) を一緒に、横へ 20、上へ 4、前へ 20 動かす
    keys = [(name, frame, (20 * t, 4 * t, -20 * t), (0, 0, 0, 1))
            for name in ("センター", "左足ＩＫ", "右足ＩＫ") for frame, t in ((0, 0), (30, 1))]
    pmx, vmd = write_doll(tmp_path, keys)
    _, still = mmd_to_vox(pmx, vmd, tmp_path / "still.vox", height=40, fps=10, in_place=True)
    _, travel = mmd_to_vox(pmx, vmd, tmp_path / "travel.vox", height=40, fps=10, in_place=False)
    (tmp_path / "rest").mkdir()
    pmx, vmd = write_doll(tmp_path / "rest", keys[:1])
    _, rest = mmd_to_vox(pmx, vmd, tmp_path / "rest.vox", height=40, fps=10)
    # 横と奥行きは止まっているときと同じ、高さは跳んだ分だけ高い
    assert still[0] == rest[0] and still[1] == rest[1]
    assert still[2] > rest[2] + 5
    # 移動を残すと、横と奥行きが 20 / 16.5 × 40 ≈ 48 ブロック広がる
    assert travel[0] >= rest[0] + 40 and travel[1] >= rest[1] + 40


@pytest.mark.parametrize("extreme, low, high", [(False, 44, 49), (True, 86, 96)])
def test_gui_builds_an_anamorphic_addon_from_mmd(doll, tmp_path, extreme, low, high):
    """GUI の組み立て (画面なし): 動画リストの .pmx を、選んだ踊り (.vmd) で立体にして、だまし絵のアドオンを作る。
    「MMD を高解像度で (エクストリーム)」なら、人物の高さの上限が 40 → 80 になる。"""
    import json
    import queue
    import zipfile

    import video_player_gui as gui
    from gui_i18n import Translator

    _, _, pmx, vmd = doll

    class Var:
        def __init__(self, value):
            self.value = value

        def get(self):
            return self.value

    class Headless:
        def __init__(self):
            self.tr = Translator("ja")
            self.messages = queue.Queue()
            self.keyframe_interval_var = Var(30)
            self.perceptual_var = Var(True)

        def _run(self, command):
            gui.PackBuilderApp._run(self, command)

        def _mmd_to_vox(self, *args):
            return gui.PackBuilderApp._mmd_to_vox(self, *args)

        def _extract_audio(self, *args):
            return gui.PackBuilderApp._extract_audio(self, *args)

    app = Headless()
    output = tmp_path / "mmd.mcaddon"
    entry = {"file_path": str(pmx), "video_id": "doll", "thumb_sec": 0, "motion": str(vmd)}
    gui.PackBuilderApp._build_pack(app, [entry], output, "MMD", "badapple", 128, 128, 10, None, "auto", "none",
                                   "cpu", "screen", 16, None, True, None, extreme)
    log = []
    while not app.messages.empty():
        log.append(str(app.messages.get()))
    assert output.is_file(), "\n".join(log)
    with zipfile.ZipFile(output) as z:
        text = z.read("BP/scripts/frames_doll.js").decode("utf-8")
    data = json.loads(text[text.index("{"):text.rindex("}") + 1])
    assert data["view"] == "anamorphic" and data["frame_count"] == 11
    # 高さの設定 (128) は、だまし絵の上限の 40 ブロック (エクストリームなら 80) にする (初期姿勢の頭の上が上限。この踊りは
    # 腕を頭より上へ上げるので、立体の高さは 40 × 18.4 / 16.5 ≈ 45 (80 なら 89) + 余白)
    assert low <= data["height"] <= high
    # エクストリームのときは、1 フレームの見込みと勧める fps を知らせる
    assert any("エクストリーム" in line for line in log) == extreme


def test_gui_block_figure_plays_the_chosen_song(doll, tmp_path):
    """ブロックで作る MMD の人形にも、選んだ曲 (glass の audio) を入れる (以前は .vox と同じに音声無しで、ゲームで
    「この動画には音声が入っていません」と出た: 実機の確認 2026-12-01)。曲は人形の長さで切る。"""
    import queue
    import subprocess
    import zipfile

    import video_player_gui as gui
    from gui_i18n import Translator

    _, _, pmx, vmd = doll
    ffmpeg = gui.get_ffmpeg_path()
    if not ffmpeg:
        pytest.skip("ffmpeg が必要")
    song = tmp_path / "song.wav"
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
                    str(song)], check=True)

    class Var:
        def __init__(self, value):
            self.value = value

        def get(self):
            return self.value

    class Headless:
        def __init__(self):
            self.tr = Translator("ja")
            self.messages = queue.Queue()
            self.keyframe_interval_var = Var(30)
            self.perceptual_var = Var(True)

        def __getattr__(self, name):
            return getattr(gui.PackBuilderApp, name).__get__(self)

    app = Headless()
    output = tmp_path / "mmd.mcaddon"
    entry = {"file_path": str(pmx), "video_id": "doll", "thumb_sec": 0, "motion": str(vmd),
             "glass": {"audio": str(song), "figure": False, "rendered": False, "block": True}}
    gui.PackBuilderApp._build_pack(app, [entry], output, "MMD", "badapple", 64, 64, 10, None, "auto", "none",
                                   "cpu", "screen", 16)
    log = []
    while not app.messages.empty():
        log.append(str(app.messages.get()))
    assert output.is_file(), "\n".join(log)
    with zipfile.ZipFile(output) as z:
        chunks = sorted(n for n in z.namelist() if n.startswith("RP/sounds/music/doll/"))
    # 人形は 1 秒 (11 コマ、10 fps) なので、12 秒の曲は最初のチャンク 1 つだけ
    assert chunks == ["RP/sounds/music/doll/chunk_0.ogg"], "\n".join(log)


def test_mmd_extreme_limits_and_estimates():
    import video_player_gui as gui

    assert gui.mmd_height_limit(True) == 40 and gui.mmd_height_limit(True, True) == 80
    assert gui.mmd_height_limit(False) == 64 and gui.mmd_height_limit(False, True) == 128
    # 高さ 40 は実機の 44 ms、高くなるほど急に重くなり、勧める fps が下がる
    assert gui.mmd_stage_frame_ms(40) == pytest.approx(44)
    # 実機で高さ 80 は 217 ms (平均)
    assert gui.mmd_stage_frame_ms(80) == pytest.approx(217, rel=0.05)
    assert gui.mmd_stage_max_fps(40) >= 10 and gui.mmd_stage_max_fps(64) <= 7 and gui.mmd_stage_max_fps(80) <= 4


def test_texture_names_ignore_case_and_windows_separators(tmp_path):
    """PMX のテクスチャ名は Windows の区切りで大文字・小文字を区別しない。macOS・Linux・ブラウザ版でも見つける。"""
    from mvcodec.mmd import find_texture

    (tmp_path / "Tex").mkdir()
    (tmp_path / "Tex" / "Body.PNG").write_bytes(b"png")
    assert find_texture(tmp_path, "Tex\\Body.PNG") == tmp_path / "Tex" / "Body.PNG"
    assert find_texture(tmp_path, "tex\\body.png") == tmp_path / "Tex" / "Body.PNG"
    assert find_texture(tmp_path, ".\\TEX/BODY.png") == tmp_path / "Tex" / "Body.PNG"
    assert find_texture(tmp_path, "missing.png") == tmp_path / "missing.png"
