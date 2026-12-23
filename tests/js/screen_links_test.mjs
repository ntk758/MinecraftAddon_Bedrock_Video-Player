// screen_links.js の単体テスト。Minecraft の代わりに、ブロックの表と記録だけの偽物を渡す。tests/test_screen_modules.py から実行する。
import { test } from "node:test";
import assert from "node:assert/strict";
import { ScreenLinks } from "../../screen_links.js";
import { ScreenManager, makeBox } from "../../screen_system.js";

const OVERWORLD = "minecraft:overworld";
const AIR = "minecraft:air";

/** 位置 (既定はスクリーン 1 つ) を持つ、偽のワールドとスクリーンの管理。 */
async function setup({ profile = { particleScale: 1 }, media = "demo", color = { r: 200, g: 100, b: 50, light: 10 }, storage = {},
                       blocks = new Map(), unloaded = new Set() } = {}) {
  const log = { sent: [], particles: [], commands: [] };
  const state = { tick: 1000, color, at: 0, throwOnSend: false, playResult: true, timers: [] };
  const key = (p) => `${p.x},${p.y},${p.z}`;
  const dimension = {
    id: OVERWORLD,
    getBlock(p) {
      if (unloaded.has(key(p))) return undefined;
      const typeId = blocks.get(key(p)) ?? AIR;
      return { typeId, isAir: typeId === AIR };
    },
    setBlockType(p, id) {
      if (unloaded.has(key(p))) throw new Error("unloaded");
      if (id === AIR) blocks.delete(key(p));
      else blocks.set(key(p), id);
    },
    spawnParticle(id, at, vars) { log.particles.push({ id, at, vars }); },
  };
  const renderer = (session) => ({
    prepare: (mediaId, { scale }) => Promise.resolve({
      ok: true, width: 32, height: 18, box: makeBox({ x: session.position.x, y: 65, z: session.position.z }, { x: session.position.x + 31, y: 82, z: session.position.z }),
    }),
    play({ fromStart, position }) { state.at = fromStart ? 0 : position; if (!state.playResult) throw new Error("no"); },
    pause() {}, stop() { state.at = 0; }, seek(s) { state.at = s; }, setVolume() {},
    position: () => state.at, duration: () => 60, isRunning: () => true, wantsTick: () => true, tick() {},
    release: () => Promise.resolve({ ok: true }),
  });
  const manager = new ScreenManager({
    storage: { read: (k) => storage[k], write: (k, v) => { if (v === undefined) delete storage[k]; else storage[k] = v; } },
    createRenderer: renderer, keyPrefix: "ns:",
  });
  const links = new ScreenLinks({
    namespace: "ns",
    manager,
    dimensionOf: () => dimension,
    currentTick: () => state.tick,
    colorOf: () => state.color,
    profileOf: () => profile,
    later: (callback, ticks) => state.timers.push({ at: state.tick + ticks, callback }),
    send: (id, message) => { if (state.throwOnSend) throw new Error("send"); log.sent.push([id, JSON.parse(message)]); },
    runCommand: (session, command) => log.commands.push([session.screenId, command]),
    colorVariables: (c) => ({ color: c }),
    storage: { read: (k) => storage[k], write: (k, v) => { if (v === undefined) delete storage[k]; else storage[k] = v; } },
    random: () => 0.5,
  });
  manager.onChange = (event) => links.onChange(event);
  const created = manager.create({ dimensionId: OVERWORLD, position: { x: 0, y: 64, z: 0 }, facing: 0 });
  if (media && created.ok && !created.existing) await manager.setMedia("s1", media);
  const run = (ticks, perTick = 0.05) => {
    for (let i = 0; i < ticks; i++) {
      state.tick++;
      state.at += perTick;
      for (const timer of state.timers.filter((t) => t.at <= state.tick)) {
        state.timers.splice(state.timers.indexOf(timer), 1);
        timer.callback();
      }
      links.tick();
    }
  };
  const lights = () => [...blocks.values()].filter((id) => id.startsWith("minecraft:light_block_"));
  return { manager, links, blocks, unloaded, log, state, run, lights, storage, key, session: manager.get("s1") };
}

