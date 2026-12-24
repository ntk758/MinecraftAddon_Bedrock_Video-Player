// main.js をモックの Minecraft 上で、手順 (JSON) どおりに操作して結果を標準出力へ書く (tests/test_playback_control.py から実行)。
// 使い方: node drive_main.mjs '<手順の JSON 配列>'
//   {"event": "badapple:setup", "message": "..."}   /scriptevent を送る
//   {"tick": 10}                                      10 tick 進める
//   {"until": "bvp.playback_finished"}                そのメッセージが出るまで tick を進める (最大 20000)
//   {"settle": 3}                                     ブロックを置く呼び出しが 3 tick 続けて無くなるまで tick を進める
//   {"ui": [{"selection": 0}, {"formValues": [6]}]}   リモコン (コンパス) を使い、開いたフォームへ順に応答する
//   {"failZ": 92} / {"failZ": null}                   z がその値以上のマスへの設置を失敗させる / 元に戻す
//   {"unloadedZ": 92} / {"unloadedZ": null}           z がその値以上のチャンクを読み込まれていないことにする / 戻す
//   {"tickingOnly": true}                             常時読み込みの区画とプレイヤーの近くだけを読み込まれていることにする
//   {"y": 318} / {"x": 5, "z": 100}                   プレイヤーの立つ位置を変える
//   {"view": {"x": 1, "z": 0}}                        プレイヤーの見ている方向を変える
//   {"snap": "名前"}                                  いま選ばれている動画の盤面 (各マスのブロック) を記録する
//   {"world": "名前"}                                 ワールドに置かれたブロックをすべて記録する (だまし絵の舞台は snap の範囲に収まらない)
//   {"mark": "名前"}                                  いま数えている projectToStage の呼び出し回数を記録する (marks)
//   {"command": "badapple:screen", "args": ["near", "stop"], "fromBlock": {"x": 0, "y": 64, "z": 95}}  コマンドブロックから
//   {"command": "badapple:setup", "args": ["face"]}   独自のコマンド (/badapple:setup face) を実行する (処理は次の tick)
//   {"spawn": true}                                   プレイヤーがワールドに入る (playerSpawn、initialSpawn)
//   {"secondPlayer": "join"} / {"secondPlayer": "leave"}  2 人目が入る (playerSpawn) / 抜ける
//   {"p2At": {"x": 0, "z": 120}}                    2 人目の立つ位置を変える
//   {"command": "badapple:myvolume", "args": [50], "by": 2}  2 人目が独自のコマンドを打つ
//   {"dimensionId": "minecraft:nether"}             1 人目が別のディメンションへ行ったことにする
//   {"heightRange": {"min": 60, "max": 70}}         ディメンションの世界の高さを変える (高さの足りない場所の確かめ)
//   {"firstPlayerGone": true}                       1 人目がワールドを出たことにする (getAllPlayers から外す)
//   {"forgetTicking": true}                           ワールドを開き直したときのように、常時読み込みの区画を消す
// スクリーンブロック (Promise を待つ手順は、tick のたびにマイクロタスクも進める):
//   {"run": 10}                                       10 tick 進める (tick ごとに Promise の続きも進める)
//   {"runUntil": "bvp.screen.ready", "max": 400, "count": 2}  そのメッセージが count 回出るまで run する
//   {"tickMark": "名前"}                              いまの tick の数を記録する
//   {"placeScreen": {"x": 0, "y": 64, "z": 90}, "facing": "north"}  スクリーンブロックを置く (onPlace)
//   {"placeProjector": {"x": 0, "y": 64, "z": 100}, "facing": "north"}  プロジェクターを置く (使う・壊すは useScreen・breakScreen)
//   {"useScreen": {"x": 0, "y": 64, "z": 90}, "ui": [...]}  スクリーンブロックを使い、開いたフォームへ順に応答する
//   {"breakScreen": {...}} / {"explode": {...}}       プレイヤーが壊す / 爆発で消える
//   {"setBlock": {"x": 0, "y": 65, "z": 90, "id": "minecraft:stone"}}  イベントを送らずにブロックを置く (建物の代わり)
//   {"restart": true}                                 スクリプトを読み込み直す (ワールドを開き直したとき。ブロックと保存は残る)
//   {"worldLoad": true}                               worldLoad を送る
//   {"dp": "名前"} / {"intervals": "名前"}             動的プロパティ / 動いているタイマーの数を記録する
//   {"setDp": {"鍵": "値"}}                           ワールドの動的プロパティを書く (壊れた保存の確かめ)
//   {"power": {"x": 0, "y": 64, "z": 90}, "level": 15, "previous": 0}  レッドストーンの信号が変わる
//   {"objective": "名前"}                             スコアボードの目標を足す (ほかのアドオンが足したことにする)
//   {"listen": "名前"}                                いま鳴っている音と、テストが main.js に足した __positions() を記録する (listens)
//   {"objectives": "名前"}                            いまあるスコアボードの目標の名前を記録する (objectives)
//   {"clock": 100}                                    これからの 1 tick を 100 ミリ秒にする (Date.now を進める。null で本物に戻す)
//   {"memoryTier": 1, "by": 2}                        端末の段階 (clientSystemInfo.memoryTier) を決める
import {
  board, commands, customCommands, customEnums, fireScriptEvent, forgetTicking, forms, getAnchor, messages, options, player,
  runCustomCommand, sounds, spawnPlayer, stats, tick as mockTick, uiResponses, useItem,
  // スクリーンブロックの手順 (テストが上の行を書き換えて名前を足すので、上の並びは変えない)
  activeIntervals, breakBlock, explodeBlock, fireWorldLoad, getDynamicProperties, interactBlock, placeBlock, restartScripts,
  secondPlayer, setBlockSilently, world,
} from "@minecraft/server";

