# MMD をすべて見せる showcase の実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** リリースの `showcase.mcaddon` を、今のブロックの動画 + MMD の 3 つの見せ方 (水槽の人物・動画に描く・ブロックの立体) の 1 ファイルにし、実機で機能ごとの GIF と CurseForge の説明を作る。

**Architecture:** ブロックのパック (BP/・RP/) と画像モードのパック (BP_image/・RP_image/) を、既にある `convert_image_mode.combine_addons` で 1 つの zip にする。
`scripts/make_mmd_showcase.py` が前の showcase と手元の素材から作り、`scripts/repack_addon.py` がまとめたファイルの両方のパックを今の版にする。
リリースのワークフローは、専用の pre-release `showcase-source` の添付 (無ければ前のリリース) から作り直す。

**Tech Stack:** Python 3.12 (pytest)、`pack_builder.build_addon`、`convert_image_mode`、`mvcodec.mmd`・`mvcodec.mmd_video`・`mvcodec.bvh`、GitHub Actions、ffmpeg (`gdigrab`・palettegen)、computer use。

**Spec:** `docs/superpowers/specs/2026-12-01-mmd-showcase-design.md`

## Global Constraints

- 元の PMX・VMD (配布物の) をアドオンに入れない。入れるのは変換したものだけ。
- CMU のクレジット: `The data used in this project was obtained from mocap.cs.cmu.edu.`
- 画像モードのパックのフォルダは `BP_image/`・`RP_image/` (`convert_image_mode.COMBINED_FOLDERS`)。
- ブロックのパックは前の showcase と同じパック名・名前空間 (UUID を変えず、上書きで更新できる)。画像モードの名前空間は `<ブロックの名前空間>_img`。
- 合計の大きさの目安は 50 MB 以内 (超えたら描く秒数か解像度を下げる)。
- 試しの出力は作らない。作るのは本物の showcase と実機で撮った GIF だけ。
- push・PR・マージ・タグ・`showcase-source` の作成・CurseForge への掲載は、あなたの許可の後。
- 実機・GIF は実機で撮ったものだけ (モックの画面・作り物を使わない)。

## Review Focus

1. 前の showcase がまとめたファイル (BP_image/ あり) のとき、次の版の repack が画像モードのデータ (シート・人物・音・サブパック) を 1 バイトも変えないこと。
2. 画像モードの RP の manifest の `subpacks` が、repack の後も残ること (消えると Tier を選べず、大きいテクスチャで落ちる端末が出る)。
3. ブロックの repack で `BP/credits.txt` が消えないこと (`build_addon` は知らないファイルを捨てる)。
4. `showcase-source` が無いとき、リリースのワークフローが今まで通り前のリリースから作ること。
5. まとめたファイルの画像モードの部分を、`pack_check` が BP_image/ の名前のままで正しく見ること (BP/ と取り違えない)。

---

### Task 1: まとめたファイルの repack (画像モードの部分を今の版に)

**Files:**
- Modify: `convert_image_mode.py` (新しい関数 `refresh_image_files`)
- Modify: `scripts/repack_addon.py` (`repack` がまとめたファイルを扱う、`BP/credits.txt` を残す)
- Test: `tests/test_release_tools.py`

**Interfaces:**
- Produces: `convert_image_mode.refresh_image_files(files: dict[str, bytes]) -> dict[str, bytes]` — 画像モードのパック (BP/・RP/ の名前) の、スクリプト (`image_main.js`・`film_shots.js`)・manifest (今の版。UUID・名前空間・パック名・`subpacks` はそのまま)・`RP/texts` の翻訳だけを今のものにし、ほかは同じ bytes で返す。
- Produces: `repack_addon.repack(source, output, pack_name=None)` — `BP_image/` があれば、その部分を `refresh_image_files` に通して `BP_image/`・`RP_image/` に戻し、ブロックの部分とまとめる。`BP/credits.txt`・`BP_image/credits.txt` は残す。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_repack_refreshes_both_packs_of_a_combined_addon(tmp_path):
    old = make_combined_addon(tmp_path, version_text="6.0.0")   # テストの中で作る: ブロック 1 本 + 画像モード 1 本 (サブパック付き) + credits.txt
    out = tmp_path / "new.mcaddon"
    repack_addon.repack(old, out)
    before, after = read(old), read(out)
    assert after["BP_image/scripts/image_main.js"] == current_image_main_js()
    assert json.loads(after["BP_image/manifest.json"])["header"]["version"] == list(pack_metadata.PACK_VERSION)
    assert json.loads(after["RP_image/manifest.json"])["subpacks"] == json.loads(before["RP_image/manifest.json"])["subpacks"]
    data = [n for n in before if n.startswith("RP_image/") and ("textures/" in n or "sounds/" in n or "subpacks/" in n)]
    assert data and all(after[n] == before[n] for n in data)
    assert after["BP/credits.txt"] == before["BP/credits.txt"] and after["BP_image/credits.txt"] == before["BP_image/credits.txt"]
    assert json.loads(after["BP_image/manifest.json"])["header"]["uuid"] == json.loads(before["BP_image/manifest.json"])["header"]["uuid"]

