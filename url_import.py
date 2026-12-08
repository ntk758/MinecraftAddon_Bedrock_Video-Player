"""URL から動画を取り込む (スクリーンシステムの Phase 5、案 A。docs/superpowers/specs/2026-12-05-screen-phase5-url-import-design.md)。

- 受け付けるのは、動画のファイルを直接指す http / https の URL だけ。動画サイトのページの URL は解かない (yt-dlp は使わない)
- 新しい依存は足さない。取得は標準の urllib。シェルは通さず、URL は FFmpeg に渡さない (渡すのは保存したファイルのパスだけ)
- 保存するファイル名はこちらで決める (download_<時刻>.<拡張子>)。応答の Content-Disposition の名前は使わない
- 上限 (既定 2 GiB) を超えたら・途中で止めたら・失敗したら、書きかけのファイルを消す
- リダイレクトは 5 回まで。https から http へ、http(s) 以外へのリダイレクトは断る
- ログに書くのは URL のホストだけ (問い合わせの部分に鍵や個人の情報が入ることがあるため)
- 失敗は UrlImportError (key は画面の文言のキー: url.bad_url・url.too_big・url.not_video・url.failed・url.canceled)
"""
from __future__ import annotations

import http.client
import re
import subprocess
import time
import urllib.error
from typing import BinaryIO
import urllib.request
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

ALLOWED_SCHEMES = ("https", "http")
MAX_URL_LENGTH = 2048
MAX_BYTES = 2 * 1024 ** 3
MAX_REDIRECTS = 5
CHUNK_BYTES = 1 << 16
USER_AGENT = "BlockImageVideoPlayer-PackBuilder"
# Content-Type から拡張子。分からなければ URL の末尾 (VIDEO_SUFFIXES のどれかなら)、それも無ければ .bin
CONTENT_TYPES = {"video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov", "video/x-matroska": ".mkv",
                 "video/matroska": ".mkv", "video/x-msvideo": ".avi", "video/avi": ".avi", "video/mpeg": ".mpg",
                 "video/ogg": ".ogv", "video/x-flv": ".flv", "video/3gpp": ".3gp"}
# 動画でないと分かる型。プレイリスト (HLS・DASH) は ffmpeg が別の URL やローカルのファイルを読みに行くので断る
REFUSED_TYPES = ("text/", "application/vnd.apple.mpegurl", "application/x-mpegurl", "audio/mpegurl",
                 "audio/x-mpegurl", "application/dash+xml")
# 取り込んだファイルは、頭がこの入れ物のものだけ通す (_is_video_container)。HEAD_BYTES までためて確かめる
HEAD_BYTES = 1024
MP4_BOXES = (b"ftyp", b"moov", b"mdat", b"free", b"wide", b"skip", b"pnot", b"uuid", b"junk")
VIDEO_SUFFIXES = (".mp4", ".m4v", ".webm", ".mov", ".mkv", ".avi", ".mpg", ".mpeg", ".ogv", ".flv", ".3gp")


class UrlImportError(Exception):
    """取り込みの失敗。key は画面の文言のキー、detail はログに出してよい短い説明 (URL は入れない)。"""

    def __init__(self, key: str, detail: str = ""):
        super().__init__(f"{key}: {detail}" if detail else key)
        self.key = key
        self.detail = detail


def validate_url(text) -> str:
    """http / https の URL だけを通す (前後の空白は取る)。空白・改行入り・2048 字を超えるもの・ホスト無しは断る。"""
    if not isinstance(text, str):
        raise UrlImportError("url.bad_url")
    url = text.strip()
    if not url or len(url) > MAX_URL_LENGTH or any(c.isspace() or ord(c) < 0x20 or ord(c) == 0x7F for c in url):
        raise UrlImportError("url.bad_url")
    try:
        parts = urlsplit(url)
        host = parts.hostname
        # 数字でない・0〜65535 の外のポートは ValueError (取得まで進むと http.client.InvalidURL がそのまま出ていた)
        parts.port  # noqa: B018
    except ValueError:
        raise UrlImportError("url.bad_url") from None
    if parts.scheme.lower() not in ALLOWED_SCHEMES or not host:
        raise UrlImportError("url.bad_url")
    return url


