# README in 10 languages, MMD section, image mode out of "experimental": Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** English `README.md` plus nine translated pages with a shared language switcher and an MMD section, the Japanese full text in `README.ja.md`, and no "experimental" / "試作" label on image mode anywhere a user sees it.

**Architecture:** Ten hand-written Markdown pages kept in step by pytest (switcher, sections, images, commands, MMD content). The label removal is a text change in locales, the web page's fallback text, the image pack's manifest description, CLI help/error texts and `docs/IMAGE_MODE.md`, pinned by a test.

**Tech Stack:** Markdown, JSON locales, Python 3.12, pytest.

**Spec:** `docs/superpowers/specs/2026-12-02-readme-languages-design.md`

## Global Constraints

- Pages and order: `README.md` (English), `README.zh-CN.md`, `README.zh-TW.md`, `README.ja.md`, `README.ko.md`, `README.de.md`, `README.fr.md`, `README.es.md`, `README.pt-BR.md`, `README.ru.md`; switcher labels `English · 简体中文 · 繁體中文 · 日本語 · 한국어 · Deutsch · Français · Español · Português · Русский`, own language `<b>…</b>` without a link.
- No version number in the nine non-Japanese pages except the checksum examples in `README.md` (English), which name `BlockVideoPlayer-vX.Y.Z-windows-x64.zip` for the current `PACK_VERSION` like `README.ja.md` does.
- Every page says the translation (and the project) was made by AI and the translations were not checked by native speakers.
- FFmpeg requirement: one sentence in Quick start C and one line in Requirements, no version number.
- Keep: `--figure-preset experimental`, the web converter's "(beta)", past version records (`pack_metadata.RELEASE_NOTES`, README.ja.md history, old CHANGELOG entries).
- Rendered MMD video: "checked on PC (Windows 11, Minecraft 1.26.65, v6.44.0 showcase)".
- Do not touch the untracked user files in `D:\MinecraftAddon_Bedrock_Video-Player`. Run tests with `python -m pytest -q -p no:cacheprovider` (no `-X utf8`).
- Replies to the user in Japanese.

## Review Focus

1. A translated page that says something the English page does not (a step, a command, a requirement): the test compares section counts, commands and image paths; a reviewer reads one or two translations against English.
2. Showcase activation: all pages must say the showcase has two behavior packs (block and image) and both must be on.
3. Links that broke when `README.md` became English: GitHub anchors into the old Japanese README from other docs and from the store texts.
4. A leftover "experimental" in a language whose word differs (expérimental, experimentell, 실험적, 实验性, 實驗性, экспериментальный, 試験的, 試作).
5. Commands listed on a page that the add-on does not register, or registered commands missing from a page.

---

### Task 1: Image mode out of "experimental"

**Files:**
- Modify: `locales/*.json` (keys `web.group_image` in all 10; `settings.image_mode` and `web.image_mode` in en and ja)
- Modify: `web/index.html:352-354` (fallback text of those two keys = new en strings)
- Modify: `convert_image_mode.py:216` (manifest description), `:753`, `:896`, `:1489`, `:1494`, `:1498` (help and errors)
- Modify: `image_mode/impostor.py:1` (docstring)
- Modify: `docs/IMAGE_MODE.md` (title and the section headings at lines 1, 21, 37, 63, 88, 138; the Rendered Mode section says it was checked on PC with the v6.44.0 showcase)
- Test: `tests/test_image_mode_not_experimental.py`

- [ ] **Step 1: Write the failing test**

```python
LABELS = re.compile(r"experimental|expérimental|experimentell|실험|实验|實驗|экспериментал|試験的|試作", re.I)

@pytest.mark.parametrize("path", sorted((ROOT / "locales").glob("*.json")), ids=lambda p: p.stem)
def test_locale_image_mode_strings_are_not_experimental(path):
    texts = json.loads(path.read_text(encoding="utf-8"))
    for key in ("web.group_image", "settings.image_mode", "web.image_mode"):
        assert not LABELS.search(texts[key]), (path.name, key)

def test_web_fallback_text_is_not_experimental():
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    for key in ("web.group_image", "web.image_mode"):
        text = re.search(rf'data-i18n="{re.escape(key)}">([^<]*)<', html).group(1)
        assert not LABELS.search(text)

def test_image_pack_manifest_is_not_experimental():
    bp, rp = convert_image_mode.manifests("bvpimg", "Test")
    assert not LABELS.search(bp["header"]["description"]) and not LABELS.search(rp["header"]["description"])

def test_image_mode_doc_and_cli_have_no_experimental_label():
    assert "試作" not in (ROOT / "docs/IMAGE_MODE.md").read_text(encoding="utf-8")
    source = (ROOT / "convert_image_mode.py").read_text(encoding="utf-8")
    assert "試作" not in source and "(experimental)" not in source
```

