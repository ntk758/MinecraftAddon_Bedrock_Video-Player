// Block & Image Video Player Web Converter (main thread)
// 動画のコマ (<video> + canvas) と音声 (WebAudio → WAV) をブラウザで取り出し、変換とアドオンの組み立ては
// worker.js の Pyodide (ブラウザの中の Python) で、Windows 版と同じ convert.py / pack_builder.py を動かして行う。
"use strict";

const AUDIO_CHUNK_SECONDS = 10; // pack_builder.AUDIO_CHUNK_SECONDS と同じ
// 画像モードの音声の区切り (convert_image_mode.py の --audio-chunk-seconds の既定と同じ)。シーク・再開は区切りの頭へそろえるので、
// ブロックモードの 10 秒を使うと最大 5 秒ずれ、10 秒より短い動画ではどこへシークしても頭に戻っていた
const IMAGE_AUDIO_CHUNK_SECONDS = 4;
// 音声は Windows 版と同じ Ogg Vorbis (44.1 kHz ステレオ、ffmpeg の libvorbis の既定と同じ品質 3) にする。
// エンコードは web/ogg-worker.js (web/vendor/wasm-media-encoders を使う) が行う。使えなければ WAV にする
const OGG_RATE = 44100;
const OGG_QUALITY = 3;
const AUDIO_RATE = 22050; // WAV にするとき (OGG のエンコーダーを使えないとき) は大きいので 22.05 kHz モノラル
const THUMB_SIZE = 256;
// 画像モードのアドオン (別ファイル) のファイル名・コマンドの接頭辞の末尾 (video_player_gui.py の IMAGE_MODE_SUFFIX・
// IMAGE_NAMESPACE_SUFFIX と同じ)
const IMAGE_MODE_SUFFIX = "_image";
const IMAGE_NAMESPACE_SUFFIX = "_img";
let lastImageUrl = null;
let lastWorldUrl = null;
// 画質プリセット: キー -> [幅, 高さ, fps] (Windows 版の QUALITY_PRESETS と同じ。tests/test_web_i18n.py で確かめる)
const QUALITY_PRESETS = {
  mobile: [64, 36, 10], light: [64, 64, 20], standard: [96, 96, 10], high: [128, 128, 10],
  detail: [128, 128, 5], ultra: [256, 256, 5], extreme: [512, 512, 2],
};
// コマのデータがこれより大きくなりそうなら注意を出す (MB)。ブラウザのタブが使えるメモリと、Pyodide (32bit の
// WebAssembly) に同じデータを写すことを考えて決めた目安
const MEMORY_WARNING_MB = 1000;
// これより大きくなりそうなら作らない (MB)。コマは画面・worker・Pyodide のメモリに写るので、ここを超えると 32bit の
// WebAssembly のメモリ (4 GB) に入らず、worker が黙って止まる (#174)
const MEMORY_LIMIT_MB = 1500;
// 動画を開くとき・1 コマへシークするときに、これだけ待っても終わらなければ止める (ms)。途中で切れた mp4 などで、
// 何も出さずに止まったままになっていた (#170・#179)
const METADATA_TIMEOUT_MS = 30000;
const SEEK_TIMEOUT_MS = 15000;
// 映像の終わりの見分け: 表示されたコマの時刻が、シークした時刻よりこれ以上前のまま最後まで進まなければ、映像はそこで
// 終わっている (ファイルの長さより短い)。足りない所を最後のコマで埋めずに、そこまでにする (#170)
const VIDEO_END_TOLERANCE = 0.5;
// worker からこれだけ何も来なければ、止まっているかもしれないと知らせる (ms)
const WORKER_SILENT_MS = 90000;
// 動画 ID の長さ (mvcodec/limits.py の MAX_ID_LENGTH と DEFAULT_ID_LENGTH と同じ)
const MAX_ID_LENGTH = 64;
const DEFAULT_ID_LENGTH = 48;

const $ = (id) => document.getElementById(id);
const t = (key, params) => I18n.t(key, params); // 翻訳 (web/i18n.js、locales/*.json)
const videos = []; // { file, url, id, title, width, height, duration, vox }
const isVox = (file) => /\.vox$/i.test(file.name);
// 画像は 1 コマの動画にする (再生が終わってもブロックはそのまま残るので、止まったブロックアートになる)
const isImage = (file) => /^image\//.test(file.type) || /\.(png|jpe?g|webp|gif|bmp|avif)$/i.test(file.name);
// 字幕 (.srt・.vtt)。同じ名前の動画に付ける (web/subtitle_match.js)。合う動画がまだ無い字幕は、後で動画が加わるまで待つ
const isSubtitle = (file) => SubtitleMatch.isSubtitle(file);
const waitingSubtitles = [];

/** 選んだ字幕のファイルを、同じ名前の動画に付けてログに出す (前に選んで待っていた字幕も)。 */
function attachSubtitles(files) {
  const { attached, waiting } = SubtitleMatch.attach(videos, files, waitingSubtitles);
  for (const [name, title] of attached) log(t("web.subtitle_added", { name, title }));
  for (const name of waiting) log(t("web.subtitle_unmatched", { name }));
}
let worker = null;
let lastDownloadUrl = null;
// 作っている間 (動画の一覧は変えられない)・中止を押した
let building = false;
let cancelRequested = false;
let workerBusy = false;
let lastWorkerMessage = 0;
let silentWarned = false;

/** 中止を押したときの例外 (作るのをやめる)。 */
class BuildCancelled extends Error {}

function checkCancel() {
  if (cancelRequested) throw new BuildCancelled(t("web.cancelled"));
}

function log(text) {
  const el = $("log");
  el.textContent += text + "\n";
  el.scrollTop = el.scrollHeight;
}

// ---- 作っている間の進み具合: 数えた量をここで集め、％と残り時間は web/build_progress.js が計算し、表示は web/ui.js の UI.progress
const PROGRESS_KEY = "bvp.progress_history";
let progress = null; // {s, items, extra, tracker, timer}
// Python (worker) の読み込み。コマの取り出しと同時に進む
const python = { since: 0, ready: false };
const progressClock = () => performance.now() / 1000;

/** 前に作ったときの、段階ごとの時間 (この端末のブラウザの中だけに置く。動画の名前は入れない)。読めなければ null。 */
function progressHistory() {
  try { return JSON.parse(localStorage.getItem(PROGRESS_KEY) || "null"); } catch (e) { return null; }
}

/** 進み具合の処理を呼ぶ。失敗しても作るのは止めず、進み具合だけをやめて、理由をログに出す。 */
function withProgress(action) {
  if (!progress) return;
  try {
    action(progress);
  } catch (e) {
    clearInterval(progress.timer);
    progress = null;
    UI.progress(null);
    log(t("progress.unavailable", { error: e.message || String(e) }));
  }
}

function progressItem(v, s, n) {
  const base = { id: v.id, video: n + 1, seconds: v.duration == null ? durationLimit(s) : ClipEdit.range(v, durationLimit(s)).length };
  if (v.mmd) {
    const height = Math.min(s.height, Mmd.heightLimit(s.anamorphic, v.mmd.extreme));
    return { ...base, kind: "mmd", seconds: null, size: `h${height}`, cells: Math.round(height ** 3 / 2) };
  }
  if (v.vox) return { ...base, kind: "vox", seconds: null };
  if (v.image) return { ...base, kind: "image", seconds: null };
  return { ...base, kind: AudioOnly.isAudioOnlyItem(v, s) ? "audio" : "video", source: `${v.width}x${v.height}` };
}

function startProgress(s) {
  clearInterval(progress?.timer);
  progress = { s, items: videos.map((v, n) => progressItem(v, s, n)), extra: { python: !python.ready }, tracker: null, timer: 0 };
  withProgress((p) => {
    if (backgroundFile(s)) p.extra.background = { seconds: null };
    p.tracker = new BuildProgress.Tracker(BuildProgress.webStages(p.items, s, p.extra), progressHistory(), progressClock(), videos.length);
    if (!python.ready) p.tracker.background("python", python.since);
    p.timer = setInterval(showProgress, 1000);
    // 踊りの長さと .vox のコマ数は、作るのを待たせずに調べる
    for (const [n, v] of videos.entries()) {
      const file = v.mmd ? v.mmd.motion : v.vox ? v.file : null;
      if (file) file.arrayBuffer().then((data) => measureProgress(p, p.items[n], new Uint8Array(data))).catch(() => {});
    }
  });
  showProgress();
}

function measureProgress(owner, item, bytes) {
  if (progress !== owner) return;
  if (item.kind === "vox") {
    Object.assign(item, BuildProgress.voxInfo(bytes));
  } else {
    const seconds = BuildProgress.vmdSeconds(bytes);
    item.seconds = seconds === null ? null : Math.min(seconds, durationLimit(owner.s));
  }
  replanProgress();
}