def host_for_log(url: str) -> str:
    """ログに書くためのホスト名だけ (利用者名・パスワード・パス・問い合わせは落とす)。読めなければ "?"。"""
    try:
        return urlsplit(url).hostname or "?"
    except (ValueError, AttributeError):
        return "?"


def can_download(url_text: str, rights_checked: bool) -> bool:
    """「取得」を押せるか: URL が入っていて、権利のチェックが入っているとき。"""
    return bool(rights_checked) and bool((url_text or "").strip())


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """リダイレクトは MAX_REDIRECTS 回まで (6 回目で urllib が HTTPError を出す)。http(s) 以外・https → http は断る。"""

    max_redirections = MAX_REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        scheme = urlsplit(newurl).scheme.lower()
        if scheme not in ALLOWED_SCHEMES:
            raise UrlImportError("url.failed", f"redirect to {scheme or '?'}")
        if urlsplit(req.full_url).scheme.lower() == "https" and scheme == "http":
            raise UrlImportError("url.failed", "redirect from https to http")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _suffix_for(content_type: str, url: str) -> str:
    kind = (content_type or "").split(";", 1)[0].strip().lower()
    if kind in CONTENT_TYPES:
        return CONTENT_TYPES[kind]
    try:
        suffix = PurePosixPath(urlsplit(url).path).suffix.lower()
    except ValueError:
        suffix = ""
    return suffix if suffix in VIDEO_SUFFIXES else ".bin"


def _new_file(dest_dir: Path, suffix: str, now) -> tuple[Path, BinaryIO]:
    """dest_dir の中に、まだ無い名前 download_<時刻>[_n]<拡張子> のファイルを作って開く (上書きしない)。"""
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(now()))
    for n in range(1, 1000):
        path = dest_dir / (f"download_{stamp}{suffix}" if n == 1 else f"download_{stamp}_{n}{suffix}")
        try:
            return path, open(path, "xb")
        except FileExistsError:
            continue
    raise UrlImportError("url.failed", "no free file name")


def download_video(url: str, dest_dir: Path, max_bytes: int = MAX_BYTES, timeout: float = 30, progress=None,
                   cancel=None, now=time.time) -> Path:
    """URL のファイルを dest_dir に保存して、そのパスを返す。

    progress(done, total) は読み進めるたびに呼ぶ (total は分からなければ None)。cancel() が真を返したら止める。
    失敗・上限超え・中止では書きかけのファイルを消して UrlImportError を出す。"""
    url = validate_url(url)
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(SafeRedirectHandler())
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    path = None
    try:
        with opener.open(request, timeout=timeout) as response:
            final_url = response.geturl() or url
            if urlsplit(final_url).scheme.lower() not in ALLOWED_SCHEMES:
                raise UrlImportError("url.failed", "unexpected scheme")
            length = response.headers.get("Content-Length")
            total = int(length) if length and length.isdigit() else None
            if total is not None and total > max_bytes:
                raise UrlImportError("url.too_big", f"{total} bytes")
            content_type = response.headers.get("Content-Type", "")
            if content_type.split(";")[0].strip().lower().startswith(REFUSED_TYPES):
                raise UrlImportError("url.not_video", content_type)
            path, out = _new_file(dest_dir, _suffix_for(content_type, final_url), now)
            done = 0
            head = b""  # 頭を HEAD_BYTES まで (か終わりまで) ためて、動画の入れ物か確かめてから書く
            with out:
                while True:
                    if cancel is not None and cancel():
                        raise UrlImportError("url.canceled")
                    chunk = response.read(CHUNK_BYTES)
                    if head is not None:
                        head += chunk
                        if chunk and len(head) < HEAD_BYTES:
                            continue
                        if not _is_video_container(head):
                            raise UrlImportError("url.not_video", "not a known video container")
                        chunk, head = head, None
                    if not chunk:
                        break
                    done += len(chunk)
                    if done > max_bytes:
                        raise UrlImportError("url.too_big", f"over {max_bytes} bytes")
                    out.write(chunk)
                    if progress is not None:
                        progress(done, total)
            if total is not None and done < total:
                raise UrlImportError("url.failed", "connection closed early")
        return path
    except UrlImportError:
        _remove(path)
        raise
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as error:
        # HTTPException: chunked の応答が途中で切れた (IncompleteRead) など。OSError ではないので、以前は書きかけの
        # ファイルが残り、UrlImportError でない例外が外に出ていた
        _remove(path)
        detail = f"HTTP {error.code}" if isinstance(error, urllib.error.HTTPError) else type(error).__name__
        raise UrlImportError("url.failed", detail) from None


