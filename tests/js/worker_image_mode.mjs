// ブラウザ版の worker (web/worker.js) を、ブラウザと同じ Pyodide で Node の中で動かし、次を確かめる (CI で実行)。
// - 「画像モードのアドオンも作る」で、ブロックモードと画像モードの 2 つのアドオンができること。
//   v6.41.1 から、ブロックモードに写したコマを手放していたため、画像モードが毎回 'NoneType' object has no attribute
//   'to_bytes' で失敗し、ブロックモードの 1 ファイルしか出ていなかった。
// - 作り終えたら、画像モードのあり・なしにかかわらず、受け取ったコマを手放していること (worker は次の作成でも
//   使い回すので、前の作成のコマが残ると次の作成のメモリに上乗せされる。#174)。
// 使い方: node tests/js/worker_image_mode.mjs <scripts/build_web.py で作ったフォルダ> <web/worker.js>
import { loadPyodide } from "pyodide";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const [site, workerPath] = process.argv.slice(2);
let messages = [];
let settle = null;

// worker の中から見える物 (self・importScripts・fetch・postMessage) を Node で用意する
globalThis.self = globalThis;
globalThis.importScripts = () => {
  globalThis.loadPyodide = (options) => loadPyodide({ stdout: options.stdout, stderr: options.stderr });
};
globalThis.fetch = async (url) => {
  const bytes = readFileSync(join(site, url));
  return { json: async () => JSON.parse(bytes.toString("utf8")), arrayBuffer: async () => bytes };
};
globalThis.postMessage = (message) => {
  messages.push(message);
  if ((message.type === "done" || message.type === "error") && settle) settle(message);
};
(0, eval)(readFileSync(workerPath, "utf8"));

// 動く模様の 20 コマ (ブラウザ版と同じ PPM)
const width = 32, height = 18;
function makeFrames() {
  const frames = [];
  for (let t = 0; t < 20; t++) {
    const header = new TextEncoder().encode(`P6\n${width} ${height}\n255\n`);
    const ppm = new Uint8Array(header.length + width * height * 3);
    ppm.set(header);
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const i = header.length + (y * width + x) * 3;
        ppm[i] = (x * 8 + t * 7) % 256;
        ppm[i + 1] = (y * 12 + t * 3) % 256;
        ppm[i + 2] = ((x + y) * 6) % 256;
      }
    }
    frames.push(ppm);
  }
  return frames;
}

// 画面 (web/app.js) と同じ形の作成の依頼を 1 回送り、結果とログとコマの配列を返す
async function build(imageMode) {
  messages = [];
  const finished = new Promise((resolve) => { settle = resolve; });
  const settings = {
    width, height, fps: 10, duration: 0, mode: "screen", depth: 16, anamorphic: false, pairFlat: false, imageMode,
    imageLighting: "bright", imagePngOptimize: false, palette: "auto", dither: "blue_noise", keyframe: 0, perceptual: true,
    flatAreas: false, packName: "Worker Test", namespace: "workertest", target: "latest",
  };
  const frames = makeFrames();
  self.onmessage({ data: { settings, jobs: [{ id: "clip", title: "clip", frames, thumbnail: null, sounds: [] }],
                           background: null, lang: "en" } });
  const result = await finished;
  settle = null;
  const logs = messages.filter((m) => m.type === "log").map((m) => m.key ? `${m.key} ${JSON.stringify(m.params ?? {})}` : m.text);
  return { result, logs, frames };
}

const ZIP = [0x50, 0x4b, 0x03, 0x04];
const isZip = (bytes) => !!bytes && bytes.length > 4 && ZIP.every((b, i) => bytes[i] === b);
const failures = [];
const allLogs = [];

// 1 回目: 画像モードあり → 2 つのアドオン。作り終えたらコマを手放している
const withImage = await build(true);
allLogs.push(...withImage.logs);
if (withImage.result.type !== "done") failures.push(`image mode on: the worker failed: ${withImage.result.text}`);
else {
  if (!isZip(withImage.result.addon)) failures.push("image mode on: no block-mode add-on");
  if (!isZip(withImage.result.imageAddon)) failures.push("image mode on: no image-mode add-on");
}
const imageFailed = withImage.logs.filter((line) => line.startsWith("web.image_failed"));
if (imageFailed.length) failures.push(`image mode on: image mode logged a failure: ${imageFailed.join(" | ")}`);
if (!withImage.frames.every((frame) => frame === null)) failures.push("image mode on: the frames were kept after the build");

// 2 回目 (同じ worker を使い回す): 画像モードなし → ブロックモードの 1 つだけ。コマは手放している (#174)
const blockOnly = await build(false);
allLogs.push(...blockOnly.logs);
if (blockOnly.result.type !== "done") failures.push(`image mode off: the worker failed: ${blockOnly.result.text}`);
else {
  if (!isZip(blockOnly.result.addon)) failures.push("image mode off: no block-mode add-on");
  if (blockOnly.result.imageAddon) failures.push("image mode off: an image-mode add-on was made");
}
if (!blockOnly.frames.every((frame) => frame === null)) failures.push("image mode off: the frames were kept after the build");

if (failures.length) {
  console.error(allLogs.join("\n"));
  console.error("FAIL:\n  " + failures.join("\n  "));
  process.exit(1);
}
console.log(`OK: block-mode ${withImage.result.addon.length} bytes, image-mode ${withImage.result.imageAddon.length} bytes; `
            + `block only ${blockOnly.result.addon.length} bytes; frames released after both builds`);
process.exit(0);