/** 分かった長さ・大きさを、まだ始まっていない段階に入れる。 */
function replanProgress() {
  withProgress((p) => {
    for (const { id, units, key, default: rate } of BuildProgress.webStages(p.items, p.s, p.extra)) p.tracker.update(id, { units, key, default: rate });
  });
}

/** 段階 stage が done まで済んだ (0 なら始まった)。全体 total は、分かるときだけ。 */
function noteProgress(stage, done = 0, total = null) {
  withProgress(({ tracker }) => {
    if (!done) tracker.begin(stage, progressClock());
    if (done || total) tracker.report(stage, done, total, progressClock());
  });
}

/** 作れなかった 1 本を、残りの段階から外す。 */
function dropProgress(id) {
  withProgress((p) => {
    const item = p.items.find((o) => o.id === id);
    if (!item) return;
    p.items = p.items.filter((o) => o !== item);
    p.tracker.dropVideo(item.video, progressClock());
    replanProgress();
  });
}

function showProgress() {
  withProgress(({ tracker }) => UI.progress(tracker.tick(progressClock())));
}

/** 作り終えた ("finish")・失敗か中止で止めた ("stop")。終わった段階の時間を、次の見込みのために覚える。 */
function endProgress(how) {
  withProgress((p) => {
    clearInterval(p.timer);
    p.tracker[how](progressClock());
    showProgress();
    progress = null;
    try {
      localStorage.setItem(PROGRESS_KEY, JSON.stringify(BuildProgress.addRecords(progressHistory(), p.tracker.records())));
    } catch (e) { /* 保存できないブラウザ (プライベートモードなど) では覚えない */ }
  });
}

function safeId(name, used, limit = DEFAULT_ID_LENGTH) {
  let base = name.replace(/\.[^.]+$/, "").toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/^_+|_+$/g, "") || "video";
  if (/^[0-9]/.test(base)) base = "v_" + base;
  // 長いファイル名は切る (アドオンのスクリプトが長い ID を保存から読み戻せなかった。#186・#199)
  base = base.slice(0, limit).replace(/_+$/, "") || "video";
  let id = base;
  for (let n = 2; used.has(id); n++) id = `${base}_${n}`;
  used.add(id);
  return id;
}

function loadVideoElement(url, name = "") {
  return new Promise((resolve, reject) => {
    // 読み込みが終わらない (細工した mp4 など) ときは、待ち続けずに知らせる (#179)
    const timer = setTimeout(() => {
      video.removeAttribute("src");
      reject(new Error(t("web.cannot_open_timeout", { name })));
    }, METADATA_TIMEOUT_MS);
    const done = (value) => { clearTimeout(timer); resolve(value); };
    const fail = (error) => { clearTimeout(timer); reject(error); };
    const video = document.createElement("video");
    video.muted = true;
    video.preload = "auto";
    video.playsInline = true;
    video.src = url;
    video.onloadedmetadata = () => {
      if (Number.isFinite(video.duration)) { done(video); return; }
      // MediaRecorder の WebM (カメラの録画) は長さが入っていない (Infinity)。最後へ飛ぶと本当の長さが分かる
      video.ontimeupdate = () => {
        video.ontimeupdate = null;
        if (!Number.isFinite(video.duration)) { fail(new Error(t("web.cannot_open", { name }))); return; }
        video.onseeked = () => done(video);
        video.currentTime = 0;
      };
      video.currentTime = 1e101;
    };
    video.onerror = () => fail(new Error(t("web.cannot_open", { name })));
  });
}

async function addFiles(fileList) {
  // 作っている間は一覧を変えない (足した動画は今のアドオンに入らず、外しても作るのは止まらなかった。#188)
  if (building) { UI.toast(t("web.busy_locked"), "file"); return; }
  const hadVideo = videos.some(hasPicture);
  const before = videos.length;
  const used = new Set(videos.map((v) => v.id));
  const subtitleFiles = Array.from(fileList).filter(isSubtitle);
  // 同じファイルをもう一度選んでも足さない (「一覧に追加しました: 1」と出るのに一覧が増えず、分かりにくかった)
  const { fresh, duplicates } = ListRules.splitDuplicates(videos.map((v) => v.file).filter(Boolean),
                                                          Array.from(fileList).filter((f) => !isSubtitle(f)));
  // 開けないファイルは知らせる (処理ログに書くだけで、画面には何も出ていなかった。v6.43.0 の総合テスト)
  const unreadable = [];
  for (const file of fresh) {
    if (isVox(file)) {
      // MagicaVoxel の立体アニメ: 大きさ・コマ数は .vox のまま (設定は FPS とパレットだけを使う)
      const header = new Uint8Array(await file.slice(0, 4).arrayBuffer());
      if (String.fromCharCode(...header) !== "VOX ") { log(t("web.not_vox", { name: file.name })); unreadable.push(file.name); continue; }
      videos.push({ file, id: safeId(file.name, used), title: file.name.replace(/\.[^.]+$/, ""), vox: true });
      continue;
    }
    if (isImage(file)) {
      try {
        const bitmap = await createImageBitmap(file);
        videos.push({ file, id: safeId(file.name, used), title: file.name.replace(/\.[^.]+$/, ""), image: bitmap,
                      width: bitmap.width, height: bitmap.height });
      } catch (e) {
        log(t("web.cannot_open", { name: file.name }));
        unreadable.push(file.name);
      }
      continue;
    }
    const url = URL.createObjectURL(file);
    try {
      const el = await loadVideoElement(url, file.name);
      const item = { file, url, id: safeId(file.name, used), title: file.name.replace(/\.[^.]+$/, ""),
                     width: el.videoWidth, height: el.videoHeight, duration: el.duration };
      // 音声 (mp3・wav・ogg など。映像の無いファイルも) は、音声だけの項目にする (web/audio_only.js)
      if (AudioOnly.isAudio(file) || !(el.videoWidth > 0)) Object.assign(item, { audio: true, width: 0, height: 0 });
      videos.push(item);
    } catch (e) {
      log(e.message);
      unreadable.push(file.name);
    }
  }
  attachSubtitles(subtitleFiles);
  renderList();
  fillDuration();
  if (videos.length > before) UI.toast(t("web.toast_added", { count: videos.length - before }), "file");
  if (duplicates.length) UI.toast(t("web.toast_duplicate", { names: duplicates.map((f) => f.name).join(", ") }), "file");
  if (unreadable.length) UI.toast(t("web.toast_unreadable", { names: unreadable.join(", ") }), "error");
  // 最初の動画を足したら、その縦横比に合わせる (Windows 版のはじめてガイドと同じく黒帯を出さない)
  if (!hadVideo && videos.some(hasPicture)) fitAspect();
}

/** 縦横比に使える絵がある項目か (.vox・MMD と音声は絵の縦横比を持たない)。 */
function hasPicture(v) {
  return !v.vox && !v.audio && v.width > 0 && v.height > 0;
}

// 変換する長さ: 動画を追加したら、一番長い動画の終わりの秒数を入れる (利用者が書き換えた値はそのまま)。
// 空なら最後まで変換する (Windows 版の GUI と同じ)
let durationEdited = false;

function longestVideo() {
  return Math.max(0, ...videos.filter((v) => !v.vox && Number.isFinite(v.duration)).map((v) => v.duration));
}

function fillDuration() {
  if (durationEdited) return;
  const longest = longestVideo();
  $("duration").value = longest > 0 ? String(Math.ceil(longest * 10) / 10) : "";
  updateLoadHint();
}

/** 変換する秒数の上限。空・0 以下なら上限なし (最後まで)。 */
function durationLimit(s) {
  return s.duration > 0 ? s.duration : Infinity;
}

// 一覧はカード (サムネイル・名前・大きさ・ID・外すボタン) で見せる。カードの見た目は web/ui.js の UI.fileCard
function renderList() {
  const list = $("videoList");
  list.innerHTML = "";
  for (const v of videos) {
    const input = document.createElement("input");
    input.value = v.id;
    input.title = t("web.video_id");
    input.onchange = () => { v.id = safeId(input.value, new Set(videos.filter((o) => o !== v).map((o) => o.id)), MAX_ID_LENGTH); input.value = v.id; };
    input.disabled = building;
    // 長さのあるもの (動画・音声) は編集できる (web/timeline.js)
    const onEdit = Number.isFinite(v.duration) && !v.vox ? () => toggleEditor(v) : null;
    list.append(UI.fileCard(v, input, () => removeVideo(v), onEdit));
  }
  Timeline.sync(videos, building);
  $("build").disabled = videos.length === 0 || building;
  updateLoadHint();
}

