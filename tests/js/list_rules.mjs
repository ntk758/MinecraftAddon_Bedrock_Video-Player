// web/list_rules.js の ListRules を node で動かす (tests/test_web_list_rules.py から実行)。
// 使い方: node list_rules.mjs <list_rules.js> '<calls の JSON>'
//   calls: [["splitDuplicates", 一覧のファイル, 足すファイル], ["blocksPerSecond", 設定], ...]
//   ファイルは {name, size, lastModified}。splitDuplicates の戻り値は名前の並びにして返す
// 出力: [戻り値, ...]
import { pathToFileURL } from "node:url";

const [script, callsJson] = process.argv.slice(2);
await import(pathToFileURL(script).href);
const rules = globalThis.ListRules;
const out = JSON.parse(callsJson).map(([name, ...args]) => {
  const value = rules[name](...args);
  if (name !== "splitDuplicates") return value;
  return { fresh: value.fresh.map((f) => f.name), duplicates: value.duplicates.map((f) => f.name) };
});
process.stdout.write(JSON.stringify(out));
