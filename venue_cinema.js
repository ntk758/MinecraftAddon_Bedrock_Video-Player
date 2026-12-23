/**
 * 映画館。ハリウッドの 1927 年の中国風の映画館をモチーフにした形 (名前や文字は入れない)。
 * 正面: 赤い 2 本の大柱が支える緑の大屋根、竜の飾り、両わきの塔、楕円の前庭。
 * 中: ロビーの階段 → 最後の列 → 客席。赤い柱と翡翠色の壁、金の額縁と幕、天井の丸い飾りとシャンデリア。
 * 3D の設計: docs/superpowers/specs/2026-12-23-famous-venues-design.md
 */
import { LEAF_STATES, clamp, disc, drum, ellipseHalf, sweep } from "./venue_shapes.js";

const STONE = "minecraft:smooth_sandstone";
const CUT_STONE = "minecraft:cut_sandstone";
const RED = "minecraft:red_concrete";
const GOLD = "minecraft:gold_block";
const JADE = "minecraft:dark_prismarine";
const COPPER = "minecraft:waxed_oxidized_cut_copper";
const COPPER_STAIRS = "minecraft:waxed_oxidized_cut_copper_stairs";
const COPPER_SLAB = "minecraft:waxed_oxidized_cut_copper_slab";
const IRON = "minecraft:polished_blackstone";
const WALL = "minecraft:red_nether_brick";
const BLACK = "minecraft:black_concrete";
const CEILING = "minecraft:brown_terracotta";
const FLOOR = "minecraft:polished_blackstone_bricks";
const STEP = "minecraft:polished_blackstone_brick_stairs";
const SEAT = "minecraft:mangrove_stairs";
const CARPET = "minecraft:red_carpet";
const CURTAIN = "minecraft:red_wool";
const PAVING = "minecraft:polished_andesite";
const SLAB = "minecraft:light_gray_concrete";
const LAMP = "minecraft:ochre_froglight";
const AIR = "minecraft:air";
// 見えない弱い光。暗い所をなくす (敵が湧かず、足元が見える)。明るさ 11 は 8 ブロックおきで床のすみまで届く
const DIM_LIGHT = "minecraft:light_block_11";
const DIM_LIGHT_STEP = 8;
// 飾りを照らす見えない光。屋根の下や室内の高い所には、床の明かりも空の光も届かない (実機 2026-12-23)
const WASH_LIGHT = "minecraft:light_block_13";
const FLOOD_LIGHT = "minecraft:light_block_15";

// 壁の段の高さの目安
const TIER_HEIGHT = 34;
// 席の列は 3 ブロックごとに 1 段ずつ上がる
const ROW_DEPTH = 3;

// 扉の上の竜 (# = 体、r = 目)。上の行から
const DRAGON = [
  "...#...#.......", "...##.##.......", "..######.......", ".##r####.......", "########.......",
  "##.#####.......", "....#####......", "......####.....", "........####...", ".........####..",
  "......#..####.#", ".....##.####.##", "...#########.#.", "..########.....", ".####..........",
  "####..#........", "####.##........", ".#######...####", "..###########.#", "....#######...#",
];

/** 画面の横幅から決める、会場の奥行き。離れるのは、横幅が視野に入るように。 */
export function cinemaSize(width) {
  const first = Math.max(8, Math.round(width * 0.45));
  const rows = clamp(Math.round(width / 8), 3, 10);
  const house = first + rows * ROW_DEPTH;
  const rise = rows - 1;
  // ロビー: 最後の列の高さまでの階段と、その前の 4 ブロック
  const face = house + 2 + rise + 4;
  const court = clamp(Math.round(width * 0.25), 8, 20);
  return { first, rows, rise, house, face, court, depth: face + 1 + court, below: 1 };
}

