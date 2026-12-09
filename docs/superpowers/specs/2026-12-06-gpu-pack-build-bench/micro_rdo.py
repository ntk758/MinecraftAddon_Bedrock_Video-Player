"""block_rdo の歪みの計算 (候補 6 つ × OkLab 参照・3×3 ぼかし・二乗差・8×8 の和) に相当する処理の時間を、
numpy (今の書き方に近い) / torch CPU / torch DirectML で比べる (時間を測るためだけの実行。製品コードは使わない)。"""
import time, sys
import numpy as np, torch, torch_directml
H, W, K, P, B = int(sys.argv[1]), int(sys.argv[2]), 6, 64, 8
rng = np.random.default_rng(0)
pal = rng.random((P, 3), np.float32) * 100
src = rng.random((H, W, 3), np.float32) * 100
cands = rng.integers(0, P, (K, H, W)).astype(np.int64)

def blur_np(x):
    p = np.pad(x, ((1, 1), (1, 1), (0, 0)), mode="edge")
    return sum(p[y:y + H, xx:xx + W] for y in range(3) for xx in range(3)) / 9

def np_run():
    sb = blur_np(src); out = []
    for k in range(K):
        lab = pal[cands[k]]
        e = ((blur_np(lab) - sb) ** 2).sum(-1) + 0.25 * ((lab - src) ** 2).sum(-1)
        out.append(e.reshape(H // B, B, W // B, B).sum((1, 3)))
    return np.stack(out)

def torch_run(dev, pal_t, src_t, c_t):
    def blur(x):  # x: (N, 3, H, W)
        return torch.nn.functional.avg_pool2d(torch.nn.functional.pad(x, (1, 1, 1, 1), mode="replicate"), 3, 1)
    s = src_t.permute(2, 0, 1)[None]
    sb = blur(s)
    lab = pal_t[c_t].permute(0, 3, 1, 2)  # (K,3,H,W)
    e = ((blur(lab) - sb) ** 2).sum(1) + 0.25 * ((lab - s) ** 2).sum(1)
    return torch.nn.functional.avg_pool2d(e[:, None], B)[:, 0] * B * B

def bench(name, fn, n=20):
    fn(); t = time.perf_counter()
    for _ in range(n): r = fn()
    print(f"{name:34s} {(time.perf_counter()-t)/n*1000:8.2f} ms/frame")
    return r

ref = bench("numpy", np_run)
pc = torch.from_numpy(pal); sc = torch.from_numpy(src); cc = torch.from_numpy(cands)
bench("torch CPU", lambda: torch_run("cpu", pc, sc, cc).numpy())
dml = torch_directml.device()
pd, sd = pc.to(dml), sc.to(dml)
r = bench("torch DML (upload cands+download)", lambda: torch_run(dml, pd, sd, cc.to(dml)).cpu().numpy())
print("max abs diff vs numpy", float(np.abs(r - ref).max()), "rel", float(np.abs(r - ref).max() / np.abs(ref).max()))
cd = cc.to(dml)
bench("torch DML (data resident)", lambda: torch_run(dml, pd, sd, cd).cpu().numpy())