/** 一覧から外す (作り終えたアドオンには関係しない)。作っている間は外さない (#188)。 */
function removeVideo(v) {
  if (building) { UI.toast(t("web.busy_locked"), "file"); renderList(); return; }
  const index = videos.indexOf(v);
  if (index < 0) return;
  videos.splice(index, 1);
  renderList();
  fillDuration();
  // 最後の 1 本を外したら、前に作ったアドオンの結果とプレビューも消す (一覧が空なのに残っていた。v6.43.0 の総合テスト)
  if (videos.length === 0) {
    UI.clearBuild();
    Preview.hide();
  }
}

// GUI の「動画の縦横比に合わせる」と同じ: 長い辺をそのままに、短い辺を縦横比に合わせる (偶数にそろえる)
function fitAspect(longSide = Math.max(Number($("width").value), Number($("height").value))) {
  const v = videos.find(hasPicture);
  if (!v) return;
  let w, h;
  if (v.width >= v.height) { w = longSide; h = Math.max(2, Math.round((longSide * v.height) / v.width / 2) * 2); }
  else { h = longSide; w = Math.max(2, Math.round((longSide * v.width) / v.height / 2) * 2); }
  $("width").value = w;
  $("height").value = h;
  updateLoadHint();
}

function settings() {
  return {
    width: Number($("width").value), height: Number($("height").value), fps: Number($("fps").value),
    duration: $("duration").value.trim() === "" ? 0 : Number($("duration").value), mode: $("mode").value, depth: Number($("depth").value),
    anamorphic: $("anamorphic").checked, pairFlat: $("pairFlat").checked, imageMode: $("imageMode").checked,
    imageLighting: $("imageLighting").value, imagePngOptimize: $("imagePngOptimize").checked,
    imageFullSize: $("imageFullSize").checked, imageBothTiers: $("imageBothTiers").checked,
    worldFile: ListRules.worldFile($("target").value, $("worldFile").value),
    palette: $("palette").value, dither: $("dither").value,
    keyframe: Math.max(0, Math.round(Number($("keyframe").value) || 0)), perceptual: $("perceptual").checked,
    flatAreas: $("flatAreas").checked,
    packName: $("packName").value.trim() || "Block & Image Video Player",
    namespace: ($("namespace").value.trim().toLowerCase().replace(/[^a-z0-9_]/g, "") || "badapple"),
    // 出力先の Minecraft (legacy_target.py の TARGETS)。legacy は Script API 1.x で、チートを有効にして /scriptevent で操作する
    target: $("target").value === "legacy" ? "legacy" : "latest",
    // 動画も音声だけ入れる (web/audio_only.js)。覚えない (オンのまま忘れると、映像の無いアドオンができる)
    audioOnly: $("audioOnly").checked,
  };
}

// GUI の負荷の目安と同じ考え方: 画面全体が変わったとき 1 秒に置くブロック数
function updateLoadHint() {
  const s = settings();
  // 範囲の外の値・使えない値 (幅が負、FPS が 0 など) があれば、作るボタンを押せなくして、その欄の名前を出す。
  // 前は欄が赤くなるだけで、目安は「-0 blocks/s」になり、作ってから失敗していた (v6.43.0 の総合テスト)
  const blocks = ListRules.blocksPerSecond(s);
  let invalid = invalidFields();
  if (!invalid.length && blocks === null) {
    invalid = ["width", "height", "fps"].filter((id) => !(Number($(id).value) > 0)).map((id) => fieldLabel($(id)));
  }
  $("build").disabled = videos.length === 0 || building || invalid.length > 0;
  if (invalid.length) {
    $("loadHint").textContent = t("web.invalid_settings", { fields: invalid.join(", ") });
    $("loadHint").dataset.state = "error";
    UI.refresh?.();
    return;
  }
  delete $("loadHint").dataset.state;
  const level = t(blocks > 160000 ? "load.heavy" : blocks > 60000 ? "load.medium" : "load.light");
  let hint = t("web.load_estimate", { blocks: blocks.toLocaleString(I18n.language), level });
  // ブラウザ版は取り出したコマ (1 コマ 幅×高さ×3 バイト) をすべてメモリに持つので、長い動画では注意を出す
  const mb = frameMemoryMb(s);
  if (mb >= MEMORY_WARNING_MB) hint += "\n" + t("web.memory_warning", { mb: mb.toLocaleString(I18n.language) });
  $("loadHint").textContent = hint;
  // 設定の要約 (web/ui.js) も直す。プリセット・縦横比を合わせるボタンは入力の event を出さないので、要約の高さが
  // 前の値のままだった (#206)
  UI.refresh?.();
}

function toggleEditor(v) {
  if (Timeline.isOpen(v)) { Timeline.close(); return; }
  Timeline.show(v);
  for (const o of videos) UI.showEdits(o);
}

/** 編集の画面が使う動画。requestVideoFrameCallback が届き、iPhone でも描けるように、ページに (見えない大きさで) 置く。 */
async function openHiddenVideo(v) {
  const video = await loadVideoElement(v.url, v.title);
  video.className = "frame-source";
  document.body.append(video);
  return video;
}

// 編集の画面に出す字幕のファイルを worker で読む (番号 → 待っている関数)
const subtitleWaiters = new Map();
let subtitleRequest = 0;

async function readSubtitles(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  return new Promise((resolve, reject) => {
    const request = ++subtitleRequest;
    subtitleWaiters.set(request, (msg) => (msg.error ? reject(new Error(msg.error)) : resolve(msg.cues)));
    startWorker().postMessage({ type: "readSubtitles", request, name: file.name, bytes });
  });
}

function subtitlesRead(msg) {
  subtitleWaiters.get(msg.request)?.(msg);
  subtitleWaiters.delete(msg.request);
}

/** worker が止まったとき: 字幕を待っている画面に、読めなかったことを伝える。 */
function subtitlesLost(error) {
  for (const request of [...subtitleWaiters.keys()]) subtitlesRead({ request, error });
}

/** 作る前に見積もるコマのデータの大きさ (MB)。 */
function frameMemoryMb(s) {
  // 音声だけの項目は 1 fps の止まった絵として数える (web/audio_only.js)
  // 人物の切り抜きは、コマごとに範囲 (1 画素 1 バイト) も持つ
  return Math.round((AudioOnly.frameCount(videos, s) * s.width * s.height * (s.mode === "person" ? 4 : 3)) / 1e6);
}

function drawLetterboxed(ctx, source, srcW, srcH, w, h, fit = "contain") {
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, w, h);
  const at = ClipEdit.placement(srcW, srcH, w, h, fit);
  ctx.drawImage(source, at.x, at.y, at.width, at.height);
}

/**
 * time 秒へシークして、表示されたコマの時刻 (秒。分からなければ null) を返す。SEEK_TIMEOUT_MS 待っても終わらなければ
 * 止める (途中で切れた mp4 は、切れた所より後へのシークが終わらず、何も出さずに止まっていた。#170)。
 */
function seek(video, time) {
  return new Promise((resolve, reject) => {
    let frameTime = null;
    let seeked = false;
    let finished = false;
    const finish = (error) => {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      clearTimeout(frameTimer);
      if (error) reject(error);
      else resolve(frameTime);
    };
    const timer = setTimeout(() => finish(new Error(t("web.seek_stalled", { time: time.toFixed(1) }))), SEEK_TIMEOUT_MS);
    let frameTimer = null;
    // 表示されたコマの時刻 (requestVideoFrameCallback。ページに置いた <video> だけで届く)。届かなくても 1 秒で進む
    if (video.requestVideoFrameCallback) {
      video.requestVideoFrameCallback((_now, metadata) => {
        frameTime = metadata.mediaTime;
        if (seeked) finish();
      });
    }
    video.onseeked = () => {
      seeked = true;
      if (frameTime !== null || !video.requestVideoFrameCallback) finish();
      else frameTimer = setTimeout(() => finish(), 1000);
    };
    video.onerror = () => finish(new Error(t("web.seek_stalled", { time: time.toFixed(1) })));
    video.currentTime = time;
  });
}

/** canvas の絵を PPM (P6) にする (convert.py が Pillow で読める一番簡単な形式)。 */
function canvasToPpm(ctx, width, height) {
  const header = new TextEncoder().encode(`P6\n${width} ${height}\n255\n`);
  const rgba = ctx.getImageData(0, 0, width, height).data;
  const ppm = new Uint8Array(header.length + width * height * 3);
  ppm.set(header);
  for (let p = 0, q = header.length; p < rgba.length; p += 4) {
    ppm[q++] = rgba[p];
    ppm[q++] = rgba[p + 1];
    ppm[q++] = rgba[p + 2];
  }
  return ppm;
}

function imageToPpm(bitmap, width, height) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  drawLetterboxed(ctx, bitmap, bitmap.width, bitmap.height, width, height);
  return canvasToPpm(ctx, width, height);
}

