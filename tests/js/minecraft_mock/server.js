// @minecraft/server の最小モック (tests/test_main_js.py が node_modules/@minecraft/server/index.js として配置する)。
// main.js が使う API だけを実装し、置かれたブロック・送られたメッセージ・開いたフォームを記録する。
export const board = new Map();
export const messages = [];
export const sounds = [];
// 鳴らした音の音量 ({ to: "player" | "player2", id, volume })。sounds の並びは変えない (前からのテストが使う)
export const soundVolumes = [];
// 鳴らした場所 ({ to, id, location })。location が null なら、その人の所 (場所を指定しない鳴らし方)
export const soundPlaces = [];
// いま鳴っている音 { to: 名前, id, from: 鳴り始めた tick }。playSound の音は stopMusic では止まらず (実機 2026-12-24)、
// stopsound で止まるか、音のチャンクの長さ (10 秒) で終わる
const SOUND_TICKS = 200;
let playing = [];
function soundStarted(to, id) { playing.push({ to, id, from: currentTick }); }
function stopSoundCommand(name, command) {
  const [, target, id] = /^stopsound (\S+)(?: (\S+))?$/.exec(command) ?? [];
  if (!target) return;
  playing = playing.filter((s) => !((target === "@a" || s.to === name) && (id === undefined || s.id === id)));
}
/** いま鳴っている音の一覧 { to, id, seconds: 音の先頭から何秒の所か }。 */
export function playingSounds() {
  return playing.filter((s) => currentTick - s.from < SOUND_TICKS)
    .map((s) => ({ to: s.to, id: s.id, seconds: (currentTick - s.from) / 20 }));
}
// system.sendScriptEvent で送ったもの ([tick, id, message])
export const scriptEvents = [];
export const forms = [];
// API 呼び出しの回数 (setBlockPermutation / fillBlocks) と、置いたブロックの数
export const stats = { setBlockCalls: 0, fillCalls: 0, blocksPlaced: 0, commandFills: 0, structurePlaces: 0 };
// fillBlocks: false にすると fillBlocks が無い環境をまねる
// failZ: 数値にすると z がその値以上のマスへの設置が失敗する (読み込まれていないチャンクをまねる)
// unloadedZ: 数値にすると z がその値以上のマスは読み込まれていない (getBlock が undefined を返し、設置も失敗する)
// tickingOnly: true にすると、常時読み込みの区画の中とプレイヤーから 64 ブロック以内だけが読み込まれている (区画を外すと、
//   遠くのチャンクには置けなくなる実機をまねる)
// costs: { setBlock, fillCall, fillBlock, listCall, listBlock } (マイクロ秒) を入れると、その分だけ時計を進めて実機の費用をまねる
// 人を移した記録と、ワールドの最初の位置
export const teleports = [];
export const defaultSpawn = { location: null };
const playerSpawnHandlers = [];
/** プレイヤーがワールドに入った (initialSpawn) ときのように、playerSpawn を送る。 */
export function spawnPlayer(initialSpawn = true, who = "first") {
  const target = who === "second" ? secondPlayer : player;
  for (const handler of playerSpawnHandlers) handler({ player: target, initialSpawn });
}
// failFills: 数を入れると、次の fillBlocks がその回数だけ失敗する (置いている途中で読み込みから外れたことをまねる)
// unknownBlocks: 名前の配列を入れると、そのブロックの BlockPermutation.resolve が実機と同じ失敗をする
export const options = { fillBlocks: true, failZ: undefined, unloadedZ: undefined, costs: null };

// costs を入れている間の時計 (Date.now。ミリ秒)。進むのは、まねた費用の分と、1 tick の 50 ミリ秒だけなので、テストを動かす PC が
// 混んでいても結果が変わらない (#272)。costs が無ければ本物の時計のまま
const realNow = Date.now;
let clock = null;
Date.now = () => (options.costs ? Math.floor(clock ??= realNow()) : realNow());
// フォームを開いたときの応答 (server-ui モックが先頭から順に返す。空なら「閉じた」)
export const uiResponses = [];

function spin(micros) {
  if (!micros) return;
  Date.now(); // 時計を始める
  clock += micros / 1000;
}

// fillBlocks の呼び出しのうち、座標リスト (ListBlockVolume) を使ったもの
stats.listFillCalls = 0;

function outsideTicking(location) {
  if (!options.tickingOnly) return false;
  if (Math.max(Math.abs(location.x - player.location.x), Math.abs(location.z - player.location.z)) <= 64) return false;
  for (const { from, to } of tickingRects.values()) {
    if (location.x >= Math.min(from.x, to.x) && location.x <= Math.max(from.x, to.x) &&
        location.z >= Math.min(from.z, to.z) && location.z <= Math.max(from.z, to.z)) return false;
  }
  return true;
}

function checkLoaded(location) {
  if (outsideTicking(location)) throw new Error("LocationInUnloadedChunkError");
  if (options.failZ !== undefined && location.z >= options.failZ) throw new Error("UnloadedChunksError");
  if (options.unloadedZ !== undefined && location.z >= options.unloadedZ) throw new Error("UnloadedChunksError");
}
// runCommand に渡されたコマンド。TickingAreaManager の登録・削除も同じ形 ("tickingarea add x0 y z0 x1 y z1 名前" /
// "tickingarea remove 名前") で記録する (テストが区画を確かめるため)
export const commands = [];

