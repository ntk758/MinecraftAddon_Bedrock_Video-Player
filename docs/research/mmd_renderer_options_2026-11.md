# MMD の描き手をどうするか: 自作 numpy・Blender + MMD Tools・saba・GL・MMD 本体の比較 (2026-11-23)

Track A の Phase A5 の調べ物です。問いは「MMD に近い見た目で、PC で動画に描き、画像モードのパックに入れる。そのとき自作の numpy の描き手
(`mvcodec/mmd_render.py`、DECISIONS A23) を伸ばし続けるか、ほかの物を使うか」です。

**この文書は調査です。コードは変えていません。何もインストールしていません。** 数値は、実行したコマンドか読んだファイルから取った物だけで、出どころを書きます。
実行していない物は「未確認」と書きます。PC の上の計測、構造の検査、実機 (Minecraft の中) は分けて書きます。

## 1. 結論 (先に)

1. **numpy の描き手を既定のまま残す** (A23 は変えない)。EXE に入れられる物は、これだけです (依存が増えない、ライセンスが MIT のまま、
   姿勢が人物 (Block Mode) と同じ、コマを複数のプロセスに分けられる)。
2. **Blender + MMD Tools は「ユーザーが入れた Blender を子プロセスで呼ぶ、任意の描き手」として、測ってから足すか決める**。
   EXE に同梱しない。Python から `import bpy` もしない (ライセンスの理由、5 章)。
3. **A23 の前提を直す**: A23 は「この PC に Blender は無い」と書いたが、**Blender 5.3.0 が Steam 版で入っている** (2 章)。MMD Tools は入っていない。
   だから「確かめられない」は半分だけ正しい。Blender 本体は動く。MMD Tools を入れる所で止まっている (入れてよいかはユーザーの判断)。
4. saba・moderngl・pyrender・MMD 本体は、今は選ばない (理由は 4 章)。
5. **描いた動画の大きさは、最終的に Bedrock のテクスチャ予算で決まる** (40 秒の踊りは 252×142〜482×272 まで縮む。3 章)。
   だから「4K で MMD にそっくり」のための大きな乗り換えは、今は元が取れない。見た目の差が出るのは、色・陰・輪郭・表情のような、小さくしても残る所。

## 2. この PC で確かめたこと (実行した)

