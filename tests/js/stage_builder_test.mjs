// stage_builder.js の単体テスト。tests/test_screen_modules.py から実行する。
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { FILL_LIMIT, STAGE_KINDS, splitBox, stagePlan, stagePosition } from "../../stage_builder.js";
import { boxContains, boxesIntersect } from "../../screen_system.js";

const DIRS = [{ x: 0, z: -1 }, { x: 1, z: 0 }, { x: 0, z: 1 }, { x: -1, z: 0 }];

/** main.js の blockLayoutFor と同じ置き方の画面 (平面。volume なら奥へ depth 段)。 */
function screenFor(facing, position, width, height, depth = 1) {
  const dir = DIRS[facing];
  const left = -Math.floor(width / 2);
  const right = left + width - 1;
  const back = { x: dir.x * (depth - 1), z: dir.z * (depth - 1) };
  const across = dir.x === 0 ? { x: 1, z: 0 } : { x: 0, z: 1 };
  const a = { x: position.x + across.x * left, z: position.z + across.z * left };
  const b = { x: position.x + across.x * right + back.x, z: position.z + across.z * right + back.z };
  return {
    x0: Math.min(a.x, b.x), x1: Math.max(a.x, b.x), z0: Math.min(a.z, b.z), z1: Math.max(a.z, b.z),
    y0: position.y + 1, y1: position.y + height,
  };
}

function build(kind, facing, width, height, depth = 1) {
  const feet = { x: 100, y: 64, z: -40 };
  const position = stagePosition(kind, width, feet, facing);
  const box = screenFor(facing, position, width, height, depth);
  return { feet, position, box, plan: stagePlan(kind, { facing, position, box }) };
}

const CASES = STAGE_KINDS.flatMap((kind) => [0, 1, 2, 3].flatMap((facing) => [[16, 9], [64, 36], [128, 128], [33, 60], [128, 16]]
  .map(([w, h]) => [kind, facing, w, h])));

test("there is a cinema and a live stage", () => assert.deepEqual([...STAGE_KINDS], ["cinema", "live"]));

test("nothing stands in the screen, on its block or in front of it", () => {
  for (const [kind, facing, w, h] of CASES) {
    const { position, box, plan } = build(kind, facing, w, h);
    const dir = DIRS[facing];
    // 画面の前 (見る人の側) へ 6 ブロックの間も空いている
    const front = { ...box, x0: box.x0 - Math.max(0, dir.x * 6), x1: box.x1 - Math.min(0, dir.x * 6),
      z0: box.z0 - Math.max(0, dir.z * 6), z1: box.z1 - Math.min(0, dir.z * 6) };
    for (const part of plan.parts) {
      const name = `${kind} ${facing} ${w}x${h} ${part.block}`;
      assert.equal(boxContains(part, position), false, name);
      assert.equal(boxesIntersect(part, box), false, name);
      if (!part.block.startsWith("minecraft:light_block")) assert.equal(boxesIntersect(part, front), false, name);
    }
  }
});

test("everything is inside the bounds, in front of the player and above the ground", () => {
  for (const [kind, facing, w, h] of CASES) {
    const { feet, box, plan } = build(kind, facing, w, h);
    const { bounds } = plan;
    for (const part of plan.parts) {
      assert.ok(part.x0 >= bounds.x0 && part.x1 <= bounds.x1 && part.y0 >= bounds.y0 && part.y1 <= bounds.y1
        && part.z0 >= bounds.z0 && part.z1 <= bounds.z1, `${kind} ${part.block}`);
      assert.ok(part.x0 <= part.x1 && part.y0 <= part.y1 && part.z0 <= part.z1);
    }
    assert.ok(boxesIntersect(bounds, box));
    assert.equal(bounds.y0, feet.y);
    assert.equal(boxContains(bounds, feet), false);
  }
});