def test_repack_of_a_block_only_addon_is_unchanged_in_shape(tmp_path):
    # 今までのサンプル (BP_image/ なし) は、今まで通りブロックのパックだけになる
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python -X utf8 -m pytest -q tests/test_release_tools.py -k repack` / Expected: 1 つ目が FAIL (`BP_image/` が出力に無い)。
- [ ] **Step 3: `refresh_image_files` と `repack` を実装する** — manifest は `manifests(namespace, pack_name)` で作り直し、前の `subpacks` を RP に戻す。パック名は前の BP の manifest の名前から版を除いたもの。
- [ ] **Step 4: 通ることを確かめる** — Run: 同じ / Expected: PASS。続けて `tests/test_release_tools.py tests/test_gui_image_mode.py tests/test_audit_fixes.py` が通る。
- [ ] **Step 5: コミット** — `feat(release): repack both packs of a combined showcase`

### Task 2: まとめたファイルの画像モードの部分を確かめる CLI

**Files:**
- Modify: `image_mode/pack_check.py` (`image_part(files) -> dict`・`main(argv) -> int`)
- Test: `tests/test_pack_check.py`

**Interfaces:**
- Produces: `pack_check.image_part(files: dict[str, bytes]) -> dict[str, bytes]` — `BP_image/`・`RP_image/` を `BP/`・`RP/` の名前にした画像モードの部分 (まとめていないファイルはそのまま)。
- Produces: `python -m image_mode.pack_check <addon>...` — 画像モードの部分があれば `check_files` を通し、問題があれば 1 行ずつ出して 1 で終わる。画像モードの部分が無いファイルは「画像モードなし」と出して 0。

- [ ] **Step 1: 失敗するテストを書く** — `test_a_combined_addon_is_checked_by_its_image_part` (まとめたファイルで 0、`RP_image/` のテクスチャを 1 つ消すと 1 で、消したファイルの名前が出る)、`test_a_block_only_addon_has_no_image_part` (0)。
- [ ] **Step 2: 失敗を確かめる** — Expected: `image_part` が無いので FAIL。
- [ ] **Step 3: 実装する。**
- [ ] **Step 4: 通ることを確かめる** — Run: `python -X utf8 -m pytest -q tests/test_pack_check.py` / Expected: PASS。
- [ ] **Step 5: コミット** — `feat(image-mode): check the image part of a combined addon`

### Task 3: オールインワンの showcase を作るスクリプト

**Files:**
- Modify: `scripts/make_mmd_showcase.py`
- Test: `tests/test_mmd_showcase.py` (新規)

**Interfaces:**
- Consumes: `repack_addon.videos_of`・`namespace_of`・`pack_name_of` (前の showcase のブロックのパック)、`convert_image_mode.combine_addons`、`mvcodec.mmd.mmd_to_vox`、`mvcodec.mmd_video.render_video`、`convert_image_mode.build(args, figures=...)`。
- Produces: `make_mmd_showcase.build_showcase(base: Path, pmx: Path, motion: Path, output: Path, *, seconds: float, render_preset: str, clip_seconds: float, detail: str, physics: str, block_height: int, log=print) -> dict` — 戻り値は `{"bytes": int, "block_ids": [...], "image_ids": [...]}`。
  - ブロックのパック: `base` の動画 + `mmd_block` (同じダンスの .vox を `convert.py` でブロックモードにしたもの)。パック名・名前空間は `base` と同じ。
  - 画像モードのパック (名前空間 `<base の名前空間>_img`): `mmd_figure` (水槽の人物・表情・物理・カメラの VMD) + `mmd_video` (描いた MP4)。
  - `BP/credits.txt`・`BP_image/credits.txt` に CMU とニコニ立体ちゃんのクレジット。
  - 題名は見せ方が分かる名前 (例: `MMD: Glass case figure`・`MMD: Rendered video`・`MMD: Block figure`)。
- CLI: 今の引数に `--base <前の showcase>` を足す。`--base` があればオールインワン、無ければ今まで通り (画像モードだけ)。

- [ ] **Step 1: 失敗するテストを書く** (`tests/mmd_fixture.write_doll` の人形と、テストの中で作る小さなブロックの showcase を使う。ffmpeg が無ければ skip)

```python
@needs_ffmpeg
def test_build_showcase_makes_one_addon_with_every_mmd_show(tmp_path, monkeypatch):
    monkeypatch.setitem(mmd_video.RENDER_PRESETS, "mobile", (96, 64, 10))
    base = small_block_showcase(tmp_path)          # 動画 1 本 "demo"
    pmx, vmd = write_doll(tmp_path, KEYS)
    out = tmp_path / "showcase.mcaddon"
    result = make_mmd_showcase.build_showcase(base, pmx, vmd, out, seconds=1.0, render_preset="mobile",
                                              clip_seconds=1.0, detail="low", physics="off", block_height=16)
    files = read(out)
    assert result["block_ids"] == ["demo", "mmd_block"] and set(result["image_ids"]) == {"mmd_figure", "mmd_video"}
    assert not any(n.lower().endswith((".pmx", ".vmd", ".bvh")) for n in files)
    assert "mocap.cs.cmu.edu" in files["BP/credits.txt"].decode() and "mocap.cs.cmu.edu" in files["BP_image/credits.txt"].decode()
    assert pack_check.check_files(pack_check.image_part(files)) == []
    assert json.loads(files["BP/manifest.json"])["header"]["uuid"] == json.loads(read(base)["BP/manifest.json"])["header"]["uuid"]
