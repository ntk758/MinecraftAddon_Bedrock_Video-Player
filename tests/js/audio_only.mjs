// web/audio_only.js の AudioOnly を node で動かす (tests/test_web_audio_only.py から実行)。
// 使い方: node audio_only.mjs <audio_only.js> '<calls の JSON>'
//   calls: [["isAudio", ファイル], ["jobSettings", 設定, ジョブ], ...]。["STILL_FPS"] は値を返す
//   expandStill の戻り値は {frames: コマの数, same: すべて同じ PPM か, first: 最初のコマ} にして返す
// 出力: [戻り値, ...]
import { pathToFileURL } from "node:url";

const [script, callsJson] = process.argv.slice(2);
await import(pathToFileURL(script).href);
const audio = globalThis.AudioOnly;
const out = JSON.parse(callsJson).map(([name, ...args]) => {
  if (typeof audio[name] !== "function") return audio[name];
  const value = audio[name](...args);
  if (name !== "expandStill") return value;
  const frames = value.frames ?? [];
  return { frames: frames.length, same: frames.every((f) => f === frames[0]), first: frames[0] ?? null };
});
process.stdout.write(JSON.stringify(out));
