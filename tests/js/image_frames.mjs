// web/image_frames.js の ImageFrames を node で動かす (tests/test_web_image_frames.py から実行)。canvas と動画はモック。
// 使い方: node image_frames.mjs <image_frames.js>   標準入力の JSON の問いに答え、結果を JSON で出力する
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

await import(pathToFileURL(process.argv[2]).href);
const ImageFrames = globalThis.ImageFrames;
const input = JSON.parse(readFileSync(0, "utf8"));
const output = { constants: { priority: ImageFrames.PRIORITY, tier: ImageFrames.TIER, width: ImageFrames.WIDTH,
                              fps: ImageFrames.FPS, snap: ImageFrames.SNAP } };
output.requestSize = (input.requestSize ?? []).map(([w, h]) => ImageFrames.requestSize(w, h));
output.scaleFor = (input.scaleFor ?? []).map(([plan, w, h]) => ImageFrames.scaleFor(plan, w, h));
output.planRequest = (input.planRequest ?? []).map(([durations, s, source]) => ImageFrames.planRequest(durations, s, source));
output.extract = [];
for (const job of input.extract ?? []) {
  const canvases = [];
  const sent = [];
  const seeks = [];
  const progress = [];
  const video = { videoWidth: job.source[0], videoHeight: job.source[1], duration: job.duration };
  const result = await ImageFrames.extract(video, job.plan, job.index, {
    length: job.length,
    seek: async (_, time) => { seeks.push(time); return time; },
    draw: (canvas) => { canvas.drawn++; },
    makeCanvas: (width, height) => { const c = { width, height, drawn: 0 }; canvases.push(c); return c; },
    toPng: async (canvas) => new Uint8Array([canvas.width % 256, canvas.height % 256, canvas.drawn]),
    send: (index, png) => sent.push([index, Array.from(png)]),
    onProgress: (done, total) => progress.push([done, total]),
    checkCancel: () => { if (job.cancelAt !== undefined && sent.length >= job.cancelAt) throw new Error("cancelled"); },
  }).catch((e) => ({ error: e.message }));
  output.extract.push({ result, canvases: canvases.map((c) => [c.width, c.height]), sent, seeks, progress });
}
process.stdout.write(JSON.stringify(output));
