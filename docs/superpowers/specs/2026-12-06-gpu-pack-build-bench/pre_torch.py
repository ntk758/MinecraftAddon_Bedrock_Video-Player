"""convert.main の前に、torch の import を別のスレッドで始めておくと全体が何秒になるか (計測用)。
使い方: python pre_torch.py {pre|plain} <convert の引数...>"""
import sys, time, threading
t0 = time.perf_counter()
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
if sys.argv[1] == "pre":
    threading.Thread(target=lambda: __import__("torch"), daemon=True).start()
import convert
import io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    convert.main(sys.argv[2:])
print(f"{sys.argv[1]} total {time.perf_counter()-t0:.2f}s")