import { actionBars, dimension, droppedItems, particles, runCustomCommandFrom, scoreWrites, scores } from "@minecraft/server";
import { playingSounds, soundVolumes } from "@minecraft/server";
const listens = {};
import { defaultSpawn, powerBlock, scriptEvents, soundPlaces, teleports, world as mockWorld } from "@minecraft/server";

const steps = JSON.parse(process.argv[2]);
const objectiveLists = {};
// console.warn (Content Log に出る警告) を残す。標準出力は結果の JSON だけにする
const warnings = [];
console.warn = (...args) => warnings.push(args.map(String).join(" "));
// console.log (Content Log の Info。trace の「stats」の行など) も残す。標準出力に混ぜない
const logs = [];
console.log = (...args) => logs.push(args.map(String).join(" "));
let ticks = 0;
// {"clock": n} の間の時刻。tick の中では進まない (時間の予算で途中から次の tick に回ることが無く、結果がいつも同じになる)
const realNow = Date.now;
let fakeNow = null;
let msPerTick = 0;
Date.now = () => fakeNow ?? realNow();
function tick() {
  ticks++;
  if (fakeNow !== null) fakeNow += msPerTick;
  mockTick();
}
await import("./main.js");
const { VIDEOS } = await import("./videos.js");

const snaps = [];
const marks = {};
function snap(label, videoId) {
  const video = VIDEOS[videoId];
  const anchor = getAnchor("badapple:anchor");
  const volume = video.layout === "volume" || video.layout === "heightfield";
  const cells = video.width * video.height * (volume ? video.depth : 1);
  const cellsOut = [];
  for (let p = 0; p < cells; p++) {
    const x = anchor.x + (p % video.width);
    const row = Math.floor(p / video.width);
    const y = volume ? anchor.y + (video.height - 1 - (row % video.height)) : anchor.y;
    const z = volume ? anchor.z + Math.floor(row / video.height) : anchor.z + row;
    cellsOut.push(board.get(`${x},${y},${z}`) ?? null);
  }
  snaps.push({ label, anchor, board: cellsOut });
}

