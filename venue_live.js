/**
 * ライブ会場。ロサンゼルスの丘にある野外音楽堂をモチーフにした形 (名前や文字は入れない)。
 * 舞台: 画面を囲む白いアーチの重なりと、間の色の明かり、上に浮く楕円の輪、両わきの塔と音響。
 * 客席: 舞台を囲んで曲がる段 (前はボックス席、後ろは長いす)、丘と木、上の通路から入口へ下りる階段。
 * 3D の設計: docs/superpowers/specs/2026-12-23-famous-venues-design.md
 */
import { LEAF_STATES, clamp, ellipseHalf, sweep, without } from "./venue_shapes.js";

const WHITE = "minecraft:smooth_quartz";
const WHITE_STAIRS = "minecraft:smooth_quartz_stairs";
const TOWER = "minecraft:white_concrete";
const BACKDROP = "minecraft:light_gray_concrete";
const WARM = "minecraft:shroomlight";
const PINK = "minecraft:pearlescent_froglight";
const PINK_GLASS = "minecraft:magenta_stained_glass";
const LAMP = "minecraft:sea_lantern";
const LANTERN = "minecraft:ochre_froglight";
const STAGE = "minecraft:birch_planks";
const PAVING = "minecraft:smooth_stone";
const TIER = "minecraft:light_gray_concrete";
const TIER_STAIRS = "minecraft:stone_brick_stairs";
const BENCH = "minecraft:birch_slab";
const BOX_SEAT = "minecraft:waxed_oxidized_cut_copper_slab";
const GRASS = "minecraft:moss_block";
const SPEAKER = "minecraft:black_concrete";
// 見えない弱い光。暗い所をなくす (敵が湧かず、足元が見える)
const DIM_LIGHT = "minecraft:light_block_11";
const DIM_LIGHT_STEP = 8;

const ROW_DEPTH = 3;
// 舞台は客席の床から 2 段。舞台の平らな所は画面の前 8 ブロックまで、その先は弓なり
const DECK = 2;
const APRON = 8;
const TERRACE = 4;
const PLAZA = 8;

/** 画面の横幅から決める、会場の奥行き。 */
export function liveSize(width) {
  const first = Math.max(APRON + 6, Math.round(width * 0.45));
  const rows = clamp(Math.round(width / 8), 3, 10);
  const last = first + rows * ROW_DEPTH;
  return { first, rows, last, depth: last + TERRACE + rows + PLAZA, below: 1 + DECK };
}

export function live(frame) {
  const { sym, y, top, width, back, last: within } = frame;
  const size = liveSize(width);
  const { first, rows, last, depth } = size;
  const ground = y - DECK;
  const scale = clamp(width / 64, 0.25, 2);
  const by = (value, least, most) => clamp(Math.round(value * scale), least, most);
  // 一番内側のアーチ: まっすぐな足の上に、画面の角のすぐ外を通る楕円
  const tall = top - ground + 1;
  const a = 1.25 * (width / 2 + 1);
  const spring = 0.5 * tall;
  const b = (tall + 1 - spring) / 0.6;
  const rings = width >= 96 ? 5 : width >= 48 ? 4 : width >= 28 ? 3 : 2;
  /** r だけ大きいアーチの、高さ level のマスでの半分の幅。 */
  const reach = (r, level) => {
    const z = level - ground + 0.5 - spring;
    return z <= 0 ? a + r : ellipseHalf(a + r, b + r, z);
  };
  const crown = ground + Math.floor(spring + b);
  const wing = within(a + 2 * rings);
  const tower = by(6, 3, 8);
  const wide = wing + tower + 1;
  const bow = by(6, 3, 9);
  // 客席の列の円: 中心は画面の奥
  const center = Math.round(first * 0.7);
  const field = APRON + bow + 3;
  const m = {
    ...size, ground, scale, by, a, reach, crown, wing, tower, wide, bow, center, field, rings,
    ring: first + center, wall: back - 3, front: Math.max(5, back - 3 + 2 * rings),
  };

  sym(PAVING, [0, wide], [ground - 1, ground - 1], [m.wall, depth - 1]);
  sym("minecraft:stone_stairs", [0, wide], [ground - 1, ground - 1], [depth, depth], { side: "toward" });
  shell(frame, m);
  stage(frame, m);
  tiers(frame, m);
  lightGrid(frame, m);
  benches(frame, m);
  halo(frame, m);
  towers(frame, m);
  entrance(frame, m);
  pines(frame, m);
  const row = Math.floor(rows * 0.6);
  return { y: ground + row, out: first + row * ROW_DEPTH + 1 };
}