// 音声だけの項目の絵 (タイトルカード): 暗い地に ♪ と曲名。ゲームでは止まった絵として音声の長さだけ出る
function titleCard(title, width, height) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  // 地は 1 色 (グラデーションはブロックの色に減らすとディザリングのざらつきになる)
  ctx.fillStyle = "#1f2347";
  ctx.fillRect(0, 0, width, height);
  const unit = Math.min(width, height);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "#a9c1ff";
  ctx.font = `${Math.max(6, Math.round(unit * 0.42))}px sans-serif`;
  ctx.fillText("\u266A", width / 2, height * 0.4);
  // 曲名は幅に収まるまで小さくし、それでも長ければ後ろを「…」にする
  ctx.fillStyle = "#ffffff";
  let size = Math.max(6, Math.round(unit * 0.16));
  const fits = (text) => ctx.measureText(text).width <= width * 0.92;
  for (; size > 6; size--) {
    ctx.font = `bold ${size}px sans-serif`;
    if (fits(title)) break;
  }
  ctx.font = `bold ${size}px sans-serif`;
  let text = title;
  while (text.length > 1 && !fits(text)) text = text.slice(0, -2) + "\u2026";
  ctx.fillText(text, width / 2, height * 0.8);
  return canvas;
}

async function thumbnailPng(source, srcW, srcH) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = THUMB_SIZE;
  drawLetterboxed(canvas.getContext("2d"), source, srcW, srcH, THUMB_SIZE, THUMB_SIZE);
  return new Uint8Array(await (await new Promise((r) => canvas.toBlob(r, "image/png"))).arrayBuffer());
}

// 動画のコマを PPM (P6) にして返す (convert.py が Pillow で読める一番簡単な形式)
async function extractFrames(v, s, onProgress) {
  const video = await loadVideoElement(v.url);
  // 表示されたコマの時刻を知るため、ページに (見えない大きさで) 置く (requestVideoFrameCallback が届くように)
  video.className = "frame-source";
  document.body.append(video);
  try {
    return await extractFramesFrom(video, v, s, onProgress);
  } finally {
    video.remove();
  }
}

// 人物の切り抜きのモデル (web/cutout.js)。使うときに 1 度だけ読む
const loadCutout = Cutout.loader();

/** 人物の切り抜きを始める。add は、コマに描くのと同じ置き方の絵から人物の範囲を返し、finish は見つかり具合を確かめる。 */
async function startCutout(s) {
  log("  " + t("web.cutout_loading"));
  let model;
  try {
    model = await loadCutout();
  } catch (e) {
    throw new Error(t("web.cutout_failed", { error: e.message || String(e) }));
  }
  const ctx = Cutout.picture(s.width, s.height);
  const track = Cutout.track(model, s.width, s.height);
  return {
    add: (source, width, height, fit) => {
      drawLetterboxed(ctx, source, width, height, s.width, s.height, fit);
      return track.add(ctx.getImageData(0, 0, Cutout.SIZE, Cutout.SIZE).data);
    },
    finish: () => {
      const { frames, empty } = track.summary();
      if (empty === frames) throw new Error(t("web.cutout_none"));
      if (empty) log("  " + t("web.cutout_some", { percent: Math.max(1, Math.round((100 * empty) / frames)) }));
    },
  };
}

async function extractFramesFrom(video, v, s, onProgress) {
  const canvas = document.createElement("canvas");
  canvas.width = s.width;
  canvas.height = s.height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  // 編集 (web/clip_edit.js) で切り出した所だけを取り出す。編集していなければ最初から
  const clip = ClipEdit.range(v, durationLimit(s));
  const fit = ClipEdit.fitOf(v);
  let length = Math.min(clip.length, video.duration - clip.start);
  const count = Math.max(1, Math.floor(length * s.fps));
  const header = new TextEncoder().encode(`P6\n${s.width} ${s.height}\n255\n`);
  const frames = [];
  const cutout = s.mode === "person" ? await startCutout(s) : null;
  const masks = cutout ? [] : null;
  // 表示されたコマの時刻。最後に進んだ時刻と、そのコマのままになった最初のコマの番号
  let lastFrameTime = -1;
  let stuckFrom = -1;
  for (let i = 0; i < count; i++) {
    checkCancel();
    const target = Math.min(video.duration - 0.001, clip.start + i / s.fps + 0.001);
    const frameTime = await seek(video, target);
    if (frameTime !== null) {
      if (frameTime > lastFrameTime + 1e-3) { lastFrameTime = frameTime; stuckFrom = -1; }
      else if (stuckFrom < 0 && target - frameTime > VIDEO_END_TOLERANCE) stuckFrom = i;
    }
    drawLetterboxed(ctx, video, video.videoWidth, video.videoHeight, s.width, s.height, fit);
    const rgba = ctx.getImageData(0, 0, s.width, s.height).data;
    const ppm = new Uint8Array(header.length + s.width * s.height * 3);
    ppm.set(header);
    for (let p = 0, q = header.length; p < rgba.length; p += 4) {
      ppm[q++] = rgba[p];
      ppm[q++] = rgba[p + 1];
      ppm[q++] = rgba[p + 2];
    }
    frames.push(ppm);
    if (cutout) masks.push(await cutout.add(video, video.videoWidth, video.videoHeight, fit));
    if (i % 10 === 9) onProgress(i + 1, count);
  }
  if (stuckFrom > 0) {
    // 最後まで同じコマのまま: 映像はファイルの長さより前に終わっている (途中で切れた動画か、音声の方が長い動画)。
    // 以前は最後のコマを繰り返して長さを埋め、何も知らせなかった (#170)
    // 最後の本当のコマ (時刻 lastFrameTime) までを残す。止まったと分かった所 (stuckFrom) までには、最後のコマを
    // 繰り返したコマ (VIDEO_END_TOLERANCE 秒分) も入っている
    frames.length = Math.max(1, Math.min(stuckFrom, Math.floor((lastFrameTime - clip.start) * s.fps + 1e-6) + 1));
    length = Math.min(length, frames.length / s.fps);
    log("  " + t("web.video_short", { readable: length.toFixed(1), duration: video.duration.toFixed(1) }));
  }
  if (cutout) {
    masks.length = frames.length;
    cutout.finish();
  }
  // サムネイル (最初の動画のものがパックのアイコンになる): 使う所の 1 秒目か中ほど
  await seek(video, clip.start + Math.min(1, ClipEdit.range(v).length / 2));
  const thumbCanvas = document.createElement("canvas");
  thumbCanvas.width = thumbCanvas.height = THUMB_SIZE;
  drawLetterboxed(thumbCanvas.getContext("2d"), video, video.videoWidth, video.videoHeight, THUMB_SIZE, THUMB_SIZE);
  const thumbnail = new Uint8Array(await (await new Promise((r) => thumbCanvas.toBlob(r, "image/png"))).arrayBuffer());
  return { frames, masks, thumbnail, length };
}

function wavBytes(samples, rate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (offset, s) => { for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i)); };
  text(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVE");
  text(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  text(36, "data"); view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const x = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true);
  }
  return new Uint8Array(buffer);
}

/**
 * 動画ファイルの音声をデコードする。まず動画ファイルを丸ごと渡し、失敗したら (iPhone の Safari / Chrome は MP4・MOV
 * の動画ファイルを読めない) AAC の音声トラックだけを取り出して (mp4audio.js) もう一度デコードする。
 */
async function decodeVideoAudio(file) {
  const context = new AudioContext();
  try {
    try {
      return await context.decodeAudioData(await file.arrayBuffer());
    } catch (e) {
      const adts = await Mp4Audio.extractAdts(file).catch(() => null);
      if (!adts || adts.length === 0) throw e;
      log("  " + t("web.audio_aac"));
      return await context.decodeAudioData(adts.buffer.slice(adts.byteOffset, adts.byteOffset + adts.length));
    }
  } finally {
    // iPhone は同時に作れる AudioContext の数に限りがあるので、動画ごとに閉じる
    context.close().catch(() => {});
  }
}

/** decoded の from 秒からを AUDIO_RATE のモノラルにする。OfflineAudioContext が使えない・失敗したときは、平均を取って間引く。 */
async function toMono(decoded, seconds, from) {
  const frames = Math.ceil(seconds * AUDIO_RATE);
  try {
    const offline = new OfflineAudioContext(1, frames, AUDIO_RATE);
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start(0, from);
    return (await offline.startRendering()).getChannelData(0);
  } catch (e) {
    const channels = [];
    for (let c = 0; c < decoded.numberOfChannels; c++) channels.push(decoded.getChannelData(c));
    const ratio = decoded.sampleRate / AUDIO_RATE;
    const skip = Math.round(from * decoded.sampleRate);
    const mono = new Float32Array(frames);
    for (let i = 0; i < frames; i++) {
      const first = skip + Math.floor(i * ratio);
      const to = Math.min(decoded.length, Math.max(first + 1, skip + Math.floor((i + 1) * ratio)));
      let sum = 0;
      for (const data of channels) for (let k = first; k < to; k++) sum += data[k];
      mono[i] = to > first ? sum / ((to - first) * channels.length) : 0;
    }
    return mono;
  }
}

