"""ブラウザ版の変換ツール (web/) を、そのまま公開できるフォルダに組み立てる。

web/ の画面のファイルに加えて、ブラウザの中の Python (Pyodide) が読み込む変換・組み立てのソース (convert.py、mvcodec、
pack_builder.py など)、ゲーム内の翻訳 (locales)、アドオンの中身 (main.js、codec.js、manifest.json) を app/ に置き、
その一覧を files.json に書く。GitHub Pages のワークフロー (.github/workflows/pages.yml) と、手元での確認に使う:

    python scripts/build_web.py --out web_dist
    python scripts/fetch_pyodide.py --out web_dist/pyodide   # Pyodide もサイトに置く (無ければ worker が CDN から読む)
    python -m http.server --directory web_dist 8000   # http://localhost:8000/

--cutout <scripts/fetch_cutout.py で作ったフォルダ> を付けると、人物の切り抜き (web/cutout.js) のモデルと実行部品を cutout/ に
入れ、画面にその表示モードを出す。付けなければ出ない。

--goatcounter <コード> (既定は環境変数 BVP_GOATCOUNTER_CODE) を付けると、config.js に GoatCounter のコードを書き、
公開したサイトで利用数を数える (web/usage.js)。空なら数えない。
"""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_cutout  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# ブラウザ版が使う、リポジトリのファイル (ルートからの相対パス)
APP_FILES = [
    "convert.py", "conversion_profiles.py", "gui_i18n.py", "pack_builder.py", "block_models.py", "pack_metadata.py", "legacy_target.py", "main.js",
    "subtitles.py", "mcworld.py",
    "codec.js", "screen_system.js", "screen_ui.js", "film_shots.js", "playback_tuning.js", "screen_events.js", "screen_effects.js",
    "screen_links.js", "block_colors.js", "world_area.js", "stage_runner.js", "stage_builder.js", "venue_shapes.js", "venue_cinema.js", "venue_live.js", "manifest.json",
    # どのアドオンにも入れる LICENSE.txt の元 (pack_metadata.LICENSE_FILE)
    "LICENSE",
    *[str(p.relative_to(ROOT)).replace("\\", "/") for p in sorted((ROOT / "mvcodec").glob("*.py"))],
    # 画像モード (別のアドオン)。image_main.js は出来たアドオンの中身に入る
    "convert_image_mode.py", "image_mode/image_main.js", "image_mode/image_clock.js", "image_mode/image_screens.js",
    *[str(p.relative_to(ROOT)).replace("\\", "/") for p in sorted((ROOT / "image_mode").glob("*.py"))],
    *[str(p.relative_to(ROOT)).replace("\\", "/") for p in sorted((ROOT / "locales").glob("*.json"))],
]


# GoatCounter のコード (https://<コード>.goatcounter.com のサブドメイン)
GOATCOUNTER_CODE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


def config_js(goatcounter="", cutout=False):
    """ブラウザ版の設定 (web/config.js と同じ形)。cutout は、人物の切り抜きの部品を置いたか (web/cutout.js)。"""
    if goatcounter and not GOATCOUNTER_CODE.fullmatch(goatcounter):
        raise ValueError(f"GoatCounter のコードは英小文字・数字・ハイフンだけです: {goatcounter!r}")
    return ("// scripts/build_web.py が書いたブラウザ版の設定 (web/usage.js を参照)\n"
            f"self.BVP_CONFIG = {json.dumps({'goatcounter': goatcounter, **({'cutout': True} if cutout else {})})};\n")


def build(out, goatcounter="", cutout=None):
    out = Path(out)
    config = config_js(goatcounter, bool(cutout))  # 書き始める前に確かめる
    if cutout:
        missing = [name for name in (*fetch_cutout.FILES, fetch_cutout.LICENSES_NAME) if not (Path(cutout) / name).is_file()]
        if missing:
            raise ValueError(f"--cutout のフォルダに足りないファイルがあります (scripts/fetch_cutout.py で作る): {', '.join(missing)}")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "web", out)
    (out / "config.js").write_text(config, encoding="utf-8")
    for path in APP_FILES:
        target = out / "app" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, target)
    (out / "files.json").write_text(json.dumps(APP_FILES, indent=1), encoding="utf-8")
    if cutout:
        (out / "cutout").mkdir()
        for name in (*fetch_cutout.FILES, fetch_cutout.LICENSES_NAME):
            shutil.copy2(Path(cutout) / name, out / "cutout" / name)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="web_dist")
    parser.add_argument("--goatcounter", default=os.environ.get("BVP_GOATCOUNTER_CODE", ""),
                        help="利用数を数える GoatCounter のコード (空なら数えない)")
    parser.add_argument("--cutout", default=None, metavar="DIR",
                        help="人物の切り抜きのモデルと実行部品のフォルダ (scripts/fetch_cutout.py で作る。省くとその機能を出さない)")
    args = parser.parse_args(argv)
    code = args.goatcounter.strip().lower()
    try:
        out = build(args.out, code, args.cutout)
    except ValueError as e:
        parser.error(str(e))
    print(f"{len(APP_FILES)} files -> {out} (usage counter: {code or 'off'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
