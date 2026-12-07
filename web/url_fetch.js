// Block & Image Video Player Web Converter: 動画のファイルを直接指す URL から取り込む (スクリーンシステムの Phase 5、案 A)
// ブラウザは、取得先のサーバーが許可した場合 (CORS) しかほかのサイトのファイルを読めない。読めなければ「保存してから
// 選んでください」と知らせる。取得したファイルはブラウザの中だけに置き、ファイルを選んだときと同じく app.js の addFiles に渡す。
// 毎回「この動画を使う権利があることを自分で確かめた」のチェックを求める。資格情報 (クッキー) は送らない。
"use strict";

(() => {
  const ALLOWED = ["https:", "http:"];
  const MAX_URL_LENGTH = 2048;
  // ブラウザ版にはファイルの大きさの上限が無いので、Windows 版 (url_import.MAX_BYTES) と同じ 2 GiB にする
  const MAX_BYTES = 2 * 1024 ** 3;
  const TYPES = { "video/mp4": "mp4", "video/webm": "webm", "video/quicktime": "mov", "video/x-matroska": "mkv",
                  "video/ogg": "ogv", "video/x-msvideo": "avi", "video/mpeg": "mpg" };
  const SUFFIXES = ["mp4", "m4v", "webm", "mov", "mkv", "ogv", "avi", "mpg", "mpeg"];

  function fail(key) {
    const error = new Error(key);
    error.key = key;
    return error;
  }

  /** http / https の URL だけを通す (前後の空白は取る)。空白・制御文字・2048 字を超えるもの・ホスト無しは断る。 */
  function validate(text) {
    const url = typeof text === "string" ? text.trim() : "";
    if (!url || url.length > MAX_URL_LENGTH || /[\s\u0000-\u001f\u007f]/.test(url)) throw fail("web.url_bad");
    let parsed;
    try {
      parsed = new URL(url);
    } catch (e) {
      throw fail("web.url_bad");
    }
    if (!ALLOWED.includes(parsed.protocol) || !parsed.hostname) throw fail("web.url_bad");
    return url;
  }

  /** 「取得」を押せるか: URL が入っていて、権利のチェックが入っているとき。 */
  function canFetch(url, rights) {
    return Boolean(rights) && Boolean(String(url || "").trim());
  }

  function extension(type, url) {
    const kind = String(type || "").split(";")[0].trim().toLowerCase();
    if (TYPES[kind]) return TYPES[kind];
    const match = /\.([a-z0-9]+)$/i.exec(new URL(url).pathname);
    const suffix = match ? match[1].toLowerCase() : "";
    return SUFFIXES.includes(suffix) ? suffix : "bin";
  }

  function stamp(date) {
    const p = (n) => String(n).padStart(2, "0");
    return `${date.getUTCFullYear()}${p(date.getUTCMonth() + 1)}${p(date.getUTCDate())}_` +
           `${p(date.getUTCHours())}${p(date.getUTCMinutes())}${p(date.getUTCSeconds())}`;
  }

  /**
   * URL のファイルを取得して File (名前は download_<時刻>.<拡張子>) にする。失敗は key 付きの Error:
   * web.url_bad・web.url_cors (読ませてもらえない・つながらない)・web.url_failed (HTTP の失敗)・web.url_not_video
   * (ページや文字のファイル)・web.url_too_big。
   */
  async function fetchVideo(text, options = {}) {
    const url = validate(text);
    const maxBytes = options.maxBytes || MAX_BYTES;
    const fetchImpl = options.fetchImpl || ((...args) => fetch(...args));
    let response;
    try {
      response = await fetchImpl(url, { credentials: "omit", redirect: "follow", signal: options.signal });
    } catch (e) {
      if (e && e.name === "AbortError") throw e;
      throw fail("web.url_cors");
    }
    if (!response.ok) throw fail("web.url_failed");
    const type = response.headers.get("content-type") || "";
    if (/^(text\/|application\/(json|xhtml|xml))/i.test(type)) throw fail("web.url_not_video");
    const length = Number(response.headers.get("content-length"));
    const total = Number.isFinite(length) && length > 0 ? length : null;
    if (total !== null && total > maxBytes) throw fail("web.url_too_big");
    const reader = response.body.getReader();
    const parts = [];
    let done = 0;
    for (;;) {
      let chunk;
      try {
        chunk = await reader.read();
      } catch (e) {
        // 読んでいる途中で切れた (ブラウザは TypeError を出す)。止めたときはそのまま
        if (e && e.name === "AbortError") throw e;
        throw fail("web.url_failed");
      }
      const { done: finished, value } = chunk;
      if (finished) break;
      done += value.byteLength;
      if (done > maxBytes) {
        await reader.cancel();
        throw fail("web.url_too_big");
      }
      parts.push(value);
      if (options.onProgress) options.onProgress(done, total);
    }
    const kind = String(type).split(";")[0].trim() || "application/octet-stream";
    const name = `download_${stamp(options.now ? options.now() : new Date())}.${extension(type, url)}`;
    return new File(parts, name, { type: kind });
  }

  let onFetched = null;

  function setup() {
    const $ = (id) => document.getElementById(id);
    const t = (key, params) => I18n.t(key, params);
    const input = $("urlInput");
    const rights = $("urlRights");
    const button = $("urlFetch");
    const status = $("urlStatus");
    let busy = false;
    const update = () => { button.disabled = busy || !canFetch(input.value, rights.checked); };
    // 失敗は role="alert" ですぐ読み上げ、取得中の知らせは status のまま。役割は文字を入れる前に変える
    const say = (text, isError) => {
      status.setAttribute("role", isError ? "alert" : "status");
      status.setAttribute("aria-live", isError ? "assertive" : "polite");
      status.textContent = text;
      status.toggleAttribute("data-error", Boolean(isError));
    };
    input.addEventListener("input", update);
    rights.addEventListener("change", update);
    button.addEventListener("click", async () => {
      if (busy || !canFetch(input.value, rights.checked)) return;
      busy = true;
      update();
      say(t("web.url_fetching", { done: "0.0" }));
      try {
        const file = await fetchVideo(input.value, {
          onProgress: (n) => say(t("web.url_fetching", { done: (n / 2 ** 20).toFixed(1) })),
        });
        say("");
        input.value = "";
        rights.checked = false;
        if (onFetched) await onFetched(file);
      } catch (e) {
        say(t(e.key || "web.url_failed"), true);
      } finally {
        busy = false;
        update();
      }
    });
    update();
  }

  if (typeof document !== "undefined") document.addEventListener("DOMContentLoaded", setup);

  globalThis.UrlFetch = {
    MAX_BYTES, validate, canFetch, fetchVideo,
    /** 取得し終えたときに呼ぶ関数 (File を受け取る)。 */
    onFetched(callback) { onFetched = callback; },
  };
})();
