# Windows 版に FFmpeg を同梱する — 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `build_standalone.py` が gyan.dev の FFmpeg 9.1 essentials を取ってきて sha256 を確かめ、`ffmpeg.exe` とライセンスの案内を EXE の隣に置く。リリースには FFmpeg 本体のソースを添付する。

**Architecture:** 版・URL・sha256 と、取得・展開・案内の処理は新しいモジュール `ffmpeg_bundle.py` (直下) にまとめる。`build_standalone.py` は PyInstaller の前に zip を用意し (早く失敗する)、後で `dist/BlockVideoPlayer/` に展開する。`release.yml` は同梱の FFmpeg で動画 1 本の変換を確かめ、`python ffmpeg_bundle.py source` でソースを取ってきて添付する。アプリの FFmpeg の探し方は変えない。

**Tech Stack:** Python 3.12 標準ライブラリ (`urllib.request`・`hashlib`・`zipfile`・`argparse`)、PyInstaller、GitHub Actions (pwsh / bash)、pytest。

**Spec:** `docs/superpowers/specs/2026-12-02-bundled-ffmpeg-design.md`

## Global Constraints

- 作業はワークツリー `D:\bvp_work\wt_ffmpeg`、ブランチ `feat/bundled-ffmpeg`。push・PR・マージ・タグはユーザーの許可なしにしない。
- テストは `python -m pytest -q -p no:cacheprovider` (`-X utf8` を付けない)。テストはネットに出ない。
- 追加のライブラリは入れない (標準ライブラリだけ)。
- 固定値: `VERSION = "9.1"`、zip `ffmpeg-9.1-essentials_build.zip`、`https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip`、sha256 `b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd`、サイズ 119467219、ソース `https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz`、FFmpeg のコミット `74e4393595`。
- EXE の隣に置くもの: `ffmpeg.exe` と `ffmpeg-license/` (`LICENSE`・`README.txt`・`NOTICE.txt`)。`_internal` には入れない。`ffprobe.exe`・`ffplay.exe` は入れない。
- 取得・検証に失敗したらビルドは失敗 (黙って FFmpeg 無しにしない)。逃げ道は `--ffmpeg-zip PATH` と `--no-ffmpeg` だけ。
- NOTICE は「GPL を完全に満たしている」と書かない。外部ライブラリのソースは Issue (`https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/issues`) で連絡すれば提供すると書く。
- GUI の文言 (locales の 10 言語) と `get_ffmpeg_path()`・`ffmpeg_found()` は変えない。
- コードのコメント・メッセージ・文書は、既存のファイルと同じく日本語中心 (NOTICE は英語と日本語)。
- CHANGELOG は先頭に `## 未リリース` を作って書く (v6.44.0 の次)。

## Review Focus

1. 取得が途中で切れた → 次のビルドで壊れた zip を使わない (`.part` も `dest` も残らない)。→ Task 1 `test_download_interrupted_leaves_nothing`
2. キャッシュの zip が壊れている・別の版 → 取り直す。`--ffmpeg-zip` に別の版を渡した → 期待した sha256 と版を言って止まる。→ Task 1 `test_download_replaces_a_bad_cache`、Task 1 `test_fetch_build_rejects_a_wrong_local_zip`
3. ネットに出られない (URLError) → ビルドは 1 で終わり、`--ffmpeg-zip`・`--no-ffmpeg` を案内する (PyInstaller は動かさない)。→ Task 2 `test_build_fails_before_pyinstaller_when_ffmpeg_cannot_be_fetched`
4. ビルドを 2 回続けて動かす (前の `ffmpeg-license/` が残っている) → 上書きできる。→ Task 1 `test_install_twice_overwrites`
5. 置いた場所と、アプリが探す場所がずれる (将来どちらかを変えたとき) → EXE の隣の ffmpeg.exe を GUI も変換モードも見つける。→ Task 2 `test_the_app_finds_ffmpeg_next_to_the_exe`

---

### Task 1: `ffmpeg_bundle.py` — 固定値・取得・展開・案内・ソースのコマンド

**Files:**
- Create: `ffmpeg_bundle.py`
- Test: `tests/test_ffmpeg_bundle.py`

