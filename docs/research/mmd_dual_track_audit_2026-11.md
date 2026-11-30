# MMD 2 トラックの構造監査 (main dc5abcc = v6.42.0、2026-11-23)

読むだけの監査です (コードは変えていません)。行番号は dc5abcc のものです。「Block Mode」は画像モードの骨で動かす人物 (ボクセルの板 + ボーンのアニメーション)、
「Rendered Mode」は PC で MP4 に描いて画像モードの普通の動画として入れる経路です。ブロックモードの立体 (`mmd_to_vox` → `convert.py`) はどちらでもありません。

確かさは 4 つに分けて書きます。**PC のオフライン** (コマンドを走らせた値)、**構造の検証** (テストが JSON・ファイルの形を調べる)、**モックの再生** (`tests/js/minecraft_mock`)、**実機** (Minecraft の中)。
実機で確かめたと言えるのは、依頼文にある「720p ソースの 10 秒の描いたパックを、サブパック (Tier 2 568x320・Tier 5 1088x612) で 30 fps・最後まで・音つきで再生、スライダーで Tier が切り替わる、`stats` が大きさの範囲を出す」だけです。
それ以外 (1280x720・1080p のパック、MMD 人物の物理・カメラ、スマートフォン、コンソール) は**未確認**です。

## 0. この監査で走らせたこと (すべて読み取りだけ。PC のオフライン)

| 何を | 結果 |
|---|---|
| `python -m pytest --collect-only -q -p no:cacheprovider` | 1519 件を収集 (依頼文の 1507 件との差の理由は未確認。全件の実行はしていない) |
| `python scripts/bench_mmd_figure.py --pmx Alicia_solid.pmx --motion 2分ループステップ1.vmd --seconds 10 --voxels 128 --texels 1,2` | 板・シート・テクスチャ・geometry・アニメーションの値は benchmark 文書の 128×1・128×2 の行とぴったり同じ (4094×81 / 4094×244、1.27 / 3.81 MiB、板 1,698、ボーン 54、geometry 169.0 / 172.0 KiB、アニメーション 226.8 KiB)。時間は 9.26 / 11.2 s (文書 9.21 / 10.36 s)、ピーク RAM は 187.3 / 282.4 MiB (文書 187.3 / 278.0 MiB) |
| `budget.video_bytes` / `budget.plan` を Python で呼ぶ | 設計文書の 4 章の「1 コマの MiB と Tier ごとのコマ数」の表、40 秒 30 fps の smooth の大きさ (214x120 / 252x142 / 296x168 / 410x232 / 482x272)、720p 7 秒 738.8 MiB・1080p 3 秒 711.9 MiB、720p 10 秒の Tier 2 / 5 (568x320 213.0 MiB / 1088x612 762.8 MiB) がすべて再現した |
| `mmd.read_pmx` / `read_vmd*` で Alicia_solid.pmx と踊りを読む | 頂点 22,311・面 31,866・材質 22・**ボーン 150**・モーフ 63 (頂点 59・材質 4)・剛体 79 (物理 53・ボーン追従 26)・ジョイント 53・IK 7・付与 22。踊りはボーンのトラック 26・最後のキー 3616 (120.5 秒)・表情 6 種・カメラのキー 0 |
| 使い捨てのスクリプト (scratchpad、リポジトリには入れない) で、表面ボクセルの色の混ざりを数える | 5 章の「髪の色の混ざり」を参照 |

## 1. Rendered Mode の経路

```
PMX + VMD (+表情 VMD・カメラ VMD・BVH) + 音声
 → mvcodec/mmd.py (読む・Poser・IK・モーフ) + mmd_physics.py → image_mode/rig_anim.PosedDance (全コマの姿勢)
 → mvcodec/mmd_render.py (numpy のラスタライザー、子プロセスで 1 コマずつ PNG)
 → mvcodec/mmd_video.py (再開・FFmpeg・ffprobe の確かめ) ← scripts/render_mmd.py
 → convert_image_mode.py (priority → atlas のシート → 予算 → サブパック) → RP/BP → image_main.js
```