/** 部品を順に置いた世界 (後のものが上書きする)。範囲の外は空気。 */
function world(plan) {
  const { bounds } = plan;
  const size = { x: bounds.x1 - bounds.x0 + 1, y: bounds.y1 - bounds.y0 + 1, z: bounds.z1 - bounds.z0 + 1 };
  const names = ["minecraft:air"];
  const grid = new Uint8Array(size.x * size.y * size.z);
  for (const p of plan.parts) {
    if (!names.includes(p.block)) names.push(p.block);
    const id = names.indexOf(p.block);
    for (let y = p.y0 - bounds.y0; y <= p.y1 - bounds.y0; y++) {
      for (let z = p.z0 - bounds.z0; z <= p.z1 - bounds.z0; z++) {
        const row = (y * size.z + z) * size.x - bounds.x0;
        grid.fill(id, row + p.x0, row + p.x1 + 1);
      }
    }
  }
  return (x, y, z) => (boxContains(bounds, { x, y, z })
    ? names[grid[((y - bounds.y0) * size.z + z - bounds.z0) * size.x + x - bounds.x0]] : "minecraft:air");
}

/** 会場の中の座標で見る: at(left, y, out)。left = 画面の横の位置 (x か z)、y = 画面の足元からの高さ、out = 見る人の側へ。 */
function venue(kind, facing, width, height, depth = 1) {
  const built = build(kind, facing, width, height, depth);
  const dir = DIRS[facing];
  const { position, box, plan } = built;
  const at = world(plan);
  const from = dir.x === 0 ? box.x0 : box.z0;
  const to = dir.x === 0 ? box.x1 : box.z1;
  const edges = [plan.bounds.x0, plan.bounds.x1, plan.bounds.z0, plan.bounds.z1];
  const outs = dir.x === 0 ? edges.slice(2).map((z) => (position.z - z) * dir.z) : edges.slice(0, 2).map((x) => (position.x - x) * dir.x);
  return {
    ...built, at, from, to, lowest: plan.bounds.y0 - position.y, highest: plan.bounds.y1 - position.y,
    left: dir.x === 0 ? plan.bounds.x0 : plan.bounds.z0, right: dir.x === 0 ? plan.bounds.x1 : plan.bounds.z1,
    nearest: Math.min(...outs), farthest: Math.max(...outs),
    see: (across, y, out) => (dir.x === 0 ? at(across, position.y + y, position.z - dir.z * out)
      : at(position.x - dir.x * out, position.y + y, across)),
  };
}

const open = (b) => b === "minecraft:air" || b.startsWith("minecraft:light_block") || b.endsWith("_carpet");

test("the viewer stands on a floor, with air at the body, and looks at the middle of the screen", () => {
  for (const [kind, facing, w, h] of CASES) {
    const { box, plan } = build(kind, facing, w, h);
    const at = world(plan);
    const { x, y, z } = plan.viewer;
    assert.ok(!open(at(x, y - 1, z)), `${kind} ${facing} ${w}: floor ${at(x, y - 1, z)}`);
    assert.ok(open(at(x, y, z)) && open(at(x, y + 1, z)), `${kind} ${facing} ${w}: ${at(x, y, z)} ${at(x, y + 1, z)}`);
    assert.deepEqual(plan.lookAt, { x: (box.x0 + box.x1 + 1) / 2, y: (box.y0 + box.y1 + 1) / 2, z: (box.z0 + box.z1 + 1) / 2 });
    const away = facing % 2 === 0 ? Math.abs(z - box.z0) : Math.abs(x - box.x0);
    assert.ok(away >= w * 0.35, "far enough to see the whole width");
  }
});

test("the whole screen is lit, also under the roof and at night", () => {
  // 画面のどのマスも、前の空いた所を通って届く明かり (1 ブロックで 1 弱くなる) が 12 以上。実機では、屋根の下の画面が真っ黒だった
  for (const [kind, facing, w, h] of CASES) {
    const { box, plan } = build(kind, facing, w, h);
    const lights = plan.parts.filter((p) => p.block.startsWith("minecraft:light_block_"))
      .map((p) => ({ ...p, level: Number(p.block.split("_").at(-1)) }));
    const gap = (v, a, b) => Math.max(a - v, 0, v - b);
    for (const x of new Set([box.x0, (box.x0 + box.x1) >> 1, box.x1])) {
      for (const z of new Set([box.z0, (box.z0 + box.z1) >> 1, box.z1])) {
        for (const y of [box.y0, (box.y0 + box.y1) >> 1, box.y1]) {
          const level = Math.max(...lights.map((p) => p.level - gap(x, p.x0, p.x1) - gap(y, p.y0, p.y1) - gap(z, p.z0, p.z1)));
          assert.ok(level >= 12, `${kind} ${facing} ${w}x${h} (${x}, ${y}, ${z}): ${level}`);
        }
      }
    }
  }
});

