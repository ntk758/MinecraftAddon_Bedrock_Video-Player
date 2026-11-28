# MMD を正式機能にして宣伝する 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Windows 版の MMD の画面で 3 つの見せ方 (水槽・動画に描く・ブロックの立体) を選んで作れるようにし、Minecraft の中で確かめてから「試作」の札を外し、GIF と文で宣伝できる状態にする。

**Architecture:** 「動画に描く」は、作る処理の中で `mvcodec.mmd_video.render_video` に区間だけを描かせ、できた MP4 を普通の動画として `_build_image_pack` に渡す (水槽の人物と同じ画像モードのアドオンに入る)。行の設定 (`gui_mmd.glass_settings`) に見せ方と区間を持たせ、見込みの計算は `gui_mmd` の純粋な関数にする。GIF は録画から ffmpeg で切り出す新しいスクリプト。

**Tech Stack:** Python 3.13・tkinter・numpy・ffmpeg・pytest。

**Spec:** `docs/superpowers/specs/2026-11-28-mmd-official-design.md`

## Global Constraints

- 作業する枝は `feat/mmd-dual-track` (worktree `D:\bvp_work\wt_mmd_dt`)。push・PR・タグ・リリースは利用者がはっきり言ったときだけ。
- 画面の文言は 10 言語 (`locales/*.json`)。新しいキーは全言語に入れる (`tests/test_i18n.py`)。
- 描く大きさは `mobile` (480p)・`standard` (720p)・`high` (1080p) の 3 つだけ画面に出す。既定 `standard`。
- 区間の既定: 始まり 0 秒、長さ 15 秒。
- 見せ方の既定: 水槽だけ (`figure` True・`rendered` False・`block` False)。
- 描いた動画の ID は `<ID>_video`。MAX_ID_LENGTH (64) に収める。
- Tier と優先は画面の今の選択 (`image_tier_key`・`image_priority_key`)。サブパックは使わない。
- 投稿・公開はしない。GIF の元は Minecraft の中の録画 (利用者が録る)。
- テストは PowerShell から `python -m pytest` (PYTHONIOENCODING を外す。`-X utf8` を付けると、関係ない変換のテストが 1 つ落ちる)。

## Review Focus

1. 区間が曲や踊りより長い・始まりが曲の長さを超える → 描ける所までにして知らせる、始まりが超えるなら画面で断る (Task 1・2 にテスト)。
2. 古い設定の行 (見せ方のキーが無い。v6.42.0 で保存した行や、ダブルクリックで開き直した行) → 水槽あり・動画なし・ブロックは前の値 (Task 2 にテスト)。
3. 描いている途中の中止 → 止まり、コマは残り、次は続きから (Task 1・4 にテスト)。
4. 動画だけを選び、水槽もブロックも選ばない行 → ブロックモードは作らず、画像モードの普通の動画だけ (Task 4 にテスト)。
5. 描くのに失敗 (壊れた曲など) → その見せ方だけ外し、水槽の人物のアドオンは出す。完成の画面と遊び方に、外したものを出さない (Task 4 にテスト)。

---

### Task 1: 区間と中止を描く部品に足す

**Files:**
- Modify: `mvcodec/mmd_video.py` (`VideoJob`、`render_video`、`encode`、`job_fingerprint`)
- Modify: `scripts/render_mmd.py` (`--start` を足す)
- Test: `tests/test_mmd_render.py`

**Interfaces:**
- Produces: `VideoJob.start: float = 0.0` (曲と踊りの何秒目から描くか)。`VideoJob.seconds` は区間の長さのまま。
- Produces: `render_video(job: VideoJob, log=print, cancel=None) -> dict`。`cancel` は引数なしで bool を返す関数。真になったら `RenderCancelled(RenderError)` を投げる。描けたコマは作業フォルダーに残す。
- Produces: `class RenderCancelled(RenderError)`。

- [ ] **Step 1: 失敗するテストを書く** (`_job` の既存の助け関数を使う)