| 段 | 場所 (file:line) | 入力 → 出力 | テスト | Bedrock の制約への対応 |
|---|---|---|---|---|
| 1 読む | `mmd.read_pmx` mmd.py:110 (重み 159-175、材質 194-221、ボーン 229-265)、`_read_pmx_tail` :286 (モーフ 294-335、剛体 348-366、ジョイント 369-382)、`read_vmd` :393、`read_vmd_morphs` :426、`read_vmd_camera` :549、BVH は `bvh.ensure_vmd` bvh.py:459 (mmd_video.py:302-305) | ファイル → `PmxModel` :87、tracks、表情のキー、カメラのキー | test_mmd.py、test_mmd_face_physics.py (`test_pmx_morphs_rigid_bodies_and_joints_are_read`・`test_a_broken_tail_keeps_the_bones`)、test_mmd_camera.py、test_bvh.py、tests/mmd_fixture.py | (PC 側) 壊れた PMX は ValueError、ボーンの親子の輪は拒否 mmd.py:720-725 |
| 2 姿勢 | `Poser.pose` mmd.py:750 (付与 780-786、IK `_solve_ik` :830)、`morph_bone_offsets` :480、`mmd_physics.simulate` mmd_physics.py:861、`PosedDance.__init__` rig_anim.py:490 (長さ `song_frames` :140、`pose_song` :155) | tracks・コマ数 → `skins` (F, B, 4, 4) float32。物理も動画の fps で刻む (mmd_video.py:306 の `rate=fps` → rig_anim.py:531-532 → `simulate(frame_rate=rate)`) | test_mmd.py (IK・ベジェ)、test_mmd_face_physics.py (物理・モーフ)、test_mmd_camera.py、test_image_rig_anim.py `test_a_song_sets_the_length_and_the_dance_holds_its_last_pose` | 踊り・曲は 20 分まで (mmd.py:41、rig_anim.py:145) |
| 3 描く | `Scene` mmd_render.py:130 (`posed` :200 = 線形ブレンドスキニング + 頂点モーフ)、`camera_from_vmd` :67、`framing_camera` :80、`_build_mesh` :235、`_rasterize` :283、`_shade` :358、`render` :420、`_composite` :497。子プロセス `_worker_init` mmd_video.py:148、`_render_one` :167、`default_jobs` :195 | 姿勢・モーフの重み・カメラ → RGBA uint8 → RGB の PNG (compress_level 1、`.tmp` に書いて `os.replace`) | test_mmd_render.py の描き手まわり 9 本 (PMX の読み込み・顔の目印・左右・半透明・輪郭線・頂点モーフ・SSAA・VMD カメラ・ステージと深さ) | 幅・高さは偶数 (mmd_video.py:77、H.264 yuv420p)。描き手は CPU だけ (GPU のメモリを使わない) |
| 4 コマ管理・動画 | `render_video` mmd_video.py:271、`job_fingerprint` :96、再開 :315-337、`frame_is_valid` :131、`encode` :235 (h264_amf → libx264)、`probe_media` :109 | コマ → `.part.mp4` → ffprobe で大きさ・コマ数 (±1)・音声を確かめて `os.replace` | test_mmd_render.py (`test_render_video_makes_a_checked_mp4_and_removes_the_frames`・`test_audio_sets_the_length_and_stays_in_sync`・`test_resume_reuses_good_frames_and_redraws_broken_ones`・`test_ffmpeg_failure_is_an_error_and_leaves_no_output`・`test_bad_settings_are_refused`・`test_presets_and_supersample_defaults`)。ffmpeg 無しではスキップ | — |
| 5 画像モードへ | `render_mmd.main` scripts/render_mmd.py:77 (`--addon` の引数組み立て 91-108) → `convert_image_mode.main` :1549 → `build` :682 → `apply_priority` :651 / `_build_subpacks` :758 / `split_subpacks` :807 → `_video_files` :732 → `build_files` :255 (`atlas.pack_sheets` atlas.py:187、`memory_report` :293、音声 `extract_audio_chunks` :352、`rp_files` rp.py:311) → `_write_output` :1236 | MP4 → シート (PNG/JPEG) + RP/BP の JSON + 音声チャンク → .mcaddon | test_image_mode_atlas.py (18)、test_image_budget.py (8)、test_image_mode_convert.py (34)、test_image_mode_rp.py (12)、test_mmd_render.py (`test_render_mmd_cli_builds_an_addon_with_subpacks`・`test_subpacks_need_a_priority`・`test_split_subpacks_puts_only_differences_in_subpacks`・`test_image_videos_js_reads_back`) | **シート**: 一辺 2048 (render_mmd.py:98 は幅か高さが 2048 超なら 4096)、1 枚のマスは 128 まで (atlas.py:152)、gutter 1 で端の画素を繰り返す :168。**予算**: Tier 1〜5 = 150/225/300/600/800 (atlas.py:24、MB を MiB として数える)、`budget.plan` budget.py:100 (quality・smooth・length)、5 を超えると作らない。**ハンドル**: 推奨 800・上限 4000 (atlas.py:26-27、:317-321)。**サブパック**: `memory_tier` 0/12/18/24/32 (convert_image_mode.py:59、一番下は 0 :832)、fps・コマ数が Tier で変わるなら作らない :776-781、音声とアイコンは本体 :61 |
| 6 再生 | image_main.js (時計 `system.runInterval` :779、`syncScreen` :157、`spawnScreen` :212、`tierSizes` :581、`showStats` :588)、rp.py (`geometry_json` :109 = 1 マス 1 ボーン、`render_controller_json` :141 = part_visibility、`pre_animation` :185 = Molang の時計) | .mcaddon → 世界の中のスクリーン | test_image_main.py (28、モックの再生)、test_image_clock.py (6)、test_image_mode_rp.py | 全コマを最初から読み込む作り (Molang から後で読む手段なし)。サブパックは端末が選ぶ (スクリプトからは分からないので `stats` は幅の範囲を出す) |

