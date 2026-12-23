"""画像モードの動画の、時刻ごとの代表の色 (スクリーンのまわりの光に使う)。

ゲーム内のスクリプトは画像の中身を読めないので、変換のときに AMBIENT_SECONDS ごとの色を求めて、動画の一覧 (image_videos.js の
ambient) に入れておく。1 つの時刻は 16 進 7 桁: 色 6 桁 (rrggbb) と、光のブロックの段階 1 桁 (0〜f)。
計算は screen_effects.js の averageColor と同じ (色は鮮やかな所を重く、明るさは全部を同じ重さで見る)。
"""
import math

import numpy as np

# 色の間隔 (秒)。screen_effects.js の AMBIENT_SECONDS と同じ値
AMBIENT_SECONDS = 0.5


def frame_code(frame: np.ndarray) -> str:
    """1 コマ (高さ×幅×3 以上の uint8) の色と明るさの 7 桁。"""
    pixels = frame[..., :3].reshape(-1, 3).astype(np.float64)
    vivid = 0.1 + (pixels.max(axis=1) - pixels.min(axis=1)) / 255
    squares = pixels * pixels  # 線形の明るさの代わり (sRGB の曲線とほぼ同じ)
    color = [math.floor(math.sqrt(value) + 0.5) for value in vivid @ squares / vivid.sum()]
    luminance = float((squares @ (0.2126, 0.7152, 0.0722)).mean()) / 65025
    light = min(15, math.floor(15 * math.sqrt(luminance) + 0.5))
    return "".join(f"{value:02x}" for value in color) + f"{light:x}"


class AmbientTrack:
    """コマをそのまま通しながら、AMBIENT_SECONDS ごとの色を集める (コマは 1 回しか読めないため)。"""

    def __init__(self, fps: float):
        self.fps = fps
        self.codes: list[str] = []

    def __call__(self, frames):
        for index, frame in enumerate(frames):
            if index >= len(self.codes) * AMBIENT_SECONDS * self.fps:
                self.codes.append(frame_code(frame))
            yield frame

    @property
    def text(self) -> str:
        return "".join(self.codes)