const HERE = { x: 0, y: 64, z: 0 };

test("a lever plays and pauses the screen once per change", async () => {
  const { links, session, log } = await setup();
  links.powered(OVERWORLD, HERE, 15, 0);
  assert.equal(session.playbackState, "playing");
  links.powered(OVERWORLD, HERE, 15, 15);
  links.powered(OVERWORLD, HERE, 12, 15);
  links.powered(OVERWORLD, HERE, 0, 12);
  assert.equal(session.playbackState, "paused");
  links.powered(OVERWORLD, HERE, 0, 0);
  links.powered(OVERWORLD, HERE, 3, 0);
  assert.equal(session.playbackState, "playing");
  assert.deepEqual(log.sent.map(([, e]) => e.type).filter((t) => t !== "stop"), ["play", "pause", "play"]);
});

test("the signal does nothing to a screen without a video, with redstone off, or where no screen is", async () => {
  const idle = await setup({ media: null });
  idle.links.powered(OVERWORLD, HERE, 15, 0);
  assert.equal(idle.session.playbackState, "idle");
  const off = await setup();
  off.manager.setEffect("s1", "redstone", "off");
  off.links.powered(OVERWORLD, HERE, 15, 0);
  assert.equal(off.session.playbackState, "stopped");
  off.links.powered(OVERWORLD, { x: 9, y: 9, z: 9 }, 15, 0);
});

test("the signals that arrive right after the world opens are only remembered", async () => {
  const first = await setup();
  const again = await setup({ storage: first.storage });
  again.links.worldLoaded();
  again.links.powered(OVERWORLD, HERE, 15, 0);
  assert.equal(again.session.playbackState, "stopped");
  // しばらくしてレバーを切り、もう一度入れると動く
  again.state.tick += 200;
  again.links.powered(OVERWORLD, HERE, 0, 15);
  again.links.powered(OVERWORLD, HERE, 15, 0);
  assert.equal(again.session.playbackState, "playing");
});

test("a play that is refused by the signal does not throw", async () => {
  const s = await setup();
  s.state.playResult = false;
  s.links.powered(OVERWORLD, HERE, 15, 0);
  assert.equal(s.session.playbackState, "stopped");
});

test("cues run at their time, once per lap, and tell other add-ons", async () => {
  const s = await setup();
  s.manager.addCue("s1", 0, "say start");
  s.manager.addCue("s1", 0.5, "say half");
  s.manager.addCue("s1", 59.9, "say end");
  s.manager.setLoop("s1", true);
  s.manager.play("s1");
  s.run(5);
  assert.deepEqual(s.log.commands, [["s1", "say start"]]);
  s.run(10);
  assert.deepEqual(s.log.commands.map((c) => c[1]), ["say start", "say half"]);
  // 最後まで行ったら、まだの出来事も動かしてから次の周へ
  s.manager.handleFinished("s1");
  s.run(1);
  assert.deepEqual(s.log.commands.map((c) => c[1]), ["say start", "say half", "say end", "say start"]);
  const cue = s.log.sent.map(([, e]) => e).filter((e) => e.type === "cue");
  assert.deepEqual(cue.map((e) => e.index), [0, 1, 2, 0]);
});

test("a seek back runs the cues again, but lining the sound up again does not", async () => {
  const s = await setup();
  s.session.cues = [[1, "one"], [3, "three"]];
  s.manager.play("s1");
  s.run(40);
  assert.deepEqual(s.log.commands.map(([, c]) => c), ["one"]);
  s.manager.seek("s1", 0, { keepCues: true });
  s.run(70);
  assert.deepEqual(s.log.commands.map(([, c]) => c), ["one", "three"]);
  s.manager.seek("s1", 0);
  s.run(70);
  assert.deepEqual(s.log.commands.map(([, c]) => c), ["one", "three", "one", "three"]);
});

test("a paused screen keeps its place and a seek skips the cues in between", async () => {
  const s = await setup();
  s.manager.addCue("s1", 0.2, "say a");
  s.manager.addCue("s1", 5, "say b");
  s.manager.addCue("s1", 10, "say c");
  s.manager.play("s1");
  s.run(6);
  s.manager.pause("s1");
  s.manager.play("s1");
  s.run(2);
  s.manager.seek("s1", 9.9);
  s.run(4);
  assert.deepEqual(s.log.commands.map((c) => c[1]), ["say a", "say c"]);
});

