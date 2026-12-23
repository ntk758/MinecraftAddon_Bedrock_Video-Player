/**
 * 会場 (stage_builder.js): スクリーンのまわりに映画館かライブの舞台を建て、動画を再生して、客席へ移す。
 * /<接頭辞>:stage cinema|live [動画の ID] と、ワールドのファイル (mcworld.py が動画の一覧に足す WORLD_STAGE) に最初に
 * 入ったときに使う。ブロックモード (main.js) と画像モード (image_mode/image_screens.js) が、同じものを使う。
 * 建てる範囲が空気だけのときに限る (建物も地形も変えない)。建てている間に置かれたブロックは残し、途中で止まったら、置いた分を
 * 空気に戻す。建て終わったブロックは覚えない (片付けは自分でする)。
 *
 * host (モードごとの違い):
 *   namespace           コマンドの接頭辞 (保存の鍵にも使う)
 *   screenBlockId       スクリーンブロックの ID
 *   manager             ScreenManager
 *   rendererType        作るスクリーンの描画方式
 *   worldStage          最初に入ったときに建てる会場 ("cinema" か "live"。無ければ建てない)
 *   facingOf(player)    見ている方 (0 北・1 東・2 南・3 西)
 *   notify(player, key, ...args)   知らせ
 *   tell(player, result)           スクリーンの操作の失敗の知らせ
 *   choose(mediaId, player)        流す動画 { id, width, scale } (width は会場を合わせる画面の幅)。流せなければ理由を知らせて null
 *   layout({ facing, position }, video)  画面のかかる範囲 { box } か { error, detail }
 *   otherBoxes(dimensionId)        重ねてはいけない、ほかの画面の範囲
 *   numberOf(screenId)             知らせに出すスクリーンの番号
 */
import { world, system, BlockPermutation, BlockVolume } from "@minecraft/server";
import { boxContains, boxesIntersect } from "./screen_system.js";
import { STAGE_KINDS, splitBox, stagePlan, stagePosition } from "./stage_builder.js";
import { addTickingAreas, boxIsLoaded, isAirBlock, removeTickingAreasNamed, scanVenueArea } from "./world_area.js";

const TICKING_NAME = "bvp_stage";
const FACING_NAMES = ["north", "east", "south", "west"];
// 建てる範囲が読み込まれるのを待つ長さ (tick)
const LOAD_WAIT_TICKS = 200;
// 会場を置くとき、ここまで置いたら次へ譲る (ブロックの数。箱 1 個はブロック FILL_COST 個分の手間と数える)
const FILL_YIELD = 4096;
const FILL_COST = 128;
const AIR = "minecraft:air";
const LIGHT = "minecraft:light_block";
// 建てている間だけ作るスコアボードの目標。ブロックモードと画像モードは別のパックで、変数では互いに分からないため
const BUILDING_OBJECTIVE = "bvp_stage_building";

const volumeOf = (box) => new BlockVolume({ x: box.x0, y: box.y0, z: box.z0 }, { x: box.x1, y: box.y1, z: box.z1 });

/** box の中の、会場が置いたのではないブロックの場所。placed は会場が置いた箱 ({ x0…z1, block })。種類が同じでも場所で見分ける。 */
function othersIn(dimension, box, placed) {
  const volume = volumeOf(box);
  if (!dimension.containsBlock(volume, { excludeTypes: [AIR] })) return [];
  const here = placed.filter((part) => part.block !== AIR && boxesIntersect(part, box));
  const types = [...new Set(here.map((part) => part.block))];
  const others = [...dimension.getBlocks(volume, { excludeTypes: [AIR, ...types] }).getBlockLocationIterator()];
  for (const type of types) {
    const parts = here.filter((part) => part.block === type);
    for (const at of dimension.getBlocks(volume, { includeTypes: [type] }).getBlockLocationIterator()) {
      if (!parts.some((part) => boxContains(part, at))) others.push(at);
    }
  }
  return others;
}

/** 箱を、others の場所を残して埋める。others があれば、箱を半分ずつに分けてよける。before(箱) は、埋める箱ごとに、埋める前に呼ぶ。 */
function fillAround(dimension, box, permutation, others, before = () => {}) {
  if (others.length === 0) {
    before(box);
    // blockFilter は使わない。実機 (1.26.71) では、まだブロックの無い 16×16×16 の区画の空気が選ばれず、壁や屋根が抜けた
    dimension.fillBlocks(volumeOf(box), permutation);
    return;
  }
  const cells = (box.x1 - box.x0 + 1) * (box.y1 - box.y0 + 1) * (box.z1 - box.z0 + 1);
  if (cells === 1) return;
  for (const half of splitBox(box, Math.ceil(cells / 2))) {
    fillAround(dimension, half, permutation, others.filter((at) => boxContains(half, at)), before);
  }
}

