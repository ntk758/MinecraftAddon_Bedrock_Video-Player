"""scene_score を、コマごとの値 (float・ヒストグラム・輪郭の強さ) を 1 回だけ計算する形にしたとき、値が同じかと時間 (計測用)。"""
import sys, time, subprocess
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
import numpy as np
import convert
w, h = int(sys.argv[1]), int(sys.argv[2])
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "testsrc2_30s.mp4", "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                     capture_output=True).stdout
frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
def feats(a):
    a = a.astype(np.float32)
    hist = np.bincount((a.reshape(-1) // 8).astype(np.int64), minlength=32)
    gx, gy = np.gradient(a.mean(axis=2))
    return a, hist, np.sqrt(gx**2 + gy**2)
def score(fa, fb):
    a, ha, ea = fa; b, hb, eb = fb
    sad = np.abs(a - b).mean()
    hist_diff = np.abs(ha - hb).sum() / a.size * 255.0
    edge = np.abs(ea - eb).mean()
    return 0.5 * sad + 0.3 * hist_diff + 0.2 * edge
t = time.perf_counter(); ref = [convert.scene_score(frames[i - 1], frames[i]) for i in range(1, len(frames))]; t0 = time.perf_counter() - t
t = time.perf_counter(); f = [feats(x) for x in frames]; new = [score(f[i - 1], f[i]) for i in range(1, len(frames))]; t1 = time.perf_counter() - t
print(f"{w}x{h} frames={len(frames)} now={t0:.2f}s cached+bincount={t1:.2f}s identical={ref == new} maxdiff={max(abs(a-b) for a,b in zip(ref,new))}")