let oggWorker = null;
let oggWarned = false;

/** 左右の音を、別のスレッド (web/ogg-worker.js) で AUDIO_CHUNK_SECONDS ごとの OGG にする。 */
function encodeOgg(left, right, chunkSeconds = AUDIO_CHUNK_SECONDS) {
  if (!oggWorker) oggWorker = new Worker("ogg-worker.js");
  return new Promise((resolve, reject) => {
    oggWorker.onmessage = (event) => (event.data.error ? reject(new Error(event.data.error)) : resolve(event.data.chunks));
    oggWorker.onerror = (event) => { event.preventDefault(); oggWorker = null; reject(new Error(event.message || "ogg-worker.js")); };
    oggWorker.postMessage({ left, right, rate: OGG_RATE, quality: OGG_QUALITY, chunkSeconds },
      [left.buffer, right.buffer]);
  });
}

/** decoded の from 秒からを OGG_RATE のステレオ (モノラルの音声は左右に同じ音) にする。 */
async function toStereo(decoded, seconds, from) {
  const offline = new OfflineAudioContext(2, Math.max(1, Math.ceil(seconds * OGG_RATE)), OGG_RATE);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start(0, from);
  const rendered = await offline.startRendering();
  // Worker に渡すと元の配列は使えなくなるので、写したものを渡す
  return [rendered.getChannelData(0).slice(), rendered.getChannelData(1).slice()];
}

// 音声を AUDIO_CHUNK_SECONDS ごとの OGG (使えなければ 22.05 kHz モノラルの WAV) にする (音声が無ければ [])。
// imageChunks なら、画像モード用に IMAGE_AUDIO_CHUNK_SECONDS ごとの OGG も作って v.imageSounds に入れる (OGG を作れなければ作らない)
async function extractAudio(v, length, imageChunks = false) {
  try {
    const decoded = await decodeVideoAudio(v.file);
    const { start: from } = ClipEdit.range(v);
    const seconds = Math.min(decoded.duration - from, length);
    if (seconds <= 0) return []; // 切り出した所には音が無い (音声が映像より短い)
    try {
      const [left, right] = await toStereo(decoded, seconds, from);
      if (imageChunks) {
        try {
          v.imageSounds = await encodeOgg(left.slice(), right.slice(), IMAGE_AUDIO_CHUNK_SECONDS);
        } catch (e) { v.imageSounds = null; }
      }
      return await encodeOgg(left, right);
    } catch (e) {
      if (!oggWarned) log("  " + t("web.audio_wav_fallback", { error: e.message || e }));
      oggWarned = true;
    }
    const mono = await toMono(decoded, seconds, from);
    const chunks = [];
    const step = AUDIO_CHUNK_SECONDS * AUDIO_RATE;
    for (let start = 0, index = 0; start < mono.length; start += step, index++) {
      chunks.push([index, "wav", wavBytes(mono.subarray(start, Math.min(mono.length, start + step)), AUDIO_RATE)]);
    }
    return chunks;
  } catch (e) {
    // 音声の無い動画は decodeAudioData が EncodingError で失敗する (メッセージは「Unable to decode audio data」など)
    log("  " + (e && e.name === "EncodingError" ? t("web.no_audio_track") : t("web.no_audio", { error: e.message || e })));
    return [];
  }
}

// 高画質の画像モードの予算 (worker の imagePlan の返事) を待つ関数
let imagePlanWaiter = null;

function askImagePlan(w, request) {
  return new Promise((resolve) => {
    imagePlanWaiter = resolve;
    w.postMessage({ type: "planImage", request });
  });
}

/**
 * 高画質の画像モード (web/image_frames.js、P1-5): Windows 版と同じ予算の大きさでコマを取り直し、PNG で worker に送る。
 * 取り直すのは動画だけ (画像・音声だけ・.vox・MMD は今まで通り)。予算を決められなければ、今まで通りのコマで作る。
 * 返すのは予算 (s.imagePlan にする) か null。取り直した動画の job に imageFrames ({count, scale}) を付ける。
 */
async function extractImageFrames(w, s, jobs) {
  const targets = [];
  for (const job of jobs) {
    const v = videos.find((o) => o.id === job.id);
    if (v && !v.vox && !v.mmd && !v.image && !job.still && job.frames.length > 1) targets.push({ job, v });
  }
  if (!targets.length) return null;
  const sourceSize = [targets[0].v.width, targets[0].v.height];
  const durations = targets.map(({ job }) => job.frames.length / s.fps);
  if (!python.ready) noteProgress("python");
  const reply = await askImagePlan(w, ImageFrames.planRequest(durations, s, sourceSize));
  if (!reply.plan || !reply.plan.fits) {
    log("  " + t("web.image_failed", { error: reply.error || "budget" }));
    withProgress((p) => { p.s = { ...s, imageFullSize: false }; });
    replanProgress();
    return null;
  }
  const plan = reply.plan;
  withProgress((p) => { p.extra.imagePlan = plan; });
  replanProgress();
  for (const [, width, height] of plan.sizes) log(t("web.image_plan", { width, height, fps: plan.fps }));
  for (const [n, { job, v }] of targets.entries()) {
    checkCancel();
    log("  " + t("web.image_extracting", { index: n + 1, total: targets.length, title: v.title }));
    noteProgress(`${v.id}:image_frames`);
    const video = await loadVideoElement(v.url);
    video.className = "frame-source";
    document.body.append(video);
    try {
      const io = {
        length: durations[n], start: ClipEdit.range(v).start, seek, checkCancel,
        draw: (canvas, source) => drawLetterboxed(canvas.getContext("2d"), source, source.videoWidth, source.videoHeight,
                                                  canvas.width, canvas.height, ClipEdit.fitOf(v)),
        makeCanvas: (width, height) => Object.assign(document.createElement("canvas"), { width, height }),
        toPng: async (canvas) => new Uint8Array(await (await new Promise((r) => canvas.toBlob(r, "image/png"))).arrayBuffer()),
        send: (index, png) => w.postMessage({ type: "imageFrame", id: job.id, index, png: png.buffer }, [png.buffer]),
        onProgress: (done, total) => noteProgress(`${v.id}:image_frames`, done, total),
      };
      job.imageFrames = await ImageFrames.extract(video, plan, n, io);
    } finally {
      video.remove();
    }
  }
  return plan;
}

function startWorker() {
  if (worker) return worker;
  worker = new Worker("worker.js");
  Object.assign(python, { since: progressClock(), ready: false });
  worker.onerror = (event) => {
    event.preventDefault();
    workerLost(event.message || "worker.js");
  };
  worker.onmessageerror = () => workerLost("message");
  worker.onmessage = (event) => {
    lastWorkerMessage = Date.now();
    const msg = event.data;
    // worker の文はキーで受け取ってここで翻訳する (Python の出力はそのまま)
    if (msg.key === "web.ready") {
      python.ready = true;
      withProgress(({ tracker }) => tracker.end("python", progressClock()));
    }
    if (msg.type === "log") { UI.workerLog(msg); log(msg.key ? (msg.indent || "") + t(msg.key, msg.params) : msg.text); }
    else if (msg.type === "progress") noteProgress(msg.stage, msg.done, msg.total);
    else if (msg.type === "dropped") dropProgress(msg.id);
    else if (msg.type === "file") {
      const { type, kind, bytes, ...rest } = msg;
      Object.assign(built, { [kind]: bytes }, rest);
    } else if (msg.type === "done") { finish(); if (msg.restart) restartWorker(); }
    else if (msg.type === "error") { stopped(msg.text, msg.text); if (msg.restart) restartWorker(); }
    else if (msg.type === "imagePlan" && imagePlanWaiter) { imagePlanWaiter(msg); imagePlanWaiter = null; }
    else if (msg.type === "subtitles") subtitlesRead(msg);
  };
  return worker;
}

/** worker を止めて起動し直し、Python を読み込んでおく (次に作るとき待たないように)。 */
function restartWorker() {
  worker?.terminate();
  worker = null;
  startWorker();
}

// 今回できたファイル: {addon, previews, skipped, imageAddon, world}。worker から、出来た順に届く
let built = {};

