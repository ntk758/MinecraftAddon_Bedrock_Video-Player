# P1-5 画像モード: ブラウザ版を専用の大きさで作る: 設計

- 日付: 2026-12-05
- 種類: これから作る (2026-11-15 に検討し、見送り中)。
- TODO: [TODO.md の P1-5](../../../TODO.md)

## 目的と理由

ブラウザ版の画像モードは、ブロックモード用に取り出したコマ (例 128×72) をそのまま使う (`web/worker.js:136` の `buildImageAddon`)。Windows 版は、予算 (`image_mode/budget.py:100` の `plan`) で決めた大きさ (例 512×288) で、元の動画から面積平均 (`flags=area`、`image_mode/atlas.py:58-69`) で取り出す。このため、ブラウザ版の画像モードは画質がずっと低い。

## ゴール・やらないこと・失敗とみなすこと

- ゴール: ブラウザ版の画像モードが、Windows 版と同じ予算の計算で決めた大きさ・fps・長さのコマを使う。同じ動画で、コマの大きさが同じになり、PSNR が近くなる。
- やらないこと: ブロックモードの取り出しは変えない。Windows 版の出力は変えない。dedup (P1-4) と JPEG (P2-4) をブラウザ版に出すのは、この後に別に決める。
- 失敗とみなすこと: スマートフォンのブラウザで、今まで作れた長さの動画がメモリ不足で作れなくなる。

## 制約

- ブラウザ版の画像モードの既定の動き (「画像モードも作る」のチェック) は変えない。変わるのは画質だけだが、出力が変わるので、切り替え (既定はオン・オフどちらにするかは下の「あなたが決めること」) を用意する。
- Pyodide の `runPython` は同期で、JS の非同期の取り出しを待てない。コマは先に用意しておく必要がある。

## 今の実装

| 部分 | 場所 |
|---|---|
| コマの取り出し (canvas、`s.width × s.height` の PPM を全部配列に持つ) | `web/app.js:379` の `extractFramesFrom` |
| 取り出しの呼び出し (ブロックモードと画像モードで同じコマ) | `web/app.js:767` |
| 画像モードのアドオンを作る (`cim.build_files` にコマの generator を渡す) | `web/worker.js:136-195` |
| `build_files` (コマは generator で受け取る) | `convert_image_mode.py:257` |
| 予算の計算 | `image_mode/budget.py:100` |

メモリの見込み (TODO.md の P1-5 より): 512×288・30 fps・15 秒の PPM を全部持つと約 200 MB。

## 案

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | 予算を Pyodide で先に計算する。その大きさ・fps・長さで、画像モード用にもう一度コマを取り出し、1 コマずつ PNG に圧縮して Pyodide のファイル (MEMFS) に書く。`build_files` には、そのファイルを 1 枚ずつ読む generator を渡す | `build_files` をそのまま使えるので、Windows 版と同じ組み方になる。持つのは圧縮したコマだけ | 取り出しが 2 回になり、時間が延びる。圧縮後の大きさは動画しだい (推測で、PPM よりずっと小さい) |
| B | Python で組み方 (シートの中のマスの位置) だけ先に決め、JS で canvas のシートに直接描く。シートの PNG を Python の `assemble_files` に渡す | メモリが一番少ない (シート 1 枚分) | 組み方を JS と Python の両方に持つことになり、ずれやすい。`build_files` を分ける大きな変更 |
| C | 案 A と同じだが、JS の側で JPEG の Blob として持つ | 圧縮が速い | JPEG のにじみが入り、Windows 版の PNG と一致しない |

A を勧めます。Windows 版と同じ関数で組むので、ずれを心配しなくて済みます。メモリが足りないと分かったときに B を考えます。

## 勧める案の設計

### 流れ

