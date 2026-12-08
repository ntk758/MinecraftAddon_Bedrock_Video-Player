"""url_import.py (URL から動画を取り込む、スクリーンシステムの Phase 5 の案 A) のテスト。

ネットワークは使わない。テストの中で手元の HTTP サーバー (http.server) を立てる。
"""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from urllib.request import Request

import pytest

import url_import as ui

MP4_HEAD = b'\0\0\0\x18ftypmp42'   # MP4 の頭 (取り込みは動画の入れ物の頭だけを通す)
VIDEO = MP4_HEAD + bytes(range(256)) * 4096          # 約 1 MiB
BIG = 3 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, body: bytes, content_type="video/mp4", extra=(), length=True):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        if length:
            self.send_header("Content-Length", str(len(body)))
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        path = self.path
        if path == "/video.mp4":
            self._send(VIDEO)
        elif path == "/octet/clip.webm":
            self._send(VIDEO, "application/octet-stream")
        elif path == "/unknown":
            self._send(VIDEO, "application/octet-stream")
        elif path == "/big":
            self._send(MP4_HEAD + b"\0" * BIG)
        elif path == "/big-no-length":
            # Content-Length を言わずに上限より多く送る
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(MP4_HEAD)
                for _ in range(BIG // 65536):
                    self.wfile.write(b"\0" * 65536)
            except (ConnectionError, OSError):
                pass
        elif path == "/evil":
            self._send(VIDEO, "video/mp4", [("Content-Disposition", 'attachment; filename="../../evil.exe"')])
        elif path == "/playlist.mp4":
            # 拡張子と型は動画でも、中身は HLS のプレイリスト (ffmpeg が別の URL やローカルのファイルを読みに行く)
            self._send(b"#EXTM3U\n#EXTINF:1,\nfile:///C:/Windows/win.ini\n")
        elif path == "/concat":
            self._send(b"ffconcat version 1.0\nfile 'C:/Windows/win.ini'\n", "application/octet-stream")
        elif path == "/playlist-binary-tail":
            # 頭はプレイリスト、後ろに 0 のバイト (文字だけかを見るだけでは通ってしまう)
            self._send(b"#EXTM3U\n#EXT-X-VERSION:3\nhttp://127.0.0.1/a.ts\n" + b"\0" * 2048)
        elif path == "/xml":
            self._send(b"  <?xml version='1.0'?><MPD>" + b"\0\1" * 600, "application/octet-stream")
        elif path == "/id3-playlist":
            # ID3 のタグの後ろにプレイリスト (ffmpeg はタグを飛ばして頭を見る)
            self._send(b"ID3\x04\x00\x00\x00\x00\x00\x0a" + b"\0" * 10 + b"#EXTM3U\nfile:///C:/Windows/win.ini\n" + b"\0" * 600,
                       "application/octet-stream")
        elif path == "/random-binary":
            self._send(bytes(range(256)) * 8, "application/octet-stream")
        elif path == "/m3u8-type":
            self._send(VIDEO, "application/vnd.apple.mpegurl")
        elif path == "/text":
            self._send(b"hello", "text/plain")
        elif path == "/missing":
            self.send_response(404)
            self.end_headers()
        elif path.startswith("/hop/"):
            n = int(path.rsplit("/", 1)[1])
            if n == 0:
                self._send(VIDEO)
            else:
                self.send_response(302)
                self.send_header("Location", f"/hop/{n - 1}")
                self.end_headers()
        elif path == "/chunked-cut":
            # chunked で送り、2 つ目のまとまりの途中で切る (http.client は IncompleteRead を出す。OSError ではない)
            self.protocol_version = "HTTP/1.1"
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"10000\r\n" + MP4_HEAD + b"\0" * (0x10000 - len(MP4_HEAD)) + b"\r\n" + b"10000\r\n" + b"\0" * 100)
            self.wfile.flush()
            self.close_connection = True
        elif path == "/to-file":
            self.send_response(302)
            self.send_header("Location", "file:///C:/Windows/win.ini")
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()