## 2. Block Mode (骨で動かす人物) の経路

```
PMX (+VMD・表情 VMD・カメラ VMD・BVH・曲)
 → 同じ mmd.py / mmd_physics.py / PosedDance (30 Hz の姿勢、その場で踊らせる)
 → image_mode/rig.py (初期姿勢を 1 回だけボクセル化、ボーンごとの部品) + rig_face.py (顔の差し替え)
 → planes.py (面の板 → シート) → rig_anim.py (ボーンのキー・移動のボーン・カメラの点)
 → glass.py / glass_rp.py (ケース・RP の JSON) → convert_image_mode.build_glass_files → .mcaddon → image_main.js
```

| 段 | 場所 (file:line) | 入力 → 出力 | テスト | Bedrock の制約への対応 |
|---|---|---|---|---|
| 1 読む・姿勢 | 1 章の段 1・2 と同じ。`rig.load_model` rig.py:738、`PosedDance` rig_anim.py:484 (`rate` は 30 = `ANIMATION_RATE` :27、物理の既定 standard convert_image_mode.py:65) | → `skins`、`morph_tracks`、`camera_keys` | 1 章の段 1・2 と同じ | 踊りは 20 分まで |
| 2 ボクセル化 | `rest_grid` rig.py:69 (上限 `MAX_VOXELS` 512 :36)、`triangle_bones` :85、`surface_voxels` :143 (色 = 点の平均 184-186、部品のボーン = 多数決 :187、texel は最近傍 163-166、アルファ 128 以上 :166)、`fill_interior` :310 | モデル → `RestVoxels` (cells・rgb・bone・second・surface) | test_image_rig.py (`test_surface_voxels_match_the_flip_book_voxels_and_vote_for_the_bone`・`test_fill_interior_fills_the_closed_boxes_with_the_nearest_surface`・`test_triangle_bones_picks_the_strongest_bone_and_the_joint_partner`) | メモリは細かさの 3 乗 (rig.py:34-36)。512 は 558 MiB (AUD2-06 の記録) |
| 3 部品 | `needed_bones` :353、`MotionCheck` :383 / `choose_bones` :415 (動かないボーンを親にまとめる、ずれ 0.25 ボクセル :31)、`part_members` :455 (関節の重ね代)、`build_rig` :546、`fine_surface` :222 (板の画素 2 以上) | 全コマの姿勢 → `Rig` (bones・parents・members) | test_image_rig.py (`test_bones_that_never_move_are_merged_into_their_parent`・`test_joints_overlap_into_the_neighbouring_part`・`test_moving_the_parts_with_the_bones_matches_the_skinned_doll`)、test_mmd_face_physics.py (`test_texels_make_the_images_finer_but_keep_the_quads`・`test_a_flat_coloured_face_keeps_its_colour_when_finer`) | geometry のボーンは 52〜59 本で細かさにほぼ依存しない (benchmark 1 章。128 の行は本監査で再現) |
| 4 板・シート | `planes.face_masks` planes.py:87、`frame_quads` :128 (面ごとに rect / tile8 / tile16)、`oriented_image` :155、`pack_frames` :196 (入らなければ ValueError :216)、`quad_cube` :262、`rig.cell_quads` rig.py:621、`rig_figure` :640 | 部品 → 板 (厚み 0 の直方体、1 面だけに UV) → 1 枚のシート (RGBA) + geometry のボーン | test_image_planes.py (45。`test_planes_rebuild_exactly_the_exposed_faces`・`test_every_split_keeps_the_same_faces`・`test_pack_frames_*`・`test_raycast_through_planes_matches_real_cubes`)、test_image_rig.py (`test_rig_figure_has_one_bone_per_part_with_its_pivot`・`test_model_point_matches_the_corners_of_quad_cube`) | **シート**: 人物は一辺 4096 (convert_image_mode.py:63、1077)。512×2 は入らず作れない (benchmark 1 章)。UV の向きは実機で決めた (A19)。**板の数**: 警告 5 万・エラー 25 万 (glass.py:22-23、convert_image_mode.py:488-493)。**透明**: アルファテスト (2 段)、裏は描くが面の裏はボクセルの内側 |
| 5 アニメーション | `Motion` rig_anim.py:165 (踊りが通る範囲)、`continuous_euler` :86、`reduce_rotation` :300 / `reduce_position` :324 (キーを落とす: 回転 0.25、物理ありは `PRESETS[..].tolerance` :561)、`build_animation` :367 (移動のボーン `m<番号>`、`anim_time_update` の clamp / mod :408-410)、`camera_track` :574 (20 Hz の点) | 姿勢 → Bedrock のアニメーション JSON、カメラの点 | test_image_rig_anim.py (12。`test_game_rotation_follows_the_on_device_result`・`test_continuous_euler_angles_do_not_jump`・`test_the_exported_animation_reproduces_the_dance`・`test_the_case_fits_the_dance_not_only_the_rest_pose`)、test_mmd_camera.py | ゲームは成分ごとの直線で補間する → 角度が跳ばないようつなぐ。回転の式と移動の向きは実機で決めた (A20・A21) |
| 6 顔 | `rig_face.build_patches` rig_face.py:157 (頂点モーフだけ。`face_regions` :92、`quantize` :114 = k 平均で 6 状態まで、`MIN_WEIGHT` 0.05 :25)、`build_animation` の e<場所>s<状態> の大きさ 0/1 (rig_anim.py:398-406、`switch_channel` :419 は pre/post で補間なしに切り替える) | 顔の場所ごとの差し替えの板 | test_mmd_face_physics.py (`test_mouth_states_follow_the_morph_weights`・`test_switch_channel_uses_pre_and_post_keys`・`test_the_addon_switches_the_mouth_and_shakes_the_hair`・`test_nested_group_morphs_expand_quickly`) | 状態数は 1〜16 (`--expression-states`)。ボーンモーフは姿勢の側 |
| 7 ケース・RP・パック | `glass.case_box` glass.py:69、`case_texture` :96 (一辺 512 まで)、`glass_rp.client_entity` :294、`render_controllers` :246 (人物は part_visibility `*` で常時表示 :254-256)、`pre_animation` :183 (`v.secs` を連続で進める、`v.fig = 0`)、`wall_conditions` :233 (手前の壁を Molang で隠す)、`_bounds` :48、`build_glass_files` convert_image_mode.py:447、`mmd_glass_entry` :1039、`_build_glass` :908、`_build_with_figures` :1133、`merge_image_files` :1093 | 人物・ケース・壁の動画 → .mcaddon | test_image_planes.py (`test_case_walls_show_only_from_their_inner_side`・`test_wall_video_drives_the_clock_and_the_figure_follows`・`test_the_uv_test_pack_holds_sixteen_variants_and_a_case`)、test_image_rig_anim.py (`test_a_mmd_model_with_a_dance_builds_a_bone_driven_addon`・`test_budget_plan_leaves_room_for_the_figure_and_the_case`・`test_inputs_can_be_left_out_only_by_callers_that_pass_figures`)、test_gui_image_mode.py (13) | **予算**: 人物のシート + ケース + 壁の動画を合計して判定 (convert_image_mode.py:581-585)、`--priority` は壁の動画を縮める (`_plan_wall_video` :1204)。**ハンドル**: 人物 1 枚 + ケース 1 枚 + 壁のシート。**サブパックは使えない** (5 章) |
| 8 再生 | image_main.js (クロック 20 tick/秒 = `RIG_CLOCK_FPS` convert_image_mode.py:40、`setup` :408 は人物なら壁に貼らず床 :424-426、カメラ `cameraPose` :243・`updateCameras` :270・`toggleCamera` :307、`/mmdcamera` :634・:877) | — | test_image_main.py (`test_mmd_camera_view_follows_the_dance_and_goes_back`・`test_mmd_camera_is_cleared_on_stop_and_refused_without_a_camera`・`test_remote_offers_the_camera_only_when_there_is_one`・`test_camera_turned_on_while_stopped_starts_when_playing`、モック)、test_image_planes.py (`test_setup_wall_puts_a_glass_case_on_the_floor_in_front`) | 実機 (docs/IMAGE_MODE.md の記述): 角度・向き・踊りの繰り返し・同期・fps・ワールドを開く秒数。**MMD 人物の物理・カメラの実機は未確認** (依頼文) |

