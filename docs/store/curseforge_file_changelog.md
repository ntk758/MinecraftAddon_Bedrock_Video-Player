<!-- CurseForge の Files にファイルを上げるときの Changelog 欄 (Markdown)。前に上げたファイル (v6.44.0) からの変更を、
     ショーケースを遊ぶ人に関係する順に書く。次に上げるときは、この版からの変更に書き換える。 -->
## v6.47.0 (since v6.44.0)

Needs Minecraft Bedrock 1.26.10 or newer (same as before). Turn on both Behavior Packs, _Block Video Player_ and _Block Video Player (Image)_, as before.

### New in the showcase
- **Projector.** Take it from the creative inventory's _Items_ tab, place it facing a wall up to 64 blocks away, use it and pick a video. A particle outline shows where the screen goes; choose _Project here_ and the screen is built in front of the wall, from the projector's height upward. In survival, craft it from 7 iron ingots, 1 glass and 1 redstone.
- **A Video Screen block for image mode.** The image pack now has its own _Video Screen_ (same name in the inventory). Place it, use it and pick `mmd_video` to play the rendered dance on it. The glass-case figure (`mmd`) can't go on a Video Screen; it tells you so.
- **Video Screen sound fades with distance:** full volume up to 8 blocks from the screen, silent at 48. **`/badapple:myvolume <0-100>`** sets how loud block-mode videos are for you (anyone can use it; it takes effect from the next sound chunk).
- **Survival recipe for the Video Screen:** 4 iron ingots, 4 glass panes and 1 redstone at a crafting table.
- `/badapple_img:stats` now shows the recent TPS.

### Fixed
- **A big Video Screen (for example 144 blocks tall) could stay silent** when you stood next to the block, because the distance was measured from the middle of the screen. It is now measured from the nearest part of the screen.

### For your own add-ons (converters)
- **Add a video from a URL** that points straight at a video file (web converter and Windows app). Pages of video sites don't work.
- **Audio-only packs** in the web converter: an audio file becomes a title card with sound.
- **Smooth triangle MMD figures** for the glass case, and **faster MMD video rendering on the GPU** (Windows app; the GPU option is experimental and off by default).
- The Windows app includes FFmpeg, fits its window on 1080p screens and opens its dialogs over the main window.

### Known issues
- Video IDs don't appear as suggestions after `/badapple:play` (seems to be a Minecraft limitation). Use `/badapple:list` and `/badapple_img:list`.
- The projector's lens texture faces you, not the wall it projects on.
- Image mode has no `myvolume`.
- Tested in game on a Windows 11 PC (Minecraft 1.26.65): the projector, the image-mode Video Screen, 4 image screens playing at once and `myvolume`. How loud the sound is at a distance, two players, phones and consoles are not tested yet, and the Projector recipe has not been tried in game (the Video Screen recipe has).

Full details: [CHANGELOG](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/blob/main/CHANGELOG.md)
