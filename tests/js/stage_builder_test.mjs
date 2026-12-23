// stage_builder.js の単体テスト。tests/test_screen_modules.py から実行する。
import { test } from "node:test";
import assert from "node:assert/strict";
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

const CASES = STAGE_KINDS.flatMap((kind) => [0, 1, 2, 3].flatMap((facing) => [[16, 9], [64, 36], [128, 128], [33, 60]]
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

/** 部品を順に置いた世界 (後のものが上書きする)。 */
function world(plan) {
  return (x, y, z) => {
    let found = "minecraft:air";
    for (const p of plan.parts) if (boxContains(p, { x, y, z })) found = p.block;
    return found;
  };
}

test("the viewer stands on a floor, with air at the body, and looks at the middle of the screen", () => {
  for (const [kind, facing, w, h] of CASES) {
    const { box, plan } = build(kind, facing, w, h);
    const at = world(plan);
    const { x, y, z } = plan.viewer;
    const open = (b) => b === "minecraft:air" || b.startsWith("minecraft:light_block") || b.endsWith("_carpet");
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
    const seats = plan.parts.filter((p) => p.block.endsWith("_stairs"));
    assert.ok(seats.length >= 6);
    for (const seat of seats) assert.equal(seat.states.weirdo_direction, back[facing]);
  }
});

test("one can walk from the door to the seat in the cinema", () => {
  for (const facing of [0, 1]) {
    const { box, plan } = build("cinema", facing, 32, 18);
    const at = world(plan);
    const { bounds } = plan;
    const passable = (x, y, z) => {
      const b = at(x, y, z);
      return b === "minecraft:air" || b.startsWith("minecraft:light_block") || b.endsWith("_carpet");
    };
    const stand = (x, y, z) => passable(x, y, z) && passable(x, y + 1, z) && !passable(x, y - 1, z);
    // 外 (壁の穴のすぐ外) から始める: 外の壁の面で、足元の段が通れる所
    const starts = [];
    for (let x = bounds.x0; x <= bounds.x1; x++) {
      for (let z = bounds.z0; z <= bounds.z1; z++) {
        const edge = x === bounds.x0 || x === bounds.x1 || z === bounds.z0 || z === bounds.z1;
        if (edge && passable(x, bounds.y0 + 1, z)) starts.push([x, bounds.y0 + 1, z]);
      }
    }
    assert.ok(starts.length > 0, "there is a door");
    const seen = new Set(starts.map(String));
    const queue = [...starts];
    while (queue.length) {
      const [x, y, z] = queue.shift();
      for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        for (const dy of [0, 1, -1]) {
          const next = [x + dx, y + dy, z + dz];
          if (seen.has(String(next)) || !boxContains(bounds, { x: next[0], y: next[1], z: next[2] })) continue;
          if (boxContains(box, { x: next[0], y: next[1], z: next[2] }) || !stand(...next)) continue;
          seen.add(String(next));
          queue.push(next);
        }
      }
    }
    const v = plan.viewer;
    assert.ok(seen.has(String([v.x, v.y, v.z])), "the seat can be reached");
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
