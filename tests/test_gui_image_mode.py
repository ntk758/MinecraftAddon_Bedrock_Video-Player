"""Windows 版の「画像モードのアドオンも作る」(video_player_gui.PackBuilderApp._build_image_pack) のテスト。

画面は作らず、メッセージの行き先と翻訳だけを持つ代わりのオブジェクトで呼ぶ。動画は ffmpeg の合成映像。
"""
from __future__ import annotations

import json
import queue
import shutil
import subprocess
import zipfile
from types import SimpleNamespace

import pytest

import video_player_gui as gui
from gui_i18n import Translator

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")


def fake_app(priority="quality", tier="2"):
    return SimpleNamespace(messages=queue.Queue(), tr=Translator("en"), image_priority_key=priority, image_tier_key=tier)


def drain(app):
    out = []
    while not app.messages.empty():
        out.append(app.messages.get_nowait())
    return out


def make_video(path, duration=2):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate=30:duration={duration}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}", "-shortest",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)], check=True)
    return path


def test_image_mode_size_follows_the_screen_aspect_ratio():
    # 画質を活かすため横 512 から始める (予算を超えれば優先に合わせて image_mode/budget.py が下げる)
    assert gui.image_mode_size(128, 72) == (512, 288)
    assert gui.image_mode_size(64, 64) == (512, 512)
    # 縦に極端に長くても、横の 4 倍まで
    assert gui.image_mode_size(8, 200) == (512, 2048)


@needs_ffmpeg
def test_builds_a_separate_image_addon_next_to_the_block_addon(tmp_path):
    video = make_video(tmp_path / "clip.mp4")
    output = tmp_path / "My_Pack.mcaddon"
    app = fake_app()
    entries = [{"file_path": str(video), "video_id": "clip"},
               {"file_path": str(tmp_path / "walk.vox"), "video_id": "walk"}]
    result = gui.PackBuilderApp._build_image_pack(app, entries, output, "My Pack", "movie", 128, 72, None, "ffmpeg")
    assert result == tmp_path / "My_Pack_image.mcaddon"
    messages = drain(app)
    assert any("walk" in m for m in messages)  # .vox は使わない
    assert any("/movie_img:setup" in m for m in messages)
    with zipfile.ZipFile(result) as archive:
        names = archive.namelist()
        manifest = json.loads(archive.read("BP/manifest.json"))
        videos_js = archive.read("BP/scripts/image_videos.js").decode("utf-8")
    assert "BP/scripts/image_main.js" in names
    assert any(name.startswith("RP/sounds/bvp_image/clip/") for name in names)
    assert manifest["header"]["name"].startswith("My Pack (Image)")
    assert "movie_img" in videos_js
    # 30 fps・2 秒 = 60 コマ、512×288 (2 秒なら Tier 2 に入るので何も変えない)
    assert '"frame_count": 60' in videos_js and '"width": 512' in videos_js
    assert not any("to fit Tier" in m for m in messages)


@needs_ffmpeg
def test_smooth_priority_shrinks_the_picture_to_fit(tmp_path):
    # 2 秒の 512×288・30 fps は約 34 MiB。Tier 1 (150 MB) には入るので、選んだ優先と Tier がそのまま渡るかを、
    # 収まらない長さの代わりに --end を使わずに確かめる: 予算の計算に渡る値だけを見る
    video = make_video(tmp_path / "clip.mp4")
    app = fake_app(priority="smooth", tier="5")
    result = gui.PackBuilderApp._build_image_pack(app, [{"file_path": str(video), "video_id": "clip"}],
                                                  tmp_path / "P.mcaddon", "P", "movie", 128, 72, None, "ffmpeg")
    report = json.loads(result.with_suffix(".report.json").read_text(encoding="utf-8"))
    assert report["plan"]["priority"] == "smooth" and report["plan"]["target_tier"] == 5