/** 白いアーチの重なり。手前ほど大きい。段の角に色の明かりを入れる。 */
function shell({ sym, y, last }, { ground, reach, crown, rings, wall, front }) {
  const peak = crown + 2 * rings + 2;
  sweep(ground, peak, (level) => [[0, last(reach(1, level))]], (span, ys) => sym(BACKDROP, span, ys, [wall, wall]));
  for (let i = 0; i < rings; i++) {
    const near = front - 2 * (rings - 1 - i);
    const outs = [i ? near - 1 : wall + 1, near];
    sweep(ground, peak, (level) => [[last(reach(2 * i, level)) + 1, last(reach(2 * i + 2.6, level))]],
      (span, ys) => sym(WHITE, span, ys, outs));
    sweep(y, peak, (level) => [[last(reach(2 * i - 1, level)) + 1, last(reach(2 * i, level))]],
      (span, ys) => {
        // 桃色は、明かりの前に色のガラスを重ねる (桃色に光るブロックは白に近い)
        if (i % 2) sym(PINK, span, ys, [outs[0] - 1, outs[0] - 1]);
        sym(i % 2 ? PINK_GLASS : WARM, span, ys, [outs[0], outs[0]]);
      });
  }
}

/** 木の舞台。前の縁は弓なりで、白い縁と足元の明かり。両はしに階段。 */
function stage({ sym, y, last }, { ground, a, wing, bow, wall }) {
  sym(WHITE, [0, wing], [ground, y - 2], [wall + 1, APRON]);
  sym(STAGE, [0, wing], [y - 1, y - 1], [wall + 1, APRON]);
  const line = (out) => last(ellipseHalf(a - 1, bow + 0.6, out - APRON));
  for (let out = APRON + 1; out <= APRON + bow; out++) {
    const reach = line(out);
    const next = out === APRON + bow ? -1 : line(out + 1);
    sym(WHITE, [0, reach], [ground, y - 2], [out, out]);
    sym(STAGE, [0, reach], [y - 1, y - 1], [out, out]);
    // 外から見える縁
    const edge = [Math.min(next + 1, reach), reach];
    sym(WHITE, edge, [y - 1, y - 1], [out, out]);
    for (let n = Math.ceil(edge[0] / 4) * 4; n <= edge[1]; n += 4) sym(LAMP, [n, n], [ground, ground], [out, out]);
  }
  sym(WHITE, [wing - 2, wing - 1], [ground, ground], [APRON + 1, APRON + 1]);
  sym(WHITE_STAIRS, [wing - 2, wing - 1], [y - 1, y - 1], [APRON + 1, APRON + 1], { side: "toward" });
  sym(WHITE_STAIRS, [wing - 2, wing - 1], [ground, ground], [APRON + 2, APRON + 2], { side: "toward" });
}

/** 中心から r より外にある最初の n (線 out の上)。 */
function outside({ away }, { center }, r, out) {
  const rest = r * r - (out + center) ** 2;
  if (rest <= 0) return 0;
  return Math.max(0, Math.ceil(Math.sqrt(rest) - away(0)));
}

/** 舞台を囲んで曲がる客席の段と、その後ろの丘。 */
function tiers(frame, m) {
  const { sym } = frame;
  const { ground, ring, rows, wide, field, last } = m;
  for (let k = 1; k <= rows; k++) {
    const level = [ground + k - 1, ground + k - 1];
    sweep(field, last - 1, (out) => [[outside(frame, m, ring + k * ROW_DEPTH, out), wide]],
      (span, outs) => sym(k === rows ? GRASS : TIER, span, level, outs));
  }
  sym(WHITE, [0, wide], [ground, ground + rows - 1], [last, last + TERRACE - 1]);
}

const sideAisle = ({ a }) => Math.round(a * 0.6);

