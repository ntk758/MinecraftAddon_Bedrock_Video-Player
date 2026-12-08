"""MMD の姿勢 (IK・物理) と、描く 1 コマを cProfile で分けて測る (計測用)。"""
import cProfile, pstats, sys, time, os
os.environ.setdefault("OMP_NUM_THREADS", "1")
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
from pathlib import Path
import numpy as np
from image_mode import rig_anim
from mvcodec import mmd, mmd_render
pmx, vmd = sys.argv[1], sys.argv[2]
seconds, fps = float(sys.argv[3]), float(sys.argv[4])
w, h, ss = int(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7])

def top(pr, label, n=28):
    s = pstats.Stats(pr)
    rows = [(ct, tt, nc, f"{fn.split('wt_gpu_build')[-1]}:{ln}:{nm}") for (fn, ln, nm), (cc, nc, tt, ct, _) in s.stats.items()
            if 'wt_gpu_build' in fn]
    rows.sort(reverse=True)
    print(f"--- {label}")
    for r in rows[:n]: print('%8.2f %8.2f %8d %s' % r)

for physics in ("standard",):
    pr = cProfile.Profile(); t = time.perf_counter(); pr.enable()
    dance = rig_anim.PosedDance(pmx, vmd, seconds=seconds, rate=fps, log=lambda *a: None, physics=physics)
    pr.disable(); print(f"POSE physics={physics} {seconds}s@{fps}fps frames={len(dance.skins)} wall(cProfile)={time.perf_counter()-t:.2f}s")
    top(pr, "pose")
t = time.perf_counter(); dance0 = rig_anim.PosedDance(pmx, vmd, seconds=seconds, rate=fps, log=lambda *a: None, physics=None)
print(f"POSE physics=off wall={time.perf_counter()-t:.2f}s")
t = time.perf_counter(); dance = rig_anim.PosedDance(pmx, vmd, seconds=seconds, rate=fps, log=lambda *a: None, physics="standard")
print(f"POSE physics=standard wall(no profiler)={time.perf_counter()-t:.2f}s")
scene = mmd_render.Scene(dance.model, Path(pmx).parent, log=lambda *a: None)
settings = mmd_render.RenderSettings(width=w, height=h, supersample=ss, background=(255, 255, 255, 255))
i = len(dance.skins) // 2
verts, norms = scene.posed(dance.skins[i], {})
cam = mmd_render.framing_camera(verts, w / h)
mmd_render.render([(scene, verts, norms)], cam, settings)  # warm
t = time.perf_counter()
for _ in range(2):
    verts, norms = scene.posed(dance.skins[i], {})
    img = mmd_render.render([(scene, verts, norms)], cam, settings)
print(f"RENDER {w}x{h} ss={ss} per-frame wall={(time.perf_counter()-t)/2:.2f}s (1 process)")
pr = cProfile.Profile(); pr.enable()
verts, norms = scene.posed(dance.skins[i], {})
img = mmd_render.render([(scene, verts, norms)], cam, settings)
pr.disable(); top(pr, "render 1 frame")