test("the light follows the picture, in air only, and is gone when the video pauses", async () => {
  const s = await setup();
  s.manager.setEffect("s1", "ambient", true);
  s.manager.play("s1");
  s.run(1);
  const spots = s.session.lights.map((p) => s.key(p));
  assert.ok(spots.length > 0);
  assert.equal(s.lights().length, spots.length);
  assert.ok(s.lights().every((id) => id === "minecraft:light_block_10"));
  // 1 段の違いでは置き直さない。大きく変われば置き直す
  s.state.color = { ...s.state.color, light: 11 };
  s.run(10);
  assert.ok(s.lights().every((id) => id === "minecraft:light_block_10"));
  s.state.color = { ...s.state.color, light: 3 };
  s.run(10);
  assert.ok(s.lights().every((id) => id === "minecraft:light_block_3"));
  s.manager.pause("s1");
  assert.equal(s.lights().length, 0);
  assert.deepEqual(s.session.lights, []);
  // 光の置き場にあるほかのブロックは触らない
  s.blocks.set(spots[0], "minecraft:stone");
  s.manager.play("s1");
  s.run(1);
  assert.equal(s.blocks.get(spots[0]), "minecraft:stone");
  assert.equal(s.session.lights.length, spots.length - 1);
});

test("the player's own light block is neither changed nor removed", async () => {
  const probe = await setup();
  probe.manager.setEffect("s1", "ambient", true);
  probe.manager.play("s1");
  probe.run(1);
  const spot = probe.key(probe.session.lights[0]);
  const s = await setup();
  s.blocks.set(spot, "minecraft:light_block_15");
  s.manager.setEffect("s1", "ambient", true);
  s.manager.play("s1");
  s.run(12);
  s.manager.stop("s1");
  assert.equal(s.blocks.get(spot), "minecraft:light_block_15");
  assert.equal(s.lights().length, 1);
});

test("lights left in the world by a closed world are cleared, also when they load later", async () => {
  const s = await setup();
  s.manager.setEffect("s1", "ambient", true);
  s.manager.play("s1");
  s.run(1);
  // ワールドを閉じて開き直す (保存とブロックだけが残る)。光の 1 つは、まだ読み込まれていない所にある
  const again = await setup({ storage: s.storage, blocks: s.blocks, unloaded: new Set([[...s.blocks.keys()][0]]) });
  again.links.worldLoaded();
  assert.equal(again.lights().length, 1);
  again.run(450);
  assert.equal(again.lights().length, 1);
  again.unloaded.clear();
  again.run(400);
  assert.equal(again.lights().length, 0);
  // 片付いたら、もう見回らない
  assert.equal(again.state.timers.length, 0);
});

test("removing the screen removes its lights, and the ones that are not loaded are kept for later", async () => {
  const s = await setup();
  s.manager.setEffect("s1", "ambient", true);
  s.manager.play("s1");
  s.run(1);
  s.unloaded.add(s.key(s.session.lights[0]));
  await s.manager.remove("s1");
  assert.equal(s.lights().length, 1);
  s.unloaded.clear();
  s.run(400);
  assert.equal(s.lights().length, 0);
  assert.equal(s.log.sent.at(-1)[1].type, "removed");
});

test("switching the light off while it plays clears it", async () => {
  const s = await setup();
  s.manager.setEffect("s1", "ambient", true);
  s.manager.play("s1");
  s.run(1);
  s.manager.setEffect("s1", "ambient", false);
  assert.equal(s.lights().length, 0);
});

