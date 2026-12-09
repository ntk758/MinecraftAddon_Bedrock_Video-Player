"""任意のスクリプトの main を cProfile で動かし、プロジェクトの関数の累積時間を出す (計測用)。
使い方: python prof_any.py <tag> <module_path> <args...>"""
import cProfile, pstats, sys, time, runpy, os
sys.path.insert(0, "D:/bvp_work/wt_gpu_build"); sys.path.insert(0, "D:/bvp_work/wt_gpu_build/scripts")
tag, path, args = sys.argv[1], sys.argv[2], sys.argv[3:]
sys.argv = [path] + args
pr = cProfile.Profile(); t0 = time.perf_counter(); pr.enable()
try:
    runpy.run_path(path, run_name="__main__")
except SystemExit as e:
    pass
pr.disable(); total = time.perf_counter() - t0
s = pstats.Stats(pr)
rows = [(ct, tt, nc, f"{fn.split('wt_gpu_build')[-1]}:{ln}:{nm}") for (fn, ln, nm), (cc, nc, tt, ct, _) in s.stats.items()
        if 'wt_gpu_build' in fn or nm in ('run', 'communicate', 'wait', 'save', 'encode', 'compress')]
rows.sort(reverse=True)
print(f"### {tag} wall(with cProfile)={total:.2f}s")
for r in rows[:int(os.environ.get('TOPN', 45))]: print('%8.2f %8.2f %8d %s' % r)