```python
@needs_ffmpeg
def test_start_renders_only_the_clip_and_cuts_the_song(tmp_path):
    song = tmp_path / "song.wav"
    _wav(song, 2.0)
    job = _job(tmp_path, audio=str(song), start=1.0, seconds=0.5)
    report = mmd_video.render_video(job, log=lambda *_: None)
    assert report["frames"] == 5 and report["start"] == 1.0
    assert abs(report["probe"]["audio_duration"] - 0.5) < 0.05

@needs_ffmpeg
def test_start_past_the_song_is_refused(tmp_path):
    song = tmp_path / "song.wav"
    _wav(song, 1.0)
    with pytest.raises(mmd_video.RenderError):
        mmd_video.render_video(_job(tmp_path, audio=str(song), start=1.5, seconds=1.0), log=lambda *_: None)

@needs_ffmpeg
def test_clip_longer_than_the_song_stops_at_the_song(tmp_path):
    song = tmp_path / "song.wav"
    _wav(song, 1.0)
    report = mmd_video.render_video(_job(tmp_path, audio=str(song), start=0.5, seconds=3.0), log=lambda *_: None)
    assert report["frames"] == 5

@needs_ffmpeg
def test_cancel_stops_and_keeps_the_frames_for_next_time(tmp_path):
    calls = iter([False, False, True])
    job = _job(tmp_path, seconds=1.0, keep_frames=True)
    with pytest.raises(mmd_video.RenderCancelled):
        mmd_video.render_video(job, log=lambda *_: None, cancel=lambda: next(calls, True))
    kept = list((tmp_path / "doll.frames").glob("frame_*.png"))
    assert 1 <= len(kept) < 10 and not Path(job.output).exists()
    report = mmd_video.render_video(job, log=lambda *_: None)
    assert report["frames_reused"] == len(kept)

def test_start_is_part_of_the_resume_fingerprint(tmp_path):
    a = mmd_video.job_fingerprint(_job(tmp_path, start=0.0))
    b = mmd_video.job_fingerprint(_job(tmp_path, start=2.0))
    assert a != b
```

- [ ] **Step 2: 落ちることを確かめる**

Run: `python -m pytest tests/test_mmd_render.py -k "start or cancel" -q`
Expected: FAIL (`VideoJob` に `start` が無い)

- [ ] **Step 3: 実装する**
  - `start` は `PosedDance` に `seconds=start+長さ` で渡し、コマ i は踊りのコマ `start*fps + i` を使う。曲は `encode` で `-ss start -t 長さ` で切る。
  - 始まりが曲 (曲が無ければ踊り) の長さ以上なら `RenderError`。区間が曲を超えるなら曲の終わりまでにして、ログに出す。
  - `cancel` は、コマを 1 枚受け取るごとと、並べて描く前に確かめる。並べて描くときは `executor.map` をやめて `submit` で出し、中止なら `executor.shutdown(wait=False, cancel_futures=True)` してから `RenderCancelled`。
  - `report["start"]` を入れる。`job_fingerprint` に `start` を入れる。
  - `scripts/render_mmd.py` に `--start` (秒、既定 0)。

- [ ] **Step 4: 通ることを確かめる**

Run: `python -m pytest tests/test_mmd_render.py -q`
Expected: 全部 PASS

- [ ] **Step 5: コミット** `feat(mmd): render a clip of the song and stop on cancel`

---

### Task 2: MMD の行の設定に見せ方と区間を持たせる

**Files:**
- Modify: `gui_mmd.py` (`default_settings`・`validate`・`glass_settings`、新しい関数)
- Test: `tests/test_gui_mmd_show.py` (新規)