export function cinema(frame) {
  const { sym, y, top, width, edge, back } = frame;
  const size = cinemaSize(width);
  const { first, rows, rise, house, face, depth } = size;
  const height = top - y;
  const scale = clamp(width / 64, 0.25, 2);
  const by = (value, least, most) => clamp(Math.round(value * scale), least, most);
  // 横の壁の内側の面、天井の高さ、ロビーの屋根、正面の扉のまわりの壁の幅
  const side = edge + clamp(Math.round(width * 0.125), 5, 12);
  const ceiling = top + clamp(Math.round(height * 0.16) + 1, 4, 9);
  const roof = y + clamp(Math.min(Math.round(height * 0.55) + 1, 30), rise + 5, ceiling - y);
  const gate = clamp(Math.round(Math.max(width * 0.185, height * 0.15)), 4, Math.min(18, side - 4));
  // 高い壁は、金の帯で何段かに分ける (正方形の動画では壁が 130 ブロックを超える)
  const count = Math.max(1, Math.round((ceiling - y) / TIER_HEIGHT));
  const levels = Array.from({ length: count + 1 }, (_, i) => y + Math.round(((ceiling - y) * i) / count));
  /** 壁の高さ [y0, y1] を、段ごとの [下, 上] に分ける (狭い段は除く)。 */
  const tiers = (y0, y1) => levels.slice(1).map((level, i) => [Math.max(y0, levels[i] + (i ? 3 : 0)), Math.min(y1, level - 3)])
    .filter(([low, high]) => high - low >= 4);
  const m = { ...size, side, ceiling, roof, gate, scale, by, height, levels, tiers, wide: side + 3 };

  sym(PAVING, [0, m.wide], [y - 1, y - 1], [back - 4, depth - 1]);
  sym("minecraft:polished_andesite_stairs", [0, m.wide], [y - 1, y - 1], [depth, depth], { side: "toward" });
  sym(FLOOR, [0, side - 1], [y - 1, y - 1], [back - 1, face - 1]);
  houseWalls(frame, m);
  houseRoof(frame, m);
  seats(frame, m);
  washLights(frame, m);
  lobby(frame, m);
  rearWall(frame, m);
  sidePillars(frame, m);
  proscenium(frame, m);
  medallion(frame, m);
  facade(frame, m);
  portico(frame, m);
  courtyard(frame, m);
  const row = Math.floor(rows / 2);
  return { y: y + row, out: first + row * ROW_DEPTH + 1 };
}

function houseWalls({ sym, y, back }, { side, ceiling, house, levels }) {
  sym(STONE, [side + 1, side + 1], [y, ceiling], [back - 3, house + 1]);
  sym(STONE, [0, side], [y, ceiling], [back - 3, back - 3]);
  sym(STONE, [0, side], [y, ceiling], [house + 1, house + 1]);
  sym(WALL, [side, side], [y, ceiling], [back - 2, house]);
  sym(BLACK, [0, side - 1], [y, ceiling], [back - 2, back - 2]);
  sym(WALL, [0, side - 1], [y, ceiling], [house, house]);
  sym(CEILING, [0, side - 1], [ceiling, ceiling], [back - 1, house - 1]);
  // 軒の下の赤い帯と、壁を区切る柱
  sym(RED, [0, side + 1], [ceiling + 1, ceiling + 1], [back - 3, house + 1]);
  for (let out = back - 2; out < house; out += 8) sym(CUT_STONE, [side + 2, side + 2], [y, ceiling], [out, out + 1]);
  for (const level of levels.slice(1, -1)) {
    sym(GOLD, [side, side], [level, level], [back, house - 1]);
    sym(GOLD, [0, side - 1], [level, level], [house, house]);
    sym(RED, [side + 1, side + 1], [level, level], [back - 3, house + 1]);
    sym(CUT_STONE, [side + 2, side + 2], [level + 1, level + 1], [back - 3, house + 1]);
  }
}

