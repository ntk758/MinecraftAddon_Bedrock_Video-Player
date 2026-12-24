/**
 * Block & Image Video Player - スクリーンの演出と連動を動かす役
 *
 * スクリーンの状態 (screen_system.js の ScreenManager) を見て、レッドストーンの信号で再生・一時停止し、時刻の出来事のコマンドを
 * 実行し、画面の色に合わせた光と粒を出し、ほかのアドオンへ知らせる。ブロックモード (main.js) と画像モード
 * (image_mode/image_screens.js) が同じものを使う。
 * このファイルは Minecraft の API を import しない (要るものは引数で受け取る。tests/js/screen_links_test.mjs)。
 */
import { glowPositions, lightPositions, particlePositions } from "./screen_effects.js";
import { CueRunner, eventMessage, redstoneAction } from "./screen_events.js";

// 光と粒を出し直す間隔 (tick)。0.5 秒
const EFFECT_TICKS = 10;
// 光の段階がこれより小さくしか変わらないうちは、光のブロックを置き直さない (ちらつきと負荷を抑える)
const MIN_LIGHT_STEP = 2;
// ワールドを開いてからこの間に届いた信号は、覚えるだけにする (回路の作り直しで届く。5 秒)
const SETTLE_TICKS = 100;
// 読み込まれていなくて片付けられなかった光を、片付け直す間隔 (tick) と、覚えておく数の上限
const LIGHT_RETRY_TICKS = 200;
const MAX_LEFT_LIGHTS = 256;

const LIGHT_BLOCK = "minecraft:light_block";
const AIR_BLOCK = "minecraft:air";

const cellKey = (p) => `${p.x},${p.y},${p.z}`;

/**
 * コマンド・ブロックの登録の失敗 error が「その名前はもう登録されている」(同じ接頭辞のほかのアドオンがある) か。
 * ブロックは BlockCustomComponentAlreadyRegisteredError (実機のコンテンツログで確かめた)、コマンドは CustomCommandError の
 * reason が "AlreadyRegistered" (API の説明による)。
 */
export function isAlreadyRegistered(error) {
  return /already\s*registered/i.test(`${error?.name} ${error?.reason} ${error}`);
}

/** スクリーン 1 つ分の、保存しない状態。 */
class LinkState {
  constructor(session) {
    // 知らせ終わった状態と、プレイリストの番号
    this.toldState = session.playbackState;
    this.toldItem = session.playlistIndex;
    this.ended = false;
    // 時刻の出来事の位置。null なら、次に動いた所から数え始める
    this.cues = null;
    this.nextEffectTick = 0;
    this.lightLevel = null;
  }
}

export class ScreenLinks {
  /**
   *   namespace                     アドオンの接頭辞 (粒の ID と知らせの ID)
   *   manager                       ScreenManager
   *   dimensionOf(id)               ディメンション (getBlock・setBlockType・spawnParticle)。無ければ null
   *   currentTick()                 今の tick
   *   colorOf(session)              今の画面の { r, g, b, light }。分からなければ null
   *   profileOf(session)            端末に合わせた調整 (playback_tuning.js の profileFor)
   *   later(callback, ticks)        ticks 後に callback を呼ぶ
   *   send(id, message)             スクリプトイベントを送る
   *   runCommand(session, command)  スクリーンの場所でコマンドを実行する
   *   colorVariables(color)         粒に渡す変数 (color は { red, green, blue }、0〜1)
   *   storage                       { read(key), write(key, value) }。片付けられなかった光の位置を残す
   *   onError(key, error)           失敗の記録 (再生は止めない)
   */
  constructor({ namespace, manager, dimensionOf, currentTick, colorOf, profileOf, later, send, runCommand, colorVariables, storage,
                random = Math.random, onError = () => {} }) {
    Object.assign(this, { namespace, manager, dimensionOf, currentTick, colorOf, profileOf, later, send, runCommand, colorVariables,
      storage, random, onError });
    this.states = new Map();
    this.settleUntil = 0;
    this.leftLightsKey = `${namespace}:left_lights`;
    this.leftLights = null;
    this.retryPlanned = false;
  }

  stateOf(session) {
    let state = this.states.get(session.screenId);
    if (!state) {
      state = new LinkState(session);
      this.states.set(session.screenId, state);
    }
    return state;
  }

  // --- 知らせ ---

  notify(session, type, extra = {}) {
    try {
      const position = this.manager.renderers.get(session.screenId)?.position() ?? session.playbackPosition;
      this.send(`${this.namespace}:event`, eventMessage({
        type, screen: Number(session.screenId.slice(1)), video: session.mediaId, at: position, ...extra,
      }));
    } catch (e) {
      this.onError("event", e);
    }
  }

  /** 字幕が変わった。 */
  subtitle(session, text) {
    this.notify(session, "subtitle", { text });
  }

