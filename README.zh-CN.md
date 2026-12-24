# Block & Image Video Player + MMD Dance (Minecraft Bedrock)

<!-- 语言切换（每个 README 页面都相同；tests/test_readme_languages.py） -->
<p align="center">
  <a href="README.md">English</a> ·
  <b>简体中文</b> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**在 Minecraft 基岩版里播放视频：可以用真正的方块拼出来，也可以作为流畅的 30 fps 贴图播放，声音同步。** 一个工具就能生成两种附加包：*方块模式*用真正的方块画出视频（平面屏幕、可以绕着走的 3D 全息、错觉画舞者），*图像模式*则把视频作为贴图在屏幕上播放。它还能把 MMD 模型和舞蹈做成会跳舞的人物。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Minecraft Bedrock](https://img.shields.io/badge/Minecraft-Bedrock-brightgreen.svg)](https://www.minecraft.net/)
[![Release](https://img.shields.io/github/v/release/ntk758/MinecraftAddon_Bedrock_Video-Player)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)
[![CI](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml/badge.svg)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml)

<p align="center">
  <img src="docs/images/demo.gif" alt="左：原视频，右：同一个视频用 128×72 个 Minecraft 方块呈现" width="800">
  <br>
  <sub>左：原视频。右：同一个视频转换成 128×72 个方块，按游戏内的规则重建</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/cinema.gif" alt="游戏内录制：影院的外观，以及从座位上看到的正在放映的屏幕" width="420">
  <img src="docs/images/v6.48/live.gif" alt="游戏内录制：带有发光拱门的露天演出舞台正在播放 MMD 视频" width="420">
  <br>
  <sub><b>一条命令建好影院或露天演出舞台</b>（游戏内录制，Windows 11, Minecraft 1.26.71）：<code>/badapple_img:stage cinema</code> 和 <code>/badapple_img:stage live</code> 会在屏幕周围建好场地、播放你的视频，并把你送到座位上</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/projector.gif" alt="游戏内录制：投影仪方块把方块组成的视频投到墙上" width="420">
  <img src="docs/images/v6.48/monitor.png" alt="桌上的显示器方块正在播放实拍视频" width="420">
  <br>
  <sub><b>投影仪和显示器方块</b>（游戏内录制）：投影仪把方块组成的视频投到它所朝向的墙上，显示器在桌面上播放视频（图像模式）。墙、桌子和布景是为拍摄而搭建的</sub>
</p>

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="游戏内录制：用真正的方块拼成的人物在跳 MMD 舞蹈" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="游戏内录制：玻璃展柜里的 MMD 人物，镜头环绕拍摄" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="游戏内录制：带阴影和轮廓线的 MMD 渲染视频" height="200">
  <br>
  <sub><b>同一段 MMD 舞蹈，三种展示方式</b>（游戏内录制，Windows 11，Minecraft 1.26.65）：真正方块拼成的人物、带环绕镜头的玻璃展柜人物，以及渲染视频。三种都包含在展示包下载中</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_trompe.gif" alt="游戏内录制：按玩家视角画在地面和墙上的舞者" width="640">
  <br>
  <sub><b>随视角变化的错觉画</b>（游戏内录制）：这位舞者并不是用方块搭出来的。她被按照你眼睛看到的样子画在地面和墙上，你走动时会重新绘制</sub>
</p>

<p align="center">
  <img src="docs/images/genres/genre_mountain.gif" alt="山景画面：原视频、方块模式和图像模式" width="420">
  <img src="docs/images/genres/genre_fire.gif" alt="火焰画面：原视频、方块模式和图像模式" width="420">
  <br>
  <sub>原视频、方块模式（128×72，20 fps）和图像模式（256×144，30 fps），均为游戏内录制。素材来自 Wikimedia Commons（<a href="docs/images/genres/CREDITS.md">署名与许可</a>）</sub>
</p>

<p align="center">
  <img src="docs/images/hologram_inflate.gif" alt="3D 全息：圆润鼓起的剪影" height="200">
  <img src="docs/images/hologram_relief.gif" alt="3D 全息：把亮度变成深度" height="200">
  <br>
  <sub>可以绕着走的 3D 全息：膨胀剪影和浮雕</sub>
</p>

> 整个项目（转换器、附加包脚本、GUI 以及这些 README 页面）都是由 AI 设计和编写的。本页的翻译也由 AI 完成，尚未经过母语使用者校对。

## 🚀 快速上手

**A. 试玩展示包（无需转换，约 3 分钟）**
1. 从[最新版本](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)下载 `BlockVideoPlayer-vX.Y.Z-showcase.mcaddon`，打开它即可导入 Minecraft。它会添加两个行为包和两个资源包。
2. 新建一个测试世界（超平坦最合适），并启用**两个行为包**：*Block Video Player* 和 *Block Video Player (Image)*。对应的资源包会一起启用。作弊可以保持关闭。
3. 站在平坦、开阔的地面上（方块屏幕会**替换所在位置的方块**）。执行 `/badapple:setup wall`，然后执行 `/badapple:play screen`。使用指南针可以打开遥控器。
4. MMD 舞蹈和其他演示请看下方的 [MMD 舞蹈](#-mmd-舞蹈)一节以及 [docs/curseforge/showcase.md](docs/curseforge/showcase.md)。

发布页还有更小的示例：`BlockVideoPlayer-sample-vX.Y.Z.mcaddon`（平面）和 `BlockVideoPlayer-sample-3d-vX.Y.Z.mcaddon`（3D 全息）。它们各有一个行为包和一个资源包，两个都要启用。从 v6.48.1 起，它们的命令分别以 `/bvpsample:` 和 `/bvpsample3d:` 开头（例如 `/bvpsample:setup`、`/bvpsample3d:setup`），因此可以放在同一个世界里。

你也可以从创造模式物品栏（*物品*）放置一个**视频屏幕**方块，不用命令就能用它选择并播放视频。最多 16 个屏幕可以各自播放不同的视频（[屏幕系统](docs/SCREEN_SYSTEM.md)，日文）。

<p align="center">
  <img src="docs/images/v6.48/new_blocks.png" alt="从左到右：投影仪、视频屏幕、显示器方块" width="560">
  <br>
  <sub>从左到右：投影仪、视频屏幕、显示器方块</sub>
</p>

**B. 在浏览器中转换自己的视频（无需安装，测试版）**
- 打开[网页版转换工具](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/)，选择视频，然后点击 *创建 .mcaddon*。支持 Windows、Mac、Linux、Chromebook 和手机，你的视频不会离开浏览器。
- 图片（静态方块画）、相机拍摄的片段、MagicaVoxel 动画（`.vox`）以及带舞蹈的 MMD 模型（`.pmx` + `.vmd`）也都可以。生成后，你可以把它在 Minecraft 中的效果和原视频并排预览。
- 点击视频的“编辑”，可以在生成之前在时间轴上剪辑、选择屏幕的形状并添加字幕。
- 它只用 CPU 转换，所以长视频用 Windows 应用更快。页面支持 10 种语言，只统计页面打开次数和完成的附加包数量（GoatCounter，不使用 Cookie，不记录文件名或视频；可以在页面上关闭）。

**C. 在 Windows 上转换（更快，选项更多）**
1. 从[最新版本](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)下载并解压 `BlockVideoPlayer-vX.Y.Z-windows-x64.zip`，运行 `BlockVideoPlayer.exe`（不需要 Python）。如果 Windows 显示“Windows 已保护你的电脑”，这是因为 EXE 没有代码签名：请先按下方说明核对 SHA-256，一致时再选择*更多信息*（More info）→ *仍要运行*（Run anyway）；不一致时请不要运行。
2. FFmpeg 已包含在 zip 中（EXE 旁边的 `ffmpeg.exe`），不需要另外安装。v6.44.0 及更早的版本需要另外准备：执行 `winget install Gyan.FFmpeg`。
3. 首次运行的新手向导会检查你的电脑（FFmpeg、GPU、内存、可用空间、Minecraft），为你的视频推荐设置，并告诉你播放用的命令。不用向导时：*添加视频* → *匹配视频宽高比* → *创建 .mcaddon*。如果**播放负载估计**显示为 *重*，请降低尺寸或 fps。
4. 遇到问题时，请看[已知问题](docs/KNOWN_ISSUES.md)（日文）。

### 校验下载的文件（SHA-256）

发布页上的每个文件都标有 SHA-256，它必须和你自己算出的值一致：
```powershell
Get-FileHash .\BlockVideoPlayer-vX.Y.Z-windows-x64.zip -Algorithm SHA256
```
```bash
sha256sum BlockVideoPlayer-vX.Y.Z-windows-x64.zip
```

## 🕺 MMD 舞蹈

MMD 模型（`.pmx`）和舞蹈（`.vmd`，或动作捕捉的 `.bvh`）可以用三种方式展示。展示包下载中三种都有，每一种都在一台 Windows 11 电脑上的游戏中播放并录制过。

| 展示方式 | 你会看到什么 | 在展示包中试试 |
|---|---|---|
| 方块人物（方块模式） | 用真正的方块拼成、高 56 格的人物随歌曲起舞。你可以绕着它走或飞。 | `/badapple:setup` → `/badapple:play mmd` |
| 玻璃展柜人物（图像模式） | 由骨骼驱动、带平滑贴图的人物，轻到可以播完一整首歌。`mmdcamera` 让镜头绕着人物转，再执行一次即可回到你的视角。 | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| 渲染视频（图像模式） | 在电脑上带阴影和轮廓线渲染好的舞蹈，在屏幕上播放（展示包中为 854×480、15 fps）。 | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

展示包需要启用**两个行为包**（方块模式和图像模式）。

**自己制作**
- **Windows 应用**：*添加 MMD 舞蹈* 可以选择模型、舞蹈、表情和口型、镜头和歌曲，再从三种展示方式中任选。
- **网页版转换工具**：用模型（`.pmx` 及其贴图文件夹）和舞蹈（`.vmd`）制作方块人物。
- **命令行**：`convert_image_mode.py`（玻璃展柜人物）、`scripts/render_mmd.py`（渲染视频）、`scripts/mmd_to_vox.py`（方块人物）。详见 [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md)（日文）。
- 模型、舞蹈和歌曲请只在其作者的使用条款允许的范围内使用。展示包使用了 Alicia Solid（ニコニ立体ちゃん，[使用条款](https://3d.nicovideo.jp/alicia/rule.html)）、来自 CMU Graphics Lab Motion Capture Database（mocap.cs.cmu.edu）的舞蹈，以及为这个附加包创作的音乐。

<p align="center">
  <img src="docs/images/v6.48/mmd.gif" alt="游戏内录制：平滑网格的 MMD 人物在红毯上跳舞" width="480">
  <br>
  <sub>Windows 应用还可以制作平滑网格的人物（图像模式，游戏内录制）。展示包中不包含这个人物</sub>
</p>

## 🖼 图像模式

图像模式把视频的帧作为贴图表放进资源包，并在一个平面屏幕实体上显示。由客户端切换帧，所以最高可以 30 fps 播放，而且不放置方块。可以在 Windows 应用或网页版转换工具中勾选 *同时生成贴图影像方式的附加内容* 来生成，也可以用 `convert_image_mode.py`（[docs/IMAGE_MODE.md](docs/IMAGE_MODE.md)，日文）。它已在一台 Windows 11 电脑上的游戏中验证过。

| | 方块模式 | 图像模式 |
|---|---|---|
| 外观 | 真正的方块：平面、3D、错觉画 | 平面屏幕上的视频 |
| fps | 最高 20 | 最高 30 |
| 开销 | 放置方块会给服务器带来负载 | 占用贴图内存 |
| 长度 | 长视频也不会变得很大 | 视频越长，需要的内存越多 |
| 适合 | 长视频、3D、方块感的外观 | 想要看起来流畅的短视频 |

30 fps 时的贴图内存（宽 × 高 × 4 字节 × 帧数）与附加包预算（Tier 1 150 MB、Tier 2 225 MB、Tier 5 800 MB）的对比：

| 尺寸 | 10 秒 | 30 秒 | 60 秒 |
|---|---|---|---|
| 64×36 | 2.6 MiB | 7.9 MiB | 16 MiB |
| 128×72 | 11 MiB | 32 MiB | 63 MiB |
| 256×144 | 42 MiB | 127 MiB（在 Tier 1 以内） | 253 MiB（超过 Tier 2） |
| 512×288 | 169 MiB（超过 Tier 1） | 506 MiB | 1,013 MiB（超过 Tier 5） |

声音按 4 秒一段播放，所以重新打开世界后，可能要等到下一段开始才有声音。图像模式的遥控器用**时钟**打开（方块模式用指南针）。对于长视频，转换器可以让你选择优先保持画面尺寸、流畅度还是长度。

## ✨ 功能

- 🧱 **真正的方块**：221 种真实方块的颜色（混凝土、陶瓦、羊毛、木板、原木、石头、矿石等），从游戏贴图中测量得到。每个场景会自动挑选颜色。
- 🔊 **声音保持同步**，暂停和跳转后也一样。
- 🧊 **可以绕着走的 3D 全息**：浮雕、挤出或圆润鼓起的人物，以及 MagicaVoxel（`.vox`）动画。
- 🪄 **错觉画**：按你的视角画出的人物，无论站在哪里看都像实体（对一位观看者是正确的）。
- 🕺 **MMD 舞蹈**：可做成方块人物、玻璃展柜人物或渲染视频。
- 🖼 **图像模式**：以贴图播放流畅的视频，最高 30 fps。
- 📺 **视频屏幕方块**：最多放置 16 个屏幕，每个播放自己的视频，可在屏幕上或用命令控制。图像模式还有**显示器**方块：桌面大小的电竞显示器，视频就在边框里播放。
- 🎚 **红石与效果**：视频屏幕可以在有红石信号时播放，用画面的颜色照亮房间，散发粒子，并在视频的指定时刻执行命令。
- 🎬 **影院与演出舞台**：用一条命令在屏幕周围建好场地，也可以制作已经带有场地的世界文件（`.mcworld`）。
- 🧭 **遥控器**：播放、暂停、停止、跳转、音量、下一个和上一个视频、视频列表。
- 🔓 **无需作弊，也无需开启实验性玩法**：只使用稳定版的 Script API。
- 🌐 附加包、Windows 应用和网页版转换工具都支持 **10 种语言**。
- ⚡ **GPU 转换**：支持 NVIDIA（CUDA）、AMD（ROCm / DirectML）和 Intel（DirectML）；用 CPU 也可以。

## ⌨ 命令

管理员可以使用这些命令（在单人世界中就是你自己）。`badapple` 和 `badapple_img` 是展示包的前缀，示例使用 `bvpsample` 和 `bvpsample3d`；你自己制作的附加包使用你在转换器中设置的前缀。

**方块模式**（`/badapple:`）

| 命令 | 作用 |
|---|---|
| `/badapple:setup [face\|wall\|ceiling] [align] [now]` | 放置屏幕。`wall` 像电视一样立在你前方 3 格处，`face` 朝你看的方向平铺在地面上，`ceiling` 放在你头顶的天花板上。会先显示边框让你确认；加上 `now` 则跳过确认。 |
| `/badapple:start` | 从头播放所选视频 |
| `/badapple:play <video ID>` | 播放一个视频 |
| `/badapple:stop` | 停止并清空屏幕 |
| `/badapple:list` | 列出视频 |
| `/badapple:remote` | 打开遥控器（也可以用指南针） |
| `/badapple:guide` | 获取说明书（如果没有指南针，也会给你一个） |
| `/badapple:render auto\|rect\|list\|block` | 选择放置方块的方式（默认 `auto`） |
| `/badapple:bench` | 为 `auto` 测量你设备上的放置速度 |
| `/badapple:stats` | 显示上次播放的实际 fps、服务器 TPS 和延迟 |
| `/badapple:film [speed] [seconds]` | 用预设的镜头运动拍摄屏幕；再执行一次即停止 |
| `/badapple:subtitles [on\|off]` | 为你自己显示或隐藏字幕（任何人都可以用这条命令） |
| `/badapple:myvolume [0-100]` | 设置你自己听到的视频音量（0～100；不加数值则显示当前值，任何人都可以用这条命令） |
| `/badapple:quality auto\|low\|medium\|high\|off` | 让播放适应附近的设备：`auto`（默认）会在附近有内存较小的手机或主机时降低画面的更新频率，`off` 则始终不降低 |
| `/badapple:stage cinema\|live [video ID]` | 在你面前建造影院或演出舞台，并用其中的屏幕播放视频。需要平坦的空地 |
| `/badapple:sync` | 为所有人重新对齐声音和画面，并显示服务器 TPS 和画面之前落后的时间 |
| `/badapple:screen`, `/badapple:screennear`, `/badapple:screenall`, `/badapple:screenset` | 按编号、最近的一个或全部来控制视频屏幕方块，也可以从命令方块执行（[屏幕命令](docs/SCREEN_COMMANDS.md)，日文） |

**图像模式**（`/badapple_img:`）

| 命令 | 作用 |
|---|---|
| `/badapple_img:setup [video ID] [face\|wall] [align]` | 放置屏幕 |
| `/badapple_img:start` | 从头播放 |
| `/badapple_img:play <video ID>` | 播放一个视频 |
| `/badapple_img:pause` / `/badapple_img:resume` | 暂停和继续 |
| `/badapple_img:stop` | 停止并隐藏屏幕 |
| `/badapple_img:seek <seconds>` | 跳到指定时间 |
| `/badapple_img:volume <0-100>` | 设置音量 |
| `/badapple_img:list` | 列出视频 |
| `/badapple_img:remote` | 打开遥控器（也可以用时钟） |
| `/badapple_img:stats` | 显示播放状态 |
| `/badapple_img:method a\|c` | 切换帧的显示方式（默认为 `a`） |
| `/badapple_img:mmdcamera` | 以 MMD 镜头的视角观看；再执行一次即停止 |
| `/badapple_img:film [speed] [seconds]` | 用预设的镜头运动拍摄屏幕；再执行一次即停止 |
| `/badapple_img:stage cinema\|live [video ID]` | 在你面前建造影院或演出舞台，并在其屏幕上播放视频，画面会自动放大到最多 64 格宽。需要平坦的空地 |

旧的写法 `/scriptevent badapple:setup` 仍然可用，需要开启作弊。

## 💻 系统要求

- **Minecraft 基岩版 1.26.10 或更新版本**（Windows、手机、主机）。只使用稳定版的 Script API（`@minecraft/server` 2.6.0、`@minecraft/server-ui` 2.0.0），所以不需要开启任何实验性玩法。对于 1.21.80 到 1.26.0，请在网页版转换工具中把 *Minecraft 版本* 设为 1.21.80–1.26.0 再生成（需要开启作弊并使用 `/scriptevent`）。
- **测试情况**：只在一台 Windows 11 电脑上测试过。手机、主机、Realms 和多人游戏尚未测试（[兼容性](docs/COMPATIBILITY.md)，日文）。
- **Windows 应用**：Windows 10 或 11。已包含 FFmpeg。
- **网页版转换工具**：较新的浏览器即可，无需安装任何东西。
- **从源代码运行**：Python 3.12 和 FFmpeg（在 PATH 中，或放在 `video_player_gui.py` 旁边）；命令行在 Linux 上也能运行。

## ❓ 常见问题

- **支持 Java 版吗？** 不支持，只支持基岩版。
- **能在游戏里直接播放我设备上的视频文件吗？** 不能。请先转换视频，再导入附加包。
- **卡顿，或者画面落后于声音？** 降低尺寸或 fps，并查看 `/badapple:stats`。更多内容见[已知问题](docs/KNOWN_ISSUES.md)（日文）。
- **屏幕没有出现？** 请同时启用行为包和资源包（展示包需要启用两个行为包），并在平坦、开阔的地面上执行 `setup`。
- **没有用上 GPU？** 查看日志中的 `Conversion device:` 一行（简体中文界面显示为“转换设备:”）。DirectML 需要 Python 3.12。

## 🧪 开发者信息

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python video_player_gui.py      # the converter GUI
python build_standalone.py      # the Windows EXE
```

- 转换器和附加包如何配合：[ARCHITECTURE.md](ARCHITECTURE.md)。设计上的决定：[DECISIONS.md](DECISIONS.md)。
- 哪些内容有自动测试、哪些在游戏中验证过：[docs/TESTING.md](docs/TESTING.md)。发布流程：[docs/RELEASING.md](docs/RELEASING.md)。
- 路线图、性能测试、所有命令行选项和版本历史都在[日文 README](README.ja.md) 中。各版本的变更：[CHANGELOG.md](CHANGELOG.md)。

## 📜 致谢与许可证

- MIT 许可证（[LICENSE](LICENSE)）。
- 只要你有权使用该视频，就可以分享制作出的附加包。请保留其中的 `LICENSE.txt`。
- 如果你发布播放器或转换工具的修改版，请使用不同于“Block & Image Video Player”的名称，以便大家区分。
- Windows 应用包含 FFmpeg（GPLv3，gyan.dev 的构建）。许可证和源代码的获取方式在 EXE 旁边的 `ffmpeg-license/` 中；FFmpeg 的源代码附在发布页中。
- 预览素材：[docs/images/v6.48/CREDITS.md](docs/images/v6.48/CREDITS.md)、[docs/images/genres/CREDITS.md](docs/images/genres/CREDITS.md) 和 [docs/images/curseforge/CREDITS.md](docs/images/curseforge/CREDITS.md)。
- 展示包中的 MMD：Alicia Solid（ニコニ立体ちゃん，[使用条款](https://3d.nicovideo.jp/alicia/rule.html)）；附加包中只包含由模型制作出的内容，不包含模型文件本身。舞蹈：CMU Graphics Lab Motion Capture Database（mocap.cs.cmu.edu）。
