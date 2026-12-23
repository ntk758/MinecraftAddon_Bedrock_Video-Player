// Block & Image Video Player Web Converter (worker)
// Pyodide (ブラウザの中の Python) に、Windows 版と同じ convert.py / mvcodec / pack_builder.py を読み込み、
// 変換とアドオンの組み立てを行う。重い処理なので画面とは別のスレッド (Web Worker) で動かす。
"use strict";

const PYODIDE_VERSION = "0.26.4";
// Pyodide は、公開したサイトに置いたもの (scripts/fetch_pyodide.py が SHA-256 を確かめて pyodide/ に置く) を使う。
// 以前は CDN から読み込んでいて、「動画は端末から出ない」ことが CDN の中身に頼っていた (#175)。
// サイトに無いとき (手元で scripts/build_web.py だけを実行したとき) だけ、CDN から読み込む
let PYODIDE_URL = "pyodide/";
try {
  importScripts(`${PYODIDE_URL}pyodide.js`);
} catch (e) {
  PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
  importScripts(`${PYODIDE_URL}pyodide.js`);
}

// 音声だけの項目の決まり (web/audio_only.js。画面と同じもの)
importScripts("audio_only.js");
// 区間符号 (mvcodec/rangecode.py と 1 バイトも違わない結果。Python のままだと実写の変換時間の 4〜7 割を占める)
importScripts("range_coder.js");

const post = (type, extra, transfer = []) => self.postMessage({ type, ...extra }, transfer);
const log = (text) => post("log", { text });
// 画面の言語で出す文は、キー (locales/*.json の web.*) を送って画面 (app.js) で翻訳する
const say = (key, params, indent = "") => post("log", { key, params, indent });

// 進み具合は「段階・済んだ数・全体 (分からなければ null)」だけを送る。％と残り時間は画面 (web/build_progress.js) が計算する。
// 段階の名前は build_progress.js の webStages の id。済んだ数が 0 なら、その段階の始まり
const NOTE_INTERVAL_MS = 250;
let lastNote = 0;
function note(stage, done = 0, total = null) {
  const now = performance.now();
  if (done > 0 && done !== total && now - lastNote < NOTE_INTERVAL_MS) return;
  lastNote = now;
  post("progress", { stage, done, total: total ?? null });
}

/** convert.py で変換する。進み具合は「<name><convert.py の段階>」の名前で送り、終わったら (失敗しても) 知らせる関数を外す。 */
function runConvert(pyodide, args, name) {
  const convertModule = pyodide.globals.get("convert");
  convertModule.STAGE_HOOK = (stage, done, total) => note(`${name}${stage}`, done, total);
  try {
    const code = convertModule.main(pyodide.toPy(args));
    if (code !== 0) throw new Error(`convert.py exit ${code}`);
  } finally {
    convertModule.STAGE_HOOK = null;
  }
}

async function setup() {
  say("web.loading_python");
  if (PYODIDE_URL.startsWith("https:")) log(`Pyodide: ${PYODIDE_URL} (not hosted with this site)`);
  const pyodide = await loadPyodide({ indexURL: PYODIDE_URL, stdout: log, stderr: log });
  await pyodide.loadPackage(["numpy", "pillow"]);
  // files.json は scripts/build_web.py が作る (サイトに置いた Python のソースと翻訳の一覧)
  // 公開した版を更新したときに古いソースを使わないよう、毎回サーバーに確かめる
  const files = await (await fetch("files.json", { cache: "no-cache" })).json();
  for (const path of files) {
    const dir = "/app/" + path.split("/").slice(0, -1).join("/");
    pyodide.FS.mkdirTree(dir);
    pyodide.FS.writeFile("/app/" + path, new Uint8Array(await (await fetch("app/" + path, { cache: "no-cache" })).arrayBuffer()));
  }
  pyodide.runPython(`
import sys
sys.path.insert(0, "/app")
import convert, pack_builder  # noqa: F401
`);
  pyodide.globals.set("js_pack_range", (gop, spans) => {
    try {
      return RangeCoder.pack(gop, spans);
    } catch (e) {
      log(`range_coder.js: ${e.message}`); // Python 版で続ける
      return null;
    }
  });
  pyodide.runPython(`
from pyodide.ffi import to_js
from mvcodec import web_speed
web_speed.install(js_pack_range, to_js)
`);
  say("web.ready");
  return pyodide;
}

