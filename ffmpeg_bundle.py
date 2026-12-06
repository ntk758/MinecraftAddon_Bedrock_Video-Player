"""Windows 版 (build_standalone.py の EXE) に同梱する FFmpeg を、決まった版で取ってきて確かめ、EXE の隣に置く。

同梱するのは gyan.dev の release essentials (GPLv3、静的リンク。libx264・libvorbis・AMF 入り) の ffmpeg.exe だけ。
人物の切り抜きは libx264 で書き出す (mvcodec/person.py) ので、libx264 の無い LGPL 版は使えない。
EXE の隣 (dist/BlockVideoPlayer/) に次を置く:

    ffmpeg.exe
    ffmpeg-license/LICENSE      GPLv3 の全文 (zip の中のもの)
    ffmpeg-license/README.txt   gyan のビルドの全設定と外部ライブラリの版 (zip の中のもの)
    ffmpeg-license/NOTICE.txt   版・取ってきた場所・ソースの場所 (write_notice が書く)

FFmpeg 本体のソース (SOURCE_NAME) は、リリースのワークフローが `python ffmpeg_bundle.py source <フォルダ>` で取ってきて
GitHub のリリースに添付する (docs/superpowers/specs/2026-12-02-bundled-ffmpeg-design.md)。

版を上げるとき (docs/RELEASING.md「FFmpeg の版を上げるとき」):
  VERSION・BUILD_SHA256・BUILD_SIZE・SOURCE_SHA256・FFMPEG_COMMIT を直す。BUILD_SHA256 は gyan.dev の .sha256 と
  GitHub (GyanD/codexffmpeg) のリリースの digest が一致すること、SOURCE_SHA256 は ffmpeg.org の .asc を
  `gpg --verify` (鍵は https://ffmpeg.org/ffmpeg-devel.asc) で確かめたファイルのものにする。
"""
import argparse
import hashlib
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

VERSION = "9.1"
BUILD_NAME = f"ffmpeg-{VERSION}-essentials_build.zip"
BUILD_URL = f"https://github.com/GyanD/codexffmpeg/releases/download/{VERSION}/{BUILD_NAME}"
BUILD_SHA256 = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"
BUILD_SIZE = 119467219
SOURCE_NAME = f"ffmpeg-{VERSION}.tar.xz"
SOURCE_URL = f"https://ffmpeg.org/releases/{SOURCE_NAME}"
SOURCE_SHA256 = "1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433"
# gyan の 9.1 のビルドの元になった FFmpeg のコミット (9.1 のリリース)
FFMPEG_COMMIT = "74e4393595"
LICENSE_DIR = "ffmpeg-license"
ISSUES_URL = "https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/issues"
GYAN_URL = "https://www.gyan.dev/ffmpeg/builds/"

_CHUNK = 1 << 20


