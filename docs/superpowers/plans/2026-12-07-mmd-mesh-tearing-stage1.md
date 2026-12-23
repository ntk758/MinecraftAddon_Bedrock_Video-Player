# なめらかな MMD の人物の裂け目・暴れ・ケース (1 段目) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 物理で細い部品が裏返るのを直し、三角形を「混ぜたボーン」に載せてスカート・髪の裂け目を減らし、Windows 版で MMD の人物のケースを外せるようにする。

**Architecture:** 物理は mvcodec/mmd_physics.py の RigidPhysics の慣性 (と残りの原因) を直す。裂け目は image_mode/rig_mesh.py の Joint (親子・0.5) を、どの 2 本のボーンでも混ぜ方 t と支点を持つ Blend に広げる (段階 0 で今と同じ)。ケースは gui_mmd → video_player_gui → convert_image_mode の figures に `case` を通す。測りは benchmark/ のスクリプト。

**Tech Stack:** Python 3 / numpy / tkinter / pytest

**Spec:** docs/superpowers/specs/2026-12-07-mmd-mesh-tearing-design.md

## Global Constraints

- 新しい動きは選んだときだけ。ただし物理の直しと混ぜたボーンは不具合の直しとして既定で入れる。ケースの設定の既定はオン (今と同じ)
- 数字は測ったものか公式の値だけ。推測は推測と書く (ログ・文書・コメント)
- numpy だけ。PyTorch を必須にしない。AGPL・GPL・非商用のものを使わない
- テストを先に書く (pytest は tests/)。実在のモデルはテストに使わない (tests/mmd_fixture.py の人形)
- 10 言語 (locales/*.json) の文言をそろえる
- コミットはユーザーに言われてから。push・PR・タグはしない
- テストの実行: `D:/bvp_work/venv/Scripts/python.exe -m pytest -q -p no:cacheprovider <files>` (作業場所 D:\bvp_work\wt_mesh_tear)
- 実機の測り (Task 7) のモデルと踊り: `D:\3rd test mmd\マンハッタンカフェ私服v1.0+by+ShiniNet\…\マンハッタンカフェ私服_by_ShiniNet.pmx`、
  `D:\3rd test mmd\仮装狂騒曲_モーション配布_v1.1\…\モーション_仮装狂騒曲.vmd`、フレーム 900〜1500、物理 standard

## Review Focus

1. 混ぜたボーンの支点が、載せる三角形から遠い (ばらばらの場所の三角形が同じ (a, b, t) を持つ) とき、ずれが増えないか。支点は重心の平均なので、遠く離れた 2 つの群では悪くなりうる → Task 4 に「離れた群の三角形も、a のままより悪くならない」テストを足す
2. a と b の共通の祖先が無い (別々の根) モデルで、混ぜたボーンの親が決まるか → Task 4 に根が 2 つの組のテスト
3. `--figure-mesh-blend 0` が今のアドオンとバイト単位で同じか (古い動きに戻せること) → Task 4・5 のテスト
4. 古い設定ファイル (`case` が無い) の行が、ケースありで作られるか → Task 6 のテスト
5. 物理の慣性をそろえた後も、髪が垂れる・頭に入らない (今のテスト) が通り、揺れが消えないか → Task 2 の既存テストと Task 7 の測り

---

### Task 1: 測りのスクリプト

**Files:**
- Create: `benchmark/mmd_mesh_tearing.py`
- Test: `tests/test_mmd_mesh_tearing_bench.py`

**Interfaces:**
- Produces:
  - `tearing(model, skins: np.ndarray, mesh: rig_mesh.MeshRig, every: int = 25, share: float = 0.01) -> dict` →
    `{"bad": int, "total": int, "p99": float, "max": float, "by_material": {名前: (悪い割合, 三角形の数)}}`。
    ずれ = mmd.skin_vertices と rig_mesh.posed_vertices(extend_skins) の頂点の距離の、三角形ごとの最大を、`every` フレームおきの最大で取る。悪い = ずれ > share × 身長 (positions の y の幅)
  - `flips(model, skins, limit_deg: float = 90.0) -> dict` → `{"count": int, "worst": [(ボーン名, 最大の角度)] (5 本)}`。
    物理で動く剛体 (mode != 0) のボーンだけ、隣のフレームどうしの回転の角度
  - `main(argv)`: `--pmx --vmd --start 900 --end 1500 --physics standard [--blend N]` で上の 2 つと、ボーンの数・作る時間を表で出す。
    `--blend` を渡したときだけ `build_mesh_rig(..., blend=N)` に渡す (Task 4 より前は渡さずに走らせる)

- [ ] **Step 1: テストを書く** — 人形 (`write_doll(tmp_path, DANCE, knee_ring=True)`、DANCE は tests/test_rig_mesh.py と同じ) で:
  `test_tearing_counts_the_knee_ring_without_joints`: `build_mesh_rig(..., joints=False)` の tearing の `bad` が 1 以上、`total == len(mesh.faces)`。
  `test_flips_is_zero_without_physics_bodies`: 剛体の無い人形で `flips(...)["count"] == 0`
- [ ] **Step 2: 走らせて落ちるのを見る** — 期待: ModuleNotFoundError (benchmark.mmd_mesh_tearing)
- [ ] **Step 3: 作る** — benchmark/ を import できるように (他の benchmark と同じ置き方。テストは sys.path に ROOT を足す)
- [ ] **Step 4: 通るのを見る**
- [ ] **Step 5: 今の数字を取る** — Global Constraints の実機のモデルで `--blend` 無し (まだオプションが無いので今の作り) を走らせ、
  出力を ledger に貼る。期待 (2026-12-07 の試算): bad 4613 前後 / 26140、flips 470 前後

### Task 2: 物理の慣性をそろえる

**Files:**
- Modify: `mvcodec/mmd_physics.py:545-556` (`_inertia`)
- Modify: `tests/mmd_fixture.py` (`thin_hair` の引数)
- Test: `tests/test_mmd_face_physics.py`

**Interfaces:**
- Produces: `_inertia(body, mass) -> np.ndarray (3,)` が 3 軸とも同じ値 (形ごとの 3 軸の値の最大)
- Produces: `pmx_bytes(..., thin_hair=False)` / `write_doll(..., thin_hair=False)`: 真なら髪の 3 つの剛体をカプセル (形 2)、大きさ (0.02, 0.2, 0) にする (extras が真のときだけ意味がある)

- [ ] **Step 1: テストを書く**
  - `test_inertia_is_the_same_on_every_axis`: カプセル `{"shape": 2, "size": (0.02, 0.2, 0)}`・質量 0.2 で、3 つが等しく、値は今の式の横の軸 `0.2 * (3*0.02**2 + 0.2**2) / 12`
  - `test_thin_hair_does_not_flip`: `write_doll(tmp_path, keys, extras=True, thin_hair=True)`、keys は頭を 0〜10 フレームで y 軸に 90° 回し 20 フレームで戻す踊りを 2 回。`mmd_physics.simulate(..., "standard")` の 髪1〜髪3 のボーンの、隣のフレームどうしの回転がどれも 90° 以下
- [ ] **Step 2: 落ちるのを見る** — 期待: 1 つ目は値の不一致。2 つ目は 90° を超える (超えなければ Ruling: 人形では再現しないと記録し、1 つ目だけを RED とする)
- [ ] **Step 3: `_inertia` の最後で `np.full(3, values.max())` を返す** (球はもとから同じ)
- [ ] **Step 4: 通るのを見る。`tests/test_mmd_face_physics.py` 全体も** — 既存の値を見るテストが落ちたら、直しの理由をコメントに書いて期待値を改める (Ruling に記録)
- [ ] **Step 5: Task 1 のスクリプトで flips を測る** — 期待: 71 前後 (試算)

### Task 3: 物理の残りの裏返り (ベルト・横の髪)

**Files:**
- Modify: `mvcodec/mmd_physics.py` (RigidPhysics。場所は原因しだい)
- Modify: `tests/mmd_fixture.py` (必要なら剛体の種類を変える引数)
- Test: `tests/test_mmd_face_physics.py`

**Interfaces:**
- Consumes: Task 1 の `flips`、Task 2 の `thin_hair`

- [ ] **Step 1: superpowers:systematic-debugging で原因を探す** — Task 2 の後に残るボーン (Task 1 の `worst`) の剛体の種類・形・質量・ジョイントの範囲を出す。
  最初の疑い: 種類 2 (物理 + ボーンの位置) は小さな段ごとに位置をボーンへ戻すので、次の段のジョイントの直しが回転に化け、それが速さ (w) に残る
- [ ] **Step 2: 原因を人形で再現するテストを書き、落ちるのを見る** (例: `thin_hair` の髪1 を種類 2 にして、Task 2 と同じ 90° 以下の判定)
- [ ] **Step 3: 原因を直す** — 角速度の上限は、原因を直した後に残る分にだけ使う (試しでは上限だけでは効かなかった)
- [ ] **Step 4: 通るのを見る。tests/test_mmd_face_physics.py 全体も**
- [ ] **Step 5: 実機のモデルで flips を測る** — 終わりの条件: 90° を超える回数が 0、または残りの数と理由を Ruling に記録

### Task 4: 混ぜたボーン (rig_mesh)

**Files:**
- Modify: `image_mode/rig_mesh.py` (`Joint` → `Blend`、`build_mesh_rig`、`extend_skins`)
- Modify: `tests/mmd_fixture.py` (`hip_strip` の引数)
- Test: `tests/test_rig_mesh.py`

**Interfaces:**
- Produces:
  - `BLEND_LEVELS = (4, 2, 0)`、`DEFAULT_BLEND = 4`、`MAX_BLEND_BONES = 1024` (上限は推測。コメントにそう書く)
  - `@dataclass(frozen=True) class Blend: bone: int; a: int; b: int; t: float; pivot: tuple[float, float, float]; parent: int`
    (bone は PMX のボーンの数 + k、a・b は残したボーン、0 < t < 1、pivot は MMD の座標、parent は geometry の親)
  - `MeshRig.joints: tuple[Blend, ...]` (名前はそのまま)。`MeshRig.skipped` に `"blend_capped"` (上限で a のままにした三角形の数) を足す
  - `build_mesh_rig(..., joints: bool = True, blend: int = DEFAULT_BLEND, max_blend: int = MAX_BLEND_BONES)`
  - `extend_skins(skins, mesh)`: Blend ごとに R = slerp(R_a, R_b, t)、p = (1−t)·S_a(c) + t·S_b(c) (c = pivot)、H = T(p)·R·T(−c)
  - `pmx_bytes(..., hip_strip=False)` / `write_doll(..., hip_strip=False)`: 真なら左足と右足の間 (x = −0.5〜0.5、y = 9.5〜10.5、z = ±0.5) に細い帯を足し、
    左の 4 頂点は 左足 0.75・右足 0.25、右の 4 頂点はその逆 (BDEF2)。左足と右足は兄弟 (親は下半身)
- 決め方:
  - `blend == 0`: 今と同じ (親子の組だけ、t = 0.5、pivot = 子の初期位置、parent = 親)。出力は今とバイト単位で同じ
  - `blend > 0`: 三角形ごとに 3 頂点のウェイトを target で足し、強い順に a・b、`t = round(w_b / (w_a + w_b) × blend) / blend`。
    t = 0 なら a に載せる。(a, b, t) は a < b にそろえる (b < a なら入れ替えて t → 1 − t)。
    同じ (a, b, t) の三角形は 1 つの Blend。pivot = その三角形の重心の平均 (初期姿勢)。
    parent = a と b の共通の祖先で一番近いもの (a 自身・b 自身を含む。`parents` でたどる)。無ければ根 (kept の最初)
  - 上限: Blend が max_blend を超えたら、三角形の少ない順に a に戻す (数は skipped["blend_capped"])
  - 番号: 三角形の数の多い順ではなく、(parent の順, a, b, t) の順で決める (何度作っても同じ)
  - `rest_positions[blend.bone] = pivot`、`names` は `f"{a の名前}~{b の名前}@{t:g}"` (blend == 0 では今の `親~子`)

- [ ] **Step 1: テストを書く**
  - 既存の joint のテストを `blend=0` にして、`j.parent`/`j.child` を `j.a`/`j.b` に、`t == 0.5` を足す (`test_joint_bones_get_numbers_after_the_pmx_bones`・`test_joint_skin_is_half_way`・`test_joint_bones_shrink_the_error_at_the_knee`)
  - `test_blend_skin_matches_a_and_b_at_the_ends`: t を 0 と 1 にした Blend を手で作り、extend_skins が S_a・S_b と同じ
  - `test_blend_zero_matches_the_old_joint`: knee_doll で blend=0 と、t = 0.5・pivot = 子の位置の一般の式の結果が同じ (1e-9)
  - `test_sibling_strip_gets_a_blend_bone`: hip_strip の人形、左足と右足を逆向きに回す踊りで、blend=4 の帯の三角形が Blend (a = 左足, b = 右足) に載り、帯の頂点のずれ (95% 点) が blend=0 の半分未満
  - `test_far_groups_are_not_worse_than_one_bone` (Review Focus 1): 同じ (a, b, t) を持つ三角形の群を 2 つ離して置いた人形で、blend=4 のずれの最大が、a のままより大きくない
  - `test_blend_without_a_common_ancestor_hangs_from_the_root` (Review Focus 2)
  - `test_blend_cap_falls_back_to_a`: max_blend=1 で 2 つ目の組の三角形が a に載り、skipped["blend_capped"] がその数
- [ ] **Step 2: 落ちるのを見る**
- [ ] **Step 3: 作る**
- [ ] **Step 4: 通るのを見る。tests/test_rig_mesh.py・tests/test_mmd_face_physics.py 全体も**

### Task 5: `--figure-mesh-blend` とログ

**Files:**
- Modify: `convert_image_mode.py` (引数、mmd_glass_entry で mesh_figure に `blend` を渡す)
- Modify: `image_mode/rig_anim.py:625-669` (`mesh_figure(..., blend: int = rig_mesh.DEFAULT_BLEND)`、ログの行)
- Test: `tests/test_mmd_face_physics.py`

**Interfaces:**
- Consumes: Task 4 の `BLEND_LEVELS`・`DEFAULT_BLEND`・`skipped["blend_capped"]`
- Produces: `--figure-mesh-blend {4,2,0}` (既定 4。ヘルプ: 混ぜたボーンの段階。0 は親子の中間のボーンだけ (v6.45.0 と同じ))。`convert_image_mode.BLEND_LEVELS == rig_mesh.BLEND_LEVELS`。
  ログ: `部品: 三角形 N、geometry のボーン B 本 (混ぜたボーン J 本を含む。上限で戻した三角形 C 個)` (C が 0 なら括弧の後半を出さない)

- [ ] **Step 1: テストを書く** — `test_mesh_shape_calls_the_mesh_figure` に `calls["mesh"]["blend"] == 4` と、`--figure-mesh-blend 0` で 0 を足す。
  `test_mesh_choices_match_the_mesh_module` に BLEND_LEVELS を足す。`figure_mesh_blend` が GLASS_ONLY_OPTIONS に入らないことを `test_voxel_shape_is_still_the_default` に足す
- [ ] **Step 2: 落ちるのを見る**
- [ ] **Step 3: 作る**
- [ ] **Step 4: 通るのを見る。`test_the_addon_carries_the_mesh_figure` も** (Review Focus 3: 同じテストを `--figure-mesh-blend 0` で作ったアドオンが、この変更の前の作り方と同じ geometry・animation になることを、blend=0 の build_mesh_rig の結果が今と同じこと (Task 4) で担保する)

### Task 6: ケースを置かない設定

**Files:**
- Modify: `gui_mmd.py` (default_settings・glass_settings・チェック・settings()・奥の壁の絵のボタンを止める)
- Modify: `video_player_gui.py:2036-2041` (figures の dict に `"case": glass.get("case", True)`)
- Modify: `convert_image_mode.py:1210-1260` (`_build_with_figures`: `figure.get("case", True)` が偽なら case = None、見積もりの case_texture も飛ばす。docstring に `case` を足す)
- Modify: `locales/*.json` (10 言語)
- Test: `tests/test_gui_mmd_dialog.py`、`tests/test_image_rig_anim.py`

**Interfaces:**
- Produces: 設定のキー `case` (bool、既定 True)。翻訳キー `mmd.case` (ja: 「ケース (床と壁) を置く」、en: "Put the case (floor and walls) around the figure")、
  `mmd.case_image_needs_case` (ja: 「奥の壁の絵は、ケースを置くときだけ使えます」、en: "The back wall picture needs the case")
- 決め方: チェックを外すと奥の壁の絵のボタンを止め、`mmd.case_image_needs_case` を出す。外したまま閉じたら settings の case_image は None

- [ ] **Step 1: テストを書く**
  - `test_the_case_check_is_on_by_default_and_saved` (root): 既定で `settings()["case"] is True`、外すと False、`glass_settings` にも出る
  - `test_old_rows_without_case_read_as_on` (Review Focus 4): `glass_settings({})["case"] is True`
  - `test_case_off_turns_off_the_back_picture` (root): 外すと case_image のボタンが disabled、settings の case_image が None
  - `test_figures_without_the_case_pass_no_case` (test_image_rig_anim): `convert_image_mode.mmd_glass_entry` を、受け取った `case` を記録して
    最小の entry を返す偽物にし、`convert_image_mode.build_glass_files` も受け取った entries を記録する偽物 (`({}, {})` を返す) にする。
    `convert_image_mode.build(args, figures=[{..., "case": False}, {..., "case": True}, {... (case なし)}])` で、記録した case が
    `[None, CaseOptions, CaseOptions]`、`glass.case_texture` は 2 回だけ呼ばれる (見積もり)
- [ ] **Step 2: 落ちるのを見る**
- [ ] **Step 3: 作る** (10 言語。tests/test_i18n.py のキーの一致も通す)
- [ ] **Step 4: 通るのを見る。tests/test_gui_mmd_dialog.py・tests/test_gui_mmd_show.py・tests/test_i18n.py・tests/test_image_rig_anim.py**

### Task 7: 実機のモデルで測る・文書・全部のテスト

**Files:**
- Modify: `CHANGELOG.md` (先頭に `## 未リリース`、直したこと 2 つと新しい設定 1 つ)
- Modify: `docs/superpowers/specs/2026-12-07-mmd-mesh-tearing-design.md` (10 章「1 段目の結果」を足す)

- [ ] **Step 1: Task 1 のスクリプトで、blend 0・2・4 の 3 つを測る** (物理 standard)。出す数: 悪い三角形 (材質ごと)、flips、ボーンの数、アニメーションの大きさ、作る時間 (今の 1.5 倍以内か)
- [ ] **Step 2: 設計書の 10 章に表で書く** (測った日、条件、数。推測は推測と書く)
- [ ] **Step 3: CHANGELOG を書く** (humanizer で見直す。意味は変えない)
- [ ] **Step 4: 全部のテスト** — `pytest -q -p no:cacheprovider tests` が通る (JS は変えないので走らせない)
- [ ] **Step 5: ユーザーに実機の確認を頼む** — 同じモデル・踊りで作り直した .mcaddon の場所、見てほしい所 (スカート・髪・アホ毛・ベルト・ケースなし・重さ)。2 段目に進むかは、その結果で決める
