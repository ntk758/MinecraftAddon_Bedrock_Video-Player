"""字幕のファイル (.srt・.vtt) を読み、ゲームの中で出す形 [(始まりのミリ秒, 終わりのミリ秒, 文)] にする。

Windows 版の GUI とブラウザ版 (Pyodide) の両方で使う。壊れたファイルでも例外を出さず、字幕を空にして警告を返す
(字幕のせいでアドオンが作れなくならないように)。
"""
from __future__ import annotations

import html
import re
from pathlib import Path

# 1 つの字幕の長さ・行の数と、1 本の動画の字幕の数の上限 (actionbar に収まり、アドオンが大きくなりすぎないように)
MAX_CUE_CHARS = 200
MAX_CUE_LINES = 2
MAX_CUES = 5000
SUBTITLE_SUFFIXES = (".srt", ".vtt")

_TIME = r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})"
_TIMING = re.compile(rf"^\s*{_TIME}\s*-->\s*{_TIME}")
# 取るのは字幕のファイルで使うタグだけ。前は < と > の間を全部取っていて、「x < y and y > z」の真ん中が消えた。
#   .srt と HTML: <i>・</i>・<br>・<font color=…>・<span class=…>
#   .vtt: クラス付き (<c.yellow>)・話す人と言語 (<v 名前>・<lang en>)・カラオケの時刻 (<00:01.500>)
#   {\\…} は ASS の指定 (位置など)
_TAG = re.compile(
    r"</?(?:i|b|u|s|c|ruby|rt|em|strong|br|p|div|span|font|v|lang)(?:\.[^\s<>]*)?\s*/?>"
    r"|<(?:p|div|span|font|br)\s+[a-z-]+\s*=[^<>]*>"
    r"|<(?:v|lang)(?:\.[^\s<>]*)?\s[^<>]*>"
    r"|<(?:\d+:)?\d{1,2}:\d{2}\.\d{3}>"
    r"|\{\\[^}]*\}", re.IGNORECASE)


