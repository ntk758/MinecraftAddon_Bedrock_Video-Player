"""MMD の描き手 (mvcodec/mmd_render.py) と同じ絵を、GPU のラスタライザー (wgpu-py) で描く (Rendered Mode の --renderer gpu)。

設計: docs/superpowers/specs/2026-12-06-gpu-pack-build-design.md の G1。式は mmd_render の _shade・_toon_shade・_sample・
_fragment_alpha・_ShadowView・_apply_ground_shadow・_composite と同じで、どの三角形を描くか (裏・手前・輪郭線の殻) は
mmd_render._build_mesh をそのまま使う。画素はラスタライズの規則 (画素の中心の扱い) と float32 の丸めで少し違う。

GPU でするもの: 三角形を画素にする・深さ・色付け (テクスチャ・スフィア・トゥーン・鏡面)・セルフシャドウの地図と PCF・
地面の影の覆い・半透明の深さの剥がし (手前から MAX_PEEL_LAYERS 層)。CPU (numpy) でするもの: 頂点の変形 (Scene.posed)、
描く三角形の選び方 (_build_mesh)、影の地図の向きと大きさ (build_shadow_map と同じ)、最後の重ね合わせと縦横 N 倍の縮小。

窓は作らない。描く先は float のテクスチャで、読み戻して numpy にする。wgpu-py が無い・アダプターが取れないときは
unavailable_reason() が理由を返し、呼ぶ側は CPU の描き手に戻る。
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image

from mvcodec import mmd_render as mr

# 描き方の版 (mmd_render.RENDERER_VERSION と別。再開で、CPU の描き手のコマと混ぜない)
RENDERER_VERSION = 1
# 半透明を手前から何層まで重ねるか (奥の層は捨てる)
MAX_PEEL_LAYERS = 8
# 影の PCF の格子の点の数の上限 (SHADOW_QUALITIES の一番大きい格子 5×5)
MAX_PCF_TAPS = 25
_FAR_INF = 3.0e38

_reason_cache: list = []


def unavailable_reason() -> str | None:
    """GPU の描き手が使えないときの理由 (日本語 1 行)。使えるなら None。1 回だけ調べて覚える。"""
    if not _reason_cache:
        _reason_cache.append(_probe())
    return _reason_cache[0]


def _probe() -> str | None:
    try:
        import wgpu  # noqa: F401
    except Exception as error:  # ImportError のほか、DLL が読めないときの OSError など
        return f"wgpu-py を読み込めません (pip install -r requirements-gpu-render.txt): {error}"
    try:
        _device()
    except Exception as error:
        return f"GPU のアダプターを使えません: {error}"
    return None


def adapter_problem(info) -> str | None:
    """アダプターが GPU でなければ、その理由 (日本語 1 行)。GPU なら None。

    GPU の無い PC では、Windows に必ずある「Microsoft Basic Render Driver」(D3D12 の WARP。種類は CPU) が選ばれる。
    これで描くと CPU のソフトウェアのラスタライズになり、速くならないので CPU の描き手 (プロセスを並べる) に戻す。"""
    if str(info.get("adapter_type", "")).lower() == "cpu":
        return f"GPU が見つかりません (CPU で描くソフトウェアのアダプター {info.get('device', '')} しかありません)"
    return None


def self_test() -> dict:
    """GPU の描き手で小さなコマを 1 枚描いてみる (EXE の --self-check の動作の報告)。例外は出さない。

    返すのは {"status": "ok", "ms", "adapter", "backend"} か {"status": "unavailable", "reason"} か
    {"status": "failed", "error"}。モデルも影も描かず背景だけだが、DLL・シェーダー (全部のパイプラインを作る)・描く
    パス・読み戻しを通る。"""
    import time

    reason = unavailable_reason()
    if reason is not None:
        return {"status": "unavailable", "reason": reason}
    try:
        background = (40, 80, 120, 255)
        start = time.perf_counter()
        renderer = GpuRenderer([], mr.RenderSettings(32, 18, background=background, self_shadow=False,
                                                     ground_shadow=False))
        image = renderer.render([], mr.Camera(eye=np.array([0.0, 10.0, -40.0]), target=np.array([0.0, 10.0, 0.0])))
        ms = (time.perf_counter() - start) * 1000
        if image.shape != (18, 32, 4) or not np.all(image[..., :3] == background[:3]):
            raise RuntimeError("描いたコマが背景の色になりませんでした")
        info = renderer.adapter.info
        return {"status": "ok", "ms": round(ms, 1), "adapter": str(info.get("device", "")),
                "backend": str(info.get("backend_type", ""))}
    except Exception as error:  # noqa: BLE001 (失敗も報告の中身。呼ぶ側は CPU の描き手に戻る)
        return {"status": "failed", "error": f"{type(error).__name__}: {error}"[:300]}


_device_cache: list = []


def _device():
    """(adapter, device, 使える機能) を 1 回だけ作って使い回す。"""
    if not _device_cache:
        import wgpu

        adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        if adapter is None:
            raise RuntimeError("アダプターがありません")
        problem = adapter_problem(adapter.info)
        if problem is not None:
            raise RuntimeError(problem)
        features = []
        if "float32-blendable" in adapter.features:
            features.append("float32-blendable")
        device = adapter.request_device_sync(required_features=features)
        _device_cache.append((adapter, device, set(features)))
    return _device_cache[0]


# --- シェーダー ---

_SHADER = """
struct Globals {
    size: vec4f,          // 描く幅, 高さ, 深さの遠い端, 光の色
    light_cam: vec4f,     // カメラの空間の光の進む向き (単位), w = 影の地図があるか
    shadow_m0: vec4f,     // カメラの空間 → 影の地図の q の行列 (列ごと) と、w に texel・radius・taps・nx
    shadow_m1: vec4f,
    shadow_m2: vec4f,
    shadow_o: vec4f,      // q の原点 (xyz), w = ny
    shadow_lo: vec4f,     // 地図の左上 (xy), z = 深さの下限, w = 深さの幅
    taps: array<vec4f, 25>,
};

struct Material {
    diffuse: vec4f,
    ambient: vec4f,       // w = shininess
    specular: vec4f,      // w = 鏡面を描くか
    edge: vec4f,
    tex_mul: vec4f,
    tex_add: vec4f,
    sph_mul: vec4f,
    sph_add: vec4f,
    toon_mul: vec4f,
    toon_add: vec4f,
    info: vec4u,          // x = 印 (下の BIT_*), y = トゥーンの画像の高さ
};

const BIT_TEXTURE: u32 = 1u;
const BIT_SPHERE: u32 = 2u;
const BIT_SPHERE_ADD: u32 = 4u;
const BIT_TOON_SHARED: u32 = 8u;
const BIT_TOON_IMAGE: u32 = 16u;
const BIT_MAYBE_CLEAR: u32 = 32u;
const BIT_RECEIVER: u32 = 64u;
const KIND_EDGE: u32 = 1u;
const KIND_BACK: u32 = 2u;

const ALPHA_OPAQUE: f32 = __ALPHA_OPAQUE__;
const ALPHA_DISCARD: f32 = __ALPHA_DISCARD__;
const SHADOW_ALPHA: f32 = __SHADOW_ALPHA__;
const TOON_SOFTNESS: f32 = __TOON_SOFTNESS__;
const SHARED_TOON: vec3f = vec3f(__SHARED_TOON__);
const NORMAL_OFFSET: f32 = __NORMAL_OFFSET__;
const MAX_BIAS: f32 = __MAX_BIAS__;
const BACK_RAMP: f32 = __BACK_RAMP__;
const GROUND_TOLERANCE: f32 = __GROUND_TOLERANCE__;