/** 作る途中で止まった。アドオンが届いた後 (画像モードのアドオンやワールドの途中) なら、失敗にせず、届いた分で終える (#256)。 */
function stopped(error, reason) {
  if (built.addon) {
    log(t("web.rest_stopped", { error }));
    finish();
  } else failed(reason);
}

/** worker が落ちた (読み込めない・メモリが足りない) ときは、黙って止まったままにしない (#172)。次に作るときは新しく起動する。 */
function workerLost(error) {
  worker?.terminate();
  worker = null;
  if (building) stopped(error, t("web.worker_crashed", { error }));
  else UI.engine("error");
  subtitlesLost(error);
}

function finish() {
  const msg = built;
  const blob = new Blob([msg.addon], { type: "application/octet-stream" });
  if (lastDownloadUrl) URL.revokeObjectURL(lastDownloadUrl);
  lastDownloadUrl = URL.createObjectURL(blob);
  const link = $("download");
  link.href = lastDownloadUrl;
  const s = buildSettings || settings();
  // 旧版向けはファイル名で分かるようにする (パック名は変えないので、取り込み直すと同じパックとして置き換わる)
  link.download = `${ListRules.fileName(s.packName, s.namespace)}${s.target === "legacy" ? "-mc1.21.80" : ""}.mcaddon`;
  link.hidden = false;
  if (msg.imageAddon) {
    // 画像モードのアドオンは別ファイルなので、別のダウンロードのリンクを出す
    const imageBlob = new Blob([msg.imageAddon], { type: "application/octet-stream" });
    if (lastImageUrl) URL.revokeObjectURL(lastImageUrl);
    lastImageUrl = URL.createObjectURL(imageBlob);
    const imageLink = $("imageDownload");
    imageLink.href = lastImageUrl;
    imageLink.download = `${ListRules.fileName(s.packName, s.namespace)}${IMAGE_MODE_SUFFIX}.mcaddon`;
    imageLink.hidden = false;
    log(t("web.image_done", { size: (imageBlob.size / 1024).toFixed(0) }));
    log("  " + t("web.image_howto", { ns: s.namespace + IMAGE_NAMESPACE_SUFFIX }));
  }
  if (msg.world) {
    const worldBlob = new Blob([msg.world], { type: "application/octet-stream" });
    if (lastWorldUrl) URL.revokeObjectURL(lastWorldUrl);
    lastWorldUrl = URL.createObjectURL(worldBlob);
    const worldLink = $("worldDownload");
    worldLink.href = lastWorldUrl;
    worldLink.download = link.download.replace(/\.mcaddon$/, ".mcworld");
    worldLink.hidden = false;
    log(t("build.world_done", { output: worldLink.download }));
  }
  endProgress("finish");
  endBuild();
  log(t("web.done", { size: (blob.size / 1024).toFixed(0) }));
  if (msg.skipped && msg.skipped.length) {
    // 作れなかった動画は飛ばした (1 本の失敗で、ほかの動画を捨てていた。#204)
    log(t("web.skipped_summary", { count: msg.skipped.length, titles: msg.skipped.map((item) => item.title).join(", ") }));
  }
  UI.buildDone({ name: link.download, size: blob.size, imageName: msg.imageAddon ? $("imageDownload").download : "",
                 imageSize: msg.imageAddon ? msg.imageAddon.byteLength : 0,
                 worldName: msg.world ? $("worldDownload").download : "", worldSize: msg.world ? msg.world.byteLength : 0 });
  window.lastResult = msg; // テスト用
  if (msg.previews && msg.previews.length) {
    // プレビューが出せなくてもアドオンはできている (ダウンロードはそのまま)
    Preview.show(msg.previews, videos, (v) => ClipEdit.range(v, durationLimit(buildSettings))).catch((e) => log(t("web.preview_failed", { error: e?.message || String(e) })));
  }
  if (lastBuild) {
    Usage.event("build-done");
    Usage.event(`build-kind-${lastBuild.kind}`);
    Usage.event(`build-lang-${lastBuild.lang}`);
    lastBuild = null;
  }
}

/**
 * Python のトレースバックを、最後の 1 行 (例外の文) にする。全文はログに残す (画面の赤い枠に Python の中身を
 * そのまま出していた。#173)。argparse の範囲の外の値 (SystemExit) は、ログの上の行に理由がある。
 */
function errorSummary(text) {
  const value = String(text ?? "");
  if (!/Traceback \(most recent call last\)/.test(value)) return value;
  const lines = value.split("\n").map((line) => line.trim()).filter(Boolean);
  const last = lines[lines.length - 1] || value;
  if (/^SystemExit\b/.test(last)) return t("web.invalid_settings_python");
  return last.replace(/^[A-Za-z_.]*(Error|Exception): /, "");
}

function failed(text) {
  const summary = errorSummary(text);
  if (summary !== String(text)) log(String(text));
  log(t("web.error", { error: summary }));
  endProgress("stop");
  UI.buildFailed(summary);
  // 作る前の失敗でも、前に作ったときのプレビューを残さない (出来上がったように見えた。#236)
  Preview.hide();
  endBuild();
  if (lastBuild) Usage.event("build-error");
  lastBuild = null;
}

/** 作り終えた・止めた: 一覧と設定を元どおり変えられるようにする。 */
function endBuild() {
  building = false;
  workerBusy = false;
  cancelRequested = false;
  $("build").disabled = videos.length === 0;
  $("files").disabled = false;
  $("cancelBuild").hidden = true;
  renderList();
}

/** 中止: 取り出している途中なら次のコマで止め、worker で変換している途中なら worker を止めて起動し直す (#188)。 */
function cancelBuild() {
  if (!building) return;
  cancelRequested = true;
  $("cancelBuild").disabled = true;
  if (workerBusy && worker) {
    subtitlesLost(t("web.cancelled"));
    failed(t("web.cancelled"));
    restartWorker();
  }
}

/** 入力欄の名前 (画面に出ているラベル)。 */
function fieldLabel(el) {
  return el.closest("label")?.querySelector(".field-label")?.textContent.trim() || el.id;
}

/** 入力欄の値が範囲 (min・max) の外なら、その欄の名前の一覧。作り始める前に断る (#173)。 */
function invalidFields() {
  const names = [];
  for (const el of document.querySelectorAll(".studio input[type=number], .studio input[type=text][pattern]")) {
    if (el.disabled || el.closest("[hidden]") || el.checkValidity()) continue;
    names.push(fieldLabel(el));
  }
  return names;
}

// 利用数で数える、作成中のアドオンの種類と画面の言語 (完成・失敗したときに送る)
let lastBuild = null;

// だまし絵の背景の映像のコマ: 後ろの壁の大きさは人物を変換するまで分からないので、長い辺 256 で取り出し、
// Python (convert.py --fit cover) で後ろの壁の大きさに切り取る
const BACKGROUND_LONG_SIDE = 256;

/** だまし絵の背景に使う映像のファイル。使わないときは null。 */
function backgroundFile(s) {
  const file = $("stageBackground").files[0];
  return s.anamorphic && file && videos.some((v) => v.vox || s.mode !== "screen") ? file : null;
}

async function extractBackground(s) {
  const file = backgroundFile(s);
  if (!file) return null;
  noteProgress("bg:frames");
  log(t("web.background", { name: file.name }));
  const url = URL.createObjectURL(file);
  const el = await loadVideoElement(url, file.name);
  const scale = BACKGROUND_LONG_SIDE / Math.max(el.videoWidth, el.videoHeight);
  // 背景の映像は平面 (人物の切り抜きのモードでも、背景からは切り抜かない)
  const size = { ...s, mode: "screen", width: Math.max(2, Math.round(el.videoWidth * scale)), height: Math.max(2, Math.round(el.videoHeight * scale)) };
  const v = { file, url, duration: el.duration };
  const { frames, length } = await extractFrames(v, size, (done, total) => noteProgress("bg:frames", done, total));
  log("  " + t("web.frames", { count: frames.length }));
  withProgress((p) => { p.extra.background = { seconds: length, frames: frames.length }; });
  replanProgress();
  noteProgress("bg:audio");
  const sounds = await extractAudio(v, length);
  URL.revokeObjectURL(url);
  return { title: file.name.replace(/\.[^.]+$/, ""), frames, sounds };
}

// コマンドの名前空間として予約されている接頭辞 (Windows 版・pack_builder.RESERVED_NAMESPACES と同じ)。/minecraft:setup は登録できない
const RESERVED_NAMESPACES = ["minecraft"];
// コマンドの接頭辞の長さの上限 (mvcodec/limits.py の MAX_NAMESPACE_LENGTH と同じ)。画像モードだけのときは組み立てで
// 見ておらず、250 文字の名前空間でパックを作っていた (#186)
const MAX_NAMESPACE_LENGTH = 32;
// 作り始めたときの設定。完成の表示 (ファイル名・コマンドの接頭辞) は、作っている途中に書き換えた入力欄ではなくこれを使う
let buildSettings = null;

