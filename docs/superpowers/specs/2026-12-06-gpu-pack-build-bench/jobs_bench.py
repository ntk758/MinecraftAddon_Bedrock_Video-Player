"""描くプロセスの数を変えて、1 秒に何コマ描けるかを測る (計測用。描いた PNG はすぐ消す)。
使い方: python jobs_bench.py jobs frames"""
import os, sys, time, shutil, tempfile
for n in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"): os.environ.setdefault(n, "1")
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
PMX = "D:/3rd test mmd/Tda式初音ミクV4X_Ver1.00/Tda式初音ミクV4X_Ver1.00/Tda式初音ミクV4X_Ver1.00.pmx"
VMD = "D:/3rd test mmd/[A]ddiction_モーション/[A]ddiction_モーション/[A]ddiction_Tda式.vmd"
if __name__ == "__main__":
    import psutil
    from mvcodec import mmd_video, mmd_render
    from image_mode import rig_anim
    jobs, frames = int(sys.argv[1]), int(sys.argv[2])
    d = rig_anim.PosedDance(PMX, VMD, seconds=2, rate=30, log=lambda *a: None, physics=None)
    settings = dict(width=1280, height=720, supersample=2, background=(255, 255, 255, 255))
    scene = mmd_render.Scene(d.model, Path(PMX).parent, log=lambda *a: None)
    v, _ = scene.posed(d.skins[30], {})
    cam = mmd_render.framing_camera(v, 1280 / 720)
    camt = (tuple(cam.eye), tuple(cam.target), tuple(cam.up), cam.fov)
    tmp = Path(tempfile.mkdtemp(dir="."))
    print("avail GiB", round(psutil.virtual_memory().available / 2**30, 1), "default_jobs", mmd_video.default_jobs(1280, 720, 2))
    try:
        ex = ProcessPoolExecutor(max_workers=jobs, initializer=mmd_video._worker_init, initargs=(PMX, None, settings, None))
        list(ex.map(mmd_video._render_one, [(i, tmp / f"w{i}.png", d.skins[i % len(d.skins)], {}, camt) for i in range(jobs)]))
        t = time.perf_counter()
        r = list(ex.map(mmd_video._render_one, [(i, tmp / f"{i}.png", d.skins[i % len(d.skins)], {}, camt) for i in range(frames)]))
        wall = time.perf_counter() - t
        ex.shutdown()
        print(f"jobs={jobs} frames={frames} wall={wall:.1f}s fps={frames/wall:.2f} per-frame-in-proc={np.mean([x[1] for x in r]):.2f}s")
    finally:
        shutil.rmtree(tmp)
