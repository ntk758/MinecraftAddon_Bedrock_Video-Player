/**
 * Block & Image Video Player - 画像モードのスクリーンブロック (<名前空間>:video_screen)
 *
 * ブロックモードのスクリーンブロック (main.js の BlockScreenRenderer) と同じ土台 (screen_system.js の ScreenManager) と
 * 操作画面 (screen_ui.js) で、画像モードの画面を最大 16 個・同時再生 4 個まで置けるようにする。
 * 設計: docs/superpowers/specs/2026-12-05-screen-image-mode-block-design.md (案 A: 足すだけ)。
 *
 * - コマンドで置く画面 (image_main.js の setup) はそのまま。こちらの画面のエンティティにはタグ <名前空間>:screen を付け、
 *   image_main.js の片付け (removeStrayScreens・entityLoad) はタグの付いたエンティティを消さない
 * - 画面は動画と方式ごとのエンティティ (<名前空間>:screen_<動画>_<方式>)。絵はエンティティのプロパティ (state・frame・seq) を
 *   クライアントの Molang が読んで決める。エンティティごとにプロパティを持つので、画面が複数でも絵は独立する
 * - 時計と音声のチャンクの決まりは image_clock.js (コマンドの画面と同じ)。音は画面から 48 ブロック以内の人に、
 *   距離で減らして鳴らす (ブロックモードと同じ audioFalloff)
 * - 保存の鍵は <名前空間>: で始まる (画像モードの名前空間は <接頭辞>_img なので、ブロックモードのスクリーンと混ざらない)
 * - MMD の人物・ガラスケース・角度で絵を切り替える立体は、スクリーンブロックでは選べない (unsupported_video)
 * - 演出と連動 (レッドストーン・光・粒・位置のある音・ほかのアドオンへの知らせ) は screen_links.js。光の色は、変換のときに
 *   求めた色の列 (動画の一覧の ambient。前の版で作ったパックには無いので光らない)
 */
import { world, system, MolangVariableMap } from "@minecraft/server";
import { PLAYBACK_STATES, PlaybackScheduler, RENDERER_TYPES, ScreenManager, audioFalloff, distanceToBox } from "./screen_system.js";
import { TUNING_RANGE, lowestTierOf, profileFor } from "./playback_tuning.js";
import { colorFromHex, soundPoint } from "./screen_effects.js";
import { ScreenLinks } from "./screen_links.js";
import { showScreenMenu } from "./screen_ui.js";
import { IMAGE_VIDEOS, NAMESPACE } from "./image_videos.js";
import { advancePlayMs, alignToChunk, chunkToPlay, clampFrame, frameAt } from "./image_clock.js";

const SCREEN_BLOCK_ID = `${NAMESPACE}:video_screen`;
const COMPONENT_ID = `${NAMESPACE}:screen_controller`;
/** スクリーンブロックの画面のエンティティに付ける印 (image_main.js の片付けが消さないもの)。 */
export const SCREEN_TAG = `${NAMESPACE}:screen`;
const MS_PER_TICK = 50;
const MAX_TICK_MS = 250;
const SYNC_INTERVAL = 20;
const SEQ_MODULO = 1024;
const AUDIO_START_WINDOW = 0.3;
// 画面から音が届く範囲 (ブロック。main.js の SCREEN_AUDIO_RANGE と同じ)
const AUDIO_RANGE = 48;
const STOPPED = 0;
const PLAYING = 1;
const PAUSED = 2;
const PROPERTY = { state: `${NAMESPACE}:state`, frame: `${NAMESPACE}:frame`, seq: `${NAMESPACE}:seq` };
const FACING_NAMES = ["north", "east", "south", "west"];
// 置いた人が見ていた向き (0 北・1 東・2 南・3 西) の画面のヨー。画面は置いた人の方を向く
// (エンティティの正面: south +z = 0、west -x = 90、north -z = 180、east +x = -90。image_main.js の FACE_YAW と同じ決まり)
const FACING_YAW = [0, 90, 180, -90];
// プレイヤーの権限 (PlayerPermissionLevel.Operator)。image_main.js と同じく数で比べる
const OPERATOR_PERMISSION_LEVEL = 2;
const VIDEOS = new Map(IMAGE_VIDEOS.map((v) => [v.id, v]));

function fail(reason, detail = []) {
  return { ok: false, reason, detail };
}

