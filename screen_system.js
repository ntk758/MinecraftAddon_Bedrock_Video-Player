/**
 * Block & Image Video Player - スクリーンの管理 (Screen System Foundation)
 *
 * 複数のスクリーンを、それぞれ独立した再生状態 (ScreenSession) として持つための土台。
 * このファイルは Minecraft の API を import しない。ワールドへの保存・時計・ブロックの設置・音声は、main.js が渡す
 * アダプター (storage・runInterval・レンダラー) を通す。そのため Node だけで単体テストできる (tests/js/screen_system_test.mjs)。
 *
 *   ScreenSession     1 つのスクリーンの状態 (動画・描画方式・設置方式・位置・再生状態・音量・ループ・大きさ・占める範囲)
 *   ScreenRegistry    設置済みのスクリーンを ID と位置で引く表 (同じ位置に 2 つ登録しない。ディメンションが違えば別の位置)
 *   PlaybackScheduler 1 tick の時間とブロック数の予算を、動いているスクリーンで分ける (runInterval は 1 つだけ)
 *   ScreenManager     登録・削除・再生・一時停止・停止・シーク・動画の切り替え・保存・復元
 *
 * 描画方式 (renderer_type: ブロックモード / 画像モード) と設置方式 (mount_type: スクリーンブロック / 将来のプロジェクター) は
 * 別々の値で、どの組み合わせもレンダラーのアダプター (createRenderer) が受け持つ。レンダラーの約束は RENDERER_CONTRACT を参照。
 */

import { PARTICLE_KINDS, MAX_LIGHTS } from "./screen_effects.js";
import { MAX_CUES, REDSTONE_MODES, validCues } from "./screen_events.js";

export const STORAGE_VERSION = 1;

/** 再生状態。idle = 動画がまだ無い。stopped = 動画はあるが止めて画面を空にした。 */
export const PLAYBACK_STATES = Object.freeze({ IDLE: "idle", PLAYING: "playing", PAUSED: "paused", STOPPED: "stopped" });

/** 設置方式。projector は将来 (Phase 4) のために値だけ決めておく。 */
export const MOUNT_TYPES = Object.freeze({ BLOCK: "block", PROJECTOR: "projector", MONITOR: "monitor" });

/** 描画方式。 */
export const RENDERER_TYPES = Object.freeze({ BLOCK: "block", IMAGE: "image" });

/** 既定の上限。スクリーンの数と、同時に再生できる数 (端末の負荷を抑えるため。どちらも無制限にはしない)。 */
export const DEFAULT_LIMITS = Object.freeze({ maxScreens: 16, maxPlaying: 4, maxScale: 4 });

/** 座標として受け付ける範囲 (Minecraft のワールドの端より少し広い)。 */
const MAX_COORDINATE = 30000000;
const SCREEN_ID = /^s[1-9][0-9]{0,8}$/;

/**
 * レンダラー (描画方式ごとのアダプター) が持つ関数。ScreenManager はこれ以外を呼ばない。
 *   prepare(mediaId, options) → Promise<{ ok, reason?, detail?, width, height, box }>
 *       動画を表示できるか調べ (置く場所が空いているか・世界の高さに入るか・読み込まれているか)、できれば空の画面を用意する。
 *       options: { scale }。失敗したときはワールドを変えない (部分的な残骸を残さない)。
 *   play({ fromStart }) / pause() / stop() / seek(seconds) / setVolume(volume)
 *   position() → 秒、duration() → 秒、isRunning() → boolean
 *   wantsTick() → boolean (この tick に描くものがあるか) / tick(budget) (budget: { timeMs, maxYields })
 *   release({ clearBlocks }) → Promise<{ ok, pending? }>  止めて、作ったブロック・常時読み込み・ジョブを片付ける
 *   onFinished: ScreenManager が入れる関数。動画の最後まで再生したらレンダラーが呼ぶ
 */
export const RENDERER_CONTRACT = Object.freeze([
  "prepare", "play", "pause", "stop", "seek", "setVolume", "position", "duration", "isRunning", "wantsTick", "tick", "release",
]);

/** ディメンションと座標から、位置の鍵を作る (違うディメンションの同じ座標は別の鍵)。 */
export function locationKey(dimensionId, position) {
  return `${dimensionId}|${position.x},${position.y},${position.z}`;
}

/** 箱 { x0, y0, z0, x1, y1, z1 } (両端を含む) が重なるか。 */
export function boxesIntersect(a, b) {
  return a.x0 <= b.x1 && b.x0 <= a.x1 && a.y0 <= b.y1 && b.y0 <= a.y1 && a.z0 <= b.z1 && b.z0 <= a.z1;
}

/** 点が箱の中か。 */
export function boxContains(box, p) {
  return p.x >= box.x0 && p.x <= box.x1 && p.y >= box.y0 && p.y <= box.y1 && p.z >= box.z0 && p.z <= box.z1;
}

/** 点から箱 (両端を含む) までのいちばん近い距離。箱の中なら 0。 */
export function distanceToBox(box, p) {
  const dx = Math.max(box.x0 - p.x, 0, p.x - box.x1);
  const dy = Math.max(box.y0 - p.y, 0, p.y - box.y1);
  const dz = Math.max(box.z0 - p.z, 0, p.z - box.z1);
  return Math.hypot(dx, dy, dz);
}

/** スクリーンの音を減らさない距離 (ブロック)。ここから音の届く範囲 (main.js の SCREEN_AUDIO_RANGE、48) まで直線で 0 へ下げる。 */
export const AUDIO_FULL_DISTANCE = 8;

/**
 * 画面からの距離 (distanceToBox) に応じた音量の倍率 (0〜1)。inner 以内で 1、outer 以上で 0、その間は直線。
 * 音量はチャンク (10 秒) を鳴らすときに決まる (途中で歩いても変わらない。設計: docs/superpowers/specs/
 * 2026-12-05-screen-phase3-multiplayer-sync-design.md)。
 */
export function audioFalloff(distance, inner = AUDIO_FULL_DISTANCE, outer = 48) {
  if (!Number.isFinite(distance)) return 0;
  if (distance <= inner) return 1;
  if (distance >= outer) return 0;
  return (outer - distance) / (outer - inner);
}

/** 2 つの角から、小さい方・大きい方をそろえた箱を作る。 */
export function makeBox(a, b) {
  return {
    x0: Math.min(a.x, b.x), y0: Math.min(a.y, b.y), z0: Math.min(a.z, b.z),
    x1: Math.max(a.x, b.x), y1: Math.max(a.y, b.y), z1: Math.max(a.z, b.z),
  };
}

export function sameBox(a, b) {
  return a.x0 === b.x0 && a.y0 === b.y0 && a.z0 === b.z0 && a.x1 === b.x1 && a.y1 === b.y1 && a.z1 === b.z1;
}

function isCoordinate(value) {
  return Number.isInteger(value) && Math.abs(value) <= MAX_COORDINATE;
}

function boxToArray(box) {
  return [box.x0, box.y0, box.z0, box.x1, box.y1, box.z1];
}