@group(0) @binding(0) var<uniform> g: Globals;
@group(0) @binding(1) var<storage, read> materials: array<Material>;
@group(0) @binding(2) var shadow_map: texture_2d<f32>;
@group(0) @binding(3) var zbuf_tex: texture_2d<f32>;
@group(0) @binding(4) var peel_tex: texture_2d<f32>;
@group(1) @binding(0) var tex: texture_2d<f32>;
@group(1) @binding(1) var sphere_tex: texture_2d<f32>;
@group(1) @binding(2) var toon_tex: texture_2d<f32>;

struct VIn {
    @location(0) screen: vec3f,   // 画面の画素 (x, y) とカメラの空間の z (影の地図では地図の画素と q の z)
    @location(1) position: vec3f, // カメラの空間の位置
    @location(2) normal: vec3f,   // カメラの空間の法線
    @location(3) uv: vec2f,
    @location(4) material: u32,
    @location(5) kind: u32,
};

struct VOut {
    @builtin(position) clip: vec4f,
    @location(0) z: f32,
    @location(1) position: vec3f,
    @location(2) normal: vec3f,
    @location(3) uv: vec2f,
    @location(4) @interpolate(flat) material: u32,
    @location(5) @interpolate(flat) kind: u32,
};

@vertex
fn vs_camera(v: VIn) -> VOut {
    var o: VOut;
    let z = v.screen.z;
    let x = v.screen.x / g.size.x * 2.0 - 1.0;
    let y = 1.0 - v.screen.y / g.size.y * 2.0;
    // w = z で、属性は遠近の補正つきで補間される (mmd_render の 1/z の重心座標と同じ)。深さは fs で書く
    o.clip = vec4f(x * z, y * z, 0.5 * z, z);
    o.z = z;
    o.position = v.position;
    o.normal = v.normal;
    o.uv = v.uv;
    o.material = v.material;
    o.kind = v.kind;
    return o;
}

@vertex
fn vs_shadow(v: VIn) -> VOut {
    // 影の地図: 平行投影。screen は地図の画素と q の z
    var o: VOut;
    let x = v.screen.x / g.size.x * 2.0 - 1.0;
    let y = 1.0 - v.screen.y / g.size.y * 2.0;
    let depth = clamp((v.screen.z - g.shadow_lo.z) / max(g.shadow_lo.w, 1e-20), 0.0, 1.0);
    o.clip = vec4f(x, y, depth, 1.0);
    o.z = v.screen.z;
    o.position = v.position;
    o.normal = v.normal;
    o.uv = v.uv;
    o.material = v.material;
    o.kind = v.kind;
    return o;
}

fn wrap(i: i32, n: i32) -> i32 {
    return ((i % n) + n) % n;
}

// mmd_render._sample: 双線形・繰り返し、画素の中心は 0.5
fn sample(t: texture_2d<f32>, uv: vec2f) -> vec4f {
    let dims = vec2i(textureDimensions(t));
    let x = uv.x * f32(dims.x) - 0.5;
    let y = uv.y * f32(dims.y) - 0.5;
    let x0f = floor(x);
    let y0f = floor(y);
    let fx = x - x0f;
    let fy = y - y0f;
    let x0 = wrap(i32(x0f), dims.x);
    let y0 = wrap(i32(y0f), dims.y);
    let x1 = (x0 + 1) % dims.x;
    let y1 = (y0 + 1) % dims.y;
    let top = textureLoad(t, vec2i(x0, y0), 0) * (1.0 - fx) + textureLoad(t, vec2i(x1, y0), 0) * fx;
    let bottom = textureLoad(t, vec2i(x0, y1), 0) * (1.0 - fx) + textureLoad(t, vec2i(x1, y1), 0) * fx;
    return top * (1.0 - fy) + bottom * fy;
}

fn tint4(v: vec4f, mul: vec4f, add: vec4f) -> vec4f {
    if (all(mul == vec4f(1.0)) && all(add == vec4f(0.0))) {
        return v;
    }
    return clamp(v * mul + add, vec4f(0.0), vec4f(1.0));
}

fn tint3(v: vec3f, mul: vec3f, add: vec3f) -> vec3f {
    if (all(mul == vec3f(1.0)) && all(add == vec3f(0.0))) {
        return v;
    }
    return clamp(v * mul + add, vec3f(0.0), vec3f(1.0));
}

fn tint1(v: f32, mul: f32, add: f32) -> f32 {
    if (mul == 1.0 && add == 0.0) {
        return v;
    }
    return clamp(v * mul + add, 0.0, 1.0);
}

// mmd_render._fragment_alpha
fn fragment_alpha(m: Material, kind: u32, uv: vec2f) -> f32 {
    if ((kind & KIND_EDGE) != 0u) {
        return m.edge.w;
    }
    var a = m.diffuse.w;
    if ((m.info.x & BIT_MAYBE_CLEAR) != 0u && (m.info.x & BIT_TEXTURE) != 0u) {
        a = a * tint1(sample(tex, uv).w, m.tex_mul.w, m.tex_add.w);
    }
    return a;
}

// mmd_render._toon_shade
fn toon_shade(m: Material, v: f32) -> vec3f {
    var shade: vec3f;
    if ((m.info.x & BIT_TOON_SHARED) != 0u) {
        let t = clamp((0.5 - v) / TOON_SOFTNESS + 0.5, 0.0, 1.0);
        shade = vec3f(t) + (1.0 - t) * SHARED_TOON;
    } else {
        let h = i32(m.info.y);
        let row = clamp(i32(v * f32(h - 1)), 0, h - 1);
        shade = textureLoad(toon_tex, vec2i(0, row), 0).xyz;
    }
    return tint3(shade, m.toon_mul.xyz, m.toon_add.xyz);
}

// mmd_render._ShadowView._lookup
fn occlusion(position: vec3f, normal: vec3f, lit: f32) -> f32 {
    let texel = g.shadow_m0.w;
    let radius = g.shadow_m1.w;
    let taps = i32(g.shadow_m2.w);
    let nx = i32(textureDimensions(shadow_map).x);
    let ny = i32(textureDimensions(shadow_map).y);
    let m = mat3x3f(g.shadow_m0.xyz, g.shadow_m1.xyz, g.shadow_m2.xyz);
    let s = sqrt(clamp(1.0 - lit * lit, 0.0, 1.0));
    let q = position * m + g.shadow_o.xyz + (normal * m) * (texel * NORMAL_OFFSET * s);
    let bias = texel * min(1.0 + (radius + 1.0) * s / max(lit, 0.2), MAX_BIAS);
    let depth = q.z - bias;
    let ix = i32(floor((q.x - g.shadow_lo.x) / texel));
    let iy = i32(floor((q.y - g.shadow_lo.y) / texel));
    var shadowed = 0.0;
    for (var k = 0; k < taps; k = k + 1) {
        let x = ix + i32(g.taps[k].x);
        let y = iy + i32(g.taps[k].y);
        if (x >= 0 && x < nx && y >= 0 && y < ny) {
            if (textureLoad(shadow_map, vec2i(x, y), 0).x < depth) {
                shadowed = shadowed + 1.0;
            }
        }
    }
    let occ = shadowed / f32(taps);
    return max(occ, clamp(1.0 - lit / BACK_RAMP, 0.0, 1.0));
}

