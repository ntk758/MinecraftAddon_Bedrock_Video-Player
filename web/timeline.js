// 編集の画面 (一覧の「編集」で開く): コマの帯と切り出しのつまみ、字幕の札、画面の形、変換する大きさでの見え方。
// 値の計算は web/clip_edit.js。直した値は一覧の項目の v.edit と、幅・高さの入力欄に入れるだけで、変換は app.js が行う。
// 動画の読み込みとコマの描き方は、変換と同じ関数を app.js から渡してもらう (setup の hooks)。
"use strict";
const Timeline = (() => {
  const $ = (id) => document.getElementById(id);
  const t = (key, params) => I18n.t(key, params);
  const STRIP_HEIGHT = 56; // コマの帯の高さ (CSS の px)
  const MAX_STRIP_FRAMES = 16;
  const EDITED_DELAY = 250; // 直し終えてから、一覧と目安を直すまで (ms)

  // hooks: openVideo(v) → <video>、seek(video, 秒)、draw(ctx, video, 幅, 高さ, fit)、readSubtitles(File) → 字幕の並び、
  //        settings() → {width, height, duration}、setSize(幅, 高さ)、onEdited(v)、onClose(v)
  let hooks = null;
  let open = null; // 開いている編集 { v, video, cues, selected, at, pending, drag, frame }
  let aspects = null;
  let fits = null;
  let editedTimer = 0;
  const readCues = new WeakMap(); // 字幕のファイル → 読んだ並び

  const limit = () => { const { duration } = hooks.settings(); return duration > 0 ? duration : Infinity; };
  const percent = (seconds) => `${(seconds / open.v.duration) * 100}%`;

  function edited() {
    const { v } = open;
    clearTimeout(editedTimer);
    editedTimer = setTimeout(() => hooks.onEdited(v), EDITED_DELAY);
    $("clipReset").disabled = !ClipEdit.isEdited(v);
  }

  // ---- 開く・閉じる

  async function show(v) {
    close(false);
    const mine = open = { v, video: null, cues: [], selected: -1, at: ClipEdit.range(v).start, pending: null, drag: null, frame: 0 };
    const editor = $("clipEditor");
    editor.hidden = false;
    editor.dataset.kind = v.audio ? "audio" : "video";
    $("clipBody").inert = true;
    status("");
    refreshText();
    renderAll();
    $("clipTitle").focus({ preventScroll: true });
    editor.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    try {
      const video = await hooks.openVideo(v);
      if (open !== mine) { video.remove(); return; }
      mine.video = video;
      video.muted = false;
      video.onseeked = () => {
        if (mine.pending !== null) { video.currentTime = mine.pending; mine.pending = null; } else draw(mine);
      };
      video.onpause = () => renderPlaying();
      $("clipBody").inert = false;
      goTo(mine.at);
      await Promise.all([loadCues(mine), v.audio ? null : drawStrip(mine)]);
    } catch (e) {
      if (open === mine) status(e.message || String(e), true);
    }
  }

  function close(notify = true) {
    if (!open) return;
    const { v, video, frame } = open;
    open = null;
    cancelAnimationFrame(frame);
    video?.pause();
    video?.remove();
    $("clipEditor").hidden = true;
    if (notify) hooks.onClose(v);
  }

  function status(text, error = false) {
    $("clipStatus").textContent = text;
    $("clipStatus").toggleAttribute("data-error", error);
  }

  /** 一覧が変わったとき: 外した動画の編集は閉じる。作っている間は触れなくする。 */
  function sync(videos, building) {
    if (!open) return;
    if (!videos.includes(open.v)) { close(false); return; }
    $("clipEditor").inert = building;
    if (building) open.video?.pause();
  }

  // ---- 字幕を読む・コマの帯を描く

  async function loadCues(mine) {
    const file = mine.v.subtitle;
    if (!ClipEdit.cuesOf(mine.v) && file && !readCues.has(file)) {
      status(t("web.clip_cues_loading"));
      try {
        readCues.set(file, await hooks.readSubtitles(file));
        if (open === mine) status("");
      } catch (e) {
        if (open === mine) status(t("web.clip_cues_failed", { error: e.message || String(e) }), true);
      }
    }
    if (open !== mine) return;
    mine.cues = ClipEdit.cuesOf(mine.v) ?? readCues.get(file) ?? [];
    renderCues();
  }

  async function drawStrip(mine) {
    const canvas = $("clipStrip");
    const { v } = mine;
    const density = Math.min(2, devicePixelRatio || 1);
    const width = $("clipTrack").clientWidth;
    canvas.width = Math.round(width * density);
    canvas.height = Math.round(STRIP_HEIGHT * density);
    const ctx = canvas.getContext("2d");
    const count = Math.max(1, Math.min(MAX_STRIP_FRAMES, Math.round(width / (STRIP_HEIGHT * Math.max(0.6, v.width / v.height)))));
    const video = await hooks.openVideo(v);
    try {
      const cell = canvas.width / count;
      for (let i = 0; i < count && open === mine; i++) {
        await hooks.seek(video, Math.min(v.duration - 0.001, ((i + 0.5) * v.duration) / count));
        const at = ClipEdit.placement(v.width, v.height, Math.ceil(cell), canvas.height, "cover");
        ctx.save();
        ctx.beginPath();
        ctx.rect(Math.floor(i * cell), 0, Math.ceil(cell), canvas.height);
        ctx.clip();
        ctx.drawImage(video, Math.floor(i * cell) + at.x, at.y, at.width, at.height);
        ctx.restore();
      }
    } finally {
      video.remove();
    }
  }

  // ---- 再生と、変換する大きさでの見え方

  function goTo(seconds) {
    const { video, v } = open;
    open.at = Math.min(v.duration, Math.max(0, seconds));
    renderPlayhead();
    if (!video) return;
    const time = Math.min(v.duration - 0.001, open.at);
    if (video.seeking) open.pending = time;
    else video.currentTime = time;
  }

  function draw(mine) {
    if (open !== mine || !mine.video || mine.v.audio) return;
    const canvas = $("clipCanvas");
    hooks.draw(canvas.getContext("2d"), mine.video, canvas.width, canvas.height, ClipEdit.fitOf(mine.v));
  }

  function togglePlay() {
    const mine = open;
    if (!mine.video) return;
    if (!mine.video.paused) { mine.video.pause(); return; }
    const { start, length } = ClipEdit.range(mine.v, limit());
    const end = start + length;
    if (mine.at < start || mine.at >= end - 0.05) goTo(start);
    const step = () => {
      if (open !== mine || mine.video.paused) return;
      if (!mine.video.seeking) {
        mine.at = Math.min(end, mine.video.currentTime);
        renderPlayhead();
        draw(mine);
        if (mine.at >= end || mine.video.ended) { mine.video.pause(); return; }
      }
      mine.frame = requestAnimationFrame(step);
    };
    mine.video.play().then(() => { renderPlaying(); step(); }, (e) => { if (open === mine) status(e.message, true); });
  }

  // ---- 画面を値に合わせる

  function renderAll() {
    renderRange();
    renderPicture();
    renderPlayhead();
    renderPlaying();
    renderCues();
    $("clipReset").disabled = !ClipEdit.isEdited(open.v);
  }

  function slider(el, seconds, low, high) {
    el.style.left = percent(seconds);
    el.setAttribute("aria-valuemin", low.toFixed(1));
    el.setAttribute("aria-valuemax", high.toFixed(1));
    el.setAttribute("aria-valuenow", seconds.toFixed(1));
    el.setAttribute("aria-valuetext", ClipEdit.timeLabel(seconds));
  }

  function renderRange() {
    const { v } = open;
    const { start, length } = ClipEdit.range(v);
    const end = start + length;
    slider($("clipStartHandle"), start, 0, end);
    slider($("clipEndHandle"), end, start, v.duration);
    $("clipBefore").style.width = percent(start);
    $("clipAfter").style.width = percent(v.duration - end);
    $("clipStart").value = start.toFixed(1);
    $("clipEnd").value = end.toFixed(1);
    $("clipLength").textContent = t("web.clip_length", { seconds: ClipEdit.range(v, limit()).length.toFixed(1) });
  }

  function renderPicture() {
    const { v } = open;
    if (v.audio) return;
    const { width, height } = hooks.settings();
    if (!(width > 0 && height > 0)) return; // 幅・高さの欄が空など (目安の欄が知らせる)
    const canvas = $("clipCanvas");
    canvas.width = Math.round(width);
    canvas.height = Math.round(height);
    canvas.style.setProperty("--ratio", width / height);
    const [w, h] = sourceSize();
    aspects.set(w === width && h === height ? "source" : ClipEdit.aspectOf(width, height));
    fits.set(ClipEdit.fitOf(v));
    $("clipSize").textContent = t("web.clip_size", { width, height });
    draw(open);
  }

  function renderPlayhead() {
    slider($("clipPlayhead"), open.at, 0, open.v.duration);
    $("clipTime").textContent = `${ClipEdit.timeLabel(open.at)} / ${ClipEdit.timeLabel(open.v.duration)}`;
    const cue = open.cues[ClipEdit.cueAt(open.cues, open.at)];
    $("clipCaption").hidden = !cue || !cue[2];
    $("clipCaption").textContent = cue ? cue[2] : "";
  }

  function renderPlaying() {
    const playing = Boolean(open?.video && !open.video.paused);
    const button = $("clipPlay");
    button.dataset.state = playing ? "playing" : "paused";
    button.title = t(playing ? "web.preview_pause" : "web.preview_play");
    button.setAttribute("aria-label", button.title);
  }

  function renderCues() {
    const { cues, selected, v } = open;
    $("clipCues").replaceChildren(...cues.map(([start, end, text], i) => {
      const tag = document.createElement("span");
      tag.className = "clip-cue";
      tag.dataset.index = i;
      tag.classList.toggle("is-selected", i === selected);
      tag.style.left = percent(start / 1000);
      tag.style.width = percent(Math.min(v.duration, end / 1000) - start / 1000);
      tag.textContent = text;
      return tag;
    }));
    const cue = cues[selected];
    $("cueForm").hidden = !cue;
    $("cueNone").hidden = cues.length > 0;
    $("cuePrev").disabled = $("cueNext").disabled = cues.length < 2;
    $("cueNav").hidden = cues.length === 0;
    $("cueCount").textContent = `${cue ? selected + 1 : "–"} / ${cues.length}`;
    if (cue) {
      $("cueStart").value = (cue[0] / 1000).toFixed(1);
      $("cueEnd").value = (cue[1] / 1000).toFixed(1);
      if ($("cueText").value !== cue[2]) $("cueText").value = cue[2];
    }
    renderPlayhead();
  }

  // ---- 直す

  function sourceSize() {
    const { width, height } = hooks.settings();
    return ClipEdit.sizeFor(`${open.v.width}:${open.v.height}`, Math.max(width, height));
  }

  /** つまみ (start・end・playhead) を seconds 秒へ動かす。 */
  function move(which, seconds) {
    if (which === "playhead") { goTo(seconds); return; }
    const { v } = open;
    const { start, length } = ClipEdit.range(v);
    const end = start + length;
    if (which === "start") ClipEdit.setRange(v, Math.min(seconds, end - ClipEdit.MIN_SECONDS), end);
    else ClipEdit.setRange(v, start, Math.max(seconds, start + ClipEdit.MIN_SECONDS));
    showEdge(which);
  }

  /** 切り出しの端を直した後: その端のコマを見せる。 */
  function showEdge(which) {
    const { start, length } = ClipEdit.range(open.v);
    renderRange();
    goTo(which === "start" ? start : start + length);
    edited();
  }

  function setCues(cues, selected) {
    open.cues = cues;
    open.selected = selected;
    ClipEdit.setCues(open.v, cues);
    renderCues();
    edited();
  }

  function changeCue(change) {
    if (!open.cues[open.selected]) return;
    const { cues, index } = ClipEdit.changeCue(open.cues, open.selected, change, open.v.duration);
    setCues(cues, index);
  }

  function selectCue(index) {
    open.selected = index;
    renderCues();
    goTo(open.cues[index][0] / 1000);
  }

  // ---- 操作

  function setupTrack() {
    const track = $("clipTrack");
    const handles = { start: $("clipStartHandle"), end: $("clipEndHandle"), playhead: $("clipPlayhead") };
    const secondsAt = (e) => {
      const box = track.getBoundingClientRect();
      return ((e.clientX - box.left) / box.width) * open.v.duration;
    };
    track.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      const which = Object.keys(handles).find((name) => handles[name].contains(e.target)) ?? "playhead";
      open.video?.pause();
      open.drag = which;
      track.setPointerCapture(e.pointerId);
      handles[which].focus({ preventScroll: true });
      if (which === "playhead") goTo(secondsAt(e));
    });
    track.addEventListener("pointermove", (e) => { if (open?.drag) move(open.drag, secondsAt(e)); });
    for (const type of ["pointerup", "pointercancel"]) track.addEventListener(type, () => { if (open) open.drag = null; });
    for (const [which, handle] of Object.entries(handles)) {
      handle.addEventListener("keydown", (e) => {
        const { start, length } = ClipEdit.range(open.v);
        const now = { start, end: start + length, playhead: open.at }[which];
        const step = { ArrowLeft: -0.1, ArrowDown: -0.1, ArrowRight: 0.1, ArrowUp: 0.1, PageDown: -1, PageUp: 1 }[e.key];
        const to = step ? now + step : e.key === "Home" ? 0 : e.key === "End" ? open.v.duration : null;
        if (to === null) return;
        e.preventDefault();
        move(which, to);
      });
    }
  }

  /** 字幕の札: 押すと選び、横に引くと時刻が動く。キーボードでは前後のボタンと時刻の欄を使う。 */
  function setupCueLane() {
    const lane = $("clipCues");
    let drag = null;
    lane.addEventListener("pointerdown", (e) => {
      const tag = e.target.closest(".clip-cue");
      if (!tag || e.button !== 0) return;
      e.preventDefault();
      selectCue(Number(tag.dataset.index));
      const [start, end] = open.cues[open.selected];
      drag = { x: e.clientX, start: start / 1000, end: end / 1000, moved: 0 };
      lane.setPointerCapture(e.pointerId);
    });
    lane.addEventListener("pointermove", (e) => {
      if (!drag || !open) return;
      const length = drag.end - drag.start;
      const wanted = drag.start + ((e.clientX - drag.x) / lane.clientWidth) * open.v.duration;
      drag.moved = Math.max(0, Math.min(open.v.duration - length, wanted)) - drag.start;
      lane.children[open.selected].style.left = percent(drag.start + drag.moved);
    });
    const drop = () => {
      const moved = drag;
      drag = null;
      if (moved && open && Math.abs(moved.moved) >= 0.05) changeCue({ start: moved.start + moved.moved, end: moved.end + moved.moved });
      else if (moved && open) renderCues();
    };
    lane.addEventListener("pointerup", drop);
    lane.addEventListener("pointercancel", drop);
  }

  /** app.js が 1 回だけ呼ぶ。 */
  function setup(given) {
    hooks = given;
    aspects = UI.segmented($("clipAspect"), (value) => {
      const { width, height } = hooks.settings();
      hooks.setSize(...(value === "source" ? sourceSize() : ClipEdit.sizeFor(value, Math.max(width, height))));
    });
    fits = UI.segmented($("clipFit"), (value) => { ClipEdit.setFit(open.v, value); renderPicture(); edited(); });
    setupTrack();
    setupCueLane();
    $("clipClose").addEventListener("click", () => close());
    $("clipEditor").addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
    $("clipReset").addEventListener("click", () => {
      ClipEdit.reset(open.v);
      open.cues = readCues.get(open.v.subtitle) ?? [];
      open.selected = -1;
      renderAll();
      goTo(0);
      edited();
      $("clipTitle").focus({ preventScroll: true });
    });
    $("clipPlay").addEventListener("click", togglePlay);
    const field = (id) => Number.parseFloat($(id).value);
    $("clipStart").addEventListener("change", () => {
      const { start, length } = ClipEdit.range(open.v);
      ClipEdit.setRange(open.v, field("clipStart"), start + length);
      showEdge("start");
    });
    $("clipEnd").addEventListener("change", () => { ClipEdit.setRange(open.v, ClipEdit.range(open.v).start, field("clipEnd")); showEdge("end"); });
    $("cueAdd").addEventListener("click", () => {
      const { cues, index } = ClipEdit.addCue(open.cues, open.at, open.v.duration);
      setCues(cues, index);
      $("cueText").focus();
    });
    $("cueRemove").addEventListener("click", () => {
      const cues = ClipEdit.removeCue(open.cues, open.selected);
      setCues(cues, Math.min(open.selected, cues.length - 1));
      $("cueAdd").focus();
    });
    for (const [id, step] of [["cuePrev", -1], ["cueNext", 1]]) {
      $(id).addEventListener("click", () => {
        const { cues, selected } = open;
        selectCue(selected < 0 ? (step > 0 ? 0 : cues.length - 1) : (selected + step + cues.length) % cues.length);
      });
    }
    $("cueStart").addEventListener("change", () => changeCue({ start: field("cueStart") }));
    $("cueEnd").addEventListener("change", () => changeCue({ end: field("cueEnd") }));
    $("cueText").addEventListener("input", () => changeCue({ text: $("cueText").value }));
    for (const id of ["width", "height", "duration"]) {
      $(id).addEventListener("change", () => { if (open) { renderPicture(); renderRange(); } });
    }
  }

  function refreshText() {
    if (!open) return;
    $("clipTitle").textContent = t("web.clip_title", { title: open.v.title });
    for (const [id, key] of [["clipStartHandle", "web.clip_start"], ["clipEndHandle", "web.clip_end"], ["clipPlayhead", "web.clip_playhead"],
      ["clipClose", "web.clip_close"], ["cuePrev", "web.clip_cue_prev"], ["cueNext", "web.clip_cue_next"]]) {
      $(id).setAttribute("aria-label", t(key));
    }
    renderAll();
  }

  return { setup, show, close, sync, refreshText, isOpen: (v) => open?.v === v };
})();
