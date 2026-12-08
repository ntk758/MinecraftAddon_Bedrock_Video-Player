"""画像モードのシートの PNG を、順に作るのとスレッドで並べるので、時間とバイト列を比べる (計測用。出来たパックは消す)。"""
import sys, time, os
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
from concurrent.futures import ThreadPoolExecutor
import convert_image_mode as cim
sheets = []
orig = cim.sheet_file
def capture(image, *a, **k):
    sheets.append(image.copy()); return orig(image, *a, **k)
cim.sheet_file = capture
sys.argv = ["convert_image_mode.py", "testsrc2_10s.mp4", "--width", "1280", "--height", "720", "--fps", "30",
            "--allow-over-budget", "-o", "png_par_tmp.mcaddon"]
try:
    cim.main()
except SystemExit:
    pass
os.remove("png_par_tmp.mcaddon") if os.path.exists("png_par_tmp.mcaddon") else None
for p in ("png_par_tmp.report.json",):
    os.path.exists(p) and os.remove(p)
print("sheets", len(sheets), sheets[0].size, sheets[0].mode)
t = time.perf_counter(); seq = [cim.png_bytes(s) for s in sheets]; ts = time.perf_counter() - t
for n in (4, 8, 16):
    t = time.perf_counter()
    with ThreadPoolExecutor(n) as ex: par = list(ex.map(cim.png_bytes, sheets))
    tp = time.perf_counter() - t
    print(f"seq {ts:.2f}s  threads={n} {tp:.2f}s  identical={par == seq}")
