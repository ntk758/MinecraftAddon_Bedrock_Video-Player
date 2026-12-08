"""convert.main を動かし、段階ごとの壁時計の時間を測る (関数を外から包むだけ。製品コードは変えない)。
使い方: python stage_convert.py <tag> <convert.py の引数...>"""
import sys, time, json, collections
sys.path.insert(0, "D:/bvp_work/wt_gpu_build")
t_import0 = time.perf_counter()
import convert
from mvcodec import block_rdo as br
t_import = time.perf_counter() - t_import0
T = collections.defaultdict(float)
stack = []

def timed(name, fn):
    def w(*a, **k):
        t = time.perf_counter(); stack.append(0.0)
        try:
            return fn(*a, **k)
        finally:
            dt = time.perf_counter() - t; child = stack.pop()
            T[name] += dt - child
            if stack: stack[-1] += dt
    return w

def timed_gen(name, genfn):
    def w(*a, **k):
        g = genfn(*a, **k)
        def it():
            while True:
                t = time.perf_counter(); stack.append(0.0)
                try:
                    v = next(g)
                except StopIteration:
                    dt = time.perf_counter() - t; child = stack.pop(); T[name] += dt - child
                    if stack: stack[-1] += dt
                    return
                dt = time.perf_counter() - t; child = stack.pop(); T[name] += dt - child
                if stack: stack[-1] += dt
                yield v
        return it()
    return w

convert.ffmpeg_frame_generator = timed_gen("decode(ffmpeg+resize)", convert.ffmpeg_frame_generator)
convert.quantize_frames_gpu = timed_gen("quantize(GPU path)", convert.quantize_frames_gpu)
convert.quantize_frames_cpu = timed_gen("quantize(CPU path)", convert.quantize_frames_cpu)
convert.analyze_gops = timed("analyze_gops(scene+auto palette, excl. decode)", convert.analyze_gops)
convert.select_gpu = timed("select_gpu(+torch import/self-test)", convert.select_gpu)
convert.calculate_ssim_global = timed("ssim(eval)", convert.calculate_ssim_global)
convert.build_frame_data = timed("build_frame_data", convert.build_frame_data)
convert.write_frame_data = timed("write_frame_data", convert.write_frame_data)
br.BlockRDO.__call__ = timed("block_rdo", br.BlockRDO.__call__)
_orig_make = convert.make_encoder
def make_encoder(*a, **k):
    e = _orig_make(*a, **k)
    e.add = timed("encoder.add(motion/tiles/entropy)", e.add)
    _best = e.best
    def best():
        b = _best(); b.finish = timed("encoder.finish", b.finish); return b
    e.best = best
    return e
convert.make_encoder = make_encoder
tag = sys.argv[1]
t0 = time.perf_counter()
rc = convert.main(sys.argv[2:])
total = time.perf_counter() - t0
other = total - sum(T.values())
out = {"tag": tag, "total_s": round(total, 2), "import_s": round(t_import, 2),
       "stages": {k: round(v, 2) for k, v in sorted(T.items(), key=lambda x: -x[1])}, "other_s": round(other, 2)}
print("RESULT " + json.dumps(out, ensure_ascii=False))
