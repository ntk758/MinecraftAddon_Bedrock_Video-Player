/**
 * スクリーンのまわりに建てる会場 (映画館・ライブの舞台) の計算。Minecraft の API は使わない (置くのは main.js の buildStage)。
 * 形は venue_cinema.js と venue_live.js。ここには、2 つの会場が使う計算を置く。
 *
 * 会場の中の座標: across = 画面の横 (ワールドの x か z のまま)、y = 高さ、out = 画面から見る人の側へ何ブロックか
 * (スクリーンブロックのある面が 0、画面の奥が負)。n = 画面の真ん中から横へ何番目のマスか (0 から。左右を一度に置く)。
 * 部品 (parts) は順に置く。後の部品が前の部品に重なったら、後のものが残る。
 */
import { makeBox } from "./screen_system.js";
import { cinema, cinemaSize } from "./venue_cinema.js";
import { live, liveSize } from "./venue_live.js";

export const STAGE_KINDS = Object.freeze(["cinema", "live"]);
/** fillBlocks 1 回で置くブロック数の上限 (main.js の MAX_FILL_BLOCKS と同じ)。 */
export const FILL_LIMIT = 32768;

// 向き (0 北・1 東・2 南・3 西) の、見る人から画面への方向
const TO_SCREEN = [{ x: 0, z: -1 }, { x: 1, z: 0 }, { x: 0, z: 1 }, { x: -1, z: 0 }];

// 画面を照らす見えない光の幕。画面のブロックは自分では光らず、屋根の下や夜は真っ黒に見える (実機 2026-12-23)。
// 1 ブロックで 1 弱くなるので、画面は明るく、客席は暗いまま。画面の 1 つ手前は「画面の色に合わせた光」が使う
const SCREEN_LIGHT = "minecraft:light_block_15";
const SCREEN_LIGHT_OUT = 2;

const VENUES = { cinema: { build: cinema, size: cinemaSize }, live: { build: live, size: liveSize } };

/** 立っている人 (feet、facing を見ている) の 2 ブロック前に会場ができるときの、スクリーンブロックの位置。 */
export function stagePosition(kind, width, feet, facing) {
  const dir = TO_SCREEN[facing] ?? TO_SCREEN[0];
  const { depth, below } = VENUES[kind].size(width);
  const away = depth + 2;
  return { x: feet.x + dir.x * away, y: feet.y + below, z: feet.z + dir.z * away };
}

/** 方向 (x・z) に背の高い側を向けた階段の weirdo_direction (0 東・1 西・2 南・3 北)。 */
function stairDirection({ x, z }) {
  if (x !== 0) return x > 0 ? 0 : 1;
  return z > 0 ? 2 : 3;
}