**Interfaces:**
- Produces: 設定の新しいキー: `figure: bool`・`rendered: bool`・`block: bool`・`render_preset: str` (`"mobile"|"standard"|"high"`)・`clip_start: float`・`clip_seconds: float`・`edges: bool`・`shadows: bool`・`background: str` (`"#202430"`、`VideoJob.background` の既定と同じ色)。`glass_settings` はこれを全部持つ。
- Produces: `RENDER_CHOICES = ("mobile", "standard", "high")`、`DEFAULT_CLIP_SECONDS = 15.0`。
- Produces: `normalize_show(glass: dict | None) -> dict` (古い行を読む。キーが無ければ `figure` True・`rendered` False・`block` は前の値、無ければ True)。
- Produces: `kind_key(glass: dict | None) -> tuple[str, ...]` (選んだ見せ方の翻訳キーの並び: `"kind.show_figure"`・`"kind.show_video"`・`"kind.show_block"`)。
- Produces: `clip_estimate(clip_seconds: float, preset: str, tier: int, priority: str, figure_detail: str | None) -> dict` (`{"width", "height", "fps", "seconds", "fits_as_rendered": bool, "approximate": True}`)。`image_mode.budget.plan` を `reserved_bytes` 付きで呼ぶ。人物の分は `FIGURE_TEXTURE_MIB` (細かさごとの典型の値)。
- Produces: `FIGURE_TEXTURE_MIB = {"high": 20.0, "max": 59.3, "standard": <Step 3 で測る>}`。high と max は Alicia の実測 (docs/research/mmd_hair_layers_2026-11.md の表、256×2 と 384×2)。
- Produces: `validate` は、見せ方が 1 つも無ければ `"mmd.need_show"`、`clip_start < 0` か `clip_seconds <= 0` なら `"mmd.bad_clip"` を返す。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_defaults_are_the_figure_only_with_a_15_second_clip():
    s = gui_mmd.default_settings()
    assert (s["figure"], s["rendered"], s["block"]) == (True, False, False)
    assert s["render_preset"] == "standard" and (s["clip_start"], s["clip_seconds"]) == (0.0, 15.0)

def test_an_old_row_reads_as_figure_with_its_block_choice():
    assert gui_mmd.normalize_show({"block": False})["figure"] is True
    assert gui_mmd.normalize_show({"block": False})["rendered"] is False
    assert gui_mmd.normalize_show({})["block"] is True and gui_mmd.normalize_show(None)["block"] is True

def test_at_least_one_way_to_show_is_needed(tmp_path):
    s = {**gui_mmd.default_settings(), "pmx": "a.pmx", "motion": "a.vmd", "figure": False}
    assert gui_mmd.validate(s) == "mmd.need_show"
    assert gui_mmd.validate({**s, "rendered": True}) is None
    assert gui_mmd.validate({**s, "rendered": True, "clip_seconds": 0}) == "mmd.bad_clip"

def test_kind_lists_the_chosen_ways():
    assert gui_mmd.kind_key({"figure": True, "rendered": True, "block": False}) == ("kind.show_figure", "kind.show_video")

def test_a_short_clip_fits_as_rendered_and_a_whole_song_does_not():
    short = gui_mmd.clip_estimate(5.0, "standard", 2, "quality", "high")
    assert short["fits_as_rendered"] and (short["width"], short["height"]) == (1280, 720)
    long = gui_mmd.clip_estimate(180.0, "standard", 2, "quality", "high")
    assert not long["fits_as_rendered"] and long["approximate"]

def test_the_figure_uses_part_of_the_budget():
    alone = gui_mmd.clip_estimate(30.0, "standard", 2, "length", None)
    shared = gui_mmd.clip_estimate(30.0, "standard", 2, "length", "max")
    assert shared["width"] * shared["height"] < alone["width"] * alone["height"]
```

- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_gui_mmd_show.py -q` / Expected: FAIL
- [ ] **Step 3: 「細かさ 標準」の人物のテクスチャを測る** — Run: `python scripts/bench_mmd_figure.py --pmx D:/bvp_work/assets/alicia/MMD/Alicia_solid.pmx --motion "D:/bvp_work/assets/alicia/MMD Motion/2分ループステップ1.vmd" --seconds 10 --voxels 256 --texels 1` (`FIGURE_DETAILS["standard"]` は 256×1)。出た texture の MiB を `FIGURE_TEXTURE_MIB["standard"]` に入れ、コメントに測った日と条件を書く (値は作らない)。
- [ ] **Step 4: 実装する** (上の Interfaces どおり。`clip_estimate` の `fits_as_rendered` は、plan の `changed` が空のとき真)
- [ ] **Step 5: 通ることを確かめる** — Run: `python -m pytest tests/test_gui_mmd_show.py tests/test_gui_image_mode.py -q` / Expected: PASS
- [ ] **Step 6: コミット** `feat(gui): MMD rows carry ways to show and a highlight clip`