function boxFromArray(value) {
  if (!Array.isArray(value) || value.length !== 6 || !value.every(isCoordinate)) return null;
  const [x0, y0, z0, x1, y1, z1] = value;
  if (x0 > x1 || y0 > y1 || z0 > z1) return null;
  return { x0, y0, z0, x1, y1, z1 };
}

/**
 * 1 つのスクリーンの状態。保存・復元できる値だけを持つ (描画の途中の盤面などはレンダラーが持つ)。
 * owned は、このスクリーンが作ったかもしれないブロックの範囲 (今の画面と、片付け終わっていない前の画面)。
 * 削除や動画の切り替えでは、この範囲の外のブロックには触らない。
 */
// 保存から読み戻せる動画 ID の長さ。変換器は 64 文字までしか作らない (mvcodec/limits.py) が、前の版で作った長い ID の
// アドオンも読み戻せるように、余裕を持たせる (128 文字では開き直したときにスクリーンが消えていた。#199)
export const MAX_MEDIA_LENGTH = 256;
// 終わったときのコマンド (/<接頭辞>:screen <番号> onend) の長さの上限
export const MAX_ON_END_LENGTH = 256;
// 1 つのスクリーンのプレイリスト (動画の並び) の本数の上限
export const MAX_PLAYLIST_LENGTH = 32;

/** プロジェクターの投影先 { cell: 画面を立てるマス, hit: 当たった壁のブロック } を保存の配列にする。 */
function projectionToArray(projection) {
  const { cell, hit } = projection;
  return [cell.x, cell.y, cell.z, hit.x, hit.y, hit.z];
}

/** 保存の配列から投影先を作る。形がおかしければ undefined (呼ぶ側は記録ごと捨てる)。 */
function projectionFromArray(value) {
  if (!Array.isArray(value) || value.length !== 6 || !value.every(isCoordinate)) return undefined;
  return { cell: { x: value[0], y: value[1], z: value[2] }, hit: { x: value[3], y: value[4], z: value[5] } };
}

/** 保存した並びを確かめる。おかしければ null (呼ぶ側は空の並びにして、スクリーンは残す)。 */
function validPlaylist(list) {
  if (!Array.isArray(list) || list.length > MAX_PLAYLIST_LENGTH) return null;
  return list.every((id) => typeof id === "string" && id.length > 0 && id.length <= MAX_MEDIA_LENGTH) ? [...list] : null;
}

/**
 * 選べる演出と連動の設定 (ScreenManager.setEffect)。値の確かめと、値が無い・おかしいときの既定 (前の版で置いたスクリーンの動きを
 * 変えないよう、どれも「しない」)。
 */
const EFFECTS = Object.freeze({
  // レッドストーンの信号の効き方 (screen_events.js の redstoneAction)
  redstone: { valid: (value) => REDSTONE_MODES.includes(value), fallback: "off" },
  // 画面の色と明るさに合わせた光
  ambient: { valid: (value) => typeof value === "boolean", fallback: false },
  // 画面のまわりの粒の種類
  particles: { valid: (value) => PARTICLE_KINDS.includes(value), fallback: "none" },
  // 画面の場所から聞こえる音 (頭の向きと距離に合わせる)
  spatial: { valid: (value) => typeof value === "boolean", fallback: false },
});
export const EFFECT_NAMES = Object.freeze(Object.keys(EFFECTS));
/** 新しく置いたスクリーンのレッドストーン。信号の隣に置けば、そのまま動く。 */
const NEW_SCREEN_REDSTONE = "follow";

function validEffect(name, value) {
  return EFFECTS[name].valid(value) ? value : EFFECTS[name].fallback;
}

/** 保存した光のブロックの位置 [[x, y, z], ...]。おかしければ空 (そこの光は片付けられないが、スクリーンは残す)。 */
function lightsFromArray(value) {
  if (!Array.isArray(value) || value.length > MAX_LIGHTS) return [];
  if (!value.every((p) => Array.isArray(p) && p.length === 3 && p.every(isCoordinate))) return [];
  return value.map(([x, y, z]) => ({ x, y, z }));
}

export class ScreenSession {
  constructor(fields) {
    this.screenId = fields.screenId;
    this.mediaId = fields.mediaId ?? null;
    this.rendererType = fields.rendererType ?? RENDERER_TYPES.BLOCK;
    this.mountType = fields.mountType ?? MOUNT_TYPES.BLOCK;
    this.dimensionId = fields.dimensionId;
    this.position = { x: fields.position.x, y: fields.position.y, z: fields.position.z };
    this.facing = fields.facing ?? 0;
    this.playbackState = fields.playbackState ?? (this.mediaId ? PLAYBACK_STATES.STOPPED : PLAYBACK_STATES.IDLE);
    this.playbackPosition = fields.playbackPosition ?? 0;
    this.volume = fields.volume ?? 1;
    this.loop = fields.loop ?? false;
    this.scale = fields.scale ?? 1;
    this.screenWidth = fields.screenWidth ?? 0;
    this.screenHeight = fields.screenHeight ?? 0;
    this.creationTime = fields.creationTime ?? 0;
    // 置いた人 (プレイヤーの ID と名前)。操作できるのは持ち主とオペレーター (main.js の canControlScreen)。
    // v6.41.0 で置いたスクリーンには無い (null)
    this.ownerId = fields.ownerId ?? null;
    this.ownerName = fields.ownerName ?? null;
    // 最後まで再生したとき (ループなら 1 周ごと) に実行するコマンド (地図の仕掛け用)。無ければ null
    this.onEnd = fields.onEnd ?? null;
    // プレイリスト (動画 ID の並び) と、今どれを再生しているか (0 から。並びから再生していなければ -1)
    this.playlist = fields.playlist ? [...fields.playlist] : [];
    this.playlistIndex = fields.playlistIndex ?? -1;
    // 並びの次の動画へ切り替えている間 true (保存しない)。main.js はその間の状態をスコアに書かない
    this.switching = false;
    // 用意できない動画を飛ばしたことを、もう知らせたか (保存しない)。1 本うまく再生するか、並びを始め直すと戻る
    this.skipTold = false;
    // 今の画面の範囲 (無ければ null) と、前の画面のうち片付け終わっていない範囲
    this.box = fields.box ?? null;
    this.pendingClear = fields.pendingClear ?? [];
    // プロジェクター (mountType が PROJECTOR) の投影先 { cell, hit }。動画を選ぶたびに main.js が調べ直す。まだなら null
    this.projection = fields.projection ?? null;
    // 演出と連動 (EFFECTS)、時刻の出来事 [[秒, コマンド], ...] (時刻の順)、置いた光のブロックの位置 (片付け用)
    for (const name of EFFECT_NAMES) this[name] = fields[name] ?? EFFECTS[name].fallback;
    // 最後に届いたレッドストーンの信号がオンだったか (null = まだ届いていない)。読み直しで同じ信号がまた届いても動かさないため
    this.signal = fields.signal ?? null;
    this.cues = fields.cues ? fields.cues.map((cue) => [...cue]) : [];
    this.lights = fields.lights ? fields.lights.map((p) => ({ ...p })) : [];
    // 操作の途中 (準備・削除) の印。保存しない (開き直したら操作は終わっている)
    this.busy = null;
  }

