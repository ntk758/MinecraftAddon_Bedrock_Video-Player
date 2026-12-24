<!--
クラフターズコロニー向けの紹介記事の下書き (2026-12-03、2026-12-10 に v6.47.0 に合わせて直した)。まだ投稿していない。
- 数値と「確認済み」は README・docs/TESTING.md・docs/COMPATIBILITY.md にあるものだけ。実機でまだ確かめていないものは、そう書いた。
- ほかのアドオンの名前は出さない。「唯一」「最速」のような、根拠の無い最上級の言い方は使わない。
- 画像は今の配布ページと同じ GIF (docs/images/showcase/ ほか、ゲーム内の録画)。
- 投稿する前に: 版番号・ダウンロードのファイル名が、その時のリリースと合っているか確かめる。
-->

# Block & Image Video Player【MMD対応】

マイクラ統合版のワールドに、好きな動画や MMD のダンスを流せるアドオンです。本物のブロックで描く「ブロックモード」と、なめらかな映像を板に映す「画像モード」の 2 通りがあり、音も映像に合わせて鳴ります。

✅ **MMD (.pmx + .vmd) に対応**: MMD のモデルと踊りを、ブロックで踊る人形にできます
✅ **実験的機能は不要**: 「試験的な機能」をすべて切ったまま動きます。チートもオフのままで大丈夫です
✅ **ブラウザで変換できる**: Windows・Mac・Linux・Chromebook・スマホのブラウザで動き、インストールはいりません
✅ **オープンソース**: MIT ライセンスで、コードはすべて GitHub に公開しています
✅ **動作を確認した版**: Windows 11 の PC・Minecraft 統合版 1.26.65 (スマホ・ゲーム機はまだ確かめていません)

![本物のブロックで踊る MMD の人形](https://raw.githubusercontent.com/ntk758/MinecraftAddon_Bedrock_Video-Player/main/docs/images/showcase/mmd_block_figure.gif)
ゲーム内で録画 (Windows 11、Minecraft 1.26.65): 高さ 56 ブロックの、本物のブロックでできた MMD の人形

## MMD のダンスを 3 通りで

同じダンスを、次の 3 通りで見られます。お試し版 (showcase) に 3 つとも入っていて、どれも PC の実機で再生と録画をしています。

| 見せ方 | どう見えるか | お試し版のコマンド |
|---|---|---|
| ブロックの人形 (ブロックモード) | 高さ 56 ブロックの本物のブロックの人形が、曲に合わせて踊ります。まわりを歩いたり飛んだりできます | `/badapple:setup` → `/badapple:play mmd` |
| ガラスケースの人形 (画像モード) | 骨で動く、なめらかなテクスチャの人形。`mmdcamera` で人形のまわりを回るカメラになります (もう一度打つと元の視点) | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| 描いた動画 (画像モード) | PC で影と輪郭線をつけて描いたダンスを、画面で再生します (お試し版は 854×480、15 fps) | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

![ガラスケースの人形と、まわりを回るカメラ](https://raw.githubusercontent.com/ntk758/MinecraftAddon_Bedrock_Video-Player/main/docs/images/showcase/mmd_glass_case.gif)
ガラスケースの人形と、まわりを回るカメラ (/badapple_img:mmdcamera)

![影と輪郭線をつけて描いた MMD の動画](https://raw.githubusercontent.com/ntk758/MinecraftAddon_Bedrock_Video-Player/main/docs/images/showcase/mmd_rendered_video.gif)
影と輪郭線をつけて描いた MMD の動画 (/badapple_img:play mmd_video)

## まずはお試し版で (約 3 分)

1. お試し版の `.mcaddon` を開いて Minecraft に読み込みます (スマホでは「Minecraft で開く」)。
2. 新しいテスト用のワールドで、ビヘイビアーパックを **2 つとも** 有効にします (ブロックモードと画像モード。リソースパックは一緒に有効になります)。
3. 広くて平らな場所で、画面を置きたい方を向いて `/badapple:setup wall`、続けて `/badapple:play screen`。目の前にテレビのように画面が立ちます。**その範囲のブロックは置き換わる** ので、大事な建物の近くでは使わないでください。
4. コンパスを使うとリモコンが開きます (再生・一時停止・シーク・音量・動画の切り替え)。

コマンドを使いたくないときは、**ビデオスクリーン** のブロックを置いて使うと、操作画面から動画を選んで再生できます。16 個まで置けて、それぞれ別の動画を流せます。ビデオスクリーンはクリエイティブのインベントリの「アイテム」にあり、サバイバルでも作業台で作れます (鉄インゴット 4・板ガラス 4・レッドストーン 1。v6.45.0 から。PC の実機で作れることを確かめました)。壁に映したいときは、同じ「アイテム」の **プロジェクター** を壁に向けて置いて使います (v6.46.0 から)。

## 自分の MMD や動画で作る

1. ブラウザ版の変換ツールを開きます: https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/
2. 動画を選ぶか、MMD のモデル (`.pmx` とテクスチャのフォルダ) と踊り (`.vmd`) を選んで「.mcaddon を作る」を押します。ブラウザ版で作れる MMD は、ブロックの人形です。
3. できた `.mcaddon` を Minecraft で開きます。

動画やモデルはブラウザの中で変換され、どこにも送信されません。ガラスケースの人形・描いた動画・表情・カメラ・曲の指定は、Windows 版の変換ツールの「MMD のダンスを追加」で作れます。

**モデル・モーション・曲は、それぞれの作者の利用規約の範囲で使ってください。** 配布されているモデルやモーションには、改変・再配布・ゲームでの利用などに条件があることがあります。

## 動画のアドオンとしても

- 最大 221 種類の本物のブロックで動画を描きます。色はゲームのテクスチャから実測しています
- 画像モードは最大 30 fps・512×288 画素のなめらかな映像です
- 一時停止やシークをしても、音が映像についてきます
- ビデオスクリーンの音は、画面から 8 ブロックを過ぎると小さくなり、48 ブロックで聞こえなくなります
- 歩いて回れる 3D ホログラム、見ている人の目に合わせて描き直すだまし絵もあります
- メッセージとリモコンは 10 言語で、各プレイヤーのゲームの言語で表示されます

## 対応している環境

- Minecraft 統合版 1.26.10 以降 (ブラウザ版の変換ツールでは、1.21.80〜1.26.0 向けのアドオンも作れます。こちらは実機で未確認)
- 実機で確かめたのは Windows 11 の PC・Minecraft 1.26.65 です。スマホ・ゲーム機・マルチプレイでの音は、まだ確かめていません

## クレジット

- MMD のモデル: ニコニ立体ちゃん (利用規約 https://3d.nicovideo.jp/alicia/rule.html )。アドオンに入っているのは、モデルから作ったもの (ボクセル・テクスチャ・アニメ) だけで、モデルのファイルは入っていません
- ダンス: CMU Graphics Lab Motion Capture Database。The data used in this project was obtained from mocap.cs.cmu.edu.
- 曲・自作アニメ・だまし絵の女の子: 作者が一から作りました
- 作ったアドオンは、使う権利のある動画なら配布できます (中の LICENSE.txt は残してください)。プレイヤーや変換ツールの改変版を公開するときは、見分けがつくように「Block & Image Video Player」とは別の名前を付けてください。

## リンク

- ダウンロード (GitHub のリリース): https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest
- ブラウザ版の変換ツール: https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/
- ソースコード: https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player
