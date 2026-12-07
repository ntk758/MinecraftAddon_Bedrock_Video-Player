"""画像モードとブロックモードの再生のずれを測る、試験用の動画を作る (TODO.md の P0-2・P0-3・P1-4)。

    python scripts/make_sync_test_video.py out/sync60.mp4 [--seconds 60] [--fps 20] [--hold 1]

動画の中身 (320x180):
- 毎秒の頭の 1 コマは、真ん中 (縦横それぞれ 3 分の 1) が白一色になる (光)。音は毎秒の頭に 1 kHz・50 ms のクリック、それ以外は無音
- 下の端の帯は「コマの符号」: コマの番号 (0〜2047、超えたら 0 に戻る) を 11 個の四角で 2 進数にしたもの (左が上の桁)。
  四角は左右の半分で白黒が逆で、左が白なら 1。左右を比べて読むので、ゲームの明るさや陰が変わっても読める。
  左右が同じ色の四角があれば、そのコマは読めない (画面が隠れた・2 つのコマが混ざった)
- 左上にコマの番号を大きく書く (録画を目で見る用)。背景の色の帯はコマごとにずれる (毎コマ絵が変わる)
- --hold N で同じ絵を N コマ続ける (2 コマ打ちのアニメの代わり。P1-4 の重なったコマの確認用)

録画は scripts/analyze_recording.py の --flash (光とクリックの時刻の差) と --frame-code (コマの番号の列・飛び) で読む。
両方の領域は、録画の中でこの動画の真ん中・下の端の帯が映っている所を x,y,w,h で渡す。
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mvcodec.resources import use_utf8_for_pipes  # noqa: E402

CODE_BITS = 11
DEFAULT_SIZE = (320, 180)
CLICK_HZ = 1000
CLICK_SECONDS = 0.05
AUDIO_RATE = 48000
# 3x5 の数字 (目で見る用)。1 は塗る画素
DIGITS = ["111101101101111", "010110010010111", "111001111100111", "111001111001111", "101101111001001",
          "111100111001111", "111100111101111", "111001001001001", "111101111101111", "111101111001111"]


def code_region(size: tuple[int, int] = DEFAULT_SIZE) -> tuple[int, int, int, int]:
    """コマの符号の帯 (下の端、高さの 8 分の 1) の x,y,w,h。"""
    width, height = size
    strip = height // 8
    return 0, height - strip, width, strip


def flash_region(size: tuple[int, int] = DEFAULT_SIZE) -> tuple[int, int, int, int]:
    """光る所 (真ん中、縦横それぞれ 3 分の 1) の x,y,w,h。"""
    width, height = size
    return width // 3, height // 3, width // 3, height // 3


def _draw_number(frame: np.ndarray, number: int, x: int, y: int, scale: int) -> None:
    for k, digit in enumerate(str(number)):
        bitmap = np.array([int(c) for c in DIGITS[int(digit)]], bool).reshape(5, 3)
        block = np.kron(bitmap, np.ones((scale, scale), bool))
        left = x + k * 4 * scale
        frame[y:y + block.shape[0], left:left + block.shape[1]][block] = 255


def sync_frame(code: int, size: tuple[int, int] = DEFAULT_SIZE, bits: int = CODE_BITS, flash: bool = False) -> np.ndarray:
    """コマの番号 code の絵 (高さ, 幅, 3) の uint8。"""
    width, height = size
    columns = (np.arange(width) + code * 7) % width
    hue = columns * 6 // width
    palette = np.array([[200, 60, 60], [200, 200, 60], [60, 200, 60], [60, 200, 200], [60, 60, 200], [200, 60, 200]],
                       np.uint8)
    frame = np.broadcast_to(palette[hue][None], (height, width, 3)).copy()
    frame[: height // 4] //= 3
    _draw_number(frame, code, 4, 4, max(2, height // 60))
    if flash:
        fx, fy, fw, fh = flash_region(size)
        frame[fy:fy + fh, fx:fx + fw] = 255
    x, y, w, h = code_region(size)
    cell = w / bits
    for i in range(bits):
        bit = (code >> (bits - 1 - i)) & 1
        x0, xm, x1 = round(x + i * cell), round(x + (i + 0.5) * cell), round(x + (i + 1) * cell)
        frame[y:y + h, x0:xm] = 255 if bit else 0
        frame[y:y + h, xm:x1] = 0 if bit else 255
    return frame


def sync_frames(seconds: int = 60, fps: int = 20, size: tuple[int, int] = DEFAULT_SIZE, hold: int = 1,
                bits: int = CODE_BITS):
    """(コマの番号, 絵) を seconds × fps コマ。番号は hold コマごとに 1 進み、2 ** bits で 0 に戻る。光は毎秒の頭の 1 コマ。"""
    for i in range(seconds * fps):
        code = (i // max(1, hold)) % (2 ** bits)
        yield code, sync_frame(code, size, bits, flash=i % fps == 0)


def make_sync_test_video(out: Path, seconds: int = 60, fps: int = 20, size: tuple[int, int] = DEFAULT_SIZE,
                         hold: int = 1, click_offset: float = 0.0) -> Path:
    """試験用の動画 (mp4、H.264 と AAC) を書いて、そのパスを返す。click_offset は、クリックを光より遅らせる秒
    (道具そのものの確かめ用。実機の確認では 0)。"""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg が見つかりません")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    width, height = size
    click = (f"if(gte(t,{click_offset})*lt(mod(t-{click_offset},1),{CLICK_SECONDS}),"
             f"0.8*sin(2*PI*{CLICK_HZ}*t),0)")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
           "-r", str(fps), "-i", "-", "-f", "lavfi", "-i", f"aevalsrc='{click}':s={AUDIO_RATE}:d={seconds}",
           "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)]
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _code, frame in sync_frames(seconds, fps, size, hold):
            process.stdin.write(frame.tobytes())
    finally:
        process.stdin.close()
        error = process.stderr.read().decode("utf-8", "replace").strip()
        code = process.wait()
    if code != 0:
        raise RuntimeError(f"ffmpeg が動画を書けません: {error[-500:]}")
    return out


def main(argv=None) -> int:
    use_utf8_for_pipes()
    parser = argparse.ArgumentParser(description="再生のずれを測る試験用の動画 (毎秒の光とクリック、コマの符号) を作る")
    parser.add_argument("out", help="書く mp4 のパス")
    parser.add_argument("--seconds", type=int, default=60, help="長さ (秒、既定 60)")
    parser.add_argument("--fps", type=int, default=20, help="fps (既定 20)")
    parser.add_argument("--hold", type=int, default=1, help="同じ絵を続けるコマの数 (既定 1。2 で 2 コマ打ち)")
    args = parser.parse_args(argv)
    if args.seconds < 1 or args.fps < 1 or args.hold < 1:
        print("エラー: --seconds・--fps・--hold は 1 以上にしてください", file=sys.stderr)
        return 1
    try:
        out = make_sync_test_video(Path(args.out), args.seconds, args.fps, hold=args.hold)
    except RuntimeError as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1
    region = ",".join(map(str, code_region()))
    flash = ",".join(map(str, flash_region()))
    print(f"書きました: {out} ({args.seconds} 秒、{args.fps} fps、{DEFAULT_SIZE[0]}x{DEFAULT_SIZE[1]})")
    print(f"この動画の中の座標: 光 {flash}、コマの符号 {region} (録画では映っている所に合わせて渡す)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
