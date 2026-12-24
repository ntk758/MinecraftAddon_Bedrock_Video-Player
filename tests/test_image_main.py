"""画像モードの再生制御 (image_mode/image_main.js) を、小さな Minecraft のモックで動かす。

モックが持つのは image_main.js が使う API だけ (world の時計・dynamic property・エンティティ・プロパティ・音・コマンド)。
ワールドの開き直しは、dynamic property・時計・エンティティを残したまま、スクリプトを新しく読み込み直して確かめる。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")

VIDEOS = [{"id": "demo", "title": "demo", "fps": 30, "frame_count": 300, "audio_chunks": 3, "audio_chunk_seconds": 4,
           "screen_blocks": [16, 9], "methods": ["a", "c"], "width": 256, "height": 144},
          {"id": "second", "title": "second", "fps": 30, "frame_count": 300, "audio_chunks": 3, "audio_chunk_seconds": 4,
           "screen_blocks": [16, 9], "methods": ["a"], "width": 256, "height": 144}]

MOCK = r"""
export const log = { messages: [], sounds: [], commands: [], spawned: [], volumes: [], placed: [], spawnRotations: [], writes: [], cameras: [], playerMessages: [],
                     soundPlaces: [], particles: [], scriptEvents: [], teleports: [], defaultSpawn: null };