@needs_ffmpeg
def test_a_failure_is_logged_and_does_not_raise(tmp_path):
    app = fake_app()
    entries = [{"file_path": str(tmp_path / "missing.mp4"), "video_id": "clip"}]
    result = gui.PackBuilderApp._build_image_pack(app, entries, tmp_path / "out.mcaddon", "P", "movie", 128, 72, None,
                                                  "ffmpeg")
    assert result is None
    assert any("Could not build the image-mode add-on" in m for m in drain(app))


def test_only_vox_and_mmd_means_nothing_to_build(tmp_path):
    app = fake_app()
    entries = [{"file_path": str(tmp_path / "a.vox"), "video_id": "a"}, {"file_path": str(tmp_path / "b.pmx"), "video_id": "b"}]
    assert gui.PackBuilderApp._build_image_pack(app, entries, tmp_path / "out.mcaddon", "P", "movie", 128, 72, None,
                                                "ffmpeg") is None
    assert any("No videos can be used in image mode" in m for m in drain(app))


@needs_ffmpeg
def test_combine_puts_both_addons_in_one_file(tmp_path):
    import convert_image_mode
    video = make_video(tmp_path / "clip.mp4")
    output = tmp_path / "Both.mcaddon"
    # ブロックモードのアドオンの代わり (BP/ と RP/ を持つ zip)
    with zipfile.ZipFile(output, "w") as block:
        block.writestr("BP/manifest.json", "{}")
        block.writestr("RP/manifest.json", "{}")
    app = fake_app()
    app.image_combine_var = SimpleNamespace(get=lambda: True)
    image = gui.PackBuilderApp._build_image_pack(app, [{"file_path": str(video), "video_id": "clip"}], output, "P",
                                                 "movie", 128, 72, None, "ffmpeg")
    gui.PackBuilderApp._combine_image_pack(app, output, image)
    assert not image.exists()
    with zipfile.ZipFile(output) as archive:
        names = set(archive.namelist())
    assert {"BP/manifest.json", "RP/manifest.json", "BP_image/manifest.json", "RP_image/manifest.json",
            "BP_image/scripts/image_main.js"} <= names
    assert any("Image mode is included" in m for m in drain(app))
    # 名前が重なるときはまとめない
    with pytest.raises(convert_image_mode.ConvertError):
        convert_image_mode.combine_addons(output, output)


@needs_ffmpeg
def test_lighting_snap_and_png_options_reach_the_image_addon(tmp_path):
    """画面の明るさ・シートに多く詰める・PNG の最適化が convert_image_mode.py に渡る。"""
    import tkinter as tk

    video = make_video(tmp_path / "clip.mp4")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk が使えない")
    try:
        app = fake_app()
        app.image_lighting_key = "world"
        app.image_snap_var = tk.BooleanVar(master=root, value=False)
        app.image_png_optimize_var = tk.BooleanVar(master=root, value=True)
        result = gui.PackBuilderApp._build_image_pack(app, [{"file_path": str(video), "video_id": "clip"}],
                                                      tmp_path / "P.mcaddon", "P", "movie", 128, 72, None, "ffmpeg")
    finally:
        root.destroy()
    report = json.loads(result.with_suffix(".report.json").read_text(encoding="utf-8"))
    assert report["videos"][0]["lighting"] == "world"
    with zipfile.ZipFile(result) as archive:
        controller = archive.read("RP/render_controllers/screen_clip_a.render_controllers.json")
    assert b"ignore_lighting" not in controller


# --- MMD のモデルを、画像モードのガラスケースの人物にもする ---

def doll_files(tmp_path):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from mmd_fixture import write_doll

    keys = [("左腕", 0, (0, 0, 0), (0, 0, 0, 1)), ("左腕", 30, (0, 0, 0), (0, 0, 0.7071068, 0.7071068))]
    return write_doll(tmp_path, keys)


def videos_in(archive):
    text = archive.read("BP/scripts/image_videos.js").decode("utf-8")
    return json.loads("[" + text.split("IMAGE_VIDEOS = [", 1)[1].rsplit("];", 1)[0] + "]")