/** 前の列はボックス席、後ろの列は長いす。真ん中と左右に階段の通路。 */
function benches(frame, m) {
  const { sym, away } = frame;
  const { ground, ring, rows, wide, field, last, center } = m;
  const aisle = sideAisle(m);
  const boxes = rows >= 6 ? 3 : 1;
  for (let k = 0; k < rows; k++) {
    const r = ring + k * ROW_DEPTH;
    const level = [ground + k, ground + k];
    sweep(field, last - 1, (out) => without(
      [outside(frame, m, r + 1, out), Math.min(wide - 1, outside(frame, m, r + 2, out) - 1)], [[0, 1], [aisle - 1, aisle + 1]],
    ), (span, outs) => sym(k < boxes ? BOX_SEAT : BENCH, span, level, outs, { states: { "minecraft:vertical_half": "bottom" } }));
  }
  // 1 段上がる所の階段
  for (let k = 1; k <= rows; k++) {
    const r = ring + k * ROW_DEPTH;
    const level = [ground + k - 1, ground + k - 1];
    for (const n of [0, 1, aisle - 1, aisle, aisle + 1]) {
      const out = Math.ceil(Math.sqrt(r * r - away(n) ** 2) - center) - 1;
      if (out >= field && out < last) sym(TIER_STAIRS, [n, n], level, [out, out], { side: "away" });
    }
  }
}

function levelAt({ away }, { center, ring, rows, field, last }, n, out) {
  if (out < field || out >= last) return 0;
  return clamp(Math.floor((Math.hypot(away(n), out + center) - ring) / ROW_DEPTH), 0, rows);
}

function lightGrid(frame, m) {
  const { sym, y } = frame;
  for (let out = 3; out < m.depth; out += DIM_LIGHT_STEP) {
    for (let n = 3; n <= m.wide; n += DIM_LIGHT_STEP) {
      // 塔と階段の中には置かない (後から塔を置く)
      const level = out <= APRON ? y : out >= m.last && out < m.last + TERRACE + m.rows ? m.ground + m.rows
        : m.ground + levelAt(frame, m, n, out);
      sym(DIM_LIGHT, [n, n], [level + 2, level + 2], [out, out]);
    }
  }
}

/** 舞台の上に浮く楕円の輪と、下向きの明かり。 */
function halo(frame, { crown, front, scale, by }) {
  const { sym, top, edge, last } = frame;
  if (scale < 0.5 || crown - top < 7) return;
  const level = Math.round((top + crown) / 2);
  const a = (edge + 1) * 0.6;
  const b = by(5, 3, 7) + 0.5;
  const middle = front - 2;
  sweep(Math.ceil(middle - b), Math.floor(middle + b), (out) => {
    const hole = last(ellipseHalf(a - 2, b - 1.6, out - middle)) + 1;
    return [[hole, last(ellipseHalf(a, b, out - middle))]];
  }, (span, outs) => sym("minecraft:iron_block", span, [level, level], outs));
  for (const angle of [0, 30, 60, 90, 120, 150, 180]) {
    const n = Math.round((a - 1.5) * Math.sin((angle * Math.PI) / 180));
    const out = Math.round(middle + (b - 1) * Math.cos((angle * Math.PI) / 180));
    sym(LAMP, [n, n], [level - 1, level - 1], [out, out]);
  }
  sym("minecraft:iron_chain", [Math.round(a * 0.5), Math.round(a * 0.5)], [level + 1, level + 3], [middle, middle]);
}

/** 段のある塔と、アーチの前に下がる音響。 */
function towers({ sym }, { ground, crown, wing, tower, wall, front, scale, by }) {
  const tall = crown - ground;
  const deep = Math.max(wall + by(9, 4, 12), 1);
  const steps = [[0, 0.5], [1, 0.62], [2, 0.72]];
  for (const [inset, part] of steps) {
    if (tower - 2 * inset < 1) break;
    sym(inset % 2 ? BACKDROP : TOWER, [wing + 1 + inset, wing + tower - inset], [ground, ground + Math.round(tall * part)],
      [wall + inset, deep - inset]);
  }
  const middle = wing + 1 + Math.floor((tower - 1) / 2);
  sym(LAMP, [middle, middle + (tower % 2 ? 0 : 1)], [ground + 3, ground + Math.round(tall * 0.45)], [deep, deep]);
  // 音響: 上は前へ、下は舞台の側へ曲がる
  const hang = [ground + Math.round(tall * 0.24), ground + Math.round(tall * 0.6)];
  const wideness = scale >= 0.6 ? 3 : 2;
  const span = [wing - wideness - 1, wing - 2];
  const third = (hang[1] - hang[0]) / 3;
  for (let i = 0; i < 3; i++) {
    const ys = [Math.round(hang[0] + third * i) + (i ? 1 : 0), Math.round(hang[0] + third * (i + 1))];
    sym(SPEAKER, span, ys, [front + 1 + i, front + 2 + i]);
  }
  for (let level = hang[0] + 2; level < hang[1]; level += 3) {
    const i = Math.min(2, Math.max(0, Math.ceil((level - hang[0]) / third) - 1));
    sym("minecraft:gray_concrete", span, [level, level], [front + 2 + i, front + 2 + i]);
  }
  sym("minecraft:iron_block", [span[0] + 1, span[1]], [hang[1] + 1, hang[1] + 1], [front, front + 4]);
}

