// web/url_fetch.js の画面の部分 (setup) を node で動かす (tests/test_web_url_fetch.py から実行)。DOM・fetch・I18n は偽物。
// 使い方: node url_fetch_ui.mjs <url_fetch.js>   標準入力: 「取得」を押すごとの応答の並び [{status, type, chunks}, ...]
//   出力: 押すごとに { said: 知らせの欄に文字を入れたときの [{text, role, live}], files: 取り込んだファイルの数 }
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

function element() {
  const attrs = new Map();
  const listeners = {};
  const log = [];
  let text = "";
  return {
    value: "", checked: false, disabled: false, log,
    addEventListener: (type, fn) => { (listeners[type] ||= []).push(fn); },
    fire: async (type) => { for (const fn of listeners[type] || []) await fn(); },
    setAttribute: (key, value) => { attrs.set(key, String(value)); },
    getAttribute: (key) => attrs.get(key) ?? null,
    toggleAttribute: (key, on) => { if (on) attrs.set(key, ""); else attrs.delete(key); },
    get textContent() { return text; },
    // 文字を入れた時点の役割を残す (読み上げは、その時点の role と aria-live で決まる)
    set textContent(value) {
      text = value;
      log.push({ text: value, role: attrs.get("role") ?? null, live: attrs.get("aria-live") ?? null });
    },
  };
}

const elements = { urlInput: element(), urlRights: element(), urlFetch: element(), urlStatus: element() };
// index.html の初めの属性
elements.urlStatus.setAttribute("role", "status");
elements.urlStatus.setAttribute("aria-live", "polite");
let ready = null;
globalThis.document = {
  getElementById: (id) => elements[id],
  addEventListener: (type, fn) => { if (type === "DOMContentLoaded") ready = fn; },
};
globalThis.I18n = { t: (key) => key };
await import(pathToFileURL(process.argv[2]).href);
let files = 0;
globalThis.UrlFetch.onFetched(() => { files += 1; });
ready();

const output = [];
for (const spec of JSON.parse(readFileSync(0, "utf8"))) {
  globalThis.fetch = async () => {
    const chunks = (spec.chunks || []).map((n) => new Uint8Array(n));
    let i = 0;
    const headers = new Map(spec.type ? [["content-type", spec.type]] : []);
    return {
      ok: spec.status >= 200 && spec.status < 300, status: spec.status,
      headers: { get: (key) => headers.get(key.toLowerCase()) ?? null },
      body: { getReader: () => ({
        read: async () => (i < chunks.length ? { done: false, value: chunks[i++] } : { done: true }),
        cancel: async () => {},
      }) },
    };
  };
  elements.urlStatus.log.length = 0;
  elements.urlInput.value = "https://example.com/clip.mp4";
  elements.urlRights.checked = true;
  const before = files;
  await elements.urlFetch.fire("click");
  output.push({ said: [...elements.urlStatus.log], files: files - before });
}
process.stdout.write(JSON.stringify(output));