const ready = setup();

// MagicaVoxel の立体アニメ: 大きさは .vox のまま、色は全ブロック (自動のとき) から一番近いものを選ぶ
// だまし絵 (立体を、見ている人の目に合わせて床と壁に描く) は立体のときだけ。平面スクリーンには使わない
function viewArgs(s, threeD) {
  return s.anamorphic && threeD ? ["--view", "anamorphic"] : [];
}

function voxArgs(s, voxPath, out, lang) {
  return ["--input-vox", voxPath, "--mode", "vox", "--output", out, "--fps", String(s.fps), "--palette", s.palette,
          "--device", "cpu", "--threads", "1", "--lang", lang, ...viewArgs(s, true)];
}

// だまし絵にする、動画から作る立体の長い辺の上限 (Windows 版の STAGE_MAX_SIDE と同じ。舞台と背景の映像が立体に
// 比例して広がり、重くなる)
const STAGE_MAX_SIDE = 80;
// 立体版と平面版をセットで入れるときの、平面版の動画 ID の末尾 (pack_builder.FLAT_PAIR_SUFFIX と同じ)
const FLAT_PAIR_SUFFIX = "_flat";
// 画像モードのアドオンのコマンドの接頭辞の末尾 (video_player_gui.py の IMAGE_NAMESPACE_SUFFIX と同じ。ブロックモードと
// 同じ接頭辞だと、ゲームに登録するコマンドの名前がぶつかる)
const IMAGE_NAMESPACE_SUFFIX = "_img";
// 画像モードの音声の区切り (web/app.js の IMAGE_AUDIO_CHUNK_SECONDS と同じ)
const IMAGE_AUDIO_CHUNK_SECONDS = 4;
// 画面の「平らな面のムラを減らす」で渡す --flat-areas の値 (video_player_gui.py の FLAT_AREAS_CHOICE と同じ)
const FLAT_AREAS_CHOICE = "smooth";
// 人物を切り抜いて立体にする表示モード (video_player_gui.py の PERSON_MODES と同じ名前)
const PERSON_MODE = "person";

function figureSize(s) {
  if (!s.anamorphic || s.mode === "screen") return [s.width, s.height];
  const scale = Math.min(1, STAGE_MAX_SIDE / Math.max(s.width, s.height, 1));
  return [Math.max(1, Math.round(s.width * scale)), Math.max(1, Math.round(s.height * scale))];
}

// 人物の切り抜き (web/cutout.js): 人物の範囲の画像 (maskDir) の形をふくらませた立体にする (Windows 版の人物のモードと同じ)
function convertArgs(s, framesDir, out, lang, maskDir = null) {
  const [width, height] = figureSize(s);
  return ["--frames-dir", framesDir, "--output", out, "--width", String(width), "--height", String(height),
          "--fps", String(s.fps), "--palette", s.palette, "--dither-method", s.dither, "--device", "cpu",
          "--keyframe-interval", String(s.keyframe), ...(s.perceptual ? [] : ["--no-perceptual"]),
          // 平らな面のムラを減らす (Windows 版の FLAT_AREAS_CHOICE と同じ値)
          ...(s.flatAreas ? ["--flat-areas", FLAT_AREAS_CHOICE] : []),
          "--threads", "1", "--mode", s.mode === PERSON_MODE ? "inflate" : s.mode, "--depth", String(s.depth), "--lang", lang,
          ...(maskDir ? ["--mask-dir", maskDir] : []),
          ...viewArgs(s, s.mode !== "screen")];
}

// だまし絵の背景の映像を、後ろの壁の大きさ (人物の大きさから mvcodec/stage.py で求める) の平面の動画に変換する
function convertBackground(pyodide, s, background, id, figureJs, lang, stage) {
  say("web.background", { name: background.title }, "  ");
  const dims = pyodide.globals.get("pack_builder").frame_data_dims(figureJs).toJs();
  const geom = pyodide.pyimport("mvcodec.stage").stage_geometry(dims.get("width"), dims.get("height"), dims.get("depth")).toJs();
  const width = geom.get("stageWidth");
  const height = geom.get("wallHeight");
  const dir = `/work/${id}`;
  try { pyodide.FS.mkdirTree(dir); } catch (e) { /* 既にある */ }
  background.frames.forEach((ppm, i) => pyodide.FS.writeFile(`${dir}/frame_${String(i).padStart(6, "0")}.ppm`, ppm));
  const out = `/work/frames_${id}.js`;
  const args = [...convertArgs({ ...s, mode: "screen", width, height, anamorphic: false }, dir, out, lang), "--fit", "cover"];
  runConvert(pyodide, args, stage);
  for (const name of pyodide.FS.readdir(dir)) if (/\.ppm$/.test(name)) pyodide.FS.unlink(`${dir}/${name}`);
  return { id, title: background.title, frames_js: pyodide.FS.readFile(out, { encoding: "utf8" }), thumbnail: null,
           sounds: background.sounds, width, height, hidden: true };
}

