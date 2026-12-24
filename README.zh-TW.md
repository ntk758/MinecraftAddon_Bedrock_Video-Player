# Block & Image Video Player + MMD Dance (Minecraft Bedrock)

<!-- 語言切換（每個 README 頁面都相同；tests/test_readme_languages.py） -->
<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <b>繁體中文</b> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**在 Minecraft 基岩版裡播放影片：可以用真正的方塊拼出來，也可以當成流暢的 30 fps 貼圖播放，聲音同步。** 一個工具就能產生兩種附加元件：*方塊模式*用真正的方塊畫出影片（平面螢幕、可以繞著走的 3D 全像、錯視畫舞者），*影像模式*則把影片當成貼圖在螢幕上播放。它還能把 MMD 模型和舞蹈做成會跳舞的人物。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Minecraft Bedrock](https://img.shields.io/badge/Minecraft-Bedrock-brightgreen.svg)](https://www.minecraft.net/)
[![Release](https://img.shields.io/github/v/release/ntk758/MinecraftAddon_Bedrock_Video-Player)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)
[![CI](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml/badge.svg)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml)

<p align="center">
  <img src="docs/images/demo.gif" alt="左：原始影片，右：同一部影片以 128×72 個 Minecraft 方塊呈現" width="800">
  <br>
  <sub>左：原始影片。右：同一部影片轉換成 128×72 個方塊，依照遊戲內的規則重建</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/cinema.gif" alt="遊戲內錄影：電影院的外觀，以及從座位上看到的放映中的螢幕" width="420">
  <img src="docs/images/v6.48/live.gif" alt="遊戲內錄影：有發光拱門的露天演出舞台正在播放 MMD 影片" width="420">
  <br>
  <sub><b>一個指令蓋好電影院或露天演出舞台</b>（遊戲內錄影，Windows 11, Minecraft 1.26.71）：<code>/badapple_img:stage cinema</code> 和 <code>/badapple_img:stage live</code> 會在螢幕周圍蓋好場地、播放你的影片，並把你送到座位上</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/projector.gif" alt="遊戲內錄影：投影機方塊把方塊組成的影片投到牆上" width="420">
  <img src="docs/images/v6.48/monitor.png" alt="桌上的顯示器方塊正在播放實拍影片" width="420">
  <br>
  <sub><b>投影機和顯示器方塊</b>（遊戲內錄影）：投影機把方塊組成的影片投到它所朝向的牆上，顯示器在桌面上播放影片（影像模式）。牆、桌子和布景是為了拍攝而搭建的</sub>
</p>

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="遊戲內錄影：用真正的方塊拼成的人物在跳 MMD 舞蹈" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="遊戲內錄影：玻璃展示櫃裡的 MMD 人物，鏡頭環繞拍攝" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="遊戲內錄影：帶有陰影和輪廓線的 MMD 算繪影片" height="200">
  <br>
  <sub><b>同一段 MMD 舞蹈，三種展示方式</b>（遊戲內錄影，Windows 11，Minecraft 1.26.65）：真正方塊拼成的人物、搭配環繞鏡頭的玻璃展示櫃人物，以及算繪影片。三種都收錄在展示包下載中</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_trompe.gif" alt="遊戲內錄影：依玩家視角畫在地面和牆上的舞者" width="640">
  <br>
  <sub><b>隨視角變化的錯視畫</b>（遊戲內錄影）：這位舞者並不是用方塊蓋出來的。她依照你眼睛看到的樣子被畫在地面和牆上，你走動時會重新繪製</sub>
</p>

<p align="center">
  <img src="docs/images/genres/genre_mountain.gif" alt="山景畫面：原始影片、方塊模式和影像模式" width="420">
  <img src="docs/images/genres/genre_fire.gif" alt="火焰畫面：原始影片、方塊模式和影像模式" width="420">
  <br>
  <sub>原始影片、方塊模式（128×72，20 fps）和影像模式（256×144，30 fps），皆為遊戲內錄影。素材來自 Wikimedia Commons（<a href="docs/images/genres/CREDITS.md">出處與授權</a>）</sub>
</p>

<p align="center">
  <img src="docs/images/hologram_inflate.gif" alt="3D 全像：圓潤鼓起的剪影" height="200">
  <img src="docs/images/hologram_relief.gif" alt="3D 全像：把亮度變成深度" height="200">
  <br>
  <sub>可以繞著走的 3D 全像：膨脹剪影和浮雕</sub>
</p>

> 整個專案（轉換器、附加元件腳本、GUI 以及這些 README 頁面）都是由 AI 設計與撰寫的。本頁的翻譯也由 AI 完成，尚未經過母語人士校對。

## 🚀 快速開始

**A. 試玩展示包（不需轉換，約 3 分鐘）**
1. 從[最新版本](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)下載 `BlockVideoPlayer-vX.Y.Z-showcase.mcaddon`，開啟它即可匯入 Minecraft。它會加入兩個行為包和兩個資源包。
2. 建立一個測試世界（超平坦最合適），並啟用**兩個行為包**：*Block Video Player* 和 *Block Video Player (Image)*。對應的資源包會一起啟用。作弊可以維持關閉。
3. 站在平坦、開闊的地面上（方塊螢幕會**取代所在位置的方塊**）。執行 `/badapple:setup wall`，再執行 `/badapple:play screen`。使用指南針即可開啟遙控器。
4. MMD 舞蹈和其他示範請看下方的 [MMD 舞蹈](#-mmd-舞蹈)一節以及 [docs/curseforge/showcase.md](docs/curseforge/showcase.md)。

發布頁面還有較小的範例：`BlockVideoPlayer-sample-vX.Y.Z.mcaddon`（平面）和 `BlockVideoPlayer-sample-3d-vX.Y.Z.mcaddon`（3D 全像）。它們各有一個行為包和一個資源包，兩個都要啟用。從 v6.48.1 起，它們的指令分別以 `/bvpsample:` 和 `/bvpsample3d:` 開頭（例如 `/bvpsample:setup`、`/bvpsample3d:setup`），因此可以放在同一個世界裡。

你也可以從創造模式物品欄（*物品*）放置一個**影片螢幕**方塊，不用指令就能用它選擇並播放影片。最多 16 個螢幕可以各自播放不同的影片（[螢幕系統](docs/SCREEN_SYSTEM.md)，日文）。

<p align="center">
  <img src="docs/images/v6.48/new_blocks.png" alt="由左至右：投影機、影片螢幕、顯示器方塊" width="560">
  <br>
  <sub>由左至右：投影機、影片螢幕、顯示器方塊</sub>
</p>

**B. 在瀏覽器中轉換自己的影片（不需安裝，測試版）**
- 開啟[網頁版轉換工具](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/)，選擇影片，然後按下 *建立 .mcaddon*。支援 Windows、Mac、Linux、Chromebook 和手機，你的影片不會離開瀏覽器。
- 圖片（靜態方塊畫）、相機拍攝的片段、MagicaVoxel 動畫（`.vox`）以及搭配舞蹈的 MMD 模型（`.pmx` + `.vmd`）也都可以。產生之後，你可以把它在 Minecraft 中的樣子和原始影片並排預覽。
- 點選影片的「編輯」，可以在產生之前於時間軸上剪輯、選擇螢幕的形狀並加上字幕。
- 它只用 CPU 轉換，所以長影片用 Windows 應用程式比較快。頁面支援 10 種語言，只統計頁面開啟次數和完成的附加元件數量（GoatCounter，不使用 Cookie，不記錄檔名或影片；可以在頁面上關閉）。

**C. 在 Windows 上轉換（更快，選項更多）**
1. 從[最新版本](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)下載並解壓縮 `BlockVideoPlayer-vX.Y.Z-windows-x64.zip`，執行 `BlockVideoPlayer.exe`（不需要 Python）。如果 Windows 顯示「Windows 已保護您的電腦」，這是因為 EXE 沒有程式碼簽章：請先依下方說明核對 SHA-256，一致時再選擇*其他資訊*（More info）→ *仍要執行*（Run anyway）；不一致時請不要執行。
2. FFmpeg 已包含在 zip 中（EXE 旁邊的 `ffmpeg.exe`），不需要另外安裝。v6.44.0 及更早的版本需要另外準備：執行 `winget install Gyan.FFmpeg`。
3. 第一次執行時的新手導覽會檢查你的電腦（FFmpeg、GPU、記憶體、可用空間、Minecraft），為你的影片建議設定，並告訴你播放用的指令。不使用導覽時：*新增影片* → *配合影片長寬比* → *建立 .mcaddon*。如果**播放負載估計**顯示為 *重*，請降低尺寸或 fps。
4. 遇到問題時，請參考[已知問題](docs/KNOWN_ISSUES.md)（日文）。

### 驗證下載的檔案（SHA-256）

發布頁面上的每個檔案都標示了 SHA-256，它必須和你自己算出的值相同：
```powershell
Get-FileHash .\BlockVideoPlayer-vX.Y.Z-windows-x64.zip -Algorithm SHA256
```
```bash
sha256sum BlockVideoPlayer-vX.Y.Z-windows-x64.zip
```

## 🕺 MMD 舞蹈

MMD 模型（`.pmx`）和舞蹈（`.vmd`，或動作捕捉的 `.bvh`）可以用三種方式展示。展示包下載中三種都有，每一種都在一台 Windows 11 電腦上的遊戲中播放並錄影過。

| 展示方式 | 你會看到什麼 | 在展示包中試試看 |
|---|---|---|
| 方塊人物（方塊模式） | 用真正的方塊拼成、高 56 格的人物隨著歌曲起舞。你可以繞著它走或飛。 | `/badapple:setup` → `/badapple:play mmd` |
| 玻璃展示櫃人物（影像模式） | 由骨架驅動、帶有平滑貼圖的人物，輕到可以播完一整首歌。`mmdcamera` 讓鏡頭繞著人物轉，再執行一次就能回到你的視角。 | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| 算繪影片（影像模式） | 在電腦上加上陰影和輪廓線算繪好的舞蹈，在螢幕上播放（展示包中為 854×480、15 fps）。 | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

展示包需要啟用**兩個行為包**（方塊模式和影像模式）。

**自己製作**
- **Windows 應用程式**：*新增 MMD 舞蹈* 可以選擇模型、舞蹈、表情和口型、鏡頭和歌曲，再從三種展示方式中任意挑選。
- **網頁版轉換工具**：用模型（`.pmx` 及其貼圖資料夾）和舞蹈（`.vmd`）製作方塊人物。
- **命令列**：`convert_image_mode.py`（玻璃展示櫃人物）、`scripts/render_mmd.py`（算繪影片）、`scripts/mmd_to_vox.py`（方塊人物）。詳見 [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md)（日文）。
- 模型、舞蹈和歌曲請只在原作者的使用條款允許的範圍內使用。展示包使用了 Alicia Solid（ニコニ立体ちゃん，[使用條款](https://3d.nicovideo.jp/alicia/rule.html)）、來自 CMU Graphics Lab Motion Capture Database（mocap.cs.cmu.edu）的舞蹈，以及為這個附加元件創作的音樂。

<p align="center">
  <img src="docs/images/v6.48/mmd.gif" alt="遊戲內錄影：平滑網格的 MMD 人物在紅毯上跳舞" width="480">
  <br>
  <sub>Windows 應用程式還可以製作平滑網格的人物（影像模式，遊戲內錄影）。展示包中不包含這個人物</sub>
</p>

## 🖼 影像模式

影像模式把影片的影格做成貼圖表放進資源包，並在一個平面螢幕實體上顯示。由用戶端切換影格，所以最高可以 30 fps 播放，而且不會放置方塊。可以在 Windows 應用程式或網頁版轉換工具中勾選 *同時生成貼圖影像方式的附加內容* 來產生，也可以用 `convert_image_mode.py`（[docs/IMAGE_MODE.md](docs/IMAGE_MODE.md)，日文）。它已在一台 Windows 11 電腦上的遊戲中驗證過。

| | 方塊模式 | 影像模式 |
|---|---|---|
| 外觀 | 真正的方塊：平面、3D、錯視畫 | 平面螢幕上的影片 |
| fps | 最高 20 | 最高 30 |
| 負擔 | 放置方塊會增加伺服器負載 | 佔用貼圖記憶體 |
| 長度 | 長影片也不會變得很大 | 影片越長，需要的記憶體越多 |
| 適合 | 長影片、3D、方塊風格的外觀 | 想要看起來流暢的短影片 |

30 fps 時的貼圖記憶體（寬 × 高 × 4 位元組 × 影格數）與附加元件預算（Tier 1 150 MB、Tier 2 225 MB、Tier 5 800 MB）的比較：

| 尺寸 | 10 秒 | 30 秒 | 60 秒 |
|---|---|---|---|
| 64×36 | 2.6 MiB | 7.9 MiB | 16 MiB |
| 128×72 | 11 MiB | 32 MiB | 63 MiB |
| 256×144 | 42 MiB | 127 MiB（在 Tier 1 以內） | 253 MiB（超過 Tier 2） |
| 512×288 | 169 MiB（超過 Tier 1） | 506 MiB | 1,013 MiB（超過 Tier 5） |

聲音以每 4 秒一段播放，所以重新開啟世界後，可能要等到下一段開始才會有聲音。影像模式的遙控器用**時鐘**開啟（方塊模式用指南針）。對於長影片，轉換器可以讓你選擇優先保留畫面尺寸、流暢度還是長度。

## ✨ 功能

- 🧱 **真正的方塊**：221 種真實方塊的顏色（混凝土、陶土、羊毛、木材、原木、石頭、礦石等），從遊戲貼圖中測量而來。每個場景會自動挑選顏色。
- 🔊 **聲音保持同步**，暫停和跳轉之後也一樣。
- 🧊 **可以繞著走的 3D 全像**：浮雕、擠出或圓潤鼓起的人物，以及 MagicaVoxel（`.vox`）動畫。
- 🪄 **錯視畫**：依你的視角畫出的人物，不論站在哪裡看都像實體（對一位觀看者而言是正確的）。
- 🕺 **MMD 舞蹈**：可做成方塊人物、玻璃展示櫃人物或算繪影片。
- 🖼 **影像模式**：以貼圖播放流暢的影片，最高 30 fps。
- 📺 **影片螢幕方塊**：最多放置 16 個螢幕，每個播放自己的影片，可以在螢幕上或用指令操作。影像模式還有**顯示器**方塊：桌面大小的電競顯示器，影片就在邊框裡播放。
- 🎚 **紅石與效果**：影片螢幕可以在有紅石訊號時播放，用畫面的顏色照亮房間，散發粒子，並在影片的指定時間執行指令。
- 🎬 **電影院與演出舞台**：用一個指令在螢幕周圍蓋好場地，也可以製作已經附有場地的世界檔案（`.mcworld`）。
- 🧭 **遙控器**：播放、暫停、停止、跳轉、音量、下一部和上一部影片、影片清單。
- 🔓 **不需作弊，也不需開啟實驗性玩法**：只使用穩定版的 Script API。
- 🌐 附加元件、Windows 應用程式和網頁版轉換工具都支援 **10 種語言**。
- ⚡ **GPU 轉換**：支援 NVIDIA（CUDA）、AMD（ROCm / DirectML）和 Intel（DirectML）；用 CPU 也可以。

## ⌨ 指令

管理員可以使用這些指令（在單人世界中就是你自己）。`badapple` 和 `badapple_img` 是展示包的前綴，範例使用 `bvpsample` 和 `bvpsample3d`；你自己製作的附加元件使用你在轉換器中設定的前綴。

**方塊模式**（`/badapple:`）

| 指令 | 作用 |
|---|---|
| `/badapple:setup [face\|wall\|ceiling] [align] [now]` | 放置螢幕。`wall` 會像電視一樣立在你前方 3 格處，`face` 朝你看的方向平鋪在地面上，`ceiling` 放在你頭頂的天花板上。會先顯示外框讓你確認；加上 `now` 就跳過確認。 |
| `/badapple:start` | 從頭播放所選的影片 |
| `/badapple:play <video ID>` | 播放一部影片 |
| `/badapple:stop` | 停止並清空螢幕 |
| `/badapple:list` | 列出影片 |
| `/badapple:remote` | 開啟遙控器（也可以用指南針） |
| `/badapple:guide` | 取得說明書（如果沒有指南針，也會給你一個） |
| `/badapple:render auto\|rect\|list\|block` | 選擇放置方塊的方式（預設為 `auto`） |
| `/badapple:bench` | 為 `auto` 測量你裝置上的放置速度 |
| `/badapple:stats` | 顯示上次播放的實際 fps、伺服器 TPS 和延遲 |
| `/badapple:film [speed] [seconds]` | 用預設的鏡頭運鏡拍攝螢幕；再執行一次即停止 |
| `/badapple:subtitles [on\|off]` | 為你自己顯示或隱藏字幕（任何人都可以使用這個指令） |
| `/badapple:myvolume [0-100]` | 設定你自己聽到的影片音量（0～100；不加數值則顯示目前的值，任何人都可以使用這個指令） |
| `/badapple:quality auto\|low\|medium\|high\|off` | 讓播放配合附近的裝置：`auto`（預設）會在附近有記憶體較小的手機或主機時降低畫面的更新頻率，`off` 則一律不降低 |
| `/badapple:stage cinema\|live [video ID]` | 在你面前建造電影院或演出舞台，並用其中的螢幕播放影片。需要平坦的空地 |
| `/badapple:sync` | 為所有人重新對齊聲音和畫面，並顯示伺服器 TPS 和畫面之前落後的時間 |
| `/badapple:screen`, `/badapple:screennear`, `/badapple:screenall`, `/badapple:screenset` | 依編號、最近的一個或全部來操作影片螢幕方塊，也可以從指令方塊執行（[螢幕指令](docs/SCREEN_COMMANDS.md)，日文） |

**影像模式**（`/badapple_img:`）

| 指令 | 作用 |
|---|---|
| `/badapple_img:setup [video ID] [face\|wall] [align]` | 放置螢幕 |
| `/badapple_img:start` | 從頭播放 |
| `/badapple_img:play <video ID>` | 播放一部影片 |
| `/badapple_img:pause` / `/badapple_img:resume` | 暫停與繼續 |
| `/badapple_img:stop` | 停止並隱藏螢幕 |
| `/badapple_img:seek <seconds>` | 跳到指定時間 |
| `/badapple_img:volume <0-100>` | 設定音量 |
| `/badapple_img:list` | 列出影片 |
| `/badapple_img:remote` | 開啟遙控器（也可以用時鐘） |
| `/badapple_img:stats` | 顯示播放狀態 |
| `/badapple_img:method a\|c` | 切換影格的顯示方式（預設為 `a`） |
| `/badapple_img:mmdcamera` | 以 MMD 鏡頭的視角觀看；再執行一次即停止 |
| `/badapple_img:film [speed] [seconds]` | 用預設的鏡頭運鏡拍攝螢幕；再執行一次即停止 |
| `/badapple_img:stage cinema\|live [video ID]` | 在你面前建造電影院或演出舞台，並在其螢幕上播放影片，畫面會自動放大到最多 64 格寬。需要平坦的空地 |

舊的寫法 `/scriptevent badapple:setup` 仍然可以使用，需要開啟作弊。

## 💻 系統需求

- **Minecraft 基岩版 1.26.10 或更新版本**（Windows、手機、主機）。只使用穩定版的 Script API（`@minecraft/server` 2.6.0、`@minecraft/server-ui` 2.0.0），所以不需要開啟任何實驗性玩法。若要用於 1.21.80 到 1.26.0，請在網頁版轉換工具中把 *Minecraft 版本* 設為 1.21.80–1.26.0 再產生（需要開啟作弊並使用 `/scriptevent`）。
- **測試情況**：只在一台 Windows 11 電腦上測試過。手機、主機、Realms 和多人遊戲尚未測試（[相容性](docs/COMPATIBILITY.md)，日文）。
- **Windows 應用程式**：Windows 10 或 11。已包含 FFmpeg。
- **網頁版轉換工具**：較新的瀏覽器即可，不需安裝任何東西。
- **從原始碼執行**：Python 3.12 和 FFmpeg（在 PATH 中，或放在 `video_player_gui.py` 旁邊）；命令列在 Linux 上也能執行。

## ❓ 常見問題

- **支援 Java 版嗎？** 不支援，只支援基岩版。
- **能在遊戲裡直接播放我裝置上的影片檔嗎？** 不行。請先轉換影片，再匯入附加元件。
- **卡頓，或畫面落後於聲音？** 降低尺寸或 fps，並查看 `/badapple:stats`。更多內容請見[已知問題](docs/KNOWN_ISSUES.md)（日文）。
- **螢幕沒有出現？** 請同時啟用行為包和資源包（展示包需要啟用兩個行為包），並在平坦、開闊的地面上執行 `setup`。
- **沒有用到 GPU？** 查看記錄中的 `Conversion device:` 一行（繁體中文介面顯示為「轉換裝置:」）。DirectML 需要 Python 3.12。

## 🧪 開發者資訊

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python video_player_gui.py      # the converter GUI
python build_standalone.py      # the Windows EXE
```

- 轉換器和附加元件如何搭配運作：[ARCHITECTURE.md](ARCHITECTURE.md)。設計上的決定：[DECISIONS.md](DECISIONS.md)。
- 哪些部分有自動測試、哪些在遊戲中驗證過：[docs/TESTING.md](docs/TESTING.md)。發布流程：[docs/RELEASING.md](docs/RELEASING.md)。
- 路線圖、效能測試、所有命令列選項和版本歷史都在[日文 README](README.ja.md) 中。各版本的變更：[CHANGELOG.md](CHANGELOG.md)。

## 📜 致謝與授權

- MIT 授權（[LICENSE](LICENSE)）。
- 只要你有權使用該影片，就可以分享製作出的附加元件。請保留其中的 `LICENSE.txt`。
- 如果你發布播放器或轉換工具的修改版，請使用不同於「Block & Image Video Player」的名稱，以便大家區分。
- Windows 應用程式包含 FFmpeg（GPLv3，gyan.dev 的建置）。授權條款與原始碼的取得方式在 EXE 旁邊的 `ffmpeg-license/` 中；FFmpeg 的原始碼附在發行頁中。
- 預覽素材：[docs/images/v6.48/CREDITS.md](docs/images/v6.48/CREDITS.md)、[docs/images/genres/CREDITS.md](docs/images/genres/CREDITS.md) 和 [docs/images/curseforge/CREDITS.md](docs/images/curseforge/CREDITS.md)。
- 展示包中的 MMD：Alicia Solid（ニコニ立体ちゃん，[使用條款](https://3d.nicovideo.jp/alicia/rule.html)）；附加元件中只包含由模型製作出的內容，不包含模型檔案本身。舞蹈：CMU Graphics Lab Motion Capture Database（mocap.cs.cmu.edu）。