| 確かめたこと | 結果 | 出どころ |
|---|---|---|
| `where.exe blender` | 見つからない (PATH に無い) | 実行 |
| `C:\Program Files\Blender Foundation` | 無い | 実行 |
| Steam: `C:\Program Files (x86)\Steam\steamapps\common\Blender` | **ある**。`blender.exe` 127,347,160 バイト、フォルダー全体 約 947 MiB | 実行 |
| レジストリ `HKLM\...\Uninstall\Steam App 365670` | DisplayName「Blender」、Publisher「Blender Foundation」、InstallLocation は上の Steam のフォルダー | `reg query` |
| `blender.exe --version` | **Blender 5.3.0** (build date 2026-11-10、commit date 2026-11-09) | 実行 |
| Steam の `appmanifest_365670.acf` | `LastPlayed` が 0 (一度も Steam から起動していない) | 読んだ |
| `blender --background --factory-startup --python <調べるだけの小さな script>` | 起動できた。Python 3.13.13。標準のアドオン (`scripts/addons_core`) は bl_pkg・cycles・hydra_storm・io_anim_bvh・io_curve_svg・io_mesh_uv_layout・io_scene_fbx・io_scene_gltf2・node_wrangler・pose_library・rigify・ui_translate・viewport_vr_preview。**`import mmd_tools` は ModuleNotFoundError** | 実行 |
| `%APPDATA%\Blender Foundation` | 前も後も無い (調べで設定フォルダーを作っていない) | 実行 |
| `%APPDATA%` 内・`C:\`・`D:\` 直下の Blender フォルダー | 無い | 実行 |
| `Blender\5.3\extensions\system` | `readme.txt` だけ (MMD Tools なし) | 読んだ |
| Python のパッケージ | moderngl・pyrender・PyOpenGL・glfw・pyglet・bpy・torch・taichi は無い | `importlib.util.find_spec` |

- 上の 2 つの script 実行は読み取りだけ (バージョンとアドオンの一覧を出す)。Blender の描画 (EEVEE・Cycles) は**この文書では 1 回も動かしていない**
  (試し出力を作らない決まりのため。MMD Tools が無いと MMD の絵にならないので、動かす意味も薄い)。
- この調べのあとも Blender・MMD Tools は入れていない (依頼の条件)。
- 設計の文書 (`mmd_dual_path_design_2026-11.md`) と A23 に書いた「Blender・MMD Tools・MMD は入っていない」のうち、**Blender は誤り** (Steam のライブラリ
  の下を探していなかったと思われる。理由は調べていない)。MMD Tools と MMD 本体が無いことは、今回も同じ。
- 入っている Blender 5.3.0 は、MMD Tools の README の対応表 (Blender 4.2〜5.2 が v4.x で「推奨」) より新しい。拡張機能の manifest は
  `blender_version_min = 4.2.0`、`blender_version_max` の指定なし (3 章の出典 [4])。**5.3.0 で動くかは未確認。**

## 3. 今の numpy の描き手の範囲と、このモデルで足りない所

読んだ物: `mvcodec/mmd_render.py` (526 行)、DECISIONS A23・A24、`mmd_dual_path_design_2026-11.md`、`mmd_dual_path_benchmark_2026-11.md`。

描く: BDEF1/2/4 の変形 (SDEF は BDEF2、QDEF は BDEF4)、頂点モーフ、ボーンモーフ、IK・付与・物理 (`mvcodec.mmd` と `PosedDance`。人物と同じ)、カメラの VMD、
材質の色・テクスチャ・透明、両面、トゥーン (モデルの画像。共有トゥーンは 2 段の灰色で近似)、スフィア (乗算・加算)、鏡面、輪郭線、背景、アンチエイリアス。
描かない: セルフシャドウと地面の影、UV モーフ・材質モーフ、MME、追加 UV、SDEF の正確な変形 (`mmd_render.py` の冒頭と A23)。

テストのモデル (Alicia_solid.pmx) を、`mvcodec.mmd.read_pmx` で読んで数えた (実行した):

| 項目 | 数 | numpy で足りない所 |
|---|---|---|
| モーフ | 63 (頂点 59、**材質モーフ 4**) | 材質モーフ 4 つは描かない。UV モーフは 0 |
| 材質 | 22。うち共有トゥーン 9、モデルのトゥーン画像 0、スフィア (加算) 11、エッジあり 12 | 共有トゥーン 9 材質は近似 (MMD 本体の toon01〜10.bmp は配れない) |
| ボーン 150、IK 7 | — | 人物と同じ計算 (差なし) |
| 剛体 79、ジョイント 53 | — | 人物と同じ物理 (MMD 本体の Bullet とは別物。差の大きさは未測定) |

つまり**このモデルでは、足りない物は「材質モーフ 4」「共有トゥーン 9 材質の近似」「セルフシャドウ」の 3 つ**。どれも numpy の中で足せる (6 章)。

出力の大きさの上限 (既存の文書の数値。PC の計算で、実機の値ではない): 40 秒の踊りを 30 fps のまま画像モードに入れると、1 コマは Tier 1 で 214×120、Tier 2 で 252×142、
Tier 3 で 296×168、Tier 4 で 410×232、Tier 5 で 482×272 (`mmd_dual_path_benchmark_2026-11.md` 3 章、`budget.plan` の smooth)。
短い 7 秒の 720p を Tier 5 に入れる形は作れる (738.8 MiB)。実機で 30 fps で最後まで流れたと確かめた (2026-11-23 の録画) のは、
サブパックの 10 秒 (Tier 2 の 568×320 と Tier 5 の 1088×612)。**音は確かめられていない** (benchmark 文書 3 章。録画の音声が全部 0)。

numpy の速度 (benchmark 文書 2 章。24 コア・物理 standard・10 秒): 480p 48 秒、720p 91 秒、1080p 162 秒、1440p 258 秒、4K 184 秒 (縦横 1 倍で描く)。RAM は描くプロセス 1 つで 436〜1034 MiB。

## 4. 比較

評価の目盛りは「◎ 十分・○ 使える・△ 条件つき・× できない・? 未確認」。? は、調べたが確かめられなかったか、動かしていない物。

| 基準 | numpy (今) | Blender + MMD Tools | saba | moderngl / pyrender + 自作シェーダー | MMD 本体 (+ MMDBridge) |
|---|---|---|---|---|---|
| 材質モーフ | × (描かない) | ○ ソースでは材質ノードを動かす仕組みがある [5]。VMD の取り込みの対応と見た目は ? | ? (ページに無い) | 自作すれば可 | ◎ (本体の機能) |
| UV モーフ | × | ○ UV_WARP と頂点グループで実装 [5]。動き方は ? | ? | 自作すれば可 | ◎ |
| トゥーン・スフィア | ○ (共有トゥーンは近似) | ○ MMDShaderDev のノード。MMD Tools は toon01〜10.bmp を同梱している [3 のファイル一覧]。見た目の一致は ? | ? | 自作すれば可 | ◎ |
| セルフシャドウ | × | △ Blender の影。MMD の式とは別物 (MMD Tools が再現する記述は見つからず。?) | ? | 自作 (影のマップ) で可 | ◎ (MMD のもの) |
| 剛体の物理 | ○ 自作 XPBD (人物と同じ) | △ README が「Blender の剛体は落ちやすく遅く、MMD と同じには再現できない」と書く [2] | ○ Bullet を使う [6] | 自前 | ◎ (本体) |
| IK | ○ (人物と同じ) | △ README が「Blender の IK は MMD と違う」と書く [2] | ? | 自前 | ◎ |
| カメラ・照明の VMD | ○ カメラ (照明は固定) | ○ ソースにカメラ・照明の取り込みがある [7] | ○ 「カメラ」の操作はあるが VMD のカメラは ? | 自前 | ◎ |
| 輪郭線 | ○ 裏返した殻 | ○ (材質の `mmd_edge`。MMD Tools にある [5]。見た目 ?) | ? | 自作 | ◎ |
| 描く速さ | ○ 10 秒の 720p が 91 秒 (CPU 24 コア。実測) | ? (EEVEE の速さは未測定。Cycles は MMD の絵にはやり過ぎ) | ? | ◎ になりうる (GPU)。未測定 | ? |
| 再現できること (同じ入力で同じ絵) | ◎ 固定の版・固定の式。コマを別々のプロセスで描ける | △ Blender と MMD Tools の版で変わる。物理は先頭から順に進める必要があり、コマを並べて描けない (Blender の仕様、確かめていない) | ○ | ○ (GPU とドライバーで画素が少し変わりうる) | △ 手作業 |
| 自動化 | ◎ Python の関数 | ○ `blender --background --python` (コマンドラインの `-b`・`-E`・`-o`・`-a`・`--python` は manual にある [8]) | △ 画面なしの出力の記述は無い | ○ moderngl は画面なしの文脈を作れる (Windows の GPU で?) | × 自動化の手段は見つからず (? 本体にコマンドラインは無いはず) |
| 依存の重さ | ◎ 追加なし | △ ユーザーが入れる (この PC の Blender 5.3 は 約 947 MiB) | △ C++ をビルド (CMake・OpenGL・Bullet・GLFW) [6] | ○ pip のパッケージ (pyrender は 2021-02-18 が最後の版 [10]。moderngl は 5.13.0 [9]) | × MMD 本体が要る (Windows のみ) |
| ライセンスと配る形 | ◎ MIT (このプロジェクト) | △ GPL。EXE に同梱せず、子プロセスで呼ぶ (5 章) | ◎ MIT。ただし 2023-09-21 が最後のコミット [6] | ◎ MIT [9][10]。自作のシェーダーは MIT のまま | × フリーウェア。再配布してよい根拠は見つからず (?) |

補足 (それぞれ):

- **Blender の描画エンジン**: Cycles は AMD の RDNA4 (RX 90 番台) を Blender 4.4 から HIP で対応と、4.4 の release notes にある [11]。HIP-RT が既定で入ったのは 5.1 という報道がある [12]。
  トゥーン調の MMD の絵には EEVEE が向くと考えるが、**この PC の EEVEE を画面なし (`--background`) で動かしたことは無い (未確認)**。
- **MMD Tools の対応範囲**: 拡張機能の最新は 4.5.14 (2026-09-02)、Blender 4.2 LTS 以降 [4]。README は PMD・PMX・VMD・VPD の取り込みと PMX・VMD・VPD の書き出し、
  剛体 (物理) は Blender の限界で MMD と同じにならないこと、IK の違い、MMDBridge を勧めることを書く [2]。ソースを読んだ範囲 (`core/morph.py`、`core/vmd/importer.py`):
  形状キー (頂点モーフ)・カメラ・照明は VMD から取り込む。材質・UV・ボーン・グループのモーフは、スライダー用の形状キーとドライバーで動かす作りで、
  VMD の取り込みはその形状キーの値を書く。**これは読んだ要約から推した物で、動かして確かめていない。**
- **saba**: MIT、OpenGL のビューアーとライブラリ、PMD・PMX・VMD・VPD、Bullet が必須。コミットは 388 個、最後は 2023-09-21 [6]。画面なしの出力 (オフスクリーン) の記述は無い。
  C++ なのでビルドが要り、Python から呼ぶには結び付けを書く。材質モーフ・UV モーフ・IK の記述もページに無い。**自作の numpy より機能が増える根拠が、今は無い。**
- **moderngl / pyrender**: どちらも MIT。moderngl は OpenGL 3.3 の薄い結び付け [9]。pyrender の最新は 0.1.45 (2021-02-18) で、更新が止まっている [10]。
  GL で描くと速くなりうるが、MMD のシェーダー (トゥーン・スフィア・輪郭線・透明の順序) を**自分で書く**ことは numpy と同じで、書く量は減らない。
  Windows の PyInstaller の EXE に GL を入れて、どの PC でも画面なしの文脈が作れるかは未確認。
- **MMD 本体**: 英語版 Wikipedia は 9.32 (2019-12-10) が最新でフリーウェアと書く [13]。本体のコマンドラインでの動画出力と、再配布の条件は、調べたが見つからなかった (未確認)。
  MMDBridge (MIT) は MMD 9.32 のプラグインで、本体を使う [14]。**画面を人が操作する作業になり、「コマンド 1 つで同じ絵」にはならない。**
- **その他**: babylon-mmd (MIT。PMX・VMD・SDEF・トゥーン・Bullet の WASM の物理・カメラの VMD に対応と書く [15]) は、ブラウザーの WebGL の描き手。
  画面なしの Chromium (この PC にある Playwright) から動かす手はあるが、材質モーフ・UV モーフ・輪郭線の記述がページに無く、描いた絵を取り出す仕組みを足すことになる。
  three.js の MMDLoader・Unity・Unreal は調べていない (未確認)。ここでは候補に入れない。

## 5. ライセンスと配り方 (法律の助言ではない。配る前に確かめること)

- **Blender**: ソースの書き出しは GPL-2.0-or-later。この PC の Blender 5.3 の `copyright.txt` は「GPL version 2 or later」、`license/license.md` は
  「Blender 自体は GPL-3.0 or later で出す」と書く (同じ配布物の中の 2 つの表記。読んだ)。依頼文の「GPL-2.0-or-later」は前者に合う。
  どちらにしても、**EXE に混ぜるなら GPL の条件 (配る物のソースを出す、など) が付く**。Blender に含まれる依存は別のライセンスの物がある (`license.md`)。
- **MMD Tools**: GPL-3.0-or-later (manifest と拡張機能のページ [3][4])。
- **PyPI の `bpy`**: ライセンス GPL-3.0、`requires_python ==3.13.*`、最新 5.3.0 (3.13 は今のこのプロジェクトの Python と同じ)。
  Windows 用の cp313 の wheel があるか・大きさは**未確認** (一覧が切れていた。見えた cp311 の 4.5.16 は 326,321,609 バイト) [16]。
  **`import bpy` するプロセスは GPL の対象になりうる。プロジェクトは MIT なので、`bpy` は使わない。**
- **EXE に Blender を同梱する案**: 配る物が約 947 MiB 増え、GPL の義務 (ソースの提供の申し出、ライセンスの同梱) を守る手間が出て、MIT と混ざる。**取らない。**
- **ユーザーの Blender を子プロセスで呼ぶ案**: `blender.exe` を別のプログラムとして起動し、ファイルで受け渡す形。GPL の「別のプログラムの起動」と「出力」は、
  一般に GPL の対象外と説明される (GNU の FAQ の該当の節は、取得が 429 で読めなかった。**未確認。** 配る前に確認する)。
  **ただし Blender の中で動く script (`import bpy` するもの) は、Blender の方針では GPL 互換にする扱い** (拡張機能の登録は GPL-3.0-or-later を要求する [17])。
  なので、Blender に渡す script は `blender_side/` のような別のフォルダーに分け、GPL-3.0-or-later の表記を付ける形にする。MIT の本体とは、ファイルと子プロセスで切り離す。
- **MMD Tools の入れ方**: EXE に入れない。ユーザーが Blender の「拡張機能」から入れるか、ユーザーの同意を得て初回に取得する (このプロジェクトには、AI のモデルを初回に取得する前例がある。README)。
  MMD Tools が同梱する toon01〜10.bmp の著作権・再配布の条件は、同梱の README が URL だけで読めなかった (**未確認**)。**numpy 側には取り込まない。**
- **モデルと踊りの規約**: Alicia の規約は「測定と確認だけ」。どの描き手を選んでも、出来た絵・動画・パックは配らない (今までと同じ)。

## 6. 推奨と段階

**推奨: numpy を既定のまま伸ばし、Blender は「任意の描き手」の候補として、先に測ってから決める。** 理由 (まとめ):

1. EXE に入れて配れる、MIT のまま、依存が増えない。人物 (Block Mode) と同じ姿勢の計算を共有する (同じ踊りが 2 つの経路で同じ動きになる)。
2. 出力の大きさは、予算で 252×142〜482×272 (長い踊り) か、短い動画の 720p〜1080p まで。**4K で細部を競う場面は、この製品では来ない。**
   差が出るのは色・陰・輪郭・表情の側で、numpy の中で足せる (材質モーフ・陰・セルフシャドウ)。
3. Blender + MMD Tools の優位は「材質モーフ・UV モーフ・トゥーンが MMD に近い」可能性だが、**物理と IK は README 自身が MMD と違うと書いている**。
   この PC で動かした証拠が、まだ 1 つも無い (MMD Tools が無い)。証拠なしで乗り換えない。
4. saba・GL・MMD 本体は、numpy より良くなる根拠が見つからない (4 章)。

段階 (TDD。テストを先に書いて、失敗を見てから実装する):

| 段階 | やること | 終わりの確かめ方 | 判断 |
|---|---|---|---|
| **A5-1** numpy の足りない所を 3 つ足す | ① 材質モーフ (色・スペキュラー・エッジの係数。PMX の加算と乗算の式。Alicia の 4 つ)。② 共有トゥーンの陰の改善 (MMD 本体の toon01〜10.bmp は配れないので、式で近づける)。③ セルフシャドウ (光の向きからの深さのマップ。設定で切れる) | 人形のモデルのテスト (材質モーフ 0→1 で色が変わる、セルフシャドウで顎の下が暗くなる、など)。全部のテスト。Alicia の 1 コマの前後の画像 (小さな PNG を `docs/images`) | 10 秒の描く時間が増えた分を測って書く |
| **A5-2** Blender との並べ比べ (測るだけ) | ユーザーの許可を得て、MMD Tools を Blender に入れる (入れる先: 使い捨ての設定フォルダー。本体のインストールは触らない)。同じ姿勢・同じカメラで Alicia の同じ 1 コマ (と、材質モーフ・表情のコマ) を、Blender (EEVEE) と numpy で描き、`docs/images` に小さな PNG を置く。Blender・MMD Tools の版を書く。5.3.0 で動かない場合は 4.2 LTS の携帯版を試す | 画素の差の統計と目で見る比べ。EEVEE の画面なしでの描く時間 (`--background`、同じ PC、同じ 720p) | **ここで「差が見える所が numpy で足せない」なら A5-3 へ。足せるなら止める** |
| **A5-3** (A5-2 で必要と出たときだけ) 任意の描き手 | `--renderer blender`。`blender.exe` を探す順: 設定・`PATH`・Steam のレジストリ (`Uninstall\Steam App 365670` の InstallLocation)・`Program Files\Blender Foundation`。見つからなければ numpy に戻って、理由を表示 (黙って切り替えない)。Blender 側の script は別フォルダー・GPL 表記。姿勢は**こちらの `PosedDance` の骨の行列を渡す**案 (Blender の IK・物理を避けられる。MMD Tools の骨の座標系との対応づけが要る。**設計案で、未確認**) を A5-2 の結果と一緒に判断 | 同じ入力で 2 回描いて同じ絵になるか。Blender の版と MMD Tools の版を `render.json` に残す | 版が合わないときの扱いを決める |
| **A5-4** GL (必要になるまでしない) | 速さが問題になったときだけ、moderngl で numpy と同じ式を GPU に移す | numpy との画素の差 | 今は予定しない |
| 並行 | 実機: 描いた動画の音・メモリ・長く流したとき・スマートフォンとコンソール (PC の外の確認。今までと同じく未確認) | — | — |

## 7. 未確認 (まとめ)

- Blender 5.3.0 で MMD Tools 4.5.14 が動くか。MMD Tools を入れた Blender の描く時間・見た目 (この PC で描画を 1 回も動かしていない)。
- Blender の EEVEE を画面なしで、この PC の GPU (RX 9070 XT) で動かせるか。Cycles の HIP の状態 (調べた報道・release notes だけ)。
- MMD Tools の材質モーフ・UV モーフ・トゥーン・スフィアの見た目が MMD と一致するか。VMD の材質モーフの取り込み (ソースの要約だけで、動かしていない)。
- Blender の物理を、コマを並べて描けるか (仕様の確認なし)。
- GNU の FAQ (「別のプログラムの起動」「出力」)。MMD Tools の同梱のトゥーンの再配布の条件。MMD 本体の再配布の条件とコマンドライン。
- PyPI の `bpy` 5.3.0 の cp313 の Windows の wheel の有無と大きさ。moderngl の PyInstaller の EXE での画面なしの動作。saba・babylon-mmd の画面なしの動作。
- Minecraft の中: 描いた動画の音・メモリ・長く流したとき・スマートフォン・コンソール、MMD の人物の物理とカメラ (実機)。1280×720・1080p の全部のコマのパック。

## 8. CHANGELOG の案 (共有ファイルなので、ここには書かず、結果に添える)

```
### Docs
- MMD の描き手の比較 (docs/research/mmd_renderer_options_2026-11.md): numpy の描き手を既定のまま残し、Blender + MMD Tools は
  ユーザーの Blender を子プロセスで呼ぶ任意の描き手として、測ってから足すか決める。この PC に Blender 5.3.0 (Steam 版) があることを確認
  (A23 の「Blender は無い」を訂正)。MMD Tools は未導入。