## 3. MMD の機能表 (○ 対応 / △ 近似 / × 未対応)

Rendered = Rendered Mode、Block = Block Mode (骨で動かす人物)。根拠は読んだコード (file:line) と、Alicia のデータ (0 章)。「テスト無し」は grep で該当が見つからなかったことを指します。

| 機能 | Rendered | Block | 根拠 |
|---|---|---|---|
| 頂点モーフ | ○ | △ | Rendered は毎コマ頂点に足す (mmd_render.py:205、mmd.py:469。test_mmd_render.py `test_vertex_morph_changes_the_face`)。Block は顔の場所ごとに最大 6 状態の板の差し替え (rig_face.py:23・114)、重み 0.05 未満は捨てる (:25) |
| グループモーフ (入れ子) | ○ | ○ | mmd.py:496-542 (深さ 16、輪は無視)。test_mmd_face_physics.py `test_group_and_bone_morphs`・`test_nested_group_morphs_expand_quickly` |
| ボーンモーフ | ○ | ○ | Poser の `bone_offsets` (mmd.py:480・762-766、rig_anim.py:526-529)。重み 0 以下は無視 (:485) |
| 反転モーフ (PMX 2.1) | △ | △ | グループと同じに広げる (mmd.py:528)。重みで 1 つを選ぶ動きはしない |
| UV モーフ・追加 UV | × | × | 読み飛ばす (mmd.py:321-324) |
| 材質モーフ | × | × | 読み飛ばす (mmd.py:325-328)。Alicia に 4 個あり、Rendered の docs も「頬の赤み」を未対応と書く |
| インパルスモーフ・ソフトボディ | × | × | インパルスは読み飛ばす (mmd.py:329-332)。ソフトボディはジョイントの後ろで、読まない |
| 物理 (髪・スカート) | △ | △ | 位置ベース (XPBD)・numpy。Bullet とは一致しない (mmd_physics.py:27)。light は鎖 (:151)、standard / full は剛体 (:559)。Rendered は毎コマ、Block はキーに焼き込み (許容 0.35 ボクセル、rig_anim.py:561)。テスト: `test_hair_hangs_down_when_leaning_back`・`test_hair_does_not_go_into_the_head`・`test_rigid_joint_limits_and_springs`・`test_physics_is_repeatable_and_off_matches_plain_poses`。**ゲームの中の物理は未確認** |
| IK | △ | △ | CCD。反復は 40 回まで、X 軸だけの角度の制限は守るが、ほかの制限は無視 (mmd.py:837-873)。テスト: `test_leg_ik_reaches_the_target_and_bends_the_knee_forward` |
| 付与 (回転・移動) | ○ | ○ | mmd.py:780-786。専用のテスト無し (test_mmd.py:43 は読み込みだけ) |
| 固定軸・ローカル軸・外部親 | × | × | 読み飛ばす (mmd.py:245-250) |
| SDEF・QDEF | △ | △ | SDEF は BDEF2、QDEF は BDEF4 として読む (mmd.py:163-173) |
| カメラ (位置・回転・距離) | ○ | △ | Rendered は VMD のベジェ補間を毎コマ (mmd_render.py:67、test `test_camera_from_vmd_follows_the_keys`)。Block は目と注視点を 20 Hz の点にして `minecraft:free` に渡す (rig_anim.py:574-596、image_main.js:243-298。**実機は未確認**) |
| カメラの視野角 | ○ | × | Rendered は使う (:67-77)。Block は `_fov` を捨てる (rig_anim.py:585) |
| カメラのパース オフ・カット以外の特殊 | × | × | 読み捨て (mmd.py:572)。間が 1 フレームのキーは切り替えにする (:600) |
| テクスチャ | ○ | △ | Rendered は双線形・繰り返し (mmd_render.py:112)。Block は最近傍の 1 点で、ボクセルの平均色 (rig.py:163-186) |
| トゥーン | △ | × | Rendered はモデルのトゥーン画像の中央の列を引く、共有トゥーンは灰色の 2 段 (mmd_render.py:168-178・400-409)。**トゥーンの無い材質は陰が付かない** (`lit` は トゥーンの枝と鏡面でだけ使う)。Alicia は 22 材質中 13 がトゥーン無し。MMD の見た目と合うかは未確認。**テスト無し**。Block は面ごとの固定の明るさ 1.0/0.8/0.6/0.5 を焼く (planes.py:21) |
| スフィア | ○ (乗算・加算) | × | mmd_render.py:165・394-399。サブテクスチャ (mode 3) は × (:165)。Alicia は加算が 11 材質。**テスト無し** |
| 鏡面 | △ | × | ブリン・フォン (mmd_render.py:410-414)。**テスト無し** |
| 両面描画 | ○ | ○ | Rendered は印 0x01 (mmd_render.py:27・249)、**テスト無し**。Block は板が両面を描く (glass_rp.py:310) |
| 輪郭線 | ○ | × | 裏返した殻 (mmd_render.py:259-278)。`test_edges_draw_an_outline_in_the_edge_colour` |
| 透明 | ○ | △ | Rendered はアルファテスト (0.98 以上は不透明、0.02 以下は捨てる) と奥からの重ね (:30-32・450-457・497-526)。`test_transparent_material_blends_with_what_is_behind`。Block は 2 段 (テクスチャ α 128 以上、拡散色 α 0.01 以下の材質は捨てる、rig.py:152・166) |
| セルフシャドウ・地面の影 | × | × | 材質の印 0x02・0x04・0x08 を使わない。Alicia は 12 材質に印がある |
| 光 | △ | △ | Rendered は固定の向き・色 (mmd_render.py:25-26)。Block は `ignore_lighting` (glass_rp.py:288-290) |
| MME・シェーダーのエフェクト | × | × | 該当のコードなし |
| BVH | ○ | ○ | `bvh.ensure_vmd` (mmd_video.py:302、convert_image_mode.py:1059)。test_bvh.py (9) |
| 背景・ステージ | ○ (色・画像・`--stage` の動かさないモデル) | △ (ケースの 5 面に画像、ステージのモデルは無し) | mmd_video.py:154-162、glass.py:96。ステージは物理・モーフなし (`pose({}, 0)`) |
| アンチエイリアス | ○ (縦横 N 倍) | — | 既定 2、1440p より大きいと 1 (mmd_video.py:81-85)。`test_supersampling_keeps_the_size_and_smooths_edges` |
| 透明な背景の動画 | × | — | PNG は RGB だけ (mmd_video.py:181) |

