# @ntk758/minecraft-video-engine

Parts of [Block & Image Video Player](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player) for people who write Minecraft Bedrock behavior packs with the Script API. ES modules with types, no dependencies, no build step.

- `VideoClient` controls an installed Block & Image Video Player add-on from your own pack and tells you when a video starts, ends or reaches a cue.
- `VideoDecoder` reads the video data the converter writes, so you can draw it your own way.
- `ScreenManager`, `PlaybackScheduler`, `PlaybackClock` and the effect helpers are the same code the add-on runs on.

Version 0.1.0. Names may still change before 1.0. The code has been tested in Node with a stand-in for Minecraft, and from a second pack inside Minecraft on Windows (1.26.71) with a block-mode add-on.

## Install

```
npm install @ntk758/minecraft-video-engine
```

Minecraft cannot load npm packages by name. Bundle your script (for example with esbuild, leaving `@minecraft/server` external), or copy the package folder into your pack's `scripts` folder and import `./minecraft-video-engine/index.js`.

## Control videos from your pack

Your players need both packs in the world: the add-on made by the converter, and yours. `namespace` is the command prefix chosen in the converter.

```js
import { system, world } from "@minecraft/server";
import { VideoClient } from "@ntk758/minecraft-video-engine";

const video = new VideoClient(system, { namespace: "badapple" });

// Screen 1 is the screen block whose menu title shows number 1
const screen = video.screen(1);
screen.select("intro");
screen.addCue(12.5, "summon lightning_bolt ~ ~ ~5");
screen.play();

video.on("ended", (event) => {
  world.sendMessage(`Screen ${event.screen} finished ${event.video}`);
});
```

Calls return nothing. When the add-on cannot do something, the reason is in the Content Log.

| Call | What it does |
|---|---|
| `play()` `pause()` `stop()` `next()` `previous()` | Playback. `play` goes on from where it stopped, or from the start after the end |
| `seek(seconds)` `volume(0 to 1)` `loop(on)` | |
| `select(videoId)` `setPlaylist(videoIds)` | Videos that are in the add-on |
| `addCue(seconds, command)` `clearCues()` | Commands that run at a time in the video |
| `redstone("off", "follow" or "toggle")` | How the screen reacts to a redstone signal |
| `ambientLight(on)` `particles(kind)` `spatialAudio(on)` | Effects around the screen |

`video.allScreens()` has the same calls for every screen. `video.main` controls the picture placed with the setup command, which is also how rendered MMD figures are played: `video.main.play("dance")`. `pause`, `resume`, `seek` and `volume` of `main` work in image-mode add-ons only. `video.screen()` and `video.allScreens()` work in block-mode add-ons only: an image-mode add-on ignores those calls, although it does send the events of its screens. `video.send(action, message)` sends any other action of the add-on.

| Event | When |
|---|---|
| `play` `pause` `stop` | The state of a screen changed |
| `ended` | The video reached its end (every round of a loop) |
| `item` | The playlist went on. `index` is the place in it, from 1 |
| `cue` | A cue ran |
| `subtitle` | The subtitle changed. `text` is the new line |
| `removed` | The screen block was removed |

Every event has `screen` (number), `video` (ID) and `at` (seconds). `on("*", ...)` receives all of them.

## Read video data

```js
import { system } from "@minecraft/server";
import { BLOCK_COLORS, VideoDecoder, averageColor } from "@ntk758/minecraft-video-engine";
import { FRAME_DATA } from "./frames_intro.js";

const video = new VideoDecoder(FRAME_DATA);

function* showFrame(seconds) {
  yield* video.decodeJob(video.frameAt(seconds));
  const corner = video.blockAt(0, 0); // { block: "minecraft:white_wool" }, or null
  const color = averageColor(video.board, (level) => BLOCK_COLORS[video.palette[level]?.block]);
}
system.runJob(showFrame(3));
```

`decodeJob` works in small steps so that the server does not stop. `decode(frame)` does everything at once and suits tools that run in Node.

## Keep picture and sound together

Sounds play in real time, but ticks get slower when the server is busy. `PlaybackClock` counts ticks and jumps ahead when they fall more than 0.2 seconds behind.

```js
import { PlaybackClock } from "@ntk758/minecraft-video-engine";

const clock = new PlaybackClock();
let ticks = 0;
clock.reset(Date.now(), ticks);
system.runInterval(() => {
  ticks = clock.advance(Date.now(), ticks + 1);
  // draw the picture for ticks / 20 seconds
});
```

## 日本語

Block & Image Video Player を、ほかのビヘイビアーパックのスクリプトから動かすための部品です。動画の再生・停止・切り替え、終わりや字幕の知らせの受け取り、変換したデータの読み出しができます。使い方は上の例のとおりで、型定義 (`index.d.ts`) に 1 つずつ説明があります。ゲームの中で 2 つ目のパックから使う確認は、まだしていません。

## License

MIT. Not an official Minecraft product. Not approved by or associated with Mojang or Microsoft.
