// GOP の区間符号 (mvcodec/rangecode.py の pack_gop_range と同じ規則)。ブラウザ版の変換だけが使う。
// Pyodide の Python では、この 1 ビットずつの処理が実写の変換時間の 4〜7 割を占めていた (docs/research/web_speed.md)。
// 計算はすべて整数なので、結果は Python 版と 1 バイトも違わない (tests/test_web_speed.py)。
// 想定外の形のコマは null を返し、Python 版に任せる (同じ例外を出すため)。
"use strict";

const RangeCoder = (() => {
  const TOP = 0x1000000;
  const PROB_INIT = 1024;
  const MOVE_BITS = 5;
  const LEVEL_MOVE_BITS = 4;
  const [HEADER, MV_GAP, MV_VEC, TILE_GAP, TILE_REF] = [0, 1, 2, 3, 4];

  function pack(gop, spans) {
    const bytes = new Uint16Array(5 * 256).fill(PROB_INIT);
    const slots = new Uint16Array(64).fill(PROB_INIT);
    const extras = new Uint16Array(64 * 4).fill(PROB_INIT);
    const lengths = new Uint16Array(64).fill(PROB_INIT);
    const levels = new Uint16Array(128 * 128).fill(PROB_INIT);

    let out = new Uint8Array(gop.length + 64);
    let size = 0;
    function emit(byte) {
      if (size === out.length) {
        const bigger = new Uint8Array(out.length * 2);
        bigger.set(out);
        out = bigger;
      }
      out[size++] = byte;
    }
    function emitVarint(value) {
      while (value >= 0x80) {
        emit((value & 0x7F) | 0x80);
        value = Math.floor(value / 128);
      }
      emit(value);
    }

    // low は 2^32 を超える (桁上げ) ので、ビット演算でなく普通の数で足す
    let low = 0;
    let range = 0xFFFFFFFF;
    let cache = 0;
    let cacheSize = 1;
    function shiftLow() {
      if (low < 0xFF000000 || low >= 0x100000000) {
        const carry = low >= 0x100000000 ? 1 : 0;
        let byte = cache;
        do {
          emit((byte + carry) & 0xFF);
          byte = 0xFF;
        } while (--cacheSize > 0);
        cache = (low / TOP) & 0xFF;
      }
      cacheSize++;
      low = (low & 0x00FFFFFF) * 256;
    }
    // probs の base から始まるビット木で、value の nbits ビットを上位から書く
    function tree(probs, base, value, nbits, move) {
      let node = 1;
      for (let k = nbits - 1; k >= 0; k--) {
        const p = probs[base + node];
        const bound = (range >>> 11) * p;
        if ((value >>> k) & 1) {
          low += bound;
          range -= bound;
          probs[base + node] = p - (p >> move);
          node = (node << 1) | 1;
        } else {
          range = bound;
          probs[base + node] = p + ((2048 - p) >> move);
          node <<= 1;
        }
        while (range < TOP) {
          range *= 256;
          shiftLow();
        }
      }
    }
    function direct(value, nbits) {
      for (let k = nbits - 1; k >= 0; k--) {
        range = Math.floor(range / 2);
        if ((value >>> k) & 1) low += range;
        while (range < TOP) {
          range *= 256;
          shiftLow();
        }
      }
    }
    function encodeGap(gap) {
      const nb = 32 - Math.clz32(gap);
      const slot = gap < 4 ? gap : 2 * (nb - 1) + ((gap >>> (nb - 2)) & 1);
      tree(slots, 0, slot, 6, MOVE_BITS);
      if (slot < 4) return;
      const extraBits = (slot >> 1) - 1;
      const rest = gap & ((1 << extraBits) - 1);
      const modeled = Math.min(extraBits, 2);
      tree(extras, slot * 4, rest >>> (extraBits - modeled), modeled, MOVE_BITS);
      if (extraBits > modeled) direct(rest & ((1 << (extraBits - modeled)) - 1), extraBits - modeled);
    }

    let pos = 0;
    let odd = false;
    // varint を 1 つ読む (model が 0 以上なら、読んだバイトをその木で書く)。2^53 を超える値と切れたデータは odd
    function varint(model) {
      let value = 0;
      let scale = 1;
      for (;;) {
        if (pos >= gop.length || scale > 2 ** 42) {
          odd = true;
          return 0;
        }
        const b = gop[pos++];
        if (model >= 0) tree(bytes, model * 256, b, 8, MOVE_BITS);
        value += (b & 0x7F) * scale;
        if (b < 0x80) return value;
        scale *= 128;
      }
    }

    emit(2);
    emitVarint(spans.length / 2);
    emitVarint(gop.length);
    let previous = 0;
    for (let i = 0; i < spans.length; i += 2) {
      pos = spans[i];
      const end = pos + spans[i + 1];
      const header = varint(HEADER);
      for (const [flag, gapModel, valueModel] of [[2, MV_GAP, MV_VEC], [4, TILE_GAP, TILE_REF]]) {
        if (!(header & flag)) continue;
        const count = varint(HEADER);
        for (let k = 0; k < count && !odd; k++) {
          varint(gapModel);
          varint(valueModel);
        }
      }
      const runs = varint(HEADER);
      let parsed = 0;
      while (pos < end && !odd) {
        const before = pos;
        const value = varint(-1);
        const gap = Math.floor(value / 8192);
        // 最短でない varint は、開くと元のバイト列に戻らない
        if (odd || gap >= 2 ** 31 || (pos - before > 1 && gop[pos - 1] === 0)) return null;
        parsed++;
        encodeGap(gap);
        tree(lengths, 0, (value >>> 7) & 0x3F, 6, MOVE_BITS);
        const level = value & 0x7F;
        tree(levels, previous * 128, level, 7, LEVEL_MOVE_BITS);
        previous = level;
      }
      if (odd || parsed !== runs || pos !== end) return null;
    }
    for (let i = 0; i < 5; i++) shiftLow();
    return out.slice(0, size);
  }

  return { pack };
})();