  get locationKey() {
    return locationKey(this.dimensionId, this.position);
  }

  /** 作ったかもしれないブロックの範囲すべて。 */
  get ownedBoxes() {
    return this.box ? [this.box, ...this.pendingClear] : [...this.pendingClear];
  }

  toJSON() {
    return {
      v: STORAGE_VERSION,
      id: this.screenId,
      media: this.mediaId,
      renderer: this.rendererType,
      mount: this.mountType,
      dim: this.dimensionId,
      pos: [this.position.x, this.position.y, this.position.z],
      facing: this.facing,
      state: this.playbackState,
      at: Math.round(this.playbackPosition * 1000) / 1000,
      volume: this.volume,
      loop: this.loop,
      scale: this.scale,
      w: this.screenWidth,
      h: this.screenHeight,
      created: this.creationTime,
      box: this.box ? boxToArray(this.box) : null,
      pending: this.pendingClear.map(boxToArray),
      owner: this.ownerId ? [this.ownerId, this.ownerName ?? ""] : null,
      onend: this.onEnd,
      list: [...this.playlist],
      item: this.playlistIndex,
      proj: this.projection ? projectionToArray(this.projection) : null,
      ...Object.fromEntries(EFFECT_NAMES.map((name) => [name, this[name]])),
      signal: this.signal,
      cues: this.cues.map((cue) => [...cue]),
      lights: this.lights.map((p) => [p.x, p.y, p.z]),
    };
  }

  /**
   * 保存した値から作り直す。壊れた値 (型が違う・範囲の外・知らない版) なら null。
   * 再生中だったものは一時停止にする (ワールドを開き直したとき、勝手に再生を始めない)。
   */
  static fromJSON(value, limits = DEFAULT_LIMITS) {
    if (!value || typeof value !== "object" || value.v !== STORAGE_VERSION) return null;
    if (typeof value.id !== "string" || !SCREEN_ID.test(value.id)) return null;
    if (value.media !== null && (typeof value.media !== "string" || value.media.length === 0 || value.media.length > MAX_MEDIA_LENGTH)) {
      return null;
    }
    if (!Object.values(RENDERER_TYPES).includes(value.renderer)) return null;
    if (!Object.values(MOUNT_TYPES).includes(value.mount)) return null;
    if (typeof value.dim !== "string" || value.dim.length === 0 || value.dim.length > 64) return null;
    if (!Array.isArray(value.pos) || value.pos.length !== 3 || !value.pos.every(isCoordinate)) return null;
    if (![0, 1, 2, 3].includes(value.facing)) return null;
    if (!Object.values(PLAYBACK_STATES).includes(value.state)) return null;
    if (!Number.isFinite(value.at) || value.at < 0) return null;
    if (!Number.isFinite(value.volume) || value.volume < 0 || value.volume > 1) return null;
    if (typeof value.loop !== "boolean") return null;
    if (!Number.isInteger(value.scale) || value.scale < 1 || value.scale > limits.maxScale) return null;
    if (!Number.isInteger(value.w) || value.w < 0 || !Number.isInteger(value.h) || value.h < 0) return null;
    if (!Number.isFinite(value.created)) return null;
    const box = value.box === null ? null : boxFromArray(value.box);
    if (value.box !== null && !box) return null;
    if (!Array.isArray(value.pending)) return null;
    const pendingClear = value.pending.map(boxFromArray);
    if (pendingClear.some((b) => !b)) return null;
    // 持ち主は v6.41.0 の保存には無い (undefined)
    const owner = value.owner ?? null;
    if (owner !== null && !(Array.isArray(owner) && owner.length === 2 && owner.every((s) => typeof s === "string" && s.length <= 64)
                            && owner[0].length > 0)) return null;
    // 終わったときのコマンドは v6.42 までの保存には無い (undefined)。おかしな値 (上限の違う版の保存など) でもスクリーンは捨てず、
    // コマンドだけ無しにする (捨てるとスクリーンのブロックまで消える)
    let onEnd = value.onend ?? null;
    if (onEnd !== null && !(typeof onEnd === "string" && onEnd.length > 0 && onEnd.length <= MAX_ON_END_LENGTH)) onEnd = null;
    // プレイリストも v6.42 までの保存には無い。おかしな値でもスクリーンは捨てず、並びを空・位置を -1 にする
    const playlist = value.list === undefined ? [] : validPlaylist(value.list) ?? [];
    const item = value.item;
    const playlistIndex = Number.isInteger(item) && item >= 0 && item < playlist.length ? item : -1;
    // 投影先は v6.45 までの保存には無い (undefined)。形の壊れたものは、ほかの壊れた値と同じく記録ごと捨てる
    const projection = value.proj === undefined || value.proj === null ? null : projectionFromArray(value.proj);
    if (projection === undefined) return null;
    // 演出と連動は v6.47 までの保存には無い。おかしな値は、その値だけ既定に戻す
    const effects = Object.fromEntries(EFFECT_NAMES.map((name) => [name, validEffect(name, value[name])]));
    let state = value.state;
    if (state === PLAYBACK_STATES.PLAYING) state = PLAYBACK_STATES.PAUSED;
    if (!value.media) state = PLAYBACK_STATES.IDLE;
    return new ScreenSession({
      screenId: value.id, mediaId: value.media, rendererType: value.renderer, mountType: value.mount, dimensionId: value.dim,
      position: { x: value.pos[0], y: value.pos[1], z: value.pos[2] }, facing: value.facing, playbackState: state,
      playbackPosition: value.at, volume: value.volume, loop: value.loop, scale: value.scale, screenWidth: value.w,
      screenHeight: value.h, creationTime: value.created, box, pendingClear,
      ownerId: owner ? owner[0] : null, ownerName: owner ? owner[1] : null, onEnd, playlist, playlistIndex, projection,
      ...effects, signal: typeof value.signal === "boolean" ? value.signal : null,
      cues: validCues(value.cues) ?? [], lights: lightsFromArray(value.lights),
    });
  }
}

/** 設置済みのスクリーンの表。ID と位置の両方で引ける。 */
export class ScreenRegistry {
  constructor(limits = DEFAULT_LIMITS) {
    this.limits = limits;
    this.byId = new Map();
    this.byLocation = new Map();
  }

  get size() {
    return this.byId.size;
  }

  /** 登録する。{ ok: true } か、{ ok: false, reason: "duplicate_id" | "location_taken" | "limit" }。 */
  register(session) {
    if (this.byId.has(session.screenId)) return { ok: false, reason: "duplicate_id" };
    if (this.byLocation.has(session.locationKey)) return { ok: false, reason: "location_taken" };
    if (this.byId.size >= this.limits.maxScreens) return { ok: false, reason: "limit" };
    this.byId.set(session.screenId, session);
    this.byLocation.set(session.locationKey, session.screenId);
    return { ok: true };
  }

