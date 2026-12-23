/**
 * Block & Image Video Player - スクリーンブロックの操作画面 (ゲーム内の GUI)
 *
 * スクリーンブロックを使う (右クリック・長押し・コントローラーの使うボタン) と開く。コマンドの入力はいらない。
 * フォームはボタンとスライダー・切り替え・選択だけで作る (タッチ・マウス・コントローラーのどれでも操作でき、小さい画面でも
 * 押しやすい)。URL の入力やファイルの追加はここでは行わない (Windows 版・ブラウザ版の役目)。
 *
 * スクリーンの操作は ui (main.js が渡す) だけを通す。ui の関数:
 *   tr(key, ...args)        翻訳の RawMessage (key は "screen.title" のように bvp. を除いたもの)
 *   status(screenId)        { screenNumber, mediaId, mediaTitle, state, position, duration, volume, loop, scale, width,
 *                             height, rendererType } か null (スクリーンがもう無い)
 *   media(screenId)         [{ id, title, width, height, seconds, supported, reason }] (選べる動画)
 *   scaleOptions(screenId, mediaId)  [{ scale, width, height }] (その動画をこのスクリーンに置ける大きさ)
 *   renderers()             [{ type, label }] (このパックで使える描画方式)
 *   act(screenId, action, ...args)   操作 (play・pause・stop・seek・volume・loop・select・remove、プレイリストの list_add(ID)・
 *                           list_remove(i)・list_move(i, ±1)・list_clear()・list_play(i)・next()・prev()。i は 0 から。
 *                           演出と連動の effect(名前, 値))。結果か結果の Promise
 *   status() の playlist は [{ id, title }]、playlistIndex は今の位置 (並びから再生していなければ -1)。演出と連動は redstone・
 *                           ambient・particles・spatial (screen_system.js の EFFECT_NAMES)
 *   tell(player, result)    失敗なら理由を、成功なら短い知らせをその人だけに出す
 *   later(callback, ticks)  ticks 後に callback を呼ぶ (プレイヤーが別の画面を開いていて、フォームを出せなかったとき)
 */
import { ActionFormData, ModalFormData } from "@minecraft/server-ui";
import { PARTICLE_KINDS } from "./screen_effects.js";
import { REDSTONE_MODES } from "./screen_events.js";

// 動画を選ぶ画面の説明 (スクリーンブロックのほか)
const LIBRARY_BODY = { projector: "screen.library.body_projector", monitor: "screen.library.body_monitor" };
const ICONS = {
  play: "textures/items/emerald",
  pause: "textures/items/emerald",
  stop: "textures/blocks/redstone_block",
  seek: "textures/items/clock_item",
  library: "textures/items/book_portfolio",
  settings: "textures/items/repeater",
  effects: "textures/blocks/redstone_block",
  remove: "textures/blocks/barrier",
  // プレイリストは紙 (並びの書き付け)、次へ・前へは再生と同じ絵 (確かめ済みの名前だけを使う。tests/test_form_icons.py)
  playlist: "textures/items/paper",
  next: "textures/items/emerald",
};
// 別の画面 (チャット・インベントリ) を開いていてフォームを出せなかったときに、出し直す回数と間隔
const BUSY_RETRIES = 3;
const BUSY_RETRY_TICKS = 10;