/** 客席の後ろの壁 (映写室の窓と飾り) と、ロビーの屋根の上に見える家の正面。 */
function rearWall({ sym, y }, { rise, side, ceiling, house, roof, gate, scale, levels, tiers }) {
  const room = ceiling - 4 - (y + rise + 6);
  if (room >= 3) {
    // 映写室の窓: 金の枠と明かり
    const window = [y + rise + 6, y + rise + 6 + (scale >= 0.8 ? 2 : 1)];
    sym(GOLD, [0, 4], [window[0] - 1, window[1] + 1], [house, house]);
    sym(LAMP, [0, 0], window, [house, house]);
    sym(BLACK, [1, 3], window, [house, house]);
  }
  for (let n = 9; n + 3 <= side - 2; n += 8) {
    for (const [low, high] of tiers(y + rise + 3, ceiling - 3)) {
      sym(GOLD, [n, n + 3], [low, high], [house, house]);
      sym(JADE, [n + 1, n + 2], [low + 1, high - 1], [house, house]);
    }
  }
  for (const level of levels.slice(1, -1)) {
    if (level > roof + 2) sym(RED, [0, side + 1], [level, level], [house + 1, house + 1]);
  }
  for (let n = gate + 3; n + 4 <= side; n += 8) {
    if (ceiling - roof < 8) break;
    for (const [low, high] of tiers(roof + 4, ceiling - 3)) {
      if (high - low < 6) continue;
      sym(CUT_STONE, [n, n + 4], [low - 2, high + 1], [house + 1, house + 2]);
      sym(GOLD, [n + 1, n + 3], [low, high], [house + 2, house + 2]);
      sym(JADE, [n + 1, n + 3], [low + 1, high - 1], [house + 2, house + 2]);
    }
  }
}

/** 家の低い寄棟の屋根。1 段ごとに 2 ブロックずつ小さくなる。 */
function houseRoof({ sym, back }, { side, ceiling, house, by }) {
  const layers = by(4, 2, 5);
  for (let i = 0; i < layers; i++) {
    const n = side + 2 - 2 * i;
    const outs = [back - 4 + 2 * i, house + 2 - 2 * i];
    const level = [ceiling + 2 + i, ceiling + 2 + i];
    if (n < 2 || outs[1] - outs[0] < 4) return;
    sym(COPPER, [0, n - 1], level, [outs[0] + 1, outs[1] - 1]);
    sym(COPPER_STAIRS, [0, n], level, [outs[0], outs[0]], { side: "away" });
    sym(COPPER_STAIRS, [0, n], level, [outs[1], outs[1]], { side: "toward" });
    sym(COPPER_STAIRS, [n, n], level, [outs[0] + 1, outs[1] - 1], { side: "inner" });
  }
}

function seats({ sym, y }, { first, rows, rise, side, house }) {
  const floorAt = (out) => (out < first ? y : y + Math.min(rise, Math.floor((out - first) / ROW_DEPTH)));
  for (let row = 0; row < rows; row++) {
    const out = first + row * ROW_DEPTH;
    const level = [y + row, y + row];
    if (row > 0) sym(FLOOR, [0, side - 1], [y + row - 1, y + row - 1], [out, house - 1]);
    sym(SEAT, [2, side - 4], level, [out + 1, out + 1], { side: "away" });
    sym(CARPET, [0, 1], level, [out, out + 1]);
    // 次の列への段 (通路)。最後の列の後ろは出入り口
    if (row < rows - 1) sym(STEP, [0, 1], level, [out + 2, out + 2], { side: "away" });
    else sym(CARPET, [0, 1], level, [out + 2, out + 2]);
  }
  sym(CARPET, [0, 1], [y, y], [7, first - 1]);
  for (let out = 2; out < house; out += DIM_LIGHT_STEP) {
    for (let n = 3; n < side - 2; n += DIM_LIGHT_STEP) {
      sym(DIM_LIGHT, [n, n], [floorAt(out) + 2, floorAt(out) + 2], [out, out]);
    }
  }
}

/** 横の壁・後ろの壁に沿った縦の光と、天井の下の光。 */
function washLights({ sym, y }, { rise, first, side, ceiling, house }) {
  const top = ceiling - 3;
  for (let out = 4; out < house; out += DIM_LIGHT_STEP) {
    const floor = y + (out < first ? 0 : Math.min(rise, Math.floor((out - first) / ROW_DEPTH)));
    sym(WASH_LIGHT, [side - 4, side - 4], [floor + 4, top], [out, out]);
  }
  for (let out = 3; out < house; out += 6) {
    for (let n = 1; n < side - 2; n += 6) sym(WASH_LIGHT, [n, n], [top, top], [out, out]);
  }
  for (let n = 1; n < side - 4; n += DIM_LIGHT_STEP) sym(WASH_LIGHT, [n, n], [y + rise + 5, top], [house - 4, house - 4]);
}

