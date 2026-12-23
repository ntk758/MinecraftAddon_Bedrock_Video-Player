// web/app.js の、設定を覚える部分 (saveSettings・restoreSettings・syncWorldFile) を node で動かす (tests/test_web_worker.py から実行)。
// 画面の部品は、値と選択肢だけの偽物。
// 使い方: node web_settings.mjs <web のフォルダ> '<手順の JSON 配列>'
//   {"set": ["target", "legacy"]}  選択肢を変える (change も起こす) / {"reload": true}  ページを読み込み直す
// 出力: 手順ごとの [{worldFile, disabled, saved}]
import { readFileSync } from "node:fs";
import { join } from "node:path";
import vm from "node:vm";

const [web, stepsJson] = process.argv.slice(2);
const app = readFileSync(join(web, "app.js"), "utf8");
const part = (from, to) => app.slice(app.indexOf(from), app.indexOf(to, app.indexOf(from)));
const code = [
  part("let chosenWorld", '$("target").addEventListener("change"'),
  part("const SETTINGS_KEY", "// 切り抜きの部品を置いていないサイトでは"),
  "restoreSettings(); syncWorldFile();",
].join("\n");
const storage = new Map();

function openPage() {
  const select = (value, options) => ({ tagName: "SELECT", type: "select-one", value, options: options.map((v) => ({ value: v })), disabled: false });
  const elements = {
    target: select("latest", ["latest", "legacy"]), worldFile: select("off", ["off", "cinema", "live", "none"]), worldLegacy: { hidden: true },
    duration: { tagName: "INPUT", value: "" },
  };
  const context = {
    $: (id) => elements[id] ?? null, JSON, Object, String, Boolean, durationEdited: false,
    localStorage: { getItem: (key) => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value) },
  };
  vm.createContext(context);
  vm.runInContext(readFileSync(join(web, "list_rules.js"), "utf8"), context);
  vm.runInContext(code, context);
  return { elements, context };
}

let page = openPage();
const seen = [];
for (const step of JSON.parse(stepsJson)) {
  if (step.reload) page = openPage();
  else {
    const [id, value] = step.set;
    page.elements[id].value = value;
    // ページでの順番: 出力先の change は syncWorldFile → saveSettings
    if (id === "target") vm.runInContext("syncWorldFile()", page.context);
    vm.runInContext("saveSettings()", page.context);
  }
  const { value, disabled } = page.elements.worldFile;
  seen.push({ worldFile: value, disabled, saved: JSON.parse(storage.get("bvp.settings") ?? "{}").worldFile ?? null });
}
process.stdout.write(JSON.stringify(seen));
