"""README の各言語のテスト。

README.md は英語 (GitHub のリポジトリのページに出る)、README.ja.md は日本語の全文、ほかの 8 言語は英語と同じ中身の訳。
- 英語の README.md は決まった節の並びで、MMD の節 (3 つの GIF と showcase のコマンド) と、アドオンが登録するコマンドを全部載せる。
- 日本語の README.ja.md には英語の節が無く、MMD の節がある。
- README.md と README.ja.md の画像モード・MMD の説明に「試作 / experimental」が無い。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["README.md", "README.zh-CN.md", "README.zh-TW.md", "README.ja.md", "README.ko.md", "README.de.md",
         "README.fr.md", "README.es.md", "README.pt-BR.md", "README.ru.md"]
TRANSLATIONS = [page for page in PAGES if page not in ("README.md", "README.ja.md")]
MMD_GIFS = ["docs/images/showcase/mmd_block_figure.gif", "docs/images/showcase/mmd_glass_case.gif",
            "docs/images/showcase/mmd_rendered_video.gif"]
MMD_COMMANDS = ["/badapple:play mmd", "/badapple_img:mmdcamera", "/badapple_img:play mmd_video"]
LATEST_RELEASE = "https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest"
ENGLISH_OUTLINE = ["Quick start", "MMD dance", "Image mode", "Features", "Commands", "Requirements", "FAQ",
                   "For developers", "Credits and license"]
LABELS = re.compile(r"experimental|expérimental|experimentell|실험|实验|實驗|экспериментал|試験的|試作", re.I)


def read(page: str) -> str:
    return (ROOT / page).read_text(encoding="utf-8")


def sections(page: str) -> list[str]:
    """## の見出し (絵文字を除いた文字)。### は数えない。"""
    return [re.sub(r"^[^\w]+", "", title).strip()
            for title in re.findall(r"^## (.+)$", read(page), re.MULTILINE)]