const tickingAreas = new Map();
const dynamic = globalThis.__dynamic ?? (globalThis.__dynamic = new Map());
const entities = globalThis.__entities ?? (globalThis.__entities = new Map());
globalThis.__time ??= 1000;
// 実時間 (Date.now()、ms)。tick ごとに globalThis.__tickMs (既定 50 = TPS 20) だけ進む
globalThis.__now ??= 1000000;
let nextId = globalThis.__nextId ?? 1;
const intervals = [];
const timeouts = [];
// 購読は複数 (image_main.js とスクリーンブロックの image_screens.js の両方が聞く)
let worldLoad = [];
let entityLoad = [];
let playerSpawn = [];
// ブロック ("x,y,z" → { typeId, facing })。スクリーンブロックのテストが置く
const blocks = globalThis.__blocks ?? (globalThis.__blocks = new Map());
const FACING_NAMES = ["north", "east", "south", "west"];
// その他の afterEvents (playerPlaceBlock など) と、登録されたブロックの独自コンポーネント
const after = globalThis.__after ?? (globalThis.__after = {});
const subscriber = (name) => ({ subscribe: (h) => { (after[name] ??= []).push(h); } });
class Entity {
  constructor(typeId, location) { this.typeId = typeId; this.location = location; this.id = String(nextId++); globalThis.__nextId = nextId;
    this.properties = {}; this.pending = {}; this.isValid = true; this.rotation = null; this.dimension = dimension;
    this.loaded = true; this.tags = new Set(); }
  addTag(tag) { this.tags.add(tag); return true; }
  hasTag(tag) { return this.tags.has(tag); }
  getTags() { return [...this.tags]; }
  setProperty(name, value) {
    if (name.endsWith(":scale")) {
      // 小数のプロパティ (convert_image_mode.entity_json)。前の版で作ったパックには無い
      if (globalThis.__noScale) throw new Error("unknown property");
      if (!Number.isFinite(value) || value < 0.001 || value > 16) throw new Error("ArgumentOutOfBoundsError");
      this.pending[name] = value;
      return;
    }
    if (!Number.isInteger(value)) throw new Error("not int");
    const [lo, hi] = name.endsWith(":state") ? [0, 2] : name.endsWith(":seq") ? [0, 1023] : [0, globalThis.__maxFrame ?? 299];
    if (value < lo || value > hi) throw new Error("ArgumentOutOfBoundsError");
    this.pending[name] = value;
  }
  getProperty(name) { return this.properties[name]; }
  setRotation(r) { this.rotation = r; log.placed.push({ location: this.location, yaw: r.y }); }
  remove() { this.isValid = false; entities.delete(this.id); }
}
const dimension = {
  id: "minecraft:overworld",
  // options.initialRotation は生まれた時の向き (体も同じ向きで生まれる)。log.spawnRotations に残す
  spawnEntity(typeId, location, options) { const e = new Entity(typeId, location); entities.set(e.id, e); log.spawned.push(typeId);
    log.spawnRotations.push(options?.initialRotation ?? null); return e; },
  runCommand(command) { log.commands.push(command); return { successCount: 1 }; },
  // このパックのエンティティはどれも family bvp_screen (コマンドの画面もスクリーンブロックの画面も同じ型)
  getEntities({ families, tags } = {}) { return [...entities.values()].filter((e) => e.loaded
    && (!families || families.includes("bvp_screen")) && (!tags || tags.every((t) => e.tags.has(t)))); },
  getBlock(location) {
    const b = blocks.get(`${location.x},${location.y},${location.z}`);
    return { typeId: b?.typeId ?? "minecraft:air", isAir: !b, location, dimension,
             permutation: { getState: (name) => (name === "minecraft:cardinal_direction" ? FACING_NAMES[b?.facing ?? 0] : undefined) } };
  },
  setBlockType(location, typeId) {
    const key = `${location.x},${location.y},${location.z}`;
    if (typeId === "minecraft:air") blocks.delete(key);
    else blocks.set(key, { typeId });
  },
  // 会場 (stage_runner.js): 世界の高さ・読み込み・箱ごとの置き方
  heightRange: { min: -64, max: 320 },
  isChunkLoaded: () => !globalThis.__chunksUnloaded,
  getTopmostBlock: ({ x, z }) => ({ location: { x, y: 63, z } }),
  containsBlock({ from, to }, { excludeTypes = [] } = {}) {
    for (let x = from.x; x <= to.x; x++) {
      for (let y = from.y; y <= to.y; y++) {
        for (let z = from.z; z <= to.z; z++) {
          const typeId = blocks.get(`${x},${y},${z}`)?.typeId ?? "minecraft:air";
          if (!excludeTypes.includes(typeId)) return true;
        }
      }
    }
    return false;
  },
  getBlocks({ from, to }, { excludeTypes = [], includeTypes = null }) {
    const found = [];
    for (let x = from.x; x <= to.x; x++) {
      for (let y = from.y; y <= to.y; y++) {
        for (let z = from.z; z <= to.z; z++) {
          const typeId = blocks.get(`${x},${y},${z}`)?.typeId ?? "minecraft:air";
          if (!excludeTypes.includes(typeId) && (!includeTypes || includeTypes.includes(typeId))) found.push({ x, y, z });
        }
      }
    }
    return { getBlockLocationIterator: () => found[Symbol.iterator]() };
  },
  fillBlocks(volume, permutation) {
    for (let x = volume.from.x; x <= volume.to.x; x++) {
      for (let y = volume.from.y; y <= volume.to.y; y++) {
        for (let z = volume.from.z; z <= volume.to.z; z++) this.setBlockPermutation({ x, y, z }, permutation);
      }
    }
  },
  setBlockPermutation({ x, y, z }, permutation) {
    const key = `${x},${y},${z}`;
    if (permutation.typeId === "minecraft:air") blocks.delete(key);
    else blocks.set(key, { typeId: permutation.typeId, facing: FACING_NAMES.indexOf(permutation.states?.["minecraft:cardinal_direction"]) });
  },
  spawnParticle(id, location, variables) { log.particles.push({ id, location, color: variables?.colors?.["variable.color"] ?? null }); },
};
export class BlockVolume { constructor(from, to) { this.from = from; this.to = to; } }
export const BlockPermutation = { resolve: (typeId, states) => ({ typeId, states }) };
export class MolangVariableMap {
  colors = {};
  setColorRGB(name, color) { this.colors[name] = color; }
}
const player = {
  typeId: "minecraft:player", id: "p1", name: "Steve", location: { x: 0, y: 64, z: 0 }, dimension,
  // カメラ (MMD のカメラの視点)。setCamera と clear を log.cameras に残す
  camera: { setCamera(preset, options) { log.cameras.push([preset, options]); }, clear() { log.cameras.push(["clear"]); } },
  sendMessage(m) { log.playerMessages.push(m.rawtext[0].translate); },
  getViewDirection: () => ({ x: 0, y: 0, z: -1 }), getRotation: () => ({ x: 0, y: 180 }),
  playSound(id, options) { log.sounds.push([globalThis.__time, id, globalThis.__now]); log.volumes.push(options?.volume ?? null);
    if (options?.location) log.soundPlaces.push({ id, location: options.location }); },
  teleport(location, options) { log.teleports.push({ location, facing: options?.facingLocation ?? null }); this.location = location; },
  isValid: true,
  // 見ているブロック (テストで globalThis.__lookAt に入れる)
  getBlockFromViewDirection: () => globalThis.__lookAt ?? undefined,
};
// スコアボードの目標の名前 (ほかのパックとも共有。会場を建てている間の印)
const objectives = new Set();
globalThis.__objectives = objectives;
export const world = {
  scoreboard: {
    getObjective: (id) => (objectives.has(id) ? { id } : undefined),
    addObjective(id) { if (objectives.has(id)) throw new Error("exists"); objectives.add(id); return { id }; },
    removeObjective: (id) => objectives.delete(id),
  },
  getAbsoluteTime: () => globalThis.__time,
  getDynamicProperty: (k) => dynamic.get(k), setDynamicProperty: (k, v) => (v === undefined ? dynamic.delete(k) : dynamic.set(k, v)),
  getEntity: (id) => { const e = entities.get(id); return e?.loaded ? e : undefined; }, getDimension: () => dimension,
  setDefaultSpawnLocation: (location) => { log.defaultSpawn = location; },
  tickingAreaManager: {
    hasCapacity: () => true, getAllTickingAreas: () => [...tickingAreas.values()], removeTickingArea: (id) => { tickingAreas.delete(id); },
    createTickingArea: (id, options) => { tickingAreas.set(id, { identifier: id, ...options }); return Promise.resolve(); },
  },
  // globalThis.__gone: プレイヤーがワールドを出た (撮影用のカメラの後片付けの確かめ)
  getAllPlayers: () => (globalThis.__gone ? [] : [player]),
  sendMessage: (m) => log.messages.push(m.rawtext[0].translate + " " + JSON.stringify(m.rawtext[0].with ?? {})),
  afterEvents: { worldLoad: { subscribe: (h) => { worldLoad.push(h); } }, entityLoad: { subscribe: (h) => { entityLoad.push(h); } },
                 playerSpawn: { subscribe: (h) => { playerSpawn.push(h); } },
                 playerPlaceBlock: subscriber("playerPlaceBlock"), playerBreakBlock: subscriber("playerBreakBlock"),
                 itemUse: { subscribe: (h) => { globalThis.__itemUse = h; } } },
};
export const system = {
  get currentTick() { return globalThis.__time; },
  // ゲームと同じく、送ったアドオン自身にも次の tick で届く
  sendScriptEvent(id, message) {
    log.scriptEvents.push({ id, data: JSON.parse(message) });
    timeouts.push([0, () => globalThis.__script({ id, message })]);
  },
  runInterval: (f) => intervals.push(f), run: (f) => timeouts.push([0, f]), runTimeout: (f, t) => timeouts.push([t, f]),
  // 仕事 (ジェネレータ) は 1 tick に 8 回進める
  runJob(job) {
    const step = () => { for (let i = 0; i < 8; i++) if (job.next().done) return; timeouts.push([0, step]); };
    timeouts.push([0, step]);
  },
  clearRun: (id) => { if (typeof id === "number" && intervals[id - 1]) intervals[id - 1] = () => {}; },
  afterEvents: { scriptEventReceive: { subscribe: (h) => { globalThis.__script = h; } } },
  // 独自のコマンドの登録を覚えておき、テストから引数つきで呼ぶ
  beforeEvents: { startup: { subscribe: (h) => h({ customCommandRegistry: {
    registerEnum() {}, registerCommand(definition, callback) { (globalThis.__commands ??= {})[definition.name] = { definition, callback }; },
  }, blockComponentRegistry: {
    registerCustomComponent(name, component) {
      // __prefixTaken: 同じ接頭辞のアドオンが先に入っているワールド (実機のコンテンツログに出た名前の失敗)
      if (globalThis.__prefixTaken) throw Object.assign(new Error(name), { name: "BlockCustomComponentAlreadyRegisteredError" });
      (globalThis.__components ??= {})[name] = component;
    },
  } }) } },
};
export const CommandPermissionLevel = { GameDirectors: 1 };
export const CustomCommandParamType = { String: "String", Float: "Float", Integer: "Integer", Enum: "Enum" };
export const CustomCommandStatus = { Success: 0 };
export function loadWorld() { for (const h of worldLoad) h(); }
export function join() { for (const h of playerSpawn) h({ player, initialSpawn: true }); }
// 死んで生き返った (initialSpawn: false)
export function respawn() { for (const h of playerSpawn) h({ player, initialSpawn: false }); }
export const playerEntity = player;
// ワールドを開き直したときのように、スクリプトの登録を消す (dynamic property・時計・エンティティは残す)
export function resetScripts() { intervals.length = 0; timeouts.length = 0; worldLoad.length = 0; entityLoad.length = 0; playerSpawn.length = 0;
  for (const name of Object.keys(after)) delete after[name]; }