**Interfaces:**
- Produces:
  - 定数 `VERSION: str`、`BUILD_NAME`、`BUILD_URL`、`BUILD_SHA256`、`BUILD_SIZE: int`、`SOURCE_NAME`、`SOURCE_URL`、`SOURCE_SHA256`、`FFMPEG_COMMIT`、`LICENSE_DIR = "ffmpeg-license"`、`ISSUES_URL`
  - `class BundleError(Exception)`
  - `sha256_file(path: Path) -> str`
  - `_urlopen(url: str)` — `urllib.request.urlopen(Request(url, headers={"User-Agent": "block-video-player-build"}), timeout=120)` を返すだけ (テストはこれを差し替える)
  - `download(url: str, dest: Path, sha256: str) -> Path` — `dest` があり sha256 が合えば取りに行かない。合わなければ取り直す。`dest` と同じフォルダの `<名前>.part` に 1 MiB ずつ書き、合えば `os.replace`、合わなければ `.part` を消して `BundleError` (期待値と実際の値を入れる)。途中の例外でも `.part` を消して投げ直す。
  - `fetch_build(cache_dir: Path, zip_path: Path | None = None) -> Path` — `zip_path` があれば sha256 だけ確かめて返す (違えば `BundleError`、メッセージに `VERSION` と `BUILD_NAME`)、無ければ `download(BUILD_URL, cache_dir / BUILD_NAME, BUILD_SHA256)`
  - `install(zip_path: Path, dist_dir: Path) -> Path` — zip から決めた 3 つだけを書き (`dist_dir/ffmpeg.exe`、`dist_dir/ffmpeg-license/LICENSE`・`README.txt`)、`write_notice(dist_dir)` を呼び、`ffmpeg.exe` のパスを返す。zip の中の名前は、`/` で区切った最後の部分で選ぶ: `bin/ffmpeg.exe` で終わるもの、深さ 2 以下の `LICENSE`・`README.txt` (いちばん浅いもの)。書き先はこちらで決めた名前なので、zip の中の `..` は書き先に影響しない。見つからなければ `BundleError`。
  - `write_notice(dist_dir: Path) -> Path` — `dist_dir/ffmpeg-license/NOTICE.txt` (UTF-8)
  - `fetch_source(out_dir: Path) -> Path` — `download(SOURCE_URL, out_dir / SOURCE_NAME, SOURCE_SHA256)`
  - `main(argv: list[str] | None = None) -> int` — `source <dir>` で `fetch_source`。`BundleError`・`OSError` は `error: …` を stderr に出して 1

- [ ] **Step 1: ソースの sha256 を決める** (ユーザーが許可したダウンロード)
  `https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz` と `.asc` をスクラッチパッドに落とし、`gpg --verify` で署名を確かめる (鍵は FFmpeg の release signing key。`gpg --keyserver hkps://keys.openpgp.org --recv-keys` で、`.asc` が示す鍵 ID を取る)。`sha256sum` の値を `SOURCE_SHA256` にする。署名が確かめられなければ止めてユーザーに言う。

