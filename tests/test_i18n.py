"""GUI の多言語対応 (locales/*.json と言語切替) のテスト。"""
import json
import os
import re
import string
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import gui_i18n  # noqa: E402
from gui_i18n import LOCALES, Translator, available_languages, language_from_locale_name  # noqa: E402

BASE = LOCALES["en"]
EXPECTED_LANGUAGES = {"ja", "en", "zh-CN", "zh-TW", "ko", "es", "pt-BR", "fr", "de", "ru"}


def placeholders(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_all_major_languages_present():
    assert EXPECTED_LANGUAGES <= set(LOCALES)
    assert [code for code, _ in available_languages()][:2] == ["ja", "en"]


@pytest.mark.parametrize("language", sorted(LOCALES))
def test_locale_has_same_keys_and_placeholders_as_english(language):
    data = LOCALES[language]
    assert set(data) == set(BASE), f"{language}: 不足 {set(BASE) - set(data)}, 余分 {set(data) - set(BASE)}"
    for key, text in data.items():
        assert text.strip(), f"{language}:{key} が空です"
        assert placeholders(text) == placeholders(BASE[key]), f"{language}:{key} のプレースホルダーが英語版と違います"


@pytest.mark.parametrize("language", sorted(LOCALES))
def test_option_labels_are_unique_within_a_language(language):
    """表示名から値を逆引きするため、同じ種類の選択肢で表示名が重複してはいけない"""
    data = LOCALES[language]
    for kind in ("palette", "dither", "device", "preset"):
        labels = [v for k, v in data.items() if k.startswith(kind + ".")]
        assert len(labels) == len(set(labels)), f"{language}:{kind} の表示名が重複しています"


def test_translator_formats_and_falls_back():
    assert Translator("ja")("info.version", version="1.2.3") == "パック版 v1.2.3"
    assert Translator("xx").language == "en"
    assert Translator("ja")("no.such.key") == "no.such.key"


@pytest.mark.parametrize("name, expected", [
    ("ja_JP", "ja"), ("Japanese_Japan", "ja"), ("en_US", "en"), ("zh_CN", "zh-CN"), ("zh-Hans-CN", "zh-CN"),
    ("zh_TW", "zh-TW"), ("zh_HK", "zh-TW"), ("ko_KR", "ko"), ("es_MX", "es"), ("pt_PT", "pt-BR"),
    ("fr_CA", "fr"), ("de_AT", "de"), ("ru_RU", "ru"), ("it_IT", "en"), (None, "en"),
])
def test_language_from_locale_name(name, expected):
    assert language_from_locale_name(name) == expected


def test_settings_roundtrip(tmp_path):
    path = tmp_path / "BlockVideoPlayer" / "settings.json"
    gui_i18n.save_settings({"language": "ko"}, path)
    assert gui_i18n.load_settings(path) == {"language": "ko"}
    assert gui_i18n.initial_language({"language": "ko"}) == "ko"
    assert gui_i18n.load_settings(tmp_path / "missing.json") == {}


def test_settings_survive_a_save_that_stops_halfway(tmp_path, monkeypatch):
    """作るたびに残り時間の履歴を保存する。書いている途中で止まっても、前の設定が残る (#260)。"""
    path = tmp_path / "BlockVideoPlayer" / "settings.json"
    gui_i18n.save_settings({"language": "ko"}, path)
    real = type(path).write_text

    def half(self, text, *args, **kwargs):
        real(self, text[: len(text) // 2], *args, **kwargs)
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(type(path), "write_text", half)
        gui_i18n.save_settings({"language": "de", "progress_history": {"a": [1.0] * 50}}, path)
    assert gui_i18n.load_settings(path) == {"language": "ko"}
    assert [f.name for f in path.parent.iterdir()] == ["settings.json"]      # 書きかけのファイルを残さない
    gui_i18n.save_settings({"language": "de"}, path)
    assert gui_i18n.load_settings(path) == {"language": "de"}


@pytest.mark.parametrize("text", ["[]", "3", "null", '"ja"', '{"language": ["ja"]}', '{"language": '])
def test_broken_settings_do_not_stop_the_start(tmp_path, text):
    path = tmp_path / "settings.json"
    path.write_text(text, encoding="utf-8")
    settings = gui_i18n.load_settings(path)
    assert isinstance(settings, dict)
    assert gui_i18n.initial_language(settings) in gui_i18n.LOCALES


@pytest.fixture
def app(monkeypatch, tmp_path):
    tk = pytest.importorskip("tkinter")
    monkeypatch.setattr(gui_i18n, "settings_path", lambda: tmp_path / "settings.json")
    import video_player_gui

    monkeypatch.setattr(video_player_gui, "load_settings", lambda: {})
    monkeypatch.setattr(video_player_gui, "save_settings", lambda settings: None)
    try:
        instance = video_player_gui.PackBuilderApp(language="ja")
    except tk.TclError:
        pytest.skip("ディスプレイが無い環境")
    instance.withdraw()
    yield instance
    instance.destroy()


def test_language_switch_keeps_user_input(app):
    app.video_tree.insert("", "end", values=("clip", "C:/videos/clip.mp4", "3"))
    app.palette_var.set(app.tr("palette.full"))
    app.dither_var.set(app.tr("dither.atkinson"))
    app.device_var.set(app.tr("device.directml"))
    app.mode_var.set(app.tr("mode.relief"))
    app.quality_var.set(app.tr("preset.ultra"))
    app._apply_quality_preset()
    app._append_log("hello log")

    for code, _name in available_languages():
        app.change_language(code)
        assert app.tr.language == code
        assert app.title() == app.tr("app.title")
        assert app._selected_values() == ("full", "atkinson", "directml", "relief")
        assert app.quality_var.get() == app.tr("preset.ultra")
        assert (app.width_var.get(), app.height_var.get()) == (256, 256)
        rows = [app.video_tree.item(i)["values"] for i in app.video_tree.get_children()]
        assert [str(v) for v in rows[0][:3]] == ["clip", "C:/videos/clip.mp4", "3"]
        # 「種類」の欄は、画面を作り直したときに新しい言語で書き直す (同じ言語なら作り直さない)
        assert [str(v) for v in rows[0][3:]] in ([], [app.tr("kind.video")])
        assert "hello log" in app.log.get("1.0", "end")
        assert app.build_button.cget("text") == app.tr("build.button")


# --- ゲーム内 (アドオン) の翻訳 ---

def lang_placeholders(text):
    return sorted(re.findall(r"%\d+", text))


@pytest.mark.parametrize("language", sorted(LOCALES))
def test_addon_strings_are_valid_lang_values(language):
    for key, text in LOCALES[language].items():
        if not key.startswith("addon."):
            continue
        assert "\n" not in text and "\r" not in text, f"{language}:{key} に改行があります (.lang は 1 行 1 項目)"
        assert "#" not in text, f"{language}:{key} の # はコメント扱いになる可能性があります"
        assert lang_placeholders(text) == lang_placeholders(BASE[key]), f"{language}:{key} の %n が英語版と違います"


def test_addon_lang_files_for_one_language():
    """言語を固定すると、その言語の文章を en_US.lang 1 つだけに入れる (どのゲーム言語でもその言語で表示される)。"""
    files = gui_i18n.addon_lang_files("ja")
    assert set(files) == {"texts/en_US.lang", "texts/languages.json"}
    assert json.loads(files["texts/languages.json"]) == ["en_US"]
    assert files["texts/en_US.lang"] == gui_i18n.addon_lang_files()["texts/ja_JP.lang"]
    assert len(files["texts/en_US.lang"]) < sum(len(c) for c in gui_i18n.addon_lang_files().values())


def test_addon_lang_files_cover_all_languages():
    files = gui_i18n.addon_lang_files()
    listed = json.loads(files["texts/languages.json"])
    assert "en_US" in listed and "ja_JP" in listed
    assert sorted(path[len("texts/"):-len(".lang")] for path in files if path.endswith(".lang")) == listed
    english = files["texts/en_US.lang"].splitlines()
    assert english and all(line.startswith("bvp.") and "=" in line for line in english)
    for path, content in files.items():
        if path.endswith(".lang"):
            assert [line.split("=", 1)[0] for line in content.splitlines()] == [line.split("=", 1)[0] for line in english], path


def test_in_game_texts_have_no_symbols_missing_from_the_minecraft_font():
    """ゲーム内の文字 (addon.*) に、Minecraft の文字フォントに無い記号 (矢印・技術記号・絵文字) を使わない。
    実機では ☒ の四角で表示される (2026-10-12 に録画で確認)。"""
    import json
    import re
    from pathlib import Path

    bad = re.compile("[\u2190-\u2bff\U0001F000-\U0001FAFF\uFE0F]")
    for path in (Path(__file__).resolve().parent.parent / "locales").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        found = {k: v for k, v in data.items() if k.startswith("addon.") and bad.search(v)}
        assert not found, (path.name, found)
        for k, v in data.items():
            if k.startswith("addon."):
                assert "  " not in v.replace("§", "") and not v.endswith(" "), (path.name, k, v)