function screenTag(screenId) {
  return `${NAMESPACE}:screen_${screenId}`;
}

/** スクリーンブロックの画面のエンティティか (image_main.js の片付けで使う)。 */
export function isBlockScreenEntity(entity) {
  try {
    return Boolean(entity?.hasTag?.(SCREEN_TAG));
  } catch (e) {
    return false;
  }
}

/** スクリーンブロックで選べる動画か (MMD の人物・ケース・角度の立体は選べない)。 */
function supportedVideo(video) {
  return Boolean(video) && !video.glass && !(video.views > 1) && !video.loop;
}

function entityType(video) {
  return `${NAMESPACE}:screen_${video.id}_${video.methods?.[0] ?? "a"}`;
}

function soundId(video, chunk) {
  return `${NAMESPACE}.img.${video.id}.chunk_${chunk}`;
}

function tr(key, ...args) {
  const message = { translate: `bvp.${key}` };
  if (args.length > 0) message.with = { rawtext: args.map((a) => (typeof a === "object" ? a : { text: String(a) })) };
  return message;
}

function notifyPlayer(player, key, ...args) {
  try {
    player.sendMessage({ rawtext: [tr(key, ...args)] });
  } catch (e) { /* 抜けた */ }
}

/**
 * 画像モードの画面のレンダラー (screen_system.js の RENDERER_CONTRACT)。画面ごとに、エンティティ・時計・音を持つ。
 * エンティティの id は保存しない (開き直したら、タグ <名前空間>:screen_<id> で探し直す)。
 */
export class ImageScreenRenderer {
  constructor(session) {
    this.session = session;
    this.video = session.mediaId ? VIDEOS.get(session.mediaId) ?? null : null;
    this.entityId = null;
    this.mode = STOPPED;
    this.playMs = 0;
    this.lastNow = null;
    this.pausedFrame = 0;
    this.playedChunk = -1;
    // 鳴らしている音の ID (位置のある音かどうかで違う)
    this.playedSound = null;
    this.volume = session.volume ?? 1;
    this.ticksSinceSync = 0;
    this.dirty = false;
    this.onFinished = null;
    // 開き直した後: 止めた位置を保存から戻す (再生中だったものは、ScreenManager の restore が止めた状態にする)
    if (this.video) this.pausedFrame = clampFrame(this.video, (session.playbackPosition ?? 0) * this.video.fps);
  }

  dimension() {
    return world.getDimension(this.session.dimensionId);
  }

  /** 画面のエンティティ (覚えた id か、タグで探す)。読み込まれていなければ undefined。 */
  entity() {
    if (this.entityId) {
      try {
        const known = world.getEntity(this.entityId);
        if (known?.isValid) return known;
      } catch (e) { /* 探し直す */ }
    }
    try {
      const found = this.dimension().getEntities({ tags: [screenTag(this.session.screenId)] })[0];
      if (found) {
        this.entityId = found.id;
        return found;
      }
    } catch (e) { /* 読めない */ }
    return undefined;
  }

  /** ブロックの上 (y + 1) の、ブロックの中心の面に立てる位置と、画面の占める範囲。 */
  layout(video) {
    const p = this.session.position;
    const width = Math.max(1, Math.ceil(video.screen_blocks[0]));
    const height = Math.max(1, Math.ceil(video.screen_blocks[1]));
    const alongX = this.session.facing % 2 === 0;
    const half = Math.floor((width - 1) / 2);
    const from = (alongX ? p.x : p.z) - half;
    const span = { lo: from, hi: from + width - 1 };
    const box = alongX
      ? { x0: span.lo, x1: span.hi, y0: p.y + 1, y1: p.y + height, z0: p.z, z1: p.z }
      : { x0: p.x, x1: p.x, y0: p.y + 1, y1: p.y + height, z0: span.lo, z1: span.hi };
    return { location: { x: p.x + 0.5, y: p.y + 1, z: p.z + 0.5 }, yaw: FACING_YAW[this.session.facing] ?? 0, width, height, box };
  }