async function build() {
  const s = settings();
  if (RESERVED_NAMESPACES.includes(s.namespace)) {
    failed(t("error.namespace"));
    return;
  }
  if (s.namespace.length > MAX_NAMESPACE_LENGTH) {
    failed(t("error.namespace_too_long", { max: MAX_NAMESPACE_LENGTH }));
    return;
  }
  // 範囲の外の値は、コマを取り出す前に断る (取り出した後の Python で止まるか、そのまま使われていた。#173)
  const invalid = invalidFields();
  if (invalid.length) {
    failed(t("web.invalid_settings", { fields: invalid.join(", ") }));
    return;
  }
  const mb = frameMemoryMb(s);
  if (mb > MEMORY_LIMIT_MB) {
    failed(t("web.memory_limit", { mb: mb.toLocaleString(I18n.language), limit: MEMORY_LIMIT_MB.toLocaleString(I18n.language) }));
    return;
  }
  buildSettings = s;
  building = true;
  built = {};
  cancelRequested = false;
  workerBusy = false;
  $("files").disabled = true;
  $("cancelBuild").hidden = false;
  $("cancelBuild").disabled = false;
  renderList();
  $("build").disabled = true;
  $("download").hidden = true;
  $("imageDownload").hidden = true;
  $("worldDownload").hidden = true;
  Preview.hide();
  $("log").textContent = "";
  UI.buildStart();
  const w = startWorker();
  startProgress(s);
  lastBuild = { kind: Usage.kindOf(s, videos.some((v) => v.vox), videos.some((v) => !v.vox)), lang: I18n.language };
  Usage.event("build-start");
  const background = await extractBackground(s);
  const jobs = [];
  const skipped = [];
  for (const [n, v] of videos.entries()) {
    if (v.mmd) {
      // MMD: モデルのフォルダのファイルと踊りを渡し、worker が Python (mvcodec/mmd.py) で .vox の立体にする
      const files = [];
      for (const item of v.mmd.files) files.push([item.path, new Uint8Array(await item.file.arrayBuffer())]);
      const height = Math.min(s.height, Mmd.heightLimit(s.anamorphic, v.mmd.extreme));
      jobs.push({ id: v.id, title: v.title, frames: [], thumbnail: null, sounds: [],
                  mmd: { files, pmx: v.mmd.pmx, motion: new Uint8Array(await v.mmd.motion.arrayBuffer()), height } });
      continue;
    }
    if (v.vox) {
      // .vox はそのまま渡し、変換とサムネイル (立体を斜め上から見た絵) は Python で作る。音声は無し
      jobs.push({ id: v.id, title: v.title, vox: new Uint8Array(await v.file.arrayBuffer()), frames: [], thumbnail: null, sounds: [] });
      continue;
    }
    if (v.image) {
      // 画像: 1 コマだけ (サムネイルも同じ絵)。音声は無い
      let masks = null;
      if (s.mode === "person") {
        try {
          const cutout = await startCutout(s);
          masks = [await cutout.add(v.image, v.width, v.height)];
          cutout.finish();
        } catch (e) {
          skipped.push({ id: v.id, title: v.title, error: e.message || String(e) });
          log("  " + t("web.skipped_file", { title: v.title, error: e.message || String(e) }));
          continue;
        }
      }
      jobs.push({ masks, id: v.id, title: v.title, frames: [imageToPpm(v.image, s.width, s.height)],
                  thumbnail: await thumbnailPng(v.image, v.width, v.height), sounds: [] });
      continue;
    }
    if (AudioOnly.isAudioOnlyItem(v, s)) {
      // 音声だけ: タイトルカードの絵 1 枚と、その絵を出しておくコマ数 (1 fps)。worker が並べて変換する
      checkCancel();
      log(t("web.audio_extracting", { index: n + 1, total: videos.length, title: v.title }));
      try {
        const { length } = ClipEdit.range(v, durationLimit(s));
        v.imageSounds = null;
        noteProgress(`${v.id}:audio`);
        const sounds = await extractAudio(v, length, s.imageMode);
        // 音声を取り出せなければ、絵だけの空の項目は作らない
        if (!sounds.length) throw new Error(t("web.audio_none"));
        const count = AudioOnly.stillFrameCount(length);
        log("  " + t("web.audio_card", { count, seconds: length.toFixed(1) }));
        const card = titleCard(v.title, s.width, s.height);
        jobs.push({ id: v.id, title: v.title, frames: [], fps: AudioOnly.STILL_FPS,
                    still: { ppm: canvasToPpm(card.getContext("2d"), s.width, s.height), count },
                    thumbnail: await thumbnailPng(titleCard(v.title, THUMB_SIZE, THUMB_SIZE), THUMB_SIZE, THUMB_SIZE),
                    sounds, imageSounds: v.imageSounds });
      } catch (e) {
        if (e instanceof BuildCancelled) throw e;
        skipped.push({ id: v.id, title: v.title, error: e.message || String(e) });
        log("  " + t("web.skipped_file", { title: v.title, error: e.message || String(e) }));
        dropProgress(v.id);
      }
      continue;
    }
    log(t("web.extracting", { index: n + 1, total: videos.length, title: v.title }));
    try {
      noteProgress(`${v.id}:frames`);
      const { frames, masks, thumbnail, length } = await extractFrames(v, s, (done, total) => noteProgress(`${v.id}:frames`, done, total));
      log("  " + t("web.frames", { count: frames.length }));
      noteProgress(`${v.id}:frames`, frames.length, frames.length);
      withProgress((p) => { Object.assign(p.items.find((o) => o.id === v.id), { frames: frames.length, seconds: length }); });
      replanProgress();
      v.imageSounds = null;
      noteProgress(`${v.id}:audio`);
      const sounds = await extractAudio(v, length, s.imageMode);
      jobs.push({ id: v.id, title: v.title, frames, masks, thumbnail, sounds, imageSounds: v.imageSounds });
    } catch (e) {
      if (e instanceof BuildCancelled) throw e;
      // 1 本が読めなくても、ほかの動画は作る (#204)
      skipped.push({ id: v.id, title: v.title, error: e.message || String(e) });
      log("  " + t("web.skipped_file", { title: v.title, error: e.message || String(e) }));
      dropProgress(v.id);
    }
  }
  checkCancel();
  if (jobs.length === 0) throw new Error(skipped.length ? skipped[0].error : t("web.cannot_open", { name: "" }));
  // 高画質の画像モード (既定はオフ): 予算の大きさでコマを取り直す。古い版向けは画像モードを作らないので取り直さない
  s.imagePlan = s.imageMode && s.imageFullSize && s.target !== "legacy" ? await extractImageFrames(w, s, jobs) : null;
  // 字幕は中身をそのまま渡し、読むのは Python (subtitles.py。Windows 版と同じ)。画面で直した字幕は並びで渡す
  for (const job of jobs) {
    const v = videos.find((o) => o.id === job.id);
    const subtitle = v && ClipEdit.subtitleJob(v, ClipEdit.range(v, durationLimit(s)));
    if (!subtitle) continue;
    if (subtitle.file) {
      job.subtitle = new Uint8Array(await subtitle.file.arrayBuffer());
      job.subtitleName = subtitle.file.name;
    }
    job.subtitleCues = subtitle.cues;
    job.subtitleClip = subtitle.clip;
  }
  const transfer = [];
  for (const job of jobs) {
    for (const f of job.frames) transfer.push(f.buffer);
    for (const mask of job.masks ?? []) transfer.push(mask.buffer);
    if (job.thumbnail) transfer.push(job.thumbnail.buffer);
    if (job.still) transfer.push(job.still.ppm.buffer);
    if (job.vox) transfer.push(job.vox.buffer);
    if (job.subtitle) transfer.push(job.subtitle.buffer);
    if (job.mmd) transfer.push(job.mmd.motion.buffer, ...job.mmd.files.map(([, bytes]) => bytes.buffer));
    for (const [, , bytes] of job.sounds) transfer.push(bytes.buffer);
    for (const [, , bytes] of job.imageSounds ?? []) transfer.push(bytes.buffer);
  }
  if (background) {
    for (const f of background.frames) transfer.push(f.buffer);
    for (const [, , bytes] of background.sounds) transfer.push(bytes.buffer);
  }
  UI.handedOver();
  workerBusy = true;
  if (!python.ready) noteProgress("python");
  lastWorkerMessage = Date.now();
  silentWarned = false;
  w.postMessage({ type: "build", settings: s, jobs, background, lang: I18n.language, skipped },
    transfer);
}

