"""torch を import できない状態 (ブラウザ版と同じ numpy の K-Means) で convert.main を動かし、時間を測る (計測用)。"""
import sys, time, io, contextlib
t0 = time.perf_counter()
sys.modules["torch"] = None
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
import convert
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    convert.main(sys.argv[1:])
print(f"no-torch total {time.perf_counter()-t0:.2f}s")
print([l for l in buf.getvalue().splitlines() if "SSIM" in l or "FileSize" in l or "PaletteColors" in l])