export function tick() {
  globalThis.__time++;
  globalThis.__now += globalThis.__tickMs ?? 50;
  for (const e of entities.values()) {
    // クライアントに届くプロパティ (書いた次の tick に反映される)。時計の模擬 (test_image_clock.py) が使う
    if (Object.keys(e.pending).length) log.writes.push([globalThis.__now, e.id, { ...e.pending }]);
    Object.assign(e.properties, e.pending); e.pending = {};
  }
  for (const f of intervals) f();
  for (const item of timeouts.splice(0)) { if (item[0] <= 0) item[1](); else timeouts.push([item[0] - 1, item[1]]); }
}
export function command(action, message = "") { globalThis.__script({ id: `bvpimg:${action}`, message, sourceEntity: player }); }
export function screen() { return [...entities.values()].find((e) => e.isValid); }
export function screens() { return [...entities.values()].filter((e) => e.isValid); }
// プレイヤーが離れて、スクリーンのチャンクが読み込まれていない / 戻って読み込まれた
export function unloadAll() { for (const e of entities.values()) e.loaded = false; }
export function loadAll() { for (const e of entities.values()) { e.loaded = true; for (const h of entityLoad) h({ entity: e }); } }
// スクリーンブロックを置く・使う・壊す (登録された独自コンポーネントと afterEvents を、ゲームと同じ順に呼ぶ)
function component() { return Object.values(globalThis.__components ?? {})[0]; }
export function placeBlock(x, y, z, facing = 0, typeId = "bvpimg:video_screen") {
  blocks.set(`${x},${y},${z}`, { typeId, facing });
  const block = dimension.getBlock({ x, y, z });
  component()?.onPlace?.({ block, dimension });
  for (const h of after.playerPlaceBlock ?? []) h({ block, player, dimension });
}
export function useBlock(x, y, z) {
  component()?.onPlayerInteract?.({ block: dimension.getBlock({ x, y, z }), player, dimension });
}
export function breakBlock(x, y, z) {
  const block = dimension.getBlock({ x, y, z });
  blocks.delete(`${x},${y},${z}`);
  component()?.onPlayerBreak?.({ block, player, dimension, brokenBlockPermutation: block.permutation });
}
// ブロックにレッドストーンの信号が届く
export function powerBlock(x, y, z, powerLevel, previousPowerLevel) {
  component()?.onRedstoneUpdate?.({ block: dimension.getBlock({ x, y, z }), dimension, powerLevel, previousPowerLevel });
}
export function allBlocks() { return [...blocks].map(([key, b]) => [key, b.typeId, b.facing]); }
export function areaNames() { return [...tickingAreas.keys()]; }
export function lights() { return [...blocks].filter(([, b]) => b.typeId.startsWith("minecraft:light_block")).map(([key, b]) => [key, b.typeId]); }
// ブロックだけを消す (イベントを取りこぼした: 爆発など)
export function eraseBlock(x, y, z) { blocks.delete(`${x},${y},${z}`); }
"""

# フォーム: 開いた中身を globalThis.__forms に残し、答えは globalThis.__answers の先頭から使う (無ければ閉じた扱い)
MOCK_UI = r"""
class Form {
  constructor(kind) { this.kind = kind; this.buttons = []; this.sliders = []; this.dropdowns = []; globalThis.__forms ??= []; }
  title(t) { this.titleText = t; return this; }
  body(b) { this.bodyText = b; return this; }
  button(label) { this.buttons.push(label.rawtext?.[0]?.translate ?? label.rawtext?.[0]?.text); return this; }
  slider(label, min, max, options) { this.sliders.push({ min, max, ...options }); return this; }
  dropdown(label, items) { this.dropdowns.push(items.length); return this; }
  toggle() { return this; }
  show() {
    globalThis.__forms.push({ kind: this.kind, title: this.titleText?.translate ?? this.titleText?.rawtext?.[0]?.translate, buttons: this.buttons, sliders: this.sliders,
                             dropdowns: this.dropdowns, body: this.bodyText?.rawtext ?? this.bodyText?.translate ?? null });
    const answer = (globalThis.__answers ?? []).shift();
    if (answer === undefined) return Promise.resolve({ canceled: true });
    // 負の数は、下から数えたボタン
    return Promise.resolve(this.kind === "action" ? { canceled: false, selection: answer < 0 ? this.buttons.length + answer : answer }
      : { canceled: false, formValues: Array.isArray(answer) ? answer : [answer] });
  }
}
export class ActionFormData extends Form { constructor() { super("action"); } }
export class ModalFormData extends Form { constructor() { super("modal"); } }
"""

DRIVER = r"""
const steps = JSON.parse(process.argv[2]);
// image_main.js の時計 (Date.now) をモックの実時間にする
globalThis.__maxFrame = Number(process.argv[3] ?? 299);
globalThis.__now = 1000000;
globalThis.__prefixTaken = steps.some((step) => step.prefixTaken); // 読み込む前から効かせる
Date.now = () => globalThis.__now;
const out = [];
// 再生の記録 (trace) は console.log に出る。標準出力は結果の JSON だけにしたいので、ここで受け取って log.console に入れる
const consoleLines = [];
console.log = (...args) => consoleLines.push(args.join(" "));
let mock = null;
async function load(n) {
  if (!mock) {
    mock = await import("./node_modules/@minecraft/server/index.js");
    globalThis.__mock = mock;
  } else {
    mock.resetScripts();
  }
  // 開き直すたびに別の写し (g0・g1・…) を読む。同じファイルだと、image_main.js が import するスクリプトは読み直されない
  await import(`./g${n}/image_main.js`);
  mock.loadWorld();
}
let generation = 0;
await load(generation);
for (const step of steps) {
  if (step.cmd) { mock.command(step.cmd, step.arg ?? ""); await new Promise((r) => setTimeout(r, 0)); }
  if ("tickMs" in step) globalThis.__tickMs = step.tickMs;
  // tick を進めずに実時間だけ進める (シングルプレイのポーズ画面など)
  if (step.wait) globalThis.__now += step.wait;
  if (step.tick) for (let i = 0; i < step.tick; i++) mock.tick();
  if (step.spawn) mock.world.getDimension("overworld").spawnEntity(step.spawn, { x: 0, y: 64, z: 0 }); // ほかのパックが置いたもの
  if (step.unload) mock.unloadAll();
  if (step.load) mock.loadAll();
  if (step.join) mock.join();
  if (step.respawn) mock.respawn();
  if ("gone" in step) globalThis.__gone = step.gone;
  if (step.dim) mock.playerEntity.dimension = { ...mock.playerEntity.dimension, id: step.dim };
  if (step.answers) globalThis.__answers = [...step.answers];
  if (step.use) { globalThis.__itemUse?.({ itemStack: { typeId: step.use }, source: mock.playerEntity }); await new Promise((r) => setTimeout(r, 0)); }
  if (step.forms) out.push({ label: "forms", forms: globalThis.__forms ?? [] });
  if (step.custom) {
    const [name, ...values] = step.custom;
    globalThis.__commands[`bvpimg:${name}`].callback({ sourceEntity: mock.playerEntity }, ...values);
  }
  if (step.defs) out.push({ label: "defs", defs: Object.fromEntries(Object.entries(globalThis.__commands)
    .map(([k, v]) => [k, v.definition.optionalParameters.map((x) => x.type)])) });
  if ("noScale" in step) globalThis.__noScale = step.noScale;
  if ("lookAt" in step) globalThis.__lookAt = step.lookAt;
  if (step.count) out.push({ label: step.count, screens: mock.screens().map((e) => e.typeId) });
  if (step.placeBlock) mock.placeBlock(...step.placeBlock);
  if (step.useBlock) mock.useBlock(...step.useBlock);
  if (step.breakBlock) mock.breakBlock(...step.breakBlock);
  if (step.eraseBlock) mock.eraseBlock(...step.eraseBlock);
  if (step.powerBlock) mock.powerBlock(...step.powerBlock);
  if (step.setBlock) globalThis.__blocks.set(step.setBlock.slice(0, 3).join(","), { typeId: step.setBlock[3] });
  if (step.blocks) out.push({ label: step.blocks, blocks: mock.allBlocks(), areas: mock.areaNames() });
  if ("y" in step) mock.playerEntity.location = { ...mock.playerEntity.location, y: step.y };
  if (step.lights) out.push({ label: step.lights, lights: mock.lights() });
  // その人への知らせ until が出るまで (多くて max tick) 進める
  if (step.until) {
    for (let i = 0; i < (step.max ?? 400) && !mock.log.playerMessages.includes(step.until); i++) {
      mock.tick();
      await new Promise((r) => setTimeout(r, 0));
    }
  }
  // tick を進めながら、フォームの Promise と system.run を流す
  if (step.settle) for (let i = 0; i < step.settle; i++) { mock.tick(); await new Promise((r) => setTimeout(r, 0)); }
  if (step.entities) out.push({ label: step.entities, entities: mock.screens().map((e) => ({
    type: e.typeId, tags: e.getTags(), props: { ...e.properties }, location: e.location, loaded: e.loaded,
    yaw: e.rotation?.y ?? null })) });
  // 保存されたスクリーンの記録 (id → 中身)
  if (step.screens) out.push({ label: step.screens, values: Object.fromEntries([...globalThis.__dynamic]
    .filter(([k]) => /:screen\.s\d+$/.test(k)).map(([k, v]) => [k.split("screen.")[1], JSON.parse(v)])) });
  if (step.dynamic) out.push({ label: step.dynamic, keys: [...globalThis.__dynamic.keys()].filter((k) => k.includes(":screen")) });
  if ("reload" in step) { generation++; globalThis.__time += step.reload; globalThis.__now += step.reload * 50; await load(generation); }
  if (step.state) out.push({ label: step.state, state: globalThis.__dynamic.get("bvpimg:image_state") });
  if (step.setState) globalThis.__dynamic.set("bvpimg:image_state", step.setState);
  if (step.snap) {
    const e = mock.screen();
    out.push({ label: step.snap, type: e?.typeId ?? null, props: e ? { ...e.properties } : null, time: globalThis.__time });
  }
}
process.stdout.write(JSON.stringify({ snaps: out, log: { ...mock.log, console: consoleLines } }));
"""


# image_main.js と一緒に BP/scripts に入れるスクリプト (convert_image_mode.IMAGE_EXTRA_SCRIPTS と同じ)
EXTRA_SCRIPTS = [ROOT / "image_mode" / "image_clock.js", ROOT / "image_mode" / "image_screens.js",
                 ROOT / "screen_system.js", ROOT / "screen_ui.js", ROOT / "playback_tuning.js", ROOT / "screen_events.js",
                 ROOT / "screen_effects.js", ROOT / "screen_links.js", ROOT / "world_area.js", ROOT / "stage_runner.js",
                 ROOT / "stage_builder.js", ROOT / "venue_shapes.js", ROOT / "venue_cinema.js", ROOT / "venue_live.js"]


def run(tmp_path, steps, videos=VIDEOS, main=ROOT / "image_mode" / "image_main.js", extra_videos_js=""):
    """steps をモックで動かす。videos は動画の一覧、main は動かすスクリプト (時計の模擬が古い版と比べるのに使う)。
    extra_videos_js は image_videos.js の終わりに足す行 (会場つきワールドの WORLD_STAGE など)。"""
    work = tmp_path / "work"
    (work / "node_modules" / "@minecraft" / "server").mkdir(parents=True)
    (work / "node_modules" / "@minecraft" / "server" / "index.js").write_text(MOCK, encoding="utf-8")
    # パックの BP/scripts に並ぶスクリプト。"@minecraft/server" はモックへ向ける (読み込み直しで同じモジュールの状態を使うため)
    scripts = {source.name: source.read_text(encoding="utf-8").replace('from "@minecraft/server-ui"', 'from "./mock_ui.js"')
               .replace('from "@minecraft/server"', 'from "./mock_proxy.js"') for source in (*EXTRA_SCRIPTS, ROOT / "film_shots.js")}
    scripts["image_main.js"] = main.read_text(encoding="utf-8").replace('from "@minecraft/server-ui"', 'from "./mock_ui.js"') \
        .replace('from "@minecraft/server"', 'from "./mock_proxy.js"')
    scripts["image_videos.js"] = f'export const NAMESPACE = "bvpimg";\nexport const IMAGE_VIDEOS = {json.dumps(videos)};\n{extra_videos_js}'
    scripts["mock_ui.js"] = MOCK_UI
    scripts["mock_proxy.js"] = ("const m = globalThis.__mock;\nexport const { world, system, CommandPermissionLevel, "
                                "CustomCommandParamType, CustomCommandStatus, MolangVariableMap, BlockPermutation, BlockVolume } = m;\n")
    for generation in range(1 + sum("reload" in step for step in steps)):
        folder = work / f"g{generation}"
        folder.mkdir()
        for name, text in scripts.items():
            (folder / name).write_text(text, encoding="utf-8")
    (work / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (work / "driver.mjs").write_text(DRIVER, encoding="utf-8")
    max_frame = max(video["frame_count"] for video in videos) - 1
    result = subprocess.run(["node", "driver.mjs", json.dumps(steps), str(max_frame)], cwd=work, capture_output=True, text=True,
                            encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def props(snap):
    return {k.split(":")[1]: v for k, v in snap["props"].items()}


def test_play_pause_resume_and_seek(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"snap": "setup"},
                         {"cmd": "start"}, {"tick": 41}, {"snap": "2s"},
                         {"cmd": "pause"}, {"tick": 40}, {"snap": "paused"},
                         {"cmd": "resume"}, {"tick": 21}, {"snap": "resumed"},
                         {"cmd": "seek", "arg": "8"}, {"tick": 1}, {"snap": "seek"}])
    snaps = {s["label"]: s for s in out["snaps"]}
    # 置いた直後は最初のコマを止めたまま見せる (置き場所が分かるように)
    assert snaps["setup"]["type"] == "bvpimg:screen_demo_a" and props(snaps["setup"])["state"] == 2
    assert props(snaps["setup"])["frame"] == 0
    # 2 秒 (40 tick) で 60 コマ前後。書き直しは 1 秒ごと
    two = props(snaps["2s"])
    assert two["state"] == 1 and 55 <= two["frame"] <= 61
    paused = props(snaps["paused"])
    assert paused["state"] == 2
    # 一時停止の後は止めたコマから進める
    # 再開は、止めたコマを含む音声のチャンク (4 秒) の頭から (音がすぐ鳴るように)。2 秒で止めたので 0 秒から 21 tick
    assert paused["frame"] >= 55 and 28 <= props(snaps["resumed"])["frame"] <= 33
    assert props(snaps["seek"])["frame"] == 240
    # seq は書くたびに変わる
    assert len({props(s)["seq"] for s in out["snaps"]}) == len(out["snaps"])


def test_audio_starts_on_chunk_boundaries_and_stops_on_pause(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 100}, {"cmd": "pause"}, {"tick": 2}])
    sounds = [s[1] for s in out["log"]["sounds"]]
    assert sounds == ["bvpimg.img.demo.chunk_0", "bvpimg.img.demo.chunk_1"]
    assert any(c.startswith("stopsound @a bvpimg.img.demo.chunk_1") for c in out["log"]["commands"])


def test_reload_resumes_where_it_was(tmp_path):
    # ワールドを閉じている間は時計 (absolute time) が進まないので、続きのコマから戻る
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 60}, {"snap": "before"},
                         {"reload": 0}, {"tick": 25}, {"snap": "after"}])
    before, after = (props(s) for s in out["snaps"])
    assert after["state"] == 1 and after["frame"] >= before["frame"]
    assert any("reload_resumed" in m for m in out["log"]["messages"])


def test_method_switch_keeps_position(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 30}, {"cmd": "method", "arg": "c"},
                         {"tick": 3}, {"snap": "c"}])
    snap = out["snaps"][0]
    assert snap["type"] == "bvpimg:screen_demo_c"
    assert props(snap)["state"] == 1 and props(snap)["frame"] >= 40


def test_end_of_video_stops_on_the_last_frame(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 230}, {"snap": "end"}])
    end = props(out["snaps"][0])
    assert end["state"] == 2 and end["frame"] == 299


def test_stop_while_far_away_reaches_the_screen_when_it_loads(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 30}, {"unload": True},
                         {"cmd": "pause"}, {"tick": 40}, {"load": True}, {"tick": 2}, {"snap": "back"}])
    back = props(out["snaps"][0])
    assert back["state"] == 2 and 40 <= back["frame"] <= 50


def test_setup_leaves_the_screens_of_another_image_mode_addon(tmp_path):
    # 画像モードのアドオンを 2 つ入れたワールドで、片方の setup がもう片方の画面を消していた
    out = run(tmp_path, [{"spawn": "other_img:screen_demo_a"}, {"spawn": "bvpimg:screen_demo_a"}, {"cmd": "setup"}, {"tick": 2},
                         {"entities": "end"}])
    left = sorted(e["type"] for e in next(s["entities"] for s in out["snaps"] if s["label"] == "end"))
    # このパックの古い画面は、今までどおり片付ける
    assert left == ["bvpimg:screen_demo_a", "other_img:screen_demo_a"]


def test_switching_method_far_away_is_refused_and_no_orphan_is_left(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"unload": True}, {"cmd": "method", "arg": "c"}, {"load": True},
                         {"tick": 2}, {"cmd": "method", "arg": "c"}, {"tick": 2}, {"count": "screens"}])
    assert out["snaps"][0]["screens"] == ["bvpimg:screen_demo_c"]


def test_seq_continues_from_the_screen_after_a_script_reload(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 5}, {"cmd": "pause"}, {"tick": 2},
                         {"snap": "before"}, {"reload": 0}, {"tick": 2}, {"cmd": "seek", "arg": "4"}, {"tick": 2},
                         {"snap": "after"}])
    before, after = (props(x) for x in out["snaps"])
    assert after["seq"] != before["seq"] and after["frame"] == 120


def messages(out, key):
    return [m for m in out["log"]["messages"] if m.startswith(f"bvpimg.{key} ")]


def test_seek_without_a_number_explains_the_usage(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "seek", "arg": ""}, {"cmd": "seek", "arg": "7.5"}, {"tick": 1},
                         {"snap": "seek"}])
    assert messages(out, "seek_usage")
    # 7.5 秒は、音声のチャンクの頭の 8 秒へそろえる
    assert props(out["snaps"][0])["frame"] == 240


def test_play_switches_the_video_in_place_and_starts(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "play", "arg": "second"}, {"tick": 21}, {"snap": "play"},
                         {"cmd": "play", "arg": "nothing"}])
    snap = out["snaps"][0]
    assert snap["type"] == "bvpimg:screen_second_a" and props(snap)["state"] == 1
    # 同じ場所に置き直す
    assert out["log"]["placed"][0]["location"] == out["log"]["placed"][1]["location"]
    assert messages(out, "video_not_found")


def test_play_before_setup_asks_for_setup(tmp_path):
    out = run(tmp_path, [{"cmd": "play", "arg": "second"}, {"tick": 2}])
    assert messages(out, "not_setup") and not out["log"]["spawned"]


def test_volume_is_used_for_the_sound_and_zero_mutes(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "volume", "arg": "40"}, {"cmd": "start"}, {"tick": 2},
                         {"cmd": "volume", "arg": "0"}, {"tick": 80}, {"cmd": "volume", "arg": "abc"}])
    assert out["log"]["volumes"] == [0.4]
    assert messages(out, "volume_set") and messages(out, "volume_usage")


def test_stats_reports_the_state(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 20}, {"cmd": "stats"}])
    [line] = messages(out, "stats")
    assert "demo" in line and "bvpimg.state_playing" in line and "bvpimg.screen_loaded" in line


def test_stats_shows_the_size_range_of_subpacks(tmp_path):
    # サブパックで Tier ごとに大きさが違うと、どれが使われているかスクリプトから分からないので幅で見せる
    # (実機 2026-11-23: Tier 2 でも一番上の Tier の大きさと出ていた)
    sized = [{**VIDEOS[0], "sizes": [{"tier": 2, "width": 128, "height": 72}, {"tier": 5, "width": 256, "height": 144}]}]
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "stats"}], videos=sized)
    [line] = messages(out, "stats")
    assert "bvpimg.size_by_tier" in line and line.index("128x72") < line.index("256x144")
    out = run(tmp_path / "plain", [{"cmd": "setup"}, {"tick": 2}, {"cmd": "stats"}])
    [line] = messages(out, "stats")
    assert "size_by_tier" not in line and "256x144" in line


def test_late_joiner_hears_the_chunk_only_near_its_start(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 10}, {"join": True},
                         {"tick": 40}, {"join": True}])
    sounds = [s[1] for s in out["log"]["sounds"]]
    # 開始 0.5 秒で入った人には鳴らす、2.5 秒では鳴らさない (次の境目から)
    assert sounds == ["bvpimg.img.demo.chunk_0", "bvpimg.img.demo.chunk_0"]


def test_setup_on_a_wall_faces_out_of_the_block(tmp_path):
    hit = {"block": {"location": {"x": 10, "y": 64, "z": -5}}, "face": "East"}
    out = run(tmp_path, [{"lookAt": hit}, {"cmd": "setup", "arg": "wall"}, {"tick": 2},
                         {"lookAt": {"block": {"location": {"x": 0, "y": 63, "z": 0}}, "face": "Up"}},
                         {"cmd": "setup", "arg": "wall"}])
    [placed] = out["log"]["placed"]
    assert placed["yaw"] == -90
    assert placed["location"] == {"x": 11.02, "y": 64, "z": -4.5}
    # 上の面は壁ではない
    assert messages(out, "wall_not_found")


def test_screen_is_spawned_already_facing_its_rotation(tmp_path):
    # setRotation だけだと体 (板) が既定の向きのまま約 1 秒残り、再生の最初が横向きに映った (実機 2026-11-15)。
    # 置くとき・動画を替えて置き直すとき・方式を替えるとき、どれも生まれた時から向いている
    hit = {"block": {"location": {"x": 10, "y": 64, "z": -5}}, "face": "East"}
    out = run(tmp_path, [{"lookAt": hit}, {"cmd": "setup", "arg": "wall"}, {"tick": 2},
                         {"cmd": "play", "arg": "second"}, {"tick": 2}, {"cmd": "play", "arg": "demo"}, {"tick": 2},
                         {"cmd": "method", "arg": "c"}, {"tick": 2}])
    assert len(out["log"]["spawned"]) == 4
    assert out["log"]["spawnRotations"] == [-90, -90, -90, -90]
    assert [p["yaw"] for p in out["log"]["placed"]] == [-90, -90, -90, -90]


def test_setup_face_and_align_snap_to_the_grid(tmp_path):
    out = run(tmp_path, [{"cmd": "setup", "arg": "face align"}, {"tick": 2}])
    [placed] = out["log"]["placed"]
    assert placed["yaw"] % 90 == 0
    location = placed["location"]
    assert location["x"] % 1 == 0.5 and location["z"] % 1 == 0.5 and location["y"] % 1 == 0


def test_custom_commands_take_several_words_and_typed_numbers(tmp_path):
    out = run(tmp_path, [{"defs": True}, {"custom": ["setup", "face", "align"]}, {"tick": 2},
                         {"custom": ["seek", 7.5]}, {"tick": 2}, {"snap": "seek"}])
    defs = out["snaps"][0]["defs"]
    # 文字の引数は 4 語まで、seek は小数、volume は整数
    assert defs["bvpimg:setup"] == ["String"] * 4
    assert defs["bvpimg:seek"] == ["Float"] and defs["bvpimg:volume"] == ["Integer"]
    [placed] = out["log"]["placed"]
    assert placed["yaw"] % 90 == 0 and placed["location"]["x"] % 1 == 0.5
    # 7.5 秒は、音声のチャンクの頭の 8 秒へそろえる
    assert props(out["snaps"][1])["frame"] == 240


def test_clock_opens_the_remote_and_its_buttons_work(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2},
                         # 1 番目のボタン (再生) を押す
                         {"answers": [0]}, {"use": "minecraft:clock"}, {"tick": 21}, {"snap": "play"},
                         # 音量のスライダーで 30
                         {"answers": [4, 30]}, {"use": "minecraft:clock"}, {"tick": 1},
                         # シークのスライダーで 5 秒
                         {"answers": [5, 5]}, {"use": "minecraft:clock"}, {"tick": 1}, {"snap": "seek"},
                         # 動画リストから 2 本目
                         {"answers": [6, 1]}, {"use": "minecraft:clock"}, {"tick": 2}, {"snap": "library"},
                         # コンパス (ブロックモードのリモコン) では開かない
                         {"answers": []}, {"use": "minecraft:compass"}, {"forms": True}])
    snaps = {x["label"]: x for x in out["snaps"]}
    assert props(snaps["play"])["state"] == 1
    assert messages(out, "volume_set") and "30" in messages(out, "volume_set")[0]
    # 5 秒は、近いほうの音声のチャンクの頭 (4 秒) へそろえる
    assert 120 <= props(snaps["seek"])["frame"] <= 122
    assert snaps["library"]["type"] == "bvpimg:screen_second_a"
    forms = snaps["forms"]["forms"]
    remote = forms[0]
    assert remote["title"] == "bvpimg.remote.title"
    assert remote["buttons"][:3] == ["bvpimg.remote.play", "bvpimg.remote.stop", "bvpimg.remote.next"]
    assert {"kind": "modal"}.items() <= forms[2].items() and forms[2]["sliders"][0]["max"] == 100
    # 時計で開いた回数だけリモコンが開いている (コンパスでは開かない)。動画リストの後はリモコンを開き直す
    assert sum(1 for f in forms if f["title"] == "bvpimg.remote.title") == 5


def test_remote_before_setup_offers_to_place_the_screen(tmp_path):
    out = run(tmp_path, [{"answers": [0]}, {"cmd": "remote"}, {"tick": 3}, {"snap": "placed"}, {"forms": True}])
    assert out["snaps"][0]["type"] == "bvpimg:screen_demo_a"
    assert out["snaps"][1]["forms"][0]["buttons"][0] == "bvpimg.remote.setup_here"


def test_seek_and_resume_start_the_sound_at_once(tmp_path):
    """シークと再開は音声のチャンクの頭にそろえるので、0.3 秒以内に音が鳴る (TODO.md の P0-3)。音声の無い動画はそろえない。"""
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 50}, {"cmd": "seek", "arg": "6.9"},
                         {"tick": 6}, {"snap": "seek"}, {"tick": 20}, {"cmd": "pause"}, {"tick": 10}, {"cmd": "resume"},
                         {"tick": 6}, {"snap": "resumed"}])
    sounds = out["log"]["sounds"]
    seek_at = sounds[1][2]
    # シークした tick に 8 秒のチャンク (chunk_2) が鳴り、再開した tick に同じチャンクがもう一度鳴る
    assert [s[1] for s in sounds] == ["bvpimg.img.demo.chunk_0", "bvpimg.img.demo.chunk_2", "bvpimg.img.demo.chunk_2"]
    snaps = {s["label"]: s for s in out["snaps"]}
    assert 240 <= props(snaps["seek"])["frame"] <= 250
    assert 240 <= props(snaps["resumed"])["frame"] <= 250
    assert sounds[2][2] - seek_at >= 1000


def test_seek_past_the_last_chunk_head_keeps_the_asked_position(tmp_path):
    """7 秒の動画 (チャンクは 0 秒と 4 秒) で 6.5 秒へシーク: 近いほうの頭 (8 秒) は動画の外なので、4 秒へ戻さずに頼まれた所へ行く
    (以前は 4 秒へ戻っていた)。5 秒へのシークは今までどおり 4 秒の頭へそろえる。"""
    short = [dict(VIDEOS[0], frame_count=210, audio_chunks=2)]
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "seek", "arg": "6.5"}, {"tick": 1}, {"snap": "late"},
                         {"cmd": "seek", "arg": "5"}, {"tick": 1}, {"snap": "early"}], videos=short)
    snaps = {s["label"]: props(s) for s in out["snaps"]}
    assert snaps["late"]["frame"] == 195
    assert snaps["early"]["frame"] == 120


def test_seek_without_audio_keeps_the_exact_position(tmp_path):
    silent = [dict(VIDEOS[0], audio_chunks=0)]
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"cmd": "seek", "arg": "6.9"}, {"tick": 1},
                         {"snap": "seek"}], videos=silent)
    assert props(out["snaps"][0])["frame"] == 207


CAMERA_VIDEO = {"id": "dance", "title": "dance", "fps": 20, "frame_count": 41, "audio_chunks": 0,
                "screen_blocks": [4, 4], "methods": ["a"], "width": 64, "height": 64,
                "glass": {"figure": {"rig": {"seconds": 2, "camera": {
                    "rate": 20, "points": [[0, 1, -5 - n / 10, 0, 1, 0] for n in range(41)]}}}}}


def test_mmd_camera_view_follows_the_dance_and_goes_back(tmp_path):
    """camera で MMD のカメラの視点にする (目と注視点を、スクリーンの向きで世界の座標にする)。もう一度で元に戻る。"""
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 1}, {"cmd": "start"}, {"cmd": "mmdcamera"}, {"tick": 10},
                         {"cmd": "mmdcamera"}, {"tick": 2}], videos=[CAMERA_VIDEO])
    cameras = out["log"]["cameras"]
    moves = [c for c in cameras if c[0] == "minecraft:free"]
    assert len(moves) >= 10 and cameras[-1] == ["clear"]
    first, last = moves[0][1], moves[-1][1]
    # プレイヤー (z = 0、北を向く) の前に置いたスクリーンは、人物の正面 (geometry の -z) がプレイヤーの方 (+z) を向く
    screen_z = first["facingLocation"]["z"]
    assert first["location"]["z"] > screen_z
    assert first["location"]["y"] == pytest.approx(65) and first["facingLocation"]["y"] == pytest.approx(65)
    # 時間とともに離れていく (点の z が -5 → -6)
    assert last["location"]["z"] - last["facingLocation"]["z"] > first["location"]["z"] - first["facingLocation"]["z"]
    assert first["easeOptions"]["easeTime"] > 0
    assert any("camera_on" in m for m in out["log"]["playerMessages"])
    assert any("camera_off" in m for m in out["log"]["playerMessages"])


def test_mmd_camera_is_cleared_on_stop_and_refused_without_a_camera(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 1}, {"cmd": "start"}, {"cmd": "mmdcamera"}, {"tick": 3},
                         {"cmd": "stop"}, {"tick": 2}], videos=[CAMERA_VIDEO])
    assert out["log"]["cameras"][-1] == ["clear"]
    out = run(tmp_path / "plain", [{"cmd": "setup"}, {"tick": 1}, {"cmd": "mmdcamera"}, {"tick": 2}])
    assert out["log"]["cameras"] == [] and any("camera_none" in m for m in out["log"]["playerMessages"])


def test_remote_offers_the_camera_only_when_there_is_one(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 1}, {"answers": []}, {"use": "minecraft:clock"}, {"forms": True}],
              videos=[CAMERA_VIDEO])
    remote = out["snaps"][-1]["forms"][0]
    assert any("camera_on" in json.dumps(b) for b in remote["buttons"])
    out = run(tmp_path / "plain", [{"cmd": "setup"}, {"tick": 1}, {"answers": []}, {"use": "minecraft:clock"},
                                   {"forms": True}])
    assert not any("camera" in json.dumps(b) for b in out["snaps"][-1]["forms"][0]["buttons"])


def test_camera_turned_on_while_stopped_starts_when_playing(tmp_path):
    """止めている間に camera を実行しても、再生を始めたらカメラの視点になる (実機 2026-11-23: 消えていた)。"""
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 1}, {"cmd": "stop"}, {"tick": 1}, {"cmd": "mmdcamera"}, {"tick": 5},
                         {"cmd": "start"}, {"tick": 5}], videos=[CAMERA_VIDEO])
    assert any("camera_waiting" in m for m in out["log"]["playerMessages"])
    assert any(c[0] == "minecraft:free" for c in out["log"]["cameras"])


def traces(out):
    """image_main.js の再生の記録 (console.log) のうち "[bvpimg] <出来事> ..." の出来事の名前だけ。"""
    return [line.split()[1] for line in out["log"]["console"] if line.startswith("[bvpimg] ")]


def test_trace_records_start_pause_resume_seek_stop_and_audio_chunks(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 100}, {"cmd": "pause"}, {"tick": 2},
                         {"cmd": "resume"}, {"tick": 2}, {"cmd": "seek", "arg": "8"}, {"tick": 2}, {"cmd": "stop"}])
    names = [n for n in traces(out) if n != "world_load"]       # 最初の world_load は、動かし始めの読み込み
    # 置く・始める・音声のチャンク 0 (始めた時)・チャンク 1 (4 秒) ・止める・再開 (チャンクの頭へ戻るので、チャンク 0 を鳴らし直す)…
    assert names[:2] == ["setup", "start"]
    assert names.index("audio_chunk") < names.index("pause")
    assert names.count("audio_chunk") >= 2
    for expected in ("pause", "resume", "seek", "stop"):
        assert expected in names
    assert names.index("pause") < names.index("resume") < names.index("seek") < names.index("stop")
    start = next(line for line in out["log"]["console"] if line.startswith("[bvpimg] start "))
    # どの行も、動画・コマ・再生位置 (ms)・今の時刻 (ms) を持つ (録画や Content Log の時刻と合わせるため)
    for key in ("video=demo", "frame=0", "playMs=0", "now="):
        assert key in start
    chunks = [line for line in out["log"]["console"] if line.startswith("[bvpimg] audio_chunk ")]
    assert "chunk=0" in chunks[0] and "chunk=1" in chunks[1]


def test_trace_records_the_end_of_the_video_once(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 260}])
    names = traces(out)
    assert names.count("end") == 1
    end = next(line for line in out["log"]["console"] if line.startswith("[bvpimg] end "))
    assert "frame=299" in end


def test_trace_records_when_the_screen_cannot_be_written_and_when_it_works_again(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 5}, {"unload": True}, {"tick": 60},
                         {"load": True}, {"tick": 3}])
    names = traces(out)
    # 遠くにいる間は毎 tick 書き直しを試すが、記録は切り替わりの 2 回だけ
    assert names.count("entity_unavailable") == 1 and names.count("entity_available") == 1
    assert names.index("entity_unavailable") < names.index("entity_available")


def test_trace_records_the_world_reload(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 60}, {"reload": 0}, {"tick": 25}])
    assert "world_load" in traces(out)


LONG = [{**VIDEOS[0], "frame_count": 3000}]


def test_stats_shows_the_tps_of_the_last_ticks(tmp_path):
    # TODO.md の P0-6: 画像モードの stats に、直近の tick の時刻から数えた TPS を出す (再生していなくても出す)
    out = run(tmp_path, [{"cmd": "setup"}, {"tickMs": 100}, {"tick": 120}, {"cmd": "stats"}])
    [line] = messages(out, "stats_tps")
    assert "10.0" in line


def test_stats_tps_at_the_normal_speed(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 150}, {"cmd": "stats"}], videos=LONG)
    [line] = messages(out, "stats_tps")
    assert "20.0" in line


def test_trace_records_the_stats_every_30_seconds_while_playing(tmp_path):
    out = run(tmp_path, [{"cmd": "setup"}, {"tick": 2}, {"cmd": "start"}, {"tick": 1300}, {"cmd": "pause"}, {"tick": 1300}],
              videos=LONG)
    lines = [line for line in out["log"]["console"] if line.startswith("[bvpimg] stats ")]
    assert len(lines) == 2                                   # 65 秒の再生で 30 秒・60 秒。止めている間は出さない
    for line in lines:
        assert "tps=20.0" in line and "frame=" in line and "now=" in line