/** 最後の列の後ろの出入り口から、正面の扉までの階段と広間。 */
function lobby({ sym, y }, { rise, side, house, face, roof, depth }) {
  sym(STONE, [side + 1, side + 1], [y, roof], [house + 2, face + 1]);
  sym(WALL, [side, side], [y, roof - 1], [house + 2, face - 1]);
  sym(WALL, [0, side - 1], [y, roof - 1], [house + 2, house + 2]);
  sym(STONE, [0, side], [roof, roof], [house + 2, face + 1]);
  sym(CEILING, [0, side - 1], [roof - 1, roof - 1], [house + 3, face - 1]);
  // 出入り口のまわりの金の枠
  for (const out of [house, house + 2]) sym(GOLD, [0, 2], [y + rise, y + rise + 3], [out, out]);
  sym(AIR, [0, 1], [y + rise, y + rise + 2], [house, house + 2]);
  sym(CARPET, [0, 1], [y + rise, y + rise], [house, house + 2]);
  sym(DIM_LIGHT, [0, 1], [y + rise + 2, y + rise + 2], [house + 2, house + 2]);
  for (let i = 0; i < rise; i++) {
    const out = [house + 3 + i, house + 3 + i];
    const level = y + rise - 1 - i;
    sym(FLOOR, [0, 4], [y, level - 1], out);
    sym(STEP, [0, 3], [level, level], out, { side: "toward" });
    sym(i % 3 === 1 ? LAMP : GOLD, [4, 4], [level, level], out);
  }
  sym(CARPET, [0, 1], [y, y], [house + 3 + rise, depth - 1]);
  const middle = Math.floor((house + 3 + face - 1) / 2);
  for (let n = 7; n <= side - 3; n += 8) {
    sym(RED, [n, n], [y, roof - 2], [middle, middle]);
    sym(GOLD, [n, n], [y, y], [middle, middle]);
    sym(GOLD, [n, n], [roof - 2, roof - 2], [middle, middle]);
  }
  for (let n = 3; n <= side - 2; n += 8) {
    sym(WASH_LIGHT, [n, n], [y + (n > 4 ? 2 : rise + 2), roof - 3], [middle, middle]);
    sym(LAMP, [n, n], [roof - 2, roof - 2], [middle, middle]);
  }
  for (let n = 3; n <= side - 2; n += DIM_LIGHT_STEP) {
    for (const out of [house + 4, face - 3]) if (n > 4 || out > house + 3 + rise) sym(DIM_LIGHT, [n, n], [y + 2, y + 2], [out, out]);
  }
}

/** 横の壁の赤い八角の柱と、間の翡翠色の壁・明かり。 */
function sidePillars({ sym, y }, { first, side, ceiling, house, scale, levels, tiers }) {
  const start = 6;
  const end = house - 3;
  const count = Math.max(1, Math.round((end - start) / 9));
  const spots = Array.from({ length: count + 1 }, (_, i) => Math.round(start + ((end - start) * i) / count));
  for (let i = 0; i < count; i++) {
    const outs = [spots[i] + 3, spots[i + 1] - 3];
    // 客席の段より上
    const foot = y + 2 + Math.max(0, Math.floor((outs[1] - first) / ROW_DEPTH) + 1);
    if (outs[1] - outs[0] < 1) continue;
    const edge = outs[1] - outs[0] > 2 ? 1 : 0;
    const middle = Math.floor((outs[0] + outs[1]) / 2);
    for (const [low, high] of tiers(foot, ceiling - 3)) {
      sym(GOLD, [side, side], [low, high], outs);
      sym(JADE, [side, side], [low + 1, high - 1], [outs[0] + edge, outs[1] - edge]);
      const lamp = low + 1 + Math.round((high - 1 - low) * 0.3);
      sym(GOLD, [side - 1, side - 1], [lamp - 1, lamp - 1], [middle, middle]);
      sym(LAMP, [side - 1, side - 1], [lamp, lamp + (scale >= 0.6 ? 1 : 0)], [middle, middle]);
    }
  }
  for (const out of spots) {
    const rings = levels.slice(1).flatMap((level) => [level - 2, level - 5]);
    for (const [block, ys] of [[RED, [y, ceiling - 1]], ...rings.map((level) => [GOLD, [level, level]])]) {
      sym(block, [side - 1, side - 1], ys, [out - 1, out + 1]);
      sym(block, [side - 2, side - 2], ys, [out, out]);
    }
  }
}