@pytest.fixture(scope="module")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


# --- validate_url ---

@pytest.mark.parametrize("text", ["https://example.com/a.mp4", "http://example.com/a.mp4",
                                  "  https://example.com/a.mp4  "])
def test_good_urls_pass(text):
    assert ui.validate_url(text) == text.strip()


@pytest.mark.parametrize("text", ["file:///C:/a.mp4", "ftp://example.com/a.mp4", "javascript:alert(1)", "",
                                  "https://example.com/a b.mp4", "https://example.com/a\n.mp4", "example.com/a.mp4",
                                  "https://", "https://example.com/" + "a" * 2030, "data:video/mp4;base64,AAAA",
                                  None])
def test_bad_urls_are_refused(text):
    with pytest.raises(ui.UrlImportError) as error:
        ui.validate_url(text)
    assert error.value.key == "url.bad_url"


def test_url_length_limit_is_2048():
    base = "https://example.com/"
    assert ui.validate_url(base + "a" * (2048 - len(base)))
    with pytest.raises(ui.UrlImportError):
        ui.validate_url(base + "a" * (2049 - len(base)))


def test_log_shows_only_the_host():
    assert ui.host_for_log("https://user:pw@example.com:8443/v.mp4?token=SECRET#x") == "example.com"
    assert ui.host_for_log("not a url") == "?"


# --- download_video ---

def test_download_saves_the_file_with_our_own_name(server, tmp_path):
    seen = []
    path = ui.download_video(f"{server}/video.mp4", tmp_path, progress=lambda done, total: seen.append((done, total)))
    assert path.parent == tmp_path and path.name.startswith("download_") and path.suffix == ".mp4"
    assert path.read_bytes() == VIDEO
    assert seen and seen[-1] == (len(VIDEO), len(VIDEO))


def test_two_downloads_do_not_overwrite_each_other(server, tmp_path):
    clock = lambda: 1_800_000_000.0  # noqa: E731 (同じ時刻でも名前がぶつからない)
    a = ui.download_video(f"{server}/video.mp4", tmp_path, now=clock)
    b = ui.download_video(f"{server}/video.mp4", tmp_path, now=clock)
    assert a != b and a.exists() and b.exists()


def test_extension_comes_from_the_url_when_the_type_is_generic(server, tmp_path):
    assert ui.download_video(f"{server}/octet/clip.webm", tmp_path).suffix == ".webm"
    assert ui.download_video(f"{server}/unknown", tmp_path).suffix == ".bin"


def test_content_disposition_cannot_choose_the_path(server, tmp_path):
    path = ui.download_video(f"{server}/evil", tmp_path)
    assert path.parent == tmp_path and "evil" not in path.name
    assert not (tmp_path.parent.parent / "evil.exe").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name]


@pytest.mark.parametrize("route", ["/big", "/big-no-length"])
def test_too_big_stops_and_leaves_nothing(server, tmp_path, route):
    with pytest.raises(ui.UrlImportError) as error:
        ui.download_video(f"{server}{route}", tmp_path, max_bytes=1024 * 1024)
    assert error.value.key == "url.too_big"
    assert list(tmp_path.iterdir()) == []


def test_canceling_stops_and_leaves_nothing(server, tmp_path):
    with pytest.raises(ui.UrlImportError) as error:
        ui.download_video(f"{server}/video.mp4", tmp_path, cancel=lambda: True)
    assert error.value.key == "url.canceled"
    assert list(tmp_path.iterdir()) == []


def test_http_errors_are_reported(server, tmp_path):
    with pytest.raises(ui.UrlImportError) as error:
        ui.download_video(f"{server}/missing", tmp_path)
    assert error.value.key == "url.failed"
    assert list(tmp_path.iterdir()) == []