  async prepare(mediaId) {
    const video = VIDEOS.get(mediaId);
    if (!video) return fail("no_media", [String(mediaId)]);
    if (!supportedVideo(video)) return fail("unsupported_video", [video.title ?? video.id]);
    const placed = this.layout(video);
    let dimension;
    try {
      dimension = this.dimension();
      const range = dimension.heightRange;
      if (range && placed.box.y1 >= range.max) return fail("too_tall", [placed.height]);
    } catch (e) {
      return fail("not_loaded", this.where());
    }
    let entity;
    try {
      entity = dimension.spawnEntity(entityType(video), placed.location, { initialRotation: placed.yaw });
      entity.setRotation?.({ x: 0, y: placed.yaw });
      entity.addTag(SCREEN_TAG);
      entity.addTag(screenTag(this.session.screenId));
    } catch (e) {
      try {
        entity?.remove();
      } catch (err) { /* もう無い */ }
      return fail("not_loaded", this.where());
    }
    // 前の画面 (別の動画) を消してから、新しい画面にする
    this.stopAudio();
    this.removeEntities(entity.id);
    this.entityId = entity.id;
    this.video = video;
    this.mode = STOPPED;
    this.playMs = 0;
    this.pausedFrame = 0;
    // 生まれたエンティティのプロパティは次の tick から書ける
    this.dirty = true;
    return { ok: true, width: placed.width, height: placed.height, box: placed.box };
  }

  /** エラーの知らせに出す、スクリーンブロックの位置。 */
  where() {
    const p = this.session.position;
    return [p.x, p.y, p.z];
  }

  /** この画面のタグの付いたエンティティを消す (keepId は残す)。読み込まれていなくて消せなければ true。 */
  removeEntities(keepId = null) {
    let pending = false;
    try {
      for (const entity of this.dimension().getEntities({ tags: [screenTag(this.session.screenId)] })) {
        if (entity.id !== keepId) entity.remove();
      }
    } catch (e) {
      pending = true;
    }
    return pending;
  }

  currentFrame() {
    if (!this.video) return 0;
    return this.mode === PLAYING ? frameAt(this.video, this.playMs) : clampFrame(this.video, this.pausedFrame);
  }

  /** エンティティのプロパティを書き直す。書けなければ次の tick に回す。 */
  sync() {
    const entity = this.entity();
    if (!this.video || !entity) {
      this.dirty = true;
      return false;
    }
    try {
      const seq = ((Number(entity.getProperty(PROPERTY.seq)) || 0) + 1) % SEQ_MODULO;
      entity.setProperty(PROPERTY.state, this.mode);
      entity.setProperty(PROPERTY.frame, this.currentFrame());
      entity.setProperty(PROPERTY.seq, seq);
    } catch (e) {
      this.dirty = true;
      return false;
    }
    this.dirty = false;
    this.ticksSinceSync = 0;
    return true;
  }

  play({ fromStart = false, position = 0 } = {}) {
    if (!this.video) return;
    const frame = fromStart ? 0 : alignToChunk(this.video, clampFrame(this.video, position * this.video.fps), "floor");
    this.stopAudio();
    this.playMs = (frame / this.video.fps) * 1000;
    this.mode = PLAYING;
    this.lastNow = null;
    this.sync();
    this.updateAudio();
  }

  pause() {
    if (this.mode !== PLAYING) return;
    this.pausedFrame = this.currentFrame();
    this.mode = PAUSED;
    this.stopAudio();
    this.sync();
  }

  stop() {
    this.mode = STOPPED;
    this.pausedFrame = 0;
    this.playMs = 0;
    this.stopAudio();
    this.sync();
  }

  seek(seconds, { resume = false } = {}) {
    if (!this.video) return;
    const frame = alignToChunk(this.video, clampFrame(this.video, seconds * this.video.fps), "nearest");
    this.stopAudio();
    if (resume) {
      this.playMs = (frame / this.video.fps) * 1000;
      this.mode = PLAYING;
      this.lastNow = null;
      this.sync();
      this.updateAudio();
    } else {
      this.pausedFrame = frame;
      this.mode = PAUSED;
      this.sync();
    }
  }

  setVolume(volume) {
    this.volume = Math.min(1, Math.max(0, Number(volume) || 0));
    if (this.volume === 0) this.stopAudio();
  }

  position() {
    if (!this.video) return 0;
    return this.mode === PLAYING ? this.playMs / 1000 : this.pausedFrame / this.video.fps;
  }

  duration() {
    return this.video ? this.video.frame_count / this.video.fps : 0;
  }

  isRunning() {
    return this.mode === PLAYING;
  }

  wantsTick() {
    return this.mode === PLAYING || this.dirty;
  }