- [ ] **Step 2: 失敗するテストを書く** (`tests/test_ffmpeg_bundle.py`)
  テストの中で偽の essentials zip を作る関数 `make_zip(path, top="ffmpeg-9.1-essentials_build", extra=())` (`{top}/bin/ffmpeg.exe` = `b"exe"`、`{top}/bin/ffprobe.exe`、`{top}/LICENSE` = `b"GPL v3 text"`、`{top}/README.txt` = `b"--enable-libx264"`)。`_urlopen` は `io.BytesIO` を返す偽物に差し替える。
  - `test_pinned_values`: `VERSION == "9.1"`、`BUILD_SHA256 == "b9bbbb3a…58fd"`、`BUILD_SIZE == 119467219`、`BUILD_URL`・`SOURCE_URL` が `https://` で始まり `VERSION` を含む、`re.fullmatch(r"[0-9a-f]{64}", SOURCE_SHA256)`、`BUILD_NAME == f"ffmpeg-{VERSION}-essentials_build.zip"`、`SOURCE_NAME == f"ffmpeg-{VERSION}.tar.xz"`
  - `test_download_checks_the_hash`: 中身 `b"data"` と正しい sha256 → `dest` の中身が `b"data"`、`.part` が無い
  - `test_download_rejects_a_wrong_hash`: 違う sha256 → `BundleError` (メッセージに期待値と実際の値)、`dest`・`.part` が無い
  - `test_download_interrupted_leaves_nothing`: `read` の 2 回目で `OSError` を投げる偽物 → `OSError`、`dest`・`.part` が無い
  - `test_download_uses_a_good_cache`: `dest` に正しい中身 → `_urlopen` が呼ばれない
  - `test_download_replaces_a_bad_cache`: `dest` に違う中身 → 取り直して正しい中身になる
  - `test_fetch_build_rejects_a_wrong_local_zip`: `BUILD_SHA256` を偽 zip の値に差し替えずに `fetch_build(tmp, zip_path=偽zip)` → `BundleError`、メッセージに `"9.1"` と `BUILD_NAME`
  - `test_install_places_the_files`: 1 段目のフォルダ名が `"other-name"` の zip → `dist/ffmpeg.exe == b"exe"`、`dist/ffmpeg-license/LICENSE`・`README.txt`・`NOTICE.txt` がある、`ffprobe.exe` は無い
  - `test_install_needs_ffmpeg_and_license`: `bin/ffmpeg.exe` が無い zip、`LICENSE` が無い zip → それぞれ `BundleError`
  - `test_install_ignores_traversal_names`: `extra=[("../evil.txt", b"x"), ("ffmpeg-9.1-essentials_build/../../evil.exe", b"x")]` → `tmp_path` の下に `evil*` ができない
  - `test_install_twice_overwrites`: 2 回 `install` しても例外にならず、中身は 2 回目の zip のもの
  - `test_notice_text`: NOTICE に `"FFmpeg 9.1"`、`"GPL"`、`SOURCE_NAME`、`SOURCE_URL`、`BUILD_URL`、`BUILD_SHA256`、`FFMPEG_COMMIT`、`ISSUES_URL`、`"MIT"` が入り、`"fully compl"` を含まない
  - `test_source_command`: `fetch_source` を差し替えて `main(["source", str(tmp)]) == 0`。sha256 が違う偽の取得では `main([...]) == 1`

- [ ] **Step 3: 失敗を確かめる**
  Run: `python -m pytest -q -p no:cacheprovider tests/test_ffmpeg_bundle.py`
  Expected: FAIL (`ModuleNotFoundError: No module named 'ffmpeg_bundle'`)

- [ ] **Step 4: `ffmpeg_bundle.py` を書く** (上の Interfaces のとおり。モジュールの説明に、版を上げるときに直す定数と手順を書く。`scripts/fetch_pyodide.py` の書き方に合わせる)
  NOTICE の中身 (英語の後に日本語。両方で同じことを言う):
  - This folder's `ffmpeg.exe` is FFmpeg {VERSION} (Windows "release essentials" build by gyan.dev), licensed under the GNU GPL version 3 (`LICENSE`). Downloaded from {BUILD_URL} (SHA-256 {BUILD_SHA256}).
  - FFmpeg source: `{SOURCE_NAME}` attached to the same GitHub release as this zip, and {SOURCE_URL} (FFmpeg commit {FFMPEG_COMMIT}).
  - The build includes external libraries (x264, x265, libvorbis and others); their versions and configuration are in `README.txt`, see https://www.gyan.dev/ffmpeg/builds/. If you need the source of any of them, ask at {ISSUES_URL} and we will provide it.
  - Block & Image Video Player itself is MIT licensed; it runs FFmpeg as a separate program.

- [ ] **Step 5: 通ることを確かめる**
  Run: `python -m pytest -q -p no:cacheprovider tests/test_ffmpeg_bundle.py`
  Expected: 全部 PASS

- [ ] **Step 6: 本物の zip で確かめる** (ユーザーが許可したダウンロード、119 MB)
  `python -c "import ffmpeg_bundle as b; from pathlib import Path; z=b.fetch_build(Path('build/ffmpeg-cache')); print(b.install(z, Path(r'<スクラッチパッド>/ffmpeg_check')))"` の後、出力の `ffmpeg.exe -version` が `ffmpeg version 9.1` で `--enable-libx264`・`--enable-libvorbis`・`--enable-amf` を含むこと、`ffmpeg-license/LICENSE` が GPL の全文であることを見る。合わなければ `install` の選び方を直し、その形をテストの `make_zip` にも入れる。

- [ ] **Step 7: コミット**
  `git add ffmpeg_bundle.py tests/test_ffmpeg_bundle.py` → `feat: pin and fetch the FFmpeg 9.1 build for the Windows edition`

### Task 2: `build_standalone.py` — FFmpeg を EXE の隣に置く・オプション

**Files:**
- Modify: `build_standalone.py` (`build_standalone_exe` と `if __name__ == "__main__"`)
- Test: `tests/test_exe_bundle.py` (追記)

