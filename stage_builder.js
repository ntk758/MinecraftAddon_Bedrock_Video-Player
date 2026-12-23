/**
 * スクリーンのまわりに建てる会場 (映画館・ライブの舞台) の計算。Minecraft の API は使わない (置くのは main.js の runStage)。
 *
 * 会場の中の座標: across = 画面の横 (ワールドの x か z のまま)、y = 高さ、out = 画面から見る人の側へ何ブロックか
 * (スクリーンブロックのある面が 0、画面の奥が負)。部品 (parts) は順に置く。後の部品が前の部品に重なったら、後のものが残る。
 */
import { makeBox } from "./screen_system.js";

export const STAGE_KINDS = Object.freeze(["cinema", "live"]);
/** fillBlocks 1 回で置くブロック数の上限 (main.js の MAX_FILL_BLOCKS と同じ)。 */
export const FILL_LIMIT = 32768;

// 向き (0 北・1 東・2 南・3 西) の、見る人から画面への方向
const TO_SCREEN = [{ x: 0, z: -1 }, { x: 1, z: 0 }, { x: 0, z: 1 }, { x: -1, z: 0 }];
// 階段の weirdo_direction (0 東・1 西・2 南・3 北 = 背の高い側) を、画面と反対にするとき・画面の側にするとき
const BACK_AWAY = [2, 1, 3, 0];
const BACK_TO_SCREEN = [3, 0, 2, 1];

const WALL = "minecraft:black_concrete";
const FLOOR = "minecraft:gray_concrete";
const CURTAIN = "minecraft:red_wool";
const CARPET = "minecraft:red_carpet";
const SEAT = "minecraft:dark_oak_stairs";
const LAMP = "minecraft:sea_lantern";
// 見えない弱い光。暗い所をなくす (敵が湧かず、足元が見える)。明るさ 11 は 8 ブロックおきで床のすみまで届く
const DIM_LIGHT = "minecraft:light_block_11";
const DIM_LIGHT_STEP = 8;
// 画面を照らす見えない光の幕。画面のブロックは自分では光らず、屋根の下や夜は真っ黒に見える (実機 2026-12-23)。
// 1 ブロックで 1 弱くなるので、画面は明るく、客席は暗いまま。画面の 1 つ手前は「画面の色に合わせた光」が使う
const SCREEN_LIGHT = "minecraft:light_block_15";
const SCREEN_LIGHT_OUT = 2;

// 映画館: 席の列は 3 ブロックごとに 1 段ずつ上がる。壁は画面から 4 ブロック外
const CINEMA_MARGIN = 4;
const ROW_DEPTH = 3;
// ライブ: 舞台は客席の床から 2 段。両はしに塔と音響
const LIVE_MARGIN = 6;
const LIVE_APRON = 8;
const LIVE_DECK = 2;

/** 画面の横幅から決める、最初の列までの距離・列の数・会場の奥行き。離れるのは、横幅が視野に入るように。 */
function depthFor(kind, width) {
  if (kind === "cinema") {
    const first = Math.max(8, Math.round(width * 0.45));
    const rows = Math.min(10, Math.max(3, Math.round(width / 8)));
    return { first, rows, depth: first + rows * ROW_DEPTH };
  }
  const first = Math.max(LIVE_APRON + 6, Math.round(width * 0.45));
  return { first, rows: 3, depth: first + 5 + 3 * ROW_DEPTH };
}

/** スクリーンブロックの足元から、会場の一番下の床までの段数。 */
function floorBelow(kind) {
  return kind === "live" ? 1 + LIVE_DECK : 1;
}

/** 立っている人 (feet、facing を見ている) の 2 ブロック前に会場ができるときの、スクリーンブロックの位置。 */
export function stagePosition(kind, width, feet, facing) {
  const dir = TO_SCREEN[facing] ?? TO_SCREEN[0];
  const away = depthFor(kind, width).depth + 2;
  return { x: feet.x + dir.x * away, y: feet.y + floorBelow(kind), z: feet.z + dir.z * away };
}

/**
 * 会場の部品。screen は { facing, position (スクリーンブロック), box (画面の範囲) }。
 * 戻り値: { parts: [箱 + { block, states? }], bounds, viewer: 見る人の足元のマス, lookAt: 画面の真ん中 }
 */