const jobs = new Map();
let nextJobId = 0;
const intervals = [];
const timeouts = [];
let timeoutCount = 0;
let currentTick = 0;
// actionbar に出した文 [tick, プレイヤーの名前, 文] (drive の結果の actionBars)
export const actionBars = [];
function screenDisplayOf(who) {
  return {
    setActionBar(text) {
      if (restricted) throw new Error("setActionBar can't be called in restricted-execution mode");
      actionBars.push([currentTick, who.name, typeof text === "string" ? text : JSON.stringify(text)]);
    },
    setTitle() {},
  };
}
const dynamicProperties = {};
let scriptEventHandler = null;
let itemUseHandler = null;

// setup の確認で描いた枠の粒・落とした物 (手順書の本など)
export const particles = [];
export const droppedItems = [];

// ItemStack と本 (ItemBookComponent)。手順書の本の確かめ用
export class ItemStack {
  constructor(typeId, amount = 1) {
    this.typeId = typeId;
    this.amount = amount;
    this.nameTag = undefined;
    this.lore = [];
    this.book = typeId === "minecraft:writable_book" ? { pages: [], signed: null } : null;
  }
  getComponent(name) {
    if (name !== "minecraft:book" || !this.book) return undefined;
    const book = this.book;
    return {
      setContents(pages) {
        if (pages.length > 50) throw new Error("BookError: too many pages");
        for (const page of pages) if (JSON.stringify(page).length > 256) throw new Error("BookPageContentError");
        book.pages = pages;
      },
      signBook(title, author) { book.signed = { title, author }; },
    };
  }
  setLore(lines) { this.lore = lines; }
}

/** 持ち物 (36 マス)。options.inventoryFull で満杯にできる。 */
function makeContainer() {
  const slots = new Array(36).fill(undefined);
  return {
    size: 36,
    slots,
    getItem(i) { return slots[i]; },
    addItem(item) {
      if (options.inventoryFull) return item;
      const i = slots.findIndex((x) => x === undefined);
      if (i < 0) return item;
      slots[i] = item;
      return undefined;
    },
  };
}