```

## 9. 出典 (2026-11-23 に読んだ。読めなかった物はそう書く)

- [1] 自作 numpy: `mvcodec/mmd_render.py`、`DECISIONS.md` A23・A24、`docs/research/mmd_dual_path_design_2026-11.md`、`docs/research/mmd_dual_path_benchmark_2026-11.md`
- [2] MMD Tools の README: https://github.com/MMD-Blender/blender_mmd_tools (raw: https://raw.githubusercontent.com/MMD-Blender/blender_mmd_tools/main/README.md)
- [3] MMD Tools のファイル一覧: https://api.github.com/repos/MMD-Blender/blender_mmd_tools/git/trees/main?recursive=1 、manifest: https://raw.githubusercontent.com/MMD-Blender/blender_mmd_tools/main/mmd_tools/blender_manifest.toml (GPL-3.0-or-later、4.5.14、blender_version_min 4.2.0)
- [4] https://extensions.blender.org/add-ons/mmd-tools/ (4.5.14、2026-09-02、Blender 4.2 LTS 以降、GPL-3.0-or-later)
- [5] https://raw.githubusercontent.com/MMD-Blender/blender_mmd_tools/main/mmd_tools/core/morph.py
- [6] saba: https://github.com/benikabocha/saba (MIT、388 コミット)、最後のコミット: https://api.github.com/repos/benikabocha/saba/commits?per_page=1 (2023-09-21)
- [7] https://raw.githubusercontent.com/MMD-Blender/blender_mmd_tools/main/mmd_tools/core/vmd/importer.py
- [8] Blender 5.3 の manual、コマンドラインからの描画: https://docs.blender.org/manual/en/latest/advanced/command_line/render.html (オプション名の一覧は確認。本文の細部は読み切れていない)
- [9] https://pypi.org/pypi/moderngl/json (5.13.0、MIT、OpenGL 3.3)
- [10] https://pypi.org/pypi/pyrender/json (0.1.45、2021-02-18、MIT)
- [11] https://developer.blender.org/docs/release_notes/4.4/cycles/ (検索結果の要約で確認。ページ本体は読んでいない)
- [12] https://phoronix.com/news/blender-5.1-released (検索結果の要約で確認。ページ本体は読んでいない)
- [13] https://en.wikipedia.org/wiki/MikuMikuDance (検索結果の要約で確認)
- [14] https://github.com/rintrint/mmdbridge (MIT、MMD 9.32)
- [15] https://github.com/noname0310/babylon-mmd (MIT)
- [16] https://pypi.org/pypi/bpy/json (5.3.0、GPL-3.0、`==3.13.*`)
- [17] https://projects.blender.org/infrastructure/extensions-website/issues/236 (拡張機能は GPL-3.0-or-later を要求。検索結果の要約で確認)
- この PC: 2 章の実行結果。Blender の同梱ファイル `copyright.txt`・`license/license.md`
- 読めなかった: https://www.blender.org/about/license/ (403)、https://www.gnu.org/licenses/gpl-faq.html (429、2 回)
