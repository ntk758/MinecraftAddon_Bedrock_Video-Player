# Block & Image Video Player + MMD Dance (Minecraft Bedrock)

<!-- Language switcher (the same on every README page; tests/test_readme_languages.py) -->
<p align="center">
  <b>English</b> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a>
</p>

- **MMD dance (`.pmx` + `.vmd`)**: turn an MMD model and a dance into a dancing figure ([MMD dance](#-mmd-dance)).
- **No experimental toggles**: the add-on works with every experimental option off, and cheats can stay off (Minecraft 1.26.10 or newer).
- **Converts in your browser**: the [web converter](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/) runs on Windows, Mac, Linux, Chromebook and phones, with nothing to install.
- **Open source**: MIT license, all the code is in this repository.
- **Tested in game**: Minecraft Bedrock 1.26.71 on a Windows 11 PC. Phones and consoles are not tested yet.

**Videos in Minecraft Bedrock, as real blocks or as smooth 30 fps textures, with synced sound.** One tool builds both kinds of add-on: *block mode* draws the video with real blocks (flat screens, walk-around 3D holograms, a trompe-l'oeil dancer), and *image mode* plays it as textures on a screen. It can also turn an MMD model and dance into a dancing figure.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Minecraft Bedrock](https://img.shields.io/badge/Minecraft-Bedrock-brightgreen.svg)](https://www.minecraft.net/)
[![Release](https://img.shields.io/github/v/release/ntk758/MinecraftAddon_Bedrock_Video-Player)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)
[![CI](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml/badge.svg)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml)

<p align="center">
  <img src="docs/images/demo.gif" alt="Left: source video, right: the same video as 128×72 Minecraft blocks" width="800">
  <br>
  <sub>Left: the source video. Right: the same video converted to 128×72 blocks, rebuilt with the in-game rules</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/cinema.gif" alt="In-game recording: the cinema from outside, then its screen seen from the seats" width="420">
  <img src="docs/images/v6.48/live.gif" alt="In-game recording: the open-air live stage with glowing arches playing an MMD video" width="420">
  <br>
  <sub><b>A cinema or an open-air live stage with one command</b> (in-game recordings, Windows 11, Minecraft 1.26.71): <code>/badapple_img:stage cinema</code> and <code>/badapple_img:stage live</code> build the venue around the screen, play your video and move you to a seat</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/projector.gif" alt="In-game recording: a Projector block putting a video made of blocks on a wall" width="420">
  <img src="docs/images/v6.48/monitor.png" alt="The Monitor block on a desk playing live-action footage" width="420">
  <br>
  <sub><b>Projector and Monitor blocks</b> (recorded in game): the Projector puts a video made of blocks on the wall it faces, and the Monitor plays videos on a desk (image mode). The wall, the desk and the scenery were built for the pictures</sub>
</p>

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="In-game recording: an MMD dance as a figure of real blocks" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="In-game recording: an MMD figure in a glass case with the orbit camera" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="In-game recording: a rendered MMD video with shading and outlines" height="200">
  <br>
  <sub><b>One MMD dance, three ways</b> (in-game recordings, Windows 11, Minecraft 1.26.65): a figure of real blocks, a glass-case figure with an orbit camera, and a rendered video. All three are in the showcase download</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_trompe.gif" alt="In-game recording: a dancer painted on the floor and walls for the player's eye" width="640">
  <br>
  <sub><b>View-dependent trompe-l'oeil</b> (in-game recording): the dancer is not built from blocks. She is painted on the floor and walls exactly as your eye sees her, and repainted as you walk</sub>
</p>

<p align="center">
  <img src="docs/images/genres/genre_mountain.gif" alt="Mountain footage: source, block mode and image mode" width="420">
  <img src="docs/images/genres/genre_fire.gif" alt="Fire footage: source, block mode and image mode" width="420">
  <br>
  <sub>Source, block mode (128×72, 20 fps) and image mode (256×144, 30 fps), recorded in game. Footage from Wikimedia Commons (<a href="docs/images/genres/CREDITS.md">credits and licenses</a>)</sub>
</p>

<p align="center">
  <img src="docs/images/hologram_inflate.gif" alt="3D hologram: a rounded, inflated silhouette" height="200">
  <img src="docs/images/hologram_relief.gif" alt="3D hologram: brightness turned into depth" height="200">
  <br>
  <sub>3D holograms you can walk around: an inflated silhouette and a relief</sub>
</p>

> This whole project (converter, add-on scripts, GUI and these README pages) was designed and written by AI. The translations of this page were made by AI and have not been checked by native speakers.

## 🚀 Quick start

**A. Try the showcase (no conversion, about 3 minutes)**
1. Download `BlockVideoPlayer-vX.Y.Z-showcase.mcaddon` from the [latest release](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) and open it to import it into Minecraft. It adds two behavior packs and two resource packs.
2. Create a test world (superflat works best) and turn on **both behavior packs**: *Block Video Player* and *Block Video Player (Image)*. Their resource packs come with them. Cheats can stay off.
3. Stand on flat, open ground (block screens **replace the blocks where they go**). Run `/badapple:setup wall`, then `/badapple:play screen`. Use a compass to open the remote control.
4. The MMD dance and the other demos are in the [MMD dance](#-mmd-dance) section below and in [docs/curseforge/showcase.md](docs/curseforge/showcase.md).

The release also has smaller samples: `BlockVideoPlayer-sample-vX.Y.Z.mcaddon` (flat) and `BlockVideoPlayer-sample-3d-vX.Y.Z.mcaddon` (3D holograms). They have one behavior pack and one resource pack; turn both on. Since v6.48.1 their commands start with `/bvpsample:` and `/bvpsample3d:` (for example `/bvpsample:setup`, `/bvpsample3d:setup`), so both can be in one world.

You can also place a **Video Screen** block from the creative inventory (*Items*), or, since v6.45.0, craft it in survival (4 iron ingots, 4 glass panes and 1 redstone dust on a crafting table), and use it to pick and play a video without commands. Up to 16 screens can each play their own video ([Screen System](docs/SCREEN_SYSTEM.md), Japanese).

<p align="center">
  <img src="docs/images/v6.48/new_blocks.png" alt="From left: the Projector, Video Screen and Monitor blocks" width="560">
  <br>
  <sub>From left: the Projector, Video Screen and Monitor blocks</sub>
</p>

**B. Convert your own video in the browser (no install, beta)**
- Open the [web converter](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/), pick videos and press *Create .mcaddon*. It works on Windows, Mac, Linux, Chromebook and phones, and your videos never leave the browser.
- Pictures (still block art), camera clips, MagicaVoxel animations (`.vox`) and MMD models with a dance (`.pmx` + `.vmd`) work too. After building, you can preview how it will look in Minecraft next to the original.
- *Edit* on a video lets you trim it on a timeline, choose the shape of the screen and write subtitles before you build.
- It converts on the CPU only, so the Windows app is faster for long videos. The page is in 10 languages and counts only page opens and finished add-ons (GoatCounter, no cookies, no file names or videos; you can turn it off on the page).

**C. Convert on Windows (faster, more options)**
1. Unzip `BlockVideoPlayer-vX.Y.Z-windows-x64.zip` from the [latest release](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) and run `BlockVideoPlayer.exe` (no Python needed). If Windows shows "Windows protected your PC", that is because the EXE is not code-signed: [check the SHA-256](#verify-your-download-sha-256) first, and if it matches, choose *More info* → *Run anyway*. If it does not match, do not run it.
2. FFmpeg comes in the zip (`ffmpeg.exe` next to the EXE), so there is nothing else to install. Releases up to v6.44.0 need it separately: run `winget install Gyan.FFmpeg`.
3. The first-run guide checks your PC (FFmpeg, GPU, memory, free space, Minecraft), suggests settings for your video and tells you the commands to play it. Without the guide: *Add video* → *Match video aspect ratio* → *Create .mcaddon*. If the **playback load estimate** says *heavy*, lower the size or fps.
4. If something goes wrong, see [known issues](docs/KNOWN_ISSUES.md) (Japanese).

### Verify your download (SHA-256)

Each file on the release page shows its SHA-256, and the value must match the one you compute:
```powershell
Get-FileHash .\BlockVideoPlayer-v6.48.1-windows-x64.zip -Algorithm SHA256
```
```bash
sha256sum BlockVideoPlayer-v6.48.1-windows-x64.zip
```

## 🕺 MMD dance

An MMD model (`.pmx`) and a dance (`.vmd`, or a motion capture `.bvh`) can be shown three ways. The showcase download has all three, and each was played and recorded in game on a Windows 11 PC.

| Show | What you see | Try it in the showcase |
|---|---|---|
| Block figure (block mode) | A 56-block-tall figure made of real blocks dances to the song. You can walk or fly around it. | `/badapple:setup` → `/badapple:play mmd` |
| Glass-case figure (image mode) | A smooth textured figure moved by bones, light enough for a whole song. `mmdcamera` circles the camera around it; run it again to get your view back. | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| Rendered video (image mode) | The dance drawn on the PC with shading and outlines, played on a screen (854×480, 15 fps in the showcase). | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

The showcase needs **both behavior packs** turned on (block mode and image mode).

**Make your own**
- **Windows app**: *Add an MMD dance* lets you choose the model, the dance, face and lips, a camera and a song, and then any of the three shows.
- **Web converter**: makes the block figure from a model (`.pmx` with its texture folder) and a dance (`.vmd`).
- **Command line**: `convert_image_mode.py` (glass-case figure), `scripts/render_mmd.py` (rendered video), `scripts/mmd_to_vox.py` (block figure). Details in [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md) (Japanese).
- Use a model, dance and song only as their authors' terms allow. The showcase uses Alicia Solid (ニコニ立体ちゃん, [terms](https://3d.nicovideo.jp/alicia/rule.html)), a dance from the CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu), and music made for this add-on.

<p align="center">
  <img src="docs/images/v6.48/mmd.gif" alt="In-game recording: an MMD figure with a smooth mesh dancing on a red carpet" width="480">
  <br>
  <sub>The Windows app can also make a figure with a smooth mesh (image mode, in-game recording). The showcase does not include this one</sub>
</p>

## 🖼 Image mode

Image mode puts the video's frames into the resource pack as texture sheets and shows them on a flat screen entity. The client switches frames, so it plays at up to 30 fps and does not place blocks. Build it with *Also build the image-mode add-on* in the Windows app or the web converter, or with `convert_image_mode.py` ([docs/IMAGE_MODE.md](docs/IMAGE_MODE.md), Japanese). It was checked in game on a Windows 11 PC.

| | Block mode | Image mode |
|---|---|---|
| Looks like | Real blocks: flat, 3D, trompe-l'oeil | A video on a flat screen |
| fps | Up to 20 | Up to 30 |
| Cost | Placing blocks loads the server | Uses texture memory |
| Length | Long videos stay small | Longer videos need more memory |
| Best for | Long videos, 3D, a blocky look | Short videos that should look smooth |

Texture memory at 30 fps (width × height × 4 bytes × frames) against the add-on budget (Tier 1 150 MB, Tier 2 225 MB, Tier 5 800 MB):

| Size | 10 s | 30 s | 60 s |
|---|---|---|---|
| 64×36 | 2.6 MiB | 7.9 MiB | 16 MiB |
| 128×72 | 11 MiB | 32 MiB | 63 MiB |
| 256×144 | 42 MiB | 127 MiB (within Tier 1) | 253 MiB (over Tier 2) |
| 512×288 | 169 MiB (over Tier 1) | 506 MiB | 1,013 MiB (over Tier 5) |

Sound plays in 4-second chunks, so after reopening a world it can be silent until the next chunk starts. The image-mode remote opens with a **clock** (block mode uses a compass). For long videos, the converter lets you choose whether to keep picture size, smoothness or length.

## ✨ Features

- 🧱 **Real blocks**: 221 real block colors (concrete, terracotta, wool, wood, logs, stone, ores and more), measured from the game textures. Each scene picks its colors automatically.
- 🔊 **Sound that stays in sync**, also after pausing and seeking.
- 🧊 **3D holograms** you can walk around: relief, extruded or rounded figures, and MagicaVoxel (`.vox`) animations.
- 🪄 **Trompe-l'oeil**: a figure painted for your eye that looks solid from wherever you stand (correct for one viewer).
- 🕺 **MMD dances** as a block figure, a glass-case figure or a rendered video.
- 🖼 **Image mode**: smooth video as textures at up to 30 fps.
- 📺 **Video Screen block**: place up to 16 screens, each with its own video, controlled from the screen or by commands. Image mode also has a **Monitor** block, a desk-sized gaming monitor that plays videos inside its frame.
- 🎚 **Redstone and effects**: a Video Screen can play while it has a redstone signal, light the room in the colors of the picture, give off particles and run commands at set times in the video.
- 🎬 **Cinema and live stage**: build a venue around a screen with one command, or make a world file (`.mcworld`) that already has one.
- 🧭 **Remote control**: play, pause, stop, seek, volume, next and previous video, video list.
- 🔓 **No cheats and no experimental toggles**: only the stable Script API is used.
- 🌐 **10 languages** in the add-on, the Windows app and the web converter.
- ⚡ **GPU conversion** on NVIDIA (CUDA), AMD (ROCm / DirectML) and Intel (DirectML); the CPU works too.

## ⌨ Commands

Operators can use these commands (in a single-player world, that is you). `badapple` and `badapple_img` are the prefixes of the showcase; the samples use `bvpsample` and `bvpsample3d`; your own add-ons use the prefix you set in the converter.

**Block mode** (`/badapple:`)

| Command | What it does |
|---|---|
| `/badapple:setup [face\|wall\|ceiling] [align] [now]` | Place the screen. `wall` stands it up like a TV 3 blocks in front of you, `face` lays it on the floor toward where you look, `ceiling` puts it on the ceiling above you. You see the frame first and confirm; `now` skips that. |
| `/badapple:start` | Play the selected video from the start |
| `/badapple:play <video ID>` | Play a video |
| `/badapple:stop` | Stop and clear the screen |
| `/badapple:list` | List the videos |
| `/badapple:remote` | Open the remote control (or use a compass) |
| `/badapple:guide` | Get the instruction book (and a compass if you have none) |
| `/badapple:render auto\|rect\|list\|block` | Choose how blocks are placed (default `auto`) |
| `/badapple:bench` | Measure placement speed on your device for `auto` |
| `/badapple:stats` | Show the effective fps, server TPS and lag of the last play |
| `/badapple:film [speed] [seconds]` | Film the screen with preset camera moves; run again to stop |
| `/badapple:subtitles [on\|off]` | Show or hide subtitles for you (anyone can use this one) |
| `/badapple:myvolume [0-100]` | Set how loud the video sounds for you, 0 to 100; with nothing after it, show the current value (anyone can use this one) |
| `/badapple:quality auto\|low\|medium\|high\|off` | Match playback to the devices nearby: `auto` (default) redraws the picture less often when a low-memory phone or console is near, `off` never does |
| `/badapple:stage cinema\|live [video ID]` | Build a cinema or a live stage in front of you, with a screen that plays the video. Needs open, flat ground |
| `/badapple:sync` | Line up sound and picture again for everyone, and show the server TPS and how late the picture was |
| `/badapple:screen`, `/badapple:screennear`, `/badapple:screenall`, `/badapple:screenset` | Control Video Screen blocks by number, the nearest one or all of them, also from command blocks ([screen commands](docs/SCREEN_COMMANDS.md), Japanese) |

**Image mode** (`/badapple_img:`)

| Command | What it does |
|---|---|
| `/badapple_img:setup [video ID] [face\|wall] [align]` | Place the screen |
| `/badapple_img:start` | Play from the start |
| `/badapple_img:play <video ID>` | Play a video |
| `/badapple_img:pause` / `/badapple_img:resume` | Pause and resume |
| `/badapple_img:stop` | Stop and hide the screen |
| `/badapple_img:seek <seconds>` | Jump to a time |
| `/badapple_img:volume <0-100>` | Set the volume |
| `/badapple_img:list` | List the videos |
| `/badapple_img:remote` | Open the remote control (or use a clock) |
| `/badapple_img:stats` | Show the playback status |
| `/badapple_img:method a\|c` | Switch the frame method (`a` is the default) |
| `/badapple_img:mmdcamera` | Watch from the MMD camera; run again to stop |
| `/badapple_img:film [speed] [seconds]` | Film the screen with preset camera moves; run again to stop |
| `/badapple_img:stage cinema\|live [video ID]` | Build a cinema or a live stage in front of you and play the video on its screen, enlarged up to 64 blocks wide. Needs open, flat ground |

The old form `/scriptevent badapple:setup` still works, with cheats on.

## 💻 Requirements

- **Minecraft Bedrock 1.26.10 or later** (Windows, phones, consoles). Only the stable Script API is used (`@minecraft/server` 2.6.0, `@minecraft/server-ui` 2.0.0), so no experimental toggles are needed. For 1.21.80 to 1.26.0, build with the web converter's *Minecraft version* set to 1.21.80–1.26.0 (cheats and `/scriptevent` needed).
- **Tested** on one Windows 11 PC. Phones, consoles, Realms and multiplayer are not tested yet ([compatibility](docs/COMPATIBILITY.md), Japanese).
- **Windows app**: Windows 10 or 11. FFmpeg is included.
- **Web converter**: a current browser; nothing to install.
- **From source**: Python 3.12 and FFmpeg (on PATH or next to `video_player_gui.py`); the command line also runs on Linux.

## ❓ FAQ

- **Java Edition?** No, Bedrock only.
- **Can it play a video file from my device inside the game?** No. Convert the video first, then import the add-on.
- **Lag, or the video falls behind the sound?** Lower the size or fps, and check `/badapple:stats`. More in [known issues](docs/KNOWN_ISSUES.md) (Japanese).
- **The screen did not appear?** Turn on both the behavior pack and the resource pack (for the showcase, both behavior packs), and run `setup` on flat, open ground.
- **GPU not used?** Check the `Conversion device:` line in the log. DirectML needs Python 3.12.

## 🧪 For developers

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python video_player_gui.py      # the converter GUI
python build_standalone.py      # the Windows EXE
```

- How the converter and the add-on fit together: [ARCHITECTURE.md](ARCHITECTURE.md). Design decisions: [DECISIONS.md](DECISIONS.md).
- What is tested automatically and what was checked in game: [docs/TESTING.md](docs/TESTING.md). Releases: [docs/RELEASING.md](docs/RELEASING.md).
- The roadmap, benchmarks, every command-line option and the version history are in the [Japanese README](README.ja.md). Changes per version: [CHANGELOG.md](CHANGELOG.md).

## 📜 Credits and license

- MIT License ([LICENSE](LICENSE)).
- You can share the add-ons you make, as long as you have the right to use the video. Leave the `LICENSE.txt` files inside them.
- If you publish a modified version of the player or the converter, please give it its own name instead of "Block & Image Video Player", so people can tell them apart.
- The Windows app includes FFmpeg (GPLv3, the gyan.dev build). Its license and where to get the source are in `ffmpeg-license/` next to the EXE; the FFmpeg source is attached to the release.
- Preview footage: [docs/images/v6.48/CREDITS.md](docs/images/v6.48/CREDITS.md), [docs/images/genres/CREDITS.md](docs/images/genres/CREDITS.md) and [docs/images/curseforge/CREDITS.md](docs/images/curseforge/CREDITS.md).
- MMD in the showcase: Alicia Solid (ニコニ立体ちゃん, [terms](https://3d.nicovideo.jp/alicia/rule.html)); the add-on contains only what was made from the model, not the model file. Dance: the CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu).