  tick() {
    if (this.mode !== PLAYING || !this.video) {
      if (this.dirty) this.sync();
      return;
    }
    const now = Date.now();
    this.playMs = advancePlayMs(this.playMs, this.lastNow, now, MAX_TICK_MS, MS_PER_TICK).playMs;
    this.lastNow = now;
    if (this.playMs / 1000 >= this.duration()) {
      // 最後のコマで止める。ループ・プレイリストの次は ScreenManager が決める (onFinished)
      this.pausedFrame = this.video.frame_count - 1;
      this.mode = PAUSED;
      this.stopAudio();
      this.sync();
      this.onFinished?.();
      return;
    }
    this.updateAudio();
    if (++this.ticksSinceSync >= SYNC_INTERVAL || this.dirty) this.sync();
  }

  /** チャンクの境目で、画面から AUDIO_RANGE ブロック以内の人に、距離で減らした音量で鳴らす。 */
  updateAudio() {
    const video = this.video;
    if (!video || this.mode !== PLAYING) return;
    const chunk = chunkToPlay(video, this.playMs, this.playedChunk, AUDIO_START_WINDOW);
    if (chunk < 0) return;
    this.stopAudio();
    this.playedChunk = chunk;
    if (this.volume <= 0) return;
    const box = this.session.box;
    const spatial = Boolean(this.session.spatial && box);
    this.playedSound = spatial ? `${soundId(video, chunk)}.pos` : soundId(video, chunk);
    for (const player of world.getAllPlayers()) {
      try {
        if (player.dimension?.id !== this.session.dimensionId) continue;
        const gain = box ? audioFalloff(distanceToBox(box, player.location), undefined, AUDIO_RANGE) : 1;
        const volume = this.volume * gain;
        if (volume <= 0) continue;
        player.playSound(this.playedSound, spatial ? { volume, location: soundPoint(box, player.location) } : { volume });
      } catch (e) { /* その人には鳴らせない */ }
    }
  }

  /** 鳴らしている音を、画面のまわりの人だけ止める (コマンドの画面の同じ音は遠くなら止めない)。 */
  stopAudio() {
    this.playedChunk = -1;
    if (!this.playedSound) return;
    try {
      const p = this.session.position;
      this.dimension().runCommand(
        `execute positioned ${p.x} ${p.y} ${p.z} run stopsound @a[r=${AUDIO_RANGE + 16}] ${this.playedSound}`);
    } catch (e) { /* 鳴っていない */ }
    this.playedSound = null;
  }

  /** 今の画面の色と明るさ (変換のときに求めた列から)。無ければ null。 */
  screenColor() {
    return colorFromHex(this.video?.ambient, this.position());
  }

  async release() {
    this.stopAudio();
    this.mode = STOPPED;
    const pending = this.removeEntities();
    this.entityId = null;
    return { ok: true, pending };
  }
}

// ---- スクリーンの管理 ----

/** スクリーンブロックがまだその位置にあるか ("ok" / "missing" / 読み込まれていなければ "unknown")。 */
function checkMount(session) {
  let block;
  try {
    block = world.getDimension(session.dimensionId).getBlock(session.position);
  } catch (e) {
    return "unknown";
  }
  if (!block) return "unknown";
  return block.typeId === SCREEN_BLOCK_ID ? "ok" : "missing";
}