/** 箱を順に置く (ジェネレータ)。fill(箱) は 1 個を置く関数。飾りは小さい箱が何千個もあるので、何個かまとめて置いてから次へ譲る。 */
function* placeBoxes(boxes, fill) {
  let work = 0;
  for (const box of boxes) {
    fill(box);
    work += FILL_COST + (box.x1 - box.x0 + 1) * (box.y1 - box.y0 + 1) * (box.z1 - box.z0 + 1);
    if (work < FILL_YIELD) continue;
    work = 0;
    yield;
  }
}

function feetOf(player) {
  const at = player.location;
  return { x: Math.floor(at.x), y: Math.floor(at.y), z: Math.floor(at.z) };
}

export class StageRunner {
  constructor(host) {
    this.host = host;
    this.worldKey = `${host.namespace}:world_stage`;
    // 建てている途中でワールドを閉じると、印だけが残る。読み込んだときは、だれも建てていない
    world.afterEvents.worldLoad?.subscribe(() => this.setBuilding(false));
  }

  /** どれかのアドオンが会場を建てている間は真。 */
  get building() {
    return Boolean(world.scoreboard.getObjective(BUILDING_OBJECTIVE));
  }

  setBuilding(on) {
    if (on === this.building) return;
    if (on) world.scoreboard.addObjective(BUILDING_OBJECTIVE);
    else world.scoreboard.removeObjective(BUILDING_OBJECTIVE);
  }

  /** /<接頭辞>:stage の本体。 */
  command(message, player) {
    const [kind, mediaId] = String(message ?? "").trim().split(/\s+/);
    if (!STAGE_KINDS.includes(kind)) {
      this.host.notify(player, "stage.usage", `${this.host.namespace}:`);
      return;
    }
    this.build(kind, player, { mediaId, feet: feetOf(player), facing: this.host.facingOf(player) });
  }

  /** ワールドのファイルに入れたアドオンなら、最初の 1 回だけ会場を建てる。 */
  firstVisit(player) {
    const kind = this.host.worldStage;
    if (!STAGE_KINDS.includes(kind) || world.getDynamicProperty(this.worldKey)) return;
    const feet = feetOf(player);
    try {
      // 入った直後はまだ落ちている途中のことがあるので、地面の高さから決める
      feet.y = player.dimension.getTopmostBlock(feet).location.y + 1;
    } catch (e) { /* 読み込まれていなければ、立っている高さから */ }
    this.build(kind, player, {
      feet, facing: 0,
      built: (viewer) => {
        world.setDynamicProperty(this.worldKey, true);
        world.setDefaultSpawnLocation(viewer);
      },
    });
  }

  /** 会場を建てる。建てられなければ理由を player に知らせ、何も置かない。 */
  build(kind, player, { mediaId, feet, facing, built = null }) {
    const { host } = this;
    if (this.building) {
      host.notify(player, "stage.busy");
      return;
    }
    const video = host.choose(mediaId, player);
    if (!video) return;
    const { dimension } = player;
    const position = stagePosition(kind, video.width, feet, facing);
    const layout = host.layout({ facing, position }, video);
    if (layout.error) {
      host.tell(player, { ok: false, reason: layout.error, detail: layout.detail ?? [] });
      return;
    }
    const plan = stagePlan(kind, { facing, position, box: layout.box });
    const { bounds } = plan;
    const range = dimension.heightRange;
    if (range && (bounds.y1 >= range.max || bounds.y0 < range.min)) {
      host.notify(player, "stage.too_tall", bounds.y1 - bounds.y0 + 1);
      return;
    }
    if (host.manager.findOverlap(dimension.id, bounds) || host.otherBoxes(dimension.id).some((box) => boxesIntersect(box, bounds))) {
      host.notify(player, "stage.overlaps");
      return;
    }
    this.setBuilding(true);
    host.notify(player, "stage.building");
    const { added, needed } = addTickingAreas(dimension, bounds, bounds.y0, bounds.y1, TICKING_NAME);
    if (added < needed) host.notify(player, "stage.partial", added, needed);
    system.runJob(this.place({ player, plan, dimension, position, facing, video, built }));
  }