## 4. 文書とコードの食い違い

読んだ文書: mmd_dual_path_design_2026-11.md (設計)、mmd_dual_path_benchmark_2026-11.md (計測)、docs/IMAGE_MODE.md。

| # | 文書の記述 | コードでわかること |
|---|---|---|
| 1 | 設計 2 章 1: 細かさは `--figure-detail` と `--figure-voxels` しか無い | `--figure-preset` と `--figure-texels` がある (convert_image_mode.py:55・1487・1493)。Phase 0 の記述のまま残っている |
| 2 | 設計 3.3・11 章: 「実機でサブパックが選ばれること」は未確認 | benchmark 3 章・IMAGE_MODE.md・依頼文では、PC の実機で確かめた (2026-11-23)。設計だけ古い |
| 3 | 設計 3.1: 優先は `--figure-voxels` > `--figure-preset` > `--figure-detail` | 実際は、Windows 版の画面が渡す `detail` が `--figure-preset` より先 (convert_image_mode.py:1026-1031、test_mmd_render.py:336 `figure_resolution(args, "standard") == (256, 1)`)。`--figure-texels` は板の画素だけを上書きする (:1034) |
| 4 | 設計 4 章・IMAGE_MODE.md の表: 720p は Tier 5 で 227 コマ = 7.6 秒、1080p は 101 コマ = 3.4 秒 | 「シートの隙間を数えない上限」の値。実際のシートでは 720p 7.6 秒は 802.1 MiB、1080p 3.4 秒は 806.8 MiB で 800 を超える (`budget.video_bytes`)。入るのは 720p 7 秒 738.8 MiB、1080p 3 秒 711.9 MiB (IMAGE_MODE.md の文章は約 7 秒・約 3 秒で合っている) |
| 5 | benchmark 冒頭: モデルのボーン「約 200」 | `read_pmx` では 150 (Alicia_solid.pmx)。rig_anim.py:156 の docstring の「224 ボーン」は別のモデルの値 |
| 6 | benchmark 3 章・IMAGE_MODE.md: 音は確かめられていない (録画の音声が全部 0) | 依頼文は「音つきで最後まで再生」と書く。どちらが新しいかを知らない。文書か依頼文のどちらかの更新が要る (**未確認**) |
| 7 | IMAGE_MODE.md 86 行目: Windows 版の画面は細かさを既定のまま (128 ボクセル) | 画面に細かさの選択があり、既定は high = 256 ボクセル・板の画素 2 (gui_mmd.py:12-13・23、video_player_gui.py:1854 が `detail` を渡す、convert_image_mode.py:51) |
| 8 | IMAGE_MODE.md の「MMD の人物を骨で動かす」の表 | `--physics`・`--face-motion`・`--camera-motion`・`--no-expressions`・`--expression-states`・`--figure-texels` の行が無い (convert_image_mode.py:1481-1519)。`--physics`・`--no-expressions`・`--face-motion` は README に、`--face-motion`・`--camera-motion`・`--physics` は CHANGELOG に出る。`--expression-states` と `--figure-texels` はどの .md にも無い (grep) |
| 9 | IMAGE_MODE.md 106 行目: 描き手は numpy だけ | Pillow も使う (mmd_render.py:20、テクスチャとスフィアの読み込み) |
| 10 | IMAGE_MODE.md 119 行目: 並べる数は CPU の数と空きメモリの 6 割の小さいほう | CPU が 3 以上なら CPU − 1 (mmd_video.py:204) |
| 11 | README 353 行目: 「Minecraft の中では未確認です」 | サブパックの 720p 10 秒は PC の実機で確かめた (IMAGE_MODE.md・benchmark)。README だけ古い (README は共有ファイルなので直していない) |
| 12 | docs/KNOWN_ISSUES.md 17 行目: MMD の物理と表情は計算しない | ブロックモードの立体 (`mmd_to_vox`) には当たるが (mmd.py:1014 は物理・モーフを使わない)、画像モードの 2 経路には当たらない。対象の範囲が書かれていない |
| 13 | 設計 5・6 章 | 実装・計測が済んだ後も、計画の書き方 (これから作る形、6 章は空) のまま。章番号も 6 から 11 に飛ぶ |

