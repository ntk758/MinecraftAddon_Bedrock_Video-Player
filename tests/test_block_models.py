"""映像ブロックの形と絵 (block_models.py) の検査。

3D Builds「映像ブロック3種」の設計を、ゲームの geometry と 1 枚の絵にする。Minecraft が読めるかと見た目は実機で確かめる
(docs/TESTING.md の 12 章)。ここでは、ゲームが決めている大きさの上限と、絵の割り当てを見る。
"""
import math
import re
from pathlib import Path

import pytest

import block_models
from block_models import KINDS, MONITOR_SCREEN, geometry, texture

ALL = sorted(KINDS)
FACES = {"north", "south", "east", "west", "up", "down"}


def corners(cube):
    """cube の 8 つの角 (回した後)。Bedrock の rotation は、x と z が右ねじと逆向き。"""
    low, size = cube["origin"], cube["size"]
    points = [[low[i] + size[i] * ((n >> i) & 1) for i in range(3)] for n in range(8)]
    rotation = cube.get("rotation", [0, 0, 0])
    assert sum(1 for angle in rotation if angle) <= 1
    for axis, sign in ((0, -1), (1, 1), (2, -1)):
        if not rotation[axis]:
            continue
        angle, pivot = math.radians(sign * rotation[axis]), cube["pivot"]
        a, b = [(1, 2), (2, 0), (0, 1)][axis]
        for p in points:
            u, v = p[a] - pivot[a], p[b] - pivot[b]
            p[a] = pivot[a] + u * math.cos(angle) - v * math.sin(angle)
            p[b] = pivot[b] + u * math.sin(angle) + v * math.cos(angle)
    return points


def cubes(kind):
    [shape] = geometry(kind, f"geometry.demo.{kind}")["minecraft:geometry"]
    return shape["description"], [cube for bone in shape["bones"] for cube in bone["cubes"]]


@pytest.mark.parametrize("kind", ALL)
def test_the_shape_fits_what_the_game_accepts(kind):
    # 30×30×30 (1/16 ブロック) まで、原点から ±30 の中、元の 16×16×16 に 1 以上かかる (Microsoft の Custom block limitations)
    points = [p for cube in cubes(kind)[1] for p in corners(cube)]
    for axis in range(3):
        low, high = min(p[axis] for p in points), max(p[axis] for p in points)
        assert high - low <= 30 + 1e-6 and -30 <= low and high <= 30
        base = (0, 16) if axis == 1 else (-8, 8)
        assert min(high, base[1]) - max(low, base[0]) >= 1
        # 下へははみ出さない (床に埋まる)
        if axis == 1:
            assert low >= -1e-6


@pytest.mark.parametrize("kind", ["video_screen", "projector"])
def test_the_first_two_blocks_stay_in_their_own_block(kind):
    # 画面・壁・隣のブロックに重ならない
    points = [p for cube in cubes(kind)[1] for p in corners(cube)]
    assert max(abs(p[0]) for p in points) <= 8.25 and max(abs(p[2]) for p in points) <= 8.6
    assert max(p[1] for p in points) <= 16


@pytest.mark.parametrize("kind", ALL)
def test_every_face_has_a_place_in_the_picture(kind):
    description, all_cubes = cubes(kind)
    width, height, rows = texture(kind)
    assert (description["texture_width"], description["texture_height"]) == (width, height)
    # ブロックの絵の一辺は 16 の倍数 (違うと、縮めた絵 (ミップマップ) が作れないとゲームが知らせる)
    assert width % 16 == 0 and height % 16 == 0 and max(width, height) <= 256
    assert len(rows) == height and all(len(row) == width for row in rows)
    for cube in all_cubes:
        assert cube["uv"] and set(cube["uv"]) <= FACES
        for face in cube["uv"].values():
            (u, v), (w, h) = face["uv"], face["uv_size"]
            assert 0 <= u and u + w <= width and 0 <= v and v + h <= height and w > 0 and h > 0