/** 上の通路から入口の広場へ下りる階段と、段のある門柱。 */
function entrance({ sym }, { ground, rows, last, depth, wide, by }) {
  const half = by(4, 2, 7);
  const edge = last + TERRACE;
  sym("minecraft:iron_bars", [half + 1, wide], [ground + rows, ground + rows], [edge - 1, edge - 1]);
  for (let i = 0; i < rows; i++) {
    const outs = [edge + i, edge + i];
    const level = ground + rows - 1 - i;
    sym(WHITE, [0, half], [ground, level - 1], outs);
    sym(WHITE_STAIRS, [0, half], [level, level], outs, { side: "toward" });
    sym(TOWER, [half + 1, half + 2], [ground, level + 1], outs);
  }
  // 通路の後ろの壁を区切る柱と、間の明かり
  for (let n = half + 6; n <= wide; n += 6) {
    sym(TOWER, [n, n], [ground, ground + rows], [edge, edge]);
    if (n + 3 <= wide) sym(LANTERN, [n + 3, n + 3], [ground + 1, ground + 1], [edge - 1, edge - 1]);
  }
  const size = by(5, 3, 7);
  const n0 = half + 3;
  const outs = [depth - size, depth - 2];
  const heights = [by(9, 4, 14), by(13, 6, 20), by(17, 8, 26)];
  for (const [i, height] of heights.entries()) {
    if (size - 2 * i < 1 || outs[1] - outs[0] - 2 * i < 0) break;
    sym(i % 2 ? BACKDROP : TOWER, [n0 + i, n0 + size - 1 - i], [ground, ground + height - 1], [outs[0] + i, outs[1] - i]);
    sym(LANTERN, [n0 + i, n0 + size - 1 - i], [ground + height, ground + height], [outs[0] + i, outs[1] - i]);
  }
  const middle = n0 + Math.floor(size / 2);
  sym(PINK, [middle, middle], [ground + 2, ground + heights[0] - 2], [outs[1], outs[1]]);
  // 低い壁と生け垣
  const wall = by(2, 1, 3);
  sym(WHITE, [n0 + size, wide], [ground, ground + wall - 1], [depth - 3, depth - 3]);
  sym("minecraft:spruce_leaves", [n0 + size, wide], [ground + wall, ground + wall], [depth - 3, depth - 3], { states: LEAF_STATES });
}

/** 丘の上の木。丘になっている所にだけ立てる。 */
function pines(frame, m) {
  const { sym } = frame;
  const { ground, rows, wide, last, by } = m;
  const spots = [[wide - 4, last - 5, 13], [wide - 11, last - 3, 10], [wide - 3, last - 13, 11], [wide - 19, last - 3, 9]];
  for (const [n, out, size] of spots) {
    const radius = by(3, 1, 4);
    if (n - radius < 3 || levelAt(frame, m, n - radius + 1, out) < rows || levelAt(frame, m, n, out - radius + 1) < rows) continue;
    const tall = by(size, 5, 20);
    const foot = ground + rows;
    sym("minecraft:spruce_log", [n, n], [foot, foot + tall - 2], [out, out]);
    for (let i = 2; i <= tall; i++) {
      // 2 段ごとに広い・狭いをくり返しながら、上ほど細く
      const r = Math.max(0, Math.round(radius * (1 - (i - 2) / (tall - 1)) + (i % 2 ? -0.6 : 0.3)));
      const level = [foot + i, foot + i];
      const leaf = { states: LEAF_STATES };
      for (let d = 0; d <= r; d++) {
        const reach = r - Math.max(0, d - 1);
        for (const o of d ? [out - d, out + d] : [out]) {
          if (i > tall - 2 || d) sym("minecraft:spruce_leaves", [n - reach, Math.min(wide, n + reach)], level, [o, o], leaf);
          else {
            sym("minecraft:spruce_leaves", [n - reach, n - 1], level, [o, o], leaf);
            sym("minecraft:spruce_leaves", [n + 1, Math.min(wide, n + reach)], level, [o, o], leaf);
          }
        }
      }
    }
  }
}