// mmd_render._shade: 色 (rgb) とアルファ
fn shade(v: VOut) -> vec4f {
    let m = materials[v.material];
    if ((v.kind & KIND_EDGE) != 0u) {
        return m.edge;
    }
    var normal = v.normal / max(length(v.normal), 1e-9);
    if ((v.kind & KIND_BACK) != 0u) {
        normal = -normal;
    }
    let to_eye = -v.position / max(length(v.position), 1e-9);
    let to_light = -g.light_cam.xyz;
    let lit = clamp(dot(normal, to_light), -1.0, 1.0);
    var occ = 0.0;
    if (g.light_cam.w > 0.5 && (m.info.x & BIT_RECEIVER) != 0u) {
        occ = occlusion(v.position, normal, lit);
    }
    let light = g.size.w;
    var base = clamp(m.diffuse.xyz * light + m.ambient.xyz, vec3f(0.0), vec3f(1.0));
    var a = m.diffuse.w;
    if ((m.info.x & BIT_TEXTURE) != 0u) {
        let texel = tint4(sample(tex, v.uv), m.tex_mul, m.tex_add);
        base = base * texel.xyz;
        a = a * texel.w;
    }
    if ((m.info.x & BIT_SPHERE) != 0u) {
        let suv = vec2f(normal.x * 0.5 + 0.5, -normal.y * 0.5 + 0.5);
        let s = tint3(sample(sphere_tex, suv).xyz, m.sph_mul.xyz, m.sph_add.xyz);
        if ((m.info.x & BIT_SPHERE_ADD) != 0u) {
            base = base + s;
        } else {
            base = base * s;
        }
    }
    if ((m.info.x & (BIT_TOON_SHARED | BIT_TOON_IMAGE)) != 0u) {
        var t = clamp(0.5 - lit * 0.5, 0.0, 1.0);
        t = t + (1.0 - t) * occ;
        base = base * toon_shade(m, t);
    } else {
        base = base * (1.0 - occ * (1.0 - SHARED_TOON));
    }
    if (m.specular.w > 0.5) {
        let half = (to_light + to_eye) / max(length(to_light + to_eye), 1e-9);
        let d = max(dot(normal, half), 0.0);
        var power = 0.0;
        if (d > 0.0) {
            power = pow(d, m.ambient.w);
        }
        power = power * (1.0 - occ);
        base = base + m.specular.xyz * light * power;
    }
    return vec4f(clamp(base, vec3f(0.0), vec3f(1.0)), clamp(a, 0.0, 1.0));
}

fn depth_of(z: f32) -> f32 {
    return clamp(z / g.size.z, 0.0, 1.0);
}

struct OpaqueOut {
    @location(0) colour: vec4f,
    @location(1) z: vec4f,
    @builtin(frag_depth) depth: f32,
};

@fragment
fn fs_opaque(v: VOut) -> OpaqueOut {
    let m = materials[v.material];
    if (fragment_alpha(m, v.kind, v.uv) < ALPHA_OPAQUE) {
        discard;
    }
    var o: OpaqueOut;
    o.colour = vec4f(shade(v).xyz, 1.0);
    o.z = vec4f(v.z, 0.0, 0.0, 0.0);
    o.depth = depth_of(v.z);
    return o;
}

@fragment
fn fs_shadow_map(v: VOut) -> @location(0) vec4f {
    let m = materials[v.material];
    if (fragment_alpha(m, 0u, v.uv) < SHADOW_ALPHA) {
        discard;
    }
    return vec4f(v.z, 0.0, 0.0, 0.0);
}

@fragment
fn fs_ground(v: VOut) -> @location(0) vec4f {
    let p = vec2i(v.clip.xy);
    if (v.z > textureLoad(zbuf_tex, p, 0).x + GROUND_TOLERANCE) {
        discard;
    }
    let m = materials[v.material];
    if (fragment_alpha(m, 0u, v.uv) < SHADOW_ALPHA) {
        discard;
    }
    return vec4f(1.0, 0.0, 0.0, 0.0);
}

struct PeelOut {
    @location(0) colour: vec4f,
    @location(1) z: vec4f,
    @builtin(frag_depth) depth: f32,
};

@fragment
fn fs_peel(v: VOut) -> PeelOut {
    let p = vec2i(v.clip.xy);
    if (v.z >= textureLoad(zbuf_tex, p, 0).x || v.z <= textureLoad(peel_tex, p, 0).x) {
        discard;
    }
    let m = materials[v.material];
    let alpha = fragment_alpha(m, v.kind, v.uv);
    if (alpha <= ALPHA_DISCARD || alpha >= ALPHA_OPAQUE) {
        discard;
    }
    var o: PeelOut;
    o.colour = shade(v);
    o.z = vec4f(v.z, 0.0, 0.0, 0.0);
    o.depth = depth_of(v.z);
    return o;
}

// 剥がした 1 層を、手前から重ねる: C += T a c、T *= 1 - a (blend で)
@vertex
fn vs_full(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
    let x = f32((i << 1u) & 2u) * 2.0 - 1.0;
    let y = f32(i & 2u) * 2.0 - 1.0;
    return vec4f(x, y, 0.0, 1.0);
}

@fragment
fn fs_accumulate(@builtin(position) pos: vec4f) -> @location(0) vec4f {
    let layer = textureLoad(peel_tex, vec2i(pos.xy), 0);
    return vec4f(layer.xyz * layer.w, layer.w);
}
"""


def _shader_code() -> str:
    values = {
        "__ALPHA_OPAQUE__": mr.ALPHA_OPAQUE, "__ALPHA_DISCARD__": mr.ALPHA_DISCARD, "__SHADOW_ALPHA__": mr.SHADOW_ALPHA,
        "__TOON_SOFTNESS__": mr.TOON_SOFTNESS, "__NORMAL_OFFSET__": mr.SHADOW_NORMAL_OFFSET,
        "__MAX_BIAS__": mr.SHADOW_MAX_BIAS, "__BACK_RAMP__": mr.SHADOW_BACK_RAMP,
        "__GROUND_TOLERANCE__": mr.GROUND_SHADOW_TOLERANCE,
    }
    code = _SHADER.replace("__SHARED_TOON__", ", ".join(f"{float(v):.8f}" for v in mr.SHARED_TOON_SHADOW))
    for key, value in values.items():
        code = code.replace(key, f"{float(value):.8f}")
    return code


# 最後の合成: 背景・不透明の色・地面の影・半透明の合計を s×s の点ごとに混ぜ、平均してアルファを戻し、
# 0〜255 に丸めて 1 画素 4 バイト (r | g<<8 | b<<16 | a<<24) で書く。1 段目の render が numpy でしていたのと同じ式。
_MIX_SHADER = """
struct Mix {
    size: vec4u,          // 出力の幅, 高さ, s, 印 (1 = 地面の影, 2 = 半透明, 4 = 背景の画像)
    background: vec4f,    // アルファを掛けた背景の色と、そのアルファ
    extra: vec4f,         // x = 地面の影の濃さ
};

@group(0) @binding(0) var<uniform> mix: Mix;
@group(0) @binding(1) var colour_tex: texture_2d<f32>;
@group(0) @binding(2) var ground_tex: texture_2d<f32>;
@group(0) @binding(3) var accum_tex: texture_2d<f32>;
@group(0) @binding(4) var background_tex: texture_2d<f32>;
@group(0) @binding(5) var<storage, read_write> out_pixels: array<u32>;

fn byte(x: f32) -> u32 {
    return u32(round(clamp(x * 255.0, 0.0, 255.0)));
}