---

### Task 3: MMD の画面に「見せ方」と区間を出す (10 言語)

**Files:**
- Modify: `gui_mmd.py` (`MmdDialog`)
- Modify: `locales/*.json` (10 言語)
- Modify: `video_player_gui.py` (`_kind_label` は `gui_mmd.kind_key` を使う。`apply_mmd_settings`・`_on_tree_double_click` は `normalize_show` を通す)
- Test: `tests/test_gui_image_mode.py` (既存の `test_mmd_dialog_settings_and_checks` を広げる)、`tests/test_i18n.py` (変更なしで通ること)

**Interfaces:**
- Consumes: Task 2 の全部。
- Produces: 新しい翻訳キー `mmd.show`・`mmd.show_figure`・`mmd.show_video`・`mmd.show_block`・`mmd.render_size`・`mmd.clip_start`・`mmd.clip_seconds`・`mmd.clip_fit`・`mmd.estimate_fits`・`mmd.estimate_shrinks`・`mmd.edges`・`mmd.shadows`・`mmd.background`・`mmd.need_show`・`mmd.bad_clip`・`kind.show_figure`・`kind.show_video`・`kind.show_block`。`mmd.image_always` と `mmd.block` は消す (`kind.mmd_image`・`kind.mmd_both` も)。

- [ ] **Step 1: 失敗するテストを書く** — `test_mmd_dialog_settings_and_checks` に足す: 画面の `settings()` が `figure`・`rendered`・`clip_seconds` を返す。「動画に描く」を外すと区間と大きさの欄が無効になる。「長さを合わせる」(`mmd.clip_fit`) を押すと `clip_seconds` が `clip_estimate` の描いた大きさのまま入る長さ (0.5 秒単位で切り捨て) になる。Tk が無い環境では今の skip のまま。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_gui_image_mode.py -k dialog -q` / Expected: FAIL
- [ ] **Step 3: 実装する** — 「作るもの」の枠を「見せ方」の 3 つのチェックに替え、「動画に描く」の下に大きさ (3 つ)・始まり・長さ・長さを合わせるボタン・見込みの 1 行・輪郭線・影・背景の色 (色を選ぶボタン。`tkinter.colorchooser`)。見込みは、値が変わるたびに `clip_estimate` で書き直す (Tier と優先は親の画面から受け取る)。10 言語の文を足す (日本語と英語を先に書き、ほかの 8 言語は同じ意味で)。
- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest tests/test_gui_image_mode.py tests/test_i18n.py tests/test_gui_options.py -q` / Expected: PASS
- [ ] **Step 5: コミット** `feat(gui): choose how an MMD dance is shown, with a clip estimate`

---

### Task 4: 作る処理で「動画に描く」を作る

**Files:**
- Modify: `video_player_gui.py` (`_build_pack`・`_build_image_pack`、新しいメソッド)
- Test: `tests/test_gui_mmd_rendered.py` (新規。`tests/mmd_fixture.write_doll` と、`tests/test_gui_play_guide.py` のような代わりのオブジェクト)

**Interfaces:**
- Consumes: Task 1 の `VideoJob.start`・`render_video(..., cancel=)`・`RenderCancelled`。Task 2 の `normalize_show`。
- Produces: `PackBuilderApp._render_mmd_clip(self, entry: dict, output: Path, ffmpeg: str) -> Path | None` (出力の隣に `<出力の名前>_<ID>.mp4` を描く。失敗なら理由をログに出して None。中止なら `BuildCancelled`)。
- Produces: `rendered_video_id(video_id: str) -> str` (モジュールの関数。`<ID>_video`、64 文字に収める)。

