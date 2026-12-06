# MMD のモデル・モーション・楽曲の利用規約の監査 (2026-12-03)

対象: リポジトリに入っているもの (画像・GIF・ドキュメント・テスト・スクリプト) と、v6.44.0 で配った MMD のショーケース
(`BlockVideoPlayer-showcase-source.mcaddon` と、それを作り直した版)。

## 結論

| 判定 | 素材 |
|---|---|
| 使ってよい (条件付き) | ニコニ立体ちゃん (Alicia Solid) のモデル、CMU のモーションキャプチャのデータ (94_05)、自作の曲、自作の踊る人物 |
| **要差し替え** | Alicia に同梱のモーション「2分ループステップ1.vmd」 (規約のページにモーションの記載が無く、条件が不明)。使っているのは研究用の画像だけ |
| **要差し替え** (入手元を確かめれば外せる) | `94_05.bvh` というファイルの入手元 (BVH に変換した版の配布元)。`scripts/make_mmd_showcase.py` に「BVH にした Bruce Hahne も制限を足していない」(2026-11-22 に確認) とあるが、どの配布ページで確かめたかの記録が無く、今回は配布元の条件を確認できなかった |

削除・差し替えはまだしていません。ユーザーが確認してから行います。

## 調べ方

- リポジトリ: `git ls-files` で `.pmx/.pmd/.vmd/.vpd/.bvh/.wav/.mp3/.ogg` を探した → 1 つも入っていない。
  `git grep` で Alicia・CMU・94_05・2分ループ・pmx・vmd を探し、画像を載せているドキュメントと、その画像を作ったコマンドを読んだ。
- テストの MMD: `tests/mmd_fixture.py` は PMX と VMD を一から書き出す (実在のモデルは使わない)。
- ショーケースのパック: 作者の PC にある v6.44.0 の `BlockVideoPlayer-showcase-source.mcaddon` と、それを作り直した `repacked.mcaddon` を開いて調べた。
  どちらも 106 ファイルで、`.pmx/.vmd/.bvh/.mp4/.tga/.psd` は 0 個。`BP/credits.txt` と `BP_image/credits.txt` がある。
  `tests/test_mmd_showcase.py:79` も、パックに元のファイルが入らないことを確かめている。
- 素材の元: 作者の PC の素材フォルダ (リポジトリの外。Alicia 一式と `cmu/05_18.bvh`・`93_02.bvh`・`94_05.bvh`)。
- 規約は 2026-12-03 に読んだ:
  - ニコニ立体ちゃんライセンス利用規約 https://3d.nicovideo.jp/alicia/rule.html (「2014年10月31日 制定」。改定日の表示なし)
  - 同梱の `readme.txt` (version 4、「©dwango, inc.」。規約の抜粋で、規約と違うときは規約が優先と書いてある)
  - CMU Graphics Lab Motion Capture Database のトップ http://mocap.cs.cmu.edu/ と FAQ http://mocap.cs.cmu.edu/faqs.php
    (サイトの証明書の検証に失敗するため、読むだけの目的で検証を外して取得した)

## 表

「不明」= 規約のどこにも書かれておらず、確認できなかったもの。推測では埋めていない。