/** 画面のまわりの金の額縁と、ひだのある幕。 */
function proscenium({ sym, y, top, edge, back }, { side, ceiling }) {
  // 画面とは 1 ブロック離す
  sym(GOLD, [edge + 2, edge + 2], [y, top + 2], [back, back]);
  sym(GOLD, [0, edge + 2], [top + 2, top + 2], [back, back]);
  for (let n = edge + 3; n < side; n++) sym(CURTAIN, [n, n], [y, ceiling - 1], [back, back + ((n - edge) % 2)]);
  for (let n = 0; n <= edge + 2; n++) sym(CURTAIN, [n, n], [top + 3, ceiling - 1], [back, back + (n % 2)]);
}

/** 天井の丸い飾り (輪と 16 本の光の筋) と、下がるシャンデリア。 */
function medallion(frame, { house, side, ceiling, scale }) {
  const { sym, away } = frame;
  const middle = Math.round(house / 2) + 1;
  const r = Math.min(side - 4, middle - 3, Math.round(frame.width * 0.28));
  if (r < 4) return;
  const under = [ceiling - 1, ceiling - 1];
  disc(frame, "minecraft:red_terracotta", middle, r - 0.5, [ceiling, ceiling]);
  const ray = (n, d) => {
    // 一番近い光の筋 (22.5 度ごと) までの距離
    const angle = Math.atan2(d, away(n));
    const near = Math.round(angle / (Math.PI / 8)) * (Math.PI / 8);
    return Math.hypot(away(n), d) * Math.abs(Math.sin(angle - near)) < 0.55;
  };
  for (const sign of [-1, 1]) {
    const line = (out) => {
      const spans = [];
      for (let n = 0; n <= frame.last(ellipseHalf(r - 1, r - 1, out - middle)); n++) {
        if (!ray(n, out - middle)) continue;
        if (spans.length && spans.at(-1)[1] === n - 1) spans.at(-1)[1] = n;
        else spans.push([n, n]);
      }
      return spans;
    };
    sweep(sign < 0 ? middle - r : middle, sign < 0 ? middle - 1 : middle + r, line, (span, outs) => sym(GOLD, span, under, outs));
  }
  disc(frame, GOLD, middle, r, under, { hole: r - 1.2 });
  disc(frame, GOLD, middle, r * 0.62, under, { hole: r * 0.62 - 1.1 });
  const bowl = clamp(r * 0.26, 1.2, 7);
  disc(frame, GOLD, middle, bowl, under);
  if (scale < 0.45) {
    disc(frame, LAMP, middle, 1.2, [ceiling - 2, ceiling - 2]);
    return;
  }
  sym("minecraft:iron_chain", [0, 0], [ceiling - 3, ceiling - 2], [middle, middle]);
  disc(frame, GOLD, middle, bowl, [ceiling - 4, ceiling - 4]);
  disc(frame, LAMP, middle, bowl - 1, [ceiling - 5, ceiling - 4]);
  disc(frame, LAMP, middle, Math.max(1.2, bowl * 0.5), [ceiling - 6, ceiling - 6]);
  sym(GOLD, [0, 0], [ceiling - 7, ceiling - 7], [middle, middle]);
}