// MMD: モデルのフォルダのファイルと踊りを書き、Windows 版と同じ mvcodec/mmd.py で .vox の立体アニメにする
function mmdToVox(pyodide, s, job, dir) {
  const base = `${dir}/mmd`;
  for (const [path, bytes] of job.mmd.files) {
    const target = `${base}/${path}`;
    pyodide.FS.mkdirTree(target.split("/").slice(0, -1).join("/"));
    pyodide.FS.writeFile(target, bytes);
  }
  const motion = `${dir}/motion.vmd`;
  pyodide.FS.writeFile(motion, job.mmd.motion);
  const voxPath = `${dir}/${job.id}.vox`;
  say("build.mmd", { height: job.mmd.height }, "");
  pyodide.globals.set("mmd_args", pyodide.toPy({
    pmx_path: `${base}/${job.mmd.pmx}`, vmd_path: motion, output: voxPath, height: job.mmd.height, fps: s.fps,
    duration: s.duration > 0 ? s.duration : null,
  }));
  note(`${job.id}:mmd`);
  pyodide.globals.set("mmd_voxel_progress", (done, total) => note(`${job.id}:mmd_voxels`, done, total));
  pyodide.globals.set("mmd_progress", (done, total) => {
    note(`${job.id}:mmd`, done, total);
    if (done % 50 === 0 || done === total) say("build.mmd_progress", { done, total }, "");
  });
  pyodide.runPython(`
from mvcodec.mmd import mmd_to_vox
mmd_to_vox(**dict(mmd_args), progress=mmd_progress, voxel_progress=mmd_voxel_progress)
`);
  return voxPath;
}

// アドオン入りのワールド (mcworld.py)。作れなくてもアドオンはそのまま出す。作れなければ null。
// addon は Python の bytes のまま渡す (写しを作らない)。もう要らない変換の結果は、先に捨ててメモリを空ける (#256)
function buildWorld(pyodide, s, addon) {
  try {
    pyodide.globals.set("world_addon", addon);
    pyodide.globals.set("world_settings", pyodide.toPy({ name: s.packName, stage: s.worldFile }));
    const proxy = pyodide.runPython(`
import mcworld
videos = js_videos = v = text = data = img_jobs = _files = None
mcworld.world_from_addon(world_addon, str(world_settings["name"]), str(world_settings["stage"]))
`);
    const bytes = proxy.toJs();
    proxy.destroy();
    return bytes;
  } catch (e) {
    say("build.world_failed", { error: errorText(e) });
    return null;
  }
}

/**
 * 出来たファイルを、出来た順に画面へ渡す。ブロックモードのアドオンを先に渡すので、その後の画像モードのアドオンや
 * ワールドでメモリが足りずに worker が止まっても、アドオンは保存できる (#256)。
 */
function deliver(pyodide, s, jobs, addonProxy, previews, skipped) {
  const send = (kind, bytes, extra) => post("file", { kind, bytes, ...extra }, [bytes.buffer]);
  send("addon", addonProxy.toJs(), { previews, skipped });
  // 画像モードのアドオンは別ファイルなので、失敗してもブロックモードのアドオンはそのまま出す
  const imageAddon = s.imageMode ? buildImageAddon(pyodide, s, jobs) : null;
  if (imageAddon) send("imageAddon", imageAddon);
  // 古い版向けのアドオンのワールドは作らない (チートなしでは操作できない。web/list_rules.js の worldFile。#254)
  const world = s.worldFile && s.worldFile !== "off" && s.target !== "legacy" ? buildWorld(pyodide, s, addonProxy) : null;
  if (world) send("world", world);
  if (!pythonDied) {
    pyodide.globals.delete("world_addon");
    addonProxy.destroy();
  }
  post("done", { restart: pythonDied });
}

