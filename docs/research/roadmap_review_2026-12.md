# 追加のロードマップ案 (Phase 6〜10) の見直し (2026-12-25)

元の資料: 「全会話統合・完全版ロードマップ」(Gemini で作った PDF、2026-12-25 に受け取った)。Phase 1〜5 は前の案のまとめで、新しいのは
Phase 6〜10 (v10.0〜v14.0、2027 Q4〜2028) です。今のコード (v6.48.1、`e2d7af2`) と公式のドキュメントに照らして、できるものだけを
[TODO.md](../../TODO.md) に入れました。**この見直しではコードを変えておらず、実機でも何も測っていません。**

書き方: **公式** は Microsoft のドキュメントで確かめたこと、**計算** は手で出した値、**見込み** は推測です。

## 1. 結論

| 案 | 判定 | 入れた所 |
|---|---|---|
| 6. リアルタイム配信 | 一部だけできそう。**先に計測** | TODO P3-11 (ブロックモード・映像だけ・PC 限定) |
| 7. タイムコード連動コマンド | 実装済み (v6.48.0 の `cue`) | なし |
| 7. 視線追従 (LookAt) | できそう | TODO P3-12 |
| 7. 動く当たり判定 (人形に乗る) | 見送り | なし |
| 8. 音声からの口パク | できそう | TODO P2-7 |
| 8. 字幕 (.srt) の自動作成 | できそう | TODO P2-8 |
| 8. AI の自動振付 | 今は難しい。小さい代わりの案だけ | TODO P3-14 |
| 9. VR の立体視 | できない | なし |
| 9. 画面の色に合わせた照明 | 実装済み (v6.48.0 の `ambient`)。色付きの光は伸ばせる | TODO P3-13 |
| 10. テクスチャのストリーミング | できない | なし |
| 10. ゲーム内の検索ハブ (`hub`) | ゲーム内ではできない。ページの一覧ならできる | TODO P3-15 |

時期 (2027 Q1〜2028 Q2) と版の番号 (v7.0〜v14.0) は入れていません。TODO.md は、日付ではなく優先度と着手の条件で進めているためです。

## 2. Phase 6: リアルタイム配信

### できること・できないこと

- **ゲームの中のスクリプトからは、外につなげない。** `@minecraft/server-net` は BDS 専用で、ゲーム本体と Realms では動かない。まだ
  プレリリース版でもある (公式: [minecraft-server-net](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/ScriptAPI/minecraft/server-net/minecraft-server-net.md))。
  BDS ではベータの WebSocket のクライアントが使えるが、ベータ API の実験を有効にする必要がある。
- **PC のゲームからは `/connect` で外のアプリにつなげる。** 外のアプリはコマンドを送れる。チートが要るので、そのワールドでは実績が解除されなくなる。
- **画像モードではできない。** テクスチャはリソースパックの中のファイルで、ゲーム中に外から差し替えられない。PDF の「テクスチャ UV の動的更新」で
  選べるのは、もうパックに入っている絵だけ。
- **音はゲームの中で鳴らせない。** `playSound` が鳴らせるのは、パックに入っている音だけ。PDF の「微小音声パケット」は作れない。
  配信する人の PC で、元のアプリの音をそのまま聞くことになる。
- **YouTube Live などの画面の中継は案内しない。** URL の取り込みと同じく、規約と権利の問題がある。自分の画面・自分の配信・許可のある映像だけにする。

### 送り方

PDF は `setBlockType()` で 1 つずつ書き換える案ですが、コマンドの数がブロックの数だけ要ります。**`/scriptevent` でコマの差分をまとめて送り、
今のアドオンのデコーダーと描画に渡す**方が見込みがあります。1 通は 2048 文字まで (公式: [scriptevent](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/Commands/commands/scriptevent.md))。

計算: 221 色を 1 文字 6 ビットで送り、差分も圧縮も使わないとき。

| 大きさ | マスの数 | 文字数 | 1 コマの通数 | 10 fps の通数 |
|---|---|---|---|---|
| 64×36 | 2304 | 2991 | 2 | 1 秒に 20 |
| 128×72 | 9216 | 11963 | 6 | 1 秒に 60 |

分からないのは、1 秒に何通まで処理されるか、2048 文字の通が `/connect` を通るか、の 2 つです。ここが決め手なので、本体より先に測ります。
PDF の目標 (遅れ 200 ms 以下・TPS 20 を完全に維持) は、測るまで約束しません。

## 3. Phase 7: MMD の人形

- **タイムコード連動コマンド**: スクリーンごとに 32 個まで、秒を決めてコマンドを動かせる ([SCREEN_COMMANDS.md](../SCREEN_COMMANDS.md) の `cue`)。
- **視線追従**: 画像モードの人形はボーンで動き、見る人のカメラの向きは Molang の `q.rotation_to_camera` で分かる (ガラスケースの表示で使用中)。
  頭のボーンに角度を足せば、**見る人それぞれに、自分の方を向いて見える**。サーバーの処理は増えない。心配は首の継ぎ目と、髪の揺れ
  (踊りから先に計算してある) とのずれ (見込み)。ブロックの人形は全員が同じブロックを見るので、対象外。
