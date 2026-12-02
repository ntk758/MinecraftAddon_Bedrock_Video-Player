# README in 10 languages, an MMD section, and image mode out of "experimental"

Date: 2026-12-02. Branch `docs/readme-i18n` (worktree `D:\bvp_work\wt_readme_i18n`), cut from main `83158e8` (v6.44.0).

## Why

Most people now reach the project from CurseForge, and many of them do not read Japanese. GitHub shows only `README.md` on the repo page, and today that page mixes Japanese and English, with the English part halfway down. The showcase now leads with MMD, but the README has no section that says what the MMD shows are and how to make one. Image mode has shipped since v6.35 and has been checked in the game (glass case, MMD figure, 30 fps playback), yet every screen and page still calls it "experimental", which tells people not to rely on it.

## Goals

1. `README.md` becomes English and is what the repo page shows. The full Japanese text moves to `README.ja.md`.
2. Eight more pages with the same content as the English one: `README.zh-CN.md`, `README.zh-TW.md`, `README.ko.md`, `README.de.md`, `README.fr.md`, `README.es.md`, `README.pt-BR.md`, `README.ru.md`.
3. Every page starts with the same switcher over the same 10 languages, in the same order, with its own language in bold and not linked (the add-on's 10 languages, the order PR #111 used: English, 简体中文, 繁體中文, 日本語, 한국어, Deutsch, Français, Español, Português, Русский).
4. An MMD section on every page: the three ways the showcase shows one dance (a figure of real blocks, a glass-case figure with an orbit camera, a rendered video), each with its in-game GIF from `docs/images/showcase/`; the commands to try them in the showcase; how to make your own from a `.pmx` model and a `.vmd` / `.bvh` dance (web converter and Windows app, what each one makes); a note that the model's own terms of use apply.
5. Image mode is no longer called experimental anywhere a user sees it: the README pages, `docs/IMAGE_MODE.md`, the image pack's manifest description (`convert_image_mode.py`, shown in the game's pack list), the GUI and web labels in all 10 `locales/*.json`, and the fallback text in `web/index.html`. The glass case, the MMD figure in image mode and the rendered MMD video (Rendered Mode, `scripts/render_mmd.py`) lose "試作" / "experimental" too, and the rendered video's "not yet tested in game" becomes "checked on PC (Windows 11, Minecraft 1.26.65, v6.44.0 showcase)". These were all played and recorded in the game for the v6.44.0 showcase. *(User's decision.)*
6. A CHANGELOG entry under "未リリース" for the next version.

## Non-goals