export function stagePlan(kind, screen) {
  if (!STAGE_KINDS.includes(kind)) throw new Error(`unknown stage: ${kind}`);
  const { position, box } = screen;
  const dir = TO_SCREEN[screen.facing] ?? TO_SCREEN[0];
  const alongX = dir.x === 0;
  const place = (across, y, out) => (alongX
    ? { x: across, y, z: position.z - dir.z * out } : { x: position.x - dir.x * out, y, z: across });
  const parts = [];
  const add = (block, [a0, a1], [y0, y1], [o0, o1], states) => {
    if (a0 > a1 || y0 > y1 || o0 > o1) return;
    parts.push({ ...makeBox(place(a0, y0, o0), place(a1, y1, o1)), block, ...(states ? { states } : {}) });
  };
  const from = alongX ? box.x0 : box.z0;
  const to = alongX ? box.x1 : box.z1;
  // 画面の奥の面 (立体は奥行きの分だけ後ろ)
  const back = Math.min(...(alongX ? [box.z0, box.z1] : [box.x0, box.x1])
    .map((v) => (alongX ? -(v - position.z) * dir.z : -(v - position.x) * dir.x)));
  const frame = { from, to, middle: Math.floor((from + to) / 2), back, y: position.y, top: box.y1, width: to - from + 1,
    facing: screen.facing, add };
  const seat = kind === "cinema" ? cinema(frame) : live(frame);
  add(SCREEN_LIGHT, [from, to], [box.y0, box.y1], [SCREEN_LIGHT_OUT, SCREEN_LIGHT_OUT]);
  const bounds = parts.reduce((all, p) => ({
    x0: Math.min(all.x0, p.x0), y0: Math.min(all.y0, p.y0), z0: Math.min(all.z0, p.z0),
    x1: Math.max(all.x1, p.x1), y1: Math.max(all.y1, p.y1), z1: Math.max(all.z1, p.z1),
  }), { ...box });
  return {
    parts, bounds, viewer: place(seat.across, seat.y, seat.out),
    lookAt: { x: (box.x0 + box.x1 + 1) / 2, y: (box.y0 + box.y1 + 1) / 2, z: (box.z0 + box.z1 + 1) / 2 },
  };
}

function cinema({ from, to, middle, back, y, top, width, facing, add }) {
  const { first, rows, depth } = depthFor("cinema", width);
  const left = from - CINEMA_MARGIN;
  const right = to + CINEMA_MARGIN;
  const inside = [left + 1, right - 1];
  const roof = top + 3;
  const behind = back - 2;
  add(FLOOR, [left, right], [y - 1, y - 1], [behind, depth]);
  add(WALL, [left, right], [roof, roof], [behind, depth]);
  add(WALL, [left, right], [y, roof - 1], [behind, behind]);
  add(WALL, [left, right], [y, roof - 1], [depth, depth]);
  add(WALL, [left, left], [y, roof - 1], [behind, depth]);
  add(WALL, [right, right], [y, roof - 1], [behind, depth]);
  // 画面の両わきの幕 (画面の奥の面にそろえ、画面とは 1 ブロック離す)
  add(CURTAIN, [left + 1, from - 2], [y, roof - 1], [back, back]);
  add(CURTAIN, [to + 2, right - 1], [y, roof - 1], [back, back]);
  // 出入り口 (画面と最初の列の間の横の壁)
  add("minecraft:air", [left, left], [y, y + 2], [3, 4]);
  const aisle = [middle - 1, middle + 1];
  const floorAt = (out) => (out < first ? y : y + Math.min(rows - 1, Math.floor((out - first) / ROW_DEPTH)));
  for (let row = 0; row < rows; row++) {
    const out = first + row * ROW_DEPTH;
    const level = y + row;
    if (row > 0) add(FLOOR, inside, [y, level - 1], [out, Math.min(out + ROW_DEPTH - 1, depth - 1)]);
    const seats = [out + 1, out + 1];
    const states = { weirdo_direction: BACK_AWAY[facing], upside_down_bit: false };
    add(SEAT, [inside[0] + 1, aisle[0] - 1], [level, level], seats, states);
    add(SEAT, [aisle[1] + 1, inside[1] - 1], [level, level], seats, states);
    add(CARPET, aisle, [level, level], [out, out + 1]);
    // 次の列への段 (通路)。最後の列の後ろは壁なので要らない
    if (row < rows - 1) add(SEAT, aisle, [level, level], [out + 2, out + 2], states);
  }
  for (let out = 2; out < depth; out += DIM_LIGHT_STEP) {
    for (let across = left + 4; across < right; across += DIM_LIGHT_STEP) {
      add(DIM_LIGHT, [across, across], [floorAt(out) + 2, floorAt(out) + 2], [out, out]);
    }
  }
  const row = Math.floor(rows / 2);
  return { across: middle, y: y + row, out: first + row * ROW_DEPTH + 1 };
}

