<!-- CurseForge の Files にファイルを上げるときの Changelog 欄 (Markdown)。前に上げたファイル (v6.47.0) からの変更を、
     ショーケースを遊ぶ人に関係する順に書く。次に上げるときは、この版からの変更に書き換える。 -->
## v6.48.0 (since v6.47.0)

Needs Minecraft Bedrock 1.26.10 or newer (same as before). Turn on both Behavior Packs, _Block Video Player_ and _Block Video Player (Image)_, as before. Import it over the old version; the blocks you placed keep their videos.

### New in the showcase
- **A cinema or an open-air live stage in one command.** On big, flat, empty ground, type `/badapple_img:stage live` or `/badapple_img:stage cinema` (smooth image mode, 113 × 77 or 87 × 88 blocks), or `/badapple:stage cinema` / `live` (real blocks, 158 × 129 or 200 × 114 blocks). The venue is built in a few seconds, the video starts and you are moved to a seat. It never replaces blocks. Operators only.
- **A gaming Monitor block (image mode)** for your desk. Take it from the _Items_ tab, or craft it from 5 iron ingots, 1 glass pane and 1 redstone. Leave one block free on its left, right and above.
- **New shapes for the Video Screen and the Projector.** The Projector's lens now points at the wall. Blocks you already placed change by themselves.
- **Redstone:** a newly placed Video Screen next to a redstone signal plays while the signal is on. You can change this in the block's menu under _Effects and redstone_, along with light that follows the picture, particles and directional sound (all off by default).
- **Image-mode Video Screens can be 1× to 4×.**
- **`/badapple:sync`** lines up sound and picture for everyone, and **`/badapple:quality`** draws less often when a low-memory device is near the screen (`auto` by default).

### Fixed
- An image-mode screen that was paused no longer disappears when you reopen the world.
- Playing a finished screen again starts from the beginning.
- With two image-mode add-ons in one world, `setup` in one no longer removes the other's screens.

### For your own add-ons (converters)
- **World files (`.mcworld`)** with your video, and a cinema or live stage if you like, ready to open.
- **A progress bar with the time left**, in the web converter and the Windows app.
- **An editor in the web converter:** trim, change the aspect ratio and burn in subtitles.
- **Smooth MMD figures** (Windows app) no longer look torn at skirts, hair and sleeves.

### Known issues
- Video IDs don't appear as suggestions after `/badapple:play` (seems to be a Minecraft limitation). Use `/badapple:list` and `/badapple_img:list`.
- Image mode has no `myvolume`.
- Tested in game on a Windows 11 PC (Minecraft 1.26.71). Phones, consoles and two or more players are not tested yet, and the Projector and Monitor recipes have not been tried in game.

Full details: [CHANGELOG](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/blob/main/CHANGELOG.md)
