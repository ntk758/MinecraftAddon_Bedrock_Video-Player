/**
 * ワールドの範囲を調べる・読み込ませる道具 (Script API 2.x)。ブロックモード (main.js) と会場 (stage_runner.js) が使う。
 * 旧版向けの出力 (legacy_target.py) には入らない。
 */
import { world, BlockVolume } from "@minecraft/server";
import { splitBox } from "./stage_builder.js";

// 1 区画の一辺 (チャンク)
const AREA_CHUNKS_PER_SIDE = 10;
// 1 マスずつ調べるとき、このマスごとに yield する
export const SCAN_YIELD = 512;

/** このパックの常時読み込みの区画のうち、名前が prefix で始まるものを外す。 */
export function removeTickingAreasNamed(prefix) {
  const manager = world.tickingAreaManager;
  try {
    for (const area of manager.getAllTickingAreas()) {
      if (String(area.identifier).startsWith(prefix)) manager.removeTickingArea(area.identifier);
    }
  } catch (e) { /* 何も無い */ }
}

/**
 * box (x・z。y は y0〜y1) を 10x10 チャンクずつの区画 (名前は <name>_<番号>) にして登録する。このパックの枠に入る分だけ。
 * 戻り値: { added, needed }
 */
export function addTickingAreas(dimension, box, y0, y1, name) {
  const manager = world.tickingAreaManager;
  const chunk0X = Math.floor(box.x0 / 16);
  const chunk0Z = Math.floor(box.z0 / 16);
  const chunk1X = Math.floor(box.x1 / 16);
  const chunk1Z = Math.floor(box.z1 / 16);
  const step = AREA_CHUNKS_PER_SIDE;
  const areas = [];
  for (let cz = chunk0Z; cz <= chunk1Z; cz += step) {
    for (let cx = chunk0X; cx <= chunk1X; cx += step) {
      const fromX = Math.max(box.x0, cx * 16);
      const fromZ = Math.max(box.z0, cz * 16);
      const toX = Math.min(box.x1, (cx + step) * 16 - 1);
      const toZ = Math.min(box.z1, (cz + step) * 16 - 1);
      areas.push([fromX, fromZ, toX, toZ]);
    }
  }
  let added = 0;
  for (const [index, [fromX, fromZ, toX, toZ]] of areas.entries()) {
    const options = { dimension, from: { x: fromX, y: y0, z: fromZ }, to: { x: toX, y: y1, z: toZ } };
    try {
      if (!manager.hasCapacity(options)) continue;
      // 戻り値の Promise は区画のチャンクがすべて読み込まれたら終わる。読み込みの完了は再生の前に isChunkLoaded で待つ
      manager.createTickingArea(`${name}_${index}`, options).catch((e) => {
        console.warn(`[${name}] ticking area ${index} failed: ${e}`);
      });
      added++;
    } catch (e) {
      console.warn(`[${name}] ticking area ${index} failed: ${e}`);
    }
  }
  return { added, needed: areas.length };
}

/**
 * box (x・z と y0) のチャンクがすべて読み込まれているか (チャンクごとに 1 マスを見る)。VideoPlayer.screenLoaded と同じく
 * isChunkLoaded で調べる (getBlock は読めても、置くときに「loaded and ticking でない」で失敗することがある)。
 */
export function boxIsLoaded(dimension, box) {
  const probe = typeof dimension.isChunkLoaded === "function"
    ? (at) => dimension.isChunkLoaded(at) : (at) => Boolean(dimension.getBlock(at));
  const loc = { x: 0, y: box.y0, z: 0 };
  for (let cz = Math.floor(box.z0 / 16); cz <= Math.floor(box.z1 / 16); cz++) {
    for (let cx = Math.floor(box.x0 / 16); cx <= Math.floor(box.x1 / 16); cx++) {
      loc.x = Math.min(Math.max(cx * 16, box.x0), box.x1);
      loc.z = Math.min(Math.max(cz * 16, box.z0), box.z1);
      try {
        if (!probe(loc)) return false;
      } catch (e) {
        return false;
      }
    }
  }
  return true;
}

/** ブロックが空気か。 */
export function isAirBlock(block) {
  return typeof block.isAir === "boolean" ? block.isAir : block.typeId === "minecraft:air";
}

/**
 * box の中を調べる (ジェネレータ。SCAN_YIELD マスごとに yield)。空気でないブロックがあれば置けない。ただし、
 * isOwn(typeId, 位置) が true のブロック (そのスクリーンが前に置いた画面など) は置いてよい。
 * 置けなければ { reason, detail }、置ければ null。
 */
export function* scanArea(dimension, box, isOwn = () => false) {
  const loc = { x: 0, y: 0, z: 0 };
  let blocked = 0;
  let first = null;
  let n = 0;
  for (let y = box.y0; y <= box.y1; y++) {
    for (let x = box.x0; x <= box.x1; x++) {
      for (let z = box.z0; z <= box.z1; z++) {
        loc.x = x;
        loc.y = y;
        loc.z = z;
        let block;
        try {
          block = dimension.getBlock(loc);
        } catch (e) {
          // 世界の外 (高さの範囲の外)
          return { reason: "too_tall", detail: [box.y1 - box.y0 + 1] };
        }
        if (!block) return { reason: "not_loaded", detail: [x, y, z] };
        if (!isAirBlock(block) && !isOwn(block.typeId, loc)) {
          blocked++;
          if (!first) first = { x, y, z };
        }
        if (++n % SCAN_YIELD === 0) yield;
      }
    }
  }
  return blocked > 0 ? { reason: "blocked", detail: [first.x, first.y, first.z, blocked] } : null;
}

/**
 * 会場の範囲 (何十万〜何百万マス) が空いているかを調べる (ジェネレータ)。まず fillBlocks 1 回分の箱ごとに、空気でない
 * ブロックがあるかをゲームに聞き (containsBlock)、ある箱だけを 1 マスずつ調べる。戻り値は scanArea と同じ。
 */
export function* scanVenueArea(dimension, bounds) {
  const notAir = { excludeTypes: ["minecraft:air"] };
  let blocked = null;
  for (const piece of splitBox(bounds)) {
    let empty = false;
    try {
      empty = !dimension.containsBlock(new BlockVolume({ x: piece.x0, y: piece.y0, z: piece.z0 }, { x: piece.x1, y: piece.y1, z: piece.z1 }), notAir);
    } catch (e) { /* 読み込まれていないなど。1 マスずつ調べて理由を知らせる */ }
    if (!empty) {
      const problem = yield* scanArea(dimension, piece);
      if (problem && problem.reason !== "blocked") return problem;
      if (problem && blocked) blocked.detail[3] += problem.detail[3];
      else if (problem) blocked = problem;
    }
    yield;
  }
  return blocked;
}