def test_a_connection_cut_inside_a_chunk_leaves_nothing(server, tmp_path):
    """chunked の応答が途中で切れると http.client.IncompleteRead (HTTPException) が出る。OSError ではないので受け止めず、
    書きかけのファイルが %TEMP% に残り、UrlImportError でない例外が外に出ていた (2026-12-08 の確認)。"""
    with pytest.raises(ui.UrlImportError) as error:
        ui.download_video(f"{server}/chunked-cut", tmp_path)
    assert error.value.key == "url.failed"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("text", ["http://127.0.0.1:abc/a.mp4", "http://127.0.0.1:99999/a.mp4"])
def test_a_bad_port_is_refused_as_a_bad_url(text, tmp_path):
    """数字でない・範囲の外のポートは、取得の前に URL の間違いとして断る (http.client.InvalidURL がそのまま外に出ていた)。"""
    with pytest.raises(ui.UrlImportError) as error:
        ui.validate_url(text)
    assert error.value.key == "url.bad_url"
    with pytest.raises(ui.UrlImportError):
        ui.download_video(text, tmp_path, timeout=2)
    assert list(tmp_path.iterdir()) == []


def test_a_server_that_is_not_there_is_reported(tmp_path):
    with pytest.raises(ui.UrlImportError) as error:
        ui.download_video("http://127.0.0.1:9/a.mp4", tmp_path, timeout=2)
    assert error.value.key == "url.failed"


def test_five_redirects_are_followed_and_the_sixth_is_refused(server, tmp_path):
    assert ui.download_video(f"{server}/hop/5", tmp_path).read_bytes() == VIDEO
    with pytest.raises(ui.UrlImportError) as error:
        ui.download_video(f"{server}/hop/6", tmp_path)
    assert error.value.key == "url.failed"


