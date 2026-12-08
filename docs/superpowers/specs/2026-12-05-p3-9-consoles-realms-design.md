# P3-9 ゲーム機 (Xbox・PlayStation・Switch)・Realms: 設計 (将来の構想)

- 日付: 2026-12-05
- 種類: 将来の構想。条件がそろうまで着手しない。
- TODO: [TODO.md の P3 の表](../../../TODO.md)

## 着手の条件 (TODO)

- 使う人の報告があったとき。こちらから費用をかけては確かめない。

## 今分かっていること

- 未確認。ゲーム機は、アドオンの読み込み方法が限られる。Realms は有料 (TODO.md の P3-9)。
- 端末の Tier の目安 (公式、[Building Sub-Packs の原稿](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/Documents/BuildingSubpacks.md)、Context7 で 2026-12-05 に確認): Switch は Tier 1、PS4・Xbox One は Tier 2、Xbox One X・Series S は Tier 3、Series X・PS5 は Tier 4、PS5 Pro は Tier 5。
- 画像モードの予算の表は Tier 1〜5 (150・225・300・600・800 MB、`image_mode/atlas.py:24`)。変換の画面で選べるのは Tier 2 と 5 だけ。CLI の `--target-tier`・`--subpack-tiers` では Tier 1 も選べる。

## 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 報告を待つ。届いたら COMPATIBILITY.md に写す。報告の手順は P1-3 の「端末の試験パック」を使い、Realm でワールドに入れて共有する方法を README に書く | 費用がかからない | いつになるか分からない |
| B | Realms を 1 か月だけ使って、手元のゲーム機で試す | 結果が確実 | 費用がかかる (TODO の決まりに反する) |

A を勧めます。

## 決め手になる最初の一歩

- P1-3 の試験パックに、Switch 向けの「Tier 1 の画像モード」(`--target-tier 1`) を足すかどうか。報告する人が Switch を持っているときだけ足す。

## 変わるコード (報告で問題が分かったとき)

- 画像モードの予算 (Tier 1 の値の見直し)。
- ゲーム機で読めない形式 (JPEG のシートなど) があれば、変換の画面の注意書き。

## 未確認

- ゲーム機と Realms でのすべての動き。