**Interfaces:**
- Consumes: `ffmpeg_bundle.fetch_build(cache_dir, zip_path=None) -> Path`、`ffmpeg_bundle.install(zip_path, dist_dir) -> Path`、`ffmpeg_bundle.BundleError`、`ffmpeg_bundle.VERSION`
- Produces:
  - `FFMPEG_CACHE = APP_DIR / "build" / "ffmpeg-cache"`、`DIST_DIR = APP_DIR / "dist" / "BlockVideoPlayer"`
  - `build_standalone_exe(bundle_ffmpeg: bool = True, ffmpeg_zip: Path | None = None) -> None` — `bundle_ffmpeg` なら PyInstaller の**前**に `fetch_build(FFMPEG_CACHE, ffmpeg_zip)`、PyInstaller の後に `install(zip, DIST_DIR)`。失敗の例外 (`BundleError`・`OSError`) はそのまま上げる
  - `main(argv: list[str] | None = None) -> int` — argparse: `--ffmpeg-zip PATH`、`--no-ffmpeg` (同時に渡したらエラー)。`BundleError`・`OSError` を捕まえ、`FFmpeg を用意できませんでした: …` と `--ffmpeg-zip`・`--no-ffmpeg` の案内を stderr に出して 1。成功なら 0。`if __name__ == "__main__": sys.exit(main())`
  - 最後の表示: 同梱したら「FFmpeg {VERSION} を同梱しました (ffmpeg.exe・ffmpeg-license/)」、`--no-ffmpeg` なら「FFmpeg は入っていません (EXE の隣に ffmpeg.exe を置くか PATH に通す)」

- [ ] **Step 1: 失敗するテストを書く** (`tests/test_exe_bundle.py` に追記。PyInstaller は `monkeypatch.setattr(build_standalone.subprocess, "check_call", fake)` で、`fake` が `DIST_DIR` (tmp に差し替え) に `BlockVideoPlayer.exe` を作り、呼ばれた順を記録する。`ffmpeg_bundle.fetch_build`・`install` も記録する偽物に差し替える。`importlib.util.find_spec("PyInstaller")` が None でも pip を呼ばないよう `find_spec` も差し替える)
  - `test_build_places_ffmpeg_next_to_the_exe`: `main([]) == 0`、記録の順が `fetch_build` → PyInstaller → `install(zip, DIST_DIR)`
  - `test_build_uses_a_local_zip`: `main(["--ffmpeg-zip", str(z)])` → `fetch_build` に `zip_path=z`
  - `test_no_ffmpeg_skips_it`: `main(["--no-ffmpeg"]) == 0`、`fetch_build`・`install` が呼ばれない
  - `test_build_fails_before_pyinstaller_when_ffmpeg_cannot_be_fetched`: `fetch_build` が `BundleError("offline")` → `main([]) == 1`、PyInstaller が呼ばれない、stderr に `--ffmpeg-zip` と `--no-ffmpeg`
  - `test_the_app_finds_ffmpeg_next_to_the_exe`: `tmp/BlockVideoPlayer.exe` (空) と `tmp/ffmpeg.exe` を作り、`monkeypatch.setattr(sys, "frozen", True, raising=False)`・`sys.executable` を `tmp/BlockVideoPlayer.exe`・`PATH` を空・`chdir(tmp_path / "elsewhere")`。`video_player_gui.get_ffmpeg_path() == str(tmp/"ffmpeg.exe")`。`os.name == "nt"` のときだけ `mvcodec.resources.ffmpeg_found("ffmpeg")` が True (他の OS は skip)

- [ ] **Step 2: 失敗を確かめる**
  Run: `python -m pytest -q -p no:cacheprovider tests/test_exe_bundle.py`
  Expected: 新しいテストが FAIL (`main` が無い など)。`test_the_app_finds_ffmpeg_next_to_the_exe` は今のコードで PASS してよい (置き場所と探し方の約束を固定するテスト)

- [ ] **Step 3: `build_standalone.py` を直す** (上の Interfaces のとおり。今の「※ ポータブル用 ffmpeg.exe を…」の表示は消して、上の 2 つの表示に替える)

- [ ] **Step 4: 通ることを確かめる**
  Run: `python -m pytest -q -p no:cacheprovider tests/test_exe_bundle.py tests/test_ffmpeg_bundle.py`
  Expected: 全部 PASS

