// ブラウザ版の worker (web/worker.js) を、ブラウザと同じ Pyodide で Node の中で動かし、「画像モードのアドオンも作る」で
// ブロックモードと画像モードの 2 つのアドオンができることを確かめる (CI で実行)。
// v6.41.1 から、ブロックモードに写したコマを手放していたため、画像モードが毎回 'NoneType' object has no attribute
// 'to_bytes' で失敗し、ブロックモードの 1 ファイルしか出ていなかった。
// 使い方: node tests/js/worker_image_mode.mjs <scripts/build_web.py で作ったフォルダ> <web/worker.js>
import { loadPyodide } from "pyodide";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const [site, workerPath] = process.argv.slice(2);
const messages = [];
let settle;
const finished = new Promise((resolve) => { settle = resolve; });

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
  if (message.type === "done" || message.type === "error") settle(message);
};
(0, eval)(readFileSync(workerPath, "utf8"));

// 動く模様の 20 コマ (ブラウザ版と同じ PPM)
const width = 32, height = 18;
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
const settings = {
  width, height, fps: 10, duration: 0, mode: "screen", depth: 16, anamorphic: false, pairFlat: false, imageMode: true,
  imageLighting: "bright", imagePngOptimize: false, palette: "auto", dither: "blue_noise", keyframe: 0, perceptual: true,
  flatAreas: false, packName: "Worker Test", namespace: "workertest", target: "latest",
};
self.onmessage({ data: { settings, jobs: [{ id: "clip", title: "clip", frames, thumbnail: null, sounds: [] }],
                         background: null, lang: "en" } });
const result = await finished;

const logs = messages.filter((m) => m.type === "log").map((m) => m.key ? `${m.key} ${JSON.stringify(m.params ?? {})}` : m.text);
const failures = [];
if (result.type !== "done") failures.push(`the worker failed: ${result.text}`);
else {
  if (!result.addon || !result.addon.length) failures.push("no block-mode add-on");
  if (!result.imageAddon || !result.imageAddon.length) failures.push("no image-mode add-on");
}
const imageFailed = logs.filter((line) => line.startsWith("web.image_failed"));
if (imageFailed.length) failures.push(`image mode logged a failure: ${imageFailed.join(" | ")}`);
if (failures.length) {
  console.error(logs.join("\n"));
  console.error("FAIL:\n  " + failures.join("\n  "));
  process.exit(1);
}
console.log(`OK: block-mode ${result.addon.length} bytes, image-mode ${result.imageAddon.length} bytes`);
process.exit(0);
