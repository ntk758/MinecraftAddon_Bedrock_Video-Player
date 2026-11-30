# MMD の Rendered Mode の再現度 (材質モーフ・UV モーフを入れた後、2026-11-23)

対象: `mvcodec/mmd_render.py` (描き手) と、それが使う `mvcodec/mmd.py` (PMX・VMD の読み込み、姿勢、モーフ)、`mvcodec/mmd_physics.py`。
設計は [mmd_dual_path_design_2026-11.md](mmd_dual_path_design_2026-11.md)、計測は [mmd_dual_path_benchmark_2026-11.md](mmd_dual_path_benchmark_2026-11.md)。

**確かめた所の区別** (この文書の「確認」はすべて PC の上のオフラインです):

| 区別 | この文書での扱い |
|---|---|
| PC のオフラインの確認 | pytest (`tests/test_mmd_morphs.py` ほか)・Alicia の 1 コマの描き。下の表の「確認」はこれ |
| 構造の確認 | PMX のバイト列を読めるか (人形のバイト列と Alicia の実ファイル) |
| 模擬 (mock) の再生 | していない |
| Minecraft の中 | **未確認**。材質モーフ・UV モーフを含む絵を Minecraft で見ていない。1280x720 以上のパック・MMD の物理とカメラ・スマホ・コンソールも未確認 |

## 1. 今回入れたもの (材質モーフと UV モーフ)

### 1.1 読み込みの監査 (変更前)

`mmd._read_pmx_tail` の変更前の状態 (`git show dc5abcc:mvcodec/mmd.py`):

| PMX のモーフの種類 | 変更前 | 変更後 |
|---|---|---|
| 0 グループ | 読む (`members`)。`_expand_morphs` が入れ子ごと中のモーフへ重みを掛けて広げる (深さ 16 まで、輪は使わない) | 同じ。広げた先に材質・UV モーフも含まれる |
| 1 頂点 | 読む。`morph_vertex_offsets` が頂点へ足す | 同じ |
| 2 ボーン | 読む。`morph_bone_offsets` が Poser へ渡す | 同じ |
| 3 UV | **読み飛ばす** (頂点の番号と 16 バイトを捨てる) | 読む (`vertices`, `offsets` (n, 4))。`morph_uv_offsets` が求め、`Scene.apply_morphs` が UV に足す |
| 4〜7 追加 UV 1〜4 | 読み飛ばす | 読む (kind 3 と同じ形)。`morph_uv_offsets(model, w, kind)` で求められるが、描き手は追加 UV を使わないので描きには効かない |
| 8 材質 | **読み飛ばす** (材質の番号と 113 バイトを捨てる) | 読む (`materials` = [(材質の番号 (-1 は全部), 演算, 値 28 個)…])。`morph_material_effect` が求め、`Scene.apply_morphs` が材質の値へ反映 |
| 9 反転 | グループと同じに扱う (近似、下の 4 章) | 同じ |
| 10 インパルス | 読み飛ばす | 読み飛ばす (物理が使わない。後ろの表示枠・剛体・ジョイントは続けて読める: `test_impulse_morph_is_skipped_and_the_rest_still_reads`) |

範囲の外の番号 (材質・頂点) と、有限でない値の要素は、読むときに捨てる (頂点モーフと同じ。`test_drops_morph_elements_that_point_outside_the_model`)。

VMD の表情のキーが重みになるまで (`mmd.read_vmd_morphs` → `mmd.sample_morph` → `mmd_video._render_one` → `Scene.posed(skin, weights)`):
- 名前は 15 バイト (Shift_JIS)。キーはフレーム順。2 つのキーの間は直線補間 (VMD の表情に曲線は無い)。最初のキーより前は最初の値、最後より後は最後の値。重みは [0, 1] に収めない。
- `mmd_video` は VMD にある全部の表情を毎コマ `weights` にして `posed` へ渡す (材質・UV モーフ用の絞り込みは無いので、変えなくても届く)。
- 名前の照合は PMX の名前と **完全一致** (`mmd._expand_morphs` の `by_name`。同じ名前が複数あれば最初のモーフ)。PMX の名前が Shift_JIS で 15 バイトを超えると VMD に完全な名前を書けないので、一致しない (未対応)。Alicia は超える名前が 0 (この作業で `read_pmx` の結果から Shift_JIS のバイト数を数えた)。
- Block の人物 (`image_mode/rig_face.vertex_morph_weights`, 読むだけで変えていない) は、広げた先のうち **頂点モーフだけ** を使う。材質・UV モーフは Block の人物には効かない (Block は板の色を変える仕組みを持たない)。ボーンモーフは `rig_anim` が別に Poser へ渡す。