// 画像モード (convert_image_mode.py の build_files) のアドオンを、ブロックモードと同じコマ (PPM) と音声から作る。
// ブラウザには ffmpeg が無いので、コマは Pillow で読む。.vox と MMD は元の映像のコマが無いので使わない。
// 画像モードは Minecraft 1.26.10 以降だけ (古い版向けを選んでいるときは作らない)。作れなければ null
function buildImageAddon(pyodide, s, jobs) {
  if (s.target === "legacy") {
    say("web.image_failed", { error: "Minecraft 1.26.10+" });
    return null;
  }
  const usable = [];
  for (const job of jobs) {
    if (job.vox || job.mmd || !job.frames.length) say("web.image_skipped", { id: job.id });
    else usable.push(job);
  }
  // 画像モード用の 4 秒ごとの音声を、音声のある動画すべてで作れたときだけ使う (区切りの長さはパックで 1 つ。
  // 1 本でも作れなければ、全部ブロックモードと同じ 10 秒ごと)
  const fine = usable.every((job) => !job.sounds.length || job.imageSounds?.length);
  const chunkSeconds = fine ? IMAGE_AUDIO_CHUNK_SECONDS : 10;
  // 高画質 (web/image_frames.js): 予算の大きさで取り直したコマ (/work/img/<id>/<番号>.png) を使う動画は、予算の fps
  const plan = s.imagePlan || null;
  for (let i = 0; i < usable.length; i++) {
    const job = usable[i];
    const full = plan && job.imageFrames ? { count: job.imageFrames.count, scale: job.imageFrames.scale,
                                              dir: imageFrameDir(job.id) } : null;
    // 音声だけの項目は 1 fps の止まった絵 (AudioOnly.jobSettings)。ほかは画面の fps
    usable[i] = { id: job.id, title: job.title, frames: full ? [] : job.frames,
                  fps: full ? plan.fps : AudioOnly.jobSettings(s, job).fps, full,
                  sounds: fine ? (job.imageSounds ?? []) : job.sounds };
  }
  if (!usable.length) return null;
  try {
    pyodide.globals.set("img_jobs", usable);
    pyodide.globals.set("img_chunk_seconds", chunkSeconds);
    // [[Tier, 横, 縦], …] (小さい順)。コマはいちばん大きいものを取ってある。2 つならサブパックに分ける
    pyodide.globals.set("img_sizes", plan ? pyodide.toPy(plan.sizes) : null);
    pyodide.globals.set("img_settings", pyodide.toPy({ fps: s.fps, packName: s.packName,
                                                      namespace: s.namespace + IMAGE_NAMESPACE_SUFFIX,
                                                      lighting: s.imageLighting || "bright",
                                                      pngOptimize: !!s.imagePngOptimize }));
    // シートに並べたコマ (frames) と、書き出したコマ (sheets) を数える。大きさが 2 つなら、並べる → 書き出すを 2 回くり返す
    let phase = null;
    let counted = 0;
    let round = 0;
    pyodide.globals.set("img_progress", (name, amount) => {
      const begins = name !== phase;
      if (begins) { phase = name; counted = 0; if (name === "frames") round += 1; }
      const stage = round > 1 ? `image:${round}:${name}` : `image:${name}`;
      if (begins) note(stage);
      counted += amount;
      note(stage, counted);
    });
    const proxy = pyodide.runPython(`
import io
import numpy as np
from PIL import Image
import convert_image_mode as cim

def _fit(image, size):
    # 高画質のとき、取り直さなかった動画 (画像・音声だけの項目) のコマを、予算の大きさにそろえる。小さい端末用のシートは
    # 大きいコマを縮めて作る (面積平均。Windows 版の縮小と同じ考え方)
    if size is None or image.size == size:
        return image
    smaller = size[0] <= image.size[0] and size[1] <= image.size[1]
    return image.resize(size, Image.Resampling.BOX if smaller else Image.Resampling.BICUBIC)

def _frames(job, size):
    if job.full:
        # 予算の大きさの k 倍で描いた PNG。k = 2 なら reduce(2) (箱の平均。Windows 版の面積平均と同じ考え方)
        scale = int(job.full.scale)
        for n in range(int(job.full.count)):
            image = Image.open(f"{job.full.dir}/{n:06d}.png").convert("RGB")
            yield np.asarray(_fit(image.reduce(scale) if scale > 1 else image, size))
        return
    for ppm in job.frames:
        yield np.asarray(_fit(Image.open(io.BytesIO(ppm.to_bytes())).convert("RGB"), size))

_s = img_settings.to_py() if hasattr(img_settings, "to_py") else dict(img_settings)
if img_sizes is not None:
    _sizes = [tuple(int(v) for v in row) for row in img_sizes]
else:
    _first = np.asarray(Image.open(io.BytesIO(img_jobs[0].frames[0].to_bytes())))
    _sizes = [(0, int(_first.shape[1]), int(_first.shape[0]))]

def _sources(width, height):
    result = []
    for job in img_jobs:
        sounds = [(int(i), str(ext), data.to_bytes()) for i, ext, data in job.sounds]
        result.append({"id": str(job.id), "title": str(job.title), "fps": float(job.fps),
                       "frames": _frames(job, (width, height) if img_sizes is not None else None),
                       "audio": (lambda seconds, sounds=sounds: sounds)})
    return result

_files, _report = cim.build_tiered_files(_sources, _sizes, methods=["a"],
                                         namespace=str(_s["namespace"]), pack_name=str(_s["packName"]) + " (Image)",
                                         audio_chunk_seconds=float(img_chunk_seconds),
                                         log=lambda _text: None, lighting=str(_s["lighting"]),
                                         png_optimize=bool(_s["pngOptimize"]), progress=img_progress)
cim.zip_bytes(_files)
`);
    const bytes = proxy.toJs();
    proxy.destroy();
    return bytes;
  } catch (e) {
    say("web.image_failed", { error: errorText(e) });
    return null;
  } finally {
    clearImageFrames(pyodide);
  }
}

