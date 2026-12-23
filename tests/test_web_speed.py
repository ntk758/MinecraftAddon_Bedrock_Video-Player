"""ブラウザ版の変換を速くする所: 区間符号の JS 版 (web/range_coder.js) が、Python 版と 1 バイトも違わない。"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mvcodec import rangecode  # noqa: E402
from mvcodec.encode import encode_varint  # noqa: E402
from mvcodec.stream import StreamEncoder  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def gop_of(frames_of_runs):
    """[[(間隔, 長さ - 1, 色)]] のコマの v5 のバイト列と (offset, length)。"""
    gop, frames = bytearray(), []
    for number, runs in enumerate(frames_of_runs):
        start = len(gop)
        encode_varint(number << 3, gop)
        encode_varint(len(runs), gop)
        for gap, length, level in runs:
            encode_varint((gap << 13) | (length << 7) | level, gop)
        frames.append((start, len(gop) - start))
    return bytes(gop), frames


def encoded_gop():
    """動き補償とタイルも使う、本物のエンコーダの GOP。"""
    rng = np.random.default_rng(3)
    board = rng.integers(0, 40, (48, 80)).repeat(2, 0).repeat(2, 1)[:64, :96]
    encoder = StreamEncoder(96, 64, [0, 24], keyframe_interval=0, adaptive_fps=False, tile_size=8)
    for number in range(24):
        frame = np.roll(board, number, axis=1)
        frame[8:24, 16:32] = (number // 3) % 5
        frame = np.where(rng.random(frame.shape) < 0.02, rng.integers(0, 60, frame.shape), frame)
        encoder.add(number, 0, frame)
    assert encoder.stats.motion_frames and encoder.stats.tile_frames
    return bytes(encoder._gop_binary), list(encoder._gop_frames)


def cases():
    rng = np.random.default_rng(7)
    noisy = [[(int(2 ** rng.uniform(0, 17)) - 1, int(rng.integers(0, 64)), int(rng.integers(0, 128))) for _ in range(400)]
             for _ in range(30)]
    # 桁上げが続く形 (同じ記号が並ぶ) と、間隔の区分の境目
    return [encoded_gop(), gop_of(noisy), gop_of([[(5, 3, 64)] * 3000]), gop_of([[(0, 63, 127)] * 5000]),
            gop_of([[(0, 0, 0), (3, 63, 127), (4, 1, 5), (7, 2, 5), (8, 0, 9), (2 ** 18 - 1, 5, 1), (2 ** 18, 0, 0)],
                    [(2 ** 30 + 12345, 63, 127), (2 ** 31 - 1, 0, 0)], []])]


def pack_with_node(tmp_path, gops):
    data = tmp_path / "gops.json"
    data.write_text(json.dumps([{"gop": gop.hex(), "spans": [n for frame in frames for n in frame]} for gop, frames in gops]))
    result = subprocess.run(["node", "tests/js/range_coder_run.mjs", str(data)], capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 0, result.stderr
    return [None if row is None else bytes.fromhex(row) for row in json.loads(result.stdout)]


@needs_node
def test_js_range_coder_writes_the_same_bytes_as_python(tmp_path):
    gops = cases()
    for (gop, frames), packed in zip(gops, pack_with_node(tmp_path, gops)):
        assert packed == rangecode.pack_gop_range(gop, frames)
        assert rangecode.unpack_gop_range(packed) == gop


@needs_node
def test_js_range_coder_leaves_odd_frames_to_python(tmp_path):
    """最短でない varint・ランの数の違い・途中で切れたコマは None (Python 版が同じ例外を出す)。"""
    gop, frames = gop_of([[(0, 0, 5)]])
    padded = gop[:-1] + bytes([0x85, 0x00])
    broken = [(padded, [(0, len(padded))]), (gop + gop[-1:], [(0, len(gop) + 1)]), (gop[:-1] + b"\x85", [(0, len(gop))]),
              (gop, [(0, len(gop) + 40)]), gop_of([[(2 ** 31, 0, 0)]])]
    assert pack_with_node(tmp_path, broken) == [None] * len(broken)
    for bad_gop, bad_frames in broken[:4]:
        with pytest.raises((ValueError, IndexError)):
            rangecode.pack_gop_range(bad_gop, bad_frames)


def test_fast_packer_is_used_only_when_it_answers(monkeypatch):
    gop, frames = gop_of([[(0, 0, 5), (9, 3, 7)]])
    expected = rangecode.pack_gop_range(gop, frames)
    asked = []
    monkeypatch.setattr(rangecode, "fast_pack", lambda data, spans: asked.append((data, spans)) or b"packed")
    assert rangecode.pack_gop_range(gop, frames) == b"packed"
    assert asked == [(gop, frames)]
    monkeypatch.setattr(rangecode, "fast_pack", lambda data, spans: None)
    assert rangecode.pack_gop_range(gop, frames) == expected


def _pictures_with_shared_colors():
    """コマごとに少しずつ色が入れ替わる絵。色が 1 つだけのコマと、パレットの替わり目も入れる。"""
    rng = np.random.default_rng(4)
    colors = rng.integers(0, 256, (400, 3), np.uint8)
    for number in range(8):
        colors[rng.integers(0, 400, 60)] = rng.integers(0, 256, (60, 3), np.uint8)
        picture = colors[rng.integers(0, 400, (40, 56))]
        if number == 4:
            picture[:] = colors[0]
        yield number, picture


def test_remembered_colors_give_the_same_picture(monkeypatch):
    from mvcodec import color
    rng = np.random.default_rng(9)
    palettes = [rng.integers(0, 256, (24, 3)).astype(np.float64) for _ in range(2)]
    noise = rng.random((40, 56), np.float32)
    settings = color.FLAT_AREA_SETTINGS["smooth"]

    def convert():
        out = []
        for number, picture in _pictures_with_shared_colors():
            palette = palettes[number // 6]
            flat = np.zeros((40, 56), bool)
            flat[:, :20] = number % 3 != 0
            out.append(color._knoll_flat_areas(picture, palette, noise, None, 8, 1.0, palette[:, 0].astype(np.float32) / 40,
                                               flat, settings))
        return out

    plain = convert()
    solved = []
    solve = color._knoll_colors
    monkeypatch.setattr(color, "_knoll_colors", lambda src, *rest: solved.append(len(src)) or solve(src, *rest))
    monkeypatch.setattr(color, "color_memory", color.ColorMemory())
    remembered = convert()
    assert all(np.array_equal(a, b) for a, b in zip(plain, remembered))
    assert 0 < sum(solved[2:]) < 0.5 * sum(len(np.unique(p.reshape(-1, 3), axis=0)) for _n, p in _pictures_with_shared_colors())


def test_color_memory_starts_over_when_full(monkeypatch):
    from mvcodec import color
    monkeypatch.setattr(color.ColorMemory, "LIMIT", 500)
    memory = color.ColorMemory()
    rng = np.random.default_rng(0)

    def solve(keys):
        return keys % 7, np.stack([keys % 5, keys % 3]), keys % 2 == 0

    for _ in range(20):
        keys = np.unique(rng.integers(0, 2000, 200))
        first, cands, mixed = memory.lookup("palette", keys, solve)
        assert np.array_equal(first, keys % 7) and np.array_equal(cands, np.stack([keys % 5, keys % 3]))
        assert np.array_equal(mixed, keys % 2 == 0)
        assert memory.size() <= 700


def test_install_turns_on_the_color_memory(monkeypatch):
    from mvcodec import color, web_speed
    monkeypatch.setattr(rangecode, "fast_pack", None)
    monkeypatch.setattr(color, "color_memory", None)
    web_speed.install(lambda *_: None, bytes)
    assert isinstance(color.color_memory, color.ColorMemory)