test("the glow has the colour of the picture and the particles are the chosen kind", async () => {
  const s = await setup();
  s.manager.setEffect("s1", "ambient", true);
  s.manager.setEffect("s1", "particles", "smoke");
  s.manager.play("s1");
  s.run(1);
  const glow = s.log.particles.filter((p) => p.id === "ns:ambient_glow");
  assert.ok(glow.length > 0);
  assert.deepEqual(glow[0].vars, { color: { red: 200 / 255, green: 100 / 255, blue: 50 / 255 } });
  assert.ok(s.log.particles.some((p) => p.id === "ns:fx_smoke"));
  const before = s.log.particles.length;
  s.run(9);
  assert.equal(s.log.particles.length, before, "0.5 秒に 1 回");
  s.run(1);
  assert.ok(s.log.particles.length > before);
});

test("nothing is drawn when no effect is on, or while the video is paused", async () => {
  const s = await setup();
  s.manager.play("s1");
  s.run(30);
  assert.equal(s.log.particles.length, 0);
  assert.equal(s.blocks.size, 0);
  s.manager.setEffect("s1", "particles", "bubble");
  s.manager.pause("s1");
  s.run(30);
  assert.equal(s.log.particles.length, 0);
});

test("other add-ons hear every change once, and a failing send does not stop the video", async () => {
  const s = await setup();
  s.log.sent.length = 0;
  s.manager.play("s1");
  s.manager.setVolume("s1", 0.5);
  s.manager.save(s.session);
  s.manager.pause("s1");
  s.manager.handleFinished("s1");
  s.links.subtitle(s.session, "こんにちは");
  assert.deepEqual(s.log.sent.map(([id, e]) => [id, e.type, e.screen, e.video]), [
    ["ns:event", "play", 1, "demo"], ["ns:event", "pause", 1, "demo"], ["ns:event", "ended", 1, "demo"], ["ns:event", "subtitle", 1, "demo"]]);
  assert.equal(s.log.sent.at(-1)[1].text, "こんにちは");
  s.state.throwOnSend = true;
  assert.equal(s.manager.play("s1").ok, true);
});

test("a playlist tells which item it moved to", async () => {
  const s = await setup();
  s.manager.addToPlaylist("s1", "a");
  s.manager.addToPlaylist("s1", "b");
  s.log.sent.length = 0;
  await s.manager.playFromPlaylist("s1", 0);
  await s.manager.stepPlaylist("s1", 1);
  const items = s.log.sent.map(([, e]) => e).filter((e) => e.type === "item");
  assert.deepEqual(items.map((e) => [e.index, e.video]), [[1, "a"], [2, "b"]]);
});

test("a lever that was already on is not a new signal, also after the world is opened again", async () => {
  const s = await setup();
  s.links.powered(OVERWORLD, HERE, 15, 0);
  s.manager.pause("s1");
  // チャンクの読み直しなどで、同じ信号が「0 から 15」としてまた届く
  s.links.powered(OVERWORLD, HERE, 15, 0);
  assert.equal(s.session.playbackState, "paused");
  const again = await setup({ storage: s.storage });
  again.links.worldLoaded();
  again.state.tick += 5000;
  again.links.powered(OVERWORLD, HERE, 15, 0);
  assert.equal(again.session.playbackState, "paused");
  again.links.powered(OVERWORLD, HERE, 0, 15);
  again.links.powered(OVERWORLD, HERE, 15, 0);
  assert.equal(again.session.playbackState, "playing");
});

test("a video that goes on after the world is opened again does not run the cues it already passed", async () => {
  const s = await setup();
  s.manager.addCue("s1", 1, "say early");
  s.manager.addCue("s1", 21, "say late");
  s.manager.play("s1");
  s.manager.seek("s1", 20);
  s.manager.pause("s1");
  const again = await setup({ storage: s.storage });
  again.links.worldLoaded();
  again.manager.play("s1");
  assert.equal(again.state.at, 20);
  again.run(30);
  assert.deepEqual(again.log.commands.map((c) => c[1]), ["say late"]);
});

test("the light moves with the picture when another video changes its place", async () => {
  const s = await setup();
  s.manager.setEffect("s1", "ambient", true);
  s.manager.play("s1");
  s.run(1);
  s.session.box = makeBox({ x: 0, y: 65, z: 0 }, { x: 3, y: 66, z: 0 });
  s.run(10);
  assert.equal(s.lights().length, 1);
  assert.equal(s.session.lights.length, 1);
});