test("the seats look at the screen, with their backs away from it", () => {
  // weirdo_direction: 0 東・1 西・2 南・3 北 = 背の高い側。背もたれは画面と反対
  const back = [2, 1, 3, 0];
  for (const facing of [0, 1, 2, 3]) {
    const { plan } = build("cinema", facing, 64, 36);
    const seats = plan.parts.filter((p) => p.block === "minecraft:mangrove_stairs");
    assert.ok(seats.length >= 6);
    for (const seat of seats) assert.equal(seat.states.weirdo_direction, back[facing]);
  }
});

test("one can walk from the street to the seat", () => {
  for (const [kind, facing, w, h] of CASES.filter(([, facing]) => facing < 2)) {
    const { at, box, plan, position, farthest } = venue(kind, facing, w, h);
    const { bounds } = plan;
    const dir = DIRS[facing];
    const stand = (x, y, z) => open(at(x, y, z)) && open(at(x, y + 1, z)) && !open(at(x, y - 1, z));
    // 会場の手前のはしの真ん中。まわりの地面 (bounds.y0) から 1 段上がった所
    const start = [position.x - dir.x * farthest, bounds.y0 + 1, position.z - dir.z * farthest];
    assert.ok(stand(...start), `${kind} ${w}x${h}: the front edge is open`);
    const seen = new Set([String(start)]);
    const queue = [start];
    while (queue.length) {
      const [x, y, z] = queue.pop();
      for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        for (const dy of [0, 1, -1]) {
          const next = [x + dx, y + dy, z + dz];
          if (seen.has(String(next)) || !boxContains(bounds, { x: next[0], y: next[1], z: next[2] })) continue;
          if (boxContains(box, { x: next[0], y: next[1], z: next[2] }) || !stand(...next)) continue;
          // 上がるときは、今いる所の頭の上も空いている
          if (dy === 1 && !open(at(x, y + 2, z))) continue;
          seen.add(String(next));
          queue.push(next);
        }
      }
    }
    const v = plan.viewer;
    assert.ok(seen.has(String([v.x, v.y, v.z])), `${kind} ${facing} ${w}x${h}: the seat can be reached`);
  }
});

test("both sides of a venue match", () => {
  // 竜の飾り (raw_gold_block と目) だけは左右で違う
  const odd = new Set(["minecraft:raw_gold_block", "minecraft:redstone_block"]);
  for (const [kind, w, h] of [["cinema", 64, 36], ["cinema", 33, 60], ["live", 64, 36], ["live", 33, 60]]) {
    const v = venue(kind, 1, w, h);
    for (let y = v.lowest; y <= v.highest; y++) {
      for (let out = v.nearest; out <= v.farthest; out++) {
        for (let a = v.left; a <= (v.from + v.to) / 2; a++) {
          const [one, two] = [v.see(a, y, out), v.see(v.from + v.to - a, y, out)];
          if (one !== two && !odd.has(one) && !odd.has(two)) assert.fail(`${kind} ${w}x${h} (${a}, ${y}, ${out}): ${one} / ${two}`);
        }
      }
    }
  }
});

test("the cinema has a green roof on two red columns, higher than the house behind it", () => {
  for (const [w, h] of [[16, 9], [64, 36], [33, 60], [128, 72]]) {
    const v = venue("cinema", 0, w, h);
    const copper = v.plan.parts.filter((p) => p.block === "minecraft:waxed_oxidized_cut_copper");
    const outOf = (p) => v.position.z * -1 + (p.z0 + p.z1) / 2;
    const middle = (v.nearest + v.farthest) / 2;
    const front = Math.max(...copper.filter((p) => outOf(p) > middle).map((p) => p.y1));
    const house = Math.max(...copper.filter((p) => outOf(p) < middle).map((p) => p.y1));
    // 横に広くて低い動画でも、正面の屋根が家に隠れない
    assert.ok(front > house, `${w}x${h}: ${front} > ${house}`);
    const columns = v.plan.parts.filter((p) => p.block === "minecraft:red_concrete" && outOf(p) > middle && p.y1 - p.y0 > 6);
    assert.ok(columns.length >= 2);
  }
});