食い違いが**無かった**主な記述: 設計 3.2 の段の表 (大きさ・fps、mmd_video.py:26-32)、描かない物の一覧 (mmd_render.py:9)、再開の仕様 (frame_000123.png・`.tmp` → `os.replace`・`render.json`)、`--subpack-tiers` の `memory_tier` と「全部同じならサブパックを作らない」(convert_image_mode.py:59・783-790)、`budget.plan` の 40 秒の値、`mmdcamera` への改名 (image_main.js:634・877)、`stats` の大きさの範囲 (:581)、`--supersample` の既定 (mmd_video.py:81-85)。

## 5. リスクと既知の欠陥

実機で確かめていないものは「未確認」と書きます。

1. **前髪と奥の髪の色の混ざり (既知)**。原因の候補: ボクセルの色が、そのボクセルに入った全部の標本点の平均で、三角形の向きを見ない (rig.py:184-186、標本は `mmd._triangle_points` の 0.5 ボクセル刻み)。細かい格子の色 (`fine_surface` :222) も同じ平均。本監査の使い捨ての調べ (各表面ボクセルに入った標本点を、三角形の幾何法線の z 成分 (0.3 超 / −0.3 未満) で 2 つに分け、両方が入り、向きごとの平均色の RGB 距離が 40 を超えるボクセルを数えた。幾何法線は三角形の巻き方向なので、正面の髪と奥の髪を表すとは限らない): 128 → 1,505 / 15,103 ボクセル (9.96 %)、256 → 5,166 / 63,496 (8.14 %)、384 → 10,836 / 146,082 (7.42 %)。割合は細かさを上げると下がるが、個数は増える。平均色の作りが原因という見方とは合うが、**384 以上で特に悪くなることは、この数からは裏付けも否定もできない。見た目の再現はしていない (未確認)**。直す場所は rig.py `surface_voxels` と `fine_surface` (面の向きごとに色を持つ。`planes.frame_quads` は板の `positive` を知っているので、向きごとの色を渡せる)。
2. **再開の指紋が古いコマを通す**。`job_fingerprint` (mmd_video.py:96) は `"version": 1` の固定で、モデルとモーションのファイルの名前・大きさ・秒単位の mtime だけを見る。描き手のコード (mmd_render.py) を直した後や、モデルのテクスチャを差し替えた後に再開すると、古い絵と新しい絵が混ざる。
3. **`--subpack-tiers` が黙って無視される**。`.pmx`・`.vox`・`figures` の入力は、`build()` がサブパックの分岐より先に別の関数へ進む (convert_image_mode.py:705-717)。`parse_args` に検査が無い (help は「普通の動画だけ」と書く)。Block Mode にサブパックは無い。
4. **描いた動画は、Minecraft の中で長く流せない**。全コマをテクスチャに読み込む作りで、720p 30 fps は Tier 5 で約 7 秒 (738.8 MiB)。サブパックで大きさだけを下げても、Tier 2 では 10 秒の 720p が 568x320 になる。この制約は Bedrock 側の予算で、レンダラーでは変えられない。テクスチャをチャンクで遅延読み込みできるかは未確認 (設計 11 章)。
5. **予算の「MB」を MiB として数える** (atlas.py:23-24)。Microsoft Learn の「MB」が 10^6 か 2^20 かは、この監査では確かめていない。10^6 なら、Tier の境目の判定が最大で約 5 % ずれる。
6. **4096 のシート**。Block Mode の人物は既定 (high = 256×2) でも一辺 4096 のシートを作る (convert_image_mode.py:1077)。Rendered Mode も 4K だけ 4096。一辺 4096 のテクスチャを読めない端末でどうなるかは未確認 (スマートフォン・コンソール)。
7. **Rendered Mode のメモリと時間**。1 つの描くプロセスはモデルとテクスチャを float32 で持つ (`_load_texture` mmd_render.py:104、`MODEL_BYTES` 400 MiB は見積もり)。benchmark では 436〜1034 MiB。大きなテクスチャのモデルでは `default_jobs` の見積もり (mmd_video.py:195-204) が足りなくなる恐れがあるが、再現していない。このPCでは他のエージェントと同時に動くので `--jobs 4` 以下にする (依頼文)。ディスク: benchmark の 1080p は 10 秒で PNG 84 MiB → 3 分なら約 1.5 GiB (計算値。測っていない)。
8. **トゥーンの無い材質に陰が付かない**ことが、MMD の見た目と合うかは未確認 (3 章)。トゥーン・スフィア・鏡面・両面・テクスチャのアルファ・背景画像・手前の三角形の切り捨て (`NEAR` :36) にテストが無い。
9. **Block Mode のカメラは視野角を使わない** (3 章)。MMD のカメラ作品の画角がゲームの中で違って見える。実機は未確認。
10. **IK の制限が部分的**。X 軸以外の角度の制限を守らないので、膝以外の関節でねじれる可能性 (mmd.py:837-873)。固定軸・ローカル軸も無視 (:245-250)。
11. **PMX の材質モーフ・UV モーフが効かない** (Alicia にも 4 個ある)。
12. **未確認 (実機が要る)**: 1280x720・1080p のパックの読み込み・メモリ、MMD 人物の物理・カメラ、スマートフォン・コンソール、サブパックが端末の Tier で自動で選ばれること (PC ではスライダーで確認)、長く流したときの安定、人物の段 (`--figure-preset`) ごとの fps。
13. **テストの件数**: 収集 1519 件に対し依頼文は 1507 件 (0 章)。

