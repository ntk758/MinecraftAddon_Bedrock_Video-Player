"""自動パレットの計算を「大きさ重視 (size、既定) / 速さ重視 (speed)」から選ぶ (convert.py --palette-priority)。

size は今までどおり (PyTorch があれば PyTorch の K-Means)。speed は PyTorch を読み込まず、numpy の K-Means
(ブラウザ版と同じ経路) で選ぶ。PyTorch の読み込み (約 2 秒) を省くぶん速く、データは少し大きくなることがある。
"""
import sys
import types
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import convert  # noqa: E402
from mvcodec import auto_palette  # noqa: E402


def frames(seed=1, count=6):
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 256, size=(4, 1, 1, 3))
    return [np.clip(base[i % 4] + rng.integers(-30, 31, size=(36, 64, 3)), 0, 255).astype(np.uint8)
            for i in range(count)]


def blocks_of(palette):
    return [tuple(np.asarray(b[1]).tolist()) if isinstance(b, tuple) else repr(b) for b in palette]


class _BrokenTorch(types.ModuleType):
    def __getattr__(self, name):
        raise AssertionError(f"torch.{name} は speed では使わない")


def test_priorities_are_size_and_speed():
    assert auto_palette.PALETTE_PRIORITIES == ("size", "speed")


def test_size_priority_is_the_default_and_keeps_the_output():
    candidates = convert.AUTO_PALETTE_CANDIDATES
    default = auto_palette.generate_auto_palette(frames(), candidates, max_colors=24, sample_stride=1)
    size = auto_palette.generate_auto_palette(frames(), candidates, max_colors=24, sample_stride=1, priority="size")
    assert blocks_of(size) == blocks_of(default)


def test_speed_priority_does_not_import_torch(monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", _BrokenTorch("torch"))
    palette = auto_palette.generate_auto_palette(frames(), convert.AUTO_PALETTE_CANDIDATES, max_colors=24,
                                                 sample_stride=1, priority="speed")
    assert len(palette) > 0


def test_speed_priority_matches_the_numpy_kmeans(monkeypatch):
    candidates = convert.AUTO_PALETTE_CANDIDATES
    speed = auto_palette.generate_auto_palette(frames(2), candidates, max_colors="auto", sample_stride=1,
                                               priority="speed")
    monkeypatch.setitem(sys.modules, "torch", None)  # import torch が ImportError になる (ブラウザ版の経路)
    numpy_path = auto_palette.generate_auto_palette(frames(2), candidates, max_colors="auto", sample_stride=1)
    assert blocks_of(speed) == blocks_of(numpy_path)


def test_unknown_priority_is_rejected():
    with pytest.raises(ValueError):
        auto_palette.generate_auto_palette(frames(), convert.AUTO_PALETTE_CANDIDATES, priority="fast")


def test_convert_cli_palette_priority_defaults_to_size():
    assert convert.parse_args(["--frames-dir", "x"]).palette_priority == "size"
    assert convert.parse_args(["--frames-dir", "x", "--palette-priority", "speed"]).palette_priority == "speed"
    with pytest.raises(SystemExit):
        convert.parse_args(["--frames-dir", "x", "--palette-priority", "fast"])


def test_the_palette_builder_passes_the_priority(monkeypatch):
    seen = []
    monkeypatch.setattr(auto_palette, "generate_auto_palette", lambda *a, **k: seen.append(k.get("priority")) or [])
    for priority in ("size", "speed"):
        build = convert.make_auto_palette_builder(None, priority=priority)
        build(frames(count=1), frames(count=1)[0])
    assert seen == [None, "speed"]   # 既定 (size) は今までと同じ呼び方 (priority を渡さない。差し替えた関数も動く)