test("the seats of the cinema are under a ceiling with lights, and the doors lead inside", () => {
  const v = venue("cinema", 0, 64, 36);
  const middle = (v.from + v.to) >> 1;
  const out = v.plan.viewer.z - v.position.z;
  let roof = 0;
  for (let y = 38; y < v.highest; y++) if (!open(v.see(v.from, y, out))) roof ||= y;
  assert.ok(roof > 38, "a ceiling above the screen");
  assert.ok(v.plan.parts.some((p) => p.block === "minecraft:ochre_froglight" && Math.abs(p.x0 - middle) < 8 && p.y0 > v.position.y + 30));
});

test("the live stage stands under white arches that clear the screen", () => {
  for (const [w, h] of [[16, 9], [64, 36], [33, 60], [128, 72], [128, 16]]) {
    const v = venue("live", 0, w, h);
    const out = 1;
    // 画面の上と横の外側に、白いアーチがある (画面のすぐ前の面で見る)
    const quartz = (across, y) => [0, 1, 2, 3, 4, 5].some((o) => v.see(across, y, out - 1 + o) === "minecraft:smooth_quartz");
    let above = 0;
    for (let y = h + 2; y <= v.highest; y++) if (quartz((v.from + v.to) >> 1, y)) above++;
    let beside = 0;
    for (let a = v.left; a < v.from - 1; a++) if (quartz(a, 3)) beside++;
    assert.ok(above >= 2 && beside >= 2, `${w}x${h}: ${above} above, ${beside} beside`);
    const blocks = new Set(v.plan.parts.map((p) => p.block));
    assert.ok(blocks.has("minecraft:shroomlight") && blocks.has("minecraft:pearlescent_froglight"), "colored light between the arches");
  }
});

test("the rows of the live stage rise towards the back and bend around the stage", () => {
  const v = venue("live", 0, 64, 36);
  const middle = (v.from + v.to) >> 1;
  const floor = (across, out) => {
    for (let y = 12; y >= v.lowest; y--) if (!open(v.see(across, y, out))) return y;
    return v.lowest - 1;
  };
  const heights = [];
  for (let out = 24; out <= 52; out++) heights.push(floor(middle, out));
  for (let i = 1; i < heights.length; i++) assert.ok(heights[i] >= heights[i - 1], heights.join(" "));
  assert.ok(heights.at(-1) - heights[0] >= 6);
  // 同じ距離でも、はしの席のほうが高い (列が舞台を囲んで曲がっている)
  assert.ok(floor(v.from, 32) > floor(middle + 4, 32));
});

test("every block exists in the game, and leaves do not decay", () => {
  // モックはどんな名前でも置ける。実機では minecraft:note_block (Java 版の名前) で止まり、会場が建たなかった
  const known = new Set(readFileSync(new URL("../data/bedrock_blocks.txt", import.meta.url), "utf8").split(/\r?\n/));
  for (const [kind, facing, w, h] of CASES.filter(([, facing]) => facing === 0)) {
    for (const part of build(kind, facing, w, h).plan.parts) {
      assert.ok(known.has(part.block), part.block);
      if (part.block.endsWith("_leaves")) assert.equal(part.states?.persistent_bit, true);
      if (part.block.endsWith("_stairs")) assert.ok([0, 1, 2, 3].includes(part.states.weirdo_direction), part.block);
    }
  }
});

test("a venue is made of a few thousand boxes at most", () => {
  for (const [kind, facing, w, h] of CASES.filter(([, facing]) => facing === 0)) {
    const { parts } = build(kind, facing, w, h).plan;
    assert.ok(parts.length <= 6000, `${kind} ${w}x${h}: ${parts.length}`);
  }
});

