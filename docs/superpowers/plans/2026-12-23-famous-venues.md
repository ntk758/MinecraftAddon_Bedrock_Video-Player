# 会場の作り直し Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. (このセッションで実行。サブエージェントは使わない)

**Goal:** `stage` の映画館とライブ会場を、承認された 3D の設計の形に作り直す。

**Architecture:** `stage_builder.js` を、共通の計算 (座標・左右対称・曲線の区間・箱の分割) と 2 つの会場に分ける。会場は `venue_cinema.js`・`venue_live.js` に置き、`stage_builder.js` の `stagePlan` から呼ぶ。`main.js` は置く速さだけ変える。

**Tech Stack:** JavaScript (`@minecraft/server` 2.6.0)、node:test、pytest。

**Spec:** docs/superpowers/specs/2026-12-23-famous-venues-design.md

## Global Constraints

- `stagePlan(kind, { facing, position, box })` → `{ parts, bounds, viewer, lookAt }`、`stagePosition(kind, width, feet, facing)`、`splitBox`、`STAGE_KINDS`、`FILL_LIMIT` の名前と形を変えない
- ブロックは `tests/data/bedrock_blocks.txt` にある名前だけ。葉は `persistent_bit: true`
- 画面とその前 6 ブロックには `light_block_*` だけ。画面の明るさ 12 以上。`bounds.y0 === feet.y`
- 箱は 1 会場 6000 個まで
- 新しい .js は `pack_builder.SCREEN_BLOCK_SCRIPTS`・`scripts/build_web.py`・EXE の同梱に足す

## Review Focus

- 縦長 (33×60) と横長 (128×16) の動画: 天井・扉・階段がつながり、席まで歩ける
- 立体の動画 (奥行き 20): 舞台・アーチ・幕が立体に食い込まない
- 4 つの向き: 階段の向きが左右・前後で正しい
- 奇数の幅: 左右対称がずれない
- 大きい動画 (128×128): 箱の数と、建つまでの時間

### Task 1: 共通の計算
**Files:** Modify `stage_builder.js`; Create `venue_cinema.js`, `venue_live.js`; Test `tests/js/stage_builder_test.mjs`
**Interfaces:** Produces `frame.sym(block, [n0, n1], ys, outs, states?)` (n = 真ん中からの番号。左右対称)、`frame.side(name)` (`toward`・`away`・`low`・`high` の weirdo_direction)、`ellipseHalf(a, b, t)` (高さ t での半分の幅)、`cellsUnder(half, odd)` (半分の幅に入る番号の数)
- [ ] 左右対称・偶数と奇数の幅のテストを書いて失敗を見る → 実装 → 通す
### Task 2: 映画館
- [ ] テスト: 前庭から席まで歩ける (全部の大きさ・4 つの向き)、大屋根が家より高い、赤い大柱 2 本、席の背もたれの向き、天井の飾り、箱の数 → 失敗を見る → `venue_cinema.js` → 通す
### Task 3: ライブ会場
- [ ] テスト: アーチが画面を囲む (画面の角の外に白いブロック)、入口から席まで歩ける、客席は後ろほど高い、曲がった列、箱の数 → 失敗を見る → `venue_live.js` → 通す
### Task 4: 置く速さと同梱
- [ ] テスト: 128×72 の会場がモックで 900 tick 以内に建つ、新しい .js がアドオン・Web・EXE に入る → 失敗を見る → `main.js`・`pack_builder.py`・`build_web.py`・`build_standalone.py` → 通す
### Task 5: ゲーム内の確認と文書
- [ ] PC で 2 つの会場を外・中・席から見て直す → `docs/WORLD_EXPORT.md`・`docs/TESTING.md` 10 章・`CHANGELOG.md`・`DECISIONS.md`・README 2 つ・`ARCHITECTURE.md`
