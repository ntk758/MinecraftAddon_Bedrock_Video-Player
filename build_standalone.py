"""PyInstaller を使って Python・Node未インストール環境用の単体実行 EXE (dist/BlockVideoPlayer/BlockVideoPlayer.exe) を作成するスクリプト。

FFmpeg (gyan.dev の essentials、版と SHA-256 は ffmpeg_bundle.py) を取ってきて確かめ、EXE の隣に ffmpeg.exe と
ffmpeg-license/ を置く。取ってきた zip は build/ffmpeg-cache/ に残り、次のビルドで使い回す。

    python build_standalone.py                      # FFmpeg を取ってきて同梱する
    python build_standalone.py --ffmpeg-zip <zip>   # 手元の essentials の zip を使う (SHA-256 は同じく確かめる)
    python build_standalone.py --no-ffmpeg          # FFmpeg を入れずに作る
"""

import argparse
import importlib.util
import os
import sys
import subprocess
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))

import ffmpeg_bundle  # noqa: E402

DIST_DIR = APP_DIR / "dist" / "BlockVideoPlayer"
FFMPEG_CACHE = APP_DIR / "build" / "ffmpeg-cache"


def bundled_data() -> list[tuple[Path, str]]:
    """EXE に入れるデータファイル (元の場所, EXE の中の置き場所)。

    アドオンを組み立てるときに読むファイルは、組み立てる側 (pack_builder・convert_image_mode) の一覧から作る。
    v6.41.0 では手で書いた一覧に screen_system.js・screen_ui.js を足し忘れ、EXE の GUI で .mcaddon を作れなかった (#195)。"""
    import convert_image_mode
    import pack_builder
    import pack_metadata

    files = [(APP_DIR / name, ".") for name in pack_builder.ADDON_SCRIPTS]
    files.append((pack_builder.MANIFEST, "."))
    # どのアドオンにも入れる LICENSE.txt の元
    files.append((pack_metadata.LICENSE_FILE, "."))
    # 画像モード (convert_image_mode.py、GUI が import する) のアドオンに入れるスクリプトは、それぞれ元と同じ場所に置く。
    # 一覧は convert_image_mode のもの (image_clock.js・image_screens.js を手で書いた一覧に足し忘れ、EXE では画像モードの
    # アドオンを作れなくなっていた。2026-12-08 の EXE の確認)
    for source in (convert_image_mode.IMAGE_MAIN_SCRIPT, convert_image_mode.FILM_SHOTS_SCRIPT,
                   *convert_image_mode.IMAGE_EXTRA_SCRIPTS.values()):
        entry = (source, source.parent.relative_to(APP_DIR).as_posix())
        if entry not in files:
            files.append(entry)
    # GUI の翻訳ファイル
    files.append((APP_DIR / "locales", "locales"))
    return files

def _ffmpeg_step(step, *args):
    """FFmpeg の取得・展開の OSError (ネット・ディスク) を BundleError にする。ほかの段の OSError と区別するため。"""
    try:
        return step(*args)
    except OSError as error:
        raise ffmpeg_bundle.BundleError(str(error)) from error


