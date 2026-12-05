"""三角形 1 つを回した板 (厚さ 0 の cube) にする計算 (image_mode/mesh_geom.py) のテスト。

docs/superpowers/specs/2026-12-05-mmd-mesh-figure-design.md の 3 章。cube の rotation の向きは実機で決めるので、
候補のどれでも、計算した角が三角形に合うことを確かめる。
"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from image_mode import mesh_geom, planes  # noqa: E402


@pytest.mark.parametrize("convention", mesh_geom.CONVENTIONS)
def test_rotation_values_round_trip(convention):
    rng = np.random.default_rng(1)
    for values in rng.uniform(-170, 170, (20, 3)):
        m = mesh_geom.rotation_matrix(values, convention)
        back = mesh_geom.rotation_matrix(mesh_geom.rotation_values(m, convention), convention)
        assert np.allclose(back, m, atol=1e-9)


@pytest.mark.parametrize("convention", mesh_geom.CONVENTIONS)
def test_rotation_values_round_trip_at_the_gimbal_lock(convention):
    for middle in (90.0, -90.0):
        m = mesh_geom.rotation_matrix([30.0, middle, 20.0], convention)
        back = mesh_geom.rotation_matrix(mesh_geom.rotation_values(m, convention), convention)
        assert np.allclose(back, m, atol=1e-9)


def test_there_are_sixteen_candidates_and_the_default_is_one_of_them():
    assert len(mesh_geom.CONVENTIONS) == 16
    assert len(set(mesh_geom.CONVENTIONS)) == 16
    assert mesh_geom.DEFAULT_CONVENTION in mesh_geom.CONVENTIONS


def test_the_default_is_the_convention_measured_in_game():
    """実機 (2026-12-05 の録画): 八面体が閉じ、色の並びも合ったのは候補 5 (x と z の符号が逆)。
    y の符号は八面体では区別できず、閉じない八面体の形 (奥の 2 列) を計算と比べて決めた。
    Blockbench が cube の x・y の角度の符号を変え、x の軸を鏡に映して読むのとも合う。"""
    assert mesh_geom.DEFAULT_CONVENTION == mesh_geom.RotationConvention("xyz", (-1, 1, -1))
    assert mesh_geom.CONVENTIONS.index(mesh_geom.DEFAULT_CONVENTION) == 5


def test_triangle_frame_puts_the_longest_edge_on_u_and_the_apex_inside():
    f = mesh_geom.triangle_frame(np.array([[0, 0, 0], [4, 0, 0], [1, 2, 0]], float))   # 辺は 4・√13・√5
    assert (f.length, f.apex, f.height) == pytest.approx((4.0, 1.0, 2.0))
    assert f.order == (0, 1, 2)
    assert np.allclose(f.axes.T @ f.axes, np.eye(3))
    assert np.linalg.det(f.axes) == pytest.approx(1.0)


def test_triangle_frame_starts_from_the_longest_edge():
    f = mesh_geom.triangle_frame(np.array([[1, 2, 0], [0, 0, 0], [4, 0, 0]], float))
    assert f.order == (1, 2, 0)
    assert np.allclose(f.origin, [0, 0, 0])


@pytest.mark.parametrize("points", [
    [[0, 0, 0], [1, 1, 1], [2, 2, 2]],       # 一直線
    [[0, 0, 0], [0, 0, 0], [1, 0, 0]],       # 同じ点が 2 つ
    [[3, 3, 3], [3, 3, 3], [3, 3, 3]],
])
def test_degenerate_triangle_has_no_frame(points):
    assert mesh_geom.triangle_frame(np.array(points, float)) is None


def test_triangle_pixels_put_the_long_edge_on_the_bottom_row():
    f = mesh_geom.triangle_frame(np.array([[0, 0, 0], [4, 0, 0], [1, 2, 0]], float))
    pixels, size = mesh_geom.triangle_pixels(f, 2.0)
    assert size == (8, 4)
    assert np.allclose(pixels, [[0, 4], [8, 4], [2, 0]])


def test_tiny_triangle_still_gets_one_pixel():
    f = mesh_geom.triangle_frame(np.array([[0, 0, 0], [0.01, 0, 0], [0, 0.01, 0]], float))
    _pixels, size = mesh_geom.triangle_pixels(f, 1.0)
    assert size == (1, 1)


def _random_triangle(rng):
    while True:
        points = rng.uniform(-20, 20, (3, 3))
        frame = mesh_geom.triangle_frame(points)
        if frame is not None and frame.height > 1:
            return points, frame


@pytest.mark.parametrize("convention", mesh_geom.CONVENTIONS)
def test_plate_corners_hold_the_triangle(convention):
    rng = np.random.default_rng(7)
    texel = 2.0
    for _ in range(10):
        points, frame = _random_triangle(rng)
        pixels, size = mesh_geom.triangle_pixels(frame, texel)
        cube = mesh_geom.plate_cube(frame, texel, size, planes.Placement(0, 5, 9), convention)
        corners = mesh_geom.plate_corners(cube, convention)
        p0, p1, apex = (points[i] for i in frame.order)
        right = corners[1] - corners[0]
        up = corners[3] - corners[0]
        width, height = size[0] / texel, size[1] / texel
        assert np.allclose(corners[0], p0, atol=1e-3)
        assert np.allclose(corners[0] + right * frame.length / width, p1, atol=1e-3)
        assert np.allclose(corners[0] + right * frame.apex / width + up * frame.height / height, apex, atol=1e-3)
        # 画像の画素の座標 (x 右、y 下) と板の上の点が合う: 画素 (x, y) → 左下 + right·x/幅 + up·(高さ − y)/高さ
        for pixel, point in zip(pixels, (p0, p1, apex)):
            on_plate = corners[0] + right * pixel[0] / size[0] + up * (size[1] - pixel[1]) / size[1]
            assert np.allclose(on_plate, point, atol=1e-3)


def test_plate_cube_has_one_textured_face_and_no_thickness():
    f = mesh_geom.triangle_frame(np.array([[0, 0, 0], [4, 0, 0], [1, 2, 0]], float))
    _pixels, size = mesh_geom.triangle_pixels(f, 2.0)
    cube = mesh_geom.plate_cube(f, 2.0, size, planes.Placement(0, 5, 9))
    assert cube["size"] == [4, 2, 0]
    assert cube["uv"] == {"north": {"uv": [5, 9], "uv_size": [8, 4]}}
    assert cube["pivot"] == cube["origin"]
