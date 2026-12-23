/** 会場 (venue_cinema.js・venue_live.js) が使う、曲線を箱の並びにする計算。Minecraft の API は使わない。 */

export const clamp = (value, least, most) => Math.min(most, Math.max(least, value));

/** 枯れない葉。 */
export const LEAF_STATES = Object.freeze({ persistent_bit: true, update_bit: false });

/** 半分の幅 a・高さ b の楕円の、真ん中から t の高さでの半分の幅。楕円の外は 0。 */
export function ellipseHalf(a, b, t) {
  const rest = 1 - (t / b) ** 2;
  return rest > 0 ? a * Math.sqrt(rest) : 0;
}

/**
 * from〜to の線ごとに spans(線) の区間 [[n0, n1], …] を求め、同じ区間が続く線をまとめて put([n0, n1], [線, 線]) を呼ぶ。
 */
export function sweep(from, to, spans, put) {
  let running = [];
  for (let line = from; line <= to + 1; line++) {
    const next = line > to ? [] : spans(line).filter(([n0, n1]) => n0 <= n1);
    const kept = [];
    for (const item of running) {
      const same = next.findIndex(([n0, n1]) => n0 === item.span[0] && n1 === item.span[1]);
      if (same >= 0) {
        next.splice(same, 1);
        kept.push(item);
      } else {
        put(item.span, [item.start, line - 1]);
      }
    }
    running = [...kept, ...next.map((span) => ({ span, start: line }))];
  }
}

/** 床の上の円 (middle, 半径 r)。hole より内側は置かない。 */
export function disc(frame, block, middle, r, ys, { hole = 0, options } = {}) {
  sweep(Math.ceil(middle - r), Math.floor(middle + r), (out) => {
    const inner = hole > 0 ? frame.last(ellipseHalf(hole, hole, out - middle)) + 1 : 0;
    return [[inner, frame.last(ellipseHalf(r, r, out - middle))]];
  }, (span, outs) => frame.sym(block, span, ys, outs, options));
}

/** 角を落とした柱。横 n0〜n1、奥行き o0〜o1。 */
export function drum(frame, block, [n0, n1], ys, [o0, o1]) {
  const size = Math.min(n1 - n0, o1 - o0) + 1;
  const cut = size >= 6 ? 2 : size >= 3 ? 1 : 0;
  for (let i = 0; i <= cut; i++) frame.sym(block, [n0 + i, n1 - i], ys, [o0 + cut - i, o1 - cut + i]);
}

/** 区間 [n0, n1] から holes の区間を除いた残り。 */
export function without([n0, n1], holes) {
  let spans = [[n0, n1]];
  for (const [h0, h1] of holes) {
    spans = spans.flatMap(([a, b]) => (h1 < a || h0 > b ? [[a, b]] : [[a, h0 - 1], [h1 + 1, b]]));
  }
  return spans.filter(([a, b]) => a <= b);
}