- [ ] **Step 5: コミット**
  `git add build_standalone.py tests/test_exe_bundle.py` → `feat: the Windows EXE build bundles FFmpeg next to the EXE`

### Task 3: `release.yml` — 動画 1 本の変換・zip の中身・ソースの添付

**Files:**
- Modify: `.github/workflows/release.yml` (`exe` ジョブ、`release` ジョブ、先頭のコメント)
- Test: `tests/test_release_tools.py` (追記)

**Interfaces:**
- Consumes: `python ffmpeg_bundle.py source <dir>` (Task 1)、`BlockVideoPlayer.exe --run-converter` (既存)

- [ ] **Step 1: 失敗するテストを書く** (`tests/test_release_tools.py`、既存の `test_release_workflow_runs_the_tools` と同じく yaml で読む)
  - `test_release_checks_the_bundled_ffmpeg`: `exe` ジョブのステップに、名前に `"bundled FFmpeg"` を含むものがあり、その `run` に `ffmpeg.exe`・`testsrc`・`libx264`・`--run-converter`・`smoke.mp4`・`$env:PATH`・`NOTICE.txt`・`LICENSE` が入り、`--ffmpeg` (後ろが空白のもの) を含まない。そのステップは「Build the EXE」より後、「Zip」より前
  - `test_release_attaches_the_ffmpeg_source`: `release` ジョブの run の文字に `python ffmpeg_bundle.py source artifacts`、`sha256sum` の行に `ffmpeg-*.tar.xz`、`gh release create` の行に `artifacts/ffmpeg-*.tar.xz`、checks に `同梱の FFmpeg` が入る。`ffmpeg_bundle.py source` は `sha256sum` より前

- [ ] **Step 2: 失敗を確かめる**
  Run: `python -m pytest -q -p no:cacheprovider tests/test_release_tools.py`
  Expected: 新しい 2 つが FAIL

- [ ] **Step 3: `release.yml` を直す**
  - `exe` ジョブ、「Build an add-on with the EXE」の後に `- name: Convert one video with the bundled FFmpeg` (`shell: pwsh`):
    1. `$dist = 'dist\BlockVideoPlayer'`。`ffmpeg.exe`・`ffmpeg-license\NOTICE.txt`・`ffmpeg-license\LICENSE` が無ければ throw
    2. `& "$dist\ffmpeg.exe" -v error -y -f lavfi -i testsrc=size=64x36:rate=10:duration=2 -c:v libx264 -pix_fmt yuv420p smoke.mp4` (libx264 が使えること = GPL 版であることも確かめる)。終了コードを見る
    3. `$env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"` (ランナーの別の ffmpeg を使わないように)
    4. `--run-converter --input-video smoke.mp4 --output smoke_video.js --width 32 --height 18 --fps 10 --device cpu` (`--ffmpeg` は付けない) を今の画像の段と同じ `Start-Process` で動かし、終了コードと `smoke_video.js` の大きさを見る
  - `release` ジョブ、「Checksums and notes」の `cd artifacts` の前に `python ffmpeg_bundle.py source artifacts`。`sha256sum` に `ffmpeg-*.tar.xz` を足す。checks に `echo "- 同梱の FFmpeg ($(python -c 'import ffmpeg_bundle; print(ffmpeg_bundle.VERSION)')) で、EXE で動画 1 本を変換できた (PATH に別の FFmpeg が無い状態)。"` を足す (EXE の行の次)
  - 「Create the release」に `artifacts/ffmpeg-*.tar.xz` を足す
  - 先頭のコメントの 1 と 3 に、FFmpeg の同梱と確認・ソースの添付を一言ずつ

- [ ] **Step 4: 通ることを確かめる**
  Run: `python -m pytest -q -p no:cacheprovider tests/test_release_tools.py tests/test_exe_bundle.py`
  Expected: 全部 PASS

- [ ] **Step 5: コミット**
  `git add .github/workflows/release.yml tests/test_release_tools.py` → `ci: check the bundled FFmpeg in the release EXE and attach its source`

### Task 4: 文書

**Files:**
- Modify: `README.md`、`PROJECT_STATUS.md`、`docs/COMPATIBILITY.md`、`docs/KNOWN_ISSUES.md`、`docs/RELEASING.md`、`docs/store/curseforge.md`、`docs/store/crafterscolony_ja.md`、`promo/curseforge/description.md`、`promo/crafterscolony/article_ja.md`、`CHANGELOG.md`

