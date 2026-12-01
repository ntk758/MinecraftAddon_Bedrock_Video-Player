<!-- CurseForge の Files にファイルを上げるときの Changelog 欄 (Markdown)。前に上げたファイル (v6.41.2) からの変更を、
     ショーケースを遊ぶ人に関係する順に書く。次に上げるときは、この版からの変更に書き換える。 -->
## v6.44.0 (since v6.41.2)

Needs Minecraft Bedrock 1.26.10 or newer (same as before). The `.mcaddon` now holds two Behavior Packs: turn on both, _Block Video Player_ and _Block Video Player (Image)_.

### New in the showcase
- **An MMD dance, shown three ways.** A 56-block-tall figure of real blocks with music (`/badapple:setup`, then `/badapple:play mmd`), a smooth figure in a glass case with an orbit camera (`/badapple_img:setup mmd`, `/badapple_img:play mmd`, `/badapple_img:mmdcamera`), and the dance rendered as a video (`/badapple_img:setup mmd_video`, `/badapple_img:play mmd_video`). Model: Alicia Solid; dance: CMU motion capture; credits are in `credits.txt` inside the packs.

### New
- **Check before placing.** `/badapple:setup` shows where the screen will go with a particle frame and asks before placing; you can turn it 90 degrees or cancel.
- **A guide book** with the commands, given on your first setup (10 languages).
- **Ceiling screens:** `/badapple:setup ceiling`.
- **Subtitles** from `.srt`/`.vtt` files shown on the action bar; `/badapple:subtitles off` hides them for you.
- **A film camera** (`/badapple:film`) that circles the nearest screen for recording videos.
- **Video Screen commands and playlists** for command blocks and maps (`/badapple:screen`, `screennear`, `screenall`, `screenset`; up to 32 videos per screen).

### Fixed
- **Switching videos left the previous 3D video behind** when you were far from the screen, and always after reopening the world. The previous video is now cleared first.
- After a film shot the view could stay stuck; numbers in commands (`film 1 3`, `seek 10`, `volume 50`) gave a syntax error.

### Updating from an older version
- Import the new `.mcaddon` over the old one, and turn on the second Behavior Pack (_Block Video Player (Image)_). Pieces left by an older version can be removed with `/badapple:stop` while that video is selected.

### Known issues
- Video IDs don't appear as suggestions after `/badapple:play` (seems to be a Minecraft limitation). Use `/badapple:list` and `/badapple_img:list`.
- Tested in game on a Windows 11 PC only. Phones, consoles and sound with two players are not tested yet.

Full details: [CHANGELOG](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/blob/main/CHANGELOG.md)
