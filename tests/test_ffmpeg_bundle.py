"""Windows 版に同梱する FFmpeg の取得・検証・展開・案内 (ffmpeg_bundle.py) のテスト。ネットには出ない。"""
import hashlib
import io
import re
import zipfile

import pytest

import ffmpeg_bundle as fb

TOP = "ffmpeg-9.1-essentials_build"


def make_zip(path, top=TOP, extra=(), skip=(), exe=b"exe", license_text=b"GPL v3 text"):
    """essentials の zip と同じ並びの偽物。"""
    entries = {
        f"{top}/bin/ffmpeg.exe": exe,
        f"{top}/bin/ffprobe.exe": b"probe",
        f"{top}/LICENSE": license_text,
        f"{top}/README.txt": b"--enable-libx264",
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries.items():
            if not any(name.endswith(s) for s in skip):
                archive.writestr(name, data)
        for name, data in extra:
            archive.writestr(name, data)
    return path


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def serve(monkeypatch, data: bytes):
    calls = []

    def fake(url):
        calls.append(url)
        return FakeResponse(data)

    monkeypatch.setattr(fb, "_urlopen", fake)
    return calls


def leftovers(folder):
    return sorted(p.name for p in folder.iterdir())


def test_pinned_values():
    assert fb.VERSION == "9.1"
    assert fb.BUILD_SHA256 == "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"
    assert fb.BUILD_SIZE == 119467219
    assert fb.BUILD_NAME == f"ffmpeg-{fb.VERSION}-essentials_build.zip"
    assert fb.SOURCE_NAME == f"ffmpeg-{fb.VERSION}.tar.xz"
    for url in (fb.BUILD_URL, fb.SOURCE_URL):
        assert url.startswith("https://") and fb.VERSION in url
    assert fb.BUILD_URL.endswith(fb.BUILD_NAME) and fb.SOURCE_URL.endswith(fb.SOURCE_NAME)
    assert re.fullmatch(r"[0-9a-f]{64}", fb.SOURCE_SHA256)
    assert fb.LICENSE_DIR == "ffmpeg-license"


def test_download_checks_the_hash(tmp_path, monkeypatch):
    serve(monkeypatch, b"data")
    dest = fb.download("https://example.test/x", tmp_path / "x.zip", sha(b"data"))
    assert dest.read_bytes() == b"data"
    assert leftovers(tmp_path) == ["x.zip"]


def test_download_rejects_a_wrong_hash(tmp_path, monkeypatch):
    serve(monkeypatch, b"tampered")
    with pytest.raises(fb.BundleError) as error:
        fb.download("https://example.test/x", tmp_path / "x.zip", sha(b"data"))
    assert sha(b"data") in str(error.value) and sha(b"tampered") in str(error.value)
    assert leftovers(tmp_path) == []


def test_download_interrupted_leaves_nothing(tmp_path, monkeypatch):
    class Broken(FakeResponse):
        reads = 0

        def read(self, size: int | None = -1):
            Broken.reads += 1
            if Broken.reads == 2:
                raise OSError("connection reset")
            return super().read(1)

    monkeypatch.setattr(fb, "_urlopen", lambda url: Broken(b"data"))
    with pytest.raises(OSError):
        fb.download("https://example.test/x", tmp_path / "x.zip", sha(b"data"))
    assert leftovers(tmp_path) == []


def test_download_uses_a_good_cache(tmp_path, monkeypatch):
    (tmp_path / "x.zip").write_bytes(b"data")
    calls = serve(monkeypatch, b"other")
    fb.download("https://example.test/x", tmp_path / "x.zip", sha(b"data"))
    assert calls == []


def test_download_replaces_a_bad_cache(tmp_path, monkeypatch):
    (tmp_path / "x.zip").write_bytes(b"half")
    serve(monkeypatch, b"data")
    fb.download("https://example.test/x", tmp_path / "x.zip", sha(b"data"))
    assert (tmp_path / "x.zip").read_bytes() == b"data"


def test_fetch_build_rejects_a_wrong_local_zip(tmp_path):
    local = make_zip(tmp_path / "mine.zip")
    with pytest.raises(fb.BundleError) as error:
        fb.fetch_build(tmp_path / "cache", zip_path=local)
    assert "9.1" in str(error.value) and fb.BUILD_NAME in str(error.value)


def test_fetch_build_accepts_the_pinned_local_zip(tmp_path, monkeypatch):
    local = make_zip(tmp_path / "mine.zip")
    monkeypatch.setattr(fb, "BUILD_SHA256", sha(local.read_bytes()))
    assert fb.fetch_build(tmp_path / "cache", zip_path=local) == local


def test_fetch_build_downloads_into_the_cache(tmp_path, monkeypatch):
    calls = serve(monkeypatch, b"zip bytes")
    monkeypatch.setattr(fb, "BUILD_SHA256", sha(b"zip bytes"))
    path = fb.fetch_build(tmp_path / "cache")
    assert path == tmp_path / "cache" / fb.BUILD_NAME and calls == [fb.BUILD_URL]


def test_install_places_the_files(tmp_path):
    archive = make_zip(tmp_path / "b.zip", top="other-name")
    dist = tmp_path / "dist"
    dist.mkdir()
    assert fb.install(archive, dist) == dist / "ffmpeg.exe"
    assert (dist / "ffmpeg.exe").read_bytes() == b"exe"
    assert leftovers(dist / "ffmpeg-license") == ["LICENSE", "NOTICE.txt", "README.txt"]
    assert (dist / "ffmpeg-license" / "LICENSE").read_bytes() == b"GPL v3 text"
    assert not (dist / "ffprobe.exe").exists()


@pytest.mark.parametrize("missing", ["bin/ffmpeg.exe", "LICENSE"])
def test_install_needs_ffmpeg_and_license(tmp_path, missing):
    archive = make_zip(tmp_path / "b.zip", skip=[missing])
    with pytest.raises(fb.BundleError):
        fb.install(archive, tmp_path / "dist")


def test_install_ignores_traversal_names(tmp_path):
    archive = make_zip(tmp_path / "b.zip", extra=[("../evil.txt", b"x"), (f"{TOP}/../../evil.exe", b"x")])
    dist = tmp_path / "work" / "dist"
    dist.mkdir(parents=True)
    fb.install(archive, dist)
    assert not list(tmp_path.rglob("evil*"))


def test_install_twice_overwrites(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    fb.install(make_zip(tmp_path / "a.zip", exe=b"old"), dist)
    fb.install(make_zip(tmp_path / "b.zip", exe=b"new", license_text=b"GPL new"), dist)
    assert (dist / "ffmpeg.exe").read_bytes() == b"new"
    assert (dist / "ffmpeg-license" / "LICENSE").read_bytes() == b"GPL new"


def test_notice_text(tmp_path):
    text = fb.write_notice(tmp_path).read_text(encoding="utf-8")
    for needed in ("FFmpeg 9.1", "GPL", fb.SOURCE_NAME, fb.SOURCE_URL, fb.BUILD_URL, fb.BUILD_SHA256,
                   fb.FFMPEG_COMMIT, fb.ISSUES_URL, "MIT", "README.txt"):
        assert needed in text
    assert "fully compl" not in text.lower()


def test_source_command(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(fb, "fetch_source", lambda out: seen.append(out) or out / fb.SOURCE_NAME)
    assert fb.main(["source", str(tmp_path)]) == 0
    assert seen == [tmp_path]


def test_source_command_fails_on_a_wrong_hash(tmp_path, monkeypatch, capsys):
    serve(monkeypatch, b"not the source")
    assert fb.main(["source", str(tmp_path)]) == 1
    assert "error:" in capsys.readouterr().err
    assert leftovers(tmp_path) == []
