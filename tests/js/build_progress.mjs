// web/build_progress.js を node で動かす (tests/test_build_progress.py から実行)。
// 使い方: node build_progress.mjs <build_progress.js>   標準入力の JSON の問いに答え、結果を JSON で出力する
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

await import(pathToFileURL(process.argv[2]).href);
const BP = globalThis.BuildProgress;
const input = JSON.parse(readFileSync(0, "utf8"));
const METHODS = { drop_video: "dropVideo" };
const output = { constants: BP.constants };
output.cases = (input.cases ?? []).map((item) => {
  const progress = new BP.Tracker(item.stages, item.history, 0, item.videos ?? 1);
  const ticks = [];
  for (const [op, ...args] of item.ops) {
    if (op === "tick") ticks.push(progress.tick(args[0]));
    else progress[METHODS[op] ?? op](...args);
  }
  return { ticks, records: progress.records() };
});
output.minutes = (input.minutes ?? []).map(([seconds, previous]) => BP.shownMinutes(seconds, previous));
output.clean = (input.clean ?? []).map((given) => BP.cleanHistory(given));
output.add = (input.add ?? []).map(([history, records]) => BP.addRecords(history, records));
output.plan = (input.plan ?? []).map((args) => BP.webStages(...args));
output.measure = (input.measure ?? []).map(([name, bytes]) => BP[name](new Uint8Array(bytes)));
// 翻訳は、渡された表の {名前} を置き換えるだけ (web/i18n.js の t と同じ)
output.texts = (input.texts ?? []).map(([table, snapshot]) => BP.texts(
  (key, params = {}) => table[key].replace(/\{(\w+)\}/g, (_all, name) => String(params[name])), snapshot));
process.stdout.write(JSON.stringify(output));
