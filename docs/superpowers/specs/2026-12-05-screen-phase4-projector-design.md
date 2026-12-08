# スクリーンシステム Phase 4 プロジェクター: 設計

- 日付: 2026-12-05
- 種類: 新しい機能の設計。
- TODO: [TODO.md の「スクリーンシステムの次の段階」](../../../TODO.md)、[docs/SCREEN_SYSTEM.md の 6 章](../../SCREEN_SYSTEM.md)

## 目的と理由

スクリーンブロックは、画面をブロックの真上に壁のように立てる (`main.js:3582` `screenLayoutFor`)。映画館・部屋の壁・建物の外壁のように、決まった壁に映したいときは、ブロックを壁の下に置く必要があり、置ける所が限られる。プロジェクターは、離れた所に置いて、向いた先の壁に映す。

## ゴール・やらないこと・失敗とみなすこと

- ゴール: プロジェクターのブロック `<接頭辞>:projector` を置き、使うと、向いた先の壁の前に画面ができる。動画の選択・再生・設定・削除・保存は、スクリーンブロックと同じ。
- やらないこと: 斜め・床・天井への投影 (壁だけ)。光の筋の演出。画像モードのプロジェクター (画像モードのスクリーンブロックの後)。
- 失敗とみなすこと: 投影先の壁や周りのブロックを変える (今のスクリーンと同じく、空気の所にだけ置く)。

## 今の土台 (そのまま使えるもの)

| 部分 | 場所 |
|---|---|
| 設置方式の種類 | `MOUNT_TYPES = { BLOCK, PROJECTOR }` (`screen_system.js:23`)。保存・読み戻しは `mount` を確かめる (`:195`) |
| 置き方の関数 | `screenLayoutFor(session, videoData, scale)` → `{ anchor, box, width, height }` か `{ error }` (`main.js:3582`)。大きさの選択肢 `screenScaleOptions` (`:3605`)、準備 (`:3969`)、大きさの変更 (`:4000`) が呼ぶ |
| 置く前の確かめ・片付け・保存 | `box` があれば、空気の確かめ・重なりの確かめ・片付け・保存はそのまま動く (SCREEN_SYSTEM.md の 3・4 章) |
| 描画 | `BlockScreenRenderer` (`main.js:3794`) と `VideoPlayer`。設置方式を知らない |

## 投影先の決め方

| 案 | 中身 | 良い点 | 弱い点 |
|---|---|---|---|
| A (勧める) | プロジェクターは、置いたときに向いた方向 (置いた人と反対の向き) に水平に光を出す。使うと、ブロックの前の面の中心から `Dimension.getBlockFromRay` で最大 64 ブロック先まで調べ、最初に当たった固いブロックの面を壁とする。画面は、その面の 1 つ手前の空気のマスに、当たった所を左右と上下の中心にして立てる | 決まった動きで分かりやすい。モックで確かめやすい | 向きを変えるには置き直す |
| B | 「投影先を決める」を押した後、5 秒の間に見た所を `getBlockFromViewDirection` で調べる | 置き直さずに向きを変えられる | 押したときはプロジェクターを見ているので、時間を置く工夫が要る。わかりにくい |

A を勧めます。B は、置き直しが面倒という声が出たら足す。

`Dimension.getBlockFromRay(location, direction, options?)` は、当たったブロック・面 (`face`)・面の上の位置 (`faceLocation`) を返す (Microsoft Learn の [Dimension.md](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/ScriptAPI/minecraft/server/Dimension.md)・[BlockRaycastHit.md](https://github.com/microsoftdocs/minecraft-creator/blob/main/creator/ScriptAPI/minecraft/server/BlockRaycastHit.md)、Context7 で 2026-12-05 に確認)。今のアドオンの `@minecraft/server` 2.6.0 で使えるかは、実装のときに型定義で確かめる。

## 設計 (案 A)

### ブロックとデータ

- `pack_builder.py`: スクリーンブロックの定義 (`screen_block_files(namespace, pack_name)`、`pack_builder.py:216`) の隣に `projector_block_files(namespace, pack_name)` を足す。向きはスクリーンブロックと同じ `minecraft:placement_direction` の `minecraft:cardinal_direction` (`:228`、置いた人が見ていた方向)。光はその方向に出す。テクスチャ (レンズの絵) は `screen_block_textures` (`:198`) と同じ作り。名前 `tile.<接頭辞>:projector.name` (10 言語)。
- `ScreenSession` (`screen_system.js`): `mountType = PROJECTOR` のとき、`projection: { hit: {x,y,z}, face: "north" | … }` を持つ (投影先を決めたときに書く)。保存の JSON に `proj` を足し、読み戻しで形を確かめる (壊れていれば、ほかの壊れた記録と同じく捨てる)。

### 置き方

- `main.js`: `screenLayoutFor` を、`session.mountType` で分ける。
  - `blockLayoutFor(session, videoData, scale)` = 今の中身 (名前だけ変える)。
  - `projectorLayoutFor(session, videoData, scale)`: `session.projection` から、壁の面の手前のマスを基準に、画面の左右と上下の中心を当たった所にそろえ、画面の向きを面の向きにする。立体の動画は手前の面を壁から 1 つ手前にそろえて、奥 (壁の側) ではなく手前に置く。返り値の形は今と同じ。
  - 当たった所が無い (64 ブロックの中に壁が無い) ときは `{ error: "projector_no_wall" }`。
- 投影先を決めるのは、プロジェクターで動画を選ぶとき (毎回、今の壁を調べ直す)。壁が無くなっていれば知らせる。

### 下見

- 画面を置く前に、`box` の 4 つの角と辺に、5 秒間パーティクルを出す (`Dimension.spawnParticle`、使える版は実装のときに確かめる)。その間に操作画面で「ここに映す / やめる」を選ぶ。ワールドのブロックは変えない。
- 「やめる」と何も置かない。

### 操作画面

- `screen_ui.js` は、スクリーンブロックと同じ画面を使い、プロジェクターのときだけ一番上に「投影先: (x, y, z) の壁、幅 × 高さ」と「投影先を調べ直す」を出す。

## テスト

- `tests/js/screen_system_test.mjs`: `projection` の保存と読み戻し、壊れた `proj` を捨てる、`mount` が projector の記録。
- `tests/test_screen_block.py` (モックの Minecraft。`getBlockFromRay` をモックに足す):
  - 4 方向に置いたプロジェクターから 10 ブロック先の壁に、画面が壁の手前に、壁の向きで立つ。
  - 64 ブロックの中に壁が無い → 置かずに知らせる。
  - 画面の範囲に石がある → 今のスクリーンと同じく置かない。
  - 壁を壊してから動画を選び直す → 新しい壁 (さらに先) か、無ければ知らせる。
  - 下見で「やめる」→ ワールドが変わらない。
  - プロジェクターを壊す → 画面を片付けて登録を消す (スクリーンブロックと同じ)。
- `tests/test_screen_system.py`: ブロックの定義・テクスチャ・翻訳の行。

## 完了条件

- 上のテストが通る。
- PC の実機で、4 方向と、大きさ 2 倍、ワールドの開き直しを確かめる (TESTING.md の 7 章に足す)。

## あなたが決めること

1. 投影先の決め方 (案 A: 置いた向きに水平)。
2. 最大の距離 (64 ブロック)。
3. 下見のパーティクル (要るか)。

## 未確認

- `getBlockFromRay` と `spawnParticle` が 2.6.0 で使えるか。
- 遠い壁 (常時読み込みの外) に映すときの読み込み。今のスクリーンの 2 倍の画面と同じく、常時読み込みで待つ作りで足りる見込み (推測)。