export const dimension = {
  id: "overworld",
  spawnParticle(effectName, location, molangVariables) {
    if (restricted) throw new Error("Native function [Dimension::spawnParticle] does not have required privileges.");
    checkLoaded(location);
    particles.push({ effectName, ...location, ...(molangVariables ? { variables: molangVariables.variables } : {}) });
  },
  // 光のブロックを置く・消す (screen_links.js)。画面の描画の数え (stats.setBlockCalls) には入れない
  setBlockType(location, blockType) {
    if (restricted) throw new Error("Native function [Dimension::setBlockType] does not have required privileges.");
    checkLoaded(location);
    stats.setTypeCalls = (stats.setTypeCalls ?? 0) + 1;
    const key = `${location.x},${location.y},${location.z}`;
    if (blockType === "minecraft:air") board.delete(key);
    else board.set(key, blockType);
  },
  spawnItem(item, location) {
    droppedItems.push({ typeId: item.typeId, ...location });
  },
  heightRange: { min: -64, max: 320 },
  // Dimension.getBlockFromRay: location から direction へ 0.25 ブロックずつ進み、最初の空気でないマスを返す
  // (液体・通り抜けられるブロックの区別はしない)。face は当たった面 (Direction の名前)、faceLocation はブロックの中の位置
  getBlockFromRay(location, direction, rayOptions = {}) {
    const max = rayOptions.maxDistance ?? 64;
    const length = Math.hypot(direction.x, direction.y, direction.z) || 1;
    const d = { x: direction.x / length, y: direction.y / length, z: direction.z / length };
    let last = null;
    for (let t = 0; t <= max; t += 0.25) {
      const cell = { x: Math.floor(location.x + d.x * t), y: Math.floor(location.y + d.y * t), z: Math.floor(location.z + d.z * t) };
      const key = `${cell.x},${cell.y},${cell.z}`;
      if (key === last) continue;
      last = key;
      if ((board.get(key) ?? "minecraft:air") === "minecraft:air") continue;
      const axis = Math.abs(d.x) >= Math.abs(d.z) ? (d.x > 0 ? "West" : "East") : (d.z > 0 ? "North" : "South");
      return { block: blockAt(cell), face: axis, faceLocation: { x: 0.5, y: 0.5, z: 0.5 } };
    }
    return undefined;
  },
  getBlock(location) {
    if (options.unloadedZ !== undefined && location.z >= options.unloadedZ) return undefined;
    if (location.y < this.heightRange.min || location.y >= this.heightRange.max) throw new Error("LocationOutOfWorldBoundariesError");
    return blockAt(location);
  },
  // Dimension.containsBlock(volume, filter): filter に合うブロックが 1 つでもあれば true。読み込まれていない所があれば例外
  containsBlock({ from, to }, { excludeTypes = [], includeTypes = null }) {
    for (let x = from.x; x <= to.x; x++) {
      for (let y = from.y; y <= to.y; y++) {
        for (let z = from.z; z <= to.z; z++) {
          if (options.unloadedZ !== undefined && z >= options.unloadedZ) throw new Error("UnloadedChunksError");
          const type = board.get(`${x},${y},${z}`) ?? "minecraft:air";
          if (!excludeTypes.includes(type) && (!includeTypes || includeTypes.includes(type))) return true;
        }
      }
    }
    return false;
  },
  // Dimension.getBlocks(volume, filter): filter に合うブロックの場所の一覧 (ListBlockVolume)
  getBlocks({ from, to }, { excludeTypes = [], includeTypes = null }) {
    const found = [];
    for (let x = from.x; x <= to.x; x++) {
      for (let y = from.y; y <= to.y; y++) {
        for (let z = from.z; z <= to.z; z++) {
          if (options.unloadedZ !== undefined && z >= options.unloadedZ) throw new Error("UnloadedChunksError");
          const type = board.get(`${x},${y},${z}`) ?? "minecraft:air";
          if (!excludeTypes.includes(type) && (!includeTypes || includeTypes.includes(type))) found.push({ x, y, z });
        }
      }
    }
    return { getBlockLocationIterator: () => found[Symbol.iterator]() };
  },
  // Script API 2.4.0
  isChunkLoaded(location) {
    return !(options.unloadedZ !== undefined && location.z >= options.unloadedZ);
  },
  setBlockPermutation(location, permutation) {
    if (restricted) throw new Error("Native function [Dimension::setBlockPermutation] does not have required privileges.");
    checkLoaded(location);
    spin(options.costs?.setBlock);
    stats.setBlockCalls++;
    stats.blocksPlaced++;
    board.set(`${location.x},${location.y},${location.z}`, permutation.id);
  },
  get fillBlocks() {
    if (!options.fillBlocks) return undefined;
    return (volume, permutation, { blockFilter } = {}) => {
      stats.fillCalls++;
      if (options.failFills > 0) {
        options.failFills--;
        throw new Error("UnloadedChunksError");
      }
      // 実機 (1.26.71) は、条件つきの置きかえで、ブロックが 1 つも無い 16×16×16 の区画の空気を選ばない (会場の壁や屋根が
      // 抜けた。条件なしなら置く)
      const sections = blockFilter && new Set([...board].filter(([, id]) => id !== "minecraft:air")
        .map(([key]) => key.split(",").map((n) => Math.floor(n / 16)).join(",")));
      const chosen = (key) => {
        const type = board.get(key) ?? "minecraft:air";
        if (sections && type === "minecraft:air" && !sections.has(key.split(",").map((n) => Math.floor(n / 16)).join(","))) return false;
        return !blockFilter?.excludeTypes?.includes(type) && (!blockFilter?.includeTypes || blockFilter.includeTypes.includes(type));
      };
      for (const loc of volume.locations ?? [volume.from, volume.to]) checkLoaded(loc);
      if (volume.locations) {
        stats.listFillCalls++;
        spin((options.costs?.listCall ?? 0) + (options.costs?.listBlock ?? 0) * volume.locations.length);
        for (const loc of volume.locations) {
          stats.blocksPlaced++;
          board.set(`${loc.x},${loc.y},${loc.z}`, permutation.id);
        }
        return { volume };
      }
      const { from, to } = volume;
      const area = (Math.abs(to.x - from.x) + 1) * (Math.abs(to.y - from.y) + 1) * (Math.abs(to.z - from.z) + 1);
      spin((options.costs?.fillCall ?? 0) + (options.costs?.fillBlock ?? 0) * area);
      for (let x = Math.min(from.x, to.x); x <= Math.max(from.x, to.x); x++) {
        for (let y = Math.min(from.y, to.y); y <= Math.max(from.y, to.y); y++) {
          for (let z = Math.min(from.z, to.z); z <= Math.max(from.z, to.z); z++) {
            if (!chosen(`${x},${y},${z}`)) continue;
            stats.blocksPlaced++;
            board.set(`${x},${y},${z}`, permutation.id);
          }
        }
      }
      return { volume };
    };
  },
  runCommand(command) {
    commands.push(command);
    if ((options.failCommands ?? []).some((word) => command.startsWith(word))) throw new Error(`Syntax error: ${command}`);
    // tickingarea add は 100 チャンクを超えると失敗する (実際の Minecraft と同じ制限)
    const m = /^tickingarea add (-?\d+) -?\d+ (-?\d+) (-?\d+) -?\d+ (-?\d+)/.exec(command);
    if (m) {
      const [x0, z0, x1, z1] = m.slice(1).map(Number);
      const chunks = (Math.floor(x1 / 16) - Math.floor(x0 / 16) + 1) * (Math.floor(z1 / 16) - Math.floor(z0 / 16) + 1);
      if (chunks > 100) throw new Error(`too many chunks: ${chunks}`);
    }
    if (command.startsWith("fill ")) {
      const [x0, y0, z0, x1, y1, z1, block] = command.split(" ").slice(1);
      for (let x = +x0; x <= +x1; x++) for (let z = +z0; z <= +z1; z++) board.set(`${x},${y0},${z}`, `minecraft:${block}`);
      stats.commandFills++;
    }
    return { successCount: 1 };
  },
};