(場所は各ファイルで `FFmpeg`・`ffmpeg` を探して見つける。直す内容は spec の「4. 文書」のとおり)

- [ ] **Step 1: README・PROJECT_STATUS・COMPATIBILITY・KNOWN_ISSUES を直す**
  - Windows 版の手順: 「FFmpeg 同梱 (別に入れなくてよい)」/ "FFmpeg is included (no separate install)"
  - 必要なもの・「FFmpeg のインストール」: Python 版 (`video_player_gui.py` を直接動かす) 向けと一言。EXE は不要
  - EXE を作る節: ビルドが FFmpeg 9.1 を取ってきて sha256 を確かめ EXE の隣に置く。`--ffmpeg-zip PATH`・`--no-ffmpeg`。`build/ffmpeg-cache/` に残る
  - FAQ・KNOWN_ISSUES の「ffmpeg が見つかりません」: EXE なら `ffmpeg.exe` が EXE の隣にあるか (ウイルス対策ソフトの隔離も) を見て、zip を解凍し直す。Python 版は今まで通り
  - クレジット: 同梱の FFmpeg は GPLv3。案内は `ffmpeg-license/`、ソースはリリースに添付
  - PROJECT_STATUS・COMPATIBILITY: 「FFmpeg は別に必要」→「FFmpeg 同梱」

- [ ] **Step 2: ストアの文 4 つを直す** (FFmpeg を別に入れる案内を「同梱なので不要」に。ほかは変えない。`humanizer` で磨く、意味は変えない)

- [ ] **Step 3: RELEASING.md を直す**
  - 自動のリリースの EXE の項: 同梱の FFmpeg で動画 1 本を変換して確かめる。リリースに `ffmpeg-<版>.tar.xz` (FFmpeg 本体のソース) が付く
  - 手で行う場合: `python build_standalone.py` が FFmpeg を取ってくること、SHA256SUMS にソースも入れること
  - 新しい節「FFmpeg の版を上げるとき」: `ffmpeg_bundle.py` の `VERSION`・`BUILD_SHA256`・`BUILD_SIZE`・`SOURCE_SHA256`・`FFMPEG_COMMIT` を直す。gyan.dev の `.sha256` と `gh api repos/GyanD/codexffmpeg/releases/tags/<版>` の digest が一致すること、ソースは `.asc` を `gpg --verify` で確かめること、手元で `python build_standalone.py` を動かし動画を 1 本変換すること

- [ ] **Step 4: CHANGELOG の先頭に `## 未リリース` を作る**
  Windows 版に FFmpeg 9.1 を同梱 (別に入れなくてよい。zip が約 N MB 大きくなる — N は Task 5 の実測値)、ライセンスの案内、リリースへのソースの添付、ビルドのオプション、リリースの確認の追加。

- [ ] **Step 5: 文書のテストを確かめる**
  Run: `python -m pytest -q -p no:cacheprovider tests/test_release_tools.py`
  Expected: PASS (`test_current_version_has_a_changelog_section` など、CHANGELOG を読むテストも)

- [ ] **Step 6: コミット**
  `docs: the Windows edition includes FFmpeg`

### Task 5: 本物のビルドで確かめる・全体のテスト

- [ ] **Step 1: 手元で EXE を作る** (バックグラウンド。ワークツリーの `dist/`・`build/` は .gitignore 済み)
  Run: `python build_standalone.py` (Task 1 Step 6 のキャッシュを使う)
  Expected: 終了コード 0、`dist/BlockVideoPlayer/ffmpeg.exe` と `ffmpeg-license/` (3 ファイル) がある

- [ ] **Step 2: PATH に FFmpeg が無い状態で動画 1 本を変換する** (release.yml の段と同じ手順を手元の PowerShell で)
  Expected: 終了コード 0、出力の `.js` が空でない

- [ ] **Step 3: zip の大きさを測る** (`Compress-Archive` で zip にして、v6.44.0 のリリースの zip と比べる)。増えた MB を CHANGELOG・README に書き、コミット (`docs: record the zip size with FFmpeg`)

- [ ] **Step 4: 全体のテスト** (superpowers:verification-before-completion)
  Run: `python -m pytest -q -p no:cacheprovider`
  Expected: 失敗 0 (基準: 変更前 1907 passed, 12 skipped, 3 xfailed。新しいテストのぶん passed が増える)