/** 部品を置く道具。from〜to は画面の横の範囲。 */
function makeFrame(screen, parts) {
  const { position, box } = screen;
  const dir = TO_SCREEN[screen.facing] ?? TO_SCREEN[0];
  const alongX = dir.x === 0;
  const place = (across, y, out) => (alongX
    ? { x: across, y, z: position.z - dir.z * out } : { x: position.x - dir.x * out, y, z: across });
  const from = alongX ? box.x0 : box.z0;
  const to = alongX ? box.x1 : box.z1;
  // 幅が偶数なら真ん中の 2 マスがどちらも n = 0
  const low = Math.floor((from + to) / 2);
  const high = Math.ceil((from + to) / 2);
  const half = low === high ? 0 : 0.5;

  const add = (block, [a0, a1], [y0, y1], [o0, o1], states) => {
    if (a0 > a1 || y0 > y1 || o0 > o1) return;
    parts.push({ ...makeBox(place(a0, y0, o0), place(a1, y1, o1)), block, ...(states ? { states } : {}) });
  };
  // 階段の背の高い側。toward = 画面の側、away = 画面と反対、inner = 会場の真ん中の側、outer = 外側
  const across = (sign) => (alongX ? { x: sign, z: 0 } : { x: 0, z: sign });
  const directions = {
    toward: [dir, dir], away: [{ x: -dir.x, z: -dir.z }, { x: -dir.x, z: -dir.z }],
    inner: [across(1), across(-1)], outer: [across(-1), across(1)],
  };
  const stairs = (side, i) => ({ weirdo_direction: stairDirection(directions[side][i]), upside_down_bit: false });
  /** 左右の n0〜n1 番目に置く。side は階段の背の高い側、states はほかの状態。 */
  const sym = (block, [n0, n1], ys, outs, { side = null, states = null } = {}) => {
    if (n0 > n1) return;
    const of = (i) => (side ? { ...states, ...stairs(side, i) } : states);
    if (n0 <= 0 && side !== "inner" && side !== "outer") {
      add(block, [low - n1, high + n1], ys, outs, of(0));
      return;
    }
    add(block, [low - n1, low - Math.max(0, n0)], ys, outs, of(0));
    add(block, [high + Math.max(0, n0), high + n1], ys, outs, of(1));
  };
  return {
    add, sym, place, low, high, y: position.y, top: box.y1, width: to - from + 1, edge: low - from,
    /** 真ん中から half 未満にマスの中心が入る、最後の n (1 つも無ければ -1)。 */
    last: (reach) => Math.ceil(reach - half) - 1,
    /** n 番目のマスの中心の、真ん中からの距離。 */
    away: (n) => n + half,
    // 画面の奥の面 (立体は奥行きの分だけ後ろ)
    back: Math.min(...(alongX ? [box.z0, box.z1] : [box.x0, box.x1])
      .map((v) => (alongX ? -(v - position.z) * dir.z : -(v - position.x) * dir.x))),
  };
}

/**
 * 会場の部品。screen は { facing, position (スクリーンブロック), box (画面の範囲) }。
 * 戻り値: { parts: [箱 + { block, states? }], bounds, viewer: 見る人の足元のマス, lookAt: 画面の真ん中 }
 */
export function stagePlan(kind, screen) {
  if (!STAGE_KINDS.includes(kind)) throw new Error(`unknown stage: ${kind}`);
  const { box } = screen;
  const parts = [];
  const frame = makeFrame(screen, parts);
  const seat = VENUES[kind].build(frame);
  frame.sym(SCREEN_LIGHT, [0, frame.edge], [box.y0, box.y1], [SCREEN_LIGHT_OUT, SCREEN_LIGHT_OUT]);
  const bounds = parts.reduce((all, p) => ({
    x0: Math.min(all.x0, p.x0), y0: Math.min(all.y0, p.y0), z0: Math.min(all.z0, p.z0),
    x1: Math.max(all.x1, p.x1), y1: Math.max(all.y1, p.y1), z1: Math.max(all.z1, p.z1),
  }), { ...box });
  return {
    parts, bounds, viewer: frame.place(frame.low, seat.y, seat.out),
    lookAt: { x: (box.x0 + box.x1 + 1) / 2, y: (box.y0 + box.y1 + 1) / 2, z: (box.z0 + box.z1 + 1) / 2 },
  };
}

/** 箱を、fillBlocks 1 回で置ける大きさに分ける。 */
export function splitBox(box, limit = FILL_LIMIT) {
  const size = [box.x1 - box.x0 + 1, box.y1 - box.y0 + 1, box.z1 - box.z0 + 1];
  if (size[0] * size[1] * size[2] <= limit) return [{ x0: box.x0, y0: box.y0, z0: box.z0, x1: box.x1, y1: box.y1, z1: box.z1 }];
  const axis = "xyz"[size.indexOf(Math.max(...size))];
  const middle = Math.floor((box[`${axis}0`] + box[`${axis}1`]) / 2);
  return [...splitBox({ ...box, [`${axis}1`]: middle }, limit), ...splitBox({ ...box, [`${axis}0`]: middle + 1 }, limit)];
}