def test_redirect_to_a_file_url_is_refused(server, tmp_path):
    with pytest.raises(ui.UrlImportError):
        ui.download_video(f"{server}/to-file", tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_redirect_from_https_to_http_is_refused():
    handler = ui.SafeRedirectHandler()
    request = Request("https://example.com/a.mp4")
    with pytest.raises(ui.UrlImportError) as error:
        handler.redirect_request(request, None, 302, "Found", {}, "http://example.com/a.mp4")
    assert error.value.key == "url.failed"
    # https のままなら通す
    assert handler.redirect_request(request, None, 302, "Found", {}, "https://cdn.example.com/a.mp4") is not None


def test_the_destination_folder_is_made(server, tmp_path):
    path = ui.download_video(f"{server}/video.mp4", tmp_path / "new" / "dir")
    assert path.exists()


# --- probe_downloaded ---

def test_a_video_passes_the_probe(tmp_path):
    f = tmp_path / "download_1.mp4"
    f.write_bytes(b"x")
    assert ui.probe_downloaded(f, probe=lambda p: (640, 360)) == {"width": 640, "height": 360}
    assert f.exists()


def test_a_non_video_is_deleted(tmp_path):
    f = tmp_path / "download_1.bin"
    f.write_bytes(b"hello")
    with pytest.raises(ui.UrlImportError) as error:
        ui.probe_downloaded(f, probe=lambda p: None)
    assert error.value.key == "url.not_video"
    assert not f.exists()


# --- ffmpeg が選ぶ形式 (頭の確かめをすり抜けても、ffmpeg 自身の判定で断る) ---

class FakeRun:
    def __init__(self, stderr):
        self.stderr, self.calls = stderr, []

    def __call__(self, args, **kwargs):
        self.calls.append(args)
        return type("R", (), {"stderr": self.stderr, "returncode": 1})()


@pytest.mark.parametrize("line, ok", [
    ("Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'a.mp4':", True),
    ("Input #0, matroska,webm, from 'a.mkv':", True),
    ("Input #0, mpegts, from 'a.ts':", True),
    ("Input #0, hls, from 'a.mp4':", False),
    ("Input #0, concat, from 'a.mp4':", False),
    ("Input #0, dash, from 'a.mp4':", False),
    ("a.mp4: Invalid data found when processing input", False),
])
def test_only_video_demuxers_chosen_by_ffmpeg_pass(tmp_path, line, ok):
    f = tmp_path / "download_1.mp4"
    f.write_bytes(b"x")
    run = FakeRun(line + "\n")
    assert ui.ffmpeg_picks_video_format(f, "ffmpeg", run=run) is ok
    # ffmpeg にはこのファイルしか開かせない (中に書かれた http などは開けない)
    assert run.calls[0][:4] == ["ffmpeg", "-hide_banner", "-protocol_whitelist", "file"]


def test_a_real_ffmpeg_refuses_a_playlist_named_mp4(tmp_path):
    from video_player_gui import get_ffmpeg_path
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        pytest.skip("ffmpeg が無い")
    f = tmp_path / "download_1.mp4"
    f.write_bytes(b"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nhttp://127.0.0.1:9/a.ts\n#EXT-X-ENDLIST\n")
    assert ui.ffmpeg_picks_video_format(f, ffmpeg) is False


# --- 画面 ---

@pytest.mark.parametrize("url, rights, ok", [("https://example.com/a.mp4", True, True),
                                             ("https://example.com/a.mp4", False, False),
                                             ("", True, False), ("   ", True, False)])
def test_download_needs_the_rights_check_and_a_url(url, rights, ok):
    assert ui.can_download(url, rights) is ok


def test_url_texts_exist_in_every_language():
    from gui_i18n import LOCALES
    keys = ["url.button", "url.title", "url.prompt", "url.rights_check", "url.keep", "url.download", "url.downloading",
            "url.not_video", "url.too_big", "url.bad_url", "url.failed", "url.canceled", "url.cancel"]
    for language, texts in LOCALES.items():
        missing = [k for k in keys if k not in texts]
        assert not missing, (language, missing)


def test_cleanup_removes_only_files_not_kept(tmp_path):
    keep, drop = tmp_path / "download_a.mp4", tmp_path / "download_b.mp4"
    keep.write_bytes(b"1")
    drop.write_bytes(b"2")
    ui.cleanup_downloads([(keep, True), (drop, False), (tmp_path / "gone.mp4", False)])
    assert keep.exists() and not drop.exists()


@pytest.mark.parametrize("route", ["/playlist.mp4", "/concat", "/m3u8-type", "/text", "/playlist-binary-tail", "/xml",
                                   "/id3-playlist", "/random-binary"])
def test_playlists_and_text_are_refused_and_leave_nothing(server, tmp_path, route):
    with pytest.raises(ui.UrlImportError) as caught:
        ui.download_video(server + route, tmp_path)
    assert caught.value.key == "url.not_video"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("head", [b"\0\0\0\x18ftypisom", b"\0\0\0\x08moov", b"\x1a\x45\xdf\xa3\x01",
                                  b"RIFF\0\0\0\0AVI LIST", b"\0\0\x01\xba\x44", b"OggS\0\x02", b"FLV\x01\x05",
                                  (b"\x47" + b"\0" * 187) * 4])
def test_known_video_containers_pass_the_head_check(head):
    assert ui._is_video_container(head + b"\0" * 600)



def test_the_windows_app_probes_downloads_through_the_format_check():
    import inspect

    import video_player_gui as gui
    assert "probe=probe_downloaded_video" in inspect.getsource(gui.PackBuilderApp._add_from_url)


def test_a_real_ffmpeg_accepts_an_mp4(tmp_path):
    import subprocess

    from video_player_gui import get_ffmpeg_path
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        pytest.skip("ffmpeg が無い")
    f = tmp_path / "download_1.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=32x32:d=0.2", str(f)], check=True)
    assert ui.ffmpeg_picks_video_format(f, ffmpeg) is True
