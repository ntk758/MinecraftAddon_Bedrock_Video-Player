// web/subtitle_match.js の SubtitleMatch.attach を node で動かす (tests/test_web_subtitle_match.py から実行)。
// 使い方: node subtitle_match.mjs <subtitle_match.js> '<steps の JSON>'
//   steps: [{"videos": ["clip.mp4", ...], "subtitles": ["clip.srt", ...]}, ...] (1 回に一緒に選んだファイル)
// 出力: {"results": [attach の戻り値, ...], "videos": [[動画のファイル名, 付いた字幕のファイル名 | null], ...]}
import { pathToFileURL } from "node:url";

const [script, stepsJson] = process.argv.slice(2);
await import(pathToFileURL(script).href);
const videos = [];
const pending = [];
const results = [];
for (const step of JSON.parse(stepsJson)) {
  for (const name of step.videos ?? []) videos.push({ file: { name }, title: name.replace(/\.[^.]+$/, "") });
  results.push(globalThis.SubtitleMatch.attach(videos, (step.subtitles ?? []).map((name) => ({ name })), pending));
}
process.stdout.write(JSON.stringify({ results, videos: videos.map((v) => [v.file.name, v.subtitle?.name ?? null]) }));