// worker から長く何も来ないときは、中止できることを知らせる (止まっているのか、時間がかかっているのかが分からなかった)
setInterval(() => {
  if (!workerBusy || silentWarned || Date.now() - lastWorkerMessage < WORKER_SILENT_MS) return;
  silentWarned = true;
  log(t("web.worker_silent", { seconds: Math.round(WORKER_SILENT_MS / 1000) }));
}, 5000);

// 読んだら選んだファイルを空にする (同じファイルをもう一度選ぶと change が起きず、何も出なかった)
$("files").addEventListener("change", async (e) => {
  try { await addFiles(e.target.files); } finally { e.target.value = ""; }
});
Camera.onRecorded((file) => addFiles([file]));
UrlFetch.onFetched((file) => addFiles([file]));
// MMD: .vox と同じ扱い (大きさは人物の高さで決まり、音声は無い) にして一覧に加える
Mmd.onAdd(({ title, files, pmx, motion }) => {
  const used = new Set(videos.map((v) => v.id));
  videos.push({ id: safeId(title, used), title, vox: true, mmd: { files, pmx, motion, extreme: Mmd.extreme } });
  renderList();
});
$("fitAspect").addEventListener("click", () => fitAspect());
// プリセットを選ぶと幅・高さ・fps を入れ、動画があればその縦横比に合わせる (Windows 版と同じく長い辺をプリセットの値に)
function applyPreset() {
  const preset = QUALITY_PRESETS[$("preset").value];
  if (!preset) return;
  const [width, height, fps] = preset;
  $("width").value = width;
  $("height").value = height;
  $("fps").value = fps;
  fitAspect(Math.max(width, height));
  updateLoadHint();
}
$("preset").addEventListener("change", applyPreset);
// 幅・高さ・fps を手で変えたら、プリセットの表示を「—」にする
for (const id of ["width", "height", "fps"]) $(id).addEventListener("input", () => { $("preset").value = ""; });
$("build").addEventListener("click", () => build().catch((e) => failed(e instanceof BuildCancelled ? t("web.cancelled") : e.message)));
$("cancelBuild").addEventListener("click", cancelBuild);
for (const id of ["width", "height", "fps", "mode", "duration"]) $(id).addEventListener("change", updateLoadHint);
// 数の欄を打つたびに、範囲の外の値を知らせる (作るボタンもそこで押せなくする)
document.querySelector(".studio")?.addEventListener("input", (e) => {
  if (e.target.matches?.("input[type=number], input[type=text][pattern]")) updateLoadHint();
});
// 利用者が長さを書き換えたら、動画を追加しても上書きしない。空にしたら、また動画の長さを入れる
$("duration").addEventListener("change", () => { durationEdited = $("duration").value.trim() !== ""; if (!durationEdited) fillDuration(); });
$("namespace").addEventListener("input", () => { renderHowto(); renderPrefixHint(); });
$("packName").addEventListener("input", renderPrefixHint);
// 古い版向けではワールドのファイルを作れないので、選べなくする (#254)。新しい版に戻したら、前に選んだものに戻す
let chosenWorld = null;
function syncWorldFile() {
  const select = $("worldFile");
  const legacy = $("target").value === "legacy";
  if (legacy === select.disabled) return;
  if (legacy) chosenWorld = select.value;
  select.value = ListRules.worldFile($("target").value, chosenWorld ?? select.value);
  select.disabled = legacy;
  $("worldLegacy").hidden = !legacy;
}
$("target").addEventListener("change", () => { syncWorldFile(); renderHowto(); });
// 「動画は音声だけ入れる」: 一覧のカードの表示と、メモリの目安を直す
$("audioOnly").addEventListener("change", () => { renderList(); updateLoadHint(); });
$("mode").addEventListener("change", () => { if ($("mode").value !== "screen" && $("dither").value === "blue_noise") $("dither").value = "none"; });

// パック名だけを変えたときに、接頭辞も変えるように知らせる
function renderPrefixHint() {
  const { packName, namespace: ns } = settings();
  $("prefixHint").hidden = !ListRules.sharesDefaultPrefix(packName, ns);
  $("prefixHint").textContent = t("pack.shared_prefix", { ns });
}

// 使い方の setup・start のコマンド (コマンドの接頭辞に合わせる)。翻訳の {setup}・{start} の所に <code> を入れる
function renderHowto() {
  const { namespace: ns, target } = settings();
  // 旧版向けは独自のコマンドが無いので /scriptevent (チートが要る) で操作する
  const command = target === "legacy" ? `/scriptevent ${ns}:` : `/${ns}:`;
  const codes = { setup: `${command}setup`, start: `${command}start` };
  $("howtoImport").textContent = t(target === "legacy" ? "web.howto_import_legacy" : "web.howto_import");
  const item = $("howtoSetup");
  item.textContent = "";
  for (const part of t("web.howto_setup").split(/(\{setup\}|\{start\})/)) {
    const name = part.slice(1, -1);
    if (part.startsWith("{") && name in codes) {
      const code = document.createElement("code");
      code.textContent = codes[name];
      item.append(code);
    } else if (part) {
      item.append(part);
    }
  }
}

// 利用数: 計測先が設定されているときだけ、説明と送信を止めるチェックを見せる
function setupUsage() {
  if (!Usage.configured) return;
  $("usage").hidden = false;
  $("usageOptOut").checked = Usage.optedOut;
  $("usageOptOut").addEventListener("change", (e) => Usage.setOptOut(e.target.checked));
}

// 設定を覚える (読み込み直すと、すべての設定が既定に戻っていた。#205)。動画は覚えない (ファイルはページに残せない)
const SETTINGS_KEY = "bvp.settings";
const SAVED_FIELDS = ["preset", "width", "height", "fps", "mode", "depth", "anamorphic", "pairFlat", "imageMode", "imageLighting",
  "imagePngOptimize", "imageFullSize", "imageBothTiers", "palette", "dither", "keyframe", "perceptual", "flatAreas", "packName",
  "namespace", "target", "worldFile"];

function saveSettings() {
  const values = {};
  for (const id of SAVED_FIELDS) {
    const el = $(id);
    if (el) values[id] = el.type === "checkbox" ? el.checked : el.value;
  }
  // 古い版向けの間は「作らない」に変えてあるので、その前に選んだものを覚える
  if ($("worldFile").disabled) values.worldFile = chosenWorld;
  if (durationEdited) values.duration = $("duration").value;
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(values));
  } catch (e) { /* 保存できないブラウザ (プライベートモードなど) では覚えない */ }
}

function restoreSettings() {
  let values = null;
  try {
    values = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "null");
  } catch (e) {
    values = null;
  }
  if (!values || typeof values !== "object") return;
  for (const id of SAVED_FIELDS) {
    const el = $(id);
    if (!el || !(id in values)) continue;
    if (el.type === "checkbox") el.checked = Boolean(values[id]);
    else if (el.tagName === "SELECT" && ![...el.options].some((o) => o.value === String(values[id]))) continue;
    else el.value = String(values[id]);
  }
  if (typeof values.duration === "string" && values.duration.trim() !== "") {
    $("duration").value = values.duration;
    durationEdited = true;
  }
}

// 切り抜きの部品を置いていないサイトでは、人物の表示モードを出さない (web/cutout.js)
if (!Cutout.available()) document.querySelector('#mode option[value="person"]').remove();
restoreSettings();
syncWorldFile();
for (const id of [...SAVED_FIELDS, "duration"]) $(id)?.addEventListener("change", saveSettings);

Timeline.setup({
  openVideo: openHiddenVideo, seek, readSubtitles, settings,
  draw: (ctx, video, width, height, fit) => drawLetterboxed(ctx, video, video.videoWidth, video.videoHeight, width, height, fit),
  // 幅・高さの欄に入れる (手で書き換えたときと同じ道を通す)
  setSize(width, height) {
    $("width").value = width;
    $("height").value = height;
    for (const type of ["input", "change"]) for (const id of ["width", "height"]) $(id).dispatchEvent(new Event(type, { bubbles: true }));
  },
  onEdited(v) { UI.showEdits(v); updateLoadHint(); },
  onClose(v) { UI.showEdits(v); UI.focusEdit(v); },
});

I18n.onChange(() => { updateLoadHint(); renderHowto(); renderPrefixHint(); renderList(); Preview.refreshText(); Mmd.refreshText(); Timeline.refreshText(); });
I18n.init().then(() => {
  I18n.fillSelect($("language"));
  setupUsage();
  Usage.pageview(I18n.language);
});
updateLoadHint();
startWorker(); // Python の読み込みを先に始める

// テスト用: ?src=<同じサイトの動画> で動画を読み込む
const src = new URLSearchParams(location.search).get("src");
if (src) {
  fetch(src).then((r) => r.blob()).then((blob) => addFiles([new File([blob], src.split("/").pop(), { type: blob.type })]));
}