## 6. 2 つのトラックの独立した分け方 (1 つのファイルを 2 人が触らない)

トラック R = Rendered Mode (描き手・動画・画像モードへの取り込み・サブパック)、トラック B = Block Mode (骨で動かす人物)。
2 つが同じファイルを触らないよう、所有者を 1 人に決めます。所有者でない側は、直してほしい点を所有者へ頼みます (自分では直さない)。

| 分類 | ファイル | 所有 |
|---|---|---|
| R の専有 | mvcodec/mmd_render.py、mvcodec/mmd_video.py、scripts/render_mmd.py、scripts/bench_mmd_render.py、tests/test_mmd_render.py (新しいテストは tests/test_mmd_render_*.py に足す)、新しい docs/research/mmd_render_quality_2026-11.md と docs/images/mmd_render_*.png | R |
| B の専有 | image_mode/rig.py、rig_face.py、planes.py、glass.py、glass_rp.py、scripts/bench_mmd_figure.py、scripts/make_rig_*.py、tests/test_image_rig.py、test_image_rig_anim.py、test_image_planes.py、test_mmd_face_physics.py、新しい docs/research/mmd_figure_quality_2026-11.md | B |
| 共有 (所有者 1 人) | mvcodec/mmd.py (読み込み・Poser・IK・モーフ。R の絵の確かめで一番先に見つかる) | R |
|  | mvcodec/mmd_physics.py (Block のキーの許容と組になる) | B |
|  | image_mode/rig_anim.py (`PosedDance` と camera_track・build_animation) | B |
|  | image_mode/image_main.js、gui_mmd.py、video_player_gui.py、locales/*.json | B |
|  | convert_image_mode.py、image_mode/atlas.py、budget.py、rp.py | 下の「0 番目の作業」を先に |
| 凍結 (どちらも直さない) | tests/mmd_fixture.py (R は tests/mmd_render_fixture.py、B は tests/rig_fixture.py を足して、そこから import する)、tests/test_mmd.py・test_mmd_camera.py・test_bvh.py、CHANGELOG.md・README.md・DECISIONS.md・PROJECT_STATUS.md・docs/IMAGE_MODE.md | 統合の人 (1 人) |

**0 番目の作業 (並べる前に 1 人、短く)**: convert_image_mode.py は両方が触る 1,564 行です。次の 2 つを新しいモジュールに移し、元のファイルには import を残す (tests/test_mmd_render.py:326・342 が `convert_image_mode.figure_resolution`・`split_subpacks` を直接呼ぶので、名前は残す)。
- `_build_subpacks`・`split_subpacks`・`SUBPACK_*` (convert_image_mode.py:57-61・758-847) → `image_mode/subpack.py` (R が所有)
- `FIGURE_PRESETS`・`figure_resolution`・`mmd_glass_entry` (:53-56・1022-1090) → `image_mode/mmd_figure_entry.py` (B が所有)
その後、convert_image_mode.py 本体は統合の人だけが直します。

**`PosedDance` の約束 (R と B の間のインターフェース)**: 公開の属性 `model`・`poser`・`tracks`・`skins` (F, B, 4, 4)・`frames`・`morph_tracks`・`camera_keys`・`physics` と、コンストラクターの引数は、B (所有者) が変えるときに R へ知らせ、R が先に新しい引数を試す。`mmd.Poser`・`morph_*`・`sample_*` の関数の形は R (所有者) が変えるときに B へ知らせる。

**すぐ始められる作業 (どちらも相手に待たずに進む)**
- R: (a) トゥーン・スフィア・鏡面・両面・テクスチャのアルファ・背景画像・`NEAR` のテスト (3 章の「テスト無し」) と、トゥーン無しの材質の陰の扱いの確かめ、(b) 再開の指紋に描き手の版とモデルのテクスチャの名前・mtime を入れる (5 章 2)、(c) 材質モーフ (Alicia の 4 個) と UV モーフの読み込みと描画 (mmd.py の読み込みを足すので、そこは R が所有)、(d) セルフシャドウ・地面の影、(e) `image_mode/subpack.py` に移した後の、サブパックの検査の追加 (`--subpack-tiers` と `.pmx`・`.vox` の組み合わせを拒否する `parse_args` の直しは convert_image_mode.py なので統合の人)、(f) サブパックの実機の確かめ。
- B: (a) 面の向きごとの色 (5 章 1)、(b) カメラの視野角 (rig_anim.camera_track と image_main.js)、(c) 物理の許容の見直し (mmd_physics.PRESETS)、(d) 一辺 4096 のシートの代わりに 2 枚に分ける案、(e) 人物の段ごとの実機の fps (`bench_mmd_figure.py` の PC 値とは別)。

**統合の人だけが直すもの**: 4 章の食い違いのうち、README・IMAGE_MODE.md・KNOWN_ISSUES.md・設計と計測の文書の 1・2・3・4・5・6・7・8・9・10・11・12・13 (各トラックは直す文面を報告に書く)。
