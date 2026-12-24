# ライセンス表記とクレジットの同梱 Implementation Plan (作業 A)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. (このセッションで実行。サブエージェントは使わない)

**Goal:** 作ったアドオンのすべてのパックに MIT の LICENSE.txt と、プレイヤー部分の作者が分かる manifest の `metadata` を入れ、配布するサンプルとショーケースには `by ntk758` を出す。

**Architecture:** 文と値は `pack_metadata.py` の 1 か所に置く。どの経路も通る 3 つの関数 (`pack_builder.build_addon`・`convert_image_mode._common_files`・`convert_image_mode.refresh_image_files`) がそれを書く。Windows 版とブラウザ版は同じ Python を使うので、表記も同じになる。

**Tech Stack:** Python 3.12、pytest、Pyodide 0.26.4、manifest の format_version 2。

**Spec:** ユーザーの引き継ぎ (2026-12-25)。リポジトリには入れない。必要な条件は下に写した。

## Global Constraints

- MIT の本文はリポジトリの `LICENSE` だけを元にし、1 文字も変えない
- 利用者が作るアドオンの説明・歓迎文に `by ntk758` を入れない。利用者の動画・画像・音声の作者が ntk758 に見えない書き方にする
- パックの UUID、接頭辞、コマの形式 (`frames_*.js`) を変えない。`format_version` は 2 のまま
- `metadata` に `product_type` は入れない (今回の目的に要らない)
- 素材を All Rights Reserved とする文は入れない (作業 B)
- 分岐元は `origin/main` の e2d7af2、ブランチ `feat/license-credit`、worktree `W:\bvp_work\wt_license`。push・PR・main への変更はしない

## 決めた文と値

**`BP/LICENSE.txt`・`RP/LICENSE.txt`** (全出力で同じ。前書きの後に `LICENSE` の全文):

```text
Block & Image Video Player
https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player

The license below is for the player in this pack: the add-on's own scripts, blocks, models and texts.
Videos, pictures, sounds and 3D models converted into this pack keep the terms set by their own authors.

下のライセンスは、このパックのプレイヤー部分 (スクリプト・ブロック・モデル・文) のものです。
変換して入れた動画・画像・音声・3D モデルは、それぞれの作者の条件のままです。

----------------------------------------------------------------------

```

**manifest の `metadata`** (BP・RP):

| キー (公式の型) | 利用者のアドオン | サンプル・ショーケース |
|---|---|---|
| `authors` (Array) | `["ntk758 (video player code)"]` | `["ntk758"]` |
| `license` (String) | `"MIT (player code, see LICENSE.txt)"` | 同じ |
| `url` (String) | `"https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player"` | 同じ |
| `generated_with` (Object) | `{"block-image-video-player": ["6.48.1"]}` (`version_text()`) | 同じ |

**サンプル・ショーケースだけ:** 説明の頭に `Add-on by ntk758. `、歓迎文の製品名の後に ` (by ntk758)` (10 言語とも。例: `Block & Image Video Player (by ntk758) is ready.`)。

## Review Focus

- 利用者が `repack_addon.py` で自分のアドオンを作り直す: `--credit` が無ければ `by ntk758` は付かない (Task 3)
- Windows の autocrlf で `LICENSE` が CRLF になる: パックの中は LF で、ブラウザ版と同じ bytes (Task 1)
- `LICENSE` が EXE・ブラウザ版のサイトに入っていない: 全員がアドオンを作れなくなる (Task 2)
- `metadata` の無い v6.48.1 以前のサンプルから作り直す (Task 3)
- 旧版向け (1.21.80)・言語を固定したアドオン・サブパック付き・`.mcworld` でも同じ表記 (Task 1)

### Task 1: LICENSE.txt と metadata を全パックに入れる

**Files:** Modify `pack_metadata.py`, `pack_builder.py`, `convert_image_mode.py`; Create `tests/test_license_credit.py`

**Interfaces:** Produces (`pack_metadata`)
- `AUTHOR = "ntk758"`, `CREDIT = "by ntk758"`, `REPOSITORY_URL: str`, `LICENSE_FILE: Path`
- `license_text() -> str` (前書き + `LICENSE`、LF)
- `license_files() -> dict[str, str]` (`BP/LICENSE.txt`・`RP/LICENSE.txt`)
- `manifest_metadata(credited: bool = False) -> dict`

- [ ] テストを書く。出力ごとに実際の zip を作る: ブロック、旧版向け、言語固定、画像モード (`convert_image_mode.main`)、Tier 2 つのサブパック (`build_tiered_files`)、両方入り (`combine_addons`)、`.mcworld` (`world_from_addon`)。`manifest.json` のある全フォルダについて:

```python
assert files[f"{folder}LICENSE.txt"].decode("utf-8") == pack_metadata.license_text()
assert pack_metadata.license_text().endswith((ROOT / "LICENSE").read_text(encoding="utf-8"))
assert json.loads(files[f"{folder}manifest.json"])["metadata"] == pack_metadata.manifest_metadata()
assert "by ntk758" not in all_descriptions_and_lang_texts(files)
```

- [ ] 続けて `test_the_license_is_the_same_with_crlf` (`LICENSE_FILE` を CRLF の写しに替えても `license_text()` が同じ) と、UUID の固定。値は公開済みの v6.48.0 のショーケースから取った:

