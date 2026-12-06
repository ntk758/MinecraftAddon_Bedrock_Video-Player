"""PMX を三角形のまま Minecraft の人物に入れるときの規模を測る (docs/research/mmd_mesh_competitor_2026-12.md の 5 章)。

使い方: python scripts/measure_mmd_mesh.py <リポジトリの場所> <PMX>
"""
import sys, math
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, sys.argv[1])
from mvcodec import mmd

pmx = Path(sys.argv[2])
m = mmd.read_pmx(pmx)
V, F = len(m.positions), len(m.faces)
print(f"vertices {V}  triangles {F}  bones {len(m.bones)}  materials {len(m.materials)}  morphs {len(m.morphs)}  rigid {len(m.rigid_bodies)}")
# 素材のテクスチャ
tex_sizes = {}
total_px = 0
for i, name in enumerate(m.textures):
    p = mmd.find_texture(pmx.parent, name)
    if p is None:
        print("  missing", name); continue
    with Image.open(p) as im:
        tex_sizes[i] = im.size
        total_px += im.size[0] * im.size[1]
        print(f"  tex {name}: {im.size[0]}x{im.size[1]}")
print(f"textures total {total_px} px = {total_px*4/2**20:.1f} MiB uncompressed")
# 高さ (MMD 単位)
h = m.positions[:, 1].max() - m.positions[:, 1].min()
print(f"height {h:.2f} MMD units")
# 三角形ごとの材質 → テクスチャ
mat_of = np.empty(F, int); k = 0
for j, mat in enumerate(m.materials):
    n = mat["face_count"] // 3
    mat_of[k:k+n] = j; k += n
# 関節: 三角形の頂点の主ボーンが揃わない
main = m.bone_indices[np.arange(V), np.argmax(m.bone_weights, 1)]
second = np.sort(m.bone_weights, 1)[:, -2]
tri_main = main[m.faces]
mixed = (tri_main[:, 0] != tri_main[:, 1]) | (tri_main[:, 1] != tri_main[:, 2])
print(f"triangles whose vertices have different main bones: {mixed.sum()} ({mixed.mean()*100:.1f}%)")
print(f"vertices with 2nd weight >= 0.1: {(second >= 0.1).sum()} ({(second >= 0.1).mean()*100:.1f}%)")
print(f"distinct main bones: {len(np.unique(main))}")
# 案 B: 三角形を板にするときの、各三角形の外接長方形 (三角形の平面の中、一番長い辺を x に) の面積 (テクセル)
P = m.positions[m.faces]  # (F,3,3)
UV = m.uvs[m.faces]
def rect_area(scale_mode):
    tot = 0.0; n_ok = 0
    for f in range(F):
        a, b, c = P[f]
        e = [b - a, c - b, a - c]
        L = [np.linalg.norm(x) for x in e]
        i = int(np.argmax(L))
        if L[i] < 1e-9: continue
        world_area = 0.5 * np.linalg.norm(np.cross(b - a, c - a))
        if world_area < 1e-12: continue
        width = L[i]; height = 2 * world_area / width
        t = m.materials[mat_of[f]]["texture"]
        if scale_mode == "source" and t in tex_sizes:
            tw, th = tex_sizes[t]
            u = UV[f] * np.array([tw, th])
            d1, d2 = u[1] - u[0], u[2] - u[0]
            uv_area = 0.5 * abs(d1[0] * d2[1] - d1[1] * d2[0])
            if uv_area < 1e-9: uv_area = 1.0
            s = math.sqrt(uv_area / world_area)  # texels per unit
        else:
            s = scale_mode
        tot += (math.ceil(width * s) + 2) * (math.ceil(height * s) + 2); n_ok += 1
    return tot, n_ok
for mode in ["source", 32.0, 16.0]:
    a, n = rect_area(mode)
    print(f"plates density={mode}: {n} plates, {a:.0f} texels = {a*4/2**20:.1f} MiB")