def test_a_glass_figure_alone_builds_an_image_addon(tmp_path):
    """動画が無くても、ガラスケースにする MMD のモデルだけで画像モードのアドオンを作る (ffmpeg を使わない)。"""
    pmx, vmd = doll_files(tmp_path)
    app = fake_app()
    entries = [{"file_path": str(pmx), "video_id": "doll", "motion": str(vmd),
                "glass": {"audio": None, "case_image": None}},
               {"file_path": str(tmp_path / "walk.vox"), "video_id": "walk"}]
    result = gui.PackBuilderApp._build_image_pack(app, entries, tmp_path / "P.mcaddon", "P", "movie", 128, 72, None,
                                                  "ffmpeg")
    assert result == tmp_path / "P_image.mcaddon"
    messages = drain(app)
    assert any("Building a glass-case figure" in m and "doll" in m for m in messages)
    assert any("walk" in m for m in messages)  # .vox は今までどおり使わない
    with zipfile.ZipFile(result) as archive:
        names = set(archive.namelist())
        [video] = videos_in(archive)
    assert "RP/animations/screen_doll_a.animation.json" in names
    assert "RP/models/entity/screen_doll_a_case.geo.json" in names  # 画面からはいつもケース付き
    assert video["id"] == "doll" and video["glass"]["figure"]["rig"]["bones"] >= 2


@needs_ffmpeg
def test_videos_and_a_glass_figure_share_one_image_addon(tmp_path):
    video = make_video(tmp_path / "clip.mp4")
    pmx, vmd = doll_files(tmp_path)
    picture = tmp_path / "stage.png"
    from PIL import Image
    Image.new("RGB", (32, 18), (10, 120, 200)).save(picture)
    app = fake_app()
    entries = [{"file_path": str(video), "video_id": "clip"},
               {"file_path": str(pmx), "video_id": "doll", "motion": str(vmd),
                "glass": {"audio": None, "case_image": str(picture)}}]
    result = gui.PackBuilderApp._build_image_pack(app, entries, tmp_path / "P.mcaddon", "P", "movie", 128, 72, None,
                                                  "ffmpeg")
    with zipfile.ZipFile(result) as archive:
        names = set(archive.namelist())
        videos = {v["id"]: v for v in videos_in(archive)}
        sounds = json.loads(archive.read("RP/sounds/sound_definitions.json"))["sound_definitions"]
    assert set(videos) == {"clip", "doll"}
    assert "glass" not in videos["clip"] and "rig" in videos["doll"]["glass"]["figure"]
    # どちらのエンティティ・テクスチャも入り、音は動画の分
    assert {"BP/entities/screen_clip_a.json", "BP/entities/screen_doll_a.json",
            "RP/textures/bvp_image/doll/fig_0.png", "RP/textures/bvp_image/doll/case.png"} <= names
    assert any(key.startswith("movie_img.img.clip.") for key in sounds)
    report = json.loads(result.with_suffix(".report.json").read_text(encoding="utf-8"))
    assert {v["id"] for v in report["memory"]["per_video"]} == {"clip", "doll"}


def test_mmd_dialog_settings_and_checks():
    """「MMD のダンスを追加」の画面: 既定は画像モードの人物だけ・高精細・表情あり・物理は標準。モデルとダンスは必須。"""
    import gui_mmd
    settings = gui_mmd.default_settings()
    assert settings["block"] is False and settings["detail"] == "high" and settings["physics"] == "standard"
    assert settings["expressions"] is True
    assert gui_mmd.validate(settings) == "mmd.need_model"
    settings.update(pmx="C:/m/miku.pmx")
    assert gui_mmd.validate(settings) == "mmd.need_dance"
    settings.update(motion="C:/m/dance.txt")
    assert gui_mmd.validate(settings) == "mmd.need_dance"
    for dance in ("C:/m/dance.vmd", "C:/m/capture.BVH"):
        settings.update(motion=dance)
        assert gui_mmd.validate(settings) is None
    glass = gui_mmd.glass_settings({**settings, "face_motions": ["C:/m/lip.vmd"], "audio": ""})
    expected = {"audio": None, "case_image": None, "face_motions": ["C:/m/lip.vmd"], "physics": "standard",
                "camera_motion": None, "expressions": True, "detail": "high", "block": False}
    assert {key: glass[key] for key in expected} == expected


