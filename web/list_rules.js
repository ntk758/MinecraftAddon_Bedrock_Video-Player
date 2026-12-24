// 動画の一覧に足すファイルの振り分けと、負荷の目安の数え方 (app.js が使う。tests/test_web_list_rules.py が Node で確かめる)。
"use strict";
(() => {
  /** 同じファイルか (名前・大きさ・更新日時がすべて同じ)。別のフォルダの同じ名前の動画は別のファイル。 */
  const sameFile = (a, b) => a.name === b.name && a.size === b.size && a.lastModified === b.lastModified;

  /**
   * existing: 一覧にあるファイル。incoming: 今回選んだファイル。
   * 返す値: {fresh: 足すファイル, duplicates: 一覧か今回の中に同じファイルがあって足さないもの}
   */
  function splitDuplicates(existing, incoming) {
    const fresh = [];
    const duplicates = [];
    for (const file of incoming) {
      if (existing.some((f) => sameFile(f, file)) || fresh.some((f) => sameFile(f, file))) duplicates.push(file);
      else fresh.push(file);
    }
    return { fresh, duplicates };
  }

  /** 1 秒に置くブロックの数 (立体は前後の 2 面)。幅・高さ・fps のどれかが正の数でなければ null (目安を出さない)。 */
  function blocksPerSecond({ width, height, fps, mode }) {
    if (![width, height, fps].every((n) => typeof n === "number" && Number.isFinite(n) && n > 0)) return null;
    return width * height * (mode === "screen" ? 1 : 2) * fps;
  }

  /** ダウンロードするファイルの名前 (拡張子なし)。英数字の無いパック名 (日本語だけなど) では、コマンドの接頭辞にする。 */
  function fileName(packName, namespace) {
    return packName.replace(/[^\w.-]+/g, "_").replace(/^[_.-]+|[_.-]+$/g, "") || namespace;
  }

  /**
   * パック名だけを変えて、接頭辞が既定のままか。別のパックになるが、接頭辞が同じアドオンを 1 つのワールドに 2 つ入れると
   * 片方が動かないので、接頭辞も変えるように知らせる (pack_builder.shares_default_prefix と同じ)。
   */
  function sharesDefaultPrefix(packName, namespace) {
    const name = packName.trim();
    return namespace === "badapple" && !["", "Block & Image Video Player", "Block Video Player"].includes(name);
  }

  /**
   * 作るワールドのファイル。古い版向け (legacy) のアドオンはチートを有効にして /scriptevent で操作し、会場も無いので、
   * チートなしのワールド (mcworld.py) に入れても操作できない。いつも "off" (#254)。
   */
  function worldFile(target, chosen) {
    return target === "legacy" ? "off" : chosen;
  }

  /** app/pack_metadata.py の文から、画面に出す版。プレリリースなら「-beta.1」も付ける (pack_metadata.release_text と同じ)。 */
  function versionText(source) {
    const version = /^PACK_VERSION\s*=\s*\((\d+),\s*(\d+),\s*(\d+)\)/m.exec(source);
    if (!version) return "";
    const pre = /^PRERELEASE\s*=\s*"([^"]*)"/m.exec(source)?.[1];
    return `v${version.slice(1, 4).join(".")}${pre ? `-${pre}` : ""}`;
  }

  globalThis.ListRules = { sameFile, splitDuplicates, blocksPerSecond, fileName, sharesDefaultPrefix, worldFile, versionText };
})();
