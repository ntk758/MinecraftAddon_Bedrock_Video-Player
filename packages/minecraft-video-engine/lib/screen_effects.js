/**
 * Block & Image Video Player - スクリーンのまわりの演出 (光と粒) の計算
 *
 * このファイルは Minecraft の API を import しない (Node だけで単体テストできる。tests/js/screen_effects_test.mjs)。
 * 箱は { x0, y0, z0, x1, y1, z1 } (ブロックの座標、両端を含む)、facing は置いた人が見ていた方向 (0 北・1 東・2 南・3 西)。
 * 画面はその逆、つまり見る人の側を向く。
 */

/** スクリーンごとに選べる粒。 */
export const PARTICLE_KINDS = Object.freeze(["none", "sparkle", "smoke", "bubble"]);
/** 1 つのスクリーンが置く光のブロックの上限。 */
export const MAX_LIGHTS = 16;

const LIGHT_SPACING = 6;
const MAX_LIGHT_COLUMNS = 8;
const MAX_SPOTS = 8;
// これより多いマスの盤面は、飛び飛びに見る
const MAX_SAMPLES = 4096;
/** 画像モードの色の列 (ambient) の間隔 (秒) と、1 つの長さ (桁)。image_mode/ambient.py と同じ値。 */
export const AMBIENT_SECONDS = 0.5;
const AMBIENT_DIGITS = 7;

const FRONT = [{ x: 0, z: 1 }, { x: -1, z: 0 }, { x: 0, z: -1 }, { x: 1, z: 0 }];

/** 画面から見る人の側への水平の単位ベクトル。 */
export function frontOf(facing) {
  return FRONT[facing] ?? FRONT[0];
}

/** 線形の明るさ (0〜1) から、光のブロックの段階 (0〜15)。暗い絵でも少し光るように、見た目の明るさに直してから分ける。 */
function lightLevel(luminance) {
  return Math.min(15, Math.max(0, Math.round(15 * Math.sqrt(luminance))));
}

/** 線形の値の重み付きの和を集めて、画面を代表する色と明るさにする。色は鮮やかな所を重く、明るさは全部を同じ重さで見る。 */
class ColorMix {
  constructor() {
    this.r = 0;
    this.g = 0;
    this.b = 0;
    this.weight = 0;
    this.luminance = 0;
    this.count = 0;
  }

  add(color) {
    const r = (color >> 16) & 255;
    const g = (color >> 8) & 255;
    const b = color & 255;
    const vivid = 0.1 + (Math.max(r, g, b) - Math.min(r, g, b)) / 255;
    // 2 乗を線形の値の代わりにする (sRGB の曲線とほぼ同じで、画素ごとに速い)
    this.r += vivid * r * r;
    this.g += vivid * g * g;
    this.b += vivid * b * b;
    this.weight += vivid;
    this.luminance += (0.2126 * r * r + 0.7152 * g * g + 0.0722 * b * b) / 65025;
    this.count++;
  }

  result() {
    if (this.count === 0) return null;
    const channel = (sum) => Math.round(Math.sqrt(sum / this.weight));
    return { r: channel(this.r), g: channel(this.g), b: channel(this.b), light: lightLevel(this.luminance / this.count) };
  }
}

/** 盤面 (パレット番号の並び) の色と明るさ。colorOf(番号) は 0xRRGGBB か、絵でないマス (空気・不明) なら null。 */
export function averageColor(board, colorOf) {
  const mix = new ColorMix();
  // 刻みを奇数にして、横の周期 (2 の累乗が多い) とそろわないようにする
  const step = board.length <= MAX_SAMPLES ? 1 : Math.ceil(board.length / MAX_SAMPLES) | 1;
  for (let i = 0; i < board.length; i += step) {
    const color = colorOf(board[i]);
    if (color !== null && color !== undefined) mix.add(color);
  }
  return mix.result();
}

/** 色の列 (AMBIENT_SECONDS ごとに 16 進で色 6 桁と明るさ 1 桁) の、再生の位置の色と明るさ。列が無い・壊れていれば null。 */
export function colorFromHex(track, seconds) {
  if (typeof track !== "string" || track.length < AMBIENT_DIGITS) return null;
  const last = Math.floor(track.length / AMBIENT_DIGITS) - 1;
  const index = Math.min(last, Math.max(0, Math.floor(seconds / AMBIENT_SECONDS)));
  const value = Number(`0x${track.slice(index * AMBIENT_DIGITS, (index + 1) * AMBIENT_DIGITS)}`);
  if (!Number.isInteger(value)) return null;
  return { r: (value >> 20) & 255, g: (value >> 12) & 255, b: (value >> 4) & 255, light: value & 15 };
}

/** 画面の左右に沿った長さと、そこの i 番目のマス・前の面から distance だけ離れた点を求める道具。 */
function frontPlane(box, facing) {
  const front = frontOf(facing);
  const alongX = front.z !== 0;
  const from = alongX ? box.x0 : box.z0;
  const length = (alongX ? box.x1 - box.x0 : box.z1 - box.z0) + 1;
  // 見る人の側の面のマス (奥行きのある画面では、いちばん手前の段)
  const face = alongX ? (front.z > 0 ? box.z1 : box.z0) : (front.x > 0 ? box.x1 : box.x0);
  const sign = alongX ? front.z : front.x;
  return { alongX, from, length, face, sign };
}