- [ ] **Step 1: 失敗するテストを書く** (doll と短い曲、`render_preset` は小さく描けるように、テストでは `VideoJob` の大きさを `monkeypatch` で 96x64・10 fps に)
  - `test_rendered_only_row_builds_an_image_addon_with_the_video`: 見せ方が動画だけ → `.mcaddon` の `IMAGE_VIDEOS` に `doll_video` があり、ブロックモードの `frames_doll.js` は無い。隣に `out_doll.mp4` がある。
  - `test_figure_and_video_share_one_image_addon`: 水槽 + 動画 → 同じアドオンに `doll` (glass) と `doll_video`。
  - `test_a_failed_render_keeps_the_figure`: `render_video` を失敗させる → success で、アドオンには `doll` だけ、完成の文と `play_guide_text` に `doll_video` が無い。
  - `test_cancel_during_render_stops_the_build`: `cancel_event` を描いている途中で立てる → 結果は `("cancelled", ...)`、`.mcaddon` は無い。
  - `test_rendered_id_stays_within_the_limit`: `rendered_video_id("a" * 64)` の長さが 64、末尾が `_video`、元の ID と違う。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_gui_mmd_rendered.py -q` / Expected: FAIL
- [ ] **Step 3: 実装する**
  - `_build_pack` のブロックの繰り返しでは、PMX の行は `normalize_show(glass)["block"]` が偽なら今と同じく飛ばす。
  - 画像モードを作る条件に「動画に描く行がある」を足す。`_build_image_pack` の前に、`rendered` の行ごとに `_render_mmd_clip` を呼び、できた MP4 を `{"file_path": mp4, "video_id": rendered_video_id(id)}` の普通の動画の行として渡す (`include_videos` に関係なく入れる)。`figure` が偽の行は人物にしない。
  - `cancel` には `lambda: _cancelled(self)` を渡す。`RenderCancelled` は `BuildCancelled` にする。
  - 失敗は `build.mmd_render_failed` (新しい翻訳キー、10 言語) でログに出し、その行の動画を外す (#197 と同じ。`failures` に入れて完成の文に出す)。
- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest tests/test_gui_mmd_rendered.py tests/test_gui_image_mode.py tests/test_gui_play_guide.py -q` / Expected: PASS (`test_gui_play_guide.py` は fix/gui-play-guide にある。無ければ外す)
- [ ] **Step 5: 全部のテスト** — Run (PowerShell): `python -m pytest -q -p no:cacheprovider` / Expected: 失敗 0
- [ ] **Step 6: コミット** `feat(gui): build a rendered MMD highlight into the image-mode add-on`

---

### Task 5: Minecraft の中で 3 つの見せ方を確かめる (利用者と一緒に)

**Files:**
- Create: `dist/test/` の 3 つのアドオン (コミットしない): Windows 版の画面と同じ道 (`_build_pack`) で、Alicia と 2分ループステップ1 で作る。水槽だけ・動画に描く (720p・15 秒)・ブロックの立体。
- Modify: `docs/research/rendered_mmd_runtime_2026-11.md` (結果の表) と `docs/TESTING.md` (MMD の 3 つのチェックを足す)

**Interfaces:**
- Consumes: Task 4 までの全部。

- [ ] **Step 1: 3 つのアドオンを作り、`scripts/make_texture_probe_pack.py --check` で構造を確かめる** / Expected: 「構造の問題はありません」
- [ ] **Step 2: 利用者に手順を渡す** — 見せ方ごとに setup → 再生 → 最後まで → stop。動画に描く方式は、**再生中にプレイヤーも視点も動かさない 10 秒** を録る (前回は視点が動いて 1 秒あたりのコマを測れなかった)。
- [ ] **Step 3: 届いた録画を `scripts/analyze_recording.py` で解析し、表に書く** (測れなかったものは「未確認」のまま。値を作らない)
- [ ] **Step 4: 正式の基準 (spec の 3 章) を満たすかを、見せ方ごとに表に書く**。満たさないものは札を外さない。
- [ ] **Step 5: コミット** `docs(mmd): in-game checks of the three ways to show MMD`

---

### Task 6: 「試作」の札を外し、README と宣伝の文に MMD を載せる

