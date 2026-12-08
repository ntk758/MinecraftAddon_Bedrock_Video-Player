# P2-3 画像モード: 端末ごとの予算 (Tier 別のサブパック): 残りの確かめ方と画面に出すか

- 日付: 2026-12-05
- 種類: TODO.md では「未着手・待ち」だが、CLI の `--subpack-tiers` として**実装済み** (コミット 4ea82b7、CHANGELOG.md:90)。PC の実機で、選べることと絵が変わることは確かめ済み。スマートフォン・コンソールが自分で選ぶかと、画面に出すかが残る。
- TODO: [TODO.md の P2-3](../../../TODO.md) (現在の状態を書き直す必要がある)

## 目的と理由

スマートフォンに合わせると PC の画質が下がり、PC に合わせるとスマートフォンで予算を超える。1 つのアドオンに Tier ごとのシートを入れ、端末が自分に合うものを選ぶようにした。残りは、端末が本当に自分で選ぶかの確認と、使う人が CLI を使わずに選べるようにするかの判断。

## 今の実装

| 部分 | 場所 |
|---|---|
| Tier → `memory_tier` の表 `SUBPACK_MEMORY_TIERS = {1: 0, 2: 12, 3: 18, 4: 24, 5: 32}` (一番下は 0) | `convert_image_mode.py:59-61` |
| Tier ごとに作る `_build_subpacks` (fps・長さが Tier で変わると止める。同じ大きさの Tier はまとめる) | `convert_image_mode.py:799` |
| 1 つのアドオンにまとめる `split_subpacks` (同じファイルは本体、違うものは `RP/subpacks/tier<n>/`) | `convert_image_mode.py:848` |
| スクリプトへの Tier ごとの大きさ (`sizes`。`stats` で幅として出す) | `convert_image_mode.py` の `split_subpacks` の終わり、`image_mode/image_main.js` の `tierSizes` |
| 使えない組み合わせ (MMD の人物・ガラスケース・.vox) | `convert_image_mode.py:742` |
| 説明 | `docs/IMAGE_MODE.md:141-156` |
| 画面 (Windows 版・ブラウザ版) | 出していない |

公式の決まり ([Microsoft Learn「Building Sub-Packs」の原稿](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/Documents/BuildingSubpacks.md)、Context7 で 2026-12-05 に確認):
- 端末は、自分の Tier を超えない一番上のサブパックを選ぶ。同じ Tier が 2 つあると最後のものを選ぶ。
- `memory_tier` は「1 つ 250 MB の RAM の下限」。`memory_performance_tier` (1〜5) はまだ実験的で、manifest V3 が要る。
- 表: Tier 1 = Switch、Tier 2 = PS4・Xbox One・スマートフォンの 60%、Tier 5 = PS5 Pro・PC の 70%。

## 確かめ方

1. 普通の動画 (30 秒) を `--subpack-tiers 2,5 --priority smooth` で変換する。
2. 次の端末で読み込み、パックの設定の「解像度」に何が選ばれているかと、`stats` の表示、映るかを記録する。

## 記録表

| 端末 | OS / Minecraft の版 | 最初に選ばれたサブパック | 手で変えられるか | 映るか | 最後まで流れるか | 気づいたこと |
|---|---|---|---|---|---|---|
| PC (Windows 11) | | | | | | (確認済み。版を書く) |
| Android | | | | | | |
| iOS | | | | | | |
| Xbox / PlayStation / Switch (Realm) | | | | | | |

## 合格の基準 (TODO の完了条件)

- PC で Tier 5、スマートフォンで Tier 2 のテクスチャが使われる (実機)。

## 画面に出すかの案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | Windows 版の画像モードの設定の「Tier」(今は 2 か 5 の 1 つ、`image.tier.2` / `image.tier.5`) に、3 つ目の選択肢「両方 (端末が選ぶ)」を足す。選ぶと `--subpack-tiers 2,5` を渡す | 既存の選択肢の並びに足すだけ。既定は今のまま | パックが大きくなる (両方のシートを入れる) ことを、ヒントで知らせる必要がある |
| B | CLI のまま | 手間が無い | ほとんどの人は使わない |
| C | 既定を「両方」にする | 何もしなくても端末に合う | 既定の出力とパックの大きさが変わる (決まり 3 に当たる)。スマートフォンの確認の後でないと選べない |

A を勧めます。スマートフォンで選ばれることを確かめてから出します。

A の設計:
- `video_player_gui.py` の画像モードの Tier の選択肢 (`image.tier_label` の Combobox) に `both` を足す。文言の鍵 `image.tier.both` (`locales/*.json` の 10 言語)。
- `both` を選んだとき、優先 (`image.priority`) が `none` なら、`smooth` を使う (`_build_subpacks` は priority が要るため)。MMD の人物・ガラスケース・.vox があるときは選べないようにし、理由を出す。
- テスト: 既定 (Tier 2) の引数が今までと同じこと。`both` で `--subpack-tiers 2,5` が付くこと。MMD と一緒のとき選べないこと。
- ブラウザ版: 今は出さない (P1-5 の後に考える)。

## 結果ごとの次の手

| 結果 | 次の手 |
|---|---|
| スマートフォンで Tier 2 が選ばれる | TODO を書き直し、案 A を実装する |
| スマートフォンで Tier 5 が選ばれてしまう | `memory_tier` の値を見直す (Learn の表の値を使っている)。`memory_performance_tier` (manifest V3、実験的) を足す案は、実験的機能が要らないという今の約束に触れるので採らない |
| どれも選ばれない・映らない | KNOWN_ISSUES に書き、画面には出さない |

## 依存

- P1-3 (スマートフォン)、P3-9 (コンソール)。

## あなたが決めること

- 画面に出すか (A / B / C)。
- TODO.md の P2-3 の「現在の状態」を、実装済みに書き直すか (この設計の取り込みと一緒に行うことを勧める)。

## 未確認

- スマートフォン・コンソールが自分で選ぶか。両方を入れたパックの音・メモリ。
