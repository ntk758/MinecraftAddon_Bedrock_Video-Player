# Block & Image Video Player + MMD Dance (Minecraft Bedrock)

<!-- 言語の切り替え (README の各言語で同じ。tests/test_readme_languages.py) -->
<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <b>日本語</b> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a>
</p>

- **MMD (`.pmx` + `.vmd`) に対応**: MMD のモデルと踊りを、踊る人形にできます ([MMD のダンス](#-mmd-のダンス--mmd-dance))。
- **実験的機能は不要**: 「試験的な機能」をすべて切ったまま動きます。チートも不要です (Minecraft 1.26.10 以降)。
- **ブラウザで変換**: [ブラウザ版の変換ツール](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/) は Windows・Mac・Linux・Chromebook・スマートフォンで動き、インストールはいりません。
- **オープンソース**: MIT ライセンス。コードはすべてこのリポジトリにあります。
- **動作を確認した版**: Windows 11 の PC・Minecraft 統合版 1.26.71。スマートフォン・ゲーム機はまだ確かめていません。

**動画を、本物のブロックでも、なめらかな 30 fps の映像でも。** 1 つのツールで、ブロックで描く「ブロックモード」と、テクスチャで映す「画像モード」の両方のアドオンを作れます (1 つのファイルにまとめることもできます)。
**Videos in Minecraft Bedrock — as real blocks, or as smooth 30 fps textures.** One tool builds both kinds of add-on (optionally in one file).

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![Minecraft Bedrock](https://img.shields.io/badge/Minecraft-Bedrock-brightgreen.svg)](https://www.minecraft.net/)
[![Release v6.48.1](https://img.shields.io/badge/Release-v6.48.1-blue.svg)](#-releases)
[![CI](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml/badge.svg)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml)
[![AI Generated](https://img.shields.io/badge/Made%20by-AI-blueviolet.svg)](#)

<p align="center">
  <img src="docs/images/demo.gif" alt="左: 元映像 / 右: 128×72 ブロックに変換した映像 (Left: source video, right: converted to 128×72 Minecraft blocks)" width="800">
  <br>
  <sub>左: 元映像 / 右: 128×72 ブロックに変換した映像 (ゲーム内と同じ規則で復元した画面) — Left: source / Right: converted to blocks</sub>
  <br><br>
  <img src="docs/images/hologram_inflate.gif" alt="3D ホログラム: シルエットを丸くふくらませた立体 (3D hologram, inflate)" height="200">
  <img src="docs/images/hologram_relief.gif" alt="3D ホログラム: 明るさを奥行きにした立体レリーフ (3D hologram, relief)" height="200">
  <br>
  <sub>3D ホログラム (inflate / relief)。変換したデータをゲーム内と同じ規則で組み立て、斜め上から描いた絵 — 3D holograms rebuilt with the in-game rules</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/cinema.gif" alt="ゲーム内の録画: 映画館の外観と、客席から見た上映中の画面 (In-game recording: the cinema from outside, then its screen seen from the seats)" width="420">
  <img src="docs/images/v6.48/live.gif" alt="ゲーム内の録画: 光るアーチのライブ会場で MMD の動画を再生 (In-game recording: the open-air live stage with glowing arches playing an MMD video)" width="420">
  <br>
  <sub><b>コマンド 1 つで映画館とライブ会場</b> (ゲーム内の録画、Windows 11, Minecraft 1.26.71): <code>/badapple_img:stage cinema</code> か <code>/badapple_img:stage live</code> で、画面のまわりに会場を建てて動画を流し、客席へ移ります —
  <b>A cinema or an open-air live stage with one command</b> (in-game recordings, Windows 11, Minecraft 1.26.71): <code>/badapple_img:stage cinema</code> and <code>/badapple_img:stage live</code> build the venue around the screen, play your video and move you to a seat</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/projector.gif" alt="ゲーム内の録画: プロジェクターが壁に映した、ブロックの映像 (In-game recording: a Projector block putting a video made of blocks on a wall)" width="420">
  <img src="docs/images/v6.48/monitor.png" alt="机の上のモニターのブロックで実写の映像を再生 (The Monitor block on a desk playing live-action footage)" width="420">
  <br>
  <sub><b>プロジェクターとモニターのブロック</b> (ゲーム内で撮影): プロジェクターは向けた壁にブロックの映像を映し、モニターは机の上で動画を流します (画像モード)。壁・机・まわりの物は、撮影のために置いたものです —
  <b>Projector and Monitor blocks</b> (recorded in game): the Projector puts a video made of blocks on the wall it faces, and the Monitor plays videos on a desk (image mode). The wall, the desk and the scenery were built for the pictures</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_walk.gif" alt="ゲーム内の録画: 丸くふくらませた人型の立体が歩く (In-game recording: inflated walking figure)" height="220">
  <img src="docs/images/ingame_relief.gif" alt="ゲーム内の録画: 波打つ立体レリーフ (In-game recording: animated relief)" height="220">
  <img src="docs/images/ingame_bounce.gif" alt="ゲーム内の録画: 跳ねる MagicaVoxel のボール (In-game recording: bouncing MagicaVoxel ball)" height="220">
  <br>
  <sub><b>実際のゲーム内の録画</b> (Minecraft 統合版 Windows 11、v6.5.0 の 3D サンプル: 人型 / レリーフ / MagicaVoxel)。レリーフで一瞬見える穴は、1 フレームの描画が何 tick にもまたがったときの途中の状態で、v6.5.1 で「新しいブロックを先に置き、空気にするのは最後」に直しました —
  <b>Real in-game recording</b> (Windows 11, v6.5.0 3D sample). The brief holes in the relief are frames still being drawn across several ticks; fixed in v6.5.1 by placing new blocks before clearing old ones</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_trompe.gif" alt="ゲーム内の録画: 視点に合わせただまし絵。背景のアニメの前で人物が踊り、歩き回っても立って見える (In-game recording: view-dependent trompe-l'oeil dancer in front of an animated background)" width="640">
  <br>
  <sub><b>視点に合わせただまし絵</b> (ゲーム内の録画、Windows 11、v6.21.0 の試験用アドオン。自作の踊る人物と見本アニメ)。人物はブロックで置かず、見ている人の目から見たとおりに床と壁に描き、歩くと描き直すので、正面からも斜めからも立って見えます (正しく見えるのは 1 人。録画の色は OBS で白っぽくなっていたので明るさだけ補正) —
  <b>View-dependent trompe-l'oeil</b> (real in-game recording): the dancer is not built from blocks but painted on the floor and walls exactly as the player's eye sees it, and repainted as they walk</sub>
</p>

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="ゲーム内の録画: 本物のブロックで踊る MMD の人形 (In-game recording: MMD dance as a figure of real blocks)" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="ゲーム内の録画: ガラスケースの MMD の人形と回るカメラ (In-game recording: MMD figure in a glass case with the orbit camera)" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="ゲーム内の録画: 影と輪郭線をつけて描いた MMD の動画 (In-game recording: rendered MMD video)" height="200">
  <br>
  <sub><b>MMD のダンスを 3 通りで</b> (ゲーム内の録画、Windows 11・Minecraft 1.26.65、v6.44.0 の showcase): 本物のブロックの人形 (<code>/badapple:play mmd</code>)、ガラスケースの人形と回るカメラ (<code>/badapple_img:mmdcamera</code>)、描いた動画 (<code>/badapple_img:play mmd_video</code>)。モデル: ニコニ立体ちゃん (<a href="https://3d.nicovideo.jp/alicia/rule.html">利用規約</a>)、ダンス: CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu) —
  <b>One MMD dance, three ways</b> (real in-game recordings): a figure of real blocks, a glass-case figure with an orbit camera, and a rendered video. Commands: <a href="docs/curseforge/showcase.md">docs/curseforge/showcase.md</a></sub>
</p>

<p align="center">
  <img src="docs/images/genres/genre_mountain.gif" alt="山の風景: 元の映像・ブロックモード・画像モードの比較 (Mountain: source, block mode, image mode)" width="420">
  <img src="docs/images/genres/genre_sunset.gif" alt="海の夕日: 元の映像・ブロックモード・画像モードの比較 (Sunset sea: source, block mode, image mode)" width="420">
  <br>
  <img src="docs/images/genres/genre_animal.gif" alt="動物: 元の映像・ブロックモード・画像モードの比較 (Wildlife: source, block mode, image mode)" width="420">
  <img src="docs/images/genres/genre_city.gif" alt="街のタイムラプス: 元の映像・ブロックモード・画像モードの比較 (City time-lapse: source, block mode, image mode)" width="420">
  <br>
  <img src="docs/images/genres/genre_space.gif" alt="宇宙: 元の映像・ブロックモード・画像モードの比較 (Space: source, block mode, image mode)" width="420">
  <img src="docs/images/genres/genre_animation.gif" alt="アニメーション: 元の映像・ブロックモード・画像モードの比較 (Animation: source, block mode, image mode)" width="420">
  <br>
  <img src="docs/images/genres/genre_fire.gif" alt="炎: 元の映像・ブロックモード・画像モードの比較 (Fire: source, block mode, image mode)" width="420">
  <img src="docs/images/genres/genre_night.gif" alt="夜景: 元の映像・ブロックモード・画像モードの比較 (Night city: source, block mode, image mode)" width="420">
  <br>
  <sub><b>ジャンル別の見え方</b> (ゲーム内の録画、Windows 11、v6.37.0)。左から元の映像、ブロックモード (128×72、20 fps、<code>--flat-areas smooth</code>。宇宙だけ <code>off</code>)、画像モード (256×144、30 fps)。v6.37.0 の画像モードは再生の最初の約 1.5 秒、画面が横を向いていた (v6.37.1 で修正) ので、どれもそこから後を切り出しています。素材はすべて Wikimedia Commons の CC0・パブリックドメイン・CC BY の映像です (<a href="docs/images/genres/CREDITS.md">出典とライセンス</a>) —
  <b>How different kinds of footage look</b> (real in-game recordings, Windows 11, v6.37.0): source, block mode (128×72, 20 fps, <code>--flat-areas smooth</code>; <code>off</code> for space) and image mode (256×144, 30 fps). In v6.37.0 the image-mode screen faced sideways for about the first 1.5 s of a play (fixed in v6.37.1), so every clip starts after that point. All footage is CC0, public domain or CC BY from Wikimedia Commons (<a href="docs/images/genres/CREDITS.md">credits and licenses</a>)</sub>
</p>

**▶ すぐ試す / Try it now:** [リリースページ](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) から `BlockVideoPlayer-sample-v6.48.1.mcaddon` (サンプル映像入り) や `BlockVideoPlayer-sample-3d-v6.48.1.mcaddon` (3D ホログラムのサンプル) をダウンロードしてインポートするだけで再生できます。`BlockVideoPlayer-v6.48.1-showcase.mcaddon` (ショーケース) には、ブロックモードのデモと MMD の 3 つの見せ方 (ブロックの人形・ガラスケースの人物・描いた見せ場) が 1 つに入っています (ビヘイビアーパックを 2 つ有効にします。コマンドは [docs/curseforge/showcase.md](docs/curseforge/showcase.md))。自分の動画を変換するときは Windows 用の `BlockVideoPlayer-v6.48.1-windows-x64.zip` (Python 不要) を使ってください。
Download the sample add-on or the Windows app (no Python needed) from the [latest release](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest).

> **画像モード (30 fps のテクスチャ再生、新しい方式)** — Windows 版・ブラウザ版の「画像モードのアドオンも作る」か `convert_image_mode.py` で作れます。ブロックモードと同じ操作 (コマンド・時計のリモコン・音量・シーク・10 言語) に対応し、長い動画では画質・なめらかさ・長さのどれを優先するかを選べます。
> **Image mode (30 fps texture playback, new)**: same controls as block mode (commands, remote on a clock, volume, seek, 10 languages); for long videos choose whether to keep picture quality, smoothness or length.

[日本語の説明](#日本語-japanese) | [変更履歴 / Changelog](CHANGELOG.md)

## 🚀 クイックスタート / Quick start

**A. サンプルを試す (変換は不要・約 3 分) / Try the sample (no conversion)**
1. [最新リリース](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) から `BlockVideoPlayer-sample-v6.48.1.mcaddon` (平面) か `BlockVideoPlayer-sample-3d-v6.48.1.mcaddon` (3D) をダウンロードし、ダブルクリックで Minecraft (統合版) にインポートします。
   Download a sample `.mcaddon` from the [latest release](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) and double-click it to import it into Minecraft Bedrock.
2. 新しいワールドを作り、**ビヘイビアーパックとリソースパックの両方** を有効にします (スーパーフラットがおすすめ)。**チートは不要** です (v6.31.0 以前の版はチートが必要)。
   Create a world with **both** the Behavior Pack and the Resource Pack enabled (a superflat world works best). **Cheats are not needed** (versions up to v6.31.0 need cheats).
3. 平らな場所でチャットに、平面のサンプルは `/bvpsample:setup` → `/bvpsample:start`、3D のサンプルは `/bvpsample3d:setup` → `/bvpsample3d:start`。コンパスを使うとリモコンが開きます。v6.48.0 までのサンプルとショーケースは `/badapple:setup` → `/badapple:start` です (v6.31.0 以前の版は `/scriptevent badapple:setup` → `/scriptevent badapple:start`)。
   Run `/bvpsample:setup` then `/bvpsample:start` (flat sample), or `/bvpsample3d:setup` then `/bvpsample3d:start` (3D sample). Use a compass to open the remote control. Samples up to v6.48.0 and the showcase use `/badapple:` instead (up to v6.31.0: `/scriptevent badapple:setup`).
4. (v6.41.0 から・PC の実機で確認) クリエイティブのインベントリの「アイテム」から (v6.45.0 からは、サバイバルでも作業台で鉄インゴット 4・板ガラス 4・レッドストーン 1 から作って) **ビデオスクリーン** を置いて使うと、コマンド無しで動画を選んで再生できます。いくつでも (16 個まで) 置けて、それぞれ別の動画を流せます ([スクリーンシステム](docs/SCREEN_SYSTEM.md))
   (Since v6.41.0; checked in game on a Windows 11 PC — phones, consoles and multiplayer not yet) Place a **Video Screen** block from the creative inventory (*Items*), or, since v6.45.0, craft it in survival (4 iron ingots, 4 glass panes, 1 redstone dust), and use it to pick and play a video without commands. Up to 16 screens can each play their own video ([Screen System](docs/SCREEN_SYSTEM.md)).

<p align="center">
  <img src="docs/images/v6.48/new_blocks.png" alt="左からプロジェクター、ビデオスクリーン、モニターのブロック (From left: the Projector, Video Screen and Monitor blocks)" width="560">
  <br>
  <sub>左からプロジェクター、ビデオスクリーン、モニターのブロック (From left: the Projector, Video Screen and Monitor blocks)</sub>
</p>

**B. 自分の動画を変換する (Windows) / Convert your own video (Windows)**
1. [最新リリース](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) の `BlockVideoPlayer-v6.48.1-windows-x64.zip` を解凍し、`BlockVideoPlayer.exe` を起動します (Python は不要)。**FFmpeg は同梱** しているので、別に入れる必要はありません (v6.44.0 までの zip では別に必要です: `winget install Gyan.FFmpeg`)。
   Unzip `BlockVideoPlayer-v6.48.1-windows-x64.zip` and run `BlockVideoPlayer.exe` (no Python needed). **FFmpeg is included**, so you do not need to install it (zips up to v6.44.0 need it separately: `winget install Gyan.FFmpeg`).
   **「Windows によって PC が保護されました」と出たら:** EXE にコード署名が無いためです。下の「ダウンロードの確認」で SHA-256 が同じか確かめてから、「詳細情報」→「実行」を選んでください。違うときは開かないでください。
   **If Windows shows "Windows protected your PC":** the EXE is not code-signed. Check its SHA-256 below first; if it matches, choose *More info* → *Run anyway*. If it does not match, do not run it.
2. 初めて起動すると **はじめてガイド** が開きます (左上のボタンでいつでも開けます): 環境 (FFmpeg・GPU・メモリ・AI の切り抜き・保存先の空き・Minecraft) を自動で調べ、動画を選ぶと勧める設定とアドオンの大きさの見込みを出し、作り終わると「保存先を開く」「Minecraft に読み込む」と再生のコマンドを案内します。ガイドを使わないときは「動画を追加」→「動画の縦横比に合わせる」→「.mcaddon を作成」。画面の **再生負荷の目安** が「重い」なら幅・高さ・fps を下げます。
   Add a video → *Match video aspect ratio* → *Create .mcaddon*. If the **playback load estimate** says *heavy*, lower the size or fps.
3. できた `.mcaddon` を A の 2〜3 と同じように使います。うまくいかないときは [既知の問題](docs/KNOWN_ISSUES.md) を見てください。
   Use the result like steps A-2 and A-3. See [known issues](docs/KNOWN_ISSUES.md) if something goes wrong.

**C. ブラウザで変換する (インストール不要、ベータ版) / Convert in your browser (no install, beta)**
- [Web 版の変換ツール](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/) を開き、動画を選んで「.mcaddon を作る」を押します。Windows 以外 (Mac・Linux・Chromebook) でも使え、動画はどこにも送信されません (ブラウザの中で、Windows 版と同じ変換のコードを Pyodide で動かします)。
  Open the [web converter](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/), pick videos and press *Create .mcaddon*. Works on any OS; your videos never leave the browser.
- CPU だけで変換するので、長い動画や大きな画面では Windows 版の方が速く変換できます。音声は Windows 版と同じ OGG (44.1 kHz ステレオ) です。初回は Python (約 30 MB) を読み込みます。
  It converts on the CPU only, so the Windows app is faster for long videos. Audio is OGG, the same as the Windows app.
- MagicaVoxel の立体アニメ (`.vox`) もそのまま追加できます (大きさとコマ数は `.vox` のまま、サムネイルは立体を斜め上から見た絵)。
  MagicaVoxel animations (`.vox`) can be added as well (size and frames are kept; the thumbnail is an isometric view).
- 動画の「編集」で、作る前に、帯の上での切り出し・画面の形・字幕の書き込みができます。
  *Edit* on a video lets you trim it, choose the shape of the screen and write subtitles before you build.
- **作り終えると、ゲームの中での見え方をその場でプレビュー** できます (元の動画と並べて、音とシークに合わせて動く)。画像 (PNG・JPEG) は止まったブロックアート、カメラで撮った動画、MMD のモデルと踊り (.pmx + .vmd) も変換できます。
  After building, **preview how it looks in Minecraft** next to the original. Pictures (still block art), camera clips and MMD models with a dance also work.
- 画面は 10 言語で表示します (ブラウザの言語で自動、右上で切り替え)。使う人の数を知るため、ページを開いた回数とアドオンを作った回数だけを GoatCounter で数えます (Cookie なし、ファイル名や動画は送らない、ページのチェックで止められます)。
  The page is available in 10 languages. It counts only page opens and finished add-ons with GoatCounter (no cookies, no file names or videos; you can turn it off on the page).

Python で動かす方法・GPU の設定は [インストールと使い方](#-インストールと使い方-installation--usage) にあります。

### 対応環境 / Supported environments

| | 状態 / Status |
|---|---|
| Minecraft 統合版 Windows 11 | ✅ 作者の PC 1 台で確認 (アドオン v6.36.0〜v6.37.1、Minecraft v26.63) / tested on one PC (add-on v6.36.0–v6.37.1, Minecraft v26.63) |
| Windows 10・Android・iOS・Xbox・PlayStation・Switch・BDS・Realms | ⚠️ 未確認 (安定版 API だけなので動く想定。必要な版は 1.26.10 以降) / not tested yet (stable APIs only; needs 1.26.10+) |
| 変換ツール: Windows 11 EXE / Python 3.12 | ✅ 作者の PC で確認 (CPU・AMD DirectML) / tested on one PC (CPU, AMD DirectML) |
| 変換ツール: Linux (CLI) | 🧪 CI で毎回テスト / tested in CI |
| Java 版 / Java Edition | ❌ 非対応 / not supported |

詳しくは [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md)、テストの範囲は [docs/TESTING.md](docs/TESTING.md) / Details: [compatibility](docs/COMPATIBILITY.md), [test scope](docs/TESTING.md).

### ダウンロードの確認 (SHA-256) / Verify your download
リリースページでは各ファイルの横に SHA-256 が表示されます (`SHA256SUMS.txt` が付いている版はそのファイルにも)。手元のファイルの値と一致すれば、壊れても書き換えられてもいません。
Each file on the release page shows its SHA-256; it must match the value you compute:
```powershell
Get-FileHash .\BlockVideoPlayer-v6.48.1-windows-x64.zip -Algorithm SHA256
```
```bash
sha256sum BlockVideoPlayer-v6.48.1-windows-x64.zip
```

### 🖼 画像モード / Image mode

動画のコマを PNG のアトラスにしてリソースパックに入れ、板状のエンティティに表示する方式です。コマはクライアントの Molang が切り替えるので 30 fps で再生でき、ブロックを置き換えないのでサーバーの負荷も小さくなります。`convert_image_mode.py` か、Windows 版の画面・ブラウザ版の「画像モードのアドオンも作る」で作ります (詳しくは [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md)、確かめ方は [docs/TESTING.md の 5](docs/TESTING.md))。PC (Windows 11) の実機で、v6.37.0 の 8 本の映像が 30 fps で再生できることを確かめました (上のジャンル別の GIF)。

| | ブロックモード | 画像モード |
|---|---|---|
| 見え方 | 本物のブロックの絵・立体・だまし絵 | 板に貼った映像 (立体なし) |
| fps | 20 まで | 30 |
| 重さ | ブロックの置き換えでサーバーが重い | テクスチャのメモリを使う |
| 長さ | 長くてもデータは小さい | 長いほどメモリが増える (下の表) |
| 向いている | 長い動画・立体・ブロックらしい見た目 | 短い・なめらかに見せたい映像 |

テクスチャメモリの目安 (30 fps、幅 × 高さ × 4 バイト × コマ数。シートの余りで少し増える) と、アドオンの予算 (Tier 1 150 MB / Tier 2 225 MB / Tier 5 800 MB):

| 大きさ | 10 秒 | 30 秒 | 60 秒 |
|---|---|---|---|
| 64×36 | 2.6 MiB | 7.9 MiB | 16 MiB |
| 128×72 | 11 MiB | 32 MiB | 63 MiB |
| 256×144 | 42 MiB | 127 MiB (Tier 1 内) | 253 MiB (Tier 2 超え) |
| 512×288 | 169 MiB (Tier 1 超え) | 506 MiB | 1,013 MiB (Tier 5 超え) |

制約: 音は 4 秒ごとのチャンクで、途中からは鳴らせません。そのため、音声のある動画のシークは近いほうのチャンクの頭 (4 秒刻み) へ (近いほうの頭が動画の終わりより後なら、そろえずに頼んだ所へ)、一時停止からの再開は止めた所を含むチャンクの頭へそろえ、すぐに音が出るようにしています (v6.38.0 から。それまでは次の境目まで無音)。開き直した後は次の境目まで無音です (途中で入ってきた人には、チャンクの頭から 1 秒以内なら鳴らします)。画面は 1 つです。リモコンは**時計**で開きます (ブロックモードはコンパス)。既定は方式 A だけで、方式 C (自作マテリアル、**将来の Minecraft の更新で壊れるリスクあり**) は `--method c|both` のときだけ入ります。PC で 256×144 と 512×288 が映り、なめらかに見えることを確かめました (2026-11-12)。予算を超えたときにスマートフォンなどで何が起きるかは未確認です。

## 🕺 MMD のダンス / MMD dance

MMD のモデル (`.pmx`) と踊り (`.vmd`、またはモーションキャプチャの `.bvh`) から、3 通りの見せ方を作れます。v6.44.0 の showcase には、この 3 つがすべて入っています (PC の実機で再生して録画)。

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="本物のブロックで踊る MMD の人形" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="ガラスケースの MMD の人物と回るカメラ" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="影と輪郭線をつけて描いた MMD の動画" height="200">
</p>

| 見せ方 | どんなものか | showcase で試すコマンド |
|---|---|---|
| ブロックの人形 (ブロックモード) | 本物のブロックで組んだ高さ 56 ブロックの人形が、曲に合わせて踊る。まわりを歩いて見られる | `/badapple:setup` → `/badapple:play mmd` |
| ガラスケースの人物 (画像モード) | テクスチャで描いたなめらかな人物を、骨で動かす。1 曲を通しても軽い。`mmdcamera` で人物のまわりを回るカメラ (もう一度で元の視点) | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| 描いた動画 (画像モード) | PC で影と輪郭線をつけて描いた動画を、画面で流す (showcase は 854×480・15 fps) | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

showcase では、ブロックモードと画像モードの **ビヘイビアーパックを 2 つとも** 有効にします (リソースパックは一緒に入ります)。

**自分のモデルと踊りで作る**:
- **Windows 版**: 「MMD のダンスを追加」で、モデル・踊り・表情と口・カメラ・曲を選び、見せ方 (ガラスケースの人物・描いた動画・ブロックの人形) を選びます。くわしくは下の「インストールと使い方」の MMD の項。
- **ブラウザ版**: モデル (`.pmx` とテクスチャのフォルダ) と踊り (`.vmd`) から、ブロックの人形を作れます。
- **コマンドライン**: `convert_image_mode.py` (ガラスケースの人物)、`scripts/render_mmd.py` (描いた動画)、`scripts/mmd_to_vox.py` (ブロックの人形)。
- モデル・踊り・曲は、それぞれの作者の利用規約で許された範囲で使ってください。showcase のモデルはニコニ立体ちゃん ([利用規約](https://3d.nicovideo.jp/alicia/rule.html))、踊りは CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu)、曲はこのアドオンのために作ったものです。

<p align="center">
  <img src="docs/images/v6.48/mmd.gif" alt="ゲーム内の録画: なめらかなメッシュの MMD の人物が赤いじゅうたんで踊る (In-game recording: an MMD figure with a smooth mesh dancing on a red carpet)" width="480">
  <br>
  <sub>Windows 版では、なめらかなメッシュの人物も作れます (画像モード、ゲーム内の録画)。showcase には入っていません — The Windows app can also make a figure with a smooth mesh (image mode, in-game recording). The showcase does not include this one</sub>
</p>

## 日本語 (Japanese)

### 📖 概要 (Overview)
> **⚠️ 重要事項 (Important Note):**
> このプロジェクトは、コアアルゴリズム設計からPythonスクリプト、Bedrock Script API、GUIアプリケーション、最適化ロジック、そしてこのREADMEに至るまで、**すべて AI (Claude Opus / GPT / Gemini Pro等のエージェント) によって自律的に設計・プログラミング・構築されたものです**。

Minecraft Bedrock Edition（統合版）で、MP4 などの動画ファイルを「マイクラのブロック」へ変換し、ゲーム内で映像と音声を同期再生できるアドオン構築ツールです。GUI で動画を選んでボタンを押すだけで、そのままインポートできる `.mcaddon` を作成します。

### ✨ 特徴 (Features)
- 🎬 **MP4 等の動画から直接ブロック動画アドオンを生成** (映像は Behavior Pack、音声は Resource Pack)
- 🎵 **音声の同期再生** (10 秒単位の OGG に分割し、再生位置に合わせて切り替え)
- 🎮 **ゲーム内リモコン** (コンパスを使うと再生・一時停止・シーク・音量・動画切替の画面が開く)
- 📚 **マルチ動画対応** (1 つのアドオンに複数の動画を収録)
- 👑 **マイクラ実在ブロック 221 色** (コンクリート・テラコッタ・羊毛・木材・原木・石・レンガ・鉱石・鉱物・光るブロックなど。不透明な立方体で、重力で落ちず、時間で変化せず、まわりに作用しないブロックすべて) から、シーンごとに 24〜127 色を選ぶ自動パレット (既定、光るブロックは除く)。色は公式テクスチャの実測の平均色で、立体では側面の色で選ぶ (原木は樹皮の色) ([比較](docs/research/palette_space.md))
- 🗜 **予測圧縮 (Phase 7.x)**: 変化したブロックだけを送る差分に、**動き補償** (平面は 8×8 ブロック、立体は 8×8×8 ブリック)・**タイル辞書** (一度出た模様を番号で再利用)・ランの位置の間隔符号化を組み合わせ、フレームごとに一番小さい方法を自動で選択。v5.4.0 よりデータ量が **47〜88% 減** (ディザなし。Blue Noise では約 43〜67% 減、[計測結果](#-ベンチマーク-phase-7x))。シーンごとのキーフレームで高速シーク
- 🧊 **3D ホログラム再生**: 映像を立体 (明るさを奥行きにした **レリーフ**・明るい部分の **押し出し**・丸く **ふくらませた** 立体) にして再生。MagicaVoxel (`.vox`) の立体アニメもそのまま再生。レリーフ・押し出し・ふくらみは「色 + 高さ (厚み)」の 2 枚の 2D 映像で送ってゲーム内で組み立てるので、立体のデータが 54〜85% 小さい
- 🎞 **立体版と平面版をセットで**: 立体のモードで「通常の平面の動画もセットで入れる」にチェックすると、同じ動画の平面版 (`<動画ID>_flat`) も一緒に入れる。音声は共通で 1 回だけ入れるので、アドオンはほとんど大きくならない
- 🪄 **視点に合わせただまし絵**: 立体をブロックで置かず、見ている人の目の位置から見たとおりに床と壁に描く。歩き回ると描き直すので、どこから見ても人物が立って見える (正しく見えるのは 1 人。[詳しく](#7-3d-ホログラム再生))
- 🧱 **まとめ置き描画**: 同じ色の変化を箱 (`fillBlocks`) や色ごとの座標リストにまとめて置き、API 呼び出しを 1 フレーム数百〜千回 → **数回〜数百回** に。キーフレームでも変わったブロックだけを置き直す。実機で置き方の速さを計る `bench` と、再生の実効 fps・遅れたフレーム・映像の遅れを表示する `stats` コマンド付き ([性能](docs/PERFORMANCE.md))
- 🎚 **レッドストーンと演出**: ビデオスクリーンを、信号がある間だけ再生・画面の色に合わせて部屋を照らす・粒を出す・動画の決まった時刻にコマンドを実行する、の設定で地図の仕掛けにできる ([スクリーンのコマンド](docs/SCREEN_COMMANDS.md))
- 🖥 **モニターのブロック (画像モード)**: 机に置く大きさのゲーミングモニター。置いて使うと、枠の中で動画が流れる ([スクリーンシステム](docs/SCREEN_SYSTEM.md))
- 🎬 **映画館とライブ会場**: 画面のまわりに会場をコマンド 1 つで建てる (ブロックモードと画像モードのどちらでも)。会場入りのワールドのファイル (`.mcworld`) も作れる ([ワールドの出力](docs/WORLD_EXPORT.md))
- 🧩 **ほかのアドオンから使う**: 自分のパックのスクリプトから動画を動かす部品 ([`packages/minecraft-video-engine`](packages/minecraft-video-engine/README.md))
- 🎯 **かんたん設定**: 動画の縦横比に合わせた幅・高さをボタン 1 つで設定 (黒帯なし)、作る前に再生負荷の目安を表示、設定の誤りは項目ごとに説明
- ⚡ **GPU 変換対応**: NVIDIA (CUDA)・AMD (ROCm / DirectML)・Intel (DirectML)。GPU が無くても CPU で変換可能
- 🌐 **10 言語対応**: 日本語・English・简体中文・繁體中文・한국어・Español・Português (Brasil)・Français・Deutsch・Русский。GUI は画面右上で切り替え、ゲーム内のメッセージとリモコン画面は各プレイヤーの Minecraft の言語設定で表示

### 💻 必要な環境 (Requirements)
| 項目 | 内容 |
|---|---|
| OS | Windows 10 / 11 (変換ツール)。Linux でもコマンドラインで変換可能 |
| Minecraft | Bedrock Edition 最新版 (安定版 Script API `@minecraft/server` 2.6.0 / `@minecraft/server-ui` 2.0.0 を使用。**1.26.10 以降**。**ベータ API は不要**) |
| Python | **3.12** (3.13 でも CPU 変換は動きますが、AMD GPU 用の DirectML は 3.12 までの対応です) |
| FFmpeg | Python で動かすとき: PATH に通すか、`video_player_gui.py` と同じフォルダに `ffmpeg.exe` を置く (Windows 版の EXE には同梱) |
| GPU (任意) | NVIDIA / AMD / Intel。PyTorch の追加が必要 ([GPU の設定](#4-gpu-の設定-任意)) |

### 🔌 使っている Script API (Script API)
アドオンは安定版の Script API だけで動くので、「試験的な機能」(ベータ API) を有効にする必要はありません。**Minecraft 1.26.10 より古い版では読み込めません。** 1.21.80〜1.26.0 では、[ブラウザ版](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/)の「Minecraft の版」で「1.21.80〜1.26.0」を選んで作ったアドオンを使うか、v6.31.0 を使ってください (どちらもチートを有効にして `/scriptevent` で操作します)。

| モジュール | 版 | 使い道 |
|---|---|---|
| `@minecraft/server` | 2.6.0 | ブロックの描画 (`fillBlocks`)、チート無しのコマンド (`customCommandRegistry`)、常時読み込み (`TickingAreaManager`)、チャンクの読み込みの判定 (`isChunkLoaded`) |
| `@minecraft/server-ui` | 2.0.0 | リモコンの画面 |

これより新しい版にしていないのは、増える機能 (2.10.0 の `cloneBlocks`) の効果が小さいのに、読み込める Minecraft の版が狭まるためです。詳しくは[対応環境](docs/COMPATIBILITY.md)を見てください。

### 🚀 インストールと使い方 (Installation & Usage)

#### 1. Python のインストール
- **Microsoft Store**: [Python 3.12 をインストール](https://apps.microsoft.com/detail/9ncvdn91xzqp) (推奨・最も簡単です)
- **公式サイト**: [Python.org](https://www.python.org/downloads/windows/) から 3.12 のインストーラーをダウンロード (「Add Python to PATH」に必ずチェック)

#### 2. FFmpeg のインストール
Python で動かすときだけ必要です (Windows 版の EXE には FFmpeg 9.1 が入っています)。
- **winget を使う場合**: コマンドプロンプトまたは PowerShell で次を実行し、ターミナルを開き直します。
  ```bash
  winget install Gyan.FFmpeg
  ```
- **手動インストール**: [FFmpeg 公式サイト](https://ffmpeg.org/download.html) から Windows 向けビルド (gyan.dev 等) を入手し、`ffmpeg.exe` をこのツールのフォルダに置くか PATH に追加します。

#### 3. ツールのセットアップ
このリポジトリをダウンロード (ZIP を解凍、または `git clone`) し、フォルダ内で必要なパッケージをインストールします。
```bash
pip install -r requirements.txt
```

#### 4. GPU の設定 (任意)
GPU を使わない場合はこの手順は不要です。

| GPU | OS | インストール方法 |
|---|---|---|
| NVIDIA | Windows / Linux | [PyTorch 公式サイト](https://pytorch.org/get-started/locally/) の CUDA 版 `torch` |
| AMD Radeon | Windows | `pip install -r requirements-directml.txt` (DirectML) または AMD 公式の ROCm 版 PyTorch for Windows (対応 GPU は AMD のドキュメントを参照) |
| AMD Radeon | Linux | [PyTorch 公式サイト](https://pytorch.org/get-started/locally/) の ROCm 版 `torch` |
| Intel Arc / 内蔵 GPU | Windows | `pip install -r requirements-directml.txt` (DirectML) |

- GUI の「変換デバイス」が **自動** なら **CUDA / ROCm → DirectML → CPU** の順に使えるものを選びます。DirectML では内蔵 GPU より単体 GPU を優先します。
- 変換前に GPU で小さなテスト変換を行い、失敗した場合は自動で CPU 変換に切り替えます。
- 実際に使われたデバイスは処理ログの `[MVCodec] 減色デバイス: AMD Radeon RX 9070 XT (directml)` (英語表示では `Conversion device:`) のような行で確認できます。
- GPU 経路は OkLab 色空間での色合わせ・知覚的なレート歪み最適化 (RDO)・時間方向ディザを行うため、CPU 経路 (Pillow) とは仕上がりが異なり、容量は小さめになります。処理が重い分、**変換全体が CPU より速くなるとは限りません** (例: RX 9070 XT + DirectML、256×256 で減色処理は約 200 fps)。
- GPU で処理できるディザは「なし / Blue Noise / Ordered」です。それ以外のディザを選ぶと CPU で処理されます。Blue Noise (既定) は、近い色を最大 8 つの割合で混ぜるパターンディザ (Knoll) で、明るさだけでなく色合いも混ざり、ちょうど合う色のある所では粒が出ません (v6.14)。

#### 5. GUI で .mcaddon を作成
```bash
python video_player_gui.py
```
画面右上の **🌐 言語 (Language)** で表示言語を切り替えられます。初回は Windows の表示言語に合わせて選ばれ、選んだ言語は次回以降も使われます (入力中の内容はそのまま引き継がれます)。

1. **動画リスト**: 「動画を追加」で動画を選びます (複数可)。「ID編集」で動画 ID (英小文字・数字・`_`)、「サムネ秒編集」でアイコンに使う場面を変更できます。
   - **字幕**: 動画と同じフォルダ・同じ名前の `.srt`・`.vtt` (例 `movie.mp4` に `movie.srt`) を自動で使います。別のファイルは「字幕を選ぶ…」、使わないときは「字幕を外す」。ブラウザ版では動画と一緒に選びます ([字幕](docs/SUBTITLES.md))。
2. **出力 .mcaddon**: 保存先を指定します。
3. **パック名・実行コマンド**: パック表示名と、ゲーム内コマンドの接頭辞 (既定 `badapple`) を設定します。**ゲーム内の言語** は、各プレイヤーのゲーム言語で表示する (10 言語、既定) か、この画面の言語に固定する (全員がその言語で表示され、言語ファイルが 1 つになるのでパックが約 20 KB 軽くなる) かを選べます。
4. **変換・再生設定**:

   | 設定 | 説明 |
   |---|---|
   | 画質プリセット | 幅・高さ・FPS をまとめて設定します (下表) |
   | 幅 / 高さ | スクリーンのブロック数 (最大 512) |
   | FPS | スライダーで 1〜20 fps を選びます (Minecraft は 1 秒 20 tick なので 20 が上限。20・10・5・4・2・1 のように 20 を割り切れる値だと一定の間隔で表示されます) |
   | キーフレーム間隔 | 何フレームごとに全画面を描き直すか (シークの速さに影響)。0 ならシーンの先頭のみ |
   | パレット | 自動 (おすすめ・既定: 214 色の候補からシーンごとに最大 127 色) / 全ブロック 127 色 (光るブロックを含む 220 色から、色が互いに離れたもの) / 39 色 / 拡張 33 色 / 基本 16 色 / ステンドグラス 16 色 (立体向け)。色を増やすと画質は上がり、データと置き替えるブロックは増えます |
   | 自動パレットを速く計算する | チェックすると、自動パレットの計算が数秒速くなります。代わりにデータが 2 割ほど大きくなることがあります (既定はオフ。コマンドラインは `--palette-priority speed`) |
   | 平らな面のまだらを減らす | 空・壁など色が一定の面の模様を減らします。色が少しくすむことがあります (既定はオフ。コマンドラインは `--flat-areas smooth`) |
   | ディザリング | なし / Blue Noise / Ordered (GPU 対応)、Floyd-Steinberg / Atkinson / Burkes / Sierra Lite (CPU のみ) |
   | 知覚最適化 | 輪郭部分だけにディザをかけて、平坦部のちらつきを抑えます |
   | 変換デバイス | 自動 / NVIDIA CUDA・AMD ROCm / DirectML / CPU のみ |

   | 画質プリセット | 解像度 | fps | 目安 |
   |---|---|---|---|
   | 軽量 | 64×64 | 20 | 動きの多い動画・低スペック向け |
   | 標準 | 96×96 | 10 | |
   | 高画質 (既定) | 128×128 | 10 | |
   | 高精細 | 128×128 | 5 | |
   | ウルトラ | 256×256 | 5 | 重い。PC 版推奨 |
   | 極限 | 512×512 | 2 | 非常に重い。PC 版推奨 |
5. **「.mcaddon を作成」** を押すと、処理ログに進行状況が表示され、完了するとダイアログが出ます。

#### 6. Minecraft で再生
1. 作成した `.mcaddon` をダブルクリックしてインポートします。
2. ワールドの設定で **ビヘイビアーパック** と **リソースパック** の両方を有効にします (同じパック名で 2 つあります)。チートは不要です。
3. スクリーンを置きたい場所に立ち、次のコマンドを実行します (`badapple` は GUI で設定した接頭辞)。
   ```
   /badapple:setup
   ```
   スクリーンは **プレイヤーの足元の高さに、東 (+X) と北 (-Z) 方向へ水平に** 作られます (映像の面が上を向く床置き)。範囲内のブロックは上書きされるので、平らで何もない場所で実行し、上空から見下ろしてください。
   - **テレビのように立てたいとき**: 見たい方向を向いて `/badapple:setup wall` を実行すると、見ている方向の 3 ブロック先に、こちらを向けて立てます。
   - **床置きのまま向きを変えたいとき**: 見たい方向を向いて `/badapple:setup face` を実行すると、足元から前と右へ広がるように置きます (立体・だまし絵もこちらを向きます)。
   - **天井に貼りたいとき**: `/badapple:setup ceiling` を実行すると、頭の上の最初のブロック (無ければ足元から 4 ブロック上) の高さに、頭の真上に中央をそろえて貼ります。下から見上げたときに正しく見える向きです (平面の動画だけ)。
   - **置く前の確認**: setup を実行すると、まず置く範囲を緑の粒の枠で見せ、「ここに置く」「90 度回す」「やめる」を選ぶ画面が出ます。確定するまでブロックは変わりません。確認せずにすぐ置くときは `now` を付けます (`/badapple:setup wall now`)。
   - **手順書の本**: 最初の setup で、コマンドを書いた本 (とリモコンのコンパス) を渡します。なくしたら `/badapple:guide` でもう 1 冊もらえます。
4. **コンパスを使う** (右クリック / 長押し) とリモコンが開きます。

| リモコンのボタン | 動作 |
|---|---|
| ▶ 再生 / 再開・⏸ 一時停止 | 一時停止やシークした位置から再開します |
| ⏹ 停止 ＆ クリア | 再生を止め、スクリーンを単色 (パレットの先頭のブロック) で塗りつぶします。立体 (relief / extrude / inflate / vox) は範囲を空気にして消します |
| ⏭ 次の動画・⏮ 前の動画・📜 動画リスト | 再生する動画を切り替えます |
| 🔊 音量設定 | 0〜100% |
| ⏩ シーク | 秒数を指定して移動します (移動後は一時停止) |

コマンドはワールドのオペレーター (1 人で遊ぶなら自分) が使えます。以前の書き方の `/scriptevent badapple:setup` なども今までどおり使えますが、こちらはチートを有効にする必要があります (v6.31.0 以前の版と、ブラウザ版で作った古い Minecraft 向けのアドオンは、こちらだけです)。

| コマンド | 動作 |
|---|---|
| `/badapple:setup` | 現在地にスクリーンを設置 (北向き: 平面は足元から北東へ広がる床置き、立体は 2 ブロック北に南向きで立てる) |
| `/badapple:setup face` | 見ている方向 (東西南北) に向けて設置 (平面は足元から前と右へ広がる床置き、立体・だまし絵はこちらを向く) |
| `/badapple:setup wall` | 平面の動画をテレビのように立て、見ている方向の 3 ブロック先にこちらを向けて設置 |
| `/badapple:setup ceiling` | 平面の動画を頭の上の天井に貼る (下から見上げて見る。立体・だまし絵は立てて置く) |
| `/badapple:setup now` | (ほかのオプションと組み合わせられる) 置く前の確認 (枠とフォーム) をせずにすぐ置く (v6.41 以前と同じ) |
| `/badapple:setup align` | (`face`・`wall` と組み合わせられる) スクリーンがまたぐチャンク (16×16 の区画) が一番少なくなるよう、東西・南北に最大 15 ブロックずらして設置 (128×72 で平均 48.6 → 40 チャンク) |
| `/badapple:start` | 選択中の動画を最初から再生 |
| `/badapple:list` | 収録動画の一覧 |
| `/badapple:play <動画ID>` | 指定した動画を再生 |
| `/badapple:remote` | リモコン画面を開く |
| `/badapple:guide` | コマンドを書いた手順書の本をもらう (リモコンのコンパスを持っていなければそれも) |
| `/badapple:stop` | 停止してスクリーンを単色で塗りつぶす (立体は空気にして消す) |
| `/badapple:render auto\|rect\|list\|block` | 描画方式を切り替える (既定 `auto`。下の「描画方式」を参照) |
| `/badapple:bench` | スクリーンの範囲で置き方ごとの速さを計り、`auto` が使う費用 (1 回あたり・1 ブロックあたり) を求めてワールドに保存 |
| `/badapple:stats` | 直前の再生 (再生中でも可) の計測結果を表示: 実効 fps・サーバーの TPS・映像の遅れ (実時間との差)・予定より遅れたフレーム・1 フレームのスクリプト時間 ([性能の測り方](docs/PERFORMANCE.md)) |
| `/badapple:film [速さ] [秒]` | 打った人の視点で、画面を決まったカメラワーク (正面 → 回り込み → 寄り → 引き) で撮る。もう一度打つと止まる |
| `/badapple:subtitles [on\|off]` | 自分の画面に字幕を出す・出さない (何も付けなければ切り替え)。字幕の付け方は [字幕](docs/SUBTITLES.md) |
| `/badapple:myvolume [0-100]` | 自分に聞こえる動画の音量 (0〜100)。何も付けなければ今の値を出す (だれでも使える) |
| `/badapple:quality auto\|low\|medium\|high\|off` | 近くの端末に合わせて再生の重さを変える。`auto` (既定) は、メモリの少ないスマートフォンやゲーム機が画面の 64 ブロック以内にいるときだけ、絵の描き直しを 1 秒に 5〜10 回までにする (音と時計はそのまま)。`off` は変えない |
| `/badapple:stage cinema\|live [動画ID]` | 目の前に映画館かライブ会場を建てて、その画面で動画を再生する。平らで空いた所が要る。画像モードは `/badapple_img:stage` で、画面を幅 64 ブロックまで自動で大きくする ([ワールドの出力](docs/WORLD_EXPORT.md)) |
| `/badapple:sync` | 全員の音と映像をそろえ直し、サーバーの TPS と映像の遅れを出す。今の 10 秒の区切りの頭から鳴らし直すので、最大 10 秒戻る |
| `/badapple:screen <番号> <操作> [数]`・`screennear <操作> [数]`・`screenall <操作> [数]`・`screenset <番号> <操作> <値>` | スクリーンブロックをコマンドで操作する (コマンドブロックからも)。数を渡す操作 (`play`・`pause`・`stop`・`seek 秒`・`volume 0-100`・`loop`・`info`・`next`・`prev`・`list`・`listplay [番号]`・`listremove 番号`・`listclear`・`cues`・`cuedel 番号`・`cueclear`) と、文字を渡す操作 (`screenset` の `select 動画ID`・`listadd 動画ID`・`onend "コマンド"`・`onend clear`・`loop on\|off`・`cue "秒 コマンド"`・`redstone`・`ambient`・`particles`・`spatial`) でコマンドが分かれます。地図の仕掛けの作り方は [スクリーンのコマンド](docs/SCREEN_COMMANDS.md) |

**描画方式**: `rect` は同じ色の変化を箱にまとめて `fillBlocks` で置き、`list` は色ごとの座標リストを `fillBlocks(ListBlockVolume)` で置き、`block` は 1 個ずつ置きます。既定の **`auto`** は、フレームごとに 3 つの方式の時間を見積もって一番速いものを選びます (細かい模様では座標リスト、大きな面や立体では箱になりやすい)。見積もりには「1 回の呼び出しの費用」と「1 ブロックの費用」を使い、初期値は Windows 版の実測値です。お使いの端末で `/badapple:bench` を一度実行すると、その端末で測った値に置き換わります (ワールドに保存)。描画方式を固定したいときは `render rect` などで選べます。

#### 7. 3D ホログラム再生
<p align="center">
  <img src="docs/images/hologram_inflate.gif" alt="白黒のシルエットを丸くふくらませた立体 (inflate)" width="380">
  <img src="docs/images/hologram_relief.gif" alt="色の明るさを奥行きにした立体レリーフ (relief)" width="420">
  <br>
  <sub>左: シルエットを丸くふくらませた立体 (<code>inflate</code>, 64×48×12) / 右: 明るさを奥行きにした立体レリーフ (<code>relief</code>, 64×48×16)。<br>どちらも変換したデータをゲーム内と同じ規則で復元し、斜め上から描いたもの (<code>scripts/preview_volume.py</code>)</sub>
</p>

GUI の **表示モード** で立体の作り方を選び、**奥行き (ブロック)** を指定して作成します。`.vox` を動画リストに追加すると MagicaVoxel の立体アニメになります (サムネイルは立体を斜め上から見た絵)。

| 表示モード | 内容 | 向いている映像 |
|---|---|---|
| 平面スクリーン | 従来どおり水平な画面 | すべて |
| 立体レリーフ (`relief`) | 明るいほど手前に飛び出す浮き彫り。表面と段差の側面だけを置く | 風景・CG・グラデーションの多い映像 |
| 立体シルエット (`extrude`) | 明るい部分を前後に押し出した板 | Bad Apple のような白黒映像 |
| 立体ふくらみ (`inflate`) | 明るい部分を、縁が丸く中央が厚い立体にふくらませる | 白黒のシルエット・ロゴ |
| MagicaVoxel (`vox`) | `.vox` のアニメーションの各フレームを 1 フレームとして再生 (シーンにある全オブジェクトは 1 つの立体にまとめる。シーングラフの無い古い `.vox` は各モデルが 1 フレーム) | ボクセルアート |

- `/badapple:setup` を実行すると、立体は **プレイヤーの 2 ブロック北に、左右中央をそろえて足元から上へ** 立ちます。建築できる高さ (オーバーワールドは Y=319 まで) からはみ出す場合は下へずらしてお知らせします。南側 (プレイヤー側) から見るのが正面です。
- 奥行き・明るさの判定は減色前の元の映像の明るさを使うので、ディザをかけても表面が荒れません。`relief` は明るさが少し揺れただけでは奥行きを変えないので (ヒステリシス)、ちらつきと置き直しが減ります。
- 描画方式は既定の `auto` のままがおすすめです。立体の大きな面は箱で、細かい部分は座標リストで、フレームごとに速い方で置きます。
- 立体の表示モードを選ぶと、ディザは自動で「なし」になります (ディザの粒が表面の白い点々になるため)。必要なら自分で選び直せます。
- 変換結果は Minecraft を起動しなくても確認できます:
  ```bash
  python scripts/preview_volume.py out.js --output preview.gif --source-frames frames_dir
  ```
- **ステンドグラスのパレット** (GUI の「ステンドグラス 16 色」、`--palette glass`): 半透明のステンドグラスだけで立体を作ります。奥のブロックや景色が透けるホログラムらしい見た目になります (色は後ろにある物で変わるので、平面スクリーンには向きません)。中まで詰まった立体では何枚も重なって暗く見えるので、`--hollow` で表面だけにすると透け感が残ります。
- **AI の深度推定で奥行きを付ける**: `relief` は既定で明るさを奥行きにしますが、`scripts/make_depth_video.py` で動画から深度動画 (明るいほど手前) を作って `--depth-video` に渡すと、人物などが実際に手前へ浮き出ます (Depth Anything V2 Small、初回に約 100 MB のモデルをダウンロード。CPU で 128×72 なら 1 フレーム約 0.5 秒)。
  ```bash
  pip install transformers torch
  python scripts/make_depth_video.py in.mp4 depth.mp4 --width 128 --height 72 --fps 10
  python convert.py --input-video in.mp4 --depth-video depth.mp4 --output out.js --width 128 --height 72 --fps 10 --mode relief --depth 16
  ```

<p align="center">
  <img src="docs/images/trompe_explained.gif" alt="左: プレイヤーの目から見た絵 (立体に見える) / 右: ほかの場所から見た同じブロック (床と壁に引き伸ばした絵) (Left: the player's eye, right: the same blocks seen from elsewhere)" width="646">
  <br>
  <sub>しくみ: 左はプレイヤーの目から見た絵 (人物が立って見える)、右は同じブロックをほかの場所から見た絵 (床と壁に引き伸ばして描いてある)。ゲーム内と同じ規則で描いた再現画像 — How it works: left, the player's eye; right, the same blocks seen from elsewhere</sub>
</p>

**だまし絵 (視点に合わせた立体)**: GUI の「だまし絵」にチェックを入れる (ブラウザ版も同じ、コマンドラインは `--view anamorphic`) と、立体をブロックで置く代わりに、床と後ろの壁を作り、見ている人の目の位置から見たとおりに人物を描きます (横から見たときは、左右の壁の位置にも人物の写る所だけブロックを置きます)。歩いたり飛んだりすると描き直すので、正面からも横からも人物が立って見えます。
- 正しく見えるのは、舞台の中央に一番近いプレイヤー 1 人の目からだけです (他の人には床と壁に描いた絵に見えます)。箱の中か手前から見てください。箱の外の横に回ると、描き直しを止めます。
- 舞台は人物より大きくなります (例: 高さ 56・幅 32・奥行き 20 の人物で、幅 118・奥行き 51・壁の高さ 84 ブロック)。人物の高さは 64 くらいまでがおすすめです (実機で高さ 56 は 10 fps、96 は重すぎた)。
- `scripts/make_demo_dancer.py` で、試しに使える踊る人物の `.vox` を作れます。
- **追加するものの種類は、動画リストの下のボタンで選びます**: 「動画を追加」「画像を追加」「立体 (.vox) を追加」「MMD のダンスを追加」。一覧の「種類」の欄に、何をどう作るかが出ます。
- **MMD のダンス (画像モードが主)**: 「MMD のダンスを追加」を押すと、1 つの画面でモデル (`.pmx`)・ダンス (`.vmd`、またはモーションキャプチャの `.bvh`)・表情と口 (`.vmd`、なくてよい、複数可)・曲・ケースの奥の絵を選べます。MMD の人物は、いつも **画像モードのガラスケースの人物** (骨で動かす。1 曲を通しても軽い) になります。ブロックモードの立体は「ブロックモードの立体も作る」にチェックを入れたときだけ作ります。一覧の行を 2 回クリックすると選び直せます。
  - **GPU で速く作る (試験的)**: チェックすると、描いた動画のコマを GPU で描き、踊りの姿勢をまとめて計算します (ガラスケースの人物にも効きます)。測った PC (Radeon RX 9070 XT) では、720p の 5 秒の動画が CPU の 99.8 秒から 35.2 秒になりました ([docs/PERFORMANCE.md](docs/PERFORMANCE.md) の 7 章)。GPU が使えないときは、処理ログに理由を出して今までどおり CPU で作ります。GPU の絵は CPU の絵と細かい所が少し違います。
  - **細かさ**: 標準 (高さ 256 ボクセル。スマートフォンも)・**高精細 (既定。256 ボクセルで、ボクセルの面 1 つを 2×2 画素にして目や口の細かい所を出す)**・最高 (384 ボクセル、2×2。PC 向け)。
  - **表情と口**: VMD に表情のキー (まばたき・あいうえお など) があれば動かします。ゲームの geometry は形を変えられないので、目・口などの場所ごとに、表情を数通り (既定 6) の差し替えの板にして、ボーンの大きさで切り替えます。
  - **髪とスカートの揺れ (物理)**: モデルの剛体とジョイントから、作るときに揺れを計算してボーンのアニメーションに入れます。標準と本格は MMD (Bullet) と同じ考え方の剛体の物理 (剛体の向き・慣性、ジョイントの移動と回転の範囲・ばね、体との当たり) です。揺らさない・軽い (速い簡単な計算)・標準 (既定)・本格 (細かく刻み、物理で動く所どうしも当たる。作るのに時間がかかる) から選べます。Bullet と全く同じ動きにはなりません。
  - **カメラ**: VMD にカメラがあれば (カメラだけの VMD も「カメラ」の欄で選べる)、アドオンに入れます。ゲームの中で `/<名前空間>:mmdcamera` かリモコンの「カメラの視点で見る」で、そのプレイヤーの視点が MMD のカメラの動きになります (もう一度で元の視点)。
  - **モーションキャプチャ (.bvh)**: CMU のモーションキャプチャのデータベースなどの BVH を、モデルの骨の向きに合わせて移し替えます (足は IK のまま)。コマンドラインは `python scripts/bvh_to_vmd.py dance.bvh model.pmx dance.vmd`。
  - 画像モードのコマンドライン: `python convert_image_mode.py model.pmx --motion dance.vmd --face-motion lip.vmd --audio song.wav --case --figure-detail high --physics standard -o out.mcaddon` (表情を止めるなら `--no-expressions`、揺れを止めるなら `--physics off`)。
- **MMD のモデルをブロックモードで踊らせる** (「ブロックモードの立体も作る」を選んだとき): 作るときにモデルと踊りから立体のアニメを作り、ほかの立体と同じように再生します (だまし絵にもできます)。人物の高さは GUI の「高さ」(64 ブロックまで。だまし絵では 40 ブロックまで。髪やスカートの薄い面が多く、手作りの立体より重いため)。**「MMD を高解像度で (エクストリーム)」** にチェックを入れると、128 ブロックまで (だまし絵は 80 ブロックまで) にでき、顔や服の細かい所まで出ます。ただしとても重く、だまし絵で高さ 64 は 1 フレーム約 130 ms (7 fps くらいまで)、80 は実機で約 220 ms (4 fps くらいまで。サーバーの TPS も 15 くらいに落ちます) です (作るときに処理ログに見込みが出ます)。踊りがステージを歩き回っても、その場で踊ります。IK と付与は計算しますが、ブロックモードの立体では物理 (揺れる髪・スカート) と表情 (モーフ) は使いません (画像モードの人物では使います)。踊りは 20 分まで (長さを決めると、その長さだけ作ります)。モデルと踊りは、作者の利用規約で許された範囲で使ってください (コマンドラインは `python scripts/mmd_to_vox.py model.pmx dance.vmd out.vox --height 56`。移動を残すなら `--keep-travel`)。
  - **画像モードのガラスケースの人物**: 1 曲を通しても軽く、どの向きから見ても立体に見えます。作るのに数分かかります。PC の実機で、1 曲を通しても音と動きがずれないことを確かめました (スマートフォンと 2 人で見たときは未確認。表情の差し替え・揺れ・高精細は、まだ実機で確かめていません。[docs/IMAGE_MODE.md](docs/IMAGE_MODE.md) の「MMD の人物を骨で動かす」)。
  - **人物の段**: `--figure-preset mobile|standard|high|ultra|experimental|extreme` (64〜512 ボクセル)。PC での重さと見た目の比べは [docs/research/mmd_dual_path_benchmark_2026-11.md](docs/research/mmd_dual_path_benchmark_2026-11.md)。
- **MMD を動画に描く (Rendered Mode)**: `python scripts/render_mmd.py --pmx model.pmx --motion dance.vmd --audio song.wav --preset standard -o dance.mp4` で、表情・カメラ・物理・輪郭線つきの MP4 (480p〜4K) を PC で描きます。途中で止めても続きから描けます。`--renderer gpu --pose batched` で GPU で描けます (試験的。`pip install -r requirements-gpu-render.txt` が要ります。GPU が使えなければ CPU で描きます)。`--addon dance.mcaddon --subpack-tiers 2,5` で画像モードのアドオンにもできますが、画像モードは全部のコマをメモリに読むので、Minecraft の中では Tier の予算に入る大きさ・長さに縮みます (720p 30 fps のまま入るのは Tier 5 で約 7 秒)。詳しくは [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md) の「MMD を描いた動画」。PC (Windows 11、Minecraft 1.26.65) の実機で、v6.44.0 の showcase の描いた見せ場を最後まで再生しました (スマートフォン・コンソールは未確認)。
- **動画の人物を切り抜いてだまし絵に**: 表示モード「人物を切り抜いて立体に (AI)」を選ぶと、AI (torchvision の DeepLabV3 MobileNetV3-Large、BSD-3、初回に約 42 MB をダウンロード) が各フレームの人物を切り抜き、その形を丸くふくらませた立体にします。「だまし絵」にチェックを入れると、人物を消した元の映像を後ろの壁に流し (音声もその映像のもの)、その前に人物が立ちます。だまし絵の立体は長い辺 80 ブロックまでに縮めます (大きいと舞台と背景の映像が広がって重くなるため。128 × 128 で試したら実機で 3 fps に落ちました)。人物が大きく映った実写の映像が向いています (アニメや 3DCG では形が崩れやすい)。**アニメ・イラストの映像は表示モード「アニメの人物を切り抜いて立体に (AI)」** を使ってください: アニメ向けのモデル (skytnt/anime-seg、Apache-2.0、初回に約 176 MB をダウンロード、GPU があれば使う) が髪や手の先まで切り抜きます。それでも人物を見つけないフレーム (3DCG の強い照明・全身が小さく映った場面) は、GPU があれば「目立つ物」を切り抜くモデル (BiRefNet_lite、MIT、初回に約 115 MB) で切り抜き、写真向けのモデルが人物らしいと見る塊だけを残します (字幕や光の筋は落とします)。GPU が無ければ写真向けのモデルを使います。切り抜きは元の縦横比のまま長い辺 640 で行い、人物を消した映像もその大きさで後ろの壁に流します。切り抜きは別のプロセスで行い、始める前に空きメモリ (RAM・GPU) を調べて重さを選びます (3DCG 用の補助モデル (BiRefNet) を使う一番重い段階 (full) には、空きの RAM 12 GiB と空きの VRAM 12 GiB が要ります。測った 1 機種 (VRAM 16 GB) では最初の推論で VRAM を約 11 GB 使いました。足りない GPU では full を選ばず、補助モデルなしの GPU の段階になります)。メモリが足りずに止まったり落ちたりしたら、GPU の補助モデルなし → CPU → 写真向けのモデルの順に軽くしてやり直します。補助モデルは、動かしている途中でも、メモリ不足のとき・遅いとき (直近 5 回の推論の中央値が 600 ms を超えたとき。GPU のメモリがあふれると、エラーにならずに遅くなるため) ・実行中に失敗したときは自動で外し、写真向けのモデルだけで続けます (そのフレームはやり直します)。処理中に空きの RAM が 400 MB を切ったら止めて、PC 全体が固まらないようにします。アニメ向けのモデルが人物を見つけないフレームは、前後 6 フレームを先読みして、同じ場面の近いフレームで埋めたり、予備のモデルの結果を近くの人物の大きさと位置に合わせたりして安定させます (人物の範囲が 1 フレームだけ消える・別物になるちらつきが減ります。代わりに切り抜きの出力と進み具合が 6 フレーム遅れます)。予備の結果が大きすぎる・近くの人物と離れているときは採らず、そのフレームを空にします。アニメ向けのモデルを取得できないとき (ダウンロードの失敗など) は、写真向けのモデルで続けます。写真向けのモデルも取得できないときは、その旨を知らせて止めます。切り抜きの経過と結果のまとめは処理ログに数行出し、くわしい記録 (子プロセスの出力すべてと統計) は `%LOCALAPPDATA%/BlockVideoPlayer/logs/` に新しい 10 個だけ残します (入力の動画の場所が書かれるので、人に送るときは確かめてください。読み方は [docs/TESTING.md](docs/TESTING.md) の 2.2)。空きメモリの閾値は 1 機種の実測なので、環境変数 `BVP_PROFILE_NEEDS_GB` (例 `full=12:12,gpu=2:1`。段階ごとの空き RAM:VRAM を GiB で) と `BVP_MIN_FREE_RAM_MB` (処理中に止める空き RAM を MB で。0 で見張らない) で変えられます。動画ごとに写真向けかアニメ向けかを自動で選ぶことはしません。表示モードで選んでください (理由は [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md))。ブラウザ版にはありません (PyTorch が使えないため。コマンドラインは `scripts/make_person_videos.py` と `convert.py --mask-video`)。
- **後ろの壁に背景の映像を流す**: GUI (ブラウザ版も) の「だまし絵の背景の映像」に動画を選ぶと、その映像を後ろの壁いっぱいに (はみ出した所は切って) 流し、その前で人物が踊ります。音声は背景の映像のものを鳴らし、背景の映像の方が長ければ人物のアニメを繰り返します。背景の映像はアドオンの中で人物の動画 ID + `_bg` の動画になり、一覧には出ません (コマンドラインでは、後ろの壁の大きさの平面の動画を `--fit cover` で作り、人物の変換に `--stage-background <その動画 ID>` を付けます)。

コマンドラインでの例:
```bash
# 明るさを奥行き 16 段にした立体レリーフ
python convert.py --input-video in.mp4 --output out.js --width 64 --height 48 --fps 10 --mode relief --depth 16
# 白黒映像の白い部分を丸くふくらませる (黒い部分なら --extrude-invert)
python convert.py --input-video badapple.mp4 --output out.js --width 64 --height 48 --mode inflate --depth 12
# MagicaVoxel の立体アニメ (アニメーションの各フレームが 1 フレーム。古い形式は各モデルが 1 フレーム。.vox が並んだフォルダも可)
python convert.py --input-vox anim.vox --output out.js --fps 10
# 同じ立体アニメを、視点に合わせただまし絵で
python convert.py --input-vox anim.vox --output out.js --fps 10 --view anamorphic
```

#### スタンドアロン EXE (任意)
ビルド済みの EXE は [リリースページ](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) からダウンロードできます (DirectML 同梱)。自分でビルドする場合は PyInstaller を使います。DirectML (torch-directml) がビルド環境に入っていれば同梱されます。
```bash
pip install pyinstaller
python build_standalone.py
```
`dist/BlockVideoPlayer/BlockVideoPlayer.exe` ができます。ビルドは FFmpeg 9.1 (gyan.dev の essentials、版と SHA-256 は `ffmpeg_bundle.py`) を取ってきて確かめ、EXE の隣に `ffmpeg.exe` とライセンスの案内 (`ffmpeg-license/`) を置きます。取ってきた zip は `build/ffmpeg-cache/` に残り、次のビルドで使い回します。手元の zip を使うときは `--ffmpeg-zip <パス>`、FFmpeg を入れないときは `--no-ffmpeg` を付けます。

---

## 📂 アーキテクチャとディレクトリ構成 (Architecture)

```text
.
├── video_player_gui.py        # GUI & pack builder (.mcaddon generator)
├── gui_i18n.py                # GUI translations loader, language detection, saved settings
├── locales/                   # Translations for the GUI, in-game texts (addon.*) and converter logs (convert.*); en.json is the reference
├── convert.py                 # Video → block data converter CLI (2-pass streaming, GPU/CPU)
├── mvcodec/                   # Codec library
│   ├── color.py               #   Palettes, dithering, OkLab
│   ├── auto_palette.py        #   Per-scene automatic palette (K-Means)
│   ├── device.py              #   GPU backend detection (CUDA / ROCm / DirectML)
│   ├── encode.py              #   RLE + VarInt encoder (gap-coded runs), 15-bit string packing
│   ├── motion.py              #   Motion estimation / compensation (2D blocks, 3D bricks)
│   ├── tiles.py               #   Implicit tile dictionary shared by encoder and decoders
│   ├── stream.py              #   Per-frame choice of delta / motion / tiles, GOP chunks and index
│   ├── volume.py              #   3D volumes: relief / extrude / inflate, MagicaVoxel .vox, isometric preview
│   └── decode.py              #   Python reference decoder (benchmark / tests)
├── main.js                    # In-game player (Bedrock Script API)
├── codec.js                   # Minecraft-independent decoder shared by main.js and Node tests
├── screen_system.js / screen_ui.js   # Video Screen blocks: state, schedule, menus (block mode and image mode)
├── playback_tuning.js / screen_events.js / screen_effects.js / screen_links.js   # Device tuning, redstone and cues, light and particles
├── stage_builder.js / venue_*.js     # Plans of the cinema and the live venue
├── stage_runner.js / world_area.js   # Builds a venue in the world (block mode and image mode)
├── block_models.py            # Shapes and textures of the Video Screen, projector and monitor blocks
├── mcworld.py                 # .mcworld writer (level.dat, pack lists)
├── packages/minecraft-video-engine/  # Library for other add-ons (copied from the modules above by scripts/build_sdk.py)
├── manifest.json              # Behavior Pack manifest template
├── pack_metadata.py           # Version and release notes
├── build_standalone.py        # PyInstaller build for the standalone EXE
├── benchmark/                 # Quality benchmark (PSNR, SSIM, ΔE2000, LPIPS) and codec_bench.py (size / API calls vs another revision)
├── scripts/                   # Utilities (demo GIF generator, preview_volume.py for 3D previews)
├── docs/images/               # README demo GIF and social preview image
├── tests/                     # pytest + Node round-trip tests
└── requirements*.txt          # Runtime / dev / benchmark / DirectML dependencies
```

データ形式やゲーム内の描画方式の詳細は [ARCHITECTURE.md](ARCHITECTURE.md) を参照してください。

## 🛠 技術スタック (Tech Stack)
- **Python 3.12**: 変換処理と GUI (Tkinter)
- **NumPy / Pillow**: 減色・ディザ (CPU)
- **PyTorch**: GPU 減色 (CUDA / ROCm / DirectML)
- **FFmpeg**: フレーム抽出・OGG 音声分割
- **Minecraft Script API**: `fillBlocks` (`BlockVolume` / `ListBlockVolume`) と `setBlockPermutation` によるブロック描画、`@minecraft/server-ui` のリモコン画面

## 🧪 開発者向け (Development)

- テストの範囲 (自動テストと実機テストの区別) とリリースごとの確認の記録: [docs/TESTING.md](docs/TESTING.md)
- リリースの手順 (チェックサムを含む): [docs/RELEASING.md](docs/RELEASING.md)
- 性能の測り方 (変換速度とゲーム内の再生性能): [docs/PERFORMANCE.md](docs/PERFORMANCE.md)
```bash
pip install -r requirements-dev.txt
pytest -q
```
- `tests/test_codec_v4.py` は変換結果を Python デコーダと `codec.js` (Node.js が必要) の両方で復元し、一致・シーク・パレット切替を検証します。
- `tests/test_motion.py` / `test_tiles.py` / `test_volume.py` / `test_volume3d.py` は動き補償・タイル辞書・立体 (3D 動き補償・inflate・ヒステリシス) を、Python と `codec.js` の一致・シークを含めて検証します。
- `tests/test_main_js.py` / `test_render_modes.py` は `main.js` をモックの Minecraft で動かし、置いたブロックが正しいこと、描画方式による違いが無いこと、変わったブロックだけを置くことを検証します。`tests/test_volume3d.py` は立体を 3D の箱でまとめて置くこと・建築限界内に収めることを、`tests/test_playback_control.py` はシーク中の再開・置けなかったマスのクリア・動画の切り替え・常時読み込みの後片付けを検証します。
- `tests/test_device.py` は GPU の選択と CPU へのフォールバックを検証します (PyTorch があれば GPU 用の処理も CPU で実行して確認)。
- GitHub Actions (`.github/workflows/ci.yml`) で push / PR ごとにテストと参考ベンチマークを実行します。

翻訳を追加・修正するには `locales/` の JSON を編集します。1 つのファイルに GUI (通常のキー)・ゲーム内の表示 (`addon.*`、引数は `%1` `%2`)・変換器のログ (`convert.*`) がまとまっています。
- 新しい言語は `en.json` をコピーして `<言語コード>.json` を作ると GUI の選択肢に現れます。ゲーム内でも使うには `gui_i18n.py` の `MINECRAFT_LOCALES` に Minecraft の言語コード (例: `it_IT`) を追加してください。
- ゲーム内の文字列は、GUI でビルドするときにリソースパックの `texts/*.lang` に書き出されます。翻訳が無い言語の Minecraft では英語 (`en_US`) で表示されます。「ゲーム内の言語」を固定にすると、GUI の言語の文章を `en_US.lang` だけに入れるので、どのゲーム言語のプレイヤーにもその言語で表示されます。
- `tests/test_i18n.py` がキーとプレースホルダーの過不足を、`tests/test_main_js.py` が `main.js` をモック環境で動かして、表示がすべて翻訳済みかを検査します。翻訳の改善 PR も歓迎です。

コマンドラインでの変換:
```bash
python convert.py --input-video in.mp4 --output out.js --width 128 --height 128 --fps 10 --palette auto --device auto
```

| 主なオプション | 説明 |
|---|---|
| `--input-video` / `--frames-dir` | 入力動画、または画像連番フォルダ |
| `--profile` | 既定値の組。`legacy` (既定: 64×64・20 fps・`full`・ディザなし。以前からの値) / `recommended` (Windows 版とブラウザ版の画面の既定: 128×128・10 fps・`auto`・Blue Noise)。個別に指定した引数が優先されます (v6.38.0 から) |
| `--width` `--height` `--fps` `--duration` | 解像度・fps (最大 20)・変換する秒数 (0 より大きい値。最後までなら付けない) |
| `--palette` | `concrete` (16 色) / `expanded` (33 色) / `full` (39 色) / `all` (全ブロックから色の離れた 127 色) / `auto` (214 色からシーンごとに選ぶ。GUI の既定) / `glass` (ステンドグラス 16 色、立体向け)。立体ではブロックの側面の色で選ぶ |
| `--palette-colors` / `--palette-space` | `--palette auto` で選ぶ色数。既定の `auto` はシーンごとに 24 / 32 / 48 / 64 / 96 / 127 色から、色の誤差が 127 色のときの 1.05 倍以内に収まる一番少ない色数を選ぶ (数を指定するとその数まで。候補は光るブロックを除く 214 色) / 色を選ぶ色空間 `rgb` (既定) か `oklab` ([比較](docs/research/palette_space.md)) |
| `--dither-method` | `none` / `blue_noise` / `ordered` / `floyd` / `atkinson` / `burkes` / `sierra` |
| `--device` | `auto` / `cuda` / `rocm` / `directml` / `cpu` |
| `--keyframe-interval` | キーフレーム間隔 (0 でシーン先頭のみ) |
| `--no-adaptive-fps` / `--no-perceptual` | 変化の少ないフレームの省略・知覚最適化を無効化 |
| `--no-motion` / `--mv-range` | 動き補償を無効化 / 局所探索の範囲 (既定 4、大きいほど速い動きに強いが変換が遅い。立体は ±2 固定) |
| `--tile-size` | タイル辞書のタイルの大きさ `auto` (既定: 4 と 8 の小さい方) / `4` / `8` / `16` / `0` (無効) |
| `--mode` | `screen` (既定) / `relief` / `extrude` / `inflate` / `vox` |
| `--input-vox` | MagicaVoxel の `.vox` (または `.vox` が並んだフォルダ)。`--mode vox` |
| `--depth` | 立体の奥行き (2〜128 ブロック、既定 16) |
| `--depth-video` | `relief` の奥行きに使うグレースケール動画 (明るいほど手前) |
| `--depth-hysteresis` | `relief` で奥行きを変えない揺れの幅 (段数、既定 1、0 で無効) |
| `--extrude-threshold` / `--extrude-invert` | `extrude` / `inflate` で立体にする明るさのしきい値 (0〜1) / 暗い部分を立体にする |
| `--thickness` | `extrude` の厚み (既定は奥行き全体) |
| `--hollow` | 外から見えない内部を置かない (既定は無効。`block` 描画方式で置く数を減らしたいとき用。有効にすると 2.5D の送り方は使えない) |
| `--entropy` / `--no-entropy` | GOP ごとにハフマン符号で圧縮する (既定は有効、`varint_rle_v6`)。`.js` が約 3〜5 割、`.mcaddon` が約 3 割小さくなる。v6.5 以前のアドオンでは再生できないので、古いアドオンに入れるデータは `--no-entropy` |
| `--entropy-coder range\|huffman` | GOP の圧縮のしかた。既定の `range` (v6.16 から) は確率を学習する区間符号でハフマンより 15〜25% 小さい。`huffman` はゲーム内での展開が数倍速い |
| `--volume-encoding` | `relief` / `extrude` / `inflate` の送り方。`planes` は色の平面と高さ (厚み) の平面の 2 枚で送りアドオンで立体に組み立てる (データが小さい)、`voxels` は立体をそのまま送る。既定の `auto` は送れるなら `planes` |
| `--block-rdo` / `--rdo-budget` | ブロックモードの最適化の強さ (既定 `auto`、0 で無効。平面スクリーンと、2.5D で送る立体の色の平面にかける)。8×8 ごとに「減色のまま / 前のフレームのまま / 動き補償の予測 / 1 色 / 2 色」から、色の誤差と置く費用・データ量の釣り合いで選ぶ。数を指定すると固定の強さ (大きいほどデータと呼び出しが減り、色は粗くなる)。`auto` はフレームごとに、増える色の誤差が `--rdo-budget` (既定 3) 以内の一番強い強さを選ぶ。データ形式は変わらない |
| `--rdo-block-cap` | ブロックモードの最適化で、1 つの 8×8 に増やしてよい色の誤差の上限 (既定 5、0 で上限なし)。小さいほど細い文字が消えたり、白い壁・雪・グラデーションに 8×8 の四角が残ったりしにくく、データは増える。データを小さくしたいときは 10 (アニメ MV でデータ +33% → 既定は +58%) |
| `--temporal-hysteresis` | 条件付き更新のしきい値 (RGB の距離、既定 24、0 で無効)。前のフレームのブロックの色が、新しく選んだ色よりこの値以内しか悪くならなければ変えない (CPU で減色するとき。GPU の減色には同様の仕組みが入っている) |
| `--dither-follow-motion` | ディザ模様を映像の全体の動き (パン) に合わせてずらす (既定は無効。パンのデータは大きく減るが、置き直すブロックは増える) |
| `--flat-areas off\|smooth\|balance` | 色が一定の面 (空・壁など) の塗り方 (既定 `off` = 今までと同じ)。`smooth` は平らな面のムラを優先して模様の少ないブロックで塗り (近いブロックの無い色だけ混ぜる)、`balance` は色の正確さを優先する。Blue Noise とディザなしで効き、CPU で減色する。ムラは大きく減るが、近いブロックの無い色は少しくすむ ([比較](docs/research/flat_areas.md)) |
| `--ffmpeg` | ffmpeg のパス |

画質ベンチマーク:
```bash
pip install -r requirements-benchmark.txt
python benchmark/run.py --video in.mp4 --output out.js --fps 10
```

データ量と描画コストのベンチマーク (合成映像を作り、別の版と比べる。node と ffmpeg を使用):
```bash
python benchmark/codec_bench.py --out bench_out                  # 平面スクリーン (main と比較)
python benchmark/codec_bench.py --out bench_out --suite volume   # 立体
```

## 📊 ベンチマーク (Phase 7.x)

著作権の問題がない合成映像 5 種 (パン・アニメ風・白黒シルエット・ffmpeg の `testsrc2` / `mandelbrot`、各 60 フレーム、10 fps、39 色パレット) を `benchmark/codec_bench.py` で変換し、v5.4.0 (main) と比べました。描画コストは、モックの Minecraft で `main.js` を再生して数えた 1 フレームあたりの API 呼び出し回数です。

**データ量 (出力 .js、128×72) — v5.4.0 比**

| 映像 | ディザなし | Blue Noise | 呼び出し/フレーム (ディザなし): v5.4.0 → `rect` / `list` |
|---|---|---|---|
| パン (風景) | **−88%** (237 → 28 KB) | −43% | 1190 → 402 / **5.0** |
| アニメ風 (字幕・まばたき) | **−77%** (75 → 17 KB) | −64% | 513 → 107 / **8.8** |
| 白黒シルエット | **−75%** (73 → 18 KB) | −67% | 623 → 94 / **2.1** |
| testsrc2 | −62% | −58% | 1282 → 188 / **19.4** |
| mandelbrot | −47% | −57% | 762 → 424 / **23.3** |

- 256×144 でも −54〜88% (`.mcaddon` と同じ deflate 圧縮後は −58〜94%、Blue Noise の行を含む)。v5.4.0 は 100 チャンクを超える範囲の常時読み込みを登録できず、256×144 以上ではスクリーンを設置できませんでした (修正済み)。
- 置くブロックの数も減ります (キーフレームで全ブロックを置き直さない): アニメ風 513 → 365 / フレーム。
- Blue Noise は模様が画面に固定されるため動き補償が効きにくく、主な効果はラン位置の符号化とディザの決定化 (v5.4.0 はスレッド間で乱数を共有していたため、静止部分でもフレームごとに模様が変わっていた) によるものです。v5.4.0 の Blue Noise はスレッド間で乱数を共有していて出力が実行ごとに変わる (例: アニメ風 128×72 で 144〜308 KB) ため、Blue Noise の削減率は 1 回の計測による目安です。

**3D ホログラム (64×48×16、60 フレーム) — 3D 対応前 (2D 動き補償・中空・奥行きごとの長方形) との比較**

| 映像 / モード | データ量 | 呼び出し/フレーム `rect` | `list` |
|---|---|---|---|
| シルエット / `extrude` | 296 → 170 KB (**−42%**) | 1868 → **67** (−96%) | 2.4 |
| シルエット / `inflate` (新規) | 156 KB (動き補償なしなら 250 KB) | 743 | 2.3 |
| mandelbrot / `relief` | 195 → 167 KB (−15%) | 801 → 397 (−50%) | 21 |
| testsrc2 / `relief` | 25 → 26 KB | 47 → 22 (−54%) | 3.5 |

**2.5D パラメトリック立体 (Phase 8.3)** — 同じ映像を立体のボクセルのまま送った場合 (`--volume-encoding voxels`) との比較。省略するフレーム・置くブロック・呼び出しはまったく同じで、データだけが減ります (deflate 圧縮後):

| 映像 / モード | ボクセル | 2.5D | 削減 |
|---|---|---|---|
| シルエット / `extrude` | 54.8 KB | 8.5 KB | **−85%** |
| シルエット / `inflate` | 77.0 KB | 17.9 KB | **−77%** |
| mandelbrot / `relief` | 92.5 KB | 42.5 KB | −54% |
| testsrc2 / `relief` | 10.7 KB | 4.7 KB | −56% |

- アドオン側で立体に組み立てる処理は、変わった列 (relief は隣の段が変わった列も) だけなので、モックでの 1 フレームの処理時間は同じか少し短くなりました (rect で 0.8〜1.9 ms → 0.8〜1.5 ms)。

- 3D 動き補償: 12×12×12 の模様付きの箱が 1 マスずつ動く .vox では、差分フレーム 1 枚あたり **奥へ 108 → 23 B (−79%)**、**横 / 上下 180 → 23 B (−87%)** (2D の動き補償は奥行き方向の動きを予測できない)。
- `relief` の奥行きのヒステリシス (既定 1 段) は mandelbrot で データ −11%・呼び出し −19%、Blue Noise のパンで データ −34%。ディザなしのパンだけはデータが増えますが (23 → 41 KB)、置くブロックは −27%・呼び出しは −45% です。

設計・先行事例・計測の詳細は [docs/research/phase7x.md](docs/research/phase7x.md) を参照してください。

## ❓ よくある質問 (FAQ)

**Q. Java版で使えますか？ (Does this work on Java Edition?)**
A. いいえ、統合版 (Bedrock Edition) 専用です。

**Q. スマホやスイッチでも動きますか？ (Will it run on mobile/consoles?)**
A. 安定版の API だけを使っているので動く想定ですが、**まだ確かめていません** ([対応環境](docs/COMPATIBILITY.md))。軽量・標準プリセットから試してください。動いた・動かなかったを Issue で教えてもらえると助かります。

**Q. GPU があるのに CPU で変換されます。**
A. 処理ログの `[MVCodec]` の行を確認してください。PyTorch (または torch-directml) が入っていない場合や、GPU のテスト変換に失敗した場合は CPU になります。DirectML は Python 3.13 に対応していないため、Python 3.12 の環境に `requirements-directml.txt` を入れてください。Floyd-Steinberg などの CPU 専用ディザを選んでいる場合も CPU で処理されます。

**Q. 「ffmpeg が見つかりません」と表示されます。**
A. Windows 版の EXE なら、`BlockVideoPlayer.exe` と同じフォルダに `ffmpeg.exe` があるか確かめてください。無ければ (ウイルス対策ソフトが隔離した場合も) zip を解凍し直してください。Python で動かしているなら、`ffmpeg -version` がターミナルで動くか確認し、動かない場合は `ffmpeg.exe` をツールと同じフォルダに置いてください。

**Q. 再生が重い・カクつきます。**
A. 解像度を下げる (軽量・標準プリセット) か、fps を下げてください。1 tick あたりのブロック設置数には上限があり、超えた分は次の tick に持ち越されます。GUI の「再生負荷の目安」で作る前に目安が分かり、再生後に `/scriptevent badapple:stats` で実際の fps・遅れたフレーム・映像の遅れを確かめられます ([性能の測り方と目安](docs/PERFORMANCE.md))。

**Q. 作り直したアドオンを入れたら同じパックが 2 つ並びます / 更新されません。**
A. パック名とコマンド接頭辞が同じなら同じパック (同じ UUID) として作られ、バージョンはビルドごとに上がります。名前か接頭辞を変えると別のパックとして扱われます。

**Q. 2 つのアドオンを同じワールドに入れたら、片方のコマンドとビデオスクリーンが動きません。**
A. コマンドの接頭辞が同じだと、後から読み込まれた方が動きません (既定はどれも `badapple`)。パック名だけでなく、接頭辞もアドオンごとに変えて作ってください。v6.48.1 からは、動かない方のアドオンが理由をチャットに出します。

## 🗺 ロードマップ (Roadmap)
ここは v6.9 までの到達点の一覧です。今後の計画と優先度は [TODO.md](TODO.md)、今の実装と確かめた範囲は [PROJECT_STATUS.md](PROJECT_STATUS.md) にあります。
This list covers milestones up to v6.9. For the current plan see [TODO.md](TODO.md); for what is implemented and tested see [PROJECT_STATUS.md](PROJECT_STATUS.md).

- [x] MP4対応 (Video format support)
- [x] GUI実装 (GUI Builder)
- [x] 音声同期再生 (Audio Sync)
- [x] GPU対応 (NVIDIA CUDA / AMD ROCm・DirectML / Intel DirectML)
- [x] マルチ動画パック対応 (Multi-video support)
- [x] **Phase 7: Research Edition**
  - オブジェクト指向JSエンジン (VideoPlayer クラス。今の版では `setup` で前の画面を片付けるので、同時に再生できるスクリーンは 1 つ)
  - 局所的SSIMベースの知覚的RDO (エッジ・ディテール保存)
  - シーン適応型パレット & シーンGOP (0.5*SAD + 0.3*Hist + 0.2*Edge)
  - 統合ベンチマーク (SSIM, PSNR, LPIPS, ΔE2000)
- [x] **Phase 7.x: 次世代予測圧縮 (Next-Gen Prediction)** — `varint_rle_v5`
  - [x] Motion Vector Prediction (動き予測) — 8×8 ブロック、局所 ±4 + 縮小画像での全体探索。立体は 8×8×8 ブリックで (dx, dy, dz) ±2
  - [x] Tile Dictionary (タイル辞書圧縮) — エンコーダとデコーダが同じ規則で作る暗黙の辞書 (送らない)、新しい順の番号で参照、タイルの大きさ 4 / 8 を自動選択
  - [x] ラン位置の間隔符号化 (平面 128×72 で −27〜43%)、差分 / 動き / タイル / 両方 からフレームごとに最小を選択
  - [x] まとめ置き描画 (`fillBlocks` の箱・`ListBlockVolume`)、キーフレームで変わったブロックだけを置く、実機ベンチマーク (`bench`)
- [x] **3D立体ホログラム再生 (3D Hologram playback)** — `relief` (ヒステリシス付き) / `extrude` / `inflate` / MagicaVoxel `.vox` (シーングラフ・アニメーション対応)、3D の箱でまとめて設置、建築限界内への自動調整、等角投影のプレビュー
- [ ] **Phase 8: ワールド内レンダリングと知覚的な安定化 (In-World Rendering & Perceptual Stability)**
  - [x] **8.1 描画方式の自動選択**: `bench` で「1 回の呼び出しの費用」と「1 ブロックの費用」を分けて求めてワールドに保存し、描画方式 `auto` (既定) がフレームごとに「呼び出し回数 × 1 回の費用 + ブロック数 × 1 ブロックの費用」が最小の方式 (箱 / 座標リスト / 1 個ずつ) を選ぶ。初期値は実機 (Windows) の測定値: `fillBlocks` 1 回 15 µs + 1 ブロック 0.55 µs、1 個ずつ 2.3 µs、座標リスト 1 ブロック約 1.4 µs
  - [x] **8.2 ディザの時間的安定化**: 前のフレームのブロックの色が新しく選んだ色とほとんど変わらなければ変えない **条件付き更新** (`--temporal-hysteresis`、既定 24)。Blue Noise では v6.2.0 よりデータ −7〜48%・置くブロック −7〜51% (パン 949 → 470 / フレーム)、画質の低下はわずか。ディザ模様を全体の動きに合わせてずらす方式 (`--dither-follow-motion`) も実装したが、データは減っても置くブロックが 4.5 倍になるので既定では無効
  - [x] **8.3 2.5D パラメトリック立体**: `relief` / `extrude` / `inflate` を「色の平面 + 高さ (厚み) の平面」の 2 枚の 2D 映像として送り、アドオン側で変わった列だけを立体に組み立て直す (`--volume-encoding`、既定で有効)。2D の動き補償・タイル辞書がそのまま効き、置くブロック・呼び出しは同じままデータが **−54〜85%** (deflate 圧縮後)
  - [x] **8.4 エントロピー符号化**: フレームをヘッダ・動きベクトル・タイル・ランの間隔・長さ・色の 8 個のストリームに分け、GOP ごとの静的ハフマン符号 (Smacker 型) で圧縮 (`varint_rle_v6`、`--entropy` で既定)。置くブロックと画質は同じまま、`.js` (ゲーム内のメモリ) が **−35〜−53%**、`.mcaddon` が **−26〜−36%**
  - [x] **8.5 ブロックモードのレート歪み最適化**: 8×8 ごとに「減色のまま / 前のフレームのまま / 動き補償の予測 / 1 色 / 2 色」を、色差 + 強さ × (置く費用 + データ量) で選ぶ (Smacker・RoQ 型、`--block-rdo`、既定の強さ 16)。データ形式は同じまま、Blue Noise でデータ **−13〜−44%**・`rect` の呼び出し **−23〜−53%**、描画時間の見積もり −8〜+1%、色差は 5 本中 4 本で改善。タイルの回転・反転の参照は Blue Noise で 0〜4.6% (上限の見積もり) と小さく、データ形式の変更に見合わないので見送り
  - [x] **8.6 構造物とクローンによる描画** (調査の結果見送り): 構造物は実機で 1 ブロック 2.31 µs と座標リストより遅い。`cloneBlocks` (Script API 2.10.0 = Minecraft 26.50 以降) で動きベクトルのブロックをコピーしても、コピーが 1 ブロック 0.5 µs なら描画時間 −1% 以下 (変わるマスだけを置く今の方式がもともと速いため)。対応する Minecraft の版を狭める代償に見合わない
  - [x] **8.7 ホログラムの素材と入力**: ステンドグラス 16 色の半透明パレット (`--palette glass`、公式テクスチャから測った色)、AI の単眼深度推定 (Depth Anything V2) で深度動画を作る `scripts/make_depth_video.py`、チャンクにそろえた設置 (`setup align`、またぐチャンク −14〜−24%)
  - [x] **8.8 実映像での評価**: Blender Foundation のオープンムービー 3 本 (実写・CG・アニメ、CC-BY 3.0) で、データ量・画質・ちらつき・描画時間の見積もりを測る `benchmark/real_video_bench.py` と週 1 回の CI。v6.6.0 比でデータ −34〜−49%、描画時間 −2〜−34% (実写で一番効く)
- [ ] **Phase 9: 映像に合わせた自動調整 (Content-adaptive encoding)**
  - [x] **9.1 最適化の強さの自動選択** (`--block-rdo auto`、既定): フレームごとに、色の誤差の増え方が予算以内の一番強い強さを選ぶ。固定の 16 と比べ、8 本の映像でデータの削減は同程度 (平均 −34% → −37%) のまま、MS-SSIM の一番大きい低下が −0.041 → −0.021
  - [x] **9.2 パレットの色数の自動選択** (`--palette-colors auto`、既定): シーンごとに 24〜64 色から選ぶ。9.1 と合わせて v6.8.0 の既定より描画時間 −3〜−16%、座標リストの呼び出し −25〜−48%、データ 平均 −16%

詳細は [TODO.md](TODO.md) を参照してください。

### 🧭 今後の機能の構想 (2026-11 の案) / Feature ideas (Nov 2026)
2026-11-22 に出した機能案を、今のコード (v6.41.2) と照らし合わせて整理したものです。**まだ計画で、着手はしていません。** [TODO.md](TODO.md) の「進め方の決まり」(信頼性 → 実機での確認 → 使いやすさ → … → 独自機能 → 利用者を増やす) に従い、TODO.md の **P0 が片付いてから** 下の順に進めます。正式な優先度と状態は TODO.md に移してから管理します。
Ideas from 2026-11-22, checked against v6.41.2. Not started; they come after the P0 items in TODO.md and will be moved there before work begins.

2026-12-25 に、追加の案 (リアルタイム配信・自動の口パク・VR など) を見直し、できそうなものだけを足しました。見送ったものと理由は [TODO.md](TODO.md) の「2026-12-25 の追加案 (Phase 6〜10) の扱い」にあります。
More ideas were reviewed on 2026-12-25; only the feasible ones were added here and in TODO.md.

前提 (調べて分かったこと):
- **ベータ API は使わない。** Realms では「試験的な機能」を有効にできないので、ベータ API を 1 つでも使うと Realms で動かなくなる。今と同じく安定版の `@minecraft/server` / `@minecraft/server-ui` だけで作る。
- **ゲームの中からネットワークには出ない。** `@minecraft/server-net` は BDS 専用 (ゲーム本体・Realms では動かない)。外から映像を送るときは、ゲーム側の `/connect` (WebSocket) を使う。

すでにあるもの (新しく作らない): コンパスのリモコン・10 言語・サンプル入りのアドオン・画質のプリセット・`bench` / `stats`・スクリーンブロック (16 個 / 同時 4 再生、スクリーンごとのループ)・Blue Noise ディザ・ガラスのパレット。

| 段階 | 機能 | 今の状態 | 中身 |
|---|---|---|---|
| **A. すぐ遊べる** | 劇場キット | 実装済み (PC の実機で確認) | `/badapple:stage cinema\|live` (画像モードは `/badapple_img:stage`) で会場を建てる。会場入りの `.mcworld` も作れる ([ワールドの出力](docs/WORLD_EXPORT.md)) |
| | 端末ごとの調整 | 実装済み (スマホ・ゲーム機は未確認) | `/badapple:quality` (近くの端末のメモリの段階で描き直しの回数を決める) と、軽いプリセット「スマホ・Switch」、画像モードの「両方の大きさ」 |
| | 遠いスクリーンを止める | 新規 | 近くに誰もいないスクリーンは描画を止め、戻ったら今の位置から描き直す |
| **B. 作る人向け** | スクリーンをコマンドで操作 | 実装済み (スクリーンブロック) | `/<接頭辞>:screen <番号> play\|pause\|stop\|seek …`・`screenset`・`screennear`・`screenall` を足し、コマンドブロックとレッドストーンから動かせるようにする (マップ作り向け) |
| | プレイリスト | 実装済み (スクリーンブロック) | スクリーンごとに動画の並び・続けて再生・全体のループ。操作画面の「プレイリスト」と `/badapple:screen <番号> list` |
| | 字幕 | 実装済み (ブロック) | `.srt`・`.vtt` を読み、actionbar に時間を合わせて出す。`/badapple:subtitles` で人ごとに切り替え ([字幕](docs/SUBTITLES.md)) |
| | サイネージ | 新規 | 画像のスライドショーを流し続ける (サーバーのロビー向け) |
| **C. 見せる** | プレビューの動画を書き出す | 実装済み (Windows 版の「動画を書き出す」) | ゲーム内と同じ規則で復元した MP4 を、変換ツールの画面から書き出す。縦 9:16 (Shorts・TikTok) と、任意の小さなクレジット |
| | 撮影用のカメラ | 実装済み (`/badapple:film`) | スクリーンのまわりを決まったカメラワークで回り、録画しやすくする (Minecraft の `/camera` と名前がぶつかるので `film`) |
| | 音のビジュアライザ | 新規 | 変換ツールで音の大きさ・帯域を先に計算して映像にし、ゲーム内では普通の動画として流す (ゲーム内で音は解析しない) |
| | 1 コマを建築として保存 | 新規 | 好きなフレームをピクセルアートの `.mcstructure` に |
| | パレットの追加 | 一部 (ガラスはある) | サバイバルで手に入るブロックだけ・光るブロック中心 (夜でも見える) |
| | 自動の口パク | 新規 (TODO P2-7) | 音声から MMD の人形の口の動きを作る (Windows 版) |
| | 字幕の自動作成 | 新規 (TODO P2-8) | 手元の PC で音声を聞き取り、直せる `.srt` にする。音声は外に送らない (Windows 版) |
| **D. 他に無いもの** | 分岐する動画 | 新規 | 再生の後にフォームで選び、選んだ動画へ進む。B のコマンドを使う |
| | 複数人の同期 | 計画あり (スクリーンシステムの Phase 3) | 距離での音量の減衰・操作の権限・途中で入った人の音 |
| | ビデオウォール | 新規 | 並べたスクリーンで 1 本の動画を分けて映す |
| | ライブ (PC 限定・試験的) | 新規・**先に計測** (TODO P3-11) | 外の PC アプリが WebSocket サーバーになり、`/connect` で入ったゲームにコマンドで映像を流す (音は流せない)。チート・「暗号化された WebSocket を要求」の解除が要る。**1 秒に流せるコマンドの数を先に測り**、使える解像度と fps が出なければやめる |
| | 人形が見る人の方を向く | 新規 (TODO P3-12) | 画像モードの MMD の人形の頭を、見る人それぞれのカメラの方へ向ける |

**URL からの取り込み** (スクリーンシステムの Phase 5): 動画のファイルを直接指す URL は、v6.46.0 から取り込めます (Windows 版・ブラウザ版。実際のサイトからは未確認)。**YouTube などの動画のページからの取り込みは入れません。** YouTube の利用規約は、明示的に許された場合を除いてダウンロードを禁じているためです。
**Importing from URLs:** a URL that points straight to a video file works since v6.46.0 (Windows app and web converter; not tested with real sites yet). Downloading from YouTube pages stays out, because its Terms of Service forbid it.

## 📝 謝辞 (Acknowledgments)
- Original Java Datapack idea inspired by [umbreonben/mc-cushion-bad-apple](https://github.com/umbreonben/mc-cushion-bad-apple).
- Video processing powered by **FFmpeg**. Windows 版の EXE には FFmpeg (GPLv3、gyan.dev のビルド) が入っています。ライセンスとソースの場所は EXE の隣の `ffmpeg-license/` に、FFmpeg のソースは各リリースに添付しています。

## 🤝 コントリビュート (Contributing)
Issue や Pull Request はいつでも歓迎します！ 不具合・要望は [Issue のテンプレート](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/issues/new/choose) から送ると、必要な情報 (アドオンの版・Minecraft の版・端末) を書き漏らしません。
Feel free to open an Issue or submit a Pull Request! The [issue templates](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/issues/new/choose) ask for the versions and device we need.

- **いただいた声の扱い**: Issue・CurseForge のコメント・ダウンロード数は 2 週間に 1 回ほど確認し (`python scripts/traffic_report.py`)、不具合は [既知の問題](docs/KNOWN_ISSUES.md) へ、要望は [TODO.md](TODO.md) の優先度に反映します。実機での動作報告は [対応環境](docs/COMPATIBILITY.md) の表に追記します。
- **How feedback is used**: issues, CurseForge comments and download counts are reviewed about every two weeks; bugs go to the known-issues page, requests into TODO.md priorities, and device reports into the compatibility table.

## 📜 ライセンス (License)
This project is licensed under the [MIT License](LICENSE).

- 作ったアドオンは、使う権利のある動画なら配布できます。中の `LICENSE.txt` は残してください。
- プレイヤーや変換ツールの改変版を公開するときは、見分けがつくように「Block & Image Video Player」とは別の名前を付けてください。

---

## 🏷 Releases

すべての版の変更点は [CHANGELOG.md](CHANGELOG.md) にあります / Full history: [CHANGELOG.md](CHANGELOG.md).


- **v6.48.1**: 直すだけの版。ブロックモードで、一時停止・停止をしても音が続く、シーク・再開の後に音がずれるのを直した (再開は、音の区切りの頭へ最大 10 秒戻る)。同じ接頭辞のアドオンを 2 つ入れたときに、動かない理由をチャットに出す。ワールドを開き直した後に同じ動画が再生されない・`setup` で前の画面が残る・字幕の `<` と `>` の間の文字が消える、などの直し。
- **v6.48.0**: レッドストーンで動くビデオスクリーン、画面の色に合わせた光・粒・位置のある音、時刻のコマンド (cue)、端末に合わせた重さの調整 (`/badapple:quality`)、アメリカの有名な会場をモチーフにした映画館とライブ会場 (`/badapple:stage`、画像モードは `/badapple_img:stage`)、投影台とプロジェクターの新しい形、画像モードのモニターのブロック、会場入りのワールドのファイル (`.mcworld`)、作っている間の進捗バーと残り時間、ブラウザ版の編集の画面と速い変換。MMD のなめらかな三角形の人物で、服と髪がちぎれて見えたのを直しました。[変更点](CHANGELOG.md)
- **v6.47.0**: MMD の描いた動画と人物を GPU で速く作る (試験的。Windows 版の「GPU で速く作る」。EXE にも GPU の描き手を同梱)。減色を速くする設定 (`--palette-priority speed`)。Windows 版の窓を画面に収める (設定の欄をスクロール。高さ 1080 の画面で作るボタンが画面の外に出ていた)。Windows 版の「再生のしかた」に作った動画を全部出す・ブラウザ版で作る前に失敗したときに前のプレビューを消す・コマンドの接頭辞の長さを作り始める前に確かめる・だまし絵の背景の映像が無いときにアドオンを作るところで止める (#186・#193・#235・#236)。Windows 版のダイアログをメインの窓の上に開く。動画を選ばずに「字幕を選ぶ…」を押すと先頭の動画に付いていたのと、できたときの収録動画の数のずれを直す。
- **v6.46.0**: プロジェクター (置いた向きの先の壁に画面を立てる)。画像モードにもビデオスクリーンのブロック。ビデオスクリーンの音を距離で小さく・人ごとの音量 (/<ns>:myvolume)。URL から動画を追加 (Windows 版・ブラウザ版)。ブラウザ版の画像モードを高画質で (選んだときだけ)。Windows 版に画像モードの設定と動作の報告。画像モードの stats に TPS。実機の確認の道具。
- **v6.45.0**: MMD の人物をなめらかな三角形で出せるように (選んだときだけ、--figure-shape mesh)。ブラウザ版で音声だけのパックを作れるように。ビデオスクリーンのサバイバルのレシピ。Windows 版に FFmpeg 9.1 を同梱。README を 10 言語に。画像モードを正式な機能に。
- **v6.44.0**: showcase を MMD の見せ方がすべて入ったオールインワンに (ブロックの人形・ガラスケースの人物・描いた見せ場)。動画を切り替えたときに前の立体が残ったのを直した (ワールドを開き直した後も)。Windows 版でブロックの MMD の人形に選んだ曲を入れる
- **v6.43.1**: v6.43.0 の総合テストで見つかった問題を直した。画像モードのコマンドラインで画像 1 枚なら ffmpeg が無くても作る、MMD を描いた見せ場を描いた fps のまま入れる、MMD だけのときに重い設定と聞かない、動画の書き出しで元の音声を入れるかを選ぶ、ブラウザ版の知らせ (開けないファイル・同じファイル・範囲の外の値・失敗・最後のファイルを外したとき)
- **v6.43.0**: 撮影用のカメラ (/<ns>:film)・Windows 版の動画の書き出し、スクリーンのコマンド (screen・screennear・screenall・screenset) とスコアボード・終わったときのコマンド、スクリーンのプレイリスト、字幕 (.srt・.vtt)、MMD の見せ方を選ぶ。実機の確認で見つけた、撮影の後に視点が戻らない・数を渡すと構文エラーになる不具合と、ブラウザ版の画像モードが作れなかったのを直した
- **v6.42.0**: 置く前に場所と向きを確かめる setup (粒の枠と確かめの画面)・手順書の本・天井に貼る setup ceiling。画像モードの MMD の人物を表情・口・髪とスカートの揺れ・カメラ・BVH つきに (試作)。MMD を動画に描く scripts/render_mmd.py と、Tier ごとの大きさのサブパック (試作)。
- **v6.41.2**: 壊れた .vox で、生のエラーではなく理由を出す。画像モードで SIZE の外のボクセルがある .vox を変換できる。既知の問題・ストアの文・ブラウザ版の説明 (チート・利用数) とパックの変更履歴を直した (外部の監査の #210〜#216)。
- **v6.41.1**: v6.41.0 の Windows 版 (EXE) の画面で .mcaddon を作れなかったのを直した。外部の監査の 51 件 (途中で切れた・壊れた動画、アナモルフィックの動画、引数の範囲、リモコンとスクリーンブロックの権限、ブラウザ版の止まる・中止 など) を直した。
- **v6.41.0**: スクリーンブロック (ビデオスクリーン) を追加。置いて使うと動画を選んで再生でき、16 個まで置けて 4 個まで同時に再生できる (PC の実機で確認)。くり抜いたカボチャでゴーレムができて画面が崩れるのを直した。リモコンのシークの絵を直した。
- **v6.40.1**: 変換ツールの修正。途中で切れた動画 (ダウンロードの途中で止まった mp4 など) を黙って短く変換せず止める。EXE をコマンドから使うと `--help` が出ない・失敗でダイアログが出て終わらないのを直し、`--threads 0`・512 を超える `--width` / `--height` を断る。
- **v6.40.0**: 画像モードにガラスケースの立体と、骨で動かす MMD の人物 (試作、`convert_image_mode.py` と Windows 版。PC の実機で確認)。2 回目の全体の監査で見つけた 10 件 (壊れた `.pmx`・`.vmd` で固まる、踊りと曲の長さの上限、`--figure-voxels`・`--views` の上限 など) を直し、MMD の IK を約 30% 速くした。
- **v6.39.0**: ブラウザ版のページを作り直した。8×8 の最適化の継ぎ目を減らした。全体の監査で見つけた 13 件 (ブラウザ版の接頭辞 `minecraft`、`.mcaddon` の書き込みの途中の失敗で前のファイルを壊す、壊れた `.vox` で固まる など) を直し、Pillow 13 以上に。
- **v6.38.0**: 画像モードの時計を実時間に (TPS が下がっても音と映像がずれない)・シークと再開の直後に音が出る。人物の切り抜きで、音声が映像より短い動画が失敗するのを直した。画像モードに JPEG のシートと同じ絵のコマをまとめる設定 (任意)。画面に勧めるモードとよくある失敗の原因 (実機では未確認)。
- **v6.37.1**: 画像モードで `play` のたびに、再生の最初の約 1.5 秒画面が横を向いていたのを直した (PC の実機で確認)。
- **v6.37.0**: 画像モードが夜でも暗くならず、縮め方とシートの詰め方で画質を保ったままパック −33%。ブロックモードに空や壁のムラを減らす --flat-areas (試験的)。
- **v6.36.0**: 画像モードがブロックモードと同じ操作に (リモコン・音量・`setup wall`・10 言語)。画質・なめらかさ・長さのどれを優先するか選べ、ブロックモードと 1 つのファイルにまとめられる。名前を Block & Image Video Player に (PC の実機で確認)。
- **v6.35.0**: Windows 版の画面とブラウザ版でも、試作の画像モードのアドオンを作れるように (別ファイル。実機では未確認)。
- **v6.34.0**: はじめての人への案内、再生と変換のバグ修正、大きな画面 (高すぎる壁・一部が読み込まれていない画面)、人物の色を優先するパレット (任意)。
- **v6.33.0**: **試作の画像モード** (`convert_image_mode.py`)。動画のコマを PNG のアトラスにして板状のエンティティで 30 fps 再生する別のアドオンを作る。方式 A (マテリアルを変えない) と方式 C (USE_UV_ANIM。将来の更新で壊れるリスクあり) を切り替えて比べられる。実機では未確認。ブロックモードは変更なし。
- **v6.32.1**: リモコンで動画を選ぶとすぐその動画に切り替わるように修正。「次の動画」が進まない・選択中の表示が変わらない・シークが前の動画に効く問題を直した。
- **v6.32.0**: **チート無しで遊べる短いコマンド** (`/badapple:setup`・`/badapple:play <動画ID>` など。`/scriptevent` も使える)。Script API 2.6.0 に移行し、常時読み込みをこのパック専用の枠 (TickingAreaManager) に。**Minecraft 1.26.10 以降が必要**。実機で確認済み (動画 ID の入力の候補は出ない)。
- **v6.31.0**: できあがりのプレビュー (ブラウザ版は元の動画と並べて再生、Windows 版はアドオンの隣に GIF)。画像 (PNG・JPEG・WebP) から止まったブロックアート。同じ動画の立体版と平面版をセットで入れる (音声は共通)。ブラウザ版: カメラで撮って変換、MMD のモデルと踊りを立体に、10 言語、音声を OGG に (10 秒で 441 KB → 約 31 KB)、画質の設定を Windows 版にそろえた、動画を最後まで変換 (以前は 60 秒で切れていた)、簡易的な利用数。
- **v6.30.1**: 自動パレットのブロックを、混ぜたときの色の誤差で入れ替える (ジャンル 24 本でぼかした色差 −0.69%、実写 16 本で −0.30%、データ +0.3〜0.5%)。
- **v6.30.0**: だまし絵の投影・描き直し・展開を高速化 (出力のブロックは同じ。数字はモックの実測で、実機の FPS・TPS は未測定)、描きかけのフレームで一時停止したときの不具合を修正、AI の切り抜きの先読みの補修とメモリ不足・失敗の扱いを改善、統計とログを追加。
- **v6.29.2**: setup の直後に再生すると、読み込まれていないチャンクに置けず最初の画面に穴が開く問題を修正 (読み込まれるまで最大 10 秒待つ)。
- **v6.29.1**: iPhone の Safari・Chrome のブラウザ版で音声をデコードできなかった問題を修正 (動画から AAC の音声トラックだけを取り出してデコードする)。
- **v6.29.0**: `setup face` (見ている方向に向けて置く)・`setup wall` (平面を壁のように立てる)。音声の入っていない動画を再生するとチャットで知らせる。音声をメモリの少ない端末でも読み込ませる。
- **v6.28.0**: はじめてガイド (FFmpeg・GPU・メモリ・AI・保存先・Minecraft を自動で調べ、動画を選ぶと勧める設定とアドオンの大きさの見込み、作り終わると保存先を開く・Minecraft に読み込む・再生のコマンド)。AI の人物の切り抜きを別のプロセスで、空きメモリから重さを選び、メモリ不足ならやり直す。
- **v6.27.1**: MMD のエクストリームの重さの見込みを実機の値 (高さ 80 で 217 ms) に合わせた。
- **v6.27.0**: Windows 版に「MMD を高解像度で (エクストリーム)」: MMD の人物の高さの上限を 128 ブロック (だまし絵は 80) に。重さの見込みと勧める fps を処理ログに出す。
- **v6.26.0**: アニメの人物の切り抜きで、アニメ向けのモデルが人物を見つけないフレーム (3DCG の強い照明・全身が小さい場面) を、GPU があれば BiRefNet_lite (約 115 MB) で切り抜き、写真向けのモデルが人物らしいと見る塊だけ残す。
- **v6.25.0**: Phase 10.3。自動パレットの代表色に一番近いブロックを、減色と同じ OkLab (色合い × 2) で選ぶ (暗い舞台の灰色の床が錆びた色の粒になっていた。実写 16 本で色差 −1.0%)。人物の切り抜きで、速く動く腕や脚に残像が出ないように。
- **v6.24.0**: Windows 版の表示モード「アニメの人物を切り抜いて立体に (AI)」(skytnt/anime-seg、初回に約 176 MB、GPU があれば使う。見つけないフレームだけ写真向けのモデル)。人物の切り抜きを元の縦横比・長い辺 640 で (形が細かく、後ろの壁の映像がぼやけない)。
- **v6.23.0**: Phase 11.2。変換が速く (結果は 1 バイトも変わらない)。ブラウザ版で 1 コマ 128 × 72 が 62 → 49 ms、256 × 144 が 225 → 126 ms。Windows 版の CPU で −24%。パターンディザは同じ色の画素をまとめて計算、区間符号のループを軽く、ランの varint を numpy でまとめて書く。
- **v6.22.1**: だまし絵にする、動画から作る立体を長い辺 80 ブロックまでに縮める (人物の切り抜きを 128 × 128 にしたら背景の映像が 320 × 192 に広がり、実機で 3 fps に落ちた)。再生負荷の目安がだまし絵の舞台と背景を数える。人物の切り抜きを細かく (短い辺 520)。
- **v6.22.0**: Phase 12.3。MMD のモデル (.pmx) と踊り (.vmd) から立体 (IK・付与あり、物理・表情なし)。表示モード「人物を切り抜いて立体に (AI)」(DeepLabV3、だまし絵なら人物を消した映像を背景に)。2.5D の立体で自動パレットの場面の切り替えで止まることがあった問題を修正。
- **v6.21.0**: Phase 12.2。だまし絵の後ろの壁に背景の映像 (GUI・ブラウザ版の「だまし絵の背景の映像」、`--stage-background`)。左右の壁は人物の写る所だけブロックを置く。サンプルの `dancer` に背景の映像。
- **v6.20.0**: Phase 12。視点に合わせただまし絵 (`--view anamorphic`、GUI とブラウザ版の「だまし絵」)。立体をブロックで置かず、見ている人の目の位置から見たとおりに床と 3 枚の壁の箱に描き、歩き回ると描き直す。3D サンプルとショーケースに自作の踊る人物 (`dancer`) を追加。
- **v6.19.0**: Phase 11.1。ブラウザ版 (PyTorch が無い) の自動パレットを、Windows 版と同じ K-Means (numpy) に。実写 16 本で色差 −4.5% (最大 −17%)、Windows 版との差は 0.1% 以内。変換中に進み具合のバーが動くように。
- **v6.18.3**: サンプル (平面) とショーケースの平面スクリーンの映像を、テスト用の模様から、曲付きの自作アニメ (夕焼け・夜の花火・虹と猫、`scripts/make_demo_video.py`) に。
- **v6.18.2**: 2.5D・立体が重い場面で遅れる問題を修正。変わったブロックを探す盤面の走査を、1 tick に置くブロック数の上限の回数に数えていたため、置くブロックが少なくても 1 フレームが 3 tick 以上にまたがっていた (実機の録画で 10 fps のレリーフが約 8 fps)。利用者のレリーフをモックで再生して、遅れたフレーム 1015 → 24。
- **v6.18.1**: ゲームがブロックの設置を断ったとき、再生ごとに 1 回、数と理由をチャットに表示 (実機の録画で、2.5D のレリーフに前の場面の柱が残る場面があったため)。
- **v6.18.0**: Phase 10.3。自動パレットが代表色に一番近いブロック 1 つしか選ばず、近いブロックの無い色 (暗いオリーブ色・鮮やかな青など) は混ぜる相手が無かった。遠いときは混ぜて一番近くなる 2 つを選ぶ。ジャンル 24 本で色差 −1.6%・実写 16 本で −3.9%、データ +0.2〜1.9%。
- **v6.17.0**: Phase 10.3。白い背景のぼかしなどのなめらかなグラデーションで、8×8 を単色・2 色で塗らないように (違う白のブロックがまだらな四角に並んでいた)。色合いの無い明るい灰色のブロック (方解石など) が少し赤みのある白と同じ色として除かれていたのを直し、221 色に。ジャンル 24 本で色差 −2.0%・実写 16 本で −1.2%、データ +2〜4%。
- **v6.16.0**: Phase 10.2。GOP の圧縮を静的ハフマン符号から、確率を学習しながら符号化する区間符号 (LZMA 型、ランの色は直前の色を文脈に) に。画質は同じまま、評価用 8 本で −17%、アニメ MV で JS ファイル −25%・.mcaddon −14%。GOP を開き終わる前から、できたフレームを再生する。EXE 版の既定の保存先を EXE と同じフォルダに。
- **v6.15.0**: Phase 10.1。動画のデータを JS の文字列にする方法を 15 ビット/文字 (UTF-8 で 1.6 倍に膨らむ) から base64 に。画質は同じまま、JS ファイル −16%・.mcaddon −15%・ゲーム内のデータの展開 −33%。以前の形式のデータも読める。
- **v6.14.0**: Blue Noise のディザを、近い色を最大 8 つの割合で混ぜるパターンディザ (Knoll) に。暗いグラデーションのザラつきが減り、肌などの色合いも混ざる。ジャンル 24 本・実写 16 本で色差 −8〜9%・MS-SSIM +0.011〜0.013 (全本改善)、データ +2〜3%。
- **v6.13.0**: 8×8 ごとに描き方を選ぶ最適化が、スライドの細い文字を消したり、白い壁・雪・グラデーションに灰色の 8×8 を残したりしていた問題を修正 (1 つの 8×8 で増える色の誤差に上限、`--rdo-block-cap`、既定 5)。新しいジャンル 24 本 (スポーツ・炎・雪山・ビデオ会議・ニュース・ダンス・白黒映画・歌詞動画風・スライド・ネオン) で色差 −5%・MS-SSIM +0.007 (全本改善)、データ +12〜29%。
- **v6.12.0**: 実写の色合いを改善。暗い緑の木の葉や芝生が茶色・青緑のブロックになっていた問題を、色を当てはめるときに色合い (OkLab の a, b) の差を重く見ることで修正 (GPU / CPU 共通。CPU は RGB の距離から OkLab に)。8×8 ごとの最適化でも色合いを重く見る。暗い緑の乾燥した昆布ブロックを追加 (198 色)。実写 16 本 (Xiph の標準テスト映像・Tears of Steel) で色差 平均 −13%・データ −6%、評価用 8 本でも −5%。
- **v6.11.0**: 利用者のゲーム内の録画と元の動画を比べて画質を改善。GPU で変換したときに前の映像が 8×8 の四角で残る問題 (古い更新制御) を修正、黒い画面から始まる場面が最初の場面のパレットを使い回す不具合を修正、自動の色数を少し多めに (倍率 1.05 → 1.02)。その動画で元の映像との色差 −12%・MS-SSIM 0.821 → 0.862。ブラウザ版で MagicaVoxel (`.vox`) の立体アニメにも対応。
- **v6.10.0**: 使えるブロックを 108 → 197 色に拡充 (不透明な立方体で、落ちず・変化せず・まわりに作用しないものすべて。鉱石・金属・原木なども)。1 シーンの色数は最大 127 色、立体はブロックの側面の色で選ぶ (原木は樹皮)。色差 平均 −10%。立体 (2.5D) の色にもブロックモードの最適化 (実写のレリーフでデータ −22%)。**ブラウザで動く変換ツール** (ベータ、インストール不要、[Web 版](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/))。
- **v6.9.0**: Phase 9 映像に合わせた自動調整。最適化の強さをフレームごとに (`--block-rdo auto`)、パレットの色数をシーンごとに (`--palette-colors auto`、24〜64 色) 自動で決める。v6.8.0 の既定より描画時間 3〜16%・座標リストの呼び出し 25〜48%・データ平均 16% 減。実写やパンでは画質を優先し、v6.8.0 で下がっていた MS-SSIM が戻る。
- **v6.8.0**: Phase 8.7 ホログラムの素材と入力。半透明のステンドグラス 16 色のパレット (`--palette glass`、GUI にも追加)、AI の深度推定 (Depth Anything V2) で動画から深度動画を作る `scripts/make_depth_video.py` (人物などが手前に浮き出る)、スクリーンがまたぐチャンクを減らす `setup align`。Phase 8.8 実映像 (Blender Foundation のオープンムービー 3 本) での評価と週 1 回の CI: v6.6.0 比でデータ −34〜−49%、描画時間 −2〜−34%。Phase 8.6 (構造物・`cloneBlocks`) は調査の結果見送り。
- **v6.7.0**: Phase 8.5 ブロックモードのレート歪み最適化。8×8 ごとに「減色のまま / 前のフレームのまま / 動き補償の予測 / 1 色 / 2 色」を、色の誤差と置く費用・データ量の釣り合いで選ぶ (`--block-rdo`、既定 16、平面スクリーン)。データ形式は同じまま、Blue Noise でデータ 13〜44%・`rect` の呼び出し 23〜53% 減、色の誤差は 5 本中 4 本で改善。動き探索を 2〜7 倍高速化。
- **v6.6.0**: Phase 8.4 エントロピー符号化。フレームを意味ごとの 8 個のストリームに分け、GOP ごとの静的ハフマン符号で圧縮 (`varint_rle_v6`)。画質と置くブロックは同じまま、ゲーム内のデータ (`.js`) が 35〜53%、`.mcaddon` が 26〜36% 小さい。GOP の展開を再生の処理の中で少しずつ行うようにし、再生の開始・シークで一瞬止まらないように。
- **v6.5.2**: 色の多い映像 (自動パレット + Blue Noise など) で再生が遅れ、音声が 10 秒ごとに途切れていた問題を修正。座標リストの描画が色ごとに処理を区切っていたため、1 フレームが何 tick にもまたがっていた (実機の録画で 128×128・10 fps が実効約 3 fps)。ブロック 500 個ごとに区切るように直した。
- **v6.5.1**: 実機の録画で見つかった 2 点を修正。リモコンやメッセージの記号 (▶ 🎬 など) が Minecraft のフォントに無く ☒ と表示されていた問題と、立体で 1 フレームの描画が何 tick にもまたがったときに途中で一瞬穴が見えていた問題 (新しいブロックを先に置き、空気にするのは最後に)。README に実際のゲーム内の録画を掲載。
- **v6.5.0**: パレットを 108 色に拡充 (コンクリート・テラコッタ・羊毛・木材・石・レンガなど。重力で落ちず、時間で変化せず、掘っても資源にならないブロックだけ)。ブロックの色を公式テクスチャの実測の平均色に修正。GUI の既定を自動パレット (光るブロックを除く 101 色からシーンごとに最大 64 色) にし、v6.4.0 の既定より色の誤差 (ΔE2000) が 18〜62% 減。`--palette all` (全 108 色) を追加。
- **v6.4.0**: Phase 8.3 2.5D パラメトリック立体。レリーフ・押し出し・ふくらみを「色 + 高さ (厚み)」の 2 枚の 2D 映像で送り、ゲーム内で変わった列だけ組み立て直す (置くブロックは同じで立体のデータ 54〜85% 減)。GUI に「動画の縦横比に合わせる」ボタン・再生負荷の目安・項目ごとのエラー表示、ゲーム内の計測コマンド `stats`、MS-SSIM、自動パレットの色空間・色数のオプションを追加。クイックスタート・対応環境・性能の測り方・テストの記録などのドキュメントを整備。
- **v6.3.0**: Phase 8.2 ディザの時間的安定化。前のフレームのブロックの色が新しく選んだ色とほとんど変わらなければ置き直さない条件付き更新 (`--temporal-hysteresis`) で、Blue Noise ではデータ 7〜48%・置くブロック 7〜51% 減。ディザ模様を映像の動きに合わせてずらすオプション (`--dither-follow-motion`) も追加。
- **v6.2.0**: GUI の再生間隔 (tick) を FPS のスライダー (1〜20 fps) に変更。ゲーム内の言語を「各プレイヤーのゲーム言語 (10 言語)」か「GUI の言語に固定 (全員がその言語で表示、パックが約 20 KB 軽くなる)」から選べるように。
- **v6.1.0**: Phase 8.1 描画方式の自動選択。描画方式 `auto` (既定) がフレームごとに箱・座標リスト・1 個ずつのうち一番速い置き方を選ぶ (実機の測定値を使用。`bench` で自分の端末の値を測って保存できる)。立体の変換を約 4 倍高速化し、変換中の進み具合と残り時間をログに表示。GUI で立体の表示モードを選ぶとディザを自動で「なし」に。
- **v6.0.0**: Phase 7.x 次世代予測圧縮と 3D ホログラム。動き補償 (平面 8×8 / 立体 8×8×8)・暗黙のタイル辞書・ラン位置の間隔符号化で、v5.4.0 よりデータ量 47〜88% 減 (ディザなし)。映像を立体 (relief / extrude / inflate) にしたり MagicaVoxel の立体アニメを再生する 3D ホログラム再生。`fillBlocks` の箱・座標リストでまとめて置く描画 (`render` コマンドで切替) と実機ベンチマーク (`bench`)、キーフレームで変わったブロックだけを置く再生。v5.1.0〜v5.4.0 で作ったアドオンがインポートできなかった不具合 (manifest のバージョン番号) と、256×144 以上のスクリーンを設置できなかった不具合を修正。
- **v5.4.0**: ゲーム内表示の多言語対応。チャットのメッセージとリモコン画面が、各プレイヤーの Minecraft の言語設定 (10 言語、未対応の言語は英語) で表示されるように。変換器のログも GUI で選んだ言語で表示。`main.js` をモック環境で動かす結合テストを追加。
- **v5.3.0**: GUI の多言語対応。画面右上の「🌐 言語」で 10 言語 (日本語・English・简体中文・繁體中文・한국어・Español・Português (Brasil)・Français・Deutsch・Русский) に切り替え可能。初回は OS の表示言語を自動選択し、選んだ言語を保存。翻訳は `locales/*.json` で追加・修正できます。
- **v5.2.0**: AMD GPU 対応。ROCm 版 PyTorch (Linux / Windows) と DirectML (Windows の AMD / Intel GPU) で GPU 変換が可能に。GUI に「変換デバイス」選択を追加し、GPU の動作確認に失敗した場合は自動で CPU 変換へ切り替え。GUI からの変換が引数エラーで失敗していた v5.1.0 の不具合を修正。
- **v5.1.0**: 品質改善リリース。自動パレット使用時にシーン切替で色が崩れる問題 (GOP 先頭を必ずキーフレーム化)、横長動画・サムネイルが中央に配置されない問題、シーク後に再開できず先頭に戻る問題、別の動画を選んでも切り替わらない問題、EXE 版で変換できない問題を修正。再生速度を動画データの fps から決定、変換を 2 パスのストリーミング化してメモリ使用量を削減、盤面クリアの分割実行、再ビルド時もパック UUID を維持、CI でテストとベンチマークを実行するよう改善。
- **v5.0.0**: Phase 7 Research Edition。オブジェクト指向JSエンジンによるマルチスクリーン再生、SSIMベースの知覚的RDO、シーン適応型パレット＆GOPを導入。
- **v4.0.0**: Phase 6。OkLab知覚色空間への移行による色再現性の改善、シーン適応型の自動圧縮制御(RDO/ME)、NumPyベクトル化によるエンコード効率向上、予測型GOPプリフェッチとスマートティック予算による再生安定性の強化。
- **v3.2.0**: v4 GOP-Chunked 遅延デコードフォーマットを導入。GOP 単位の独立チャンク分割+LRUキャッシュにより、高解像度動画のワールド読み込み速度を改善。
- **v3.1.0**: Ultra-HD (512x512) 描画、バジェットベースRDO/MEによる負荷分散、v3バイナリ連結フォーマットによる高速ワールドロード、Temporal Dithering などを搭載。
- **v2.8.0**: Phase 4 MVCodec 導入。動的自動ブロックパレット生成 (K-Means)、Blue Noise ディザリングと知覚最適化フィルター、GUIへのベンチマーク表示機能を追加。
- **v2.7.0**: Zero-copy FFmpegパイプライン導入によるストリーミング対応、UTF-16バイナリエンコードによる容量削減、FFmpeg HWAccelのYUV破損バグを修正。
- **v2.6.4**: Script API での音声再生時、Bedrock 1.21以降の厳格な引数仕様(`location`)により音が鳴らない問題を修正。
- **v2.6.3**: `.mcaddon` 生成時に Script API の依存関係が消えてしまうバグを修正。
- **v2.6.2**: GUI起動時の変数初期化エラーを修正。
- **v2.6.1**: READMEの全面改修、GUIのディザリングGPU対応表記を最適化。
- **v2.6.0**: Ordered (Bayer) ディザリング時のGPUテンソル並列計算と、VRAMパンク(OOM)対策を実装。
- **v2.5.0**: 音声再生に完全対応。`.mcaddon` 形式へのアーキテクチャ刷新。
- **v2.1.0**: PyTorch GPU アクセラレーション統合。
- **v2.0.0**: 拡張パレット、ゲーム内リモコンGUI搭載。