// player.camera (Script API 2.6.0 の Camera)。setCamera・clear の呼び出しを calls に残す (撮影用のカメラ film のテスト)
function makeCamera(calls) {
  return {
    setCamera(preset, setOptions) { calls.push({ op: "set", preset, options: setOptions }); },
    clear() { calls.push({ op: "clear" }); },
  };
}

// 立つ位置 (テストで高さの調整を確かめるため書き換えられるようにする)
export const player = {
  typeId: "minecraft:player",
  id: "-1001",
  name: "Steve",
  // PlayerPermissionLevel (0 Visitor・1 Member・2 Operator)。1 人目はワールドを作った人 (オペレーター)
  playerPermissionLevel: 2,
  // 持ち物 (minecraft:inventory)。人ごとに別の入れ物
  getComponent(name) {
    if (name !== "minecraft:inventory") return undefined;
    if (!this.inventory) this.inventory = makeContainer();
    return { container: this.inventory };
  },
  // プレイヤーとして実行したコマンド (stopsound @s など)。commands に "<名前>: <コマンド>" として残す
  runCommand(command) {
    commands.push(`${this.name}: ${command}`);
    stopSoundCommand(this.name, command);
    return { successCount: 1 };
  },
  location: { x: 0, y: 64, z: 100 },
  dimension,
  // 見ている方向 (setup face / wall の確認用。既定は北)
  viewDirection: { x: 0, y: 0, z: -1 },
  getViewDirection() {
    return { ...this.viewDirection };
  },
  // 目の高さ (実際の Minecraft と同じく足元から 1.62 ブロック上)
  getHeadLocation() {
    return { x: this.location.x, y: this.location.y + 1.62, z: this.location.z };
  },
  // 移した先を teleports に残す (客席へ移す。撮影用のカメラの試験は自分で location を変える)
  teleport(location, teleportOptions = {}) {
    if (restricted) throw new Error("Native function [Entity::teleport] does not have required privileges.");
    teleports.push({ player: this.name, location: { ...location }, facing: teleportOptions.facingLocation ?? null });
    Object.assign(this.location, location);
  },
  stopMusic() {},
  playSound(id, soundOptions) {
    sounds.push(id);
    soundStarted(this.name, id);
    soundVolumes.push({ to: "player", id, volume: soundOptions?.volume ?? 1 });
    soundPlaces.push({ to: "player", id, location: soundOptions?.location ?? null });
  },
  dynamicProperties: new Map(),
  getDynamicProperty(key) { return this.dynamicProperties.get(key); },
  setDynamicProperty(key, value) { this.dynamicProperties.set(key, value); },
  sendMessage(message) { messages.push({ to: "player", ...message }); },
};
player.cameraCalls = [];
player.camera = makeCamera(player.cameraCalls);
player.onScreenDisplay = screenDisplayOf(player);

// 2 人目 (複数人の確かめ用)。鳴らした音は "p2:<音の ID>" として sounds に残す。立つ位置は画面から離れた所
export const secondPlayer = {
  ...player,
  id: "-1002",
  name: "Alex",
  // 2 人目は普通のメンバー (テストで変えられる)
  playerPermissionLevel: 1,
  location: { x: 200, y: 64, z: 300 },
  viewDirection: { x: 0, y: 0, z: -1 },
  playSound(id, soundOptions) {
    sounds.push(`p2:${id}`);
    soundStarted(this.name, id);
    soundVolumes.push({ to: "player2", id, volume: soundOptions?.volume ?? 1 });
    soundPlaces.push({ to: "player2", id, location: soundOptions?.location ?? null });
  },
  dynamicProperties: new Map(),
  sendMessage(message) { messages.push({ to: "player2", ...message }); },
};
secondPlayer.cameraCalls = [];
secondPlayer.camera = makeCamera(secondPlayer.cameraCalls);
secondPlayer.onScreenDisplay = screenDisplayOf(secondPlayer);