def section_text(page: str, title: str) -> str:
    """見出しに title を含む ## の節の本文 (次の ## まで)。"""
    text = read(page)
    match = re.search(rf"^## [^\n]*{re.escape(title)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert match, f"{page}: 節「{title}」が無い"
    return match.group(1)


def _command_names(source: str, array: str) -> list[str]:
    body = re.search(rf"const {array} = \[(.*?)\n\s*\];", source, re.DOTALL).group(1)
    return re.findall(r'^\s*\["([a-z_]+)"', body, re.MULTILINE)


def registered_commands() -> tuple[set[str], set[str]]:
    """(ブロックモード, 画像モード) のアドオンが登録するコマンドの名前。"""
    main = read("main.js")
    image = read("image_mode/image_main.js")
    block = set(_command_names(main, "CUSTOM_COMMANDS")) | set(_command_names(main, "screenCommands"))
    return block, set(_command_names(image, "COMMANDS"))


def test_registered_commands_are_found():
    block, image = registered_commands()
    assert {"setup", "play", "stop", "screen", "screenset", "subtitles"} <= block
    assert {"setup", "play", "seek", "volume", "mmdcamera", "film"} <= image


def test_english_readme_has_the_shared_outline():
    assert sections("README.md") == ENGLISH_OUTLINE


def test_english_readme_has_the_mmd_section():
    mmd = section_text("README.md", "MMD dance")
    for item in MMD_GIFS + MMD_COMMANDS + [".pmx", ".vmd", ".bvh", "https://3d.nicovideo.jp/alicia/rule.html"]:
        assert item in read("README.md") if item in MMD_GIFS else item in mmd, item


def test_english_readme_lists_every_command():
    block, image = registered_commands()
    commands = section_text("README.md", "Commands")
    for name in block:
        assert f"/badapple:{name}" in commands, name
    for name in image:
        assert f"/badapple_img:{name}" in commands, name


def test_japanese_readme_has_no_english_section_and_has_the_mmd_section():
    text = read("README.ja.md")
    assert "\n## English\n" not in text
    mmd = section_text("README.ja.md", "MMD のダンス")
    for item in MMD_GIFS + MMD_COMMANDS:
        assert item in mmd, item


@pytest.mark.parametrize("page,titles", [
    ("README.md", ["MMD dance", "Image mode"]),
    ("README.ja.md", ["MMD のダンス"]),
])
def test_readme_does_not_call_image_mode_or_mmd_experimental(page, titles):
    for title in titles:
        assert not LABELS.search(section_text(page, title)), (page, title)
    text = read(page)
    image_heading = re.search(r"^#+ .*(?:Image mode|画像モード).*$", text, re.MULTILINE).group(0)
    assert not LABELS.search(image_heading), image_heading


# --- 10 言語のページがそろっていること (PR #111 のテストを README.md = 英語、README.ja.md = 日本語に合わせた) ---

BAR = re.compile(r'<p align="center">\s*((?:(?:<b>[^<]+</b>|<a href="[^"]+">[^<]+</a>)\s*·?\s*)+)</p>')
ITEM = re.compile(r'<b>([^<]+)</b>|<a href="([^"]+)">([^<]+)</a>')
EXPECTED_NAMES = ["English", "简体中文", "繁體中文", "日本語", "한국어", "Deutsch", "Français", "Español", "Português",
                  "Русский"]


def language_bar(page: str) -> list[tuple[str, str | None]]:
    """(表示名, リンク先。自分のページなら None) の一覧。"""
    match = BAR.search(read(page)[:3000])
    assert match, f"{page}: 上に言語の切り替えが無い"
    return [(bold, None) if bold else (name, href) for bold, href, name in ITEM.findall(match.group(1))]


def image_paths(page: str) -> set[str]:
    return set(re.findall(r'(docs/images/[^"\s)]+)', read(page)))


@pytest.mark.parametrize("page", PAGES)
def test_every_page_lists_all_languages_in_the_same_order(page):
    bar = language_bar(page)
    assert [name for name, _ in bar] == EXPECTED_NAMES
    targets = [href for _, href in bar]
    assert targets.count(None) == 1 and targets.index(None) == PAGES.index(page)   # 自分だけ太字
    for index, href in enumerate(targets):
        if href is not None:
            assert href == PAGES[index] and (ROOT / href).is_file(), href


@pytest.mark.parametrize("page", PAGES)
def test_relative_links_point_to_existing_files(page):
    links = re.findall(r'\]\(([^)#\s]+)(?:#[^)]*)?\)|src="([^"]+)"|href="([^"#]+)"', read(page))
    for groups in links:
        target = next(g for g in groups if g)
        if re.match(r"^[a-z]+:", target):
            continue  # https: など
        assert (ROOT / target).exists(), f"{page}: {target} が無い"


@pytest.mark.parametrize("page", TRANSLATIONS)
def test_translation_has_the_same_sections_and_images_as_english(page):
    assert len(sections(page)) == len(ENGLISH_OUTLINE)
    assert image_paths(page) == image_paths("README.md")


@pytest.mark.parametrize("page", TRANSLATIONS)
def test_translation_lists_every_command_and_the_mmd_shows(page):
    text = read(page)
    block, image = registered_commands()
    for name in block:
        assert f"/badapple:{name}" in text, name
    for name in image:
        assert f"/badapple_img:{name}" in text, name
    for item in MMD_COMMANDS + MMD_GIFS + [LATEST_RELEASE, ".pmx", ".vmd", ".bvh"]:
        assert item in text, item


@pytest.mark.parametrize("page", TRANSLATIONS)
def test_translation_names_no_version_and_no_experimental_label(page):
    text = read(page)
    assert not re.search(r"BlockVideoPlayer-[a-z0-9-]*v\d+\.\d+\.\d+", text)   # 版の番号は書かない (vX.Y.Z)
    # MMD と画像モードの節 (英語の並びの 2 番目と 3 番目)。「試験的な機能は不要」の文はほかの節にあるので見ない
    for body in nth_sections(page, [1, 2]):
        assert not LABELS.search(body)


def nth_sections(page: str, indexes: list[int]) -> list[str]:
    """## の節の本文を、並びの番号で取り出す (見出しの行も含める)。"""
    parts = re.split(r"(?=^## )", read(page), flags=re.MULTILINE)[1:]
    return [parts[i] for i in indexes]


# --- 最後のレビューで足したもの: 訳のページが数字や画面の文言で遅れたら止める ---

def _locale(page: str) -> dict:
    import json
    lang = "en" if page == "README.md" else page[len("README."):-len(".md")]
    return json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("page", TRANSLATIONS)
def test_translation_names_the_current_block_color_count(page):
    from mvcodec.color import OPAQUE_BLOCKS
    features = nth_sections(page, [3])[0]   # 英語の並びの 4 番目 (Features)
    assert re.search(rf"(?<!\d){len(OPAQUE_BLOCKS)}(?!\d)", features), "ブロックの色数が今の値でない"


@pytest.mark.parametrize("page", TRANSLATIONS)
def test_translation_faq_names_the_device_log_line_as_shown_in_that_language(page):
    # ログの行は画面の言語で出る (convert.device_gpu)。FAQ はその言語での表示名で案内する
    label = _locale(page)["convert.device_gpu"].removeprefix("[MVCodec] ").split("{gpu}")[0].strip()
    faq = nth_sections(page, [6])[0]
    assert label in faq, label
