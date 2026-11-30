// 撮影用のカメラ (/<接頭辞>:film) のショットの計算。Minecraft の API を使わない (ブロックモードと画像モードの両方のパックに入れ、
// Node だけでテストする: tests/js/film_shots_test.mjs)。
//
// 流れ (全体の割合): 正面で少し寄る (15 %) → 360° 回り込む (45 %) → 上から 1/4 の高さへ寄る (20 %) → 引いて全体 (20 %)。
// 撮るものの箱 box = { center, size, front }。front は箱から見る人への単位ベクトル (床の画面なら上へ起こした向き)。
// 回り込みは front を y 軸のまわりに回す。だまし絵のように 1 か所からしか見られないものは options.orbit = false。

export const FILM_DEFAULT_SECONDS = 20;
const MIN_SPEED = 0.25;
const MAX_SPEED = 4;
const MIN_SECONDS = 5;
const MAX_SECONDS = 300;
const HALF_FOV = (35 * Math.PI) / 180; // 視野 70° の半分
const MARGIN = 1.2;
const PUSH = 0.85; // 正面で寄ったあとの距離 (箱が入る距離に対して)
const CLOSE = 0.45; // 寄りの距離
// 区切り (全体の割合の累計)
const END_PUSH = 0.15;
const END_ORBIT = 0.6;
const END_CLOSE = 0.8;

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const smooth = (u) => {
  const x = clamp(u, 0, 1);
  return x * x * (3 - 2 * x);
};
const lerp = (a, b, u) => a + (b - a) * u;

/** 速さ (0.25〜4、既定 1) と秒 (5〜300) の語から、全体の秒。数でない語は無視して既定にする。 */
export function filmDuration(words = []) {
  const speedWord = Number.parseFloat(words[0]);
  const speed = Number.isFinite(speedWord) && speedWord > 0 ? clamp(speedWord, MIN_SPEED, MAX_SPEED) : 1;
  const secondsWord = Number.parseFloat(words[1]);
  const seconds = Number.isFinite(secondsWord) ? secondsWord : FILM_DEFAULT_SECONDS / speed;
  return clamp(seconds, MIN_SECONDS, MAX_SECONDS);
}

/** 箱が画面に入る距離 (一番大きい辺 ÷ (2 tan 35°) × 1.2)。 */
export function fitDistance(box) {
  const largest = Math.max(box.size.x, box.size.y, box.size.z, 1);
  return (largest / (2 * Math.tan(HALF_FOV))) * MARGIN;
}

function rotateAroundY(v, angle) {
  const c = Math.cos(angle);
  const s = Math.sin(angle);
  return { x: v.x * c + v.z * s, y: v.y, z: -v.x * s + v.z * c };
}

function normalized(v) {
  const n = Math.hypot(v.x, v.y, v.z) || 1;
  return { x: v.x / n, y: v.y / n, z: v.z / n };
}

/** t 秒目 (全体 total 秒) のカメラの位置と注視点。終わったら null。 */
export function filmPose(box, t, total, options = {}) {
  if (!(t < total) || !(total > 0)) return null;
  const orbit = options.orbit !== false;
  const u = clamp(t / total, 0, 1);
  const fit = fitDistance(box);
  const top = { x: box.center.x, y: box.center.y + box.size.y / 4, z: box.center.z };
  let distance;
  let angle = 0;
  let aimShare = 0; // 注視点を箱の中心から上 1/4 へ寄せる割合
  if (u < END_PUSH) {
    distance = fit * lerp(1, PUSH, smooth(u / END_PUSH));
  } else if (u < END_ORBIT) {
    const k = smooth((u - END_PUSH) / (END_ORBIT - END_PUSH));
    distance = fit * PUSH;
    angle = orbit ? k * 2 * Math.PI : 0;
    // 回り込まないときは、その間に左右へ少しだけ振る (正面のまま)
    if (!orbit) angle = Math.sin(k * 2 * Math.PI) * 0.15;
  } else if (u < END_CLOSE) {
    const k = smooth((u - END_ORBIT) / (END_CLOSE - END_ORBIT));
    distance = fit * lerp(PUSH, CLOSE, k);
    aimShare = k;
  } else {
    const k = smooth((u - END_CLOSE) / (1 - END_CLOSE));
    distance = fit * lerp(CLOSE, 1, k);
    aimShare = 1 - k;
  }
  const aim = {
    x: lerp(box.center.x, top.x, aimShare), y: lerp(box.center.y, top.y, aimShare), z: lerp(box.center.z, top.z, aimShare),
  };
  const direction = normalized(rotateAroundY(normalized(box.front), angle));
  return {
    location: { x: aim.x + direction.x * distance, y: aim.y + direction.y * distance, z: aim.z + direction.z * distance },
    facingLocation: aim,
  };
}
