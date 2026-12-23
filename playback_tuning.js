/**
 * Block & Image Video Player - 再生の重さと時計の調整
 *
 * 端末の段階 (メモリの多さ) から画面の描き直しの上限を決め、サーバーの遅れを見て、映像の時計と 1 tick の仕事の量を直す。
 * このファイルは Minecraft の API を import しない (Node だけで単体テストできる。tests/js/playback_tuning_test.mjs)。
 */

const TICK_MS = 50;

/** /<接頭辞>:quality の値。auto = 近くの端末に合わせる。off = 何も調整しない (v6.47 までと同じ動き)。 */
export const QUALITY_MODES = Object.freeze(["auto", "low", "medium", "high", "off"]);

// 端末の段階 (Player.clientSystemInfo.memoryTier): 0 = 1.5 GB まで、1 = 2 GB まで、2 = 4 GB まで、3 = 8 GB まで、4 = それより多い
const LOW = Object.freeze({ maxFps: 5, particleScale: 0.5 });
const MEDIUM = Object.freeze({ maxFps: 10, particleScale: 0.5 });
const HIGH = Object.freeze({ maxFps: null, particleScale: 1 });

/** いちばん低い段階。分からないもの (undefined など) は数えない。1 人も分からなければ null。 */
export function lowestTier(tiers) {
  const known = tiers.filter((tier) => Number.isFinite(tier));
  return known.length > 0 ? Math.min(...known) : null;
}

/** これより画面から離れている人の端末は、調整に数えない (ブロック)。 */
export const TUNING_RANGE = 64;

/** 近くにいる人 (isNear(プレイヤー) が true) の端末の、いちばん低い段階。分からなければ null。 */
export function lowestTierOf(players, isNear) {
  return lowestTier(players.map((player) => {
    try {
      return isNear(player) ? player.clientSystemInfo?.memoryTier : undefined;
    } catch (e) {
      return undefined; // 抜けた
    }
  }));
}

/**
 * 調整の中身。
 *   maxFps         画面を描き直す回数の上限 (毎秒)。null なら動画のまま
 *   particleScale  粒の数にかける値
 *   governor       サーバーが遅れたら 1 tick の仕事を減らすか
 *   resync         映像の時計を実時間に合わせ直すか
 */
export function profileFor(mode, tier) {
  if (mode === "off") return { maxFps: null, particleScale: 1, governor: false, resync: false };
  let base;
  if (mode === "low") base = LOW;
  else if (mode === "medium") base = MEDIUM;
  else if (mode === "high") base = HIGH;
  else base = tier === null || tier === undefined || tier >= 2 ? HIGH : tier >= 1 ? MEDIUM : LOW;
  return { ...base, governor: true, resync: true };
}

/** 描き直しの間を最短で何 tick 空けるか。0 なら上限なし。 */
export function minFrameTicks(maxFps) {
  return maxFps === null || !(maxFps > 0) ? 0 : Math.ceil(1000 / TICK_MS / maxFps);
}

// 1 tick に足す実時間の上限。シングルプレイの一時停止の画面から戻ったときに、映像が飛ばないようにする (音も止まっている)
const MAX_STEP_MS = 250;
// これより遅れたら合わせ直す。1〜2 tick の揺れでは動かさない
const RESYNC_MS = 200;

/**
 * 再生の時計。映像は tick を数えて進むが、音は実時間で鳴る。サーバーが 20 TPS を割ると映像だけ遅れるので、実時間より
 * RESYNC_MS を超えて遅れたら、tick の数を実時間に合わせる (間のフレームは VideoPlayer が飛ばす)。進みすぎは直さない
 * (遅れを取り戻すために tick が速く回ることがあるため)。
 */
export class PlaybackClock {
  constructor() {
    this.resyncs = 0;
    this.reset(0, 0);
  }

  /** 再生の始まり・シーク・再開のとき。ticks は、その時点の時計。 */
  reset(nowMs, ticks) {
    this.lastMs = nowMs;
    this.wallMs = ticks * TICK_MS;
    this.driftMs = 0;
  }

  /** 1 tick ごとに呼ぶ。ticks は 1 足した後の時計。返す値を新しい時計にする。 */
  advance(nowMs, ticks) {
    this.wallMs += Math.min(MAX_STEP_MS, Math.max(0, nowMs - this.lastMs));
    this.lastMs = nowMs;
    this.driftMs = this.wallMs - ticks * TICK_MS;
    if (this.driftMs <= RESYNC_MS) return ticks;
    this.resyncs++;
    const caught = Math.floor(this.wallMs / TICK_MS);
    this.driftMs = this.wallMs - caught * TICK_MS;
    return caught;
  }
}

const SLOW_TPS = 18;
const GOOD_TPS = 19.5;
// 1 回の引っかかりでは減らさず、これだけ続けて遅いときに減らし始める
const SLOW_TICKS = 20;
const MIN_BUDGET_MS = 8;
const LOWER_STEP = 0.02;
const RAISE_STEP = 0.002;
const SMOOTHING = 0.05;

/** サーバーの速さ (TPS) を測り、遅い間は 1 tick に使う時間を減らす。減らすのは速く (約 2 秒)、戻すのは遅く (約 20 秒)。 */
export class TickGovernor {
  constructor() {
    this.lastMs = null;
    this.intervalMs = TICK_MS;
    this.slowTicks = 0;
    this.scale = 1;
  }

  get tps() {
    return Math.min(20, 1000 / this.intervalMs);
  }

  /** 1 tick ごとに呼ぶ。 */
  sample(nowMs) {
    const last = this.lastMs;
    this.lastMs = nowMs;
    if (last === null || nowMs < last) return;
    const step = Math.min(MAX_STEP_MS, nowMs - last);
    this.intervalMs += (step - this.intervalMs) * SMOOTHING;
    if (this.tps < SLOW_TPS) {
      if (++this.slowTicks >= SLOW_TICKS) this.scale = Math.max(0, this.scale - LOWER_STEP);
    } else {
      this.slowTicks = 0;
      if (this.tps >= GOOD_TPS) this.scale = Math.min(1, this.scale + RAISE_STEP);
    }
  }

  /** 1 tick に使ってよい時間 (baseMs から MIN_BUDGET_MS の間)。 */
  budgetMs(baseMs) {
    return Math.max(Math.min(baseMs, MIN_BUDGET_MS), baseMs * this.scale);
  }
}