### 1.2 材質モーフの意味 (実装は `mmd.morph_material_effect`)

- 値 28 個の並び: diffuse (RGBA)・specular (RGB)・shininess・ambient (RGB)・edge 色 (RGBA)・edge 太さ・テクスチャ色 (RGBA)・スフィア色 (RGBA)・トゥーン色 (RGBA)。
- 乗算 (演算 0): `lerp(1, 値, 重み)` = `1 + (値 − 1) × 重み`。加算 (演算 1): `値 × 重み`。
- 同じ材質に効く複数のモーフ: 乗算どうしは掛け、加算どうしは足す。材質の値 = **元の値 × 乗算 + 加算**。順番に関係しない (`test_several_morphs_combine_multiplies_multiply_and_adds_add`)。
- 材質の番号 -1 は全部の材質。
- グループ: 重みは入れ子ごと掛かって中のモーフへ渡る (`test_group_morph_passes_weight_to_material_morphs`)。同じモーフに複数の道で届いた重みは足してから 1 回だけ使う (頂点モーフと同じ。個別に掛け合わせた結果とは少し違う: 近似)。
- 結果の範囲: 色 (diffuse の RGB・specular・ambient) は 0 以上、アルファ (diffuse・edge 色) は 0〜1、edge 色は 0〜1、shininess・edge 太さは 0 以上。

### 1.3 描きへの反映 (`mmd_render.Scene.apply_morphs`、`posed` の先頭で呼ぶ)

- `Scene` は元の値を `_plain` に取っておき、毎コマ、元へ戻してから重みで作り直す。重みが無い (`posed(skin)`) と元の見た目に戻る。材質モーフ・UV モーフの無いモデルは何もしない (配列はそのまま)。
- 材質の値 (`diffuse`・`specular`・`shininess`・`ambient`・`edge_colour`・`edge_size`) は同じ配列を書き換える。`_shade`・`_fragment_alpha`・`_build_mesh` は元から `scene.<名前>` を読んでいるので、そのまま効く: 色 (diffuse × 光 + ambient)、アルファ、鏡面、輪郭線 (色・アルファ・太さ)。
- 透けるかの印 `may_be_transparent` も作り直す (アルファを 0 にするモーフで材質が消える。テクスチャの色付けのアルファも見る)。
- テクスチャ・スフィア・トゥーンの色付けは `texture_mul/add`・`sphere_mul/add`・`toon_mul/add` に入れ、`_tint` で「サンプルした色 × 乗算 + 加算」(0〜1 に収める) にして使う。テクスチャのアルファ (`_fragment_alpha`) にも同じ色付けを掛ける。
- UV モーフ: `Scene.uvs` (`model.uvs` + 動き) を `_shade` と `_fragment_alpha` が読む (変更前は `model.uvs`)。UV モーフの無いモデルでは `scene.uvs is model.uvs`。
- 1 コマあたりの時間: Alicia (材質 22) で `apply_morphs` は 0.16 ms (200 回の平均)、`posed` 全体は 11.1 ms (20 回の平均)。計測した PC・方法はこの作業のその場の計測 (ベンチ用の記録ではない)。

## 2. Alicia のモーフ (`mmd.read_pmx` で数えた。Alicia_solid.pmx)

| 種類 | 数 | 名前 |
|---|---|---|
| 頂点 (1) | 59 | (表情) |
| 材質 (8) | 4 | 髪影消し (hairShadow のアルファを 0 倍)、照れ消し (tere)、照れ２消し (tere2)、舌光沢 (tongue のスフィア色を 0 倍) |
| グループ (0)・ボーン (2)・UV (3)・追加 UV (4〜7)・反転 (9)・インパルス (10) | 0 | — |

