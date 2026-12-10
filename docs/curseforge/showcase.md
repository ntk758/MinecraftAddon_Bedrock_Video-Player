<!--
CurseForge description for the all-in-one showcase (block mode + image mode, with every MMD show).
The GIFs (docs/images/showcase/) were recorded in game with computer use on 2026-12-01 (Windows 11, Minecraft 1.26.65).
-->

# The showcase: every MMD show in one download

One `.mcaddon` holds the block mode demos and all three ways this add-on can show an MMD dance: a figure made of real blocks, a smooth figure in a glass case, and a rendered dance video. Everything below was recorded in game on a Windows 11 PC.

## Turn it on

1. Open the `.mcaddon` with Minecraft. It adds two Behavior Packs and two Resource Packs.
2. In a new test world (superflat works best), turn on both Behavior Packs: _Block Video Player_ and _Block Video Player (Image)_. Their Resource Packs come with them. Cheats can stay off.
3. Stand on flat, open ground. The block screens replace the blocks where they go.

## MMD dance as real blocks

![A dancing figure built from blocks](https://raw.githubusercontent.com/ntk758/MinecraftAddon_Bedrock_Video-Player/main/docs/images/showcase/mmd_block_figure.gif)

A 56-block-tall dancer made of real blocks, with the song. Walk or fly around it.

`/badapple:setup`, then `/badapple:play mmd`

## MMD figure in a glass case, with an orbit camera

![The glass-case figure with the camera circling it](https://raw.githubusercontent.com/ntk758/MinecraftAddon_Bedrock_Video-Player/main/docs/images/showcase/mmd_glass_case.gif)

The same dance as a smooth textured figure (image mode). `/badapple_img:mmdcamera` turns on a camera that circles the figure; type it again to get your view back.

`/badapple_img:setup mmd`, then `/badapple_img:play mmd`, then `/badapple_img:mmdcamera`

## Rendered MMD video

![The rendered dance on a screen](https://raw.githubusercontent.com/ntk758/MinecraftAddon_Bedrock_Video-Player/main/docs/images/showcase/mmd_rendered_video.gif)

The dance rendered as a video (854 × 480, 15 fps) with shading and outlines, played on a screen.

`/badapple_img:setup mmd_video`, then `/badapple_img:play mmd_video`

## Videos as blocks

![The animated short on a block screen](https://raw.githubusercontent.com/ntk758/MinecraftAddon_Bedrock_Video-Player/main/docs/images/showcase/block_flat_video.gif)

An original animated short with music on a flat screen of blocks.

`/badapple:setup wall`, then `/badapple:play screen`

## Trompe-l'oeil dancer

![The dancer on the stage, repainted for your eye](https://raw.githubusercontent.com/ntk758/MinecraftAddon_Bedrock_Video-Player/main/docs/images/showcase/block_dancer.gif)

A dancer painted on a floor and back wall. The picture is redrawn for your position, so she looks 3D as you walk or fly around.

`/badapple:play dancer`

`/badapple:list` and `/badapple_img:list` show every video ID. `/badapple:remote` opens the remote for pausing, seeking, the volume and switching videos.

## Good to know

- `/badapple:play <id>` switches videos on the same screen and clears the previous video's blocks, also after you reopen the world.
- No commands needed: take a **Video Screen** or a **Projector** from the creative inventory's _Items_ tab, place it, use it and pick a video. The Projector (since v6.46) puts the screen on the wall it faces, up to 64 blocks away. The image pack has its own Video Screen for `mmd_video`; the glass-case figure (`mmd`) can't go on a screen. Tested in game on a Windows 11 PC, but not shown in the recordings above.
- Image mode videos use texture memory. The showcase stays within the default budget (Tier 2), and the whole download is about 10 MB.
- Tested on a Windows 11 PC only (Minecraft 1.26.65). Phones, consoles and multiplayer sound are not tested yet.

## Credits

- Model: Alicia Solid (ニコニ立体ちゃん), used under its [rules](https://3d.nicovideo.jp/alicia/rule.html). The add-on contains only what was made from the model (voxels, textures and animation), not the model file.
- Dance: CMU Graphics Lab Motion Capture Database. The data used in this project was obtained from mocap.cs.cmu.edu.
- Music: made for this add-on.
