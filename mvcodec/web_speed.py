"""ブラウザ版 (Pyodide) の変換だけで使う、同じ結果の速い実装のつなぎ。web/worker.js が読み込みの後に 1 回呼ぶ。"""
import numpy as np

from mvcodec import color, rangecode


def install(pack_range, to_js):
    """pack_range は web/range_coder.js の RangeCoder.pack (Uint8Array, Int32Array) -> Uint8Array か null。
    null と失敗のときは None を返し、Python 版 (rangecode.py) が処理する。to_js は pyodide.ffi.to_js。"""

    def pack(gop_bytes, frames):
        packed = pack_range(to_js(bytes(gop_bytes)), to_js(np.asarray(frames, dtype=np.int32).reshape(-1)))
        return None if packed is None else packed.to_bytes()

    rangecode.fast_pack = pack
    color.color_memory = color.ColorMemory()