- **動く当たり判定**: 見送り。`minecraft:is_collidable` は mob どうしの衝突だけで、動く mob では当てにならないと書いてある (公式:
  [is_collidable](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/Reference/Content/EntityReference/Examples/EntityComponents/minecraftComponent_is_collidable.md))。
  `minecraft:custom_hit_test` は攻撃の当たりを見るもので、乗る足場にはならない。乗りたいときは、本物のブロックで組むブロックの人形がある。

## 4. Phase 8: 音から作る

- **口パク**: 口の VMD を読む仕組み (`--face-motion`、Windows 版の「表情・口」) と、表情の VMD を書く仕組み (`scripts/make_mmd_showcase.py` の
  `face_vmd`。ショーケースの口は拍に合わせているだけ) がある。足りないのは、音声から「あ・い・う・え・お」の強さを出す所だけ。
- **字幕**: `.srt`・`.vtt` を読む仕組みがある ([SUBTITLES.md](../SUBTITLES.md)、ブロックモードだけ)。Whisper はコードも重みも MIT で
  ([openai/whisper](https://github.com/openai/whisper))、手元の PC だけで動く。whisper.cpp の形の大きさは tiny 75 MB・base 142 MB・small 約 466 MB。
  歌詞の聞き取りの正確さは分からない。
- **自動振付**: 学習済みモデルごとに条件が違い、非商用に限るものがある (例: Bailando)。EDGE・AMASS・HumanML3D の条件は、元のライセンスまでは
  確かめていない。出来た踊りを配布してよいかがはっきりするまで入れない。代わりに、手持ちの踊りの速さを曲の BPM に合わせる案を P3 に置く。

## 5. Phase 9: 立体視と照明

- **VR**: Minecraft 統合版は VR・MR への対応を終えた。1.21.40 の変更点で 2025 年 3 月より後の終了を知らせ、1.21.80 で外した
  ([PCWorld](https://www.pcworld.com/article/2773555/minecraft-officially-kills-support-for-vr.html)・[UploadVR](https://www.uploadvr.com/minecraft-no-longer-officially-supports-vr/))。
  このアドオンが要る 1.26.10 以降には、左右の目に別の絵を出す相手が無い。
- **照明**: 画面の平均の色と明るさに合わせた光は `ambient` にある。光のブロックの色は変えられないので、色は床の粒で出している。Vibrant Visuals では、
  リソースパックの `local_lighting/local_lighting.json` でブロックの種類ごとに光の色を決められる (公式:
  [Lighting Customization](https://learn.microsoft.com/en-us/minecraft/creator/documents/vibrantvisuals/lightingcustomization))。色ごとに
  見えない光のブロックを用意すれば、光そのものに色を付けられそう (見込み。Vibrant Visuals を使える端末だけ)。

## 6. Phase 10: ストリーミングとハブ

- **テクスチャのストリーミング**: できない。理由は 2 章と同じ (ゲーム本体にネットワークが無く、テクスチャはパックの中だけ)。メモリの制限への手は、
  Tier 別のサブパック (P2-3)・重なったコマをまとめる (P1-4)・JPEG のシート (P2-4) で続ける。
- **`/badapple:hub`**: ゲームの中から検索・取り込みはできない。ほかの人の動画を集めて配る形は、サーバーの費用と権利の確認の手間もかかり、「基本の機能は
  無料のまま」に合わない。ブラウザ版のページに、作者が許した作品へのリンクの一覧を置く形なら費用がかからない (P3-15)。

## 7. PDF の「現状」と「Phase 1〜5」で、今と違う所

| PDF の記述 | 実際 |
|---|---|
| 名前が「Block Image & Video Player」 | 「Block & Image Video Player」 |
| 最新は v6.47.0 | v6.48.1 (2026-12-24) |
| WebGPU で 3〜5 倍 (300%) 速い変換 | WebGPU は見送り。色合わせを 0 秒にしても 1.1 倍だった。別の方法で 1.4〜2.3 倍 ([web_speed.md](web_speed.md)) |
| Realms の NTP 時刻同期 | NTP は使えない。サーバーの実時間の時計でずれを直す (`sync`)。Realms では未確認 |
| Windows GUI だけが画像モードを変換 | ブラウザ版も画像モードのアドオンを作れる |
| 画像モードの専用ブロックは Video Screen だけ | モニターのブロックもある (v6.48.0) |
| Creator SDK も「全実装」 | 実装済みだが npm には出していない。画像モードのアドオンは `video.screen()` の操作を受けない |
| Switch・モバイルへの対応は全実装 | 仕組みは入れた。スマートフォンとゲーム機の実機では未確認 |
| CurseForge のダウンロード 9.4K+ | この見直しでは確かめていない |
