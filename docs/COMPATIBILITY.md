# 対応環境 / Compatibility

✅ = 実際に動かして確かめた / 🧪 = 自動テストで確かめた / ⚠️ = 未確認 (動く想定だが確かめていない)

## アドオン (Minecraft 側)

アドオンは **安定版** の Script API (`@minecraft/server` 2.6.0、`@minecraft/server-ui` 2.0.0) だけを使い、
`min_engine_version` は **1.26.10** です (v6.31.0 までは 1.19.0 / 1.2.0、1.21.80 以降)。ベータ API (「試験的な機能」) は不要です。

**ブラウザ版だけ**は、「Minecraft の版」で「1.21.80〜1.26.0」を選ぶと、同じ main.js を Script API 1.x (`@minecraft/server` 1.19.0 / `@minecraft/server-ui` 1.2.0、1.21.80 以降) に書き換えたアドオンを作れます (`legacy_target.py`)。main.js の `// <legacy:名前>` の範囲 (読み込み・常時読み込み・スライダー・独自のコマンド) だけを置き換えるので、それ以外の直したことは両方に入ります。旧版向けでは独自のコマンドが無いので、チートを有効にして `/scriptevent` で操作します。常時読み込みは tickingarea コマンド (ワールド全体で 10 区画の上限) です。確かめたのは 1.x のモックでの再生まで (`tests/test_legacy_target.py`) で、実機の 1.21.80〜1.26.0 では未確認です。

2.x にしたのは次のためです (npm の型定義で確認):
- **独自のコマンド** (`/badapple:setup` など、2.4.0 から): `cheatsRequired: false` で登録するので、チートを有効にしなくても
  使える (**実機で確認**: 2026-11-01、利用者。チート無しのワールドで setup・再生・リモコンのスライダー・ワールドを開き直した後の再生・
  以前の版で setup したワールドでの setup し直しが動いた)。チートを有効にすると、そのワールドでは実績が解除されなくなる。
  `/scriptevent` も今までどおり使える (チートが要る)。動画 ID の入力の候補は出ない (docs/KNOWN_ISSUES.md)。
- **TickingAreaManager** (2.6.0 から): 常時読み込みの区画を、コマンドの上限 (ワールド全体で 10 区画) とは別の、このパック専用の枠で
  登録する。区画は一時的で、ワールドを開き直すと消えることがあるので、再生を始めるときにも無ければ登録し直す。
- **isChunkLoaded** (2.4.0 から): 再生の前に、スクリーンの範囲のチャンクが読み込まれたかを調べる。
- 2.10.0 の `cloneBlocks` は、効果が小さい見込み (docs/research/phase7x.md の 13 章) なので使っていない。

| 環境 | 状態 | メモ |
|---|---|---|
| Windows 11 版 (統合版) | ✅ | 作者の PC 1 台で確認。最新は v6.36.0〜v6.37.1 / Minecraft v26.63 (画像モード中心。下の「版ごとの記録」) |
| Windows 10 版 (統合版) | ⚠️ | 未確認 (Windows 11 と同じアプリなので動く想定) |
| Android / iOS | ⚠️ | 同じ安定版 API なので動く想定。端末の性能が低いと高画質設定は重い (軽量・標準プリセット推奨) |
| Xbox / PlayStation / Nintendo Switch | ⚠️ | アドオンの導入方法 (Realms・マーケットプレイス以外の読み込み) が限られる |
| Bedrock Dedicated Server (BDS) | ⚠️ | 未確認。`/scriptevent` と tickingarea を使う |
| Realms | ⚠️ | 未確認 |
| Java 版 | ❌ | 対応しない (統合版専用) |

## 変換ツール (PC 側)

| 環境 | 状態 | メモ |
|---|---|---|
| Windows 11 + EXE (`BlockVideoPlayer-*-windows-x64.zip`) | ✅ | Python 不要。FFmpeg 9.1 を同梱 (v6.44.0 までは別に必要)。作者の PC (AMD RX 9070 XT、DirectML) と CPU 変換で確認 |
| Windows 11 + Python 3.12 | ✅ | 作者の PC で GUI・CLI を確認 (CPU と AMD の DirectML)。NVIDIA (CUDA)・Intel・Windows 10 は未確認 ⚠️ |
| Windows + Python 3.13 | ✅ (CPU のみ) | DirectML は 3.12 まで |
| Linux (Ubuntu) + Python 3.12 | 🧪 | CI で CLI と全テストを毎回実行 (CPU)。GUI は Tkinter があれば動く想定 |
| macOS | ⚠️ | CLI は動く想定 (GPU は使わない) |

### ブラウザ版

| ブラウザ | 状態 | メモ |
|---|---|---|
| Chromium 系 (デスクトップ) | ✅ | 2026-11-30 に Chromium 156 (Windows 11) で、組み立てたサイトの変換 (平面・立体・画像モード・MMD・古い版向け)・中止・設定の保存を確かめた。外への通信は無かった (同じサイトだけ) |
| Firefox・Safari (デスクトップ) | ⚠️ | 未確認 |
| スマートフォンのブラウザ | ⚠️ | この確認では未確認 (デスクトップで幅を変えた確認は、スマートフォンの確認にしない) |

## 版ごとの記録

Minecraft の新しい版で動作を確かめたら、この表に追記してください (Minecraft の版は「設定 → 一般」の下に表示されます)。

| アドオンの版 | Minecraft の版 | 端末 | 結果 | 日付 |
|---|---|---|---|---|
| v6.0.0 | 未記録 | Windows 11 (作者の PC) | ✅ 再生・3D・bench | 2026-10-11 |
| v6.5.0 | 未記録 | Windows 11 (作者の PC) | ✅ 3D サンプルの再生・リモコン・動画の切り替え・停止とクリア。⚠️ リモコンの記号が ☒ で表示 (v6.5.1 で修正) | 2026-10-12 |
| v6.32.0 (試験用) | 未記録 | 未記録 (利用者) | ✅ チート無しの setup・再生・音・リモコンのスライダー・ワールドを開き直した後の再生。動画 ID は入力の候補に出ない | 2026-11-01 |
| v6.36.0 | v26.63 | Windows 11 (作者の PC) | ✅ ブロックモードと画像モードを 1 つのファイルで、両方のリモコンの音量、壁への置き直し、英語の表示 | 2026-11-13 |
| v6.37.0 | v26.63 | Windows 11 (作者の PC) | ✅ 画像モードの明るさ (昼・夜)・JPEG のシート・872 MB のパック、ブロックモードの `--flat-areas smooth` | 2026-11-15 |
| v6.37.1 | v26.63 | Windows 11 (作者の PC) | ✅ 画像モードが再生の最初から正面を向く。ブロックモード・EXE は未確認 | 2026-11-15 |

不具合を見つけたら [Issue](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/issues/new/choose) で
「Minecraft の版・端末・アドオンの版」を添えて知らせてください。