const worlds = [];
const errors = [];
const commandResults = [];
const dps = {};
const tickMarks = {};
const intervalCounts = {};
let restarts = 0;
/** Promise の続き (フォームの応答・画面の用意の後の再生など) を進める。 */
async function flush() {
  for (let i = 0; i < 20; i++) await Promise.resolve();
}
async function run(n) {
  for (let i = 0; i < n; i++) {
    tick();
    await flush();
  }
}
const SCREEN_BLOCK = "badapple:video_screen";
for (const step of steps) {
  try {
    if (step.event || step.command) {
      // setup は既定で置く前の確認 (枠とフォーム) を出す。これまでのテストは確認なしで置く (now) 前提なので now を足す。
      //   preview: true の手順は確認を出し、ui に積んだ応答 (0 ここに置く・1 回す・2 やめる) で答える
      const isSetup = (step.event ?? step.command).endsWith(":setup");
      if (step.ui) uiResponses.push(...step.ui);
      if (step.event) {
        const message = isSetup && !step.preview ? `${step.message ?? ""} now`.trim() : step.message ?? "";
        fireScriptEvent(step.event, message);
      } else {
        const args = [...(step.args ?? [])];
        if (isSetup && !step.preview) args.push("now");
        // fromBlock: コマンドブロック (その位置、1 人目と同じディメンション) から打つ
        if (step.fromBlock) {
          commandResults.push(runCustomCommandFrom({ sourceType: "Block", sourceBlock: { location: step.fromBlock, dimension: player.dimension } },
            step.command, ...args));
        } else if (step.by === 2) {
          commandResults.push(runCustomCommandFrom({ sourceType: "Entity", sourceEntity: secondPlayer }, step.command, ...args));
        } else commandResults.push(runCustomCommand(step.command, ...args));
      }
      if (step.preview) for (let i = 0; i < 10; i++) await Promise.resolve();
    }
    else if (step.forgetTicking) forgetTicking();
    else if (step.run) await run(step.run);
    else if (step.runUntil) {
      // count: そのメッセージがこの数だけ出るまで (既定 1)
      const seen = () => messages.filter((m) => JSON.stringify(m).includes(step.runUntil)).length;
      for (let n = 0; n < (step.max ?? 2000) && seen() < (step.count ?? 1); n++) await run(1);
    } else if (step.tickMark) tickMarks[step.tickMark] = ticks; else if (step.placeScreen) {
      placeBlock(step.placeScreen, SCREEN_BLOCK, step.facing ?? "north", step.by === 2 ? secondPlayer : player);
      await run(1);
    } else if (step.placeProjector) {
      placeBlock(step.placeProjector, "badapple:projector", step.facing ?? "north", step.by === 2 ? secondPlayer : player);
      await run(1);
    } else if (step.useScreen) {
      uiResponses.push(...(step.ui ?? []));
      interactBlock(step.useScreen, step.by === 2 ? secondPlayer : player);
      await run(step.wait ?? 3);
    } else if (step.breakScreen) {
      breakBlock(step.breakScreen);
      await run(1);
    } else if (step.explode) {
      explodeBlock(step.explode);
      await run(1);
    } else if (step.power) {
      powerBlock(step.power, step.level, step.previous ?? 0);
      await run(1);
    } else if ("clock" in step) {
      fakeNow = step.clock === null ? null : fakeNow ?? realNow();
      msPerTick = step.clock ?? 0;
    } else if ("memoryTier" in step) {
      (step.by === 2 ? secondPlayer : player).clientSystemInfo = { memoryTier: step.memoryTier };
    } else if (step.setBlock) setBlockSilently(step.setBlock, step.setBlock.id);
    else if (step.restart) {
      restartScripts();
      restarts++;
      await import(`./main.js?restart=${restarts}`);
    } else if (step.worldLoad) fireWorldLoad();
    else if (step.setDp) for (const [key, value] of Object.entries(step.setDp)) world.setDynamicProperty(key, value);
    else if (step.dp) dps[step.dp] = getDynamicProperties();
    else if (step.intervals) intervalCounts[step.intervals] = activeIntervals();
    else if (step.listen) listens[step.listen] = { sounds: playingSounds(), positions: globalThis.__positions?.() ?? null };
    else if (step.spawn) spawnPlayer(step.spawn !== "respawn");
    // 2 人目が入る ("join": playerSpawn も送る) / 抜ける ("leave")
    else if (step.secondPlayer === "join") { options.secondPlayer = true; spawnPlayer(true, "second"); }
    else if (step.secondPlayer === "leave") options.secondPlayer = false;
    else if (step.tick) for (let i = 0; i < step.tick; i++) tick();
    else if (step.sleepMs) await new Promise((resolve) => setTimeout(resolve, step.sleepMs));
    else if (step.settle) {
      // 置いた回数が step.settle tick 続けて変わらなくなるまで tick を進める (最大 2000)
      for (let quiet = 0, n = 0; quiet < step.settle && n < 2000; n++) {
        const calls = stats.setBlockCalls + stats.fillCalls;
        tick();
        quiet = stats.setBlockCalls + stats.fillCalls === calls ? quiet + 1 : 0;
      }
    }
    else if (step.until) {
      for (let n = 0; n < 20000 && !messages.some((m) => JSON.stringify(m).includes(step.until)); n++) tick();
    } else if (step.ui) {
      uiResponses.push(...step.ui);
      useItem("minecraft:compass", step.by === 2 ? secondPlayer : player);
      for (let i = 0; i < 10; i++) await Promise.resolve();
    } else if ("failZ" in step) options.failZ = step.failZ ?? undefined;
    else if ("unloadedZ" in step) options.unloadedZ = step.unloadedZ ?? undefined;
    else if ("tickingOnly" in step) options.tickingOnly = step.tickingOnly;
    else if ("inventoryFull" in step) options.inventoryFull = step.inventoryFull;
    // 世界のブロック (空気でないもの) がこの数以上になるまで tick を進める (会場を置いている途中で止める)
    else if (step.untilBlocks) {
      for (let n = 0; n < 2000 && [...board.values()].filter((id) => id !== "minecraft:air").length < step.untilBlocks; n++) await run(1);
    } else if ("failFills" in step) options.failFills = step.failFills;
    else if ("objective" in step) mockWorld.scoreboard.addObjective(step.objective);
    else if ("objectives" in step) (objectiveLists[step.objectives] = [...scores.keys()]);
    else if ("tickingChunks" in step) options.tickingChunks = step.tickingChunks;
    else if ("unknownBlocks" in step) options.unknownBlocks = step.unknownBlocks;
    else if ("failCommands" in step) options.failCommands = step.failCommands;
    else if ("firstPlayerGone" in step) options.firstPlayerGone = step.firstPlayerGone;
    // 1 人目が別のディメンションへ行った (id だけ変える)
    else if (step.heightRange) dimension.heightRange = step.heightRange;
    else if (step.dimensionId) player.dimension = { ...player.dimension, id: step.dimensionId };
    else if (step.view) player.viewDirection = { y: 0, ...step.view };
    else if (step.p2At) Object.assign(secondPlayer.location, step.p2At);
    else if ("y" in step || "x" in step || "z" in step) Object.assign(player.location, step);
    else if (step.snap) snap(step.snap, step.video ?? Object.keys(VIDEOS)[0]);
    else if (step.mark) marks[step.mark] = globalThis.__bvpProjections ?? 0;
    else if (step.world) worlds.push({ label: step.world, blocks: [...board.entries()].map(([key, id]) => [...key.split(",").map(Number), id]) });
  } catch (e) {
    errors.push(String(e?.stack ?? e));
  }
}