def _is_video_container(head: bytes) -> bool:
    """頭が、知っている動画の入れ物 (MP4/MOV/3GP・Matroska/WebM・AVI・MPEG-PS・MPEG-TS・Ogg・FLV) か。

    断る形を数える (プレイリストの頭など) と、ID3 のタグを前に付けるなどで抜けられる。ffmpeg は頭で形式を決め、
    HLS・ffconcat などは中に書かれた URL やファイルを読みに行くので、知っている入れ物の頭だけを通す。"""
    if len(head) >= 8 and head[4:8] in MP4_BOXES:
        return True
    if head.startswith((b"\x1a\x45\xdf\xa3", b"OggS", b"FLV\x01", b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3")):
        return True
    if head.startswith(b"RIFF") and head[8:12] == b"AVI ":
        return True
    # MPEG-TS: 188 バイトごとに 0x47 (見える所まで、少なくとも 2 つ)
    syncs = range(0, min(len(head), 188 * 4), 188)
    return len(syncs) >= 2 and all(head[i] == 0x47 for i in syncs)


# ffmpeg が選んでよい形式 (ffmpeg -i の「Input #0, <形式>, from」の <形式>)。HLS・DASH・concat などは中に書かれた
# URL やファイルを開くので、ここに無い形式は動画として扱わない
VIDEO_FORMATS = {"mov,mp4,m4a,3gp,3g2,mj2", "matroska,webm", "avi", "mpeg", "mpegts", "mpegvideo", "ogg", "flv"}
_INPUT_FORMAT = re.compile(r"^Input #0, (.+?), from ", re.MULTILINE)


def ffmpeg_picks_video_format(path: Path, ffmpeg: str, run=subprocess.run, **kwargs) -> bool:
    """ffmpeg がこのファイルに選ぶ形式が動画の入れ物か。頭の確かめ (_is_video_container) は先に断るためのもので、
    あとで変換する ffmpeg と同じ判定をここで使う (同じファイル・同じ名前なら同じ形式を選ぶ)。

    -protocol_whitelist file で、このときに中の http などを開かせない。"""
    try:
        result = run([ffmpeg, "-hide_banner", "-protocol_whitelist", "file", "-i", str(path)], capture_output=True,
                     text=True, encoding="utf-8", errors="replace", timeout=30, **kwargs)
    except (OSError, subprocess.SubprocessError):
        return False
    match = _INPUT_FORMAT.search(result.stderr or "")
    return bool(match) and match.group(1) in VIDEO_FORMATS


def _remove(path) -> None:
    if path is None:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def probe_downloaded(path: Path, probe) -> dict:
    """取得したファイルに映像があるか確かめる。probe(path) は (幅, 高さ) か None を返す関数
    (Windows 版は video_player_gui.probe_video_size。ffmpeg -i で読む)。映像が無ければファイルを消して url.not_video。"""
    size = probe(path)
    if not size:
        _remove(path)
        raise UrlImportError("url.not_video")
    width, height = size
    return {"width": int(width), "height": int(height)}


def cleanup_downloads(entries) -> None:
    """[(path, keep)] のうち、残すにしていないファイルを消す (画面を閉じるとき)。無いファイルは飛ばす。"""
    for path, keep in entries:
        if not keep:
            _remove(path)