  /** ScreenManager.onChange から、すべての知らせを渡す。 */
  onChange(event) {
    if (event.type === "removed") {
      this.clearLights(event.removed);
      this.states.delete(event.screenId);
      this.notify(event.removed, "removed");
      return;
    }
    const session = event.session;
    const state = this.stateOf(session);
    if (event.type === "jump") {
      if (event.keepCues) return;
      state.cues ??= new CueRunner();
      state.cues.reset(event.at);
    } else if (event.type === "ended") {
      // 終わりの近くの出来事は、最後のコマが描かれた後の tick が無くて残ることがある
      this.runCues(session, state, Infinity);
      this.notify(session, "ended");
      state.ended = true;
    } else if (event.type === "state") {
      this.stateChanged(session, state);
    }
  }

  /** 保存のたびに呼ばれる。変わったときだけ知らせる。 */
  stateChanged(session, state) {
    const playing = session.playbackState === "playing";
    if (!playing) state.nextEffectTick = 0;
    if (!(playing && session.ambient)) this.dropLights(session);
    // プレイリストの次の動画を用意している間の「停止」は、知らせない
    if (session.switching) return;
    if (session.playlistIndex !== state.toldItem) {
      state.toldItem = session.playlistIndex;
      if (session.playlistIndex >= 0) this.notify(session, "item", { index: session.playlistIndex + 1 });
    }
    const ended = state.ended;
    state.ended = false;
    const before = state.toldState;
    if (session.playbackState === before) return;
    state.toldState = session.playbackState;
    if (playing) this.notify(session, "play");
    // 動画を選んだだけ (何も無い → 停止) では知らせない
    else if (session.playbackState === "stopped" && before !== "idle") this.notify(session, "stop");
    // 最後まで再生して止まったことは ended で知らせてある
    else if (session.playbackState === "paused" && !ended) this.notify(session, "pause");
  }

  // --- レッドストーン ---

  /** スクリーンのブロックに信号が届いた。level と previous は 0〜15。 */
  powered(dimensionId, position, level, previous) {
    const session = this.manager.at(dimensionId, position);
    if (!session) return;
    const wasOn = session.signal ?? previous > 0;
    const isOn = level > 0;
    if (session.signal !== isOn) {
      session.signal = isOn;
      if (session.redstone !== "off") this.manager.save(session);
    }
    if (this.currentTick() < this.settleUntil) return;
    const action = redstoneAction(session.redstone, wasOn ? 15 : 0, level, session.playbackState);
    // 操作した人がいないので、できなかった理由は出さない
    if (action === "play") this.manager.play(session.screenId);
    else if (action === "pause") this.manager.pause(session.screenId);
  }

  // --- tick ごとの仕事 ---

  activeSessions() {
    return this.manager.list().filter((session) => session.playbackState === "playing"
      && (session.cues.length > 0 || session.ambient || session.particles !== "none"));
  }

  tick() {
    const now = this.currentTick();
    for (const session of this.activeSessions()) {
      const renderer = this.manager.renderers.get(session.screenId);
      if (!renderer) continue;
      const state = this.stateOf(session);
      this.runCues(session, state, renderer.position());
      if (now >= state.nextEffectTick && session.box && session.playbackState === "playing") {
        state.nextEffectTick = now + EFFECT_TICKS;
        this.drawEffects(session, state);
      }
    }
  }

  runCues(session, state, at) {
    if (session.cues.length === 0) return;
    if (!state.cues) {
      state.cues = new CueRunner();
      state.cues.reset(at);
    }
    for (const cue of state.cues.advance(session.cues, at)) {
      try {
        this.runCommand(session, cue[1]);
      } catch (e) {
        this.onError("cue", e);
      }
      this.notify(session, "cue", { index: session.cues.indexOf(cue), at: cue[0] });
    }
  }

  // --- 光と粒 ---

  drawEffects(session, state) {
    const dimension = this.dimensionOf(session.dimensionId);
    if (!dimension) return;
    const scale = this.profileOf(session).particleScale;
    if (session.ambient) {
      const color = this.colorOf(session);
      if (color) {
        this.placeLights(session, state, dimension, color.light);
        if (color.light > 0) this.spawnGlow(session, dimension, color);
      }
    }
    if (session.particles !== "none") {
      for (const at of particlePositions(session.box, session.facing, scale, this.random)) {
        this.spawn(dimension, `${this.namespace}:fx_${session.particles}`, at);
      }
    }
  }

  spawnGlow(session, dimension, color) {
    const variables = this.colorVariables({ red: color.r / 255, green: color.g / 255, blue: color.b / 255 });
    for (const at of glowPositions(session.box, session.facing)) this.spawn(dimension, `${this.namespace}:ambient_glow`, at, variables);
  }

