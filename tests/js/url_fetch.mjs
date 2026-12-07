// web/url_fetch.js の UrlFetch を node で動かす (tests/test_web_url_fetch.py から実行)。ネットワークは使わない (偽の fetch)。
// 使い方: node url_fetch.mjs <url_fetch.js>   標準入力の JSON の問いに答え、結果を JSON で出力する
//   { validate: [文字, ...], fetch: [{ url, response: {status, type, length, chunks, throws, cutAfter, cutName}, maxBytes }] }
//   cutAfter: その数のかたまりを読んだあと、読み取りが例外を出す (cutName が "AbortError" なら止めた、無ければ切れた)
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

await import(pathToFileURL(process.argv[2]).href);
const UrlFetch = globalThis.UrlFetch;
const input = JSON.parse(readFileSync(0, "utf8"));

function fakeFetch(spec, seen) {
  return async (url, options) => {
    seen.push({ url, credentials: options && options.credentials, redirect: options && options.redirect });
    if (spec.throws) throw new TypeError("Failed to fetch");
    const chunks = (spec.chunks || []).map((n) => new Uint8Array(n));
    let i = 0;
    const headers = new Map();
    if (spec.type) headers.set("content-type", spec.type);
    if (spec.length != null) headers.set("content-length", String(spec.length));
    return {
      ok: spec.status >= 200 && spec.status < 300, status: spec.status,
      headers: { get: (k) => headers.get(k.toLowerCase()) ?? null },
      body: { getReader: () => ({
        read: async () => {
          if (spec.cutAfter != null && i >= spec.cutAfter) {
            // ブラウザは、途中で切れると TypeError、止めると AbortError (DOMException) を出す
            throw spec.cutName === "AbortError" ? new DOMException("The operation was aborted.", "AbortError")
              : new TypeError("network error");
          }
          return i < chunks.length ? { done: false, value: chunks[i++] } : { done: true };
        },
        cancel: async () => { i = chunks.length; },
      }) },
    };
  };
}

const output = { validate: [], fetch: [] };
for (const text of input.validate) {
  try { output.validate.push({ ok: UrlFetch.validate(text) }); } catch (e) { output.validate.push({ key: e.key }); }
}
for (const job of input.fetch) {
  const seen = [];
  const progress = [];
  try {
    const file = await UrlFetch.fetchVideo(job.url, { fetchImpl: fakeFetch(job.response, seen), maxBytes: job.maxBytes,
      onProgress: (done, total) => progress.push([done, total]), now: () => new Date(Date.UTC(2026, 11, 7, 1, 2, 3)) });
    output.fetch.push({ name: file.name, size: file.size, type: file.type, progress, seen });
  } catch (e) {
    output.fetch.push({ key: e.key, name: e.name, seen });
  }
}
output.canFetch = (input.canFetch || []).map(([url, rights]) => UrlFetch.canFetch(url, rights));
process.stdout.write(JSON.stringify(output));
