# プロジェクトの短い説明 (CurseForge の Summary 欄)

CurseForge のプロジェクトの設定にある **Summary** (一覧と MCPEDL の Introduction に出る 1 文) に、次の文をそのまま貼る。
今の文「Play any video with sound …」は、どの動画もゲームの中で再生できるように読めるので直す。

```
Watch videos in Minecraft with synced sound: real blocks (even 3D holograms) or smooth 30 fps textures. Demo clips and an MMD dance included; convert your own videos for free.
```

文字数: 175 字 (CurseForge の Summary は 200 字まで。文字数の上限は CurseForge の画面で確かめる)。

## 2026-12-03 の案: 名前を「Block & Image Video Player + MMD Dance」にしたとき

表示名 (CurseForge のプロジェクト名) は **Block & Image Video Player + MMD Dance**。パックの UUID・接頭辞 (`badapple` など)・
内部名は変えない (ゲームの中のパックの名前は、変換ツールの「パック名」の欄で決まる。下の「決めること」)。

Summary の案 (どちらか 1 つ。文字数は Python の `len` で数えた):

```
MMD dances (.pmx + .vmd) and videos in Minecraft Bedrock, as real blocks or smooth 30 fps textures with synced sound. No experimental toggles. Free, open-source browser converter.
```

179 字。

```
MMD dances and videos as a TV, projector or cinema screen in Minecraft Bedrock: real blocks or smooth 30 fps textures, synced sound. No experimental toggles. Free browser converter.
```

181 字。2 つ目は検索語 (TV・projector・cinema・MMD・dance) を全部入れた形。

### 検索語の候補

CurseForge のタグは決まった分類から選ぶ形で、自由な語は付けられないと思われる (**推測**。CurseForge の画面で確かめる)。
次の語は Summary・説明文の最初の段落・CurseForge の画面で付けられるなら分類やタグに入れる候補:

| 語 | 理由 |
|---|---|
| projector | 壁に映す使い方を探す人の語。v6.46.0 からプロジェクターのブロック (`<接頭辞>:projector`) がある |
| TV | ビデオスクリーンのブロックを探す人の語 |
| cinema | 大きな画面・映画館のワールドを作る人の語 |
| MMD | MMD (.pmx + .vmd) に対応したことを探す人の語 |
| dance | MMD のダンス・踊る人形を探す人の語 |

### 決めること

- 変換ツール (Windows 版・ブラウザ版) の「パック名」の既定は今も「Block & Image Video Player」のまま。パック名から UUID を
  作っている (`pack_builder.stable_pack_uuid`) ので、既定を変えると、既定のまま作り直した人のパックが別のパックになる。
  既定を変えるなら、v6.36.0 の改名と同じく `RENAMED_PACK_NAMES` に新しい名前を足して UUID を前と同じにし、画像モードの
  `convert_image_mode.pack_uuid` にも同じ仕組みを足す必要がある。今回は変えていない。
