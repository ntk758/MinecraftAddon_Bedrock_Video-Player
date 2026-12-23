"""GUI の多言語対応。翻訳は locales/<言語コード>.json に置く (キーは en.json が基準)。"""
from __future__ import annotations

import contextlib
import json
import locale
import os
import sys
from pathlib import Path

LOCALE_DIR = Path(__file__).resolve().parent / "locales"
FALLBACK_LANGUAGE = "en"
# 言語選択欄での並び順
LANGUAGE_ORDER = ("ja", "en", "zh-CN", "zh-TW", "ko", "es", "pt-BR", "fr", "de", "ru")


def load_locales(locale_dir: Path = LOCALE_DIR) -> dict[str, dict[str, str]]:
    locales = {}
    for path in sorted(locale_dir.glob("*.json")):
        locales[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return locales


LOCALES = load_locales()


def available_languages() -> list[tuple[str, str]]:
    """[(言語コード, その言語での表示名), ...]"""
    codes = [c for c in LANGUAGE_ORDER if c in LOCALES] + sorted(c for c in LOCALES if c not in LANGUAGE_ORDER)
    return [(code, LOCALES[code].get("_language_name", code)) for code in codes]


def fit_comboboxes(container) -> None:
    """container の中 (孫も) の Combobox を、どの選択肢の文字も切れない幅に広げる (狭めはしない)。

    Combobox の幅は「0」の字の幅の数。全角の文字は約 2 倍の幅なので、文字数で決めた幅では日本語・中国語・韓国語や長い翻訳
    (スペイン語・ドイツ語など) の選択肢が切れていた (日本語の「対象」は「…(Tier 2、22」で切れていた)。"""
    import math
    import tkinter.font as tkfont
    from tkinter import ttk

    for child in container.winfo_children():
        values = child.cget("values") if isinstance(child, ttk.Combobox) else ()
        if values:
            font = tkfont.nametofont(str(child.cget("font")) or "TkTextFont", root=child)
            zero = max(font.measure("0"), 1)
            need = max(math.ceil(font.measure(str(value)) / zero) for value in values)
            if need > int(child.cget("width")):
                child.configure(width=need)
        fit_comboboxes(child)


class Translator:
    def __init__(self, language: str) -> None:
        self.language = language if language in LOCALES else FALLBACK_LANGUAGE

    def __call__(self, key: str, **kwargs) -> str:
        text = LOCALES.get(self.language, {}).get(key)
        if text is None:
            text = LOCALES.get(FALLBACK_LANGUAGE, {}).get(key, key)
        return text.format(**kwargs) if kwargs else text


def language_from_locale_name(name: str | None) -> str:
    """'ja_JP' / 'zh-Hant-TW' / 'Japanese_Japan' などから対応言語コードを返す。"""
    if not name:
        return FALLBACK_LANGUAGE
    normalized = name.replace("-", "_").lower()
    if normalized.startswith(("zh_tw", "zh_hk", "zh_mo", "zh_hant", "chinese (traditional)")):
        return "zh-TW"
    if normalized.startswith(("zh", "chinese")):
        return "zh-CN"
    if normalized.startswith(("pt", "portuguese")):
        return "pt-BR"
    aliases = {
        "japanese": "ja", "english": "en", "korean": "ko", "spanish": "es",
        "french": "fr", "german": "de", "russian": "ru",
    }
    for word, code in aliases.items():
        if normalized.startswith(word):
            return code
    base = normalized.split("_")[0]
    return base if base in LOCALES else FALLBACK_LANGUAGE


def detect_system_language() -> str:
    """OS の表示言語から対応言語を選ぶ (対応外なら英語)。"""
    if sys.platform == "win32":
        try:
            import ctypes
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            name = locale.windows_locale.get(lang_id)
            if name:
                return language_from_locale_name(name)
        except Exception:
            pass
    for env in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(env):
            return language_from_locale_name(os.environ[env])
    try:
        return language_from_locale_name(locale.getlocale()[0])
    except Exception:
        return FALLBACK_LANGUAGE


def settings_path() -> Path:
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        base = Path(os.environ["APPDATA"])
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "BlockVideoPlayer" / "settings.json"


def load_settings(path: Path | None = None) -> dict:
    try:
        settings = json.loads((path or settings_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def save_settings(settings: dict, path: Path | None = None) -> None:
    """設定を保存する。隣に書いてから置き換えるので、途中で止まっても前の設定が残る (作るたびに履歴を保存する)。"""
    path = path or settings_path()
    draft = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        draft.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(draft, path)
    except OSError:
        # 保存できなくても GUI は動かす
        with contextlib.suppress(OSError):
            draft.unlink(missing_ok=True)


def initial_language(settings: dict | None = None) -> str:
    """保存済みの言語 → OS の言語 → 英語 の順に決める。"""
    saved = (settings if settings is not None else load_settings()).get("language")
    if isinstance(saved, str) and saved in LOCALES:
        return saved
    return detect_system_language()


# ---------------------------------------------------------------------------
# ゲーム内 (アドオン) の翻訳: locales/*.json の "addon.*" から Bedrock の texts/*.lang を作る
# ---------------------------------------------------------------------------

ADDON_KEY_PREFIX = "addon."
LANG_KEY_PREFIX = "bvp."
# GUI の言語コード -> Minecraft の言語コード (同じ言語の地域違いにも同じ翻訳を使う)
MINECRAFT_LOCALES = {
    "en": ("en_US", "en_GB"),
    "ja": ("ja_JP",),
    "zh-CN": ("zh_CN",),
    "zh-TW": ("zh_TW",),
    "ko": ("ko_KR",),
    "es": ("es_ES", "es_MX"),
    "pt-BR": ("pt_BR", "pt_PT"),
    "fr": ("fr_FR", "fr_CA"),
    "de": ("de_DE",),
    "ru": ("ru_RU",),
}


def _lang_file_content(language: str, key_prefix: str = ADDON_KEY_PREFIX, lang_prefix: str = LANG_KEY_PREFIX) -> str:
    lines = [
        f"{lang_prefix}{key[len(key_prefix):]}={text}"
        for key, text in LOCALES[language].items()
        if key.startswith(key_prefix)
    ]
    return "\n".join(lines) + "\n"


def addon_lang_files(only_language: str | None = None, key_prefix: str = ADDON_KEY_PREFIX,
                     lang_prefix: str = LANG_KEY_PREFIX) -> dict[str, str]:
    """{"texts/en_US.lang": 内容, ..., "texts/languages.json": 内容} を返す。

    Minecraft は翻訳の無い言語では en_US を使うため、en_US は必ず含める。
    only_language を指定すると、その言語の文章を en_US.lang 1 つだけに入れる。どのゲーム言語のプレイヤーにも
    en_US が使われるので、全員がその言語で表示され、パックも少し小さくなる。
    key_prefix と lang_prefix を変えると、別の組の文 (画像モードの imgaddon.* → bvpimg.* など) を作る。
    """
    if only_language is not None:
        language = only_language if only_language in LOCALES else FALLBACK_LANGUAGE
        return {
            "texts/en_US.lang": _lang_file_content(language, key_prefix, lang_prefix),
            "texts/languages.json": json.dumps(["en_US"], indent=2) + "\n",
        }
    files = {}
    for language, mc_codes in MINECRAFT_LOCALES.items():
        if language not in LOCALES:
            continue
        content = _lang_file_content(language, key_prefix, lang_prefix)
        for code in mc_codes:
            files[f"texts/{code}.lang"] = content
    codes = sorted(path[len("texts/"):-len(".lang")] for path in files)
    files["texts/languages.json"] = json.dumps(codes, indent=2) + "\n"
    return files