(`manifests` returns `(bp, rp)`; check its signature at `convert_image_mode.py:211` and adapt the call.)

- [ ] **Step 2: Run it, expect FAIL** — `python -m pytest -q -p no:cacheprovider tests/test_image_mode_not_experimental.py` → failures on en/ja/de/… `web.group_image`, the manifest and the doc.
- [ ] **Step 3: Change the texts.** New `web.group_image`: "Image mode", "画像モード", "Bildmodus", "Modo imagen", "Mode image", "이미지 모드", "Modo imagem", "Режим изображений", "图像模式", "圖像模式". en `settings.image_mode`: "Also build the image-mode add-on (separate file): plays the video as textures at up to 30 fps"; en `web.image_mode`: "Also build the image-mode add-on (separate file; you get 2 downloads)"; ja: drop "試作・". Manifest: "Image mode: a video on a screen entity at 30 fps. Run /{namespace}:setup, then /{namespace}:start". CLI texts: drop "(試作)" / "試作。" / "(今までの試作)" without changing the rest. IMAGE_MODE.md: drop "試作" from the headings; in the Rendered Mode section add the PC check line.
- [ ] **Step 4: Run it, expect PASS**, then run `tests/test_image_*.py tests/test_web_ui.py tests/test_locales*.py` (whatever exists) → PASS.
- [ ] **Step 5: Commit** `feat(image): image mode is no longer marked experimental`

### Task 2: README.ja.md and the English README.md

**Files:**
- Move: `README.md` → `README.ja.md` (`git mv`), then edit
- Create: `README.md` (English)
- Modify: `tests/test_docs_consistency.py`, `tests/test_gui_options.py`, `tests/test_r4_findings.py` (paths)
- Modify: `docs/PERFORMANCE.md:51` (link to `../README.ja.md#…`), `docs/RELEASING.md:39` (badge and checksum names in `README.md` and `README.ja.md`)
- Test: `tests/test_readme_languages.py` (English and Japanese parts)

**Interfaces:**
- Produces: the English outline the eight translations copy: `##` sections in this order: Quick start, MMD dance, Image mode, Features, Commands, Requirements, FAQ, For developers, Credits and license (title, switcher, badges, images and the AI note sit above the first `##`). `test_readme_languages.py` helpers `language_bar(page)`, `sections(page)`, `registered_commands()`.

- [ ] **Step 1: Write the failing tests** in `tests/test_readme_languages.py`:

```python
PAGES = ["README.md", "README.zh-CN.md", "README.zh-TW.md", "README.ja.md", "README.ko.md", "README.de.md",
         "README.fr.md", "README.es.md", "README.pt-BR.md", "README.ru.md"]
MMD_GIFS = ["docs/images/showcase/mmd_block_figure.gif", "docs/images/showcase/mmd_glass_case.gif",
            "docs/images/showcase/mmd_rendered_video.gif"]
MMD_COMMANDS = ["/badapple:play mmd", "/badapple_img:mmdcamera", "/badapple_img:play mmd_video"]

def registered_commands() -> tuple[set[str], set[str]]:
    """main.js の CUSTOM_COMMANDS と screenCommands、image_main.js の COMMANDS の名前。"""

def test_english_readme_has_the_shared_outline():  # README.md の ## の並びが上の順
def test_english_readme_has_the_mmd_section():      # MMD_GIFS と MMD_COMMANDS が全部ある、.pmx と .vmd と .bvh
def test_english_readme_lists_every_command():      # /badapple:<name> と /badapple_img:<name> が全部ある
def test_japanese_readme_has_no_english_section_and_the_mmd_section():
    text = read("README.ja.md"); assert "\n## English\n" not in text
    assert all(g in text for g in MMD_GIFS) and all(c in text for c in MMD_COMMANDS)
def test_no_readme_marks_image_mode_experimental():  # LABELS from Task 1 not within the image-mode and MMD sections of README.md / README.ja.md
```

Move the Japanese-wording checks in `test_docs_consistency.py` (`opaque_ja`, `auto_*`, `cli_*`), `test_gui_options.py` and `test_r4_findings.py` to read `README.ja.md`; `opaque_en` reads `README.md`; `test_readme_checksum_examples_name_the_released_zip` runs for both files.