def _decode(data: bytes) -> str | None:
    """UTF-8 (BOM 有り無し)・BOM のある UTF-16・Shift_JIS の順に試す。どれでも読めなければ None。"""
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    for encoding in ("utf-8", "cp932"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def _ms(hours: str | None, minutes: str, seconds: str, fraction: str) -> int:
    return ((int(hours or 0) * 60 + int(minutes)) * 60 + int(seconds)) * 1000 + int(fraction.ljust(3, "0")[:3])


def _clean(lines: list[str], vtt: bool) -> str:
    """タグを取り、空の行を除き、2 行まで (3 行目からは 2 行目に空白でつなぐ)、200 文字まで。"""
    kept = []
    for line in lines:
        text = _TAG.sub("", line)
        if vtt:
            text = html.unescape(text)
        text = text.strip()
        if text:
            kept.append(text)
    return _fit(kept)


def _fit(kept: list[str]) -> str:
    """行を MAX_CUE_LINES 行まで、全体を MAX_CUE_CHARS 文字までにする。"""
    if len(kept) > MAX_CUE_LINES:
        kept = kept[:MAX_CUE_LINES - 1] + [" ".join(kept[MAX_CUE_LINES - 1:])]
    text = "\n".join(kept)
    if len(text) > MAX_CUE_CHARS:
        text = text[:MAX_CUE_CHARS - 1] + "…"
    return text


def load_subtitles(data: bytes, name: str) -> tuple[list[tuple[int, int, str]], list[str]]:
    """字幕のファイルの中身を読む。返すのは (字幕の並び, 警告の文の並び)。"""
    text = _decode(data)
    if text is None:
        return [], [f"字幕のファイルの文字コードが分かりません / cannot read the subtitle file's text encoding: {name}"]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    vtt = name.lower().endswith(".vtt") or text.lstrip().startswith("WEBVTT")
    cues = []
    backward = 0
    for block in re.split(r"\n\s*\n", text):
        lines = block.strip("\n").split("\n")
        # 空行が抜けて 1 つの塊に字幕が続いていても、時刻の行ごとに分ける
        timings = [(i, m) for i, m in enumerate(_TIMING.match(line) for line in lines) if m]
        for n, (timing_at, match) in enumerate(timings):
            following = timings[n + 1][0] if n + 1 < len(timings) else len(lines)
            body = lines[timing_at + 1:following]
            if n + 1 < len(timings) and body and body[-1].strip().isdigit():
                body = body[:-1]  # 次の字幕の番号
            start, end = _ms(*match.groups()[:4]), _ms(*match.groups()[4:])
            if end <= start:
                backward += 1
                continue
            cue_text = _clean(body, vtt)
            if cue_text:
                cues.append((start, end, cue_text))
    warnings = []
    if backward:
        warnings.append(f"終わりが始まりより前の字幕を {backward} 個飛ばしました / "
                        f"skipped {backward} subtitles that end before they start: {name}")
    if not cues:
        warnings.append(f"字幕が 1 つも見つかりません / no subtitles were found in: {name}")
    cues.sort(key=lambda cue: cue[0])
    if len(cues) > MAX_CUES:
        warnings.append(f"字幕が多すぎるので {MAX_CUES} 個までにしました / kept the first {MAX_CUES} of {len(cues)} subtitles: {name}")
        cues = cues[:MAX_CUES]
    return cues, warnings


def edited_cues(rows) -> list | None:
    """画面で直した字幕 [[始まり, 終わり, 文], ...] (ミリ秒) を、ファイルから読んだものと同じ決まりにそろえる。1 つも無ければ None。"""
    cues = []
    for row in rows:
        try:
            start, end, text = row
            start, end = max(0, round(start)), round(end)
        except (TypeError, ValueError):
            continue
        text = _fit([line.strip() for line in str(text).splitlines() if line.strip()])
        if end > start and text:
            cues.append((start, end, text))
    cues.sort(key=lambda cue: cue[0])
    return cues[:MAX_CUES] or None


def trim_cues(cues, start: int, length: int) -> list:
    """動画の start から length ミリ秒だけを使うときの字幕。その間に出るものだけを、切り出した動画の時刻にして返す。"""
    kept = [(max(0, a - start), min(length, b - start), text) for a, b, text in cues]
    return [(a, b, text) for a, b, text in kept if b > a]


def find_subtitle_file(video: Path) -> Path | None:
    """動画と同じフォルダの、同じ名前の .srt (無ければ .vtt)。拡張子の大文字小文字は問わない。"""
    video = Path(video)
    try:
        siblings = {p.name.lower(): p for p in video.parent.iterdir() if p.is_file()}
    except OSError:
        return None
    for suffix in SUBTITLE_SUFFIXES:
        found = siblings.get((video.stem + suffix).lower())
        if found:
            return found
    return None


def subtitle_for(video: Path, choices: dict) -> Path | None:
    """動画の字幕のファイル。choices (動画のパスの文字列 → 選んだファイル、None は外した) に有ればそれ、無ければ横のファイル。"""
    key = str(video)
    if key in choices:
        return Path(choices[key]) if choices[key] is not None else None
    return find_subtitle_file(video)


def read_subtitles_for(video: Path, choices: dict, log) -> list | None:
    """動画の字幕を読む。無い・読めない・1 つも無いときは None (理由は log に出す。例外は出さない)。"""
    path = subtitle_for(video, choices)
    if path is None:
        return None
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        log(f"字幕のファイルを読めません / cannot read the subtitle file: {path} ({e})")
        return None
    return cues_from_upload(data, Path(path).name, log)


def cues_from_upload(data: bytes, name: str, log) -> list | None:
    """選んだ (ブラウザ版なら落とした) 字幕のファイルの中身を読む。警告と、いくつ読めたかを log に出す。1 つも無ければ None。"""
    cues, warnings = load_subtitles(bytes(data), name)
    for warning in warnings:
        log(warning)
    if not cues:
        return None
    log(f"字幕: {name} ({len(cues)} 個) / subtitles: {name} ({len(cues)})")
    return cues
