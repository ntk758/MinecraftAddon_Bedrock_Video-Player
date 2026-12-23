// web/cutout.js の Cutout を node で動かす (tests/test_web_cutout.py から実行)。onnxruntime-web は形だけのモック。
// 使い方: node cutout.mjs <cutout.js>   標準入力の JSON の問いに答え、結果を JSON で出力する
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const input = JSON.parse(readFileSync(0, "utf8"));
globalThis.BVP_CONFIG = input.config ?? {};
await import(pathToFileURL(process.argv[2]).href);
const Cutout = globalThis.Cutout;
const output = { size: Cutout.SIZE, constants: Cutout.CONSTANTS, available: Cutout.available() };
const side = Cutout.SIZE;

/** 1 色で塗った side × side の RGBA。 */
function plain([r, g, b]) {
  const rgba = new Uint8ClampedArray(side * side * 4);
  for (let i = 0; i < rgba.length; i += 4) rgba.set([r, g, b, 255], i);
  return rgba;
}

/** 四角 [左, 上, 右, 下] (0〜1) の中が value、外が 0 の確からしさ。 */
function box([left, top, right, bottom], value = 1) {
  const map = new Float32Array(side * side);
  for (let y = Math.round(top * side); y < Math.round(bottom * side); y++) {
    map.fill(value, y * side + Math.round(left * side), y * side + Math.round(right * side));
  }
  return map;
}

function runtime(answers, log) {
  class Tensor {
    constructor(type, data, dims) { Object.assign(this, { type, data, dims }); }
    dispose() { log.disposed++; }
  }
  return {
    Tensor,
    env: { wasm: {} },
    InferenceSession: {
      create: async (model, options) => {
        log.sessions.push([model, options]);
        if (log.failures > 0) { log.failures--; throw new Error("no wasm"); }
        return {
          inputNames: ["picture"], outputNames: ["alphas"],
          run: async (feeds) => {
            const { type, data, dims } = feeds.picture;
            log.runs.push({ type, dims, first: [data[0], data[side * side], data[2 * side * side]] });
            return { alphas: new Tensor("float32", answers[Math.min(log.runs.length, answers.length) - 1], [1, 1, side, side]) };
          },
        };
      },
    },
  };
}

output.tracks = [];
for (const track of input.tracks ?? []) {
  const log = { sessions: [], runs: [], scripts: [], disposed: 0, failures: track.failures ?? 0 };
  const ort = runtime(track.answers.map((a) => box(a.box, a.value)), log);
  const loader = Cutout.loader({
    base: "https://example.test/tool/cutout/",
    loadScript: async (url) => { log.scripts.push(url); if (track.noScript) throw new Error("404"); globalThis.ort = ort; },
  });
  const result = { masks: [], errors: [] };
  for (let attempt = 0; attempt < (track.attempts ?? 1); attempt++) {
    try {
      const run = Cutout.track(await loader(), track.width, track.height);
      for (const colour of track.colours) result.masks.push(Array.from(await run.add(plain(colour))));
      result.summary = run.summary();
    } catch (e) {
      result.errors.push(e.message);
    }
  }
  delete globalThis.ort;
  output.tracks.push({ ...result, log, wasm: ort.env.wasm });
}
process.stdout.write(JSON.stringify(output));