const allBlocks = [...board.entries()].map(([key, id]) => [...key.split(",").map(Number), id]);
process.stdout.write(JSON.stringify({
  snaps, worlds, marks, ticks, stats, commands, errors, allBlocks, messages: messages.map((m) => JSON.stringify(m)),
  listens, dps, intervalCounts, tickMarks, warnings, logs, soundVolumes, soundPlaces,
  scriptEvents, particleLog: particles,
  teleports, defaultSpawn: defaultSpawn.location,
  tickingAreas: (mockWorld.tickingAreaManager?.getAllTickingAreas() ?? []).map((area) => area.identifier),
  scoreWrites,
  actionBars,
  scores: Object.fromEntries([...scores].map(([id, entries]) => [id, Object.fromEntries(entries)])),
  objectives: objectiveLists,
  commandResults,
  sounds,
  forms,
  particles: particles.length,
  particleBox: particles.length === 0 ? null : ["x", "y", "z"].map((k) => [Math.min(...particles.map((p) => p[k])), Math.max(...particles.map((p) => p[k]))]),
  inventory: (player.inventory?.slots ?? []).filter(Boolean).map((item) => ({ typeId: item.typeId, pages: item.book?.pages ?? null, signed: item.book?.signed ?? null, lore: item.lore })),
  droppedItems,
  // player.camera の呼び出し (撮影用のカメラ)
  cameraCalls: player.cameraCalls,
  customCommands: [...customCommands.values()].map(({ command }) => command),
  customEnums: Object.fromEntries(customEnums),
  // テストが codec.js の projectToStage を包んで数えた回数 (包んでいなければ null)
  projections: globalThis.__bvpProjections ?? null,
  // テストが main.js に足した計測 (prepare で書き換えたとき。無ければ null)
  probe: globalThis.__bvpProbe ?? null,
}));