test("the decoration of the cinema can be seen", () => {
  // 実機 (2026-12-23) では、竜の壁・天井の飾り・客席の後ろの壁が真っ黒だった。屋根の下には空の光も届かない
  for (const [w, h] of [[64, 36], [128, 128], [33, 60]]) {
    const v = venue("cinema", 0, w, h);
    const lights = v.plan.parts.map((p) => {
      const found = p.block.match(/light_block_(\d+)/);
      const level = found ? Number(found[1]) : /froglight|sea_lantern/.test(p.block) ? 15 : 0;
      return { p, level };
    }).filter(({ level }) => level);
    const gap = (a, from, to) => Math.max(from - a, 0, a - to);
    const bright = (p) => {
      // 部品の真ん中に届く明るさ (間に壁が無いものとして)
      const [x, y, z] = [(p.x0 + p.x1) >> 1, (p.y0 + p.y1) >> 1, (p.z0 + p.z1) >> 1];
      return Math.max(...lights.map(({ p: l, level }) => level - gap(x, l.x0, l.x1) - gap(y, l.y0, l.y1) - gap(z, l.z0, l.z1)));
    };
    // 上がすべて空いている飾り (屋根の上・外の壁) は、空の光が照らす
    const covered = (p) => {
      const [x, z] = [(p.x0 + p.x1) >> 1, (p.z0 + p.z1) >> 1];
      for (let y = p.y1 + 1; y <= v.plan.bounds.y1; y++) if (!open(v.at(x, y, z + 1))) return true;
      return false;
    };
    const ridge = Math.max(...v.plan.parts.filter((p) => p.block === "minecraft:waxed_oxidized_cut_copper").map((p) => p.y1));
    const inside = v.plan.parts.filter((p) => p.z0 >= v.position.z && p.y0 <= ridge
      && /raw_gold|gold_block|red_terracotta|dark_prismarine/.test(p.block) && covered(p));
    for (const p of inside) assert.ok(bright(p) >= 5, `${w}x${h} ${p.block} ${JSON.stringify(p)}: ${bright(p)}`);
  }
});

test("no floor in the cinema is dark", () => {
  // 立てる床のどこにも、9 ブロック以内に明かりがある (暗い所には敵が湧く)
  const v = venue("cinema", 0, 64, 36);
  const lights = v.plan.parts.filter((p) => /light_block|froglight|sea_lantern/.test(p.block));
  const gap = (a, from, to) => Math.max(from - a, 0, a - to);
  const { bounds } = v.plan;
  const face = v.position.z + v.farthest - 18;
  for (let x = bounds.x0; x <= bounds.x1; x += 3) {
    for (let z = v.position.z + 1; z <= face; z += 2) {
      for (let y = bounds.y0 + 1; y < bounds.y0 + 12; y++) {
        if (!open(v.at(x, y, z)) || !open(v.at(x, y + 1, z)) || open(v.at(x, y - 1, z))) continue;
        if (Math.abs(x - (bounds.x0 + bounds.x1) / 2) > 39) continue;
        const near = Math.min(...lights.map((p) => gap(x, p.x0, p.x1) + gap(y, p.y0, p.y1) + gap(z, p.z0, p.z1)));
        assert.ok(near <= 10, `(${x}, ${y}, ${z}): ${near}`);
      }
    }
  }
});

test("a deep figure keeps the wall behind it", () => {
  for (const kind of STAGE_KINDS) {
    const { box, plan } = build(kind, 1, 24, 48, 20);
    for (const part of plan.parts) assert.equal(boxesIntersect(part, box), false, `${kind} ${part.block}`);
  }
});

test("a box is cut into pieces the game can fill at once", () => {
  const box = { x0: 0, y0: 0, z0: 0, x1: 134, y1: 130, z1: 40 };
  const pieces = splitBox(box);
  const size = (b) => (b.x1 - b.x0 + 1) * (b.y1 - b.y0 + 1) * (b.z1 - b.z0 + 1);
  assert.ok(pieces.every((p) => size(p) <= FILL_LIMIT));
  assert.equal(pieces.reduce((sum, p) => sum + size(p), 0), size(box));
  for (let i = 0; i < pieces.length; i++) {
    for (let j = i + 1; j < pieces.length; j++) assert.equal(boxesIntersect(pieces[i], pieces[j]), false);
  }
  assert.deepEqual(splitBox({ x0: 1, y0: 1, z0: 1, x1: 2, y1: 2, z1: 2 }), [{ x0: 1, y0: 1, z0: 1, x1: 2, y1: 2, z1: 2 }]);
});

test("an unknown kind is refused", () => {
  assert.throws(() => stagePlan("castle", { facing: 0, position: { x: 0, y: 0, z: 0 }, box: screenFor(0, { x: 0, y: 0, z: 0 }, 8, 8) }));
});
