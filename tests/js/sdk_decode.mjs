// SDK の VideoDecoder で復元した盤面を JSON で書く (tests/test_sdk.py が、Python の復号と照らす)。
// 使い方: node tests/js/sdk_decode.mjs <frames.js か .json>
import { readFileSync } from "node:fs";
import { VideoDecoder } from "../../packages/minecraft-video-engine/index.js";

const text = readFileSync(process.argv[2], "utf8");
const data = JSON.parse(text.slice(text.indexOf("{"), text.lastIndexOf("}") + 1));
const video = new VideoDecoder(data);
const frames = [];
const blocks = [];
for (let f = 0; f < video.frameCount; f++) {
  frames.push(Array.from(video.decode(f)));
  blocks.push([video.blockAt(0, 0, 0), video.blockAt(video.width - 1, video.height - 1, video.depth - 1)]);
}
// 行き先がばらばらのシークでも同じ
const seeks = new VideoDecoder(data);
const seekMismatches = [];
for (let i = 0; i < video.frameCount; i++) {
  const f = (i * 7 + 3) % video.frameCount;
  if (seeks.decode(f).some((level, p) => level !== frames[f][p])) seekMismatches.push(f);
}
// 途中でやめた仕事の後も壊れない
const job = seeks.decodeJob(video.frameCount - 1);
for (let i = 0; i < 3; i++) job.next();
job.return();
const afterCancel = Array.from(seeks.decode(1)).every((level, p) => level === frames[1][p]);
process.stdout.write(JSON.stringify({
  size: [video.width, video.height, video.depth], fps: video.fps, duration: video.duration, at: video.frameAt(0.25),
  frames, blocks, seekMismatches, afterCancel,
}));