/** ロビーの前の壁と、両わきの塔。 */
function facade({ sym, y }, { side, face, roof, gate, by }) {
  sym(STONE, [0, side + 1], [y, roof], [face, face + 1]);
  sym(COPPER, [0, side + 2], [roof + 1, roof + 1], [face - 1, face + 1]);
  sym(COPPER_STAIRS, [0, side + 2], [roof + 1, roof + 1], [face + 2, face + 2], { side: "toward" });
  sym(RED, [0, side + 1], [roof - 1, roof - 1], [face + 1, face + 1]);
  const tower = by(4, 2, 6);
  const tall = roof + by(6, 2, 9);
  const spots = [side + 3 - tower];
  if (side - gate >= 20) spots.push(gate + Math.round((side - gate) * 0.32));
  // 塔の間の飾り窓
  for (let n = gate + 3; n + 2 <= side - tower; n += 7) {
    if (roof - y < 11 || spots.some((spot) => n + 3 >= spot && n - 1 <= spot + tower)) continue;
    sym(GOLD, [n, n + 2], [y + 3, roof - 4], [face + 1, face + 1]);
    sym(JADE, [n, n + 2], [y + 4, roof - 5], [face + 1, face + 1]);
    sym(LAMP, [n + 1, n + 1], [y + 5, y + 5], [face + 1, face + 1]);
  }
  for (const n of spots) {
    const outs = [face - 1, face + tower - 2];
    sym(STONE, [n, n + tower - 1], [y, tall], outs);
    sym(RED, [n, n + tower - 1], [tall - 1, tall - 1], outs);
    sym(COPPER, [n - 1, n + tower], [tall + 1, tall + 1], [outs[0] - 1, outs[1] + 1]);
    for (let i = 1; i * 2 < tower; i++) {
      sym(CUT_STONE, [n + i, n + tower - 1 - i], [tall + 2 * i, tall + 2 * i], [outs[0] + i, outs[1] - i]);
      sym(COPPER, [n + i, n + tower - 1 - i], [tall + 2 * i + 1, tall + 2 * i + 1], [outs[0] + i, outs[1] - i]);
    }
  }
}