  /** 登録を外して、外したスクリーンを返す (無ければ null)。 */
  unregister(screenId) {
    const session = this.byId.get(screenId);
    if (!session) return null;
    this.byId.delete(screenId);
    if (this.byLocation.get(session.locationKey) === screenId) this.byLocation.delete(session.locationKey);
    return session;
  }

  get(screenId) {
    return this.byId.get(screenId) ?? null;
  }

  getAt(dimensionId, position) {
    const id = this.byLocation.get(locationKey(dimensionId, position));
    return id ? this.byId.get(id) ?? null : null;
  }

  list() {
    return [...this.byId.values()];
  }

  /** 同じディメンションで、箱 box が作ったかもしれない範囲と重なるスクリーン (exceptId 以外)。無ければ null。 */
  findOverlap(dimensionId, box, exceptId = null) {
    for (const session of this.byId.values()) {
      if (session.screenId === exceptId || session.dimensionId !== dimensionId) continue;
      if (session.ownedBoxes.some((owned) => boxesIntersect(owned, box))) return session;
      // スクリーンの操作のブロックそのものにも重ねない
      if (boxContains(box, session.position)) return session;
    }
    return null;
  }

  /** まだ使われていない ID を作る (保存した通し番号 next から)。返すのは [id, 次の通し番号]。 */
  allocateId(next) {
    let n = Number.isInteger(next) && next > 0 ? next : 1;
    while (this.byId.has(`s${n}`)) n++;
    return [`s${n}`, n + 1];
  }
}

/**
 * 1 tick の描画の予算を、描くものがあるスクリーンで分ける。runInterval は 1 つだけ持ち、描くものが無い状態が
 * idleStopTicks 続いたら止める (使っていないタイマーを残さない)。描くものができたら ensureRunning で動かし直す。
 *
 * sources: () => 描画するもの { key, wantsTick(), tick(budget) } の配列。budget は { timeMs, maxYields }。
 *   1 つだけなら予算は全部 (以前の 1 画面と同じ)。複数なら、残りの時間を残りの数で割る。順番は tick ごとにずらす (公平に)。
 * あるスクリーンの tick が例外を投げても、ほかのスクリーンの tick は続ける (onError に渡す)。
 */
export class PlaybackScheduler {
  /** everyTick: 描くものがある tick ごとに、予算を分ける前に 1 回呼ぶ (描画の予算の外の軽い仕事。budgetMs を変えてもよい)。 */
  constructor({ runInterval, clearRun, now = () => Date.now(), sources, budgetMs = 30, maxYields = 8, minSliceMs = 2,
                idleStopTicks = 100, onError = null, everyTick = null }) {
    this.everyTick = everyTick;
    this.runInterval = runInterval;
    this.clearRun = clearRun;
    this.now = now;
    this.sources = sources;
    this.budgetMs = budgetMs;
    this.maxYields = maxYields;
    this.minSliceMs = minSliceMs;
    this.idleStopTicks = idleStopTicks;
    this.onError = onError;
    this.intervalId = null;
    this.idleTicks = 0;
    this.rotation = 0;
    this.stats = { ticks: 0, started: 0, stopped: 0, lastActive: 0, maxTickMs: 0, errors: 0 };
  }

  get running() {
    return this.intervalId !== null;
  }

  /** 動いていなければ runInterval を 1 つ登録する (何度呼んでも 1 つ)。 */
  ensureRunning() {
    this.idleTicks = 0;
    if (this.intervalId !== null) return;
    this.intervalId = this.runInterval(() => this.tickOnce(), 1);
    this.stats.started++;
  }

  stop() {
    if (this.intervalId === null) return;
    try {
      this.clearRun?.(this.intervalId);
    } catch (e) { /* もう無い */ }
    this.intervalId = null;
    this.stats.stopped++;
  }

  /** 1 tick 分 (runInterval から呼ばれる。テストからも呼べる)。 */
  tickOnce() {
    this.stats.ticks++;
    const active = [];
    for (const source of this.sources()) {
      try {
        if (source.wantsTick()) active.push(source);
      } catch (e) {
        this.reportError(source, e);
      }
    }
    this.stats.lastActive = active.length;
    if (active.length === 0) {
      if (++this.idleTicks >= this.idleStopTicks) this.stop();
      return;
    }
    this.idleTicks = 0;
    try {
      this.everyTick?.();
    } catch (e) {
      this.reportError({ key: "every_tick" }, e);
    }
    const count = active.length;
    const start = this.rotation++ % count;
    const maxYields = Math.max(1, Math.floor(this.maxYields / count));
    const tickStart = this.now();
    for (let i = 0; i < count; i++) {
      const source = active[(start + i) % count];
      const remaining = Math.max(0, this.budgetMs - (this.now() - tickStart));
      const timeMs = Math.max(this.minSliceMs, remaining / (count - i));
      try {
        source.tick({ timeMs, maxYields });
      } catch (e) {
        this.reportError(source, e);
      }
    }
    this.stats.maxTickMs = Math.max(this.stats.maxTickMs, this.now() - tickStart);
  }

  reportError(source, error) {
    this.stats.errors++;
    if (this.onError) {
      try {
        this.onError(source, error);
      } catch (e) { /* 知らせる側の失敗で止めない */ }
    }
  }
}

/** 失敗の結果。reason はプレイヤーに見せる文の鍵 (screen.error.<reason>)。detail は文に入れる値。 */
function fail(reason, detail = []) {
  return { ok: false, reason, detail };
}

/**
 * すべてのスクリーンの登録・操作・保存。操作は { ok, reason } を返す (Promise のものもある)。
 *
 * storage: { read(key) → 文字列 | undefined, write(key, 文字列 | undefined) }。undefined を書くと消す。
 *   1 つのスクリーンを 1 つの鍵 (<prefix>screen.<id>) に、一覧と通し番号を <prefix>screens に保存する
 *   (ワールドの動的プロパティは 1 つ 32 KB までなので、まとめて 1 つにしない)。
 * createRenderer(session) → レンダラー (RENDERER_CONTRACT)。描画方式ごとに main.js が作る。
 * checkMount(session) → "ok" | "missing" | "unknown"。スクリーンのブロックがまだあるか ("unknown" は読み込まれていない)。
 */
