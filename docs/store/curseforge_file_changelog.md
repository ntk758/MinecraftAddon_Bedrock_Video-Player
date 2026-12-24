<!-- CurseForge の Files にファイルを上げるときの Changelog 欄 (Markdown)。前に上げたファイル (v6.48.0) からの変更を、
     ショーケースを遊ぶ人に関係する順に書く。次に上げるときは、この版からの変更に書き換える。
     「Known issues」の実機の行は、docs/TESTING.md の 2.0 と 13 章の結果に合わせてある (2026-12-24)。 -->
## v6.48.1 (since v6.48.0)

A bug-fix release. Needs Minecraft Bedrock 1.26.10 or newer (same as before). Turn on both Behavior Packs, _Block Video Player_ and _Block Video Player (Image)_, as before. Import it over the old version; your screens and blocks keep their videos.

### Fixed
- **Sound stops when you pause or stop (block mode).** It used to keep playing for up to 10 seconds.
- **Sound no longer lags behind the picture after you seek or resume (block mode).** Minecraft cannot start a sound partway, and the sound is cut into 10-second parts. So resuming now goes back to the start of the current part (up to 10 seconds) with picture and sound together, and after a seek the sound comes in at the next 10-second mark. Seek to 10, 20, 30… to hear it at once.
- **Changing the volume in the remote** no longer plays the same sound twice. The new volume applies from the next 10-second mark; 0 is silent at once.
- **The same video plays again after you reopen the world.** Since v6.44.0, `/badapple:start` could say "Playback will start once loading finishes" while the block screen stayed still.
- **`/badapple:setup` somewhere else now removes the old block screen after you reopen the world.** Only block types the videos use are removed. Anything you built from those same block types (concrete, wool and so on) inside the old screen's area after reopening is removed too.
- **`/badapple:screen 1 loop 1` and `loop 0`** now turn looping on and off.

### If you use two video add-ons in one world
- Two add-ons with the same command prefix cannot both work. The one that doesn't now tells operators why in chat. Give each add-on its own prefix in the converter.

### For your own add-ons (converters)
- The converters tell you when you changed the pack name but left the default prefix.
- Subtitles keep text between `<` and `>`.

### Known issues
- Video IDs don't appear as suggestions after `/badapple:play` (seems to be a Minecraft limitation). Use `/badapple:list` and `/badapple_img:list`.
- Image mode has no `myvolume`.
- Phones, consoles and two or more players are not tested yet. The fixes above were checked in game on a Windows 11 PC (1.26.71).
- Block mode: if two screens play the same video and you stop one, the other one's sound can lag by about 2 seconds until the next 10-second mark. On a Video Screen, the sound starts about 0.3 seconds late.

Full details: [CHANGELOG](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/blob/main/CHANGELOG.md)