/** 正面の大柱・竜の壁・大屋根。 */
function portico(frame, { face, depth, roof, gate, ceiling, by }) {
  const { sym, y } = frame;
  const thick = by(4, 1, 6);
  const beam = Math.max(roof + 4, y + Math.round((ceiling - y) * 0.79) + 1);
  const outs = [face + 3, face + 2 + thick];
  const middle = (outs[0] + outs[1]) / 2;
  // 扉のまわりの石の壁。ロビーの屋根より上は裏まで石にする
  sym(CUT_STONE, [0, gate], [y, beam - 1], [face + 2, face + 2]);
  sym(STONE, [0, gate], [roof + 1, beam - 1], [face, face + 1]);
  const door = by(2.4, 1, 5);
  const lintel = y + by(6, 3, 9);
  sym(RED, [0, door + 2], [y, lintel + 1], [face + 2, face + 2]);
  sym(GOLD, [0, door + 1], [y, lintel], [face + 2, face + 2]);
  sym(AIR, [0, door], [y, lintel - 1], [face, face + 2]);
  sym(CARPET, [0, 1], [y, y], [face, face + 2]);
  sym(DIM_LIGHT, [0, 0], [y + 2, y + 2], [face + 1, face + 1]);
  dragon(frame, { room: gate - thick - 1, ys: [lintel + 3, beam - 3], out: face + 3 });
  // 大柱: 黒い柱頭と足
  const span = [gate - thick, gate - 1];
  drum(frame, RED, span, [y, beam - 1], outs);
  const head = Math.max(1, Math.round((beam - y) * 0.13));
  drum(frame, IRON, [span[0] - 1, span[1] + 1], [beam - head, beam - 1], [outs[0] - (thick > 1 ? 1 : 0), outs[1] + 1]);
  drum(frame, IRON, [span[0] - 1, span[1] + 1], [y, y + (thick > 2 ? 1 : 0)], [outs[0] - (thick > 1 ? 1 : 0), outs[1] + 1]);
  // 柱の前から、柱と竜の壁を照らす
  for (let n = 1; n <= gate; n += 6) {
    sym(FLOOD_LIGHT, [n, n], [lintel + 1, beam - 2], [outs[1] + 2, outs[1] + 2]);
    if (n < span[0] - 1) sym(FLOOD_LIGHT, [n, n], [lintel + 1, beam - 2], [face + 5, face + 5]);
  }
  // 軒の下の金の梁と明かり
  sym(GOLD, [0, gate + 1], [beam, beam], [face, outs[1] + 1]);
  for (let n = 1; n < span[0]; n += 4) sym(LAMP, [n, n], [beam, beam], [Math.round(middle), Math.round(middle)]);
  // 反りのある大屋根。上ほど急に細くなる
  const layers = Math.max(5, Math.round((beam - y) * 0.56));
  const wide = [gate + by(6, 2, 9), Math.max(1, Math.round(gate * 0.55))];
  const deep = [Math.min(thick / 2 + by(6, 2, 9), depth - 3 - middle), Math.max(1, thick / 2)];
  const curve = ([low, high], t, power) => high + (low - high) * (1 - t) ** power;
  sweep(beam + 1, beam + layers, (level) => [[0, Math.round(curve(wide, (level - beam - 1) / (layers - 1), 2.3))]], (reach, ys) => {
    // 同じ幅が続く段でも、奥行きは 1 段ずつ変える
    for (let level = ys[0]; level <= ys[1]; level++) {
      const d = curve(deep, (level - beam - 1) / (layers - 1), 1.9);
      sym(COPPER, reach, [level, level], [Math.round(middle - d), Math.round(middle + d)]);
    }
  });
  // 軒のすみの反り上がり
  const corners = [Math.round(middle - deep[0]), Math.round(middle + deep[0])];
  for (const [i, out] of corners.entries()) {
    sym(COPPER, [wide[0], wide[0] + 1], [beam + 2, beam + 2], i ? [out, out + 1] : [out - 1, out]);
    sym(COPPER, [wide[0] + 1, wide[0] + 1], [beam + 3, beam + 3], i ? [out + 1, out + 1] : [out - 1, out - 1]);
  }
  // 棟の金の飾り
  const ridge = beam + layers + 1;
  const line = [Math.floor(middle), Math.ceil(middle)];
  sym(GOLD, [0, wide[1]], [ridge, ridge], line);
  sym(GOLD, [wide[1], wide[1] + 1], [ridge + 1, ridge + 1], line);
  sym(GOLD, [wide[1] + 1, wide[1] + 1], [ridge + 2, ridge + 2], line);
  sym(GOLD, [0, Math.min(1, wide[1])], [ridge + 1, ridge + 1], line);
  sym(GOLD, [0, 0], [ridge + 2, ridge + 3], line);
}

/** 扉の上の竜。入る大きさに合わせて縮める。小さければ付けない。 */
function dragon({ add, sym, low, high }, { room, ys, out }) {
  const columns = DRAGON[0].length;
  const wide = high + room - (low - room) + 1;
  const tall = ys[1] - ys[0] + 1;
  const scale = Math.min(wide / columns, tall / DRAGON.length);
  if (scale < 0.7) return;
  const size = [Math.floor(columns * scale), Math.floor(DRAGON.length * scale)];
  const left = low - room + Math.floor((wide - size[0]) / 2);
  const head = ys[1] - Math.floor((tall - size[1]) / 2);
  // 竜のまわりの金の枠 (壁の面)
  if (tall >= size[1] + 4) {
    sym(GOLD, [0, room], [head - size[1] - 1, head + 2], [out - 1, out - 1]);
    sym(CUT_STONE, [0, room - 1], [head - size[1], head + 1], [out - 1, out - 1]);
  }
  const pixel = (i, j) => DRAGON[Math.min(DRAGON.length - 1, Math.floor((j + 0.5) / scale))][Math.min(columns - 1, Math.floor((i + 0.5) / scale))];
  for (let j = 0; j < size[1]; j++) {
    for (let i = 0; i < size[0]; i++) {
      const mark = pixel(i, j);
      let end = i;
      while (end + 1 < size[0] && pixel(end + 1, j) === mark) end++;
      if (mark !== ".") {
        add(mark === "r" ? "minecraft:redstone_block" : "minecraft:raw_gold_block", [left + i, left + end], [head - j, head - j], [out, out]);
      }
      i = end;
    }
  }
}