export class ScreenManager {
  constructor({ storage, createRenderer, checkMount = () => "ok", scheduler = null, now = () => Date.now(),
                limits = DEFAULT_LIMITS, keyPrefix = "bvp:", log = () => {}, onDropped = () => {},
                scaleFor = (session) => session.scale }) {
    // 並びの次の動画を、どの大きさで用意するか (main.js は動画ごとに置ける大きさを選ぶ)
    this.scaleFor = scaleFor;
    // 読み戻せなかった (壊れた) 記録の、ブロックを置いたかもしれない範囲 (dimensionId, boxes)。main.js が片付け残しに入れる
    this.onDropped = onDropped;
    this.storage = storage;
    this.createRenderer = createRenderer;
    this.checkMount = checkMount;
    this.scheduler = scheduler;
    this.now = now;
    this.limits = limits;
    this.indexKey = `${keyPrefix}screens`;
    this.sessionKeyPrefix = `${keyPrefix}screen.`;
    this.log = log;
    this.registry = new ScreenRegistry(limits);
    this.renderers = new Map();
    this.nextId = 1;
    this.restored = false;
    this.housekeepingTicks = 0;
    // 状態の変化・終わり・削除を外 (main.js のスコアボードと、終わったときのコマンド) へ知らせる。
    // event: { type: "state", session } (保存するたび) / { type: "ended", session } / { type: "removed", screenId, removed: session }
    //   / { type: "skipped", ... } (用意できない動画を飛ばした) / { type: "jump", session, at, keepCues } (再生の位置が続きでない所へ移った)
    this.onChange = null;
  }

  /** onChange へ知らせる (知らせた先の失敗で、スクリーンの操作は止めない)。 */
  emit(event) {
    if (!this.onChange) return;
    try {
      this.onChange(event);
    } catch (e) {
      this.log(`screen onChange failed: ${e}`);
    }
  }

  // --- 保存と復元 ---

  sessionKey(screenId) {
    return `${this.sessionKeyPrefix}${screenId}`;
  }

  /** 保存した一覧から、すべてのスクリーンを読み直す (1 回だけ)。壊れたものは捨てて数を返す。 */
  restore() {
    if (this.restored) return { restored: 0, dropped: 0 };
    this.restored = true;
    let index = null;
    try {
      index = JSON.parse(this.storage.read(this.indexKey) ?? "null");
    } catch (e) {
      index = null;
    }
    if (!index || typeof index !== "object" || !Array.isArray(index.ids)) {
      return { restored: 0, dropped: index === null ? 0 : 1 };
    }
    this.nextId = Number.isInteger(index.next) && index.next > 0 ? index.next : 1;
    let restored = 0;
    let dropped = 0;
    for (const id of index.ids) {
      let session = null;
      try {
        session = typeof id === "string" ? ScreenSession.fromJSON(JSON.parse(this.storage.read(this.sessionKey(id)) ?? "null"), this.limits) : null;
      } catch (e) {
        session = null;
      }
      if (!session || session.screenId !== id || !this.registry.register(session).ok) {
        dropped++;
        this.log(`dropped a broken or duplicate screen record: ${id}`);
        // 置いたブロックは残る。持ち主の無いブロックの壁が、その場所に次の画面を置くのをずっと断っていた (#199)。
        // 範囲が読めれば片付けに回す
        const boxes = typeof id === "string" ? this.salvageBoxes(id) : null;
        if (boxes && boxes.boxes.length > 0) {
          try {
            this.onDropped(boxes.dimensionId, boxes.boxes);
          } catch (e) { /* 片付けられなくても、読み込みは続ける */ }
        }
        continue;
      }
      restored++;
      // 再生中で保存されていたもの (ワールドを閉じたとき再生中だった) は、一時停止にしたことを保存し直す
      if (session.playbackState !== PLAYBACK_STATES.PLAYING) {
        try {
          if (JSON.parse(this.storage.read(this.sessionKey(id)) ?? "null")?.state === PLAYBACK_STATES.PLAYING) this.save(session);
        } catch (e) { /* 読めたものだけ */ }
      }
    }
    // 同じ番号を二度使わないよう、通し番号は登録済みの最大より後ろにする
    for (const session of this.registry.list()) {
      this.nextId = Math.max(this.nextId, Number(session.screenId.slice(1)) + 1);
    }
    if (dropped > 0) this.saveIndex();
    return { restored, dropped };
  }

  /** 壊れた記録から、ブロックを置いたかもしれない範囲 ({ dimensionId, boxes }) を読めるだけ読む。読めなければ null。 */
  salvageBoxes(id) {
    let value;
    try {
      value = JSON.parse(this.storage.read(this.sessionKey(id)) ?? "null");
    } catch (e) {
      return null;
    }
    if (!value || typeof value !== "object" || typeof value.dim !== "string" || value.dim.length === 0 || value.dim.length > 64) {
      return null;
    }
    const boxes = [value.box, ...(Array.isArray(value.pending) ? value.pending : [])]
      .filter((b) => b !== null && b !== undefined).map(boxFromArray).filter((b) => b);
    return { dimensionId: value.dim, boxes };
  }

  saveIndex() {
    this.storage.write(this.indexKey, JSON.stringify({ v: STORAGE_VERSION, next: this.nextId, ids: this.registry.list().map((s) => s.screenId) }));
  }

  save(session) {
    if (this.registry.get(session.screenId) !== session) return;
    this.storage.write(this.sessionKey(session.screenId), JSON.stringify(session.toJSON()));
    this.emit({ type: "state", session });
  }

  // --- 登録と削除 ---

  /** スクリーンを登録する (動画はまだ無い)。{ ok, session } か失敗。同じ位置に既にあれば、それを返す (ok, existing)。 */
  create({ dimensionId, position, facing = 0, mountType = MOUNT_TYPES.BLOCK, rendererType = RENDERER_TYPES.BLOCK }) {
    this.restore();
    if (typeof dimensionId !== "string" || !position || ![position.x, position.y, position.z].every(isCoordinate)) {
      return fail("invalid_position");
    }
    if (![0, 1, 2, 3].includes(facing)) return fail("invalid_position");
    if (!Object.values(MOUNT_TYPES).includes(mountType) || !Object.values(RENDERER_TYPES).includes(rendererType)) {
      return fail("invalid_type");
    }
    const existing = this.registry.getAt(dimensionId, position);
    if (existing) return { ok: true, session: existing, existing: true };
    if (this.registry.size >= this.limits.maxScreens) return fail("too_many_screens", [this.limits.maxScreens]);
    const [screenId, next] = this.registry.allocateId(this.nextId);
    const session = new ScreenSession({
      screenId, dimensionId, position, facing, mountType, rendererType, creationTime: this.now(), redstone: NEW_SCREEN_REDSTONE,
    });
    const result = this.registry.register(session);
    if (!result.ok) return fail(result.reason === "limit" ? "too_many_screens" : "invalid_position", [this.limits.maxScreens]);
    this.nextId = next;
    this.save(session);
    this.saveIndex();
    return { ok: true, session };
  }

  /** 持ち主 (置いた人) を決める。もう持ち主がいれば変えない。 */
  setOwner(screenId, ownerId, ownerName) {
    const session = this.get(screenId);
    if (!session || typeof ownerId !== "string" || ownerId.length === 0) return false;
    if (session.ownerId) return session.ownerId === ownerId;
    session.ownerId = ownerId.slice(0, 64);
    session.ownerName = String(ownerName ?? "").slice(0, 64);
    this.save(session);
    return true;
  }

  get(screenId) {
    this.restore();
    return this.registry.get(screenId);
  }