- UV モーフ・追加 UV モーフ・グループ・ボーンのモーフは無い。UV モーフの実物の確認は **できない** (合成した PMX のテストだけ)。
- 同梱の踊り「2分ループステップ1.vmd」が使う表情は あ・まばたき・にこり・上・にやり・口角上げ の 6 つ (`read_vmd_morphs`)。**4 つの材質モーフはどれも使わない**ので、この踊りを描いても絵は変わらない (変更前と同じ)。
- 材質モーフを重み 1 にした 1 コマ (姿勢は初期、`docs/images/mmd_morph_alicia_hair_shadow.png`。左から: 重みなし・髪影消し=1・差の 3 倍。400x400、縦横 2 倍で描いて縮める。Alicia のモデルは試験と計測だけに使う条件なので、小さな画像だけを置く):
  - 髪影消し=1: 差が 12 を超える画素 2,012 / 160,000 (最大の差 111)。前髪の下の影の部分が変わる。
  - 照れ消し=1・照れ２消し=1: 正面・初期姿勢では **差のある画素 0** (480x480、顔を大きく入れた別の構図の計測。ほかの 2 つの構図でも 0)。ほかの材質を全部透明にして tere・tere2 だけを描くと 658・1,898 画素は出るので、モーフの効きの不具合ではない (合成のテストでは効く)。理由は、tere・tere2 の頂点の z の平均が -0.27・-0.04 で、同じ (x, y) の顔の肌の一番手前 (z の平均 -0.89・-0.95) より奥にあり、正面からは肌に隠れる (深さ) ため。テクスチャのアルファも頂点の UV の所で平均 0.051・0.105 (最大 0.62・0.38) と薄い。「顔の赤み」として見える場面 (横顔など) は未確認。
  - 舌光沢: スフィアの色付けだけで、口を開けた絵が要る。未確認 (合成のテスト `test_sphere_tint_scales_the_sphere_map` だけ)。

## 3. 再現度の表 (この変更の後)

凡例: **対応** = MMD と同じ意味で実装 / **近似** = 見た目を近づけるが式は別 / **未対応** = 描かない・無視する。「確認」はテストの名前か、読んだコード。

### 3.1 モーフと材質 (詳しく)

| 項目 | 状態 | 内容・確認 |
|---|---|---|
| 材質モーフ: diffuse (色・アルファ) | 対応 | 乗算 lerp(1, 値, 重み)・加算 値×重み。`mmd.morph_material_effect`、`Scene.apply_morphs`。`test_material_morph_diffuse_multiply_darkens`・`..._diffuse_add_and_ambient`・`..._alpha_hides_a_material_only` (材質 1 つだけ消える。0.5 は半透明) |
| 材質モーフ: ambient | 対応 | `test_material_morph_diffuse_add_and_ambient` |
| 材質モーフ: specular・shininess | 対応 | 鏡面の式 (`_shade` の `power`) の入力が変わる。`test_material_morph_specular_and_shininess` |
| 材質モーフ: 輪郭線の色・アルファ・太さ | 対応 | `_build_mesh` が `scene.edge_*` を読む。`test_material_morph_edge_colour_and_size`・`..._edge_alpha_zero_removes_the_outline` |
| 材質モーフ: テクスチャ色 (RGBA) | 近似 | サンプルした色 × 乗算 + 加算 (0〜1 に収める)。テクスチャの無い材質には効かない (MMD は無テクスチャの材質でも色付けが効くかもしれないが、未確認)。`test_texture_tint_*` |
| 材質モーフ: スフィア色 | 近似 | スフィア (乗算・加算) のサンプルへ同様。サブテクスチャのスフィアは描かない。`test_sphere_tint_scales_the_sphere_map` |
| 材質モーフ: トゥーン色 | 近似 | トゥーンの色 (共有トゥーンは灰色の近似) へ同様。`test_toon_tint_multiplies_the_toon_colour` |
| 材質モーフ: 全部の材質 (-1)・複数の合成・グループ | 対応 | `test_minus_one_means_all_materials`・`test_several_morphs_combine_*`・`test_group_*` |
| 材質モーフ: 同じモーフに複数の道で届く重み | 近似 | 重みを足してから 1 回使う (個別に掛け合わせない) |
| UV モーフ (3) | 対応 | UV に動き (x, y) を足してからテクスチャを引く。色と、透けるかの判定の両方。`test_uv_morph_moves_the_texture_in_the_render`・`..._texture_alpha_too` |
| 追加 UV モーフ (4〜7) | 未対応 (読むだけ) | 描き手が追加 UV を持たない (`read_pmx` は頂点の追加 UV を読み飛ばす)。`test_additional_uv_morphs_are_separate_from_uv` |
| 頂点モーフ・ボーンモーフ・グループ | 対応 | `morph_vertex_offsets`・`morph_bone_offsets`・`_flat_morph` |
| 反転モーフ (9) | 近似 | グループと同じ扱い (`_flat_morph`)。MMD は重みで中の 1 つを選ぶ。Alicia には無い |
| インパルスモーフ (10) | 未対応 | 読み飛ばす (`_read_pmx_tail`) |
| 材質・UV モーフの Block の人物への反映 | 未対応 | `rig_face.vertex_morph_weights` は頂点モーフだけ |
| 15 バイトを超える PMX のモーフ名と VMD の照合 | 未対応 | `_expand_morphs` は完全一致 |