function live({ from, to, middle, back, y, top, width, facing, add }) {
  const { first, rows, depth } = depthFor("live", width);
  const left = from - LIVE_MARGIN;
  const right = to + LIVE_MARGIN;
  const behind = back - 2;
  const ground = y - LIVE_DECK;
  const beam = top + 2;
  add(FLOOR, [left, right], [ground - 1, ground - 1], [behind, depth]);
  // 舞台と、その前の縁の明かり
  add(WALL, [left, right], [ground, y - 1], [behind, LIVE_APRON]);
  for (let across = left + 3; across <= right - 3; across += 4) add(LAMP, [across, across], [ground, ground], [LIVE_APRON, LIVE_APRON]);
  add(WALL, [from - 1, to + 1], [y, top + 1], [behind, behind]);
  // 塔・梁・梁の照明
  for (const side of [[left + 1, left + 2], [right - 2, right - 1]]) add("minecraft:polished_deepslate", side, [y, beam - 1], [behind, behind + 1]);
  add("minecraft:polished_deepslate", [left + 1, right - 1], [beam, beam + 1], [behind, behind + 1]);
  for (let across = left + 4; across <= right - 4; across += 6) add(LAMP, [across, across], [beam, beam], [behind + 2, behind + 2]);
  // 音響 (画面の外側。画面を隠さない)
  const speakers = y + Math.max(2, Math.min(8, Math.floor((top - y) / 3)));
  for (const side of [[left + 3, left + 4], [right - 4, right - 3]]) add("minecraft:noteblock", side, [y, speakers], [2, 3]);
  // 舞台へ上がる階段 (左のはし)
  const steps = [left + 1, left + 2];
  const states = { weirdo_direction: BACK_TO_SCREEN[facing], upside_down_bit: false };
  add(WALL, steps, [ground, ground], [LIVE_APRON + 1, LIVE_APRON + 1]);
  add(SEAT, steps, [ground + 1, ground + 1], [LIVE_APRON + 1, LIVE_APRON + 1], states);
  add(SEAT, steps, [ground, ground], [LIVE_APRON + 2, LIVE_APRON + 2], states);
  add("minecraft:iron_bars", [left + 4, right - 1], [ground, ground], [LIVE_APRON + 3, LIVE_APRON + 3]);
  // 後ろの客席の段
  for (let row = 1; row <= rows; row++) {
    const out = first + 5 + (row - 1) * ROW_DEPTH;
    add(FLOOR, [left, right], [ground, ground + row - 1], [out, Math.min(out + ROW_DEPTH - 1, depth)]);
  }
  return { across: middle, y: ground, out: first };
}

/** 箱を、fillBlocks 1 回で置ける大きさに分ける。 */
export function splitBox(box, limit = FILL_LIMIT) {
  const size = [box.x1 - box.x0 + 1, box.y1 - box.y0 + 1, box.z1 - box.z0 + 1];
  if (size[0] * size[1] * size[2] <= limit) return [{ x0: box.x0, y0: box.y0, z0: box.z0, x1: box.x1, y1: box.y1, z1: box.z1 }];
  const axis = "xyz"[size.indexOf(Math.max(...size))];
  const middle = Math.floor((box[`${axis}0`] + box[`${axis}1`]) / 2);
  return [...splitBox({ ...box, [`${axis}1`]: middle }, limit), ...splitBox({ ...box, [`${axis}0`]: middle + 1 }, limit)];
}
