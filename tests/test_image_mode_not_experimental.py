"""画像モードを「試作 / experimental」と呼ばないことのテスト (v6.44.0 の後に正式な機能にした)。

画面の文言 (10 言語)・ブラウザ版の HTML の既定の文・パックの説明文・CLI の文・docs/IMAGE_MODE.md を見る。
画質の段の名前 `--figure-preset experimental` は名前なので残す (ここでは見ない)。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import convert_image_mode

ROOT = Path(__file__).resolve().parents[1]
LABELS = re.compile(r"experimental|expérimental|experimentell|실험|实验|實驗|экспериментал|試験的|試作", re.I)
IMAGE_MODE_KEYS = ("web.group_image", "settings.image_mode", "web.image_mode")


@pytest.mark.parametrize("path", sorted((ROOT / "locales").glob("*.json")), ids=lambda p: p.stem)
def test_locale_image_mode_strings_are_not_experimental(path):
    texts = json.loads(path.read_text(encoding="utf-8"))
    for key in IMAGE_MODE_KEYS:
        assert not LABELS.search(texts[key]), (path.name, key, texts[key])


def test_web_fallback_text_is_not_experimental():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    for key in ("web.group_image", "web.image_mode"):
        text = re.search(rf'data-i18n="{re.escape(key)}">([^<]*)<', html).group(1)
        assert not LABELS.search(text), (key, text)


def test_image_pack_manifest_is_not_experimental():
    bp, rp = convert_image_mode.manifests("bvpimg", "Test")
    for manifest in (bp, rp):
        assert not LABELS.search(manifest["header"]["description"]), manifest["header"]["description"]


def test_image_mode_doc_and_cli_have_no_experimental_label():
    assert "試作" not in (ROOT / "docs" / "IMAGE_MODE.md").read_text(encoding="utf-8")
    source = (ROOT / "convert_image_mode.py").read_text(encoding="utf-8")
    assert "試作" not in source and "(experimental)" not in source
    assert "試作" not in (ROOT / "image_mode" / "impostor.py").read_text(encoding="utf-8")


def test_testing_doc_does_not_call_image_mode_experimental():
    assert "試作の画像モード" not in (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