@compute @workgroup_size(8, 8)
fn cs_mix(@builtin(global_invocation_id) gid: vec3u) {
    let width = mix.size.x;
    let height = mix.size.y;
    if (gid.x >= width || gid.y >= height) {
        return;
    }
    let s = mix.size.z;
    let flags = mix.size.w;
    let opacity = mix.extra.x;
    var total = vec4f(0.0);
    for (var dy = 0u; dy < s; dy++) {
        for (var dx = 0u; dx < s; dx++) {
            let p = vec2i(vec2u(gid.x * s + dx, gid.y * s + dy));
            var c = mix.background;
            if ((flags & 4u) != 0u) {
                c = textureLoad(background_tex, p, 0);
            }
            let o = textureLoad(colour_tex, p, 0);
            if (o.w > 0.5) {
                c = vec4f(o.xyz, 1.0);
            }
            if ((flags & 1u) != 0u && textureLoad(ground_tex, p, 0).x > 0.0) {
                c = vec4f(c.xyz * (1.0 - opacity), c.w + opacity * (1.0 - c.w));
            }
            if ((flags & 2u) != 0u) {
                let acc = textureLoad(accum_tex, p, 0);
                let t = acc.w;
                c = vec4f(c.xyz * t + acc.xyz, c.w * t + (1.0 - t));
            }
            total += c;
        }
    }
    let mean = total / f32(s * s);
    var rgb = vec3f(0.0);
    if (mean.w > 1e-6) {
        rgb = mean.xyz / max(mean.w, 1e-6);
    }
    out_pixels[gid.y * width + gid.x] = byte(rgb.x) | (byte(rgb.y) << 8u) | (byte(rgb.z) << 16u) | (byte(mean.w) << 24u);
}
"""


# --- 頂点の並び ---

_VERTEX = np.dtype([("screen", np.float32, 3), ("position", np.float32, 3), ("normal", np.float32, 3),
                    ("uv", np.float32, 2), ("material", np.uint32), ("kind", np.uint32)])

_BITS = dict(texture=1, sphere=2, sphere_add=4, toon_shared=8, toon_image=16, maybe_clear=32, receiver=64)


def _vertices(screen_z, position, normal, uv, material, kind) -> np.ndarray:
    """三角形ごとの 3 つの角 (N, 3, …) を、頂点の並び (3N,) にする。"""
    count = len(screen_z)
    out = np.zeros(count * 3, _VERTEX)
    out["screen"] = screen_z.reshape(-1, 3)
    if position is not None:
        out["position"] = position.reshape(-1, 3)
        out["normal"] = normal.reshape(-1, 3)
    out["uv"] = uv.reshape(-1, 2)
    out["material"] = np.repeat(material.astype(np.uint32), 3)
    out["kind"] = np.repeat(kind.astype(np.uint32), 3)
    return out


class _SceneGpu:
    """Scene 1 つの GPU の物: 材質ごとのテクスチャの bind group (1 回だけ作る)。"""

    def __init__(self, renderer: "GpuRenderer", scene: mr.Scene):
        self.scene = scene
        r = renderer
        cache = {}

        def upload(image, exact=False):
            if image is None:
                return r.blank
            key = (id(image), exact)
            if key not in cache:
                cache[key] = r.texture_from(image, exact)
            return cache[key]

        self.groups = []
        for m in range(len(scene.diffuse)):
            toon = scene.toon[m]
            toon_texture = r.blank_float
            if toon is not None and not isinstance(toon, str):
                column = np.concatenate([np.asarray(toon, np.float32),
                                         np.ones((len(toon), 1), np.float32)], axis=1)[:, None, :]
                toon_texture = upload(column, exact=True)
            views = [upload(scene.material_texture[m]), upload(scene.material_sphere[m]), toon_texture]
            self.groups.append(r.device.create_bind_group(
                layout=r.layout1, entries=[{"binding": k, "resource": view} for k, view in enumerate(views)]))
        self.material_buffer = None

    def materials(self) -> np.ndarray:
        """材質の値 (今のコマの材質モーフのあと) を Material の並び (M, 44) の float32 にする。"""
        s = self.scene
        count = len(s.diffuse)
        out = np.zeros((count, 44), np.float32)
        out[:, 0:4] = s.diffuse
        out[:, 4:7] = s.ambient
        out[:, 7] = s.shininess
        out[:, 8:11] = s.specular
        out[:, 11] = ((s.shininess > 0) & s.specular.any(axis=1)).astype(np.float32)
        out[:, 12:16] = s.edge_colour
        for k, name in enumerate(("texture_mul", "texture_add", "sphere_mul", "sphere_add", "toon_mul", "toon_add")):
            out[:, 16 + 4 * k:20 + 4 * k] = getattr(s, name)
        info = np.zeros((count, 4), np.uint32)
        for m in range(count):
            bits = 0
            if s.material_texture[m] is not None:
                bits |= _BITS["texture"]
            if s.material_sphere[m] is not None:
                bits |= _BITS["sphere"]
                if s.sphere_mode[m] == mr.SPHERE_ADD:
                    bits |= _BITS["sphere_add"]
            toon = s.toon[m]
            if isinstance(toon, str):
                bits |= _BITS["toon_shared"]
            elif toon is not None:
                bits |= _BITS["toon_image"]
                info[m, 1] = len(toon)
            if s.may_be_transparent[m]:
                bits |= _BITS["maybe_clear"]
            if s.flags[m] & mr.FLAG_SHADOW_RECEIVER:
                bits |= _BITS["receiver"]
            info[m, 0] = bits
        out[:, 40:44] = info.view(np.float32)
        return out


class GpuRenderer:
    """mmd_render.render と同じ絵を GPU で描く。scenes は描くモデル (と舞台) の並び、settings は描き方 (大きさ・背景・
    輪郭線・影)。テクスチャは作るときに 1 回だけ送り、render はコマごとに頂点と材質の値だけ送る。"""

    def __init__(self, scenes: list[mr.Scene], settings: mr.RenderSettings):
        import wgpu

        reason = unavailable_reason()
        if reason is not None:
            raise RuntimeError(reason)
        self.wgpu = wgpu
        self.adapter, self.device, features = _device()
        self.settings = settings
        mr._shadow_quality(settings.shadow_quality)
        self.s = max(1, int(settings.supersample))
        self.width, self.height = settings.width * self.s, settings.height * self.s
        self.accum_format = (wgpu.TextureFormat.rgba32float if "float32-blendable" in features
                             else wgpu.TextureFormat.rgba16float)
        self._build_pipelines()
        self.blank = self.texture_from(np.ones((1, 1, 4), np.float32))
        self.blank_float = self.texture_from(np.ones((1, 1, 4), np.float32), exact=True)
        self._pool = {}
        self.dummy_r32 = self._target((1, 1), wgpu.TextureFormat.r32float).create_view()
        self.scenes = [_SceneGpu(self, scene) for scene in scenes]
        self._background = None
        self._out = None

    def fits(self) -> bool:
        """縦横 N 倍の大きさが GPU のテクスチャの大きさの上限に入り、合成の出力 (最終の大きさ × 4 バイト) が
        storage buffer の上限に入るか。"""
        limits = self.adapter.limits
        return (max(self.width, self.height) <= limits["max-texture-dimension-2d"]
                and self.settings.width * self.settings.height * 4 <= limits["max-storage-buffer-binding-size"])

    # --- 準備 ---

    def _build_pipelines(self) -> None:
        wgpu = self.wgpu
        d = self.device
        module = d.create_shader_module(code=_shader_code())
        unfilterable = {"sample_type": wgpu.TextureSampleType.unfilterable_float}
        stage = wgpu.ShaderStage.VERTEX | wgpu.ShaderStage.FRAGMENT
        self.layout0 = d.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": stage, "buffer": {"type": wgpu.BufferBindingType.uniform}},
            {"binding": 1, "visibility": stage, "buffer": {"type": wgpu.BufferBindingType.read_only_storage}},
            {"binding": 2, "visibility": wgpu.ShaderStage.FRAGMENT, "texture": unfilterable},
            {"binding": 3, "visibility": wgpu.ShaderStage.FRAGMENT, "texture": unfilterable},
            {"binding": 4, "visibility": wgpu.ShaderStage.FRAGMENT, "texture": unfilterable},
        ])
        self.layout1 = d.create_bind_group_layout(entries=[
            {"binding": k, "visibility": wgpu.ShaderStage.FRAGMENT, "texture": unfilterable} for k in range(3)])
        layout = d.create_pipeline_layout(bind_group_layouts=[self.layout0, self.layout1])
        attributes = [
            {"format": wgpu.VertexFormat.float32x3, "offset": 0, "shader_location": 0},
            {"format": wgpu.VertexFormat.float32x3, "offset": 12, "shader_location": 1},
            {"format": wgpu.VertexFormat.float32x3, "offset": 24, "shader_location": 2},
            {"format": wgpu.VertexFormat.float32x2, "offset": 36, "shader_location": 3},
            {"format": wgpu.VertexFormat.uint32, "offset": 44, "shader_location": 4},
            {"format": wgpu.VertexFormat.uint32, "offset": 48, "shader_location": 5},
        ]
        buffers = [{"array_stride": _VERTEX.itemsize, "step_mode": wgpu.VertexStepMode.vertex,
                    "attributes": attributes}]
        primitive = {"topology": wgpu.PrimitiveTopology.triangle_list, "cull_mode": wgpu.CullMode.none}
        depth_less = {"format": wgpu.TextureFormat.depth32float, "depth_write_enabled": True,
                      "depth_compare": wgpu.CompareFunction.less}

        def target(fmt, blend=None):
            out = {"format": fmt, "write_mask": wgpu.ColorWrite.ALL}
            if blend is not None:
                out["blend"] = blend
            return out

        def pipeline(vs, fs, targets, depth):
            return d.create_render_pipeline(
                layout=layout, vertex={"module": module, "entry_point": vs, "buffers": buffers},
                primitive=primitive, depth_stencil=depth,
                fragment={"module": module, "entry_point": fs, "targets": targets})

        f = wgpu.TextureFormat
        self.p_opaque = pipeline("vs_camera", "fs_opaque", [target(f.rgba32float), target(f.r32float)], depth_less)
        self.p_shadow = pipeline("vs_shadow", "fs_shadow_map", [target(f.r32float)], depth_less)
        self.p_ground = pipeline("vs_camera", "fs_ground", [target(f.r8unorm)], None)
        self.p_peel = pipeline("vs_camera", "fs_peel", [target(f.rgba32float), target(f.r32float)], depth_less)
        accumulate = {"color": {"src_factor": wgpu.BlendFactor.dst_alpha, "dst_factor": wgpu.BlendFactor.one,
                                "operation": wgpu.BlendOperation.add},
                      "alpha": {"src_factor": wgpu.BlendFactor.zero,
                                "dst_factor": wgpu.BlendFactor.one_minus_src_alpha,
                                "operation": wgpu.BlendOperation.add}}
        self.p_accumulate = d.create_render_pipeline(
            layout=layout, vertex={"module": module, "entry_point": "vs_full", "buffers": []},
            primitive={"topology": wgpu.PrimitiveTopology.triangle_list},
            fragment={"module": module, "entry_point": "fs_accumulate",
                      "targets": [target(self.accum_format, accumulate)]})
        compute = wgpu.ShaderStage.COMPUTE
        self.layout_mix = d.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": compute, "buffer": {"type": wgpu.BufferBindingType.uniform}},
            *[{"binding": k, "visibility": compute, "texture": unfilterable} for k in range(1, 5)],
            {"binding": 5, "visibility": compute, "buffer": {"type": wgpu.BufferBindingType.storage}},
        ])
        self.p_mix = d.create_compute_pipeline(
            layout=d.create_pipeline_layout(bind_group_layouts=[self.layout_mix]),
            compute={"module": d.create_shader_module(code=_MIX_SHADER), "entry_point": "cs_mix"})

    def texture_from(self, image: np.ndarray, exact: bool = False):
        """(H, W, 4) の 0〜1 の画像を、GPU のテクスチャの view にする。exact なら float32 のまま (トゥーンの列)、
        そうでなければ rgba8unorm (テクスチャは 8 ビットの画像から読んだ値なので、同じ値になる)。"""
        wgpu = self.wgpu
        image = np.asarray(image, np.float32)
        h, w = image.shape[:2]
        if exact:
            fmt, data, bpp = wgpu.TextureFormat.rgba32float, np.ascontiguousarray(image), 16
        else:
            fmt, data, bpp = (wgpu.TextureFormat.rgba8unorm,
                              np.ascontiguousarray(np.clip(np.round(image * 255), 0, 255).astype(np.uint8)), 4)
        texture = self.device.create_texture(size=(w, h, 1), format=fmt,
                                             usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)
        self.device.queue.write_texture({"texture": texture}, data, {"bytes_per_row": w * bpp, "rows_per_image": h},
                                        (w, h, 1))
        return texture.create_view()

    def _target(self, size, fmt, extra=0, key=None):
        """描き先のテクスチャ。key があれば、同じ key・大きさ・形式の間は前のコマのものを使い回す (コマは順に
        submit するので、次のコマが書くのは前のコマの読み書きが済んだ後)。"""
        wgpu = self.wgpu
        usage = wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.TEXTURE_BINDING | extra
        shape = (size[0], size[1], fmt, usage)
        if key is not None and key in self._pool and self._pool[key][0] == shape:
            return self._pool[key][1]
        texture = self.device.create_texture(size=(size[0], size[1], 1), format=fmt, usage=usage)
        if key is not None:
            self._pool[key] = (shape, texture)
        return texture

    def _buffer(self, data: np.ndarray, usage):
        data = np.ascontiguousarray(data)
        size = max(16, (data.nbytes + 3) // 4 * 4)
        buffer = self.device.create_buffer(size=size, usage=usage | self.wgpu.BufferUsage.COPY_DST)
        if data.nbytes:
            self.device.queue.write_buffer(buffer, 0, data)
        return buffer

    # --- 1 コマ ---

    def render(self, posed: list[tuple[np.ndarray, np.ndarray]], camera: mr.Camera) -> np.ndarray:
        """posed (scenes と同じ順の (頂点 (V, 3), 法線 (V, 3))) を camera から描いた RGBA (H, W, 4) の uint8
        (mmd_render.render と同じ形)。材質モーフ・UV モーフは、呼ぶ前の Scene.posed が作り直した値を使う。"""
        return self._render(posed, camera)[0]

    def _render(self, posed, camera, read_layers: bool = False) -> tuple[np.ndarray, dict | None]:
        """render の中身。read_layers なら、合成の前の値 (colour・ground・accum・background、どれも縦横 s 倍の
        画素の並び) も読んで返す (テストで、1 段目の numpy の合成と比べるため)。"""
        wgpu = self.wgpu
        settings = self.settings
        width, height = self.width, self.height
        focal = (height / 2) / math.tan(math.radians(camera.fov) / 2)
        edge_pixels = mr.EDGE_PIXELS_AT_720 * height / 720
        basis = camera.basis()
        light = np.asarray(settings.light_direction, np.float64)
        light_cam = (light / np.linalg.norm(light)) @ basis.T
        meshes = [(g.scene, v, n) for g, (v, n) in zip(self.scenes, posed)]
        built = [mr._build_mesh(scene, v, n, camera, width, height, focal, settings.edges, edge_pixels)
                 for scene, v, n in meshes]
        draws = [self._camera_draw(index, mesh) for index, mesh in enumerate(built)]
        far = max([float(d["far"]) for d in draws if d is not None] + [1.0]) * 1.001 + 1.0
        shadow = _shadow_draws(meshes, mr.shadow_frame(meshes, camera, settings, height)) if settings.self_shadow else None
        globals_ = self._globals(width, height, far, light_cam, shadow, basis, camera)
        uniform = self._buffer(globals_, wgpu.BufferUsage.UNIFORM)
        material_buffers = [self._buffer(g.materials(), wgpu.BufferUsage.STORAGE) for g in self.scenes]
        encoder = self.device.create_command_encoder()

        # 影の地図
        shadow_view = self.dummy_r32
        if shadow is not None:
            shadow_view = self._draw_shadow_map(encoder, meshes, shadow, material_buffers)
            # 影の地図を描いた後の globals (描く大きさを画面に戻す) は同じ uniform のまま (vs_shadow は shadow 用の uniform)

        def group0(k, zbuf=None, peel=None, uniform_buffer=uniform):
            return self.device.create_bind_group(layout=self.layout0, entries=[
                {"binding": 0, "resource": {"buffer": uniform_buffer}},
                {"binding": 1, "resource": {"buffer": material_buffers[k]}},
                {"binding": 2, "resource": shadow_view},
                {"binding": 3, "resource": zbuf or self.dummy_r32},
                {"binding": 4, "resource": peel or self.dummy_r32}])

        size = (width, height)
        colour = self._target(size, wgpu.TextureFormat.rgba32float, wgpu.TextureUsage.COPY_SRC, key="colour")
        zbuf = self._target(size, wgpu.TextureFormat.r32float, key="zbuf")
        depth = self._target(size, wgpu.TextureFormat.depth32float, key="depth")
        zbuf_view = zbuf.create_view()
        vertex_buffers = [None if d is None else self._buffer(d["vertices"], wgpu.BufferUsage.VERTEX) for d in draws]

        # 1. 不透明
        p = encoder.begin_render_pass(
            color_attachments=[
                {"view": colour.create_view(), "clear_value": (0, 0, 0, 0), "load_op": wgpu.LoadOp.clear,
                 "store_op": wgpu.StoreOp.store},
                {"view": zbuf_view, "clear_value": (_FAR_INF, 0, 0, 0), "load_op": wgpu.LoadOp.clear,
                 "store_op": wgpu.StoreOp.store}],
            depth_stencil_attachment={"view": depth.create_view(), "depth_clear_value": 1.0,
                                      "depth_load_op": wgpu.LoadOp.clear, "depth_store_op": wgpu.StoreOp.store})
        p.set_pipeline(self.p_opaque)
        for k, d in enumerate(draws):
            if d is None:
                continue
            p.set_bind_group(0, group0(k))
            p.set_vertex_buffer(0, vertex_buffers[k])
            for material, first, count in d["ranges"]:
                p.set_bind_group(1, self.scenes[k].groups[material])
                p.draw(count, 1, first, 0)
        p.end()

        # 2. 地面の影 (覆う画素の印)
        ground = None
        ground_draw = self._ground_draw(meshes, camera, width, height, focal) if settings.ground_shadow else None
        if ground_draw is not None:
            ground = self._target(size, wgpu.TextureFormat.r8unorm, wgpu.TextureUsage.COPY_SRC, key="ground")
            buffer = self._buffer(ground_draw["vertices"], wgpu.BufferUsage.VERTEX)
            p = encoder.begin_render_pass(color_attachments=[
                {"view": ground.create_view(), "clear_value": (0, 0, 0, 0), "load_op": wgpu.LoadOp.clear,
                 "store_op": wgpu.StoreOp.store}])
            p.set_pipeline(self.p_ground)
            p.set_bind_group(0, group0(0, zbuf=zbuf_view))
            p.set_vertex_buffer(0, buffer)
            for material, first, count in ground_draw["ranges"]:
                p.set_bind_group(1, self.scenes[0].groups[material])
                p.draw(count, 1, first, 0)
            p.end()

        # 3. 半透明 (深さの剥がし)
        accum = None
        clear_draws = [None if d is None or not d["clear_ranges"] else d for d in draws]
        if any(d is not None for d in clear_draws):
            accum = self._peel(encoder, clear_draws, vertex_buffers, group0, zbuf_view, size)

        # 4. 最後の合成 (背景・地面の影・半透明・縮小・アルファを戻す・丸め) を計算シェーダーで
        out_w, out_h = settings.width, settings.height
        storage, readback = self._output_buffers(out_w * out_h * 4)
        flags = (1 if ground is not None else 0) | (2 if accum is not None else 0)
        background = self.blank_float
        params = np.zeros(8, np.float32)   # background (4), extra (4)。前に size (vec4u) を付けて送る
        if settings.background_image is not None:
            flags |= 4
            background = self._background_texture(width, height)[1]
        else:
            bg = np.asarray(settings.background, np.float32) / 255.0
            params[0:3] = bg[:3] * bg[3]
            params[3] = bg[3]
        params[4] = mr.GROUND_SHADOW_OPACITY
        uniform_bytes = np.concatenate([np.array([out_w, out_h, self.s, flags], np.uint32).view(np.uint8),
                                        params.view(np.uint8)])
        group = self.device.create_bind_group(layout=self.layout_mix, entries=[
            {"binding": 0, "resource": {"buffer": self._buffer(uniform_bytes, wgpu.BufferUsage.UNIFORM)}},
            {"binding": 1, "resource": colour.create_view()},
            {"binding": 2, "resource": ground.create_view() if ground is not None else self.blank_float},
            {"binding": 3, "resource": accum.create_view() if accum is not None else self.blank_float},
            {"binding": 4, "resource": background},
            {"binding": 5, "resource": {"buffer": storage}}])
        p = encoder.begin_compute_pass()
        p.set_pipeline(self.p_mix)
        p.set_bind_group(0, group)
        p.dispatch_workgroups((out_w + 7) // 8, (out_h + 7) // 8, 1)
        p.end()
        encoder.copy_buffer_to_buffer(storage, 0, readback, 0, out_w * out_h * 4)
        self.device.queue.submit([encoder.finish()])
        readback.map_sync(wgpu.MapMode.READ)
        image = np.frombuffer(readback.read_mapped(), np.uint8).reshape(out_h, out_w, 4).copy()
        readback.unmap()
        if not read_layers:
            return image, None
        layers = {"colour": self._read(colour, 4, np.float32),
                  "ground": None if ground is None else self._read(ground, 1, np.uint8)[:, 0] > 0,
                  "accum": None if accum is None else self._read(
                      accum, 4, np.float32 if self.accum_format == wgpu.TextureFormat.rgba32float
                      else np.float16).astype(np.float32)}
        if settings.background_image is not None:
            layers["background"] = self._background_texture(width, height)[0].copy()
        else:
            layers["background"] = np.tile(params[0:4], (width * height, 1))
        return image, layers

    def _output_buffers(self, nbytes: int):
        """合成の出力 (storage) と読み戻し (map) の buffer。大きさが同じ間は使い回す。"""
        if self._out is None or self._out[0] != nbytes:
            usage = self.wgpu.BufferUsage
            self._out = (nbytes,
                         self.device.create_buffer(size=nbytes, usage=usage.STORAGE | usage.COPY_SRC),
                         self.device.create_buffer(size=nbytes, usage=usage.MAP_READ | usage.COPY_DST))
        return self._out[1], self._out[2]

    def _background_texture(self, width, height):
        """背景の画像を縦横 s 倍に縮めた値 (W*H, 4) と、その rgba32float のテクスチャ。大きさが同じ間は使い回す。"""
        if self._background is None or self._background[0].shape[0] != width * height:
            image = np.asarray(Image.fromarray(
                (np.clip(self.settings.background_image, 0, 1) * 255).astype(np.uint8)).resize(
                (width, height), Image.Resampling.BILINEAR), np.float32) / 255.0
            pixels = np.ones((width * height, 4), np.float32)
            pixels[:, :3] = image.reshape(-1, 3)
            self._background = (pixels, self.texture_from(pixels.reshape(height, width, 4), exact=True))
        return self._background

    def _camera_draw(self, index, mesh) -> dict | None:
        """_build_mesh の結果を、材質の順に並べた頂点と、材質ごとの (材質, 最初の頂点, 頂点の数)。"""
        if not len(mesh.tri):
            return None
        scene = mesh.scene
        faces = scene.model.faces[mesh.tri]
        material = scene.face_material[mesh.tri]
        order = np.argsort(material, kind="stable")
        faces, material = faces[order], material[order]
        edge, back = mesh.edge[order], mesh.back[order]
        screen_z = np.concatenate([mesh.screen[order], mesh.depth[order][..., None]], axis=2)
        kind = edge.astype(np.uint32) * 1 + back.astype(np.uint32) * 2
        vertices = _vertices(screen_z, mesh.cam_vertices[faces], mesh.cam_normals[faces], scene.uvs[faces],
                             material, kind)
        ranges = _ranges(material)
        # 半透明になりうる三角形: 透けるかもしれない材質の本体と、輪郭線の色が半透明の殻
        edge_alpha = scene.edge_colour[material, 3]
        maybe = np.where(edge, (edge_alpha > mr.ALPHA_DISCARD) & (edge_alpha < mr.ALPHA_OPAQUE),
                         scene.may_be_transparent[material] | (scene.diffuse[material, 3] < mr.ALPHA_OPAQUE))
        clear_ranges = _ranges(material, maybe)
        return {"vertices": vertices, "ranges": ranges, "clear_ranges": clear_ranges,
                "far": float(mesh.depth.max())}

    def _ground_draw(self, meshes, camera, width, height, focal) -> dict | None:
        """_apply_ground_shadow と同じ、y = 0 へ押しつぶした三角形 (1 つ目のモデルの地面影の印の面)。"""
        scene, vertices, _normals = meshes[0]
        light = mr._unit(self.settings.light_direction)
        if light[1] > -mr.GROUND_MIN_LIGHT_Y:
            return None
        material = scene.face_material
        ok = ((scene.flags[material] & mr.FLAG_GROUND_SHADOW) != 0) & (scene.diffuse[material, 3] > mr.ALPHA_DISCARD)
        faces = np.nonzero(ok)[0]
        if not len(faces):
            return None
        drop = np.maximum(vertices[:, 1], 0.0)
        flat = vertices + light * (-drop / light[1])[:, None]
        flat[:, 1] = 0.0
        cam = (flat - np.asarray(camera.eye, np.float64)) @ camera.basis().T
        corners = cam[scene.model.faces[faces]]
        screen = mr._project(corners, width, height, focal)
        area = ((screen[:, 1, 0] - screen[:, 0, 0]) * (screen[:, 2, 1] - screen[:, 0, 1])
                - (screen[:, 2, 0] - screen[:, 0, 0]) * (screen[:, 1, 1] - screen[:, 0, 1]))
        xs, ys = screen[..., 0], screen[..., 1]
        keep = ((corners[:, :, 2] > mr.NEAR).all(axis=1) & (np.abs(area) > 1e-12)
                & (xs.max(axis=1) >= 0) & (xs.min(axis=1) < width) & (ys.max(axis=1) >= 0) & (ys.min(axis=1) < height))
        if not keep.any():
            return None
        faces = faces[keep]
        mat = material[faces]
        order = np.argsort(mat, kind="stable")
        faces, mat = faces[order], mat[order]
        screen_z = np.concatenate([screen[keep][order], corners[keep][order][:, :, 2:3]], axis=2)
        uv = scene.uvs[scene.model.faces[faces]]
        return {"vertices": _vertices(screen_z, None, None, uv, mat, np.zeros(len(faces))), "ranges": _ranges(mat)}

    def _globals(self, width, height, far, light_cam, shadow, camera_basis, camera) -> np.ndarray:
        out = np.zeros(4 * 7 + 4 * MAX_PCF_TAPS, np.float32)
        out[0:4] = (width, height, far, self.settings.light_colour)
        out[4:7] = light_cam
        if shadow is not None:
            out[7] = 1.0
            sm = shadow
            # q = (pos_cam @ B + eye) @ S.T = pos_cam @ (B @ S.T) + eye @ S.T。WGSL の position * m は行ベクトル × 行列
            m = camera_basis @ sm.basis.T
            ny, nx = sm.depth_shape
            for k in range(3):
                out[8 + 4 * k:11 + 4 * k] = m[:, k]
            out[11] = sm.texel
            out[15] = sm.radius
            steps = np.rint(np.linspace(-sm.radius, sm.radius, sm.grid)).astype(np.int64)
            taps = [(dx, dy) for dy in steps for dx in steps]
            out[19] = len(taps)
            out[20:23] = np.asarray(camera.eye, np.float64) @ sm.basis.T
            out[23] = nx
            out[24:26] = sm.lo
            out[26] = sm.zmin
            out[27] = sm.zspan
            for k, (dx, dy) in enumerate(taps):
                out[28 + 4 * k:30 + 4 * k] = (dx, dy)
        return out

    def _draw_shadow_map(self, encoder, meshes, shadow, material_buffers):
        """影の地図を GPU で描く (build_shadow_map と同じ範囲・向き・画素)。r32float の view を返す。"""
        wgpu = self.wgpu
        ny, nx = shadow.depth_shape
        target = self._target((nx, ny), wgpu.TextureFormat.r32float, key="shadow")
        depth = self._target((nx, ny), wgpu.TextureFormat.depth32float, key="shadow_depth")
        params = np.zeros(4 * 7 + 4 * MAX_PCF_TAPS, np.float32)
        params[0:2] = (nx, ny)
        params[26] = shadow.zmin
        params[27] = shadow.zspan
        uniform = self._buffer(params, wgpu.BufferUsage.UNIFORM)
        p = encoder.begin_render_pass(
            color_attachments=[{"view": target.create_view(), "clear_value": (_FAR_INF, 0, 0, 0),
                                "load_op": wgpu.LoadOp.clear, "store_op": wgpu.StoreOp.store}],
            depth_stencil_attachment={"view": depth.create_view(), "depth_clear_value": 1.0,
                                      "depth_load_op": wgpu.LoadOp.clear, "depth_store_op": wgpu.StoreOp.store})
        p.set_pipeline(self.p_shadow)
        keep = []
        for index, draw in shadow.casters:
            buffer = self._buffer(draw["vertices"], wgpu.BufferUsage.VERTEX)
            keep.append(buffer)
            group = self.device.create_bind_group(layout=self.layout0, entries=[
                {"binding": 0, "resource": {"buffer": uniform}},
                {"binding": 1, "resource": {"buffer": material_buffers[index]}},
                {"binding": 2, "resource": self.dummy_r32},
                {"binding": 3, "resource": self.dummy_r32},
                {"binding": 4, "resource": self.dummy_r32}])
            p.set_bind_group(0, group)
            p.set_vertex_buffer(0, buffer)
            for material, first, count in draw["ranges"]:
                p.set_bind_group(1, self.scenes[index].groups[material])
                p.draw(count, 1, first, 0)
        p.end()
        return target.create_view()

    def _peel(self, encoder, draws, vertex_buffers, group0, zbuf_view, size):
        wgpu = self.wgpu
        accum = self._target(size, self.accum_format, wgpu.TextureUsage.COPY_SRC, key="accum")
        accum_view = accum.create_view()
        p = encoder.begin_render_pass(color_attachments=[
            {"view": accum_view, "clear_value": (0, 0, 0, 1), "load_op": wgpu.LoadOp.clear,
             "store_op": wgpu.StoreOp.store}])
        p.end()
        previous = self._target(size, wgpu.TextureFormat.r32float, key="peel_start")
        p = encoder.begin_render_pass(color_attachments=[
            {"view": previous.create_view(), "clear_value": (-_FAR_INF, 0, 0, 0), "load_op": wgpu.LoadOp.clear,
             "store_op": wgpu.StoreOp.store}])
        p.end()
        # 層の色と深さのテクスチャは層ごとに描き直すので 1 枚ずつ (深さは不透明のパスのものを使い回す)。
        # 層の z は次の層が「前の z」として読むので 2 枚を交互に使う。
        for index in range(MAX_PEEL_LAYERS):
            layer = self._target(size, wgpu.TextureFormat.rgba32float, key="layer")
            layer_z = self._target(size, wgpu.TextureFormat.r32float, key=f"layer_z{index % 2}")
            depth = self._target(size, wgpu.TextureFormat.depth32float, key="depth")
            p = encoder.begin_render_pass(
                color_attachments=[
                    {"view": layer.create_view(), "clear_value": (0, 0, 0, 0), "load_op": wgpu.LoadOp.clear,
                     "store_op": wgpu.StoreOp.store},
                    {"view": layer_z.create_view(), "clear_value": (_FAR_INF, 0, 0, 0), "load_op": wgpu.LoadOp.clear,
                     "store_op": wgpu.StoreOp.store}],
                depth_stencil_attachment={"view": depth.create_view(), "depth_clear_value": 1.0,
                                          "depth_load_op": wgpu.LoadOp.clear, "depth_store_op": wgpu.StoreOp.store})
            p.set_pipeline(self.p_peel)
            previous_view = previous.create_view()
            for k, d in enumerate(draws):
                if d is None:
                    continue
                p.set_bind_group(0, group0(k, zbuf=zbuf_view, peel=previous_view))
                p.set_vertex_buffer(0, vertex_buffers[k])
                for material, first, count in d["clear_ranges"]:
                    p.set_bind_group(1, self.scenes[k].groups[material])
                    p.draw(count, 1, first, 0)
            p.end()
            p = encoder.begin_render_pass(color_attachments=[
                {"view": accum_view, "load_op": wgpu.LoadOp.load, "store_op": wgpu.StoreOp.store}])
            p.set_pipeline(self.p_accumulate)
            p.set_bind_group(0, group0(0, peel=layer.create_view()))
            p.set_bind_group(1, self.scenes[0].groups[0] if self.scenes[0].groups else None)
            p.draw(3, 1, 0, 0)
            p.end()
            previous = layer_z
        return accum

    def _read(self, texture, channels, dtype) -> np.ndarray:
        width, height = texture.size[0], texture.size[1]
        bpp = channels * np.dtype(dtype).itemsize
        row = (width * bpp + 255) // 256 * 256
        data = self.device.queue.read_texture(
            {"texture": texture, "origin": (0, 0, 0), "mip_level": 0},
            {"offset": 0, "bytes_per_row": row, "rows_per_image": height}, (width, height, 1))
        raw = np.frombuffer(data, np.uint8).reshape(height, row)[:, :width * bpp]
        return np.ascontiguousarray(raw).view(dtype).reshape(height * width, channels)


class _ShadowDraws:
    """GPU で描く影の地図: mmd_render.shadow_frame の向き・範囲と、影を落とす三角形 (地図の画素と q の z)。"""

    def __init__(self, frame: mr.ShadowFrame, casters: list, zmin: float, zspan: float):
        self.basis = frame.basis
        self.lo = frame.origin
        self.texel = frame.texel
        self.depth_shape = (frame.ny, frame.nx)
        self.radius = frame.radius
        self.grid = frame.grid
        self.casters = casters
        self.zmin = zmin
        self.zspan = zspan


def _shadow_draws(meshes, frame: mr.ShadowFrame | None) -> _ShadowDraws | None:
    """build_shadow_map と同じ三角形 (面積 0 でない、影を落とす材質の面) を、地図の画素の座標にした頂点。"""
    if frame is None:
        return None
    casters, lows, highs = [], [], []
    for index, faces, q in frame.casters:
        scene = meshes[index][0]
        tri_q = q[scene.model.faces[faces]]
        screen = (tri_q[..., :2] - frame.origin) / frame.texel
        area = ((screen[:, 1, 0] - screen[:, 0, 0]) * (screen[:, 2, 1] - screen[:, 0, 1])
                - (screen[:, 2, 0] - screen[:, 0, 0]) * (screen[:, 1, 1] - screen[:, 0, 1]))
        keep = np.abs(area) > 1e-12
        if not keep.any():
            continue
        kept = faces[keep]
        material = scene.face_material[kept]
        order = np.argsort(material, kind="stable")
        kept, material = kept[order], material[order]
        screen_z = np.concatenate([screen[keep][order], tri_q[keep][order][..., 2:3]], axis=2)
        lows.append(screen_z[..., 2].min())
        highs.append(screen_z[..., 2].max())
        uv = scene.uvs[scene.model.faces[kept]]
        casters.append((index, {"vertices": _vertices(screen_z, None, None, uv, material, np.zeros(len(kept))),
                                "ranges": _ranges(material)}))
    if not casters:
        return None
    zmin = float(min(lows)) - 1.0
    return _ShadowDraws(frame, casters, zmin, float(max(highs)) + 1.0 - zmin)


def _ranges(material: np.ndarray, keep: np.ndarray | None = None) -> list[tuple[int, int, int]]:
    """材質の順に並んだ三角形の (材質, 最初の頂点, 頂点の数)。keep があれば、その三角形だけの区間に分ける。"""
    out = []
    if not len(material):
        return out
    if keep is None:
        keep = np.ones(len(material), bool)
    change = np.nonzero((np.diff(material) != 0) | (np.diff(keep.astype(np.int8)) != 0))[0] + 1
    starts = np.concatenate([[0], change])
    ends = np.concatenate([change, [len(material)]])
    for a, b in zip(starts, ends):
        if keep[a]:
            out.append((int(material[a]), int(a) * 3, int(b - a) * 3))
    return out
