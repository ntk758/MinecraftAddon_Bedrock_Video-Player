# P3-8 `cloneBlocks` での描画: 設計 (将来の構想)

- 日付: 2026-12-05
- 種類: 将来の構想。見送り中。
- TODO: [TODO.md の P3 の表](../../../TODO.md)

## 着手の条件 (TODO)

- 実機で、`cloneBlocks` のコピーが 1 ブロック 0.2 µs 以下と分かったとき。

## 今分かっていること

- `Dimension.cloneBlocks(beginLocation, endLocation, destination, cloneMode, filter?)` と `CloneMode` (`Copy`・`ForceCopy`・`Move`) は、`@minecraft/server` 2.10.0 で安定版になった。2.10.0 は Minecraft 1.26.50 の更新で出た (Microsoft Learn の原稿 [Update1.26.50.md](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/Documents/Update1.26.50.md)、[Dimension.md](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/ScriptAPI/minecraft/server/Dimension.md)。Context7 で 2026-12-05 に確認)。`ForceCopy` はコピー元と先が重なってよい。
- 見積もり (phase7x.md の 13 章、`benchmark/clone_study.py`): 動きベクトルのブロックをコピーしても、1 ブロック 0.5 µs で描画時間は −1% 以下。
- 見送った理由 (phase7x.md の 318 行目あたり): 使うには依存を 2.10.0 に上げる必要があり、読み込める Minecraft の版が狭まる。当時のアドオンは 1.19.0 だった。
- 今のアドオンは `@minecraft/server` 2.6.0、`min_engine_version` 1.26.10 (`manifest.json`)。つまり今は「2.6.0 → 2.10.0」で、1.26.10〜1.26.4x の Minecraft が読めなくなる。当時より差は小さい。

## 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A | `/scriptevent <接頭辞>:bench` に、`cloneBlocks` の 1 回の時間を測る項目を足す。ただしそれには 2.10.0 が要るので、測るための別のパック (配らない) で測る | 着手の条件を確かめられる | 測るためのパックを作る手間 |
| B | 待つ。ほかの理由で依存を 2.10.0 以上に上げたときに、ついでに測る | 手間が無い | いつになるか分からない |

B を勧めます。効果の見込みが −1% 以下と小さく、測るためだけに別のパックを作る価値は低い (推測)。依存を上げる機会 (ほかの新しい API が要るとき) に A を行う。

## 決め手になる最初の一歩

- 依存を 2.10.0 以上に上げる変更が出たら、描画の速さを測るコマンド `/scriptevent <接頭辞>:bench` (`main.js:2130`) に `cloneBlocks` の計測を足し、PC とスマートフォンで 1 回ずつ測る。0.2 µs 以下なら、`benchmark/clone_study.py` の費用のモデルで、使う場面を決める。

## 未確認

- 実機の `cloneBlocks` の時間。
- コピーした範囲の再描画の費用 (置き直しと同じか)。