def build_standalone_exe(bundle_ffmpeg: bool = True, ffmpeg_zip: Path | None = None) -> None:
    """EXE を作る。bundle_ffmpeg なら、PyInstaller の前に FFmpeg の zip を用意し (取れなければここで止まる)、後で EXE の隣に置く。
    FFmpeg を用意・展開できないときは ffmpeg_bundle.BundleError を上げる (ネットの失敗などの OSError もこれにする)。"""
    print("==================================================")
    print("  Block & Image Video Player スタンドアロン EXE ビルド")
    print("==================================================")

    ffmpeg_archive = None
    if bundle_ffmpeg:
        print(f"[0/3] FFmpeg {ffmpeg_bundle.VERSION} を用意しています...")
        ffmpeg_archive = _ffmpeg_step(ffmpeg_bundle.fetch_build, FFMPEG_CACHE, ffmpeg_zip)

    # PyInstaller チェック
    if importlib.util.find_spec("PyInstaller") is not None:
        print("[1/3] PyInstaller 検出 OK")
    else:
        print("[1/3] PyInstaller をインストールしています...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    main_gui = APP_DIR / "video_player_gui.py"
    if not main_gui.is_file():
        raise FileNotFoundError(f"{main_gui} が見つかりません。")

    # PyInstaller コマンド構築
    # アプリ内で参照する必須スクリプト・データファイルを同梱
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--windowed",
        "--name", "BlockVideoPlayer",
        "--paths", str(APP_DIR),
        # 変換器は EXE 内で `--run-converter` として import 実行されるため、モジュールとして同梱する
        "--hidden-import", "convert",
        "--collect-submodules", "mvcodec",
        "--hidden-import", "convert_image_mode",
    ]
    for source, target in bundled_data():
        if not source.exists():
            raise FileNotFoundError(f"{source} が見つかりません。")
        cmd += ["--add-data", f"{source}{os.pathsep}{target}"]
    cmd.append(str(main_gui))
    # DirectML (AMD / Intel GPU) 版 PyTorch がビルド環境にあれば DLL ごと同梱する
    try:
        import torch_directml  # noqa: F401
        cmd[-1:-1] = ["--collect-all", "torch_directml"]
        print("      torch-directml を同梱します")
    except ImportError:
        pass
    # アニメの人物の切り抜き (mvcodec/person.py の AnimeSegmenter) に使う onnxruntime (DirectML 版なら GPU も使える)
    try:
        import onnxruntime  # noqa: F401
        cmd[-1:-1] = ["--collect-all", "onnxruntime"]
        print("      onnxruntime を同梱します")
    except ImportError:
        pass

    # MMD の「GPU で速く作る」の描き手 (mvcodec/mmd_render_gpu.py) に使う wgpu-py。wgpu の PyInstaller フックが
    # wgpu-native の DLL と backends を入れる。wgpu は関数の中で import するので、名前でも渡しておく
    if importlib.util.find_spec("wgpu") is not None:
        cmd[-1:-1] = ["--hidden-import", "wgpu"]
        print("      wgpu (GPU の描き手) を同梱します")
    else:
        print("      wgpu が無いので、GPU の描き手は入りません (EXE では CPU で描きます。"
              "pip install -r requirements-gpu-render.txt で入ります)")

    print("[2/3] 単体 EXE のビルドを開始します...")
    subprocess.check_call(cmd)

    if ffmpeg_archive is not None:
        _ffmpeg_step(ffmpeg_bundle.install, ffmpeg_archive, DIST_DIR)

    print("--------------------------------------------------")
    print("[3/3] ビルド完了!")
    print(f"  出力ディレクトリ: {DIST_DIR}")
    print(f"  実行ファイル: {DIST_DIR / 'BlockVideoPlayer.exe'}")
    if ffmpeg_archive is not None:
        print(f"  FFmpeg {ffmpeg_bundle.VERSION} を同梱しました (ffmpeg.exe・{ffmpeg_bundle.LICENSE_DIR}/)")
    else:
        print("  ※ FFmpeg は入っていません (EXE の隣に ffmpeg.exe を置くか PATH に通す)")
    print("==================================================")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Windows 版の EXE を作る (FFmpeg を同梱する)")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--ffmpeg-zip", type=Path, default=None,
                        help=f"手元にある {ffmpeg_bundle.BUILD_NAME} を使う (SHA-256 は確かめる)")
    choice.add_argument("--no-ffmpeg", action="store_true", help="FFmpeg を入れずに作る")
    args = parser.parse_args(argv)
    try:
        build_standalone_exe(bundle_ffmpeg=not args.no_ffmpeg, ffmpeg_zip=args.ffmpeg_zip)
    except ffmpeg_bundle.BundleError as error:
        print(f"FFmpeg を用意できませんでした: {error}", file=sys.stderr)
        print(f"  手元に {ffmpeg_bundle.BUILD_NAME} があれば --ffmpeg-zip <パス> で渡せます"
              f" ({ffmpeg_bundle.BUILD_URL})。", file=sys.stderr)
        print("  FFmpeg 無しで作るなら --no-ffmpeg を付けてください。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