const storage = {
  read: (key) => {
    const value = world.getDynamicProperty(key);
    return typeof value === "string" ? value : undefined;
  },
  write: (key, value) => world.setDynamicProperty(key, value),
};
let scheduler = null;
export const screenManager = new ScreenManager({
  storage,
  createRenderer: (session) => new ImageScreenRenderer(session),
  checkMount,
  scheduler: {
    ensureRunning: () => scheduler?.ensureRunning(),
  },
  keyPrefix: `${NAMESPACE}:`,
  log: (message) => console.warn(`[${NAMESPACE}] ${message}`),
  scaleFor: () => 1,
});
const reported = new Set();
const screenLinks = new ScreenLinks({
  namespace: NAMESPACE,
  manager: screenManager,
  dimensionOf: (id) => world.getDimension(id),
  currentTick: () => system.currentTick,
  colorOf: (session) => screenManager.renderers.get(session.screenId)?.screenColor() ?? null,
  profileOf: (session) => profileFor("auto", lowestTierOf(world.getAllPlayers(), (player) => (
    player.dimension.id === session.dimensionId && distanceToBox(session.box, player.location) <= TUNING_RANGE))),
  later: (callback, ticks) => system.runTimeout(callback, ticks),
  send: (id, message) => system.sendScriptEvent(id, message),
  // 時刻の出来事を登録するコマンドは、画像モードには無い
  runCommand: () => {},
  colorVariables(color) {
    const variables = new MolangVariableMap();
    variables.setColorRGB("variable.color", color);
    return variables;
  },
  storage,
  onError(key, e) {
    if (reported.has(key)) return;
    reported.add(key);
    console.warn(`[${NAMESPACE}] screen ${key} failed: ${e}`);
  },
});
screenManager.onChange = (event) => screenLinks.onChange(event);
scheduler = new PlaybackScheduler({
  runInterval: (callback, ticks) => system.runInterval(callback, ticks),
  clearRun: (id) => system.clearRun?.(id),
  sources: () => screenManager.tickSources(),
  everyTick: () => screenLinks.tick(),
});

function screenNumber(screenId) {
  return Number(String(screenId).slice(1)) || 0;
}

function videoTitle(id) {
  return VIDEOS.get(id)?.title ?? String(id);
}

function withNotice(result, notice, ...args) {
  return Promise.resolve(result).then((r) => (r?.ok ? { ...r, notice, noticeArgs: args } : r));
}

/** screen_ui.js が使う窓口 (main.js の screenUi と同じ形)。 */
const screenUi = {
  tr,
  status(screenId) {
    const session = screenManager.get(screenId);
    if (!session) return null;
    const renderer = screenManager.renderers.get(screenId);
    const video = session.mediaId ? VIDEOS.get(session.mediaId) : null;
    return {
      screenNumber: screenNumber(screenId), mediaId: session.mediaId,
      mediaTitle: video?.title ?? session.mediaId ?? "", state: session.playbackState,
      position: renderer ? renderer.position() : session.playbackPosition,
      duration: video ? video.frame_count / video.fps : 0,
      volume: session.volume, loop: session.loop, scale: session.scale,
      width: session.screenWidth, height: session.screenHeight, rendererType: session.rendererType,
      playlist: session.playlist.map((id) => ({ id, title: videoTitle(id) })), playlistIndex: session.playlistIndex,
      mountType: session.mountType, projection: null,
      redstone: session.redstone, ambient: session.ambient, particles: session.particles, spatial: session.spatial,
    };
  },
  media() {
    return IMAGE_VIDEOS.map((v) => {
      const supported = supportedVideo(v);
      const [width, height] = v.screen_blocks ?? [0, 0];
      return { id: v.id, title: v.title, width: Math.ceil(width), height: Math.ceil(height), seconds: v.frame_count / v.fps,
               supported, reason: supported ? null : "unsupported_video" };
    });
  },
  scaleOptions(screenId, mediaId) {
    const video = VIDEOS.get(mediaId);
    if (!supportedVideo(video)) return [];
    return [{ scale: 1, width: Math.ceil(video.screen_blocks[0]), height: Math.ceil(video.screen_blocks[1]) }];
  },
  renderers() {
    return [{ type: RENDERER_TYPES.IMAGE, label: "screen.renderer.image" }];
  },
  act(screenId, action, ...args) {
    const session = screenManager.get(screenId);
    const n = screenNumber(screenId);
    switch (action) {
      case "play":
        if (session?.mediaId && !VIDEOS.has(session.mediaId)) return fail("no_media", [session.mediaId]);
        return withNotice(screenManager.play(screenId), "screen.playing", n);
      case "pause":
        return withNotice(screenManager.pause(screenId), "screen.paused", n);
      case "stop":
        return withNotice(screenManager.stop(screenId), "screen.stopped", n);
      case "seek":
        return screenManager.seek(screenId, args[0]);
      case "volume":
        return withNotice(screenManager.setVolume(screenId, args[0]), "screen.volume_set", n, `${Math.round(args[0] * 100)}%`);
      case "loop":
        return withNotice(screenManager.setLoop(screenId, args[0]), args[0] ? "screen.loop_set_on" : "screen.loop_set_off", n);
      case "select":
        if (!session) return fail("no_screen");
        return withNotice(screenManager.setMedia(screenId, args[0], { scale: 1 }), "screen.ready", n, videoTitle(args[0]));
      case "scale":
        return args[0] === 1 ? { ok: true } : fail("scale_unsupported");
      case "list_add":
        if (!session) return fail("no_screen");
        if (!supportedVideo(VIDEOS.get(args[0]))) return fail("no_media", [String(args[0])]);
        return withNotice(screenManager.addToPlaylist(screenId, args[0]), "screen.list_added", n, videoTitle(args[0]));
      case "list_remove":
        return withNotice(screenManager.removeFromPlaylist(screenId, args[0]), "screen.list_removed", n);
      case "list_move":
        return withNotice(screenManager.movePlaylistItem(screenId, args[0], args[1]), "screen.list_moved", n);
      case "list_clear":
        return withNotice(screenManager.clearPlaylist(screenId), "screen.list_cleared", n);
      case "list_play":
        return withNotice(screenManager.playFromPlaylist(screenId, args[0] ?? 0), "screen.playing", n);
      case "next":
        return withNotice(screenManager.stepPlaylist(screenId, 1), "screen.playing", n);
      case "prev":
        return withNotice(screenManager.stepPlaylist(screenId, -1), "screen.playing", n);
      case "effect": {
        const [name, value] = args;
        const shown = typeof value === "boolean" ? tr(value ? "screen.loop_on" : "screen.loop_off") : tr(`screen.${name}.${value}`);
        return withNotice(screenManager.setEffect(screenId, name, value), "screen.effect_set", n, tr(`screen.effects.${name}`), shown);
      }
      case "remove":
        return screenManager.remove(screenId).then((result) => (result.ok
          ? { ...result, notice: result.pending ? "screen.removed_pending" : "screen.removed", noticeArgs: [n] } : result));
      default:
        return fail("render_error", [String(action)]);
    }
  },
  tell(player, result) {
    if (!result) return;
    if (result.ok) {
      if (result.notice) notifyPlayer(player, result.notice, ...(result.noticeArgs ?? []));
      return;
    }
    notifyPlayer(player, `screen.error.${result.reason}`, ...(result.detail ?? []));
  },
  later(callback, ticks) {
    system.runTimeout(callback, ticks);
  },
};