  at(dimensionId, position) {
    this.restore();
    return this.registry.getAt(dimensionId, position);
  }

  list() {
    this.restore();
    return this.registry.list();
  }

  /** 同じディメンションで box と重なるスクリーン (exceptId 以外)。 */
  findOverlap(dimensionId, box, exceptId = null) {
    this.restore();
    return this.registry.findOverlap(dimensionId, box, exceptId);
  }

  /** レンダラー (無ければ作る)。描画方式が変わったら作り直す。 */
  rendererFor(session) {
    let renderer = this.renderers.get(session.screenId);
    if (renderer && renderer.rendererType !== session.rendererType) {
      this.renderers.delete(session.screenId);
      renderer = null;
    }
    if (!renderer) {
      renderer = this.createRenderer(session);
      renderer.rendererType = session.rendererType;
      renderer.onFinished = () => this.handleFinished(session.screenId);
      this.renderers.set(session.screenId, renderer);
    }
    return renderer;
  }

  /**
   * スクリーンを削除する。再生を止め、作ったブロックを片付けてから表から外す。片付けが終わらなかった範囲
   * (読み込まれていないなど) があれば { ok: true, pending: true } (表からは外し、片付けはレンダラーに任せる)。
   */
  async remove(screenId, { clearBlocks = true } = {}) {
    this.restore();
    const session = this.registry.get(screenId);
    if (!session) return fail("no_screen");
    if (session.busy === "removing") return fail("busy");
    session.busy = "removing";
    const renderer = this.renderers.get(screenId) ?? (session.ownedBoxes.length > 0 ? this.rendererFor(session) : null);
    let pending = false;
    if (renderer) {
      try {
        const result = await renderer.release({ clearBlocks });
        pending = !!result?.pending;
      } catch (e) {
        pending = true;
        this.log(`failed to release screen ${screenId}: ${e}`);
      }
    }
    this.renderers.delete(screenId);
    this.registry.unregister(screenId);
    this.storage.write(this.sessionKey(screenId), undefined);
    this.emit({ type: "removed", screenId, removed: session });
    this.saveIndex();
    session.busy = null;
    session.playbackState = PLAYBACK_STATES.IDLE;
    return { ok: true, pending, session };
  }

  // --- 再生の操作 ---

  /** 再生中のスクリーンの数 (exceptId 以外)。 */
  playingCount(exceptId = null) {
    let count = 0;
    for (const session of this.registry.list()) {
      if (session.screenId !== exceptId && session.playbackState === PLAYBACK_STATES.PLAYING) count++;
    }
    return count;
  }

  /** 操作できるスクリーンか (あって、準備・削除の途中でない)。できなければ失敗の結果、できれば null。 */
  checkUsable(session) {
    if (!session || this.registry.get(session.screenId) !== session) return fail("no_screen");
    if (session.busy) return fail("busy");
    return null;
  }

  /**
   * 動画を選ぶ (切り替える)。レンダラーが置く場所を調べて空の画面を用意する (Promise)。scale を渡すと大きさも変える。
   * 失敗したときは前の動画と画面のまま。
   */
  async setMedia(screenId, mediaId, { scale = null, keepPlaylist = false } = {}) {
    this.restore();
    const session = this.registry.get(screenId);
    const unusable = this.checkUsable(session);
    if (unusable) return unusable;
    if (typeof mediaId !== "string" || mediaId.length === 0) return fail("no_media", [String(mediaId)]);
    const targetScale = scale ?? session.scale;
    if (!Number.isInteger(targetScale) || targetScale < 1 || targetScale > this.limits.maxScale) return fail("invalid_scale");
    session.busy = "preparing";
    const renderer = this.rendererFor(session);
    let result;
    try {
      result = await renderer.prepare(mediaId, { scale: targetScale });
    } catch (e) {
      result = fail("render_error", [String(e?.message ?? e).slice(0, 120)]);
    }
    // 削除が始まっていたら (busy は "removing")、その印は削除が下ろす
    if (session.busy === "preparing") session.busy = null;
    // 準備の間に削除されていたら何もしない (レンダラーは削除で片付け済み)
    if (this.registry.get(screenId) !== session) return fail("no_screen");
    if (!result?.ok) return result ?? fail("render_error");
    const oldBox = session.box;
    session.mediaId = mediaId;
    session.scale = targetScale;
    session.screenWidth = result.width;
    session.screenHeight = result.height;
    session.box = result.box ?? null;
    if (oldBox && !(session.box && sameBox(oldBox, session.box)) && !session.pendingClear.some((b) => sameBox(b, oldBox))) {
      // 前の画面の範囲はレンダラーが片付ける。終わるまでは「作ったかもしれない範囲」として覚えておく
      session.pendingClear.push(oldBox);
    }
    if (Array.isArray(result.cleared)) {
      session.pendingClear = session.pendingClear.filter((b) => !result.cleared.some((c) => sameBox(b, c)));
    }
    session.playbackState = PLAYBACK_STATES.STOPPED;
    session.playbackPosition = 0;
    // 1 本を直接選んだら、並びの外になる (並びそのものは変えない)
    if (!keepPlaylist) session.playlistIndex = -1;
    this.save(session);
    return { ok: true, session };
  }

  /** 大きさを変える (画面を用意し直して、同じ位置から続ける)。 */
  async changeScale(screenId, scale) {
    this.restore();
    const session = this.registry.get(screenId);
    if (!session?.mediaId) return fail(session ? "no_media_selected" : "no_screen");
    const wasPlaying = session.playbackState === PLAYBACK_STATES.PLAYING;
    const at = this.rendererFor(session).position();
    const result = await this.setMedia(screenId, session.mediaId, { scale, keepPlaylist: true });
    if (!result.ok) return result;
    if (wasPlaying && !this.play(screenId).ok) return result;
    if (at > 0) this.seek(screenId, at);
    return result;
  }

  /** 再生する (止めた位置から。fromStart なら先頭から)。 */
  play(screenId, { fromStart = false } = {}) {
    this.restore();
    const session = this.registry.get(screenId);
    const unusable = this.checkUsable(session);
    if (unusable) return unusable;
    if (!session.mediaId) return fail("no_media_selected");
    if (session.playbackState !== PLAYBACK_STATES.PLAYING && this.playingCount(screenId) >= this.limits.maxPlaying) {
      return fail("too_many_playing", [this.limits.maxPlaying]);
    }
    const renderer = this.rendererFor(session);
    // 最後まで再生して止まったものは、先頭から (画像モードは最後のまとまりだけを、開き直した後のブロックモードは最後の絵だけを
    // くり返していた: 実機 2026-12-23)
    const finished = session.playbackState === PLAYBACK_STATES.PAUSED && session.playbackPosition >= renderer.duration();
    const start = fromStart || finished || session.playbackState === PLAYBACK_STATES.STOPPED
      || session.playbackState === PLAYBACK_STATES.IDLE;
    try {
      renderer.setVolume(session.volume);
      renderer.play({ fromStart: start, position: start ? 0 : session.playbackPosition });
    } catch (e) {
      return fail("render_error", [String(e?.message ?? e).slice(0, 120)]);
    }
    session.playbackState = PLAYBACK_STATES.PLAYING;
    if (start) {
      session.playbackPosition = 0;
      this.emit({ type: "jump", session, at: 0 });
    }
    this.save(session);
    this.scheduler?.ensureRunning();
    return { ok: true, session };
  }

