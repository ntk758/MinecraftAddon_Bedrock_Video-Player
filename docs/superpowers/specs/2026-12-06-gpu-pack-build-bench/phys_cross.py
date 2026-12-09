"""物理の np.cross を同じ式の書き下しに替えたとき、姿勢が 1 ビットも変わらないかと、時間 (計測用)。
使い方: python phys_cross.py {orig|fast} out.npy"""
import os, sys, time
os.environ.setdefault("OMP_NUM_THREADS", "1")
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
import numpy as np
from mvcodec import mmd_physics
mode, out = sys.argv[1], sys.argv[2]
if mode == "fast":
    def cross(a, b):
        a = np.asarray(a); b = np.asarray(b)
        a, b = np.broadcast_arrays(a, b)
        a0, a1, a2 = a[..., 0], a[..., 1], a[..., 2]
        b0, b1, b2 = b[..., 0], b[..., 1], b[..., 2]
        return np.stack([a1 * b2 - a2 * b1, a2 * b0 - a0 * b2, a0 * b1 - a1 * b0], axis=-1)
    class NP:  # mmd_physics の中の np.cross だけを差し替える
        def __getattr__(self, k): return cross if k == "cross" else getattr(np, k)
    mmd_physics.np = NP()
from image_mode import rig_anim
PMX = "D:/3rd test mmd/Tda式初音ミクV4X_Ver1.00/Tda式初音ミクV4X_Ver1.00/Tda式初音ミクV4X_Ver1.00.pmx"
VMD = "D:/3rd test mmd/[A]ddiction_モーション/[A]ddiction_モーション/[A]ddiction_Tda式.vmd"
t = time.perf_counter()
d = rig_anim.PosedDance(PMX, VMD, seconds=5, rate=30, log=lambda *a: None, physics="standard")
print(f"{mode}: physics standard 5s@30 wall={time.perf_counter()-t:.2f}s frames={len(d.skins)}")
np.save(out, np.stack([np.asarray(s) for s in d.skins]))