```python
assert uuids("Block Video Player", "badapple") == ("4095486d-02c8-5c91-aa6c-138dd36893ca", "e6fae3b4-4f35-502d-9f2f-eeeb76a2dcf9")
assert image_uuids("Block Video Player (Image)", "badapple_img") == ("9f50533e-ed8c-5a44-9aba-9014778872b2", "f1bcc110-d025-5ab1-921f-7f5f736bcfad")
```

- [ ] `pytest -q tests/test_license_credit.py` → 表記のテストが失敗、UUID のテストは通る
- [ ] `build_addon`、`_common_files`、`refresh_image_files` に `license_files()` と `metadata` を足す
- [ ] 同じコマンド → 全部通る。コミット

### Task 2: EXE とブラウザ版に LICENSE を届ける

**Files:** Modify `build_standalone.py` (`bundled_data`), `scripts/build_web.py` (`APP_FILES`), `.github/workflows/pages.yml` (`paths`), `tests/js/pyodide_smoke.mjs`; Test `tests/test_exe_bundle.py`, `tests/test_license_credit.py`

**Interfaces:** Consumes `pack_metadata.LICENSE_FILE`・`license_text()`・`manifest_metadata()`

- [ ] テストを書く: `(LICENSE_FILE, ".")` が `bundled_data()` にある。`build_web.build()` の `app/` だけを読む別の Python でブロックと画像モードのアドオンを作り、`LICENSE.txt` と `metadata` がリポジトリから作ったものと同じ
- [ ] 実行 → 失敗 (`LICENSE` が無い)。既存の `test_the_bundle_layout_can_build_an_addon` も Task 1 の後は失敗する
- [ ] 3 つの一覧に `LICENSE` を足し、`pyodide_smoke.mjs` のブロック・旧版向け・画像モードの所で同じ 2 点を assert する
- [ ] `pytest -q tests/test_exe_bundle.py tests/test_license_credit.py tests/test_web_i18n.py` と、CI と同じ手順の `node tests/js/pyodide_smoke.mjs <build_web の出力>` → 通る。コミット

### Task 3: サンプルとショーケースの by ntk758、作り直しで残す

**Files:** Modify `pack_metadata.py`, `pack_builder.py`, `convert_image_mode.py`, `scripts/repack_addon.py`, `scripts/make_mmd_showcase.py`, `.github/workflows/release.yml`; Test `tests/test_license_credit.py`, `tests/test_mmd_showcase.py`, `tests/test_release_tools.py`

**Interfaces:** Produces
- `pack_metadata.credited_description(text: str) -> str`、`pack_metadata.is_credited(manifest: dict) -> bool` (説明に `CREDIT` があるか)
- `pack_builder.build_addon(..., credited: bool = False)`、`pack_builder.credited_lang(text: str) -> str` (`bvp.welcome=` の行だけを変える。製品名が無ければ ValueError)
- `convert_image_mode.manifests(namespace, pack_name, credited=False)`、`refresh_image_files(files, credited: bool | None = None)`
- `repack_addon.repack(source, output, pack_name=None, namespace=None, credited: bool | None = None)`、コマンドラインの `--credit`。`None` は元のアドオンの `is_credited` に従う

- [ ] テストを書く:
  - `repack(古いサンプル, credited=True)`: BP・RP の説明が `Add-on by ntk758. ` で始まる。14 個の `.lang` すべてで `bvp.welcome` に `(by ntk758)` が 1 回あり、ほかの行は変わらない。`metadata["authors"] == ["ntk758"]`
  - それを `repack()` (指定なし) でもう一度: 表記が残る。`metadata` の無い元でも `--credit` で付く
  - 利用者のアドオンを `repack()`: `by ntk758` は付かない
  - 両方入りの `repack(credited=True)`: 4 つのパックすべての説明と `authors`。`credits.txt`・サブパック・`image_videos.js`・`frames_*.js`・UUID は前と同じ
  - `build_showcase` の出力と、その `repack`: 4 つのパックに LICENSE.txt と表記
  - `release.yml` の `repack_addon.py` の 3 行すべてに `--credit`
- [ ] 実行 → 失敗 → 実装。`make_mmd_showcase.py` は、画像モードの部分に `refresh_image_files(image, credited=True)` を通す (`--base` 無しの出力も同じ)
- [ ] `pytest -q tests/test_license_credit.py tests/test_mmd_showcase.py tests/test_release_tools.py tests/test_first_run.py` → 通る。コミット

### Task 4: 文書と全体の確認

**Files:** Modify `CHANGELOG.md` (「未リリース」), `docs/RELEASING.md` (`--credit` と LICENSE.txt), `docs/TESTING.md` (実機で確かめる項目。結果は「未確認」)

- [ ] 文書を書く
- [ ] `pytest -q` → 失敗 0。変える期待値は表記の追加で変わるものだけにし、変えた所を報告に書く
- [ ] `minecraft:debug-addon` の `validate-summary.mjs` を、ブロック・画像モード・両方入りを展開した写しにかける → 新しいエラー 0
- [ ] ブランチ全体を見直す (superpowers:requesting-code-review の観点を自分で確かめる)。コミット

## 実機で確かめること (この計画では行わない)

`metadata` と LICENSE.txt の入ったパックの読み込み、前の版への上書き更新、サンプルの歓迎文。