- [ ] **Step 2: Run, expect FAIL** (`README.ja.md` missing).
- [ ] **Step 3: `git mv README.md README.ja.md`; edit it:** switcher at the top; delete the `## English` section (today lines 392–449); "### 🖼 画像モード / Image mode" heading and text without 試作; the image-mode MMD bullet and "MMD を動画に描く" without 試作, with the PC check; a "## 🕺 MMD のダンス" section right after the quick start with the three GIFs, the showcase commands, how to make your own (`.pmx` + `.vmd` / `.bvh`; Windows app "MMD のダンスを追加" for image mode and the block figure; web converter for the block figure), and the model's terms of use.
- [ ] **Step 4: Write the English `README.md`** with the outline above. Content from `README.ja.md` and today's English section; facts only from the current code and docs (check every command against `registered_commands()`). Quick start A names `BlockVideoPlayer-vX.Y.Z-showcase.mcaddon` and says to turn on both behavior packs and both resource packs; C says FFmpeg is still needed separately (one sentence). The rendered MMD video: checked on PC.
- [ ] **Step 5: Run the Task 2 tests and `tests/test_docs_consistency.py tests/test_gui_options.py tests/test_r4_findings.py` → PASS.** Grep the repo for `README.md#` anchors in Japanese and fix them to `README.ja.md#…`.
- [ ] **Step 6: Commit** `docs(readme): English README.md, Japanese moves to README.ja.md, MMD section`

### Task 3: Eight translations and the 10-page checks

**Files:**
- Create: `README.zh-CN.md`, `README.zh-TW.md`, `README.ko.md`, `README.de.md`, `README.fr.md`, `README.es.md`, `README.pt-BR.md`, `README.ru.md`
- Test: `tests/test_readme_languages.py` (10-page checks)

**Interfaces:**
- Consumes: the English outline and the helpers from Task 2.

- [ ] **Step 1: Add the failing tests** (PR #111's two, with `PAGES` above, plus):

```python
@pytest.mark.parametrize("page", PAGES)            # PR #111: same switcher, own language bold
@pytest.mark.parametrize("page", PAGES)            # PR #111: relative links and images exist
@pytest.mark.parametrize("page", TRANSLATIONS)     # same number of ## sections as README.md
@pytest.mark.parametrize("page", TRANSLATIONS)     # same set of docs/images/... paths as README.md
@pytest.mark.parametrize("page", TRANSLATIONS)     # every registered command, MMD_COMMANDS, the latest-release link
@pytest.mark.parametrize("page", TRANSLATIONS)     # no BlockVideoPlayer-v\d+\.\d+\.\d+ (version-free)
@pytest.mark.parametrize("page", TRANSLATIONS)     # LABELS (Task 1) does not occur
```

`TRANSLATIONS` = `PAGES` minus `README.md` and `README.ja.md`.

- [ ] **Step 2: Run, expect FAIL** (files missing).
- [ ] **Step 3: Write the eight pages** from the English one: same sections, images, commands and links; natural wording per language (game terms as in that language's `locales/*.json`: e.g. "behavior pack" = the locale's word).
- [ ] **Step 4: Run `tests/test_readme_languages.py` → PASS.**
- [ ] **Step 5: Commit** `docs(readme): README in 8 more languages with the shared language switcher`

### Task 4: CHANGELOG, store texts, full suite

**Files:**
- Modify: `CHANGELOG.md` (new "## 未リリース" above v6.44.0)
- Modify: `docs/store/curseforge.md`, `docs/store/crafterscolony_ja.md`, `docs/curseforge/showcase.md` only where they call image mode experimental or link to Japanese README anchors
- Modify: `PROJECT_STATUS.md` only where it calls image mode 試作

- [ ] **Step 1:** CHANGELOG "## 未リリース": README in 10 languages (`README.md` is English, Japanese in `README.ja.md`), the MMD section, image mode (glass case, MMD figure, rendered video, `.vox` angle figure, subpacks) no longer experimental, with the image pack's manifest description changed. Check `test_changelog_starts_with_the_pack_version` tolerates "未リリース" before the first version heading (it did before v6.44.0).
- [ ] **Step 2:** `git grep -n -i "experimental\|試作"` over README*, docs/store, docs/curseforge, PROJECT_STATUS, locales, web, convert_image_mode.py; every hit that labels image mode is gone; the kept ones match the Global Constraints.
- [ ] **Step 3:** Full suite `python -m pytest -q -p no:cacheprovider` → all pass (baseline 1908 passed, 11 skipped, 3 xfailed, plus the new tests).
- [ ] **Step 4: Commit** `docs: changelog and store texts for README languages and image mode`