// TickingAreaManager (Script API 2.6.0)。このパックの枠は maxChunkCount チャンク (実際の値は公開されていないので、
// テストでは options.tickingChunks で変えられる)。1 辺 255 チャンクまで
options.tickingChunks = 1000;
const tickingAreas = new Map(); // 名前 -> チャンク数
const tickingRects = new Map(); // 名前 -> { from, to } (tickingOnly の判定に使う)
function chunkCountOf({ from, to }) {
  const width = Math.abs(Math.floor(to.x / 16) - Math.floor(from.x / 16)) + 1;
  const depth = Math.abs(Math.floor(to.z / 16) - Math.floor(from.z / 16)) + 1;
  return { width, depth, count: width * depth };
}
const tickingAreaManager = {
  get maxChunkCount() { return options.tickingChunks; },
  get chunkCount() { return [...tickingAreas.values()].reduce((a, b) => a + b, 0); },
  hasCapacity(areaOptions) {
    const { width, depth, count } = chunkCountOf(areaOptions);
    return width <= 255 && depth <= 255 && this.chunkCount + count <= this.maxChunkCount;
  },
  createTickingArea(identifier, areaOptions) {
    if (tickingAreas.has(identifier)) throw new Error("TickingAreaError: IdentifierAlreadyExists");
    if (!areaOptions.dimension) throw new Error("dimension is required");
    if (!this.hasCapacity(areaOptions)) throw new Error("TickingAreaError: OverChunkLimit");
    const { from, to } = areaOptions;
    tickingAreas.set(identifier, chunkCountOf(areaOptions).count);
    tickingRects.set(identifier, { from: { ...from }, to: { ...to } });
    commands.push(`tickingarea add ${from.x} ${from.y} ${from.z} ${to.x} ${to.y} ${to.z} ${identifier}`);
    return Promise.resolve();
  },
  getAllTickingAreas() {
    return [...tickingAreas.keys()].map((identifier) => ({ identifier }));
  },
  hasTickingArea(identifier) { return tickingAreas.has(identifier); },
  removeTickingArea(identifier) {
    const name = typeof identifier === "string" ? identifier : identifier.identifier;
    if (!tickingAreas.delete(name)) throw new Error("TickingAreaError: UnknownIdentifier");
    tickingRects.delete(name);
    commands.push(`tickingarea remove ${name}`);
  },
  removeAllTickingAreas() {
    for (const name of [...tickingAreas.keys()]) this.removeTickingArea(name);
  },
};
/** ワールドを開き直したときのように、TickingAreaManager の区画を消す (テスト用)。 */
export function forgetTicking() {
  tickingAreas.clear();
  tickingRects.clear();
}

// スクリーンブロックなどのブロックの状態 ("x,y,z" -> { 状態名: 値 })
export const blockStates = new Map();
const worldEventHandlers = { playerBreakBlock: [], playerPlaceBlock: [], blockExplode: [], worldLoad: [] };

/** その位置のブロック (getBlock の戻り値)。board に無ければ空気。 */
function blockAt(location) {
  const key = `${location.x},${location.y},${location.z}`;
  const typeId = board.get(key) ?? "minecraft:air";
  const states = blockStates.get(key) ?? {};
  return {
    location: { x: location.x, y: location.y, z: location.z },
    typeId,
    isAir: typeId === "minecraft:air",
    dimension,
    permutation: { type: { id: typeId }, getState: (name) => states[name] },
  };
}

// スコアボード: 目的の ID -> Map(参加者の名前 -> 値)。drive の結果の scores に出す
export const scores = new Map();
// 書き込みの履歴 [目的, 参加者, 値] (drive の結果の scoreWrites)
export const scoreWrites = [];
function objectiveOf(id) {
  return {
    id,
    setScore(participant, value) {
      if (restricted) throw new Error("setScore can't be called in restricted-execution mode");
      scores.get(id).set(String(participant), value);
      scoreWrites.push([id, String(participant), value]);
    },
    getScore(participant) { return scores.get(id).get(String(participant)); },
    removeParticipant(participant) {
      if (restricted) throw new Error("removeParticipant can't be called in restricted-execution mode");
      return scores.get(id).delete(String(participant));
    },
  };
}
const scoreboard = {
  getObjective(id) { return scores.has(id) ? objectiveOf(id) : undefined; },
  addObjective(id) {
    if (restricted) throw new Error("addObjective can't be called in restricted-execution mode");
    if (scores.has(id)) throw new Error(`objective ${id} exists`);
    scores.set(id, new Map());
    return objectiveOf(id);
  },
  removeObjective(id) {
    if (restricted) throw new Error("removeObjective can't be called in restricted-execution mode");
    return scores.delete(String(id));
  },
};

export const world = {
  scoreboard,
  get structureManager() {
    return structureManager;
  },
  get tickingAreaManager() {
    return tickingAreaManager;
  },
  afterEvents: {
    itemUse: { subscribe: (handler) => { itemUseHandler = handler; } },
    playerSpawn: { subscribe: (handler) => { playerSpawnHandlers.push(handler); } },
    playerBreakBlock: { subscribe: (handler) => { worldEventHandlers.playerBreakBlock.push(handler); } },
    playerPlaceBlock: { subscribe: (handler) => { worldEventHandlers.playerPlaceBlock.push(handler); } },
    blockExplode: { subscribe: (handler) => { worldEventHandlers.blockExplode.push(handler); } },
    worldLoad: { subscribe: (handler) => { worldEventHandlers.worldLoad.push(handler); } },
  },
  setDefaultSpawnLocation(location) { defaultSpawn.location = { ...location }; },
  getDynamicProperty: (key) => dynamicProperties[key],
  setDynamicProperty: (key, value) => {
    if (restricted) throw new Error("Native function [World::setDynamicProperty] does not have required privileges.");
    dynamicProperties[key] = value;
  },
  getDimension: () => dimension,
  // options.secondPlayer を true にすると 2 人 (2 人目が入った・抜けたは drive_main.mjs の secondPlayer の手順)
  // options.firstPlayerGone: 1 人目がワールドを出た (撮影用のカメラの後片付けの確かめ)
  getAllPlayers: () => [...(options.firstPlayerGone ? [] : [player]), ...(options.secondPlayer ? [secondPlayer] : [])],
  sendMessage: (message) => messages.push(message),
};