function isOperator(player) {
  try {
    if (world.getAllPlayers().length <= 1) return true;
    const level = player.playerPermissionLevel;
    return level === undefined || level === OPERATOR_PERMISSION_LEVEL;
  } catch (e) {
    return false;
  }
}

/** 操作できるか: 持ち主 (置いた人) とオペレーター。 */
function canControl(player, session) {
  if (isOperator(player)) return true;
  try {
    return Boolean(session.ownerId) && session.ownerId === player.id;
  } catch (e) {
    return false;
  }
}

function facingOf(block) {
  try {
    const index = FACING_NAMES.indexOf(block.permutation?.getState("minecraft:cardinal_direction"));
    return index >= 0 ? index : 0;
  } catch (e) {
    return 0;
  }
}

/** その位置のスクリーン (無ければ登録する)。 */
function screenAt(dimension, location, block) {
  const position = { x: location.x, y: location.y, z: location.z };
  return screenManager.create({ dimensionId: dimension.id, position, facing: facingOf(block), rendererType: RENDERER_TYPES.IMAGE });
}

function onInteract(player, dimension, location) {
  let block;
  try {
    block = dimension.getBlock(location);
  } catch (e) {
    return;
  }
  if (block?.typeId !== SCREEN_BLOCK_ID) return;
  screenManager.validateMounts();
  const result = screenAt(dimension, location, block);
  if (!result.ok) {
    screenUi.tell(player, result);
    return;
  }
  const session = result.session;
  if (!canControl(player, session)) {
    const n = screenNumber(session.screenId);
    if (session.ownerName) notifyPlayer(player, "screen.not_yours", n, session.ownerName);
    else notifyPlayer(player, "screen.operator_only", n);
    return;
  }
  const ui = Object.create(screenUi);
  ui.player = player;
  showScreenMenu(player, session.screenId, ui);
}

function onBroken(dimensionId, location, player = null) {
  const session = screenManager.at(dimensionId, location);
  if (!session) return;
  const n = screenNumber(session.screenId);
  screenManager.remove(session.screenId).then((result) => {
    if (player && result.ok) notifyPlayer(player, result.pending ? "screen.removed_pending" : "screen.removed", n);
  }).catch((e) => console.warn(`[${NAMESPACE}] failed to remove screen ${n}: ${e}`));
}