// 高画質の画像モードのコマ (web/image_frames.js が 1 コマずつ送る PNG) の置き場所
const IMAGE_FRAME_ROOT = "/work/img";
function imageFrameDir(id) {
  return `${IMAGE_FRAME_ROOT}/${id}`;
}

/** 高画質の画像モードのコマを全部消す (作り終えたとき・次の作成の予算を計算するとき)。 */
function clearImageFrames(pyodide) {
  let ids = [];
  try { ids = pyodide.FS.readdir(IMAGE_FRAME_ROOT).filter((name) => name !== "." && name !== ".."); } catch (e) { return; }
  for (const id of ids) {
    const dir = imageFrameDir(id);
    for (const name of pyodide.FS.readdir(dir)) if (name !== "." && name !== "..") pyodide.FS.unlink(`${dir}/${name}`);
    pyodide.FS.rmdir(dir);
  }
}

/** Windows 版と同じ予算の計算 (image_mode.budget.plan)。web/image_frames.js の planRequest の引数で呼ぶ。 */
function planImage(pyodide, request) {
  pyodide.globals.set("plan_request", pyodide.toPy(request));
  const text = pyodide.runPython(`
import json
from image_mode import budget
_r = plan_request.to_py() if hasattr(plan_request, "to_py") else dict(plan_request)
_source = tuple(int(v) for v in _r["sourceSize"]) if _r.get("sourceSize") else None
_request = ([float(d) for d in _r["durations"]], int(_r["width"]), int(_r["height"]), float(_r["fps"]))
_options = {"snap": bool(_r["snap"]), "source_size": _source}
if _r.get("tiers"):
    _plans = budget.plan_tiers(*_request, [int(t) for t in _r["tiers"]], **_options)
else:
    _plans = [budget.plan(*_request, str(_r["priority"]), int(_r["tier"]), **_options)]
json.dumps({**_plans[-1], "sizes": [[p["target_tier"], p["width"], p["height"]] for p in _plans]})
`);
  return JSON.parse(text);
}

/** 作業フォルダのコマ (.ppm) と立体 (.vox) を消す。失敗した前の作成のコマが残り、次の作成に混ざっていた (#171・#203)。 */
function clearWorkDir(pyodide, dir) {
  let names = [];
  try { names = pyodide.FS.readdir(dir); } catch (e) { return; }
  for (const name of names) if (/\.(ppm|vox)$/.test(name)) pyodide.FS.unlink(`${dir}/${name}`);
}