### 3.2 描きと形 (コードを読んだ範囲。変更していない)

| 項目 | 状態 | 内容・根拠 |
|---|---|---|
| 頂点のスキニング BDEF1・2・4 | 対応 | `Scene.posed` (線形ブレンド) |
| SDEF・QDEF | 近似 | SDEF は BDEF2、QDEF は BDEF4 として読む (`read_pmx` の頂点の重み)。SDEF の関節の体積の保ち方は無い |
| 材質の色・アルファ・テクスチャ・双線形 | 対応 | `_shade`・`_sample` (繰り返しだけ。端を引き伸ばす設定は無い) |
| 透明 | 近似 | はっきりした透明は捨て、半透明は画素ごとに奥から重ねる (`_composite`)。MMD は材質の順で描く |
| 両面の印 | 対応 | `FLAG_DOUBLE_SIDED` (`_build_mesh`) |
| 光 | 近似 | 平行光 1 つ (MMD の既定。`RenderSettings`)。VMD の照明のキーは読まない (`mmd.py` に照明を読む所が無い) |
| 鏡面 | 近似 | 半ベクトルのべき乗 (`_shade`)。MMD と数値は一致しない |
| トゥーン | 近似 | モデルのトゥーン画像は縦の 1 列で引く。共有トゥーン (toon01〜10) は 2 段の灰色 (`SHARED_TOON_SHADOW`) |
| スフィア (乗算・加算) | 対応 | `_shade`。サブテクスチャ (モード 3) は未対応 |
| 輪郭線 | 近似 | 法線へ広げた裏返しの殻。太さは画面の画素で一定 (`EDGE_PIXELS_AT_720`)。MMD の太さの距離による変わり方とは違う |
| セルフシャドウ・地面の影 | 未対応 (別の作業で対応中) | 描かない (docstring)。別の担当が `mmd_render.py` を同時に編集している |
| MME のエフェクト・追加 UV | 未対応 | 描かない |
| 頂点の色・点描画・線描画の印 (PMX 2.1) | 未対応 | 印は `flags` に入るが `_shade` は見ない |
| カメラ (VMD) | 対応 | `camera_from_vmd` (距離・回転・視野角・補間曲線)。遠近の印 (平行投影) は読んで捨てる (`read_vmd_camera`)。透視だけ |
| 背景・アンチエイリアス | 対応 | 色・画像・透明。縦横 N 倍で描いて縮める |
| ボーンの付与 (回転・移動)・変形階層・物理後 | 対応 | `Poser.pose` |
| IK | 近似 | CCD (`_solve_ik`)。角度の制限は「X 軸だけ曲がる」ボーン (膝) だけ守り、ほかの制限は無視 |
| 固定軸・ローカル軸・外部親の印 | 未対応 | `read_pmx` が値を読み飛ばす |
| 物理 (髪・スカート) | 近似 | 変換のとき XPBD (standard・full) か鎖 (light) で解く (`mmd_physics`)。Bullet とは同じにならない。Minecraft の中の見た目は未確認 |

## 4. 限界と未確認

- 材質モーフ・UV モーフは、合成した PMX のテスト (バイト列から作る) と Alicia の 4 つの材質モーフで確かめた。**実物の UV モーフ入りのモデルでの確認はしていない** (手元に無い)。Minecraft の中で見た確認も無い。
- Alicia の踊りは材質モーフを使わないので、この変更でその動画の絵は変わらない。変わるのは、材質・UV モーフを使う VMD (表情のモーションなど) を渡したときだけ。
- 材質モーフの `toon` と `sphere` と `texture` の色付けの式 (乗算 + 加算を 0〜1 に収める) は、MMD 本体の描きを見て確かめた物ではなく、PMX の仕様と他の読み込み実装の考え方に合わせた物。MMD 本体との画素の比較は未実施。
- 同じ画面の `Scene` に `posed` を呼ぶと材質・UV の状態が変わる (描く直前の `posed` が決める)。1 つの `Scene` を別々の重みで同時に使う (スレッド) 使い方は想定しない。`mmd_video` の子プロセスは 1 プロセス 1 `Scene` なので問題ない。