- No release in this work. Whether and when to release (likely with the FFmpeg bundling as v6.45.0) is decided after it is done.
- No change to the converter's or the add-on's behavior, apart from the image pack's manifest description text.
- The figure detail preset named `experimental` (`--figure-preset experimental`, 384 voxels) keeps its name: it is a name, not a label. Renaming it would break command lines people already use.
- Every "試作" / experimental label in image mode goes, including the angle-switching figure from `.vox` (`--views`, checked on PC 2026-11-17) and the per-device subpacks (`--subpack-tiers`, checked on PC 2026-11-23), their CLI help and error texts in `convert_image_mode.py`, and the docstring of `image_mode/impostor.py`. What was not checked (phones, consoles, multiplayer, memory) stays written as not checked, as for every other feature. *(User's decision, after I corrected my earlier claim that these two had no in-game check.)*
- The web converter keeps its "(beta)" subtitle. That is the converter, not image mode. *(My call.)*
- No other doc is translated. PROJECT_STATUS, TESTING and every `docs/*.md` (including `docs/IMAGE_MODE.md`, which only loses its "試作" labels) stay Japanese only.
- Past version records are history and stay as written: `pack_metadata.py` `RELEASE_NOTES`, the version history in `README.ja.md`, old CHANGELOG entries. *(My call.)*
- PR #111 is not merged. Its approach is reused; closing it is the user's call, asked at the end.

## Anti-goals

- A translated page that tells a reader something false for the current version (old block counts, commands that no longer exist, a step that misses turning on the second behavior pack). Every translated page must say what the English one says.
- Translations that only a machine could love: stiff word-for-word text. Each page reads as written for that language; the facts stay identical.
- Ten pages that drift apart silently. The tests must catch a page that falls behind.

## Approaches

1. **Ten hand-written pages kept in shape by tests (chosen).** Each language is written as a whole page, so it reads naturally. A test checks the switcher, the section count, the images and links, the commands and the version-free download names on every page. Cost: a content change touches ten files, and the test stops a forgotten one.
2. Generate the ten pages from one template and a string table per language. One place to change the structure, but sentences get chopped into table entries and read badly in languages with a different word order; the generator itself becomes something to maintain.
3. Full English and Japanese, short stubs in the other eight that point to English. Least work, but readers of those languages end up reading English anyway.

The user picked 1.

## What each page holds

`README.md` (English) and the eight translations share one outline:

1. Title and one-line pitch (block mode and image mode).
2. The language switcher.
3. Badges (license, Minecraft Bedrock, latest release via the shields.io release badge so no page carries a version number, CI).
4. Demo images (block mode demo, the three MMD GIFs, holograms) with short captions.
5. A note that the project and these translations were made by AI, and the translations were not checked by native speakers.
6. Features.
7. Quick start: A. the showcase or a sample from the latest release (including turning on both behavior packs for the showcase); B. the web converter; C. the Windows app (FFmpeg is still needed separately in v6.44).
8. MMD dance (the new section, content as in Goal 4).
9. Image mode (what it is, block mode vs image mode table, the texture memory note).
10. Commands: the full tables for block mode (`/badapple:`) and image mode (`/badapple_img:`) on every page, so no reader is sent to a Japanese-only doc for them. `docs/SCREEN_COMMANDS.md` is linked only as "screen block commands (Japanese)". *(My call.)*
11. Requirements (Minecraft 1.26.10 or later, stable Script API only, no experimental toggles; older engines via the web converter's legacy target).
12. FAQ (short).
13. For developers: tests, building the EXE, links to `ARCHITECTURE.md`, and to `README.ja.md` for the roadmap, benchmarks and version history (Japanese).
14. Credits and license.

`README.ja.md` is today's `README.md` with the switcher added at the top, the "## English" section removed, the image mode heading and text without "試作", and the same MMD section in Japanese near the top (today's MMD notes inside the long usage section stay where they are).

Download names in the eight translations and in the English page do not carry a version (`BlockVideoPlayer-vX.Y.Z-showcase.mcaddon` with a link to the latest release), so a release does not have to edit ten files. The checksum examples, which name the exact zip, stay in `README.ja.md` and the English page, as today's tests expect.

## Working with the FFmpeg bundling branch

`feat/bundled-ffmpeg` (another session, cut from the same commit) will change "FFmpeg is needed separately" in the README. This branch lands first. On every page the FFmpeg requirement is one sentence in Quick start C (and the matching line in Requirements), worded without a version number, so the FFmpeg branch has one known place per page to change. The FFmpeg session is told, once this branch is merged, that its README change now covers ten pages plus `README.ja.md`. *(My call.)*

Links into the old Japanese `README.md` anchors (`docs/PERFORMANCE.md` → the benchmark section) are pointed at `README.ja.md`. `docs/RELEASING.md` is updated: the version badge and the checksum examples now live in `README.md` (English) and `README.ja.md`.

## Tests

- `tests/test_readme_languages.py` (from PR #111, updated for `README.md` = English, `README.ja.md` = Japanese): same switcher on all 10 pages; own language bold; every relative link and image exists.
- New in the same file: the nine non-Japanese pages have the same number of `##` sections; each of them contains the three MMD GIF paths, the commands `/badapple:play mmd`, `/badapple_img:mmdcamera` and `/badapple_img:play mmd_video`, and a link to the latest release; none says "experimental" (or its translation used today in that language's locale) next to image mode.
- `tests/test_docs_consistency.py` and `tests/test_gui_options.py`, `tests/test_r4_findings.py`: the checks that read Japanese wording move to `README.ja.md`; the checks with English wording (`(\d+) real block colors`) read `README.md`; the checksum check reads both.
- A test that the image pack's manifest description and the `web.group_image` / `settings.image_mode` / `web.image_mode` strings in all 10 locales no longer mark image mode as experimental.

## Left to the builder

The exact English wording and each translation; which demo images go first; how much of the FAQ to carry over; the exact test that spots "experimental" per language (from the strings removed from the locales).