  /** 空いているかを調べてから、部品を順に置く (ジェネレータ)。 */
  * place(job) {
    const { player, plan, dimension, position, facing } = job;
    const placed = [];
    let finished = false;
    try {
      yield* this.waitUntilLoaded(dimension, plan.bounds);
      const problem = yield* scanVenueArea(dimension, plan.bounds);
      if (problem) {
        this.host.notify(player, `stage.${problem.reason}`, ...problem.detail);
        return;
      }
      // 置き始める前に全部調べる (このゲームに無いブロックがあっても、途中までの会場を残さない)
      const permutations = plan.parts.map((part) => BlockPermutation.resolve(part.block, part.states));
      const screen = BlockPermutation.resolve(this.host.screenBlockId, { "minecraft:cardinal_direction": FACING_NAMES[facing] });
      const boxes = plan.parts.flatMap((part, i) => splitBox(part)
        .map((box) => ({ ...box, block: part.block, permutation: permutations[i] })));
      // 空いているかを調べた後に置かれたブロックは残す。部品は重なるので、空気と、会場が先に置いたブロックだけを置き換える
      const lights = [];
      yield* placeBoxes(boxes, (box) => {
        // 見えない光は、空気と光の所にだけ置く (壁や柱に重なった所を置き換えると、穴が空く)
        const light = box.block.startsWith(LIGHT);
        const others = othersIn(dimension, box, light ? lights : placed);
        fillAround(dimension, box, box.permutation, others, (part) => {
          const filled = { ...part, block: box.block };
          placed.push(filled);
          if (light) lights.push(filled);
        });
      });
      // 会場の部品は、スクリーンブロックの所には置かない (stage_builder.js)
      if (!isAirBlock(dimension.getBlock(position))) {
        this.host.notify(player, "stage.blocked", position.x, position.y, position.z, 1);
        yield* this.takeAway(job, placed);
        return;
      }
      dimension.setBlockPermutation(position, screen);
      finished = true;
    } catch (e) {
      console.warn(`[${this.host.namespace}] the venue was not finished: ${e}`);
      this.host.notify(player, "stage.failed", String(e));
      yield* this.takeAway(job, placed);
    } finally {
      this.setBuilding(false);
      if (finished) system.run(() => this.open(job));
      else removeTickingAreasNamed(`${TICKING_NAME}_`);
    }
  }

  /** 範囲が読み込まれるのを LOAD_WAIT_TICKS まで待つ (ジェネレータ)。 */
  * waitUntilLoaded(dimension, bounds) {
    const until = system.currentTick + LOAD_WAIT_TICKS;
    while (!boxIsLoaded(dimension, bounds) && system.currentTick < until) yield;
  }

  /** 途中で止まった会場の、置いた箱を空気に戻す (ジェネレータ)。ほかの人が置いたブロックは残す。戻せない所があれば知らせる。 */
  * takeAway({ player, plan, dimension }, placed) {
    const air = BlockPermutation.resolve(AIR);
    let left = placed;
    // 1 回目に戻せなかった所 (読み込みから外れた所など) は、読み込まれるのを待って、もう 1 回だけ試す
    for (let round = 0; round < 2 && left.length > 0; round++) {
      if (round > 0) yield* this.waitUntilLoaded(dimension, plan.bounds);
      const failed = [];
      yield* placeBoxes(left, (box) => {
        try {
          fillAround(dimension, box, air, othersIn(dimension, box, placed));
        } catch (e) {
          failed.push(box);
        }
      });
      left = failed;
    }
    if (left.length === 0) return;
    const least = (key) => Math.min(...left.map((box) => box[key]));
    const most = (key) => Math.max(...left.map((box) => box[key]));
    this.host.notify(player, "stage.left_over", least("x0"), least("y0"), least("z0"), most("x1"), most("y1"), most("z1"));
  }

  /** 建て終わった会場のスクリーンに動画を選んで再生し、見る人を客席へ移す。 */
  async open({ player, plan, dimension, position, facing, video, built }) {
    const { host } = this;
    const { manager } = host;
    try {
      const created = manager.create({ dimensionId: dimension.id, position, facing, rendererType: host.rendererType });
      if (!created.ok) {
        host.tell(player, created);
        return;
      }
      const { screenId } = created.session;
      manager.setOwner(screenId, player.id, player.name);
      manager.setEffect(screenId, "ambient", true);
      const ready = await manager.setMedia(screenId, video.id, { scale: video.scale });
      const { x, y, z } = plan.viewer;
      built?.({ x, y, z });
      player.teleport({ x: x + 0.5, y, z: z + 0.5 }, { dimension, facingLocation: plan.lookAt });
      const played = ready.ok ? manager.play(screenId) : ready;
      if (played.ok) host.notify(player, "stage.done", host.numberOf(screenId));
      else host.tell(player, played);
    } catch (e) {
      console.warn(`[${host.namespace}] the venue could not be opened: ${e}`);
    } finally {
      removeTickingAreasNamed(`${TICKING_NAME}_`);
    }
  }
}