// ブロックのカスタムコンポーネント (Script API 2.x の custom components V2)。名前 -> コンポーネントの関数の組
export const blockComponents = new Map();
const blockComponentRegistry = {
  registerCustomComponent(name, component) {
    if (!/^[a-z0-9_]+:[a-z0-9_]+$/.test(name)) throw new Error(`NamespaceNameError: ${name}`);
    if (blockComponents.has(name)) throw Object.assign(new Error(name), { name: "BlockCustomComponentAlreadyRegisteredError" });
    blockComponents.set(name, component);
  },
};

// 独自のコマンド (Script API 2.4.0)。名前 -> { command, callback }。ワールドに入れたパックどうしで 1 つの登録を分け合うので、
// 同じ名前を 2 回登録すると失敗する (CustomCommandErrorReason.AlreadyRegistered。前は黙って上書きしていて、同じ接頭辞の
// アドオン 2 つがぶつかることに気づけなかった)。registerEnum の失敗の形は API の説明に無いので、コマンドと同じと見なす
export const customCommands = new Map();
export const customEnums = new Map();
const alreadyRegistered = (name) => Object.assign(new Error(`${name} is already registered`),
  { name: "CustomCommandError", reason: "AlreadyRegistered" });
const customCommandRegistry = {
  registerCommand(command, callback) {
    if (!/^[a-z0-9_]+:[a-z0-9_]+$/.test(command.name)) throw new Error(`NamespaceNameError: ${command.name}`);
    if (command.name.startsWith("minecraft:")) throw new Error("DisallowedNamespace");
    for (const param of [...(command.mandatoryParameters ?? []), ...(command.optionalParameters ?? [])]) {
      if (param.type === "Enum" && !customEnums.has(param.name)) throw new Error(`unknown enum ${param.name}`);
    }
    if (customCommands.has(command.name)) throw alreadyRegistered(command.name);
    customCommands.set(command.name, { command, callback });
  },
  registerEnum(name, values) {
    if (!/^[a-z0-9_]+:[a-z0-9_]+$/.test(name)) throw new Error(`NamespaceNameError: ${name}`);
    if (customEnums.has(name)) throw alreadyRegistered(name);
    customEnums.set(name, [...values]);
  },
};
const pendingRuns = [];
// 読み取り専用の間 (独自のコマンドの処理の中) かどうか。その間にワールドを変えると、実際の Minecraft と同じく失敗させる
let restricted = false;

export const CommandPermissionLevel = { Any: 0, GameDirectors: 1, Admin: 2, Host: 3, Owner: 4 };
export const CustomCommandParamType = { BlockType: "BlockType", Boolean: "Boolean", EntitySelector: "EntitySelector",
  EntityType: "EntityType", Enum: "Enum", Float: "Float", Integer: "Integer", ItemType: "ItemType", Location: "Location",
  PlayerSelector: "PlayerSelector", String: "String" };
export const CustomCommandStatus = { Success: 0, Failure: 1 };

export const system = {
  afterEvents: { scriptEventReceive: { subscribe: (handler) => { scriptEventHandler = handler; } } },
  // startup は main.js を読み込んだ直後に 1 回だけ呼ぶ (実際の Minecraft でもワールドを読み込む前)
  beforeEvents: { startup: { subscribe: (handler) => { handler({ customCommandRegistry, blockComponentRegistry }); } } },
  run(callback) {
    pendingRuns.push(callback);
    return pendingRuns.length;
  },
  runInterval(callback) {
    intervals.push(callback);
    return intervals.length;
  },
  clearRun(id) {
    // 番号は intervals の位置 + 1。消した所は null にして、ほかの番号をずらさない
    if (intervals[id - 1]) {
      intervals[id - 1] = null;
      stats.clearedRuns = (stats.clearedRuns ?? 0) + 1;
    }
    const timeout = timeouts.findIndex((t) => t.id === id);
    if (timeout >= 0) timeouts.splice(timeout, 1);
  },
  runTimeout(callback, ticks = 1) {
    const id = 100000 + ++timeoutCount;
    timeouts.push({ id, at: currentTick + Math.max(1, ticks), callback });
    return id;
  },
  get currentTick() {
    return currentTick;
  },
  runJob(generator) {
    jobs.set(++nextJobId, generator);
    return nextJobId;
  },
  // 実際の Minecraft と同じく、送ったものは自分のスクリプトにも次の tick に届く
  sendScriptEvent(id, message) {
    if (!/^[a-z0-9_]+:[a-z0-9_]+$/.test(id) || id.startsWith("minecraft:")) throw new Error(`NamespaceNameError: ${id}`);
    if (typeof message !== "string" || message.length > 2048) throw new Error("InvalidArgumentError: message");
    scriptEvents.push([currentTick, id, message]);
    pendingRuns.push(() => scriptEventHandler?.({ id, message, sourceType: "Server" }));
  },
  clearJob(id) {
    jobs.delete(id);
  },
};