| 素材 | 使っている所 | 出典 URL | 改変 | MMD 以外での利用 | 再配布 | 商用 | クレジット | 判定 |
|---|---|---|---|---|---|---|---|---|
| ニコニ立体ちゃん (Alicia Solid) のモデル (`Alicia_solid.pmx`) | ショーケースのパック (ボクセル・テクスチャ・アニメにしたもの)。`docs/images/showcase/mmd_block_figure.gif`・`mmd_glass_case.gif`・`mmd_rendered_video.gif` (README 10 言語、配布ページ)。研究の画像 `docs/images/mmd_figure_presets.png`・`mmd_hair_bleed_*.png`・`mmd_morph_alicia_hair_shadow.png`・`mmd_shadow_*.png`・`compare_t*_*.png` | https://3d.nicovideo.jp/alicia/rule.html | 可。二次創作物 (改変物を含む) を作ることを許諾 (第3条1項(1)、定義は第1条) | 規約に MMD に限る文言は無く、MMD 以外を名指しする文言も無い。許諾は「二次創作物を作成すること」と、それを「複製、上演、上映、公衆送信、展示その他販売・頒布すること」(第3条1項) | 自分で作った二次創作物は頒布できる (第3条1項(2))。元のデータそのものを配ってよいとは書かれていない → 元の PMX は配らない (今もリポジトリにもパックにも入っていない)。許諾を他人に再許諾はできない (第3条3項) | 個人 (法人を除く団体を含む) は営利・非営利を問わず可 (第3条1項・第1条1項(6))。法人は「利用者」の定義に入らない | 不要 (同梱 readme「二次創作物について株式会社ドワンゴ…のクレジットを表記する必要はありません」)。niconico に投稿するときはコンテンツツリーの親作品に登録するよう努める (第3条4項) | 使ってよい。禁止事項 (第3条2項: 第三者の権利の侵害、ドワンゴとキャラクターの名誉・品位を傷つける、公序良俗に反する・暴力的な表現・特定の信条や宗教・政治的発言、公式商品と誤解させる、その他ドワンゴが不適切と判断する行為) に当たらないこと |
| Alicia に同梱のモーション「2分ループステップ1.vmd」 (ニコファーレで収録したモーションキャプチャ) | 研究の画像 `docs/images/compare_t0_body.png`・`compare_t0_crops.png`・`compare_t1_*`・`compare_t2_*` (`docs/research/mmd_quality_compare_2026-11/report.json` に VMD の名前が残っている)。`docs/images/mmd_shadow_720p.png`・`mmd_shadow_1080p.png`・`mmd_shadow_face_1080p.png` (「コマ番号 20」とあり踊りを使っているが、どの VMD かの記録は無い。同じ日の他の計測はこの VMD なので、これだと思われる。**推測**)。計測の数値 (`docs/research/mmd_dual_path_benchmark_2026-11.md` ほか。画像は配っていない) | https://3d.nicovideo.jp/alicia/rule.html (規約のページにはモーションの記載が無い) | 不明 | 不明 | 不明 | 不明 | 不明 | **要差し替え**。規約のページは「当社キャラクター」を定義するだけで、モーションのファイルに触れていない。同梱 readme は内容物に 16 種のモーションを挙げ、「キャラクターやモーションを利用した作品を投稿する場合」と書くが、条件そのものは書いていない |
| CMU Graphics Lab Motion Capture Database の subject 94 trial 05 | ショーケースのパック (VMD に移し替えてアニメにしたもの)。上の 3 つの GIF | http://mocap.cs.cmu.edu/ ・ http://mocap.cs.cmu.edu/faqs.php | 可 (FAQ: 「may be copied, modified, or redistributed without permission」) | 可 (トップ: 「free for all uses」) | 可 (FAQ の同じ文)。ただしデータそのものを売るのは不可 (トップ: 変換した形でも直接は売れない) | 製品に入れて売るのは可、データの再販は不可 (トップ) | 必須ではない。研究の結果を発表するときは謝辞に「The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217.」を入れてほしい、とある (お願い)。今の `credits.txt` には 1 文目だけが入っている | 使ってよい |
| `94_05.bvh` というファイル (CMU のデータを BVH に変換した版) | ショーケースを作るときの入力 (`docs/RELEASING.md`・`docs/TESTING.md:433`) | 不明。CMU 自体は ASF/AMC で配り、FAQ は「外部のサイトが他の形式に変換した」と Resources のページを案内している。CMU の Resources (http://mocap.cs.cmu.edu/resources.php) は、Bruce Hahn による BVH の変換版 (MotionBuilder 向けと 3dsMax 向け) が cgspeed (http://sites.google.com/a/cgspeed.com/cgspeed/motion-capture) にあると案内し、CMU 自身はそれらをダウンロードも検査もしていないと書いている。`scripts/make_mmd_showcase.py:11-13` に「BVH にした Bruce Hahne も制限を足していない」(2026-11-22 に確認) という記録があるが、どの版・どのページで確かめたかは書かれていない。手元のファイルの骨の名前 (`LHipJoint` など) から Bruce Hahn の版だと思われる (**推測**)。2026-12-03 に cgspeed のページを読んだが、利用条件の文は見つけられなかった (各版の READMEFIRST は読んでいない) | 不明 (変換版の配布元の条件) | 不明 | 不明 | 不明 | 不明 | **要差し替え** (入手元が分かり、その配布元の条件を確認できれば外せる。CMU の元データの条件は上の行のとおり) |
| ショーケースの曲 | ショーケースのパック (`scripts/make_demo_video.py` の `music()`) | なし (自作) | — | — | — | — | 不要 | 使ってよい。numpy で波形を一から合成している (ペンタトニックの矩形波・三角波のベース・ノイズのハイハット、120 BPM) |
| 参考: 踊る人物のボクセル (MMD ではない) | `docs/images/showcase/block_dancer.gif` (`scripts/make_demo_dancer.py`) | なし (自作) | — | — | — | — | 不要 | 使ってよい。MMD のモデルもモーションも使っていない |

## 気づいた食い違い (直していない)

1. `docs/research/mmd_render_fidelity_2026-11.md:68` に「Alicia のモデルは試験と計測だけに使う条件なので」、
   `docs/research/mmd_dual_path_benchmark_2026-11.md:8` に「モデルと踊りの規約により、ここでは計測と確認にだけ使い」とある。
   モデルについては、規約にそういう条件は無い (二次創作物の作成・頒布を許諾している)。踊りについては規約に記載が無く不明。
   書き直すかはユーザーの判断。
2. 規約の正式な表記は「ニコニ立体ちゃん」(同梱 readme「クレジット等での表記はニコニ立体ちゃんが正式名称」)。
   今の README と配布ページは「Alicia Solid (ニコニ立体ちゃん)」の順。クレジットは必須ではないので違反ではない。
3. CMU の謝辞の 2 文目 (NSF の資金の文) が `credits.txt` に無い。CMU の文は「発表するときにお願い」なので違反ではない。

## ユーザーが決めること

1. 「2分ループステップ1.vmd」を使った研究の画像 (`compare_t*_*.png` 6 枚、`mmd_shadow_*.png` 3 枚) を、
   初期姿勢か CMU のモーションで撮り直すか、消すか、ドワンゴに問い合わせるか。
2. `94_05.bvh` の入手元 (cgspeed のどの版か) を記録し、その版の READMEFIRST の条件を表に足すか。分からなければ、CMU の元の ASF/AMC から
   変換し直して作り直すか。
3. 上の食い違い 1〜3 を直すか。