```

- [ ] **Step 2: 失敗を確かめる** — Expected: `build_showcase` が無いので FAIL。
- [ ] **Step 3: 実装する** — ブロックの .vox は `mmd_to_vox` で作り、`convert.py` (ブロックモード、立体) で frames にして `pack_builder.build_addon` に `base` の動画と一緒に渡す。画像モードは `render_video` で MP4 を描き、`convert_image_mode.build` に MP4 と人物 (`figures`) を渡す。2 つを `combine_addons` でまとめ、credits.txt を足す。
- [ ] **Step 4: 通ることを確かめる** — Run: `python -X utf8 -m pytest -q tests/test_mmd_showcase.py` / Expected: PASS。
- [ ] **Step 5: まとめた出力の repack も通ることを確かめるテストを足す** — `test_the_showcase_survives_a_repack`: `build_showcase` の出力を `repack` に通し、Task 1 と同じ「データが同じ・スクリプトが今の版」を確かめる。
- [ ] **Step 6: コミット** — `feat(showcase): build the all-in-one MMD showcase`

### Task 4: リリースのワークフロー

**Files:**
- Modify: `.github/workflows/release.yml`、`docs/RELEASING.md`
- Test: `tests/test_release_tools.py`

**Interfaces:**
- release.yml の samples のジョブ: showcase は `gh release download showcase-source -p "*showcase*.mcaddon"` を先に試し、無ければ前のリリースの showcase。repack の後に `python -m image_mode.pack_check out/*.mcaddon` を走らせる (失敗したらリリースを止める。`shell: bash`)。

- [ ] **Step 1: 失敗するテストを書く** — `test_release_prefers_the_showcase_source`: release.yml の文に `showcase-source` と、それが無いときの前のリリースへの戻り道、`image_mode.pack_check` の行があること (今のテストの書き方に合わせる)。
- [ ] **Step 2: 失敗を確かめる。**
- [ ] **Step 3: release.yml と RELEASING.md (showcase の元を作り直す手順: `make_mmd_showcase.py --base` → `showcase-source` に上げる) を直す。**
- [ ] **Step 4: 通ることを確かめる** — Run: `python -X utf8 -m pytest -q tests/test_release_tools.py` / Expected: PASS。
- [ ] **Step 5: コミット** — `ci(release): rebuild the showcase from showcase-source and check its image part`

### Task 5: 本物の showcase を作る (手元)

**Files:** 出力 `D:\bvp_work\showcase\BlockVideoPlayer-showcase-source.mcaddon` (リポジトリには入れない)

- [ ] **Step 1: 前のリリース (v6.43.1) の showcase を落とす** — 落とす前に、ファイル名・取り出し元・大きさ (約 1.1 MB) を伝えて許可を取る。
- [ ] **Step 2: 作る** — Run: `python scripts/make_mmd_showcase.py --base <前の showcase> --pmx D:\bvp_work\assets\Alicia\...\Alicia_solid.pmx --bvh D:\bvp_work\assets\cmu\94_05.bvh -o D:\bvp_work\showcase\BlockVideoPlayer-showcase-source.mcaddon` (設定は大きさの目安に合わせて決める)。
- [ ] **Step 3: 確かめる** — 大きさ (50 MB 以内)、`python scripts/play_addon_mock.py <出力>` (ブロックの全動画が最後まで)、`python -m image_mode.pack_check <出力>` (問題 0)、repack を通しても同じ結果。結果の数字をそのまま記録する。

### Task 6: 実機のテストと GIF

**Files:** 出力 `D:\bvp_work\showcase_media\` (MP4 と GIF。リポジトリには入れない)

- [ ] **Step 1: Minecraft を閉じた状態で、開発用のパックのフォルダに showcase の 4 つのパックを入れ、テスト用のワールドで BP を 2 つ有効にする。**
- [ ] **Step 2: 機能ごとに再生して確かめる** (設計の 5.3 の 9 つ)。見つけた不具合は、systematic-debugging → TDD で直し、Task 5 から作り直す。
- [ ] **Step 3: 撮る** — computer use でコマンドを打って視点を合わせ、HUD を隠し (F1)、`ffmpeg -f gdigrab -framerate 30 -i title=Minecraft ...` でウィンドウを録画する。MP4 は GPU (h264_amf) で書く。
- [ ] **Step 4: GIF にする** — 機能ごとに 5〜10 秒・横 720 前後、`palettegen`・`paletteuse`。大きさを測って記録する。
- [ ] **Step 5: GIF を見せる** (SendUserFile)。撮り直しが要るものは撮り直す。

### Task 7: CurseForge の説明と文書

**Files:**
- Create: `docs/curseforge/showcase.md` (機能ごとの見出し + GIF のファイル名 + 短い説明、クレジット、パックの有効化とコマンドの案内、大きさ)
- Modify: `CHANGELOG.md` (未リリース)、`README.md` (showcase の説明)、`docs/TESTING.md` (実機で確かめたこと)

- [ ] **Step 1: 書く** (humanizer スキルで読みやすくする。中身は変えない)。
- [ ] **Step 2: `python -X utf8 -m pytest -q` の全体が通ることを確かめる。**
- [ ] **Step 3: コミット** — `docs: CurseForge showcase page and the all-in-one showcase`

### 最後に

- 最終のレビュー (opus 1 回)、`superpowers:finishing-a-development-branch`。
- push・PR・マージ・`showcase-source` の作成・リリース・CurseForge への掲載は、それぞれあなたの許可の後。

## 設計との違い (ルーリング)

- Ruling: 設計 5.1 の「アドオンの中の案内で、最初に打つコマンドを見せ方ごとに出す」は、スクリプトを変えずに、見せ方が分かる題名 (`MMD: …`) と今の `setup`・`list` の表示で満たし、くわしい案内は CurseForge の説明に書く — ゲームの中の動き (スクリプト) を変えると実機の確かめ直しが広がるため — 違ったら、Task 3 の後にスクリプトの案内を足す小さな作業が増える。
- Ruling: クレジットはパックのフォルダの中の `credits.txt` に書く (manifest の説明は全部のアドオンで共通の関数が作るので変えない) — 違ったら、manifest の説明に足す。