class FakeTree:
    def __init__(self):
        self.rows = {}

    def get_children(self):
        return list(self.rows)

    def insert(self, _parent, _where, values):
        iid = f"I{len(self.rows)}"
        self.rows[iid] = list(values)
        return iid

    def item(self, iid, values):
        self.rows[iid] = list(values)

    def selection_set(self, _iid):
        pass


def list_app():
    app = SimpleNamespace(tr=Translator("en"), mmd_glass={}, mmd_motions={}, video_tree=FakeTree())
    app._row = lambda iid: [str(v) for v in app.video_tree.rows[iid]]
    app._video_ids = lambda exclude=None: [app._row(i)[0] for i in app.video_tree.rows if i != exclude]
    app._kind_label = lambda path: gui.PackBuilderApp._kind_label(app, path)
    app.add_video_path = lambda path: gui.PackBuilderApp.add_video_path(app, path)
    return app


def test_mmd_settings_become_a_row_with_its_kind(tmp_path):
    app = list_app()
    model = tmp_path / "miku.pmx"
    settings = {"pmx": str(model), "motion": str(tmp_path / "dance.vmd"), "face_motions": [], "audio": None,
                "case_image": None, "block": False, "detail": "high", "expressions": True, "physics": "full"}
    video_id = gui.PackBuilderApp.apply_mmd_settings(app, settings)
    [row] = app.video_tree.rows.values()
    assert row == [video_id, str(model), "0", "MMD: glass case"]
    assert app.mmd_motions[str(model)] == str(tmp_path / "dance.vmd")
    assert app.mmd_glass[str(model)]["physics"] == "full" and app.mmd_glass[str(model)]["block"] is False
    # 選び直す (同じ行): ブロックモードも作る
    [iid] = app.video_tree.rows
    gui.PackBuilderApp.apply_mmd_settings(app, {**settings, "block": True}, iid)
    assert list(app.video_tree.rows.values()) == [[video_id, str(model), "0", "MMD: glass case + blocks"]]
    # ほかの種類
    # 動画に描くだけ
    gui.PackBuilderApp.apply_mmd_settings(app, {**settings, "figure": False, "rendered": True}, iid)
    assert list(app.video_tree.rows.values())[0][3] == "MMD: video"
    assert gui.PackBuilderApp._kind_label(app, tmp_path / "a.mp4") == "Video"
    assert gui.PackBuilderApp._kind_label(app, tmp_path / "a.PNG") == "Image"
    assert gui.PackBuilderApp._kind_label(app, tmp_path / "a.vox") == "3D (.vox)"