  pause(screenId) {
    this.restore();
    const session = this.registry.get(screenId);
    const unusable = this.checkUsable(session);
    if (unusable) return unusable;
    if (session.playbackState !== PLAYBACK_STATES.PLAYING) return fail("not_playing");
    const renderer = this.rendererFor(session);
    renderer.pause();
    session.playbackPosition = renderer.position();
    session.playbackState = PLAYBACK_STATES.PAUSED;
    this.save(session);
    return { ok: true, session };
  }

  /** 止めて画面を空にする (動画は選んだまま。次の再生は先頭から)。 */
  stop(screenId) {
    this.restore();
    const session = this.registry.get(screenId);
    const unusable = this.checkUsable(session);
    if (unusable) return unusable;
    if (!session.mediaId) return fail("no_media_selected");
    const renderer = this.rendererFor(session);
    renderer.stop();
    session.playbackState = PLAYBACK_STATES.STOPPED;
    session.playbackPosition = 0;
    this.save(session);
    return { ok: true, session };
  }

  /**
   * seconds 秒へ移る (再生中なら続けて再生、そうでなければ一時停止の状態でその画面を出す)。
   * keepCues: 音と映像をそろえ直すために戻るだけのとき。もう動かした時刻の出来事を、くり返さない。
   */
  seek(screenId, seconds, { keepCues = false } = {}) {
    this.restore();
    const session = this.registry.get(screenId);
    const unusable = this.checkUsable(session);
    if (unusable) return unusable;
    if (!session.mediaId) return fail("no_media_selected");
    if (!Number.isFinite(seconds) || seconds < 0) return fail("invalid_seek");
    const renderer = this.rendererFor(session);
    const target = Math.min(seconds, Math.max(0, renderer.duration()));
    const wasPlaying = session.playbackState === PLAYBACK_STATES.PLAYING;
    renderer.seek(target, { resume: wasPlaying });
    session.playbackPosition = target;
    this.emit({ type: "jump", session, at: target, keepCues });
    if (!wasPlaying) session.playbackState = PLAYBACK_STATES.PAUSED;
    this.save(session);
    if (wasPlaying) this.scheduler?.ensureRunning();
    return { ok: true, session };
  }

  setVolume(screenId, volume) {
    this.restore();
    const session = this.registry.get(screenId);
    const unusable = this.checkUsable(session);
    if (unusable) return unusable;
    if (!Number.isFinite(volume)) return fail("invalid_volume");
    session.volume = Math.min(1, Math.max(0, volume));
    this.renderers.get(screenId)?.setVolume(session.volume);
    this.save(session);
    return { ok: true, session };
  }

  setLoop(screenId, loop) {
    this.restore();
    const session = this.registry.get(screenId);
    const unusable = this.checkUsable(session);
    if (unusable) return unusable;
    session.loop = !!loop;
    this.save(session);
    return { ok: true, session };
  }

  /** 終わったときのコマンドを登録する (null なら消す)。 */
  setOnEnd(screenId, command) {
    this.restore();
    const session = this.registry.get(screenId);
    if (!session) return fail("no_screen");
    const text = command === null || command === undefined ? null : String(command).trim() || null;
    if (text !== null && text.length > MAX_ON_END_LENGTH) return fail("on_end_too_long", [MAX_ON_END_LENGTH]);
    session.onEnd = text;
    this.save(session);
    return { ok: true, session };
  }

  // --- 演出と連動 ---

  /** 演出と連動の設定 (EFFECT_NAMES のどれか) を変える。 */
  setEffect(screenId, name, value) {
    this.restore();
    const session = this.registry.get(screenId);
    if (!session) return fail("no_screen");
    if (!EFFECT_NAMES.includes(name) || !EFFECTS[name].valid(value)) return fail("invalid_effect");
    session[name] = value;
    this.save(session);
    return { ok: true, session };
  }

  /** 再生の at 秒に実行するコマンドを足す。 */
  addCue(screenId, at, command) {
    this.restore();
    const session = this.registry.get(screenId);
    if (!session) return fail("no_screen");
    if (session.cues.length >= MAX_CUES) return fail("too_many_cues", [MAX_CUES]);
    const cues = validCues([...session.cues, [at, command]]);
    if (!cues) return fail("invalid_cue");
    session.cues = cues;
    this.save(session);
    return { ok: true, session };
  }

  /** 時刻の出来事の index 番目 (0 から) を消す。"all" なら全部。 */
  removeCue(screenId, index) {
    this.restore();
    const session = this.registry.get(screenId);
    if (!session) return fail("no_screen");
    if (index !== "all" && !(Number.isInteger(index) && index >= 0 && index < session.cues.length)) {
      return fail("cue_bad_index", [Number(index) + 1]);
    }
    session.cues = index === "all" ? [] : session.cues.filter((_, i) => i !== index);
    this.save(session);
    return { ok: true, session };
  }

  // --- プレイリスト (動画の並び) の編集 ---

  /** 並びの最後に足す (再生はしない)。 */
  addToPlaylist(screenId, mediaId) {
    const session = this.registry.get(screenId);
    if (!session) return fail("no_screen");
    if (session.busy || session.switching) return fail("busy");
    if (typeof mediaId !== "string" || mediaId.length === 0 || mediaId.length > MAX_MEDIA_LENGTH) return fail("no_media", [String(mediaId)]);
    if (session.playlist.length >= MAX_PLAYLIST_LENGTH) return fail("playlist_full", [MAX_PLAYLIST_LENGTH]);
    session.playlist.push(mediaId);
    this.save(session);
    return { ok: true, session };
  }

  /** 並びの index 番目 (0 から) を外す。今の 1 本を外したら、並びの外 (-1) になる (今の動画はそのまま)。 */
  removeFromPlaylist(screenId, index) {
    const session = this.registry.get(screenId);
    if (!session) return fail("no_screen");
    if (session.busy || session.switching) return fail("busy");
    if (!Number.isInteger(index) || index < 0 || index >= session.playlist.length) return fail("playlist_bad_index", [index + 1]);
    session.playlist.splice(index, 1);
    if (index === session.playlistIndex) session.playlistIndex = -1;
    else if (index < session.playlistIndex) session.playlistIndex -= 1;
    this.save(session);
    return { ok: true, session };
  }