class BundleError(Exception):
    """取ってきたものが決まったものと違う・zip に要るファイルが無い。"""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(_CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _urlopen(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": "block-video-player-build"})
    return urllib.request.urlopen(request, timeout=120)


def download(url: str, dest: Path, sha256: str) -> Path:
    """url を dest に置く。dest がすでにあって sha256 が合えば取りに行かない。合わないものは置かない。"""
    dest = Path(dest)
    if dest.is_file() and sha256_file(dest) == sha256:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        with _urlopen(url) as response, open(part, "wb") as out:
            shutil.copyfileobj(response, out, _CHUNK)
        actual = sha256_file(part)
        if actual != sha256:
            raise BundleError(f"{dest.name} の SHA-256 が違います (取ってきたものが変わっている): "
                              f"期待 {sha256}、実際 {actual} ({url})")
        os.replace(part, dest)
    except BaseException:
        part.unlink(missing_ok=True)
        if dest.is_file() and sha256_file(dest) != sha256:
            dest.unlink()  # 壊れたキャッシュを残さない
        raise
    return dest


def fetch_build(cache_dir: Path, zip_path: Path | None = None) -> Path:
    """確かめた essentials の zip のパス。zip_path があればそれを確かめて使い、無ければ cache_dir に取ってくる。"""
    if zip_path is None:
        return download(BUILD_URL, Path(cache_dir) / BUILD_NAME, BUILD_SHA256)
    zip_path = Path(zip_path)
    actual = sha256_file(zip_path)
    if actual != BUILD_SHA256:
        raise BundleError(f"{zip_path} は FFmpeg {VERSION} の {BUILD_NAME} ではありません "
                          f"(SHA-256 が違う: 期待 {BUILD_SHA256}、実際 {actual})")
    return zip_path


def _pick(names: list[str], suffix: str, max_depth: int | None = None) -> str | None:
    """zip の中の名前から、末尾が suffix のものをいちばん浅い順に 1 つ。"""
    found = [n for n in names if (n == suffix or n.endswith("/" + suffix))
             and (max_depth is None or n.count("/") + 1 <= max_depth)]
    return min(found, key=lambda n: n.count("/"), default=None)


def install(zip_path: Path, dist_dir: Path) -> Path:
    """zip から ffmpeg.exe・LICENSE・README.txt を dist_dir に置き、NOTICE.txt を書く。ffmpeg.exe のパスを返す。

    書き先の名前はこちらで決めるので、zip の中の名前 (.. や絶対パス) は書き先に影響しない。"""
    dist_dir = Path(dist_dir)
    with zipfile.ZipFile(zip_path) as archive:
        names = [n for n in archive.namelist() if not n.endswith("/")]
        wanted = {
            dist_dir / "ffmpeg.exe": _pick(names, "bin/ffmpeg.exe"),
            dist_dir / LICENSE_DIR / "LICENSE": _pick(names, "LICENSE", max_depth=2),
            dist_dir / LICENSE_DIR / "README.txt": _pick(names, "README.txt", max_depth=2),
        }
        missing = [target.name for target, name in wanted.items() if name is None]
        if missing:
            raise BundleError(f"{Path(zip_path).name} に {', '.join(missing)} がありません")
        (dist_dir / LICENSE_DIR).mkdir(parents=True, exist_ok=True)
        for target, name in wanted.items():
            with archive.open(name) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, _CHUNK)
    write_notice(dist_dir)
    return dist_dir / "ffmpeg.exe"


def write_notice(dist_dir: Path) -> Path:
    """ffmpeg-license/NOTICE.txt (英語と日本語)。GPL を完全に満たしているとは書かない (外部ライブラリのソースは添付しない)。"""
    path = Path(dist_dir) / LICENSE_DIR / "NOTICE.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = f"""\
FFmpeg {VERSION} bundled with Block & Image Video Player (Windows edition)
==========================================================================

ffmpeg.exe in the folder above is FFmpeg {VERSION}, the Windows "release essentials" build by gyan.dev,
licensed under the GNU General Public License version 3 (see LICENSE in this folder).
Downloaded from {BUILD_URL}
SHA-256 {BUILD_SHA256}

FFmpeg source code: {SOURCE_NAME}, attached to the same GitHub release as this zip,
and {SOURCE_URL} (FFmpeg commit {FFMPEG_COMMIT}).

The build includes external libraries (x264, x265, libvorbis and others). Their versions and the
configuration are listed in README.txt in this folder; see also {GYAN_URL}
If you need the source code of any of them, ask at {ISSUES_URL} and we will provide it.

Block & Image Video Player itself is MIT licensed. It runs FFmpeg as a separate program.


同梱の FFmpeg {VERSION} について (Block & Image Video Player の Windows 版)
--------------------------------------------------------------------------

上のフォルダの ffmpeg.exe は FFmpeg {VERSION} (gyan.dev の Windows 向け "release essentials" ビルド) で、
GNU 一般公衆利用許諾書 第 3 版 (GPLv3) で配布されています (このフォルダの LICENSE)。
取得元: {BUILD_URL}
SHA-256: {BUILD_SHA256}

FFmpeg のソース: この zip と同じ GitHub のリリースに添付した {SOURCE_NAME}、
および {SOURCE_URL} (FFmpeg のコミット {FFMPEG_COMMIT})。

このビルドには外部ライブラリ (x264・x265・libvorbis など) が入っています。版と設定はこのフォルダの README.txt に
あります ({GYAN_URL} も参照)。これらのソースが必要なときは {ISSUES_URL} で連絡してください。提供します。

Block & Image Video Player 本体は MIT ライセンスです。FFmpeg は別のプログラムとして起動しています。
"""
    path.write_text(text, encoding="utf-8")
    return path


def fetch_source(out_dir: Path) -> Path:
    """FFmpeg 本体のソース (SOURCE_NAME) を取ってきて確かめ、out_dir に置く (リリースに添付する)。"""
    return download(SOURCE_URL, Path(out_dir) / SOURCE_NAME, SOURCE_SHA256)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="同梱する FFmpeg の道具")
    commands = parser.add_subparsers(dest="command", required=True)
    source = commands.add_parser("source", help=f"FFmpeg 本体のソース ({SOURCE_NAME}) を取ってきてフォルダに置く")
    source.add_argument("out_dir", type=Path)
    args = parser.parse_args(argv)
    try:
        path = fetch_source(args.out_dir)
    except (BundleError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"FFmpeg {VERSION} source: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
