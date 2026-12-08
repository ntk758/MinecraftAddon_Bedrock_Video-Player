"""骨で動かす人物 (ボクセル / 三角形) を作る時間を cProfile で分ける (計測用)。"""
import cProfile, pstats, sys, time
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
from image_mode import rig_anim, rig as rigmod
pmx, vmd, shape, seconds, physics = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5]
physics = None if physics == "off" else physics
kw = dict(identifier="animation.bench.figure", figure_blocks=6, seconds=seconds, log=lambda *a: None, physics=physics)
pr = cProfile.Profile(); t = time.perf_counter(); pr.enable()
if shape == "mesh":
    fig = rig_anim.mesh_figure(pmx, vmd, **kw)
else:
    fig = rig_anim.mmd_figure(pmx, vmd, voxels=int(sys.argv[6]), texels=int(sys.argv[7]), **kw)
pr.disable()
print(f"### {shape} {sys.argv[6:] } seconds={seconds} physics={physics} wall(cProfile)={time.perf_counter()-t:.2f}s resolution={fig.get('resolution')}")
s = pstats.Stats(pr)
rows = [(ct, tt, nc, f"{fn.split('wt_gpu_build')[-1]}:{ln}:{nm}") for (fn, ln, nm), (cc, nc, tt, ct, _) in s.stats.items() if 'wt_gpu_build' in fn]
rows.sort(reverse=True)
for r in rows[:32]: print('%8.2f %8.2f %8d %s' % r)
