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