/** 人物の範囲 (web/cutout.js。1 画素 1 バイト、白 = 人物) を、convert.py の --mask-dir が読む連番の画像 (P5) にする。 */
function writeMasks(pyodide, s, job, dir) {
  try { pyodide.FS.mkdirTree(dir); } catch (e) { /* 既にある */ }
  clearWorkDir(pyodide, dir);
  const header = new TextEncoder().encode(`P5\n${s.width} ${s.height}\n255\n`);
  job.masks.forEach((mask, i) => {
    const file = new Uint8Array(header.length + mask.length);
    file.set(header);
    file.set(mask, header.length);
    pyodide.FS.writeFile(`${dir}/mask_${String(i).padStart(6, "0")}.ppm`, file);
    job.masks[i] = null;
  });
  return dir;
}

// Pyodide が止まった (Wasm のメモリが足りないなど)。この worker では、もう何も作れない。画面に起動し直してもらう
let pythonDied = false;

/** Python のトレースバックは最後の 1 行にする (全文はログへ。#173)。 */
function errorText(e) {
  if (e?.pyodide_fatal_error) pythonDied = true;
  const text = String(e && e.message ? e.message : e);
  if (!/Traceback \(most recent call last\)/.test(text)) return text;
  log(text);
  const lines = text.split("\n").map((line) => line.trim()).filter(Boolean);
  return (lines[lines.length - 1] || text).replace(/^[A-Za-z_.]*(Error|Exception): /, "");
}