/** 楕円の前庭: 両わきの壁、敷石、狛犬、木、明かり。 */
function courtyard(frame, { side, face, court, depth, gate, roof, by }) {
  const { sym, y, last } = frame;
  const a = side + 2.5;
  const open = Math.ceil(a * 0.55);
  const tall = by(6, 2, 9);
  sweep(face + 2, depth - 1, (out) => {
    const d = out - face - 1;
    return [[Math.max(open, last(ellipseHalf(a - 2, court - 2.2, d)) + 1), last(ellipseHalf(a, court - 0.2, d))]];
  }, (span, outs) => {
    sym(STONE, span, [y, y + tall - 1], outs);
    sym(COPPER_SLAB, span, [y + tall, y + tall], outs);
  });
  // 手形の敷石のような、明るい四角
  for (let out = face + 5; out + 1 < depth; out += 3) {
    for (let n = 3; n + 1 < open; n += 3) sym(SLAB, [n, n + 1], [y - 1, y - 1], [out, out + 1]);
  }
  for (let out = face + 8; out < depth - 1; out += 5) {
    sym("minecraft:crimson_fence", [3, 3], [y, y + 2], [out, out]);
    sym(LAMP, [3, 3], [y + 3, y + 3], [out, out]);
  }
  // 前庭と正面の壁の、夜の明かり
  for (let n = 3; n < side; n += DIM_LIGHT_STEP) {
    for (let out = face + 5; out < depth; out += DIM_LIGHT_STEP) sym(DIM_LIGHT, [n, n], [y + 2, y + 2], [out, out]);
    if (n > gate + 1) sym(WASH_LIGHT, [n, n], [y + 3, roof], [face + 5, face + 5]);
  }
  if (side - gate < 12 || court < 12) return;
  // 狛犬: 台・体・前足・頭
  const at = gate + 3;
  const out = face + 7;
  sym(IRON, [at, at + 1], [y, y], [out, out + 3]);
  sym("minecraft:andesite", [at, at + 1], [y + 1, y + 2], [out, out + 1]);
  sym("minecraft:andesite", [at, at + 1], [y + 1, y + 3], [out + 2, out + 2]);
  sym("minecraft:chiseled_stone_bricks", [at, at + 1], [y + 4, y + 4], [out + 2, out + 3]);
  sym("minecraft:andesite", [at, at + 1], [y + 5, y + 5], [out + 2, out + 2]);
  // やしの木
  const trunk = by(9, 5, 13);
  for (const [n, o] of [[open - 2, face + 6], [Math.min(open + 5, side - 6), face + 5]]) {
    if (n + 2 > side - 4) continue;
    sym(IRON, [n - 1, n + 1], [y, y], [o - 1, o + 1]);
    sym("minecraft:moss_block", [n, n], [y, y], [o, o]);
    sym("minecraft:jungle_log", [n, n], [y + 1, y + trunk], [o, o]);
    const leaf = { states: LEAF_STATES };
    sym("minecraft:jungle_leaves", [n - 2, n + 2], [y + trunk + 1, y + trunk + 1], [o, o], leaf);
    sym("minecraft:jungle_leaves", [n, n], [y + trunk + 1, y + trunk + 1], [o - 2, o + 2], leaf);
    sym("minecraft:jungle_leaves", [n - 1, n + 1], [y + trunk + 1, y + trunk + 1], [o - 1, o + 1], leaf);
    for (const d of [-3, 3]) {
      sym("minecraft:jungle_leaves", [n + d, n + d], [y + trunk, y + trunk], [o, o], leaf);
      sym("minecraft:jungle_leaves", [n, n], [y + trunk, y + trunk], [o + d, o + d], leaf);
    }
  }
}