export const BlockPermutation = {
  resolve(id) {
    if (options.unknownBlocks?.includes(id)) throw new Error(`Failed to resolve block "${id}".`);
    return { id };
  },
};

/** 粒に渡す変数 (MolangVariableMap)。variables に残す。 */
export class MolangVariableMap {
  constructor() {
    this.variables = {};
  }
  setColorRGB(name, { red, green, blue }) {
    if (![red, green, blue].every((v) => v >= 0 && v <= 1)) throw new Error("ArgumentOutOfBoundsError");
    this.variables[name] = [red, green, blue];
  }
  setFloat(name, value) {
    this.variables[name] = value;
  }
}

export class ListBlockVolume {
  constructor(locations) {
    this.locations = locations.map((loc) => ({ ...loc }));
  }
}

const structures = new Map();
const structureManager = {
  createEmpty(id, size) {
    const blocks = new Map();
    const structure = { id, size, setBlockPermutation: (loc, perm) => blocks.set(`${loc.x},${loc.y},${loc.z}`, perm) };
    structures.set(id, { structure, blocks });
    return structure;
  },
  delete(id) {
    return structures.delete(id);
  },
  place(id, _dimension, location) {
    const entry = structures.get(typeof id === "string" ? id : id.id);
    if (!entry) throw new Error(`no structure ${id}`);
    stats.structurePlaces++;
    for (const [key, perm] of entry.blocks) {
      const [x, y, z] = key.split(",").map(Number);
      board.set(`${location.x + x},${location.y + y},${location.z + z}`, perm.id);
    }
  },
};

export class BlockVolume {
  constructor(from, to) {
    this.from = { ...from };
    this.to = { ...to };
  }
}

export function getAnchor(key) {
  return dynamicProperties[key];
}

// --- テスト用の操作 ---
export function fireScriptEvent(id, message = "") {
  scriptEventHandler({ id, message, sourceEntity: player });
}

/** プレイヤーが独自のコマンドを実行する (/badapple:setup face など)。登録されていなければ例外。結果を返す。 */
/** コマンドブロックなど、決めた origin から独自のコマンドを実行する (/badapple:screen near play をブロックから)。 */
/**
 * ゲームと同じく引数を確かめ、型にした値を返す。登録した引数より多い語・省いた必須の引数は構文エラー。
 * Integer・Float は数にして渡す。Enum は登録した語だけ。String は 1 語で、数だけの語 (1・1.5・-5) と #・% などの記号で
 * 始まる語は構文エラー (実機 1.26.65、2026-11-30。10s・s1 は通る)。空白を含む語は引用符で囲んだものとして通す。
 */
function parseArguments(entry, name, args) {
  const mandatory = entry.command.mandatoryParameters ?? [];
  const params = [...mandatory, ...(entry.command.optionalParameters ?? [])];
  if (args.length > params.length) throw new Error(`Syntax error: unexpected "${args[params.length]}" in /${name}`);
  if (args.length < mandatory.length) throw new Error(`Syntax error: missing <${mandatory[args.length].name}> in /${name}`);
  return args.map((arg, i) => {
    const param = params[i];
    const text = String(arg);
    const bad = () => new Error(`Syntax error: "${text}" is not valid for <${param.name}> in /${name}`);
    if (param.type === "Integer") {
      if (!/^-?\d+$/.test(text)) throw bad();
      return Number(text);
    }
    if (param.type === "Float") {
      if (!/^-?\d+(\.\d+)?$/.test(text)) throw bad();
      return Number(text);
    }
    if (param.type === "Enum") {
      if (!(customEnums.get(param.name) ?? []).includes(text)) throw bad();
      return text;
    }
    if (param.type === "String" && !/\s/.test(text)) {
      if (/^[^A-Za-z0-9_]/.test(text) || (/^\d/.test(text) && !/^\d+[A-Za-z_]\w*$/.test(text))) throw bad();
    }
    return arg;
  });
}

export function runCustomCommandFrom(origin, name, ...args) {
  const entry = customCommands.get(name);
  if (!entry) throw new Error(`unknown command /${name}`);
  const values = parseArguments(entry, name, args);
  restricted = true;
  try {
    return entry.callback(origin, ...values);
  } finally {
    restricted = false;
  }
}

export function runCustomCommand(name, ...args) {
  const entry = customCommands.get(name);
  if (!entry) throw new Error(`unknown command /${name}`);
  const values = parseArguments(entry, name, args);
  restricted = true;
  try {
    return entry.callback({ sourceEntity: player, sourceType: "Entity" }, ...values);
  } finally {
    restricted = false;
  }
}

export function useItem(typeId, who = player) {
  itemUseHandler({ itemStack: { typeId }, source: who });
}