/** 読み込まれたスクリーンブロックの画面のエンティティ: 登録の無い画面のもの (削除の時に読み込まれていなかった) を消す。 */
function onEntityLoad(entity) {
  if (!isBlockScreenEntity(entity)) return;
  const prefix = `${NAMESPACE}:screen_`;
  let screenId = null;
  try {
    screenId = entity.getTags().find((tag) => tag.startsWith(prefix))?.slice(prefix.length) ?? null;
  } catch (e) {
    return;
  }
  const session = screenId ? screenManager.get(screenId) : null;
  const renderer = session ? screenManager.renderers.get(screenId) : null;
  if (!session || !session.mediaId || entity.typeId !== entityType(VIDEOS.get(session.mediaId) ?? { id: "", methods: [] })) {
    try {
      entity.remove();
    } catch (e) { /* もう無い */ }
    return;
  }
  // 読み込まれた画面に、書けなかった状態を書く
  if (renderer) {
    renderer.dirty = true;
    scheduler.ensureRunning();
  }
}

world.afterEvents.worldLoad?.subscribe(() => {
  screenManager.restore();
  screenManager.validateMounts();
  screenLinks.worldLoaded();
  // 止めた画面の絵 (最後のコマ) を書き直す
  for (const session of screenManager.list()) {
    if (!session.mediaId) continue;
    const renderer = screenManager.rendererFor(session);
    renderer.dirty = true;
  }
  if (screenManager.list().some((s) => s.mediaId)) scheduler.ensureRunning();
});

world.afterEvents.entityLoad?.subscribe((event) => onEntityLoad(event.entity));

world.afterEvents.playerPlaceBlock?.subscribe((event) => {
  const { block, player } = event;
  let location, dimension;
  try {
    if (block.typeId !== SCREEN_BLOCK_ID) return;
    location = { ...block.location };
    dimension = block.dimension ?? event.dimension;
  } catch (e) {
    return;
  }
  system.run(() => {
    try {
      const placed = dimension.getBlock(location);
      const result = screenAt(dimension, location, placed);
      if (result.ok) screenManager.setOwner(result.session.screenId, player.id, player.name);
    } catch (e) { /* 抜けた・読み込まれていない */ }
  });
});

world.afterEvents.playerBreakBlock?.subscribe((event) => {
  if (event.brokenBlockPermutation?.type?.id !== SCREEN_BLOCK_ID) return;
  onBroken(event.dimension?.id ?? event.block.dimension.id, event.block.location, event.player);
});
world.afterEvents.blockExplode?.subscribe((event) => {
  if (event.explodedBlockPermutation?.type?.id !== SCREEN_BLOCK_ID) return;
  onBroken(event.dimension.id, event.block.location);
});

system.beforeEvents.startup.subscribe((event) => {
  try {
    event.blockComponentRegistry?.registerCustomComponent(COMPONENT_ID, {
      onPlace(e) {
        const dimension = e.dimension;
        const location = { ...e.block.location };
        system.run(() => {
          try {
            const block = dimension.getBlock(location);
            if (block?.typeId === SCREEN_BLOCK_ID) screenAt(dimension, location, block);
          } catch (err) { /* 読み込まれていない */ }
        });
      },
      onPlayerInteract(e) {
        if (!e.player) return;
        const player = e.player;
        const dimension = e.dimension;
        const location = { ...e.block.location };
        system.run(() => onInteract(player, dimension, location));
      },
      onPlayerBreak(e) {
        const dimensionId = e.dimension.id;
        const location = { ...e.block.location };
        const player = e.player;
        system.run(() => onBroken(dimensionId, location, player));
      },
      onBreak(e) {
        const dimensionId = e.dimension.id;
        const location = { ...e.block.location };
        system.run(() => onBroken(dimensionId, location));
      },
      onRedstoneUpdate(e) {
        const dimensionId = e.dimension.id;
        const location = { ...e.block.location };
        const { powerLevel, previousPowerLevel } = e;
        system.run(() => screenLinks.powered(dimensionId, location, powerLevel, previousPowerLevel));
      },
    });
  } catch (e) {
    console.warn(`[${NAMESPACE}] the screen block was not registered: ${e}`);
  }
});

export { PLAYBACK_STATES };