1. `web/app.js`: 画像モードがオンなら、ブロックモードのコマの取り出しの後に、`planImage` を worker に頼む。
2. `web/worker.js`: 新しいメッセージ `planImage` (`{durations, sourceSize, priority, tier, fps}`) を受け、`image_mode.budget.plan(..., snap=True, source_size=...)` の戻り値 (`width`・`height`・`fps`・`seconds`・`fits`・`changed`) を返す。
3. `web/app.js`: 新しい関数 `extractImageFrames(v, plan, onProgress) -> Promise<{count}>`。
   - `plan.width × plan.height` の k 倍 (k は 1 か 2。元の動画が 2 倍以上あれば 2) の canvas に描く。
   - `canvas.toBlob("image/png")` で圧縮し、worker に 1 枚ずつ送る (`imageFrame` メッセージ、`{id, index, png}`、ArrayBuffer を transfer)。
4. `web/worker.js`: `imageFrame` を受けたら、`/work/img/<id>/<index>.png` に書く。
5. `buildImageAddon`: `_frames(job)` を、ファイルを 1 枚ずつ開き、k = 2 なら `Image.reduce(2)` (箱の平均。面積平均と同じ考え方) をかけてから返す形に変える。`width`・`height` は `plan` の値を使う。
6. 作り終わったら `/work/img` を消す (`clearWorkDir` に足す)。

### 切り替え

- ブラウザ版の画像モードの設定に「画像モードを高画質で作る (時間がかかります)」を足す。設定の保存 (`SAVED_FIELDS`、`web/app.js:888`) に `imageFullSize` を足す。
- 文言の鍵: `web.image_full_size` / `web.image_full_size_hint` (`locales/*.json` の 10 言語)。
- オフのときは今までと同じ (ブロックモードのコマを使う)。

### 画質の物差し

- `benchmark/` に、同じ動画を Windows 版の経路と、ブラウザ版の経路 (Pyodide を node で動かす。`benchmark/pyodide_speed.mjs` と同じやり方) で作り、コマごとの PSNR を出す道具を足す: `benchmark/web_image_parity.mjs`。
- 合格の PSNR の差は、測ってから決める (今は数字が無い)。

## テスト

- `tests/test_web_parity.py`: ブラウザ版が渡す予算の引数 (priority・tier・snap) が、Windows 版の既定と同じ。
- `tests/js/` (node): `extractImageFrames` が `plan` の大きさの k 倍で描き、`imageFrame` を `count` 回送る (canvas はモック)。
- Pyodide のスモークテスト: 小さな動画で、高画質の画像モードのアドオンができ、シートの大きさが `plan` と一致する。
- 手で: PC の Chrome と、スマートフォンのブラウザ (P1-3 と同じ日) で、15 秒・30 秒の動画を作り、作れるかと、作る時間を記録する。

## 記録表

| 端末・ブラウザ | 動画の長さ | 設定 | 作れたか | 作る時間 (秒) | タブのメモリの山 (MB) | PSNR の差 (Windows 版との比較、dB) |
|---|---|---|---|---|---|---|
| PC Chrome | 15 秒 | 今まで | | | | |
| PC Chrome | 15 秒 | 高画質 | | | | |
| Android Chrome | 15 秒 | 高画質 | | | | |
| iPhone Safari | 15 秒 | 高画質 | | | | |

## 完了条件

- ブラウザ版と Windows 版で、同じ動画のコマの大きさが同じで、PSNR がほぼ同じ (差の基準は測ってから決める)。
- Pyodide のスモークテストが通る。
- スマートフォンのブラウザで、15 秒の動画が作れる。

## 依存・着手の条件

- P1-3 (スマートフォン) と同じ時期に行う (メモリを実機で見るため)。TODO の見送りの理由のとおり、手元で確かめられるときに着手する。

## リスク

- 取り出しが 2 回になり、作る時間が延びる (どれだけかは未計測)。
- iPhone の Safari は、タブのメモリの上限が低い (推測)。

## あなたが決めること

- 高画質の切り替えの既定 (オフで始め、確かめてからオンにする、を勧める)。
- 案 A で始めるか、最初から B にするか。

## 未確認

- PNG に圧縮したコマの大きさ、取り出しの時間、スマートフォンのブラウザのメモリ。
