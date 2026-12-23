// web/worker.js の、アドオンが出来た後の部分 (deliver) を node で動かす (tests/test_web_worker.py から実行)。
// Pyodide は偽物: 段階ごとに、出来たバイト列を返すか、例外を投げる。
// 使い方: node web_worker.mjs <web のフォルダ> '<JSON>'
//   {settings, image: "ok"|"fails", world: "ok"|"fails"|"dies"}
// 出力: 画面に送ったもの [{type, ...}]。バイト列は文字にし、渡した (transfer) バッファーの数も入れる
import { readFileSync } from "node:fs";
import { join } from "node:path";
import vm from "node:vm";

const [web, optionsJson] = process.argv.slice(2);
const options = JSON.parse(optionsJson);
const posted = [];
const text = (value) => (value instanceof Uint8Array ? new TextDecoder().decode(value) : value);
const bytesProxy = (name) => ({ toJs: () => new TextEncoder().encode(name), destroy() { this.destroyed = true; } });

const pyodide = {
  FS: { mkdirTree() {}, writeFile() {}, readdir: () => [], unlink() {}, rmdir() {} },
  loadPackage: async () => {},
  toPy: (value) => value,
  globals: new Map(),
  runPython(code) {
    if (code.includes("mcworld.world_from_addon(")) {
      if (options.world === "fails") throw new Error("Traceback (most recent call last):\nMemoryError");
      if (options.world === "dies") throw Object.assign(new Error("memory access out of bounds"), { pyodide_fatal_error: true });
      return bytesProxy("WORLD");
    }
    return null;
  },
};
const context = {
  console, performance, TextEncoder, TextDecoder, Uint8Array, Map, Set, JSON, Math, Error, Object, String, Number, setTimeout,
  importScripts() {},
  loadPyodide: async () => pyodide,
  fetch: async () => ({ json: async () => [], arrayBuffer: async () => new ArrayBuffer(0) }),
  postMessage(message, transfer = []) {
    posted.push({ ...Object.fromEntries(Object.entries(message).map(([key, value]) => [key, text(value)])), moved: transfer.length });
  },
};
context.self = context;
vm.createContext(context);
vm.runInContext(readFileSync(join(web, "worker.js"), "utf8"), context, { filename: "worker.js" });
await new Promise((resolve) => setTimeout(resolve, 0));
posted.length = 0;
context.buildImageAddon = () => (options.image === "ok" ? new TextEncoder().encode("IMAGE") : null);
context.deliver(pyodide, options.settings, [], bytesProxy("ADDON"), ["preview"], ["skipped"]);
process.stdout.write(JSON.stringify(posted));