self.onmessage = async (event) => {
  // 高画質の画像モード (web/image_frames.js): 予算の計算と、取り直したコマを 1 枚ずつ受け取る
  if (event.data.type === "planImage") {
    try {
      const pyodide = await ready;
      clearImageFrames(pyodide);
      post("imagePlan", { plan: planImage(pyodide, event.data.request) });
    } catch (e) {
      post("imagePlan", { error: errorText(e) });
    }
    return;
  }
  // 編集の画面 (web/timeline.js): 字幕のファイルを、作るときと同じ読み方で並びにする
  if (event.data.type === "readSubtitles") {
    const { request, name, bytes } = event.data;
    try {
      const pyodide = await ready;
      pyodide.globals.set("subtitle_bytes", pyodide.toPy(bytes));
      pyodide.globals.set("subtitle_name", name);
      const text = pyodide.runPython("import json, subtitles\njson.dumps(subtitles.load_subtitles(bytes(subtitle_bytes), subtitle_name)[0])");
      post("subtitles", { request, cues: JSON.parse(text) });
    } catch (e) {
      post("subtitles", { request, error: errorText(e) });
    }
    return;
  }
  if (event.data.type === "imageFrame") {
    const pyodide = await ready;
    const dir = imageFrameDir(event.data.id);
    try { pyodide.FS.mkdirTree(dir); } catch (e) { /* 既にある */ }
    pyodide.FS.writeFile(`${dir}/${String(event.data.index).padStart(6, "0")}.png`, new Uint8Array(event.data.png));
    return;
  }
  const { settings, jobs, background, lang } = event.data;
  // パック全体の設定。ジョブごとの変換は、ループの中の s (音声だけのジョブは AudioOnly.jobSettings) を使う
  const s = settings;
  // 画面の側で読めずに飛ばした動画 (コマを取り出せなかった) と、ここで作れなかった動画 (#204)
  const skipped = [...(event.data.skipped ?? [])];
  try {
    const pyodide = await ready;
    const videos = [];
    for (const [n, job] of jobs.entries()) {
      // 音声だけのジョブは 1 枚の絵をコマ数だけ並べ、1 fps のスクリーンとして変換する (web/audio_only.js)
      AudioOnly.expandStill(job);
      const s = AudioOnly.jobSettings(settings, job);
      const dir = `/work/${job.id}`;
      try { pyodide.FS.mkdirTree(dir); } catch (e) { /* 既にある */ }
      clearWorkDir(pyodide, dir);
      const maskPath = `/work/.mask_${job.id}`; // 動画 ID に「.」は無いので、ほかの動画のフォルダとぶつからない
      const before = videos.length;
      try {
      job.frames.forEach((ppm, i) => {
        pyodide.FS.writeFile(`${dir}/frame_${String(i).padStart(6, "0")}.ppm`, ppm);
        // 写したコマは手放す (メモリに 2 つ持たない。#174)。画像モードは、変換の後に同じコマから作る (buildImageAddon)
        // ので残す (手放すと null のコマを読み、動画からは必ず作れなかった。v6.41.1〜v6.42.0)
        // 高画質で取り直した動画 (job.imageFrames) は、画像モードもこのコマを使わないので手放す
        if (!s.imageMode || job.imageFrames) job.frames[i] = null;
      });
      say("web.converting", { index: n + 1, total: jobs.length, title: job.title });
      const out = `/work/frames_${job.id}.js`;
      const maskDir = job.masks ? writeMasks(pyodide, s, job, maskPath) : null;
      let args = convertArgs(s, dir, out, lang, maskDir);
      if (job.mmd) job.voxPath = mmdToVox(pyodide, s, job, dir);
      if (job.vox || job.voxPath) {
        const voxPath = job.voxPath || `${dir}/${job.id}.vox`;
        if (!job.voxPath) pyodide.FS.writeFile(voxPath, job.vox);
        args = voxArgs(s, voxPath, out, lang);
        const thumb = pyodide.globals.get("pack_builder").vox_thumbnail_png(voxPath, 256, s.palette);
        job.thumbnail = thumb.toJs();
        thumb.destroy();
      }
      // だまし絵の背景の映像 (立体のときだけ。人物の動画 ID + "_bg" の、一覧に出さない平面の動画にする)
      const backgroundId = background && s.anamorphic && (job.vox || job.mmd || s.mode !== "screen") ? `${job.id}_bg` : null;
      if (backgroundId) args.push("--stage-background", backgroundId);
      runConvert(pyodide, args, `${job.id}:`);
      // 立体版と平面版をセットにする (動画・画像を立体にするときだけ。.vox と MMD には元の平面の映像が無い)。
      // 平面版は同じコマから変換し、音声は立体版 (だまし絵なら背景の映像) のものを鳴らす (pack_builder の audio_from)
      const pair = s.pairFlat && s.mode !== "screen" && !job.vox && !job.mmd;
      let flat = null;
      if (pair) {
        const flatId = `${job.id}${FLAT_PAIR_SUFFIX}`;
        say("build.pair_flat", { id: flatId }, "");
        const flatOut = `/work/frames_${flatId}.js`;
        const flatSettings = { ...s, mode: "screen", anamorphic: false, dither: s.dither === "none" ? "blue_noise" : s.dither };
        runConvert(pyodide, convertArgs(flatSettings, dir, flatOut, lang), `${job.id}:flat.`);
        flat = { id: flatId, title: `${job.title} (2D)`, frames_js: pyodide.FS.readFile(flatOut, { encoding: "utf8" }),
                 thumbnail: job.thumbnail, sounds: [], audio_from: backgroundId || job.id, subtitles_from: job.id,
                 width: s.width, height: s.height };
      }
      clearWorkDir(pyodide, dir);
      const framesJs = pyodide.FS.readFile(out, { encoding: "utf8" });
      // 字幕は立体版 (か 1 本だけの動画) に付ける。平面版はゲームの中で subtitles_from (立体版) の字幕を使う
      videos.push({ id: job.id, title: pair ? `${job.title} (3D)` : job.title, frames_js: framesJs,
                    thumbnail: job.thumbnail, sounds: job.sounds, width: figureSize(s)[0], height: figureSize(s)[1],
                    subtitle: job.subtitle ?? null, subtitle_name: job.subtitleName ?? null,
                    subtitle_cues: job.subtitleCues ?? null, subtitle_clip: job.subtitleClip ?? null });
      if (flat) videos.push(flat);
      if (backgroundId) videos.push(convertBackground(pyodide, s, background, backgroundId, framesJs, lang, `${job.id}:bg.`));
      } catch (e) {
        // 1 本が作れなくても、ほかの動画は作る (1 本の失敗で全部を捨てていた。#204)
        videos.length = before;
        const error = errorText(e);
        skipped.push({ id: job.id, title: job.title, error });
        say("web.skipped_file", { title: job.title, error }, "  ");
        post("dropped", { id: job.id });
      } finally {
        clearWorkDir(pyodide, dir);
        clearWorkDir(pyodide, maskPath);
      }
    }
    if (videos.length === 0) throw new Error(skipped.length ? skipped[0].error : "no videos");
    say("web.assembling");
    note("check");
    pyodide.globals.set("js_videos", pyodide.toPy(videos));
    pyodide.globals.set("pack_name", s.packName);
    pyodide.globals.set("namespace", s.namespace);
    pyodide.globals.set("build_target", s.target || "latest");
    // できあがりのプレビュー: 絵はここで作らず、画面の側で再生しながらゲームと同じ codec.js で 1 コマずつ描く
    // (web/block_preview.js)。ここでは参照デコーダで最後まで復元できることを確かめ、色の表などを渡す
    pyodide.globals.set("preview_progress", (done) => note("check", done));
    pyodide.globals.set("begin_assembling", () => note("assemble"));
    pyodide.globals.set("say_preview", (id) => say("web.preview_making", { id }));
    const result = pyodide.runPython(`
from mvcodec.decode import iter_decoded_frames
from mvcodec.preview import preview_spec
import json
import subtitles
videos = []
previews = []
checked = 0
for n, v in enumerate(js_videos):
    v = dict(v)
    v["thumbnail"] = bytes(v["thumbnail"]) if v.get("thumbnail") is not None else None
    v["sounds"] = [(int(i), str(ext), bytes(data)) for i, ext, data in v["sounds"]]
    # 字幕のファイル (落とした .srt・.vtt) を読む。読めなければ字幕だけ無しにして続ける (ログに理由)
    subtitle, subtitle_name = v.pop("subtitle", None), v.pop("subtitle_name", None)
    if subtitle is not None:
        v["subtitles"] = subtitles.cues_from_upload(bytes(subtitle), str(subtitle_name or "subtitles.srt"),
                                                    lambda text: print("  " + text))
    # 画面で直した字幕の並びと、切り出した所 (始まり, 長さ。ミリ秒) に合わせた時刻 (web/clip_edit.js)
    cues, clip = v.pop("subtitle_cues", None), v.pop("subtitle_clip", None)
    if cues is not None:
        v["subtitles"] = subtitles.edited_cues(cues)
    if clip is not None and v.get("subtitles"):
        v["subtitles"] = subtitles.trim_cues(v["subtitles"], *clip)
    videos.append(v)
    text = v["frames_js"]
    data = json.loads(text[text.index("{"):text.rindex("}") + 1])
    if not v.get("hidden"):
        say_preview(v["id"])
    # Python の参照デコーダで最後まで復元できること (だまし絵の背景の映像も)
    decoded = 0
    for decoded, _ in enumerate(iter_decoded_frames(data), 1):
        if decoded % 10 == 0:
            preview_progress(checked + decoded)
    checked += decoded
    if not v.get("hidden"):
        spec = preview_spec(data)
        spec.update({"index": n, "id": v["id"], "title": v["title"]})
        previews.append(spec)
    print(f"  {v['id']}: {decoded} frames, {len(text) // 1024} KB, {len(v['sounds'])} audio chunks")
# 旧版の Minecraft 向けは main.js・manifest・翻訳を Script API 1.x に合わせて書き換える (legacy_target.py)
build_options = {}
if build_target != "latest":
    import legacy_target
    build_options = {
        "main_text": legacy_target.main_text(pack_builder.MAIN_SCRIPT.read_text(encoding="utf-8"), build_target),
        "manifest_text": legacy_target.manifest_text(pack_builder.MANIFEST.read_text(encoding="utf-8"), build_target),
        "lang_transform": lambda text: legacy_target.lang_text(text, build_target),
    }
begin_assembling()
(pack_builder.build_addon_bytes(videos, pack_name, namespace, **build_options), previews)
`);
    const [addonProxy, previewProxy] = result.toJs({ depth: 1 });
    const previews = [];
    for (const item of previewProxy) {
      const p = item.toJs({ dict_converter: Object.fromEntries });
      // 画面の側で codec.js が復元するデータ (変換した .js の FRAME_DATA の JSON)
      const text = videos[p.index].frames_js;
      p.frameData = text.slice(text.indexOf("{"), text.lastIndexOf("}") + 1);
      previews.push(p);
      item.destroy();
    }
    previewProxy.destroy();
    result.destroy();
    deliver(pyodide, s, jobs, addonProxy, previews, skipped);
  } catch (e) {
    const text = errorText(e);
    post("error", { text, restart: pythonDied });
  }
};
