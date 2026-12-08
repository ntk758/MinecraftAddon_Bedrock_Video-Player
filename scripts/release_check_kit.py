"""リリースごとの 10 分の実機チェック (docs/TESTING.md の 2 章、TODO.md の P0-5) の準備を 1 回で行う。

    python scripts/release_check_kit.py --version v6.46.0 --out out/check [--video clip.mp4]

作るもの (--out の中):
- badapple.mcaddon: ブロックモード (接頭辞 badapple、Windows 版の既定と同じ「高画質」の大きさ、音声つき)
- badapple_img.mcaddon: 同じ動画の画像モード (接頭辞 badapple_img、既定の設定)
- release_check_<版>.md: 記録の下書き。TESTING.md の 2.0 の表の 1 行 (結果は空け) と、B1〜C3 の項目の表

--video が無ければ、scripts/make_demo_video.py の見本の映像 (15 秒、自作の絵と音) を作って使う。
下書きの表の列と項目は、実行するたびに TESTING.md から読む (TESTING.md を直せば下書きも変わる)。
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pack_builder  # noqa: E402
from mvcodec.resources import use_utf8_for_pipes  # noqa: E402

TESTING = ROOT / "docs" / "TESTING.md"
NAMESPACE = "badapple"
PACK_NAME = "Release check"
ITEM_ROW = re.compile(r"^\| ([BIC]\d) \| (.+?) \| (.+?) \|\s*$")


def _testing_lines() -> list[str]:
    return TESTING.read_text(encoding="utf-8").splitlines()


def record_header() -> str:
    """TESTING.md の「2.0」の記録の表の見出しの行。"""
    lines = _testing_lines()
    start = next(i for i, line in enumerate(lines) if line.startswith("### 2.0"))
    return next(line for line in lines[start:] if line.startswith("| 版 |"))


def checklist_items() -> list[tuple[str, str, str]]:
    """TESTING.md の 2 章の (番号, 操作, 見るもの)。B1〜B8・I1〜I7・C1〜C3 の順。"""
    lines = _testing_lines()
    start = next(i for i, line in enumerate(lines) if line.startswith("## 2."))
    end = next(i for i, line in enumerate(lines) if line.startswith("### 2.0"))
    return [m.groups() for m in (ITEM_ROW.match(line) for line in lines[start:end]) if m]


def draft_markdown(version: str) -> str:
    header = record_header()
    columns = header.count("|") - 1
    row = "| " + " | ".join([version] + [""] * (columns - 1)) + " |"
    lines = [f"# {version} の 10 分の実機チェック", "",
             "終わったら、下の表の行を docs/TESTING.md の 2.0 に、気づいたことを 4 章に貼る。"
             "行っていない欄は「未実施」と理由を書く (空けたまま完了にしない)。", "",
             header, "|" + "---|" * columns, row, "",
             "| # | 操作 | 見るもの | 結果 (OK / NG / 未実施) | メモ |", "|---|---|---|---|---|"]
    lines += [f"| {item} | {operation} | {expected} | | |" for item, operation, expected in checklist_items()]
    return "\n".join(lines) + "\n"


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"失敗しました ({result.returncode}): {subprocess.list2cmdline(cmd)}\n"
                           f"{(result.stderr or result.stdout)[-800:]}")


def _block_addon(video: Path, out: Path, temp: Path) -> None:
    frames = temp / f"frames_{NAMESPACE}.js"
    _run([sys.executable, str(ROOT / "convert.py"), "--input-video", str(video), "--output", str(frames),
          "--profile", "recommended"])
    sounds_dir = temp / "sounds"
    sounds_dir.mkdir()
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-f", "segment", "-segment_time",
          str(pack_builder.AUDIO_CHUNK_SECONDS), "-vn", "-acodec", "libvorbis", "-ar", "44100", "-ac", "2", "-q:a", "3",
          str(sounds_dir / "chunk_%d.ogg")])
    sounds = sorted((int(f.stem.split("_")[1]), "ogg", f.read_bytes()) for f in sounds_dir.glob("chunk_*.ogg"))
    video_entry = {"id": NAMESPACE, "title": video.stem, "frames_js": frames.read_text(encoding="utf-8"),
                   "thumbnail": None, "sounds": sounds}
    pack_builder.build_addon(out, [video_entry], PACK_NAME, NAMESPACE)


def build_kit(version: str, out_dir: Path, video: Path | None = None) -> dict:
    """2 つの .mcaddon と記録の下書きを out_dir に作り、{"block", "image", "draft", "video"} のパスを返す。"""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg が見つかりません")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp_name:
        temp = Path(temp_name)
        if video is None:
            video = out_dir / "demo.mp4"
            _run([sys.executable, str(ROOT / "scripts" / "make_demo_video.py"), str(video)])
        video = Path(video)
        if not video.is_file():
            raise RuntimeError(f"動画が見つかりません: {video}")
        block = out_dir / f"{NAMESPACE}.mcaddon"
        _block_addon(video, block, temp)
        image = out_dir / f"{NAMESPACE}_img.mcaddon"
        _run([sys.executable, str(ROOT / "convert_image_mode.py"), str(video), "--output", str(image),
              "--namespace", f"{NAMESPACE}_img", "--ids", NAMESPACE])  # GUI と同じ <接頭辞>_img
    draft = out_dir / f"release_check_{version}.md"
    draft.write_text(draft_markdown(version), encoding="utf-8")
    return {"block": str(block), "image": str(image), "draft": str(draft), "video": str(video)}


def main(argv=None) -> int:
    use_utf8_for_pipes()
    parser = argparse.ArgumentParser(description="リリースごとの 10 分の実機チェックの準備 (2 つのアドオンと記録の下書き)")
    parser.add_argument("--version", required=True, help="版 (例 v6.46.0)")
    parser.add_argument("--out", required=True, help="作ったものを置くフォルダ")
    parser.add_argument("--video", default=None, help="使う動画 (既定は見本の映像を作る)")
    args = parser.parse_args(argv)
    if args.video and not Path(args.video).is_file():
        print(f"エラー: 動画が見つかりません: {args.video}", file=sys.stderr)
        return 1
    try:
        made = build_kit(args.version, Path(args.out), Path(args.video) if args.video else None)
    except RuntimeError as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1
    print(f"ブロックモード: {made['block']}")
    print(f"画像モード: {made['image']}")
    print(f"記録の下書き: {made['draft']}")
    print("docs/TESTING.md の 2 章の順に、新しいワールド (チート無し) で確かめてください。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