@pytest.mark.parametrize("kind", ALL)
def test_only_the_beam_is_see_through(kind):
    _description, all_cubes = cubes(kind)
    _width, _height, rows = texture(kind)
    clear = 0
    for cube in all_cubes:
        thin = 0 in cube["size"]
        for face in cube["uv"].values():
            (u, v), (w, h) = face["uv"], face["uv_size"]
            alphas = {rows[y][x][3] for y in range(int(v), math.ceil(v + h)) for x in range(int(u), math.ceil(u + w))}
            assert alphas <= {0, 255}
            assert thin or alphas == {255}
            clear += thin and alphas == {0, 255}
    # 1 つのブロックの中の描き方は 1 種類。透ける所のある絵は投影台の光だけ
    assert (clear > 0) == (kind == "video_screen")
    assert KINDS[kind].render_method == ("alpha_test" if clear else "opaque")


def test_the_shape_is_the_one_from_the_design():
    # 3D Builds の箱の数 (投影台は光の筋 7 本の代わりに、光の板 2 枚)
    assert {kind: len(cubes(kind)[1]) for kind in ALL} == {"video_screen": 76 + 2, "projector": 71, "monitor": 53}


def test_the_glass_of_the_monitor_is_where_the_picture_goes():
    # 画面の絵 (image_screens.js) は、ガラスの手前・枠の内側に出る
    glass = [cube for cube, box in zip(cubes("monitor")[1], KINDS["monitor"].boxes) if box.material == "glass"]
    [glass] = glass
    s = MONITOR_SCREEN
    assert glass["size"][:2] == [s["width"], s["height"]] and glass["origin"][:2] == [-s["width"] / 2, s["bottom"]]
    assert s["width"] / s["height"] == pytest.approx(16 / 9)
    frame = min(cube["origin"][2] for cube, box in zip(cubes("monitor")[1], KINDS["monitor"].boxes) if box.material == "frame")
    assert frame <= -s["front"] < glass["origin"][2]


@pytest.mark.parametrize("kind", ALL)
def test_the_result_is_the_same_every_time(kind):
    block_models.texture.cache_clear()
    first = texture(kind)
    block_models.texture.cache_clear()
    assert texture(kind) == first
    assert geometry(kind, "geometry.x.y") == geometry(kind, "geometry.x.y")


def test_the_script_puts_the_picture_on_the_same_place():
    # 画面の絵の位置 (image_screens.js の MONITOR) は、形と同じ値
    script = (Path(__file__).resolve().parent.parent / "image_mode" / "image_screens.js").read_text(encoding="utf-8")
    [line] = re.findall(r"^const MONITOR = \{(.*)\};$", script, re.M)
    values = {name: float(value) for name, value in re.findall(r"(\w+): ([\d.]+) / 16", line)}
    assert values == MONITOR_SCREEN


def test_the_item_shows_the_side_that_faces_the_viewer():
    """持ち物の絵と手に持ったときは、ゲームの既定だとブロックの奥の面が見える (実機ではモニターの裏が出た)。置いた人に前を向ける
    2 つは半分回して前を見せる。プロジェクターはレンズが奥を向くので、既定のまま。"""
    for kind in ALL:
        document = geometry(kind, "geometry.demo.x")
        [shape] = document["minecraft:geometry"]
        # item_display_transforms を読むのは 1.21.0 の形から
        assert document["format_version"] == "1.21.0"
        views = shape.get("item_display_transforms", {})
        assert bool(views) == (KINDS[kind].front == "viewer")
        assert set(views) in (set(), {"gui", "firstperson_righthand"})
        for view in views.values():
            assert len(view["rotation"]) == len(view["translation"]) == len(view["scale"]) == 3
            assert 0 < view["scale"][0] <= 1
    # モニターは 1 ブロックより大きいので、持ち物の枠 (16) に収まる大きさにする
    gui = geometry("monitor", "geometry.demo.x")["minecraft:geometry"][0]["item_display_transforms"]["gui"]
    assert MONITOR_SCREEN["width"] * gui["scale"][0] <= 16