**Files:**
- Modify: `locales/*.json` (MMD に付いた「試作・experimental」)、`README.md` (冒頭の見出しと 3 つの見せ方、MMD の節、英語の節の `MMD (experimental)`)、`CHANGELOG.md` (Unreleased)、`docs/IMAGE_MODE.md`
- Modify (コミットしない。`.git/info/exclude` で外れている): `promo/01_posts.md`・`promo/02_article_qiita_zenn.md`・`promo/03_mcpedl_planetminecraft.md`・`promo/curseforge/`・`promo/crafterscolony/article_ja.md`
- Test: `tests/test_docs_consistency.py` (変更なしで通ること)

**Interfaces:**
- Consumes: Task 5 の表で基準を満たした見せ方だけ。

- [ ] **Step 1: 札を外す** — Task 5 で基準を満たした見せ方だけ。画像モード全体の「試作」の札は残す (spec の 3 章)。
- [ ] **Step 2: README の冒頭** — 最初の画面に「MMD のモデルが統合版で踊る」の見出しと、3 つの見せ方の GIF (Task 7 の横 16:9 を `docs/images/mmd_show_*.gif` に入れる。まだ無ければ、Task 7 の後にこのステップをやる)。分かっている限界 (動画は見せ場だけ・作る時間・スマートフォンは未確認) を同じ節に書く。
- [ ] **Step 3: 宣伝の文** — 各ファイルに MMD の段落を足す。文は humanizer の決まりで整える (中身は変えない)。
- [ ] **Step 4: 確かめる** — Run: `python -m pytest tests/test_docs_consistency.py tests/test_i18n.py -q` / Expected: PASS
- [ ] **Step 5: コミット** (リポジトリに入るものだけ) `docs: MMD is an official feature, shown three ways`

---

### Task 7: 録画から宣伝の GIF を作る

**Files:**
- Create: `scripts/make_promo_gif.py`
- Test: `tests/test_make_promo_gif.py`
- 出力 (コミットしない): `D:\MinecraftAddon_Bedrock_Video-Player\promo\gifs\mmd_<見せ方>_16x9.gif`・`_9x16.gif`・`mmd_three_ways_16x9.gif`。README 用の小さい版だけ `docs/images/` にコミット。

**Interfaces:**
- Produces: `python scripts/make_promo_gif.py <録画> --start 秒 --seconds 秒 --aspect 16:9|9:16 [--crop x,y,w,h] [--width 640] [--fps 15] [--max-mb 10] -o out.gif`。大きさが `--max-mb` を超えたら、fps → 幅の順に下げて作り直し、最後の設定を出す。
- Produces: `--stack a.gif b.gif c.gif -o three.gif` (同じ長さ・高さに合わせて横に並べる)。

- [ ] **Step 1: 失敗するテストを書く** (ffmpeg の合成映像で)
  - `test_cuts_the_clip_with_the_aspect`: 1280x720 の 3 秒の映像から `--start 1 --seconds 1 --aspect 9:16` → GIF の幅:高さが 9:16 (±1 画素)、コマ数が fps × 1。
  - `test_shrinks_to_fit_the_size_limit`: `--max-mb 0.05` → 0.05 MB 以下、ログに下げた設定。
  - `test_stack_puts_three_side_by_side`: 3 つの GIF → 幅が 3 つの和、高さが同じ。
- [ ] **Step 2: 落ちることを確かめる** — Run: `python -m pytest tests/test_make_promo_gif.py -q` / Expected: FAIL
- [ ] **Step 3: 実装する** — ffmpeg の `palettegen` (stats_mode=diff) → `paletteuse` (dither=bayer)。縦にするときは `--crop` が無ければ真ん中を切る。
- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest tests/test_make_promo_gif.py -q` / Expected: PASS
- [ ] **Step 5: コミット** `feat(promo): make promo GIFs from in-game recordings`
- [ ] **Step 6: 利用者の録画から GIF を作る** — Task 5 の録画の見せ場 (見せ方ごとに 5〜10 秒) を、利用者に秒を確かめてから切り出す。できた GIF を SendUserFile で見せる。

---

## 順番

Task 1 → 2 → 3 → 4 は順に (前の名前を使う)。Task 7 の Step 1〜5 は Task 1〜4 と関係なく、いつでもできる。Task 5 は Task 4 の後で、利用者の録画を待つ。Task 6 は Task 5 と Task 7 の後。
