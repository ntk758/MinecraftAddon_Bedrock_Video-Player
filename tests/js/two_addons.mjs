// ワールドに 2 つのアドオン (./a/main.js・./b/main.js) を入れたときのように、1 つのモックの Minecraft で続けて読み込む
// (tests/test_two_addons.py から実行)。node_modules は 1 つなので、コマンドとブロックの登録を 2 つで分け合う。
// 引数 "guests": 2 人目 (普通のメンバー) もいて、2 人ともワールドに入る
import { blockComponents, customCommands, messages, options, runCustomCommand, spawnPlayer, tick } from "@minecraft/server";

const warnings = [];
console.warn = (...args) => warnings.push(args.map(String).join(" "));
const guests = process.argv.includes("guests");
if (guests) options.secondPlayer = true;

await import("./a/main.js");
const ofFirst = new Set(customCommands.keys());
await import("./b/main.js");

spawnPlayer();
if (guests) spawnPlayer(true, "second");
for (let i = 0; i < 100; i++) tick();
const onJoin = messages.splice(0);
// 2 つのアドオンの list を打ち、それぞれの動画の一覧が出るか
const lists = {};
for (const name of [...customCommands.keys()].filter((n) => n.endsWith(":list"))) {
  runCustomCommand(name);
  tick();
  lists[name] = JSON.stringify(messages.splice(0));
}
process.stdout.write(JSON.stringify({ warnings, onJoin, lists, components: [...blockComponents.keys()],
  first: [...ofFirst], commands: [...customCommands.keys()] }));
