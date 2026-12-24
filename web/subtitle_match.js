// 選んだ字幕のファイル (.srt・.vtt) を、同じ名前 (拡張子を除き、大文字小文字を問わない) の動画に付ける。
// ブラウザは動画の横のファイルを読めないので、一緒に (または前後して) 選んだものから合わせる。
// 合う動画がまだ無い字幕は pending に残し、後で同じ名前の動画が加わったときに付ける。
"use strict";
(() => {
  const isSubtitle = (file) => /\.(srt|vtt)$/i.test(file.name);
  const baseName = (name) => name.replace(/\.[^.]+$/, "").toLowerCase();

  /**
   * videos: 一覧の項目 ({file, title, subtitle}) の配列。字幕を付けた項目の subtitle を書き換える。
   * files: 今回選んだ字幕のファイル。pending: 合う動画を待っている字幕 (呼ぶ側が持ち続ける配列。中身を書き換える)。
   * 返す値: {attached: [[字幕のファイル名, 動画の題名], ...], waiting: [今回まだ合わなかった字幕のファイル名, ...]}
   */
  function attach(videos, files, pending) {
    // 同じ名前の .srt と .vtt を一緒に選んだら .srt を使う (後に見たほうが残るので、.vtt を先に見る)。Windows 版と同じ
    const isSrt = (file) => /\.srt$/i.test(file.name);
    for (const file of [...files].sort((a, b) => isSrt(a) - isSrt(b))) {
      // 同じ名前の字幕を待っていたら、新しいほうに替える
      const old = pending.findIndex((f) => baseName(f.name) === baseName(file.name));
      if (old >= 0) pending.splice(old, 1);
      pending.push(file);
    }
    const attached = [];
    for (let i = pending.length - 1; i >= 0; i--) {
      const file = pending[i];
      const targets = videos.filter((v) => v.file && !isSubtitle(v.file) && baseName(v.file.name) === baseName(file.name));
      if (targets.length === 0) continue;
      for (const v of targets) v.subtitle = file;
      attached.unshift(...targets.map((v) => [file.name, v.title]));
      pending.splice(i, 1);
    }
    const chosen = new Set(files.map((f) => f.name));
    return { attached, waiting: pending.filter((f) => chosen.has(f.name)).map((f) => f.name) };
  }

  globalThis.SubtitleMatch = { attach, isSubtitle };
})();