  spawn(dimension, id, at, variables = undefined) {
    try {
      dimension.spawnParticle(id, at, variables);
    } catch (e) { /* 読み込まれていない所には出せない */ }
  }

  /** 光のブロックを、空気のマスにだけ置く。前に置いたものは、明るさが大きく変わったときだけ置き直す。 */
  placeLights(session, state, dimension, level) {
    const wanted = lightPositions(session.box, session.facing);
    const wantedKeys = new Set(wanted.map(cellKey));
    const outside = session.lights.filter((p) => !wantedKeys.has(cellKey(p)));
    const own = new Set(session.lights.map(cellKey));
    const change = state.lightLevel === null || Math.abs(level - state.lightLevel) >= MIN_LIGHT_STEP;
    const shown = change ? level : state.lightLevel;
    const lights = [];
    for (const p of wanted) {
      const mine = own.has(cellKey(p));
      try {
        const block = dimension.getBlock(p);
        const isLight = Boolean(block?.typeId?.startsWith(LIGHT_BLOCK));
        if (!block) {
          // 読み込まれていない。置いた分は覚えておいて、あとで片付ける
          if (mine) lights.push(p);
          continue;
        }
        if (mine && isLight ? change : block.isAir) dimension.setBlockType(p, `${LIGHT_BLOCK}_${shown}`);
        // 自分の光でないもの (建物・遊ぶ人が置いた光) は触らないし、覚えもしない
        else if (!(mine && isLight)) continue;
        lights.push(p);
      } catch (e) {
        if (mine) lights.push(p);
      }
    }
    state.lightLevel = shown;
    this.removeLights(session.dimensionId, outside);
    const same = lights.length === session.lights.length && lights.every((p) => own.has(cellKey(p)));
    session.lights = lights;
    if (!same) this.manager.save(session);
  }

  /** スクリーンの光を全部片付けて、片付けたことを保存する。 */
  dropLights(session) {
    if (session.lights.length === 0) return;
    this.clearLights(session);
    this.manager.save(session);
  }

  clearLights(session) {
    const lights = session.lights;
    session.lights = [];
    const state = this.states.get(session.screenId);
    if (state) state.lightLevel = null;
    this.removeLights(session.dimensionId, lights);
  }

  /** 光のブロックを空気に戻す (光のブロックでなくなっていれば触らない)。読み込まれていない所は、あとでやり直す。 */
  removeLights(dimensionId, lights) {
    const left = lights.filter((p) => !this.removeLight(dimensionId, p));
    if (left.length === 0) return;
    this.writeLeftLights([...this.readLeftLights(), ...left.map((p) => [dimensionId, p.x, p.y, p.z])].slice(-MAX_LEFT_LIGHTS));
  }

  /** 片付いていれば true (もともと光でなかったときも)。 */
  removeLight(dimensionId, p) {
    try {
      const dimension = this.dimensionOf(dimensionId);
      const block = dimension?.getBlock(p);
      if (!block) return false;
      if (block.typeId.startsWith(LIGHT_BLOCK)) dimension.setBlockType(p, AIR_BLOCK);
      return true;
    } catch (e) {
      return false;
    }
  }

  readLeftLights() {
    if (this.leftLights) return this.leftLights;
    let value = null;
    try {
      value = JSON.parse(this.storage.read(this.leftLightsKey) ?? "[]");
    } catch (e) {
      value = null;
    }
    this.leftLights = Array.isArray(value) ? value.filter((entry) => Array.isArray(entry) && entry.length === 4
      && typeof entry[0] === "string" && entry.slice(1).every(Number.isInteger)) : [];
    return this.leftLights;
  }

  writeLeftLights(list) {
    this.leftLights = list;
    this.storage.write(this.leftLightsKey, list.length > 0 ? JSON.stringify(list) : undefined);
    this.planRetry();
  }

  /** 片付けられなかった光が残っている間だけ、間を空けて片付け直す。 */
  planRetry() {
    if (this.retryPlanned || this.readLeftLights().length === 0) return;
    this.retryPlanned = true;
    this.later(() => {
      this.retryPlanned = false;
      const list = this.readLeftLights();
      const left = list.filter(([dimensionId, x, y, z]) => !this.removeLight(dimensionId, { x, y, z }));
      if (left.length !== list.length) this.writeLeftLights(left);
      this.planRetry();
    }, LIGHT_RETRY_TICKS);
  }

  /** ワールドを開いて、スクリーンを読み戻した直後に呼ぶ。前に閉じたとき出ていた光を片付ける。 */
  worldLoaded() {
    this.settleUntil = this.currentTick() + SETTLE_TICKS;
    for (const session of this.manager.list()) {
      this.stateOf(session);
      this.dropLights(session);
    }
    this.planRetry();
  }
}