/** 長さ length を count 個に等しく分けたときの、i 番目の真ん中 (0〜length)。 */
const middleOf = (length, count, i) => (length * (i + 0.5)) / count;

/** 光のブロックを置くマス。画面の 1 つ手前に、左右 LIGHT_SPACING ブロックおき、高い画面では上下 2 段。 */
export function lightPositions(box, facing) {
  const plane = frontPlane(box, facing);
  const height = box.y1 - box.y0 + 1;
  const columns = Math.min(MAX_LIGHT_COLUMNS, Math.max(1, Math.round(plane.length / LIGHT_SPACING)));
  const rows = height > 8 ? 2 : 1;
  const depth = plane.face + plane.sign;
  const spots = [];
  for (let row = 0; row < rows; row++) {
    const y = box.y0 + (rows === 1 ? 0 : Math.floor(middleOf(height, rows, row)));
    for (let i = 0; i < columns; i++) {
      const along = plane.from + Math.floor(middleOf(plane.length, columns, i));
      spots.push(plane.alongX ? { x: along, y, z: depth } : { x: depth, y, z: along });
    }
  }
  return spots;
}

/** 面の前 distance ブロックの点 (マスの角からの座標)。 */
function pointInFront(plane, along, distance, y) {
  const depth = plane.sign > 0 ? plane.face + 1 + distance : plane.face - distance;
  return plane.alongX ? { x: along, y, z: depth } : { x: depth, y, z: along };
}

/** 色の付いた光の粒を出す点 (画面の前の床)。 */
export function glowPositions(box, facing) {
  const plane = frontPlane(box, facing);
  const count = Math.min(MAX_SPOTS, Math.max(2, Math.round(plane.length / 5)));
  return Array.from({ length: count }, (_, i) => pointInFront(plane, plane.from + middleOf(plane.length, count, i), 1.5, box.y0 + 0.3));
}

/** 奥行きがあるか (立体の動画)。 */
function hasDepth(box, plane) {
  return plane.alongX ? box.z1 > box.z0 : box.x1 > box.x0;
}

/**
 * 粒を出す点。平面の画面は下の辺の少し手前、立体は底の面のまわり (4 つの辺の外)。scale は端末に合わせて減らす割合、
 * random は 0〜1 の乱数。
 */
export function particlePositions(box, facing, scale = 1, random = Math.random) {
  const plane = frontPlane(box, facing);
  const width = box.x1 - box.x0 + 1;
  const depth = box.z1 - box.z0 + 1;
  const solid = hasDepth(box, plane);
  const edge = solid ? 2 * (width + depth) : plane.length;
  const count = Math.max(1, Math.round(Math.min(MAX_SPOTS, Math.max(2, edge / 6)) * scale));
  const spots = [];
  for (let i = 0; i < count; i++) {
    const y = box.y0 + random() * 0.6;
    if (!solid) {
      spots.push(pointInFront(plane, plane.from + random() * plane.length, 0.3 + random() * 0.6, y));
      continue;
    }
    const out = 0.3 + random() * 0.9;
    const at = random() * edge;
    if (at < width) spots.push({ x: box.x0 + at, y, z: box.z0 - out });
    else if (at < 2 * width) spots.push({ x: box.x0 + at - width, y, z: box.z1 + 1 + out });
    else if (at < 2 * width + depth) spots.push({ x: box.x0 - out, y, z: box.z0 + at - 2 * width });
    else spots.push({ x: box.x1 + 1 + out, y, z: box.z0 + at - 2 * width - depth });
  }
  return spots;
}

/** 箱の真ん中。 */
export function boxCenter(box) {
  return { x: (box.x0 + box.x1 + 1) / 2, y: (box.y0 + box.y1 + 1) / 2, z: (box.z0 + box.z1 + 1) / 2 };
}

// 音を鳴らす点を、聞く人にいちばん近い所から画面の真ん中へ寄せる幅の上限 (ブロック)
const SOUND_PULL = 16;
// 聞く人から音を鳴らす点までの距離の上限 (ブロック)。既定では、16 ブロックより遠くの音をゲームは鳴らさない
const SOUND_REACH = 15;

/**
 * 位置のある音を鳴らす点。画面の真ん中 (小さい画面)。大きい画面の端に立つ人には、その人にいちばん近い所から真ん中へ
 * SOUND_PULL ブロックだけ寄せた点。SOUND_REACH より遠ければ、向きを変えずにそこまで近づける (離れた分の音量は呼ぶ側が下げる)。
 */
export function soundPoint(box, listener) {
  const center = boxCenter(box);
  const clamp = (value, lo, hi) => Math.min(hi, Math.max(lo, value));
  const near = {
    x: clamp(listener.x, box.x0, box.x1 + 1), y: clamp(listener.y, box.y0, box.y1 + 1), z: clamp(listener.z, box.z0, box.z1 + 1),
  };
  const gap = Math.hypot(center.x - near.x, center.y - near.y, center.z - near.z);
  const target = gap <= SOUND_PULL ? center : between(near, center, SOUND_PULL / gap);
  const distance = Math.hypot(target.x - listener.x, target.y - listener.y, target.z - listener.z);
  return distance <= SOUND_REACH ? target : between(listener, target, SOUND_REACH / distance);
}

/** a から b へ、割合 t だけ進んだ点。 */
function between(a, b, t) {
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: a.z + (b.z - a.z) * t };
}