/** 秒を「分:秒」にする (時間のある長い動画は「時:分:秒」)。 */
export function formatTime(seconds) {
  const total = Math.max(0, Math.floor(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = String(total % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

function lines(...parts) {
  const rawtext = [];
  parts.forEach((part, index) => {
    if (index > 0) rawtext.push({ text: "\n" });
    rawtext.push(part);
  });
  return { rawtext };
}

/** フォームを出す。別の画面を開いていて出せなければ、少し待って出し直す。 */
function showForm(form, player, ui, onResponse, retries = BUSY_RETRIES) {
  form.show(player).then((response) => {
    if (response.canceled) {
      if (response.cancelationReason === "UserBusy" && retries > 0) {
        ui.later(() => showForm(form, player, ui, onResponse, retries - 1), BUSY_RETRY_TICKS);
      }
      return;
    }
    onResponse(response);
  }).catch((e) => {
    console.warn(`[screen] form failed: ${e}`);
  });
}

/** 結果が Promise でも、そうでなくても、終わったら知らせる。 */
function report(player, ui, result, then = null) {
  Promise.resolve(result).then((value) => {
    ui.tell(player, value);
    if (value?.ok && then) then(value);
  }).catch((e) => ui.tell(player, { ok: false, reason: "render_error", detail: [String(e?.message ?? e).slice(0, 120)] }));
}

/** スクリーンの操作画面 (いちばん上)。 */
export function showScreenMenu(player, screenId, ui) {
  const s = ui.status(screenId);
  if (!s) {
    ui.tell(player, { ok: false, reason: "no_screen" });
    return;
  }
  const playing = s.state === "playing";
  const body = [ui.tr("screen.status_line", ui.tr(`screen.state.${s.state}`))];
  body.push(ui.tr("screen.video_line", s.mediaId ? { text: s.mediaTitle } : ui.tr("screen.no_video")));
  if (s.mediaId) {
    body.push(ui.tr("screen.position_line", formatTime(s.position), formatTime(s.duration)));
    body.push(ui.tr("screen.size_line", s.width, s.height, s.scale));
  }
  // フォームの本文は % をもう一度読むので %% と書く (main.js のリモコンと同じ)
  body.push(ui.tr("screen.volume_line", `${Math.round(s.volume * 100)}%%`, ui.tr(s.loop ? "screen.loop_on" : "screen.loop_off")));
  const renderer = ui.renderers().find((r) => r.type === s.rendererType);
  body.push(ui.tr("screen.renderer_line", renderer ? ui.tr(renderer.label) : { text: s.rendererType }));
  // プロジェクターは、映している壁の位置 (動画を選ぶたびに調べ直す)
  if (s.projection) body.push(ui.tr("screen.projection_line", s.projection.x, s.projection.y, s.projection.z));

  const form = new ActionFormData().title(ui.tr("screen.title", s.screenNumber)).body(lines(...body));
  const actions = [];
  const add = (action, label, icon) => {
    form.button(ui.tr(label), icon);
    actions.push(action);
  };
  if (!s.mediaId) {
    add("library", "screen.choose_video", ICONS.library);
  } else {
    add(playing ? "pause" : "play", playing ? "screen.pause" : "screen.play", playing ? ICONS.pause : ICONS.play);
    add("stop", "screen.stop", ICONS.stop);
    // プレイリストから再生していて 2 本以上なら、前へ・次へ
    if (s.playlistIndex >= 0 && s.playlist.length >= 2) {
      add("prev", "screen.prev", ICONS.next);
      add("next", "screen.next", ICONS.next);
    }
    add("seek", "screen.seek", ICONS.seek);
    add("library", "screen.choose_video", ICONS.library);
  }
  add("playlist", "screen.playlist", ICONS.playlist);
  add("settings", "screen.settings", ICONS.settings);
  add("remove", "screen.remove", ICONS.remove);
  add("effects", "screen.effects", ICONS.effects);

  showForm(form, player, ui, (response) => {
    switch (actions[response.selection]) {
      case "play":
        report(player, ui, ui.act(screenId, "play"));
        break;
      case "pause":
        report(player, ui, ui.act(screenId, "pause"));
        break;
      case "stop":
        report(player, ui, ui.act(screenId, "stop"));
        break;
      case "prev":
      case "next":
        report(player, ui, ui.act(screenId, actions[response.selection]));
        break;
      case "playlist":
        showPlaylist(player, screenId, ui);
        break;
      case "seek":
        showSeekForm(player, screenId, ui);
        break;
      case "library":
        showLibrary(player, screenId, ui);
        break;
      case "settings":
        showSettings(player, screenId, ui);
        break;
      case "effects":
        showEffects(player, screenId, ui);
        break;
      case "remove":
        showRemoveConfirm(player, screenId, ui);
        break;
      default:
        break;
    }
  });
}

/** 動画の一覧。選ぶと画面を用意して、そのまま再生する。mode が "add" なら、選んだ動画をプレイリストの最後に足す。 */
export function showLibrary(player, screenId, ui, mode = "play") {
  const s = ui.status(screenId);
  if (!s) {
    ui.tell(player, { ok: false, reason: "no_screen" });
    return;
  }
  const items = ui.media(screenId);
  if (items.length === 0) {
    ui.tell(player, { ok: false, reason: "no_videos" });
    return;
  }
  const form = new ActionFormData().title(ui.tr("screen.library.title"))
    .body(ui.tr(mode === "add" ? "screen.playlist.add_body" : LIBRARY_BODY[s.mountType] ?? "screen.library.body"));
  for (const item of items) {
    const rawtext = [{ text: item.title }];
    if (item.id === s.mediaId) rawtext.push({ text: " " }, ui.tr("screen.library.current"));
    rawtext.push({ text: "\n" });
    rawtext.push(item.supported ? ui.tr("screen.library.item", item.width, item.height, formatTime(item.seconds))
      : ui.tr("screen.library.unsupported"));
    form.button({ rawtext });
  }
  showForm(form, player, ui, (response) => {
    const item = items[response.selection];
    if (!item) return;
    if (!item.supported) {
      ui.tell(player, { ok: false, reason: item.reason ?? "unsupported_video" });
      return;
    }
    if (mode === "add") {
      report(player, ui, ui.act(screenId, "list_add", item.id), () => showPlaylist(player, screenId, ui));
      return;
    }
    ui.tell(player, { ok: true, notice: "screen.preparing" });
    report(player, ui, ui.act(screenId, "select", item.id), () => report(player, ui, ui.act(screenId, "play")));
  });
}

/** プレイリスト: 最初から再生・動画を足す・1 本ずつ・全部消す。 */
export function showPlaylist(player, screenId, ui) {
  const s = ui.status(screenId);
  if (!s) {
    ui.tell(player, { ok: false, reason: "no_screen" });
    return;
  }
  const form = new ActionFormData().title(ui.tr("screen.playlist.title", s.screenNumber))
    .body(ui.tr("screen.playlist.body", s.playlist.length));
  const actions = [];
  if (s.playlist.length > 0) {
    form.button(ui.tr("screen.playlist.play_all"), ICONS.play);
    actions.push(["play_all"]);
  }
  form.button(ui.tr("screen.playlist.add"), ICONS.library);
  actions.push(["add"]);
  s.playlist.forEach((item, i) => {
    const rawtext = [{ text: `${i + 1}. ${item.title}` }];
    if (i === s.playlistIndex) rawtext.push({ text: " " }, ui.tr("screen.playlist.current"));
    form.button({ rawtext });
    actions.push(["item", i]);
  });
  if (s.playlist.length > 0) {
    form.button(ui.tr("screen.playlist.clear"), ICONS.remove);
    actions.push(["clear"]);
  }
  showForm(form, player, ui, (response) => {
    const [action, index] = actions[response.selection] ?? [];
    if (action === "play_all") {
      ui.tell(player, { ok: true, notice: "screen.preparing" });
      report(player, ui, ui.act(screenId, "list_play", 0));
    } else if (action === "add") {
      showLibrary(player, screenId, ui, "add");
    } else if (action === "item") {
      showPlaylistItem(player, screenId, ui, index);
    } else if (action === "clear") {
      showPlaylistClearConfirm(player, screenId, ui);
    }
  });
}

/** プレイリストの 1 本: ここから再生・上へ・下へ・外す。 */
export function showPlaylistItem(player, screenId, ui, index) {
  const s = ui.status(screenId);
  const item = s?.playlist[index];
  if (!item) {
    ui.tell(player, { ok: false, reason: s ? "playlist_bad_index" : "no_screen", detail: [index + 1] });
    return;
  }
  const form = new ActionFormData().title(ui.tr("screen.playlist.item_title", index + 1)).body({ rawtext: [{ text: item.title }] });
  const actions = [];
  const add = (action, label, icon) => {
    form.button(ui.tr(label), icon);
    actions.push(action);
  };
  add("play", "screen.playlist.play_here", ICONS.play);
  if (index > 0) add("up", "screen.playlist.up");
  if (index < s.playlist.length - 1) add("down", "screen.playlist.down");
  add("remove", "screen.playlist.remove", ICONS.remove);
  const back = () => showPlaylist(player, screenId, ui);
  showForm(form, player, ui, (response) => {
    switch (actions[response.selection]) {
      case "play":
        ui.tell(player, { ok: true, notice: "screen.preparing" });
        report(player, ui, ui.act(screenId, "list_play", index));
        break;
      case "up":
        report(player, ui, ui.act(screenId, "list_move", index, -1), back);
        break;
      case "down":
        report(player, ui, ui.act(screenId, "list_move", index, 1), back);
        break;
      case "remove":
        report(player, ui, ui.act(screenId, "list_remove", index), back);
        break;
      default:
        break;
    }
  });
}

/** プレイリストを全部消す前の確かめ。 */
export function showPlaylistClearConfirm(player, screenId, ui) {
  const s = ui.status(screenId);
  if (!s) {
    ui.tell(player, { ok: false, reason: "no_screen" });
    return;
  }
  const form = new ActionFormData().title(ui.tr("screen.playlist.clear_title", s.screenNumber))
    .body(ui.tr("screen.playlist.clear_body", s.playlist.length))
    .button(ui.tr("screen.playlist.clear_confirm"), ICONS.remove)
    .button(ui.tr("screen.playlist.clear_cancel"));
  showForm(form, player, ui, (response) => {
    if (response.selection === 0) report(player, ui, ui.act(screenId, "list_clear"));
  });
}

/** 音量・ループ・大きさ・描画方式。 */
export function showSettings(player, screenId, ui) {
  const s = ui.status(screenId);
  if (!s) {
    ui.tell(player, { ok: false, reason: "no_screen" });
    return;
  }
  const form = new ModalFormData().title(ui.tr("screen.settings.title"));
  form.slider(ui.tr("screen.settings.volume"), 0, 100, { valueStep: 10, defaultValue: Math.round(s.volume * 100) });
  form.toggle(ui.tr("screen.settings.loop"), { defaultValue: s.loop });
  const fields = ["volume", "loop"];
  const scales = s.mediaId ? ui.scaleOptions(screenId, s.mediaId) : [];
  if (scales.length > 1) {
    const current = Math.max(0, scales.findIndex((o) => o.scale === s.scale));
    form.dropdown(ui.tr("screen.settings.scale"), scales.map((o) => ui.tr("screen.settings.scale_item", o.scale, o.width, o.height)),
      { defaultValueIndex: current });
    fields.push("scale");
  }
  const renderers = ui.renderers();
  if (renderers.length > 1) {
    const current = Math.max(0, renderers.findIndex((r) => r.type === s.rendererType));
    form.dropdown(ui.tr("screen.settings.renderer"), renderers.map((r) => ui.tr(r.label)), { defaultValueIndex: current });
    fields.push("renderer");
  }
  showForm(form, player, ui, (response) => {
    const values = response.formValues ?? [];
    const value = (name) => values[fields.indexOf(name)];
    const volume = Number(value("volume")) / 100;
    if (Number.isFinite(volume) && Math.abs(volume - s.volume) > 1e-6) report(player, ui, ui.act(screenId, "volume", volume));
    const loop = !!value("loop");
    if (loop !== s.loop) report(player, ui, ui.act(screenId, "loop", loop));
    if (fields.includes("renderer")) {
      const chosen = renderers[Number(value("renderer"))];
      if (chosen && chosen.type !== s.rendererType) ui.tell(player, { ok: false, reason: "renderer_unavailable" });
    }
    if (fields.includes("scale")) {
      const chosen = scales[Number(value("scale"))];
      if (chosen && chosen.scale !== s.scale) {
        ui.tell(player, { ok: true, notice: "screen.preparing" });
        report(player, ui, ui.act(screenId, "scale", chosen.scale));
      }
    }
  });
}

/** 演出と連動: レッドストーン・光・粒・位置のある音。変えたものだけを決める。 */
export function showEffects(player, screenId, ui) {
  const s = ui.status(screenId);
  if (!s) {
    ui.tell(player, { ok: false, reason: "no_screen" });
    return;
  }
  const form = new ModalFormData().title(ui.tr("screen.effects.title"));
  const read = [];
  const choice = (name, values) => {
    form.dropdown(ui.tr(`screen.effects.${name}`), values.map((value) => ui.tr(`screen.${name}.${value}`)),
      { defaultValueIndex: Math.max(0, values.indexOf(s[name])) });
    read.push([name, (raw) => values[Number(raw)]]);
  };
  const toggle = (name) => {
    form.toggle(ui.tr(`screen.effects.${name}`), { defaultValue: s[name] });
    read.push([name, (raw) => !!raw]);
  };
  choice("redstone", REDSTONE_MODES);
  toggle("ambient");
  choice("particles", PARTICLE_KINDS);
  toggle("spatial");
  showForm(form, player, ui, (response) => {
    const values = response.formValues ?? [];
    read.forEach(([name, parse], i) => {
      const value = parse(values[i]);
      if (value !== undefined && value !== s[name]) report(player, ui, ui.act(screenId, "effect", name, value));
    });
  });
}

/** 再生位置 (秒) のスライダー。 */
export function showSeekForm(player, screenId, ui) {
  const s = ui.status(screenId);
  if (!s || !s.mediaId) {
    ui.tell(player, { ok: false, reason: s ? "no_media_selected" : "no_screen" });
    return;
  }
  const form = new ModalFormData().title(ui.tr("screen.seek.title"));
  form.slider(ui.tr("screen.seek.slider"), 0, Math.max(1, Math.floor(s.duration)),
    { valueStep: 1, defaultValue: Math.min(Math.floor(s.position), Math.max(1, Math.floor(s.duration))) });
  showForm(form, player, ui, (response) => {
    const seconds = Number(response.formValues?.[0]);
    if (Number.isFinite(seconds)) report(player, ui, ui.act(screenId, "seek", seconds));
  });
}

/**
 * プロジェクターの下見の確認 (画面の枠を粒で出している間に開く)。「ここに映す」なら true、「やめる」・閉じたら false の Promise。
 * wall は当たった壁のブロックの位置、width × height は画面の大きさ (ブロック)。
 */
export function confirmProjection(player, ui, wall, width, height) {
  const form = new ActionFormData()
    .title(ui.tr("screen.projector.title"))
    .body(lines(ui.tr("screen.projector.confirm"), ui.tr("screen.projector.wall_line", wall.x, wall.y, wall.z),
      ui.tr("screen.projector.size_line", width, height)))
    .button(ui.tr("screen.projector.here"))
    .button(ui.tr("screen.projector.cancel"));
  return form.show(player).then((response) => !response.canceled && response.selection === 0).catch((e) => {
    console.warn(`[screen] form failed: ${e}`);
    return false;
  });
}

/** 自分に聞こえる音量 (0〜100%) のスライダー。持ち主でない人がスクリーンを使ったときに開く。onSet(percent)。 */
export function showPersonalVolume(player, ui, current, onSet) {
  const form = new ModalFormData().title(ui.tr("screen.my_volume.title"));
  form.slider(ui.tr("screen.my_volume.slider"), 0, 100, { valueStep: 10, defaultValue: current });
  showForm(form, player, ui, (response) => {
    const percent = Math.round(Number(response.formValues?.[0]));
    if (Number.isFinite(percent) && percent >= 0 && percent <= 100) onSet(percent);
  });
}

/** 削除の確認。削除すると、このスクリーンが置いたブロックだけを片付ける。 */
export function showRemoveConfirm(player, screenId, ui) {
  const s = ui.status(screenId);
  if (!s) {
    ui.tell(player, { ok: false, reason: "no_screen" });
    return;
  }
  const form = new ActionFormData().title(ui.tr("screen.remove.title", s.screenNumber)).body(ui.tr("screen.remove.body"))
    .button(ui.tr("screen.remove.confirm"), ICONS.remove)
    .button(ui.tr("screen.remove.cancel"));
  showForm(form, player, ui, (response) => {
    if (response.selection === 0) report(player, ui, ui.act(screenId, "remove"));
  });
}