let tickStart = null;
export function tick() {
  currentTick++;
  if (options.costs) {
    // 1 tick は 50 ミリ秒。前の tick が長引いたら、その分だけ遅れる
    Date.now();
    clock = Math.max(clock, (tickStart ?? clock) + 50);
    tickStart = clock;
  }
  for (const callback of pendingRuns.splice(0)) callback();
  for (const t of timeouts.filter((t) => t.at <= currentTick)) {
    timeouts.splice(timeouts.indexOf(t), 1);
    t.callback();
  }
  for (const callback of intervals) if (callback) callback();
  for (const [id, generator] of [...jobs]) {
    for (let i = 0; i < 8; i++) {
      if (generator.next().done) {
        jobs.delete(id);
        break;
      }
    }
  }
}

// --- スクリーンブロックのテスト用の操作 ---

function componentOf(typeId) {
  // ブロックの定義 (BP/blocks/video_screen.json・projector.json) と同じく、<接頭辞>:video_screen と <接頭辞>:projector は
  // <接頭辞>:screen_controller を持つ
  const match = /^([a-z0-9_]+):(?:video_screen|projector)$/.exec(typeId);
  return match ? blockComponents.get(`${match[1]}:screen_controller`) : undefined;
}

/** プレイヤーがブロックを置いたように、board に置いて onPlace を送る。facing は置いた人が見ていた方向。 */
export function placeBlock(location, typeId, facing = "north", who = player) {
  const key = `${location.x},${location.y},${location.z}`;
  board.set(key, typeId);
  blockStates.set(key, { "minecraft:cardinal_direction": facing });
  componentOf(typeId)?.onPlace?.({ block: blockAt(location), dimension, previousBlock: { type: { id: "minecraft:air" } } }, { params: {} });
  // ワールドのイベント (置いた人が分かる)。who が null なら送らない (コマンドなどで置いたとき)
  if (who) for (const handler of worldEventHandlers.playerPlaceBlock) handler({ block: blockAt(location), dimension, player: who });
}

/** プレイヤーがブロックを使う (右クリック)。 */
export function interactBlock(location, who = player) {
  const block = blockAt(location);
  componentOf(block.typeId)?.onPlayerInteract?.({ block, dimension, player: who, face: "Up" }, { params: {} });
}

/** レッドストーンの信号が変わった (minecraft:redstone_consumer のあるブロックに onRedstoneUpdate を送る)。 */
export function powerBlock(location, powerLevel, previousPowerLevel) {
  const block = blockAt(location);
  componentOf(block.typeId)?.onRedstoneUpdate?.({ block, dimension, powerLevel, previousPowerLevel }, { params: {} });
}

/** プレイヤーがブロックを壊す (onPlayerBreak と world.afterEvents.playerBreakBlock の両方)。 */
export function breakBlock(location, who = player) {
  const key = `${location.x},${location.y},${location.z}`;
  const typeId = board.get(key) ?? "minecraft:air";
  board.delete(key);
  blockStates.delete(key);
  const event = { block: blockAt(location), dimension, player: who, brokenBlockPermutation: { type: { id: typeId } } };
  componentOf(typeId)?.onPlayerBreak?.(event, { params: {} });
  for (const handler of worldEventHandlers.playerBreakBlock) handler(event);
}

/** 爆発でブロックが消える (コンポーネントの onBreak は送らず、world.afterEvents.blockExplode だけ)。 */
export function explodeBlock(location) {
  const key = `${location.x},${location.y},${location.z}`;
  const typeId = board.get(key) ?? "minecraft:air";
  board.delete(key);
  blockStates.delete(key);
  for (const handler of worldEventHandlers.blockExplode) {
    handler({ block: blockAt(location), dimension, explodedBlockPermutation: { type: { id: typeId } } });
  }
}

/** /setblock のように、イベントを送らずにブロックを置き換える。 */
export function setBlockSilently(location, typeId) {
  const key = `${location.x},${location.y},${location.z}`;
  if (typeId === "minecraft:air") board.delete(key);
  else board.set(key, typeId);
  blockStates.delete(key);
}

/** ワールドを読み込んだ (worldLoad)。 */
export function fireWorldLoad() {
  for (const handler of worldEventHandlers.worldLoad) handler({});
}

/** ワールドの動的プロパティ (テストが保存の内容を見る)。 */
export function getDynamicProperties() {
  return { ...dynamicProperties };
}

/** 動いているタイマー (runInterval) の数。 */
export function activeIntervals() {
  return intervals.filter(Boolean).length;
}

/**
 * スクリプトを読み込み直したとき (ワールドを開き直したとき) のように、タイマー・ジョブ・イベントの登録・
 * コンポーネント・コマンドを消す。ワールドのブロック・動的プロパティ・常時読み込みの区画は残す。
 */
export function restartScripts() {
  intervals.length = 0;
  jobs.clear();
  pendingRuns.length = 0;
  timeouts.length = 0;
  scriptEventHandler = null;
  itemUseHandler = null;
  playerSpawnHandlers.length = 0;
  for (const list of Object.values(worldEventHandlers)) list.length = 0;
  blockComponents.clear();
  customCommands.clear();
  customEnums.clear();
}
