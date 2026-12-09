"""人物がシートに入らず作り直すとき、1 回目に何秒使っているか (計測用。出来た人物は捨てる)。"""
import sys, time
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
from image_mode import rig_anim, rig as rigmod
PMX = "D:/3rd test mmd/Tda式初音ミクV4X_Ver1.00/Tda式初音ミクV4X_Ver1.00/Tda式初音ミクV4X_Ver1.00.pmx"
VMD = "D:/3rd test mmd/[A]ddiction_モーション/[A]ddiction_モーション/[A]ddiction_Tda式.vmd"
log = []
def wrap(mod, name):
    f = getattr(mod, name)
    def g(*a, **k):
        t = time.perf_counter()
        try:
            return f(*a, **k)
        finally:
            log.append((name, k.get("voxels"), k.get("texels"), round(time.perf_counter() - t, 2)))
    setattr(mod, name, g)
for n in ("build_rig", "rig_figure"): wrap(rigmod, n)
wrap(rig_anim, "figure_from_dance"); wrap(rig_anim, "PosedDance")
t = time.perf_counter()
fig = rig_anim.mmd_figure(PMX, VMD, identifier="animation.bench.figure", figure_blocks=6, seconds=10, log=lambda *a: None,
                          voxels=256, texels=2)
print("total", round(time.perf_counter() - t, 2), "resolution", fig.get("resolution"))
for r in log: print(r)