  /** 並びの index 番目を 1 つ上 (delta -1) か下 (+1) へ動かす。今の位置は同じ動画についていく。 */
  movePlaylistItem(screenId, index, delta) {
    const session = this.registry.get(screenId);
    if (!session) return fail("no_screen");
    if (session.busy || session.switching) return fail("busy");
    const to = index + delta;
    if (!Number.isInteger(index) || (delta !== 1 && delta !== -1) || index < 0 || to < 0 || to >= session.playlist.length) {
      return fail("playlist_bad_index", [index + 1]);
    }
    const list = session.playlist;
    [list[index], list[to]] = [list[to], list[index]];
    if (session.playlistIndex === index) session.playlistIndex = to;
    else if (session.playlistIndex === to) session.playlistIndex = index;
    this.save(session);
    return { ok: true, session };
  }

  /** 並びを空にする。 */
  clearPlaylist(screenId) {
    const session = this.registry.get(screenId);
    if (!session) return fail("no_screen");
    if (session.busy || session.switching) return fail("busy");
    session.playlist = [];
    session.playlistIndex = -1;
    this.save(session);
    return { ok: true, session };
  }

  // --- プレイリストからの再生 ---

  /** 並びの index 番目 (0 から) から再生する。用意できない動画は飛ばす。 */
  async playFromPlaylist(screenId, index = 0) {
    this.restore();
    const session = this.registry.get(screenId);
    const unusable = this.checkUsable(session);
    if (unusable) return unusable;
    if (session.playlist.length === 0) return fail("playlist_empty");
    if (!Number.isInteger(index) || index < 0 || index >= session.playlist.length) return fail("playlist_bad_index", [index + 1]);
    session.skipTold = false;
    return this.playListFrom(session, index);
  }

  /** 並びの次 (delta +1) か前 (-1) へ。端では、ループならもう一方の端へ、そうでなければ断る。 */
  async stepPlaylist(screenId, delta) {
    this.restore();
    const session = this.registry.get(screenId);
    const unusable = this.checkUsable(session);
    if (unusable) return unusable;
    const n = session.playlist.length;
    if (session.playlistIndex < 0 || session.playlistIndex >= n) return fail("not_in_playlist");
    let to = session.playlistIndex + delta;
    if (to < 0 || to >= n) {
      if (!session.loop) return fail("playlist_end");
      to = (to + n) % n;
    }
    session.skipTold = false;
    return this.playListFrom(session, to);
  }

  /**
   * 並びの start 番目から、用意できる 1 本を探して先頭から再生する (並びの本数まで試す。最後を越えるのはループのときだけ)。
   * 用意できない 1 本は { type: "skipped" } で知らせる。全部だめなら、今の状態のまま止める。
   */
  async playListFrom(session, start) {
    try {
      return await this.playListFromInner(session, start);
    } finally {
      // 途中で例外が出ても、切り替え中の印は残さない (残るとスコアが書かれなくなる)
      session.switching = false;
    }
  }

  async playListFromInner(session, start) {
    const n = session.playlist.length;
    let index = start;
    let last = fail("playlist_empty");
    for (let tries = 0; tries < n; tries++) {
      if (index >= n) {
        if (!session.loop) break;
        index = 0;
      }
      const mediaId = session.playlist[index];
      session.switching = true;
      const result = await this.setMedia(session.screenId, mediaId, { scale: this.scaleFor(session, mediaId), keepPlaylist: true });
      if (this.registry.get(session.screenId) !== session) return fail("no_screen");
      // ほかの操作の用意中 (busy) は、この 1 本が悪いのではない。飛ばしと数えずにやめる
      if (!result.ok && result.reason === "busy") return result;
      if (result.ok) {
        session.playlistIndex = index;
        const played = this.play(session.screenId, { fromStart: true });
        session.switching = false;
        this.save(session);
        return played.ok ? { ok: true, session } : played;
      }
      this.emit({ type: "skipped", session, mediaId, result, first: !session.skipTold });
      session.skipTold = true;
      last = result;
      index += 1;
    }
    session.switching = false;
    this.save(session);
    return last;
  }

  /** レンダラーが「最後まで再生した」と知らせたとき。ループなら先頭から、そうでなければ止めた状態にする。 */
  handleFinished(screenId) {
    const session = this.registry.get(screenId);
    if (!session) return;
    this.emit({ type: "ended", session });
    // 別の動画を用意している間に、前の動画が最後まで行った (次へ・動画を選ぶ・大きさを変える途中)。先は、その操作が決める
    if (session.busy || session.switching) return undefined;
    const renderer = this.renderers.get(screenId);
    // 並びから再生していて、並びが 2 本以上なら次へ (最後の 1 本の後は、ループなら 1 本目へ)
    const inList = session.playlistIndex >= 0 && session.playlistIndex < session.playlist.length;
    const next = session.playlistIndex + 1;
    if (inList && session.playlist.length > 1 && (next < session.playlist.length || session.loop)) {
      session.playbackPosition = renderer ? renderer.duration() : session.playbackPosition;
      session.playbackState = PLAYBACK_STATES.PAUSED;
      session.switching = true;
      return this.playListFrom(session, next);
    }
    if (session.loop && renderer) {
      renderer.play({ fromStart: true, position: 0 });
      session.playbackPosition = 0;
      this.emit({ type: "jump", session, at: 0 });
      session.playbackState = PLAYBACK_STATES.PLAYING;
    } else {
      session.playbackPosition = renderer ? renderer.duration() : session.playbackPosition;
      session.playbackState = PLAYBACK_STATES.PAUSED;
    }
    this.save(session);
  }

  // --- tick ごとの仕事 ---

  /** スケジューラーに渡す、描画するもの (レンダラーと、保存・見回りの仕事)。 */
  tickSources() {
    const sources = [];
    for (const [screenId, renderer] of this.renderers) {
      sources.push({ key: screenId, wantsTick: () => renderer.wantsTick(), tick: (budget) => renderer.tick(budget) });
    }
    sources.push({ key: "screen-housekeeping", wantsTick: () => this.playingCount() > 0, tick: () => this.housekeeping() });
    return sources;
  }

  /**
   * 再生中の位置を 2 秒ごとに保存し、5 秒ごとにスクリーンのブロックがまだあるか見る (壊された・爆発で消えたなど、
   * イベントを取りこぼしても片付ける)。
   */
  housekeeping() {
    this.housekeepingTicks++;
    if (this.housekeepingTicks % 40 === 0) {
      for (const session of this.registry.list()) {
        if (session.playbackState !== PLAYBACK_STATES.PLAYING) continue;
        const renderer = this.renderers.get(session.screenId);
        if (!renderer) continue;
        session.playbackPosition = renderer.position();
        this.save(session);
      }
    }
    if (this.housekeepingTicks % 100 === 0) this.validateMounts();
  }

  /** スクリーンのブロックが無くなったスクリーンを削除する。削除したものの ID を返す。 */
  validateMounts() {
    const removed = [];
    for (const session of this.registry.list()) {
      if (session.busy) continue;
      let status = "unknown";
      try {
        status = this.checkMount(session);
      } catch (e) {
        status = "unknown";
      }
      if (status === "missing") {
        removed.push(session.screenId);
        this.remove(session.screenId).catch((e) => this.log(`failed to remove screen ${session.screenId}: ${e}`));
      }
    }
    return removed;
  }
}