def test_add_buttons_offer_only_their_kind(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(gui.filedialog, "askopenfilenames",
                        lambda **kwargs: asked.append(kwargs) or (str(tmp_path / "a.png"),))
    app = list_app()
    gui.PackBuilderApp._add_files(app, "image")
    assert [t[1] for t in asked[0]["filetypes"]] == ["*.png *.jpg *.jpeg *.webp *.bmp", "*.*"]
    assert [row[3] for row in app.video_tree.rows.values()] == ["Image"]


@needs_ffmpeg
def test_only_the_mmd_figure_when_image_mode_is_off(tmp_path):
    """画面の「画像モードも作る」を選んでいなければ、普通の動画は画像モードに入れず、MMD の人物だけにする。"""
    video = make_video(tmp_path / "clip.mp4")
    pmx, vmd = doll_files(tmp_path)
    app = fake_app()
    entries = [{"file_path": str(video), "video_id": "clip"},
               {"file_path": str(pmx), "video_id": "doll", "motion": str(vmd),
                "glass": {"audio": None, "case_image": None, "detail": "standard", "physics": "off",
                          "expressions": False, "face_motions": [], "block": False}}]
    result = gui.PackBuilderApp._build_image_pack(app, entries, tmp_path / "P.mcaddon", "P", "movie", 128, 72, None,
                                                  "ffmpeg", include_videos=False)
    with zipfile.ZipFile(result) as archive:
        assert [v["id"] for v in videos_in(archive)] == ["doll"]


# --- P1-4・P2-3・P2-4: 重なったコマ・Tier の「両方」・JPEG のシート (どれも既定は今と同じ) ---

def test_default_image_args_are_unchanged():
    args, note = gui.image_extra_args("2", "quality", figures=False)
    assert args == ["--priority", "quality", "--target-tier", "2"] and note is None


def test_both_tiers_puts_two_subpacks():
    assert "both" in gui.IMAGE_TIERS and gui.DEFAULT_IMAGE_TIER == "2"
    args, note = gui.image_extra_args("both", "smooth", figures=False)
    assert args == ["--priority", "smooth", "--target-tier", "2", "--subpack-tiers", "2,5"] and note is None


def test_both_tiers_is_refused_with_a_glass_figure():
    # 人物 (ガラスケース) には convert_image_mode.py がサブパックを作れないので、Tier 2 で作って理由を出す
    args, note = gui.image_extra_args("both", "quality", figures=True)
    assert "--subpack-tiers" not in args and args[-2:] == ["--target-tier", "2"]
    assert note == "build.image_tier_both_refused"


def test_dedup_and_jpeg_add_their_options_only_when_chosen():
    args, _ = gui.image_extra_args("5", "length", figures=False, dedup=True, jpeg=True)
    assert args == ["--priority", "length", "--target-tier", "5", "--dedup", "near",
                    "--sheet-format", "jpeg", "--jpeg-quality", "92"]


def test_target_tier_number_for_the_mmd_estimate():
    assert gui.image_target_tier("2") == 2 and gui.image_target_tier("5") == 5
    assert gui.image_target_tier("both") == 2


def test_new_image_option_texts_exist():
    tr = Translator("ja")
    for key in ("image.tier.both", "image.dedup", "image.dedup_hint", "image.jpeg", "image.jpeg_hint",
                "build.image_tier_both_refused"):
        assert tr(key) != key


def test_both_tiers_dedup_and_jpeg_reach_the_converter(monkeypatch, tmp_path):
    # 短い動画はどの Tier にも入り、サブパックが作られない (convert_image_mode.py がまとめる) ので、渡る引数を見る。
    # サブパックそのものは tests/test_mmd_render.py の test_split_subpacks_* などが確かめている
    import tkinter as tk

    import convert_image_mode as image_mode

    seen = {}

    def fake_build(args, log=None, figures=None):
        seen["args"] = args
        raise RuntimeError("stop")

    monkeypatch.setattr(image_mode, "build", fake_build)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk が使えない")
    try:
        app = fake_app(priority="smooth", tier="both")
        app.image_dedup_var = tk.BooleanVar(master=root, value=True)
        app.image_jpeg_var = tk.BooleanVar(master=root, value=True)
        video = tmp_path / "clip.mp4"
        video.write_bytes(b"")
        assert gui.PackBuilderApp._build_image_pack(app, [{"file_path": str(video), "video_id": "clip"}],
                                                    tmp_path / "P.mcaddon", "P", "movie", 128, 72, None,
                                                    "ffmpeg") is None
    finally:
        root.destroy()
    args = seen["args"]
    assert args.subpack_tiers == [2, 5] and args.target_tier == 2 and args.priority == "smooth"
    assert args.dedup == "near" and args.sheet_format == "jpeg" and args.jpeg_quality == 92


@pytest.mark.parametrize("priority", ["quality", "length"])
def test_both_tiers_changes_only_the_picture_size(priority):
    """サブパックは fps と長さが Tier で同じでないと作れない (convert_image_mode._build_subpacks)。画質 (fps を下げる)・
    長さ (切る) を優先すると Tier 2 だけ fps や長さが変わり、10 秒を超える動画では「両方」が必ず失敗していた
    (既定の優先は画質。2026-12-08 の確認)。「両方」はコマの大きさだけを Tier ごとに変える (なめらかさ) で作り、知らせる。"""
    args, note = gui.image_extra_args("both", priority, figures=False)
    assert args == ["--priority", "smooth", "--target-tier", "2", "--subpack-tiers", "2,5"]
    assert note == "build.image_tier_both_smooth"
    assert Translator("ja")(note) != note and Translator("en")(note) != note


def test_both_tiers_plans_the_same_fps_and_length_for_a_long_video():
    """既定の優先のまま「両方」を選んでも、30 秒の動画で Tier 2 と 5 の fps・長さがそろう (サブパックに分けられる)。"""
    from image_mode import budget

    args, _ = gui.image_extra_args("both", gui.DEFAULT_IMAGE_PRIORITY, figures=False)
    priority = args[args.index("--priority") + 1]
    width, height = gui.image_mode_size(160, 90)
    plans = [budget.plan([30.0], width, height, gui.IMAGE_MODE_FPS, priority, tier, snap=True, source_size=(1920, 1080))
             for tier in (2, 5)]
    assert plans[0]["fps"] == plans[1]["fps"] and plans[0]["seconds"] == plans[1]["seconds"]
    assert (plans[0]["width"], plans[0]["height"]) != (plans[1]["width"], plans[1]["height"])


def _report_build(monkeypatch, report):
    import convert_image_mode as image_mode

    monkeypatch.setattr(image_mode, "build", lambda args, log=None, figures=None: report)


def test_the_plan_message_names_the_tier_actually_used(monkeypatch, tmp_path):
    """「両方」を断って Tier 2 で作ったとき、縮めた知らせに「Tier both」と出ていた。"""
    _report_build(monkeypatch, {"plan": {"changed": ["fps"], "width": 480, "height": 270, "fps": 12, "seconds": [30.0]},
                                "size_bytes": 1024})
    pmx, vmd = doll_files(tmp_path)
    app = fake_app(tier="both")
    entries = [{"file_path": str(pmx), "video_id": "doll", "motion": str(vmd), "glass": {"audio": None, "case_image": None}}]
    gui.PackBuilderApp._build_image_pack(app, entries, tmp_path / "P.mcaddon", "P", "movie", 128, 72, None, "ffmpeg")
    plan_lines = [m for m in drain(app) if "to fit Tier" in m]
    assert plan_lines and "Tier 2 " in plan_lines[0] and "both" not in plan_lines[0]


def test_subpacks_are_listed_in_the_log(monkeypatch, tmp_path):
    """「両方」でサブパックを作ったときは、Tier ごとの大きさを知らせる (今までは何も出ず、できたか分からなかった)。"""
    _report_build(monkeypatch, {"plan": {"subpacks": [
        {"tier": 2, "width": 326, "height": 184, "fps": 30.0, "mib": 200.1},
        {"tier": 5, "width": 480, "height": 270, "fps": 30.0, "mib": 420.5}]}, "size_bytes": 1024})
    app = fake_app(priority="smooth", tier="both")
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"")
    gui.PackBuilderApp._build_image_pack(app, [{"file_path": str(video), "video_id": "clip"}], tmp_path / "P.mcaddon",
                                         "P", "movie", 128, 72, None, "ffmpeg")
    lines = [m for m in drain(app) if "326" in m]
    assert lines and "480" in lines[0] and "Tier 2" in lines[0] and "Tier 5" in lines[0]
