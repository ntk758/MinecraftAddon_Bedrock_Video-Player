"""前の版のアドオン (.mcaddon) の中身 (変換したデータ・音声・サムネイル) をそのまま使い、アドオンの部分 (main.js・
codec.js・manifest・翻訳・版) だけを今の版にして組み立て直す。リリースのサンプル (sample・sample-3d・showcase) 用。

データの形式が変わっていない版どうしで使う (変換をやり直さないので、前の版と同じ映像・音声になる)。パックの UUID は
パック名と接頭辞から決まる (pack_builder.stable_pack_uuid) ので、前の版と同じパック名にすれば上書きで更新できる。

    python scripts/repack_addon.py old.mcaddon new.mcaddon [--name "Block & Image Video Player Sample"] [--namespace bvpsample] [--credit]

--credit は、このプロジェクトが配布するサンプルのときだけ付ける (説明と、入ったときの案内に作者 by ntk758 を出す)。前の版に
書いてあれば、付けなくても残る。自分で作ったアドオンを作り直すときは付けない。

接頭辞 (--namespace) を変えると別のパックになり、前の版で置いたスクリーンは引き継げない。リリースの sample と sample-3d は、
同じワールドに入れても両方動くように接頭辞を分けている (同じ名前のコマンドとブロックは 1 つのアドオンしか登録できない)。
"""
import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pack_builder  # noqa: E402
import pack_metadata  # noqa: E402


def read_listing(archive):
    """BP/scripts/videos.js の VIDEO_LIST。"""
    text = archive.read("BP/scripts/videos.js").decode("utf-8")
    return json.loads(text[text.index("VIDEO_LIST = ") + len("VIDEO_LIST = "):text.rindex("]") + 1])


def namespace_of(archive):
    match = re.search(r'const EVENT_NAMESPACE = "([a-z0-9_]+)";', archive.read("BP/scripts/main.js").decode("utf-8"))
    if not match:
        raise ValueError("main.js にコマンドの接頭辞 (EVENT_NAMESPACE) がありません")
    return match.group(1)


def videos_of(archive):
    """アドオンから pack_builder.build_addon に渡す動画の一覧を取り出す。"""
    names = archive.namelist()
    icon = archive.read("RP/pack_icon.png") if "RP/pack_icon.png" in names else None
    videos = []
    for n, entry in enumerate(read_listing(archive)):
        vid = entry["id"]
        sounds = []
        for name in names:
            match = re.fullmatch(rf"RP/sounds/music/{re.escape(vid)}/chunk_(\d+)\.(ogg|wav)", name)
            if match:
                sounds.append((int(match.group(1)), match.group(2), archive.read(name)))
        video = {"id": vid, "title": entry.get("title", vid),
                 "frames_js": archive.read(f"BP/scripts/frames_{vid}.js").decode("utf-8"),
                 "thumbnail": icon if n == 0 else None, "sounds": sorted(sounds),
                 "width": entry.get("width", 0), "height": entry.get("height", 0)}
        for key in ("hidden", "audio_from", "subtitles_from"):
            if entry.get(key):
                video[key] = entry[key]
        # 字幕 (subs_<ID>.js の JSON) もそのまま入れ直す
        subs = f"BP/scripts/subs_{vid}.js"
        if subs in names:
            text = archive.read(subs).decode("utf-8").strip()
            video["subtitles"] = [tuple(row) for row in json.loads(text[len("export const SUBTITLES = "):].rstrip(";"))]
        videos.append(video)
    return videos


def pack_name_of(archive):
    """前の版のパック名 (BP の manifest の名前から末尾の「 vX.Y.Z」を除いたもの)。"""
    name = json.loads(archive.read("BP/manifest.json"))["header"]["name"]
    return re.sub(r"\s+v\d+\.\d+\.\d+$", "", name)


# パックのフォルダの中の、アドオンが読まないファイル (クレジットなど)。build_addon は知らないファイルを捨てるので、拾い直す
# (LICENSE.txt は build_addon と refresh_image_files が今のものを書くので、ここには入れない)
KEPT_FILES = ("BP/credits.txt",)


def repack(source, output, pack_name=None, namespace=None, credited=None):
    """ブロックのパックを今の版で組み直す。オールインワン (画像モードのパックが BP_image/・RP_image/ にある) なら、
    画像モードのパックも convert_image_mode.refresh_image_files で今の版にして、1 つのファイルにまとめ直す。
    namespace を渡すとブロックのパックの接頭辞を変える (画像モードのパックは変えられないので、オールインワンでは ValueError)。
    credited は、すべてのパックに作者 (by ntk758) を書くか。None なら、パックごとに前の版のまま。"""
    with zipfile.ZipFile(source) as archive:
        videos = videos_of(archive)
        if namespace and any(n.startswith("BP_image/") for n in archive.namelist()):
            raise ValueError("画像モードのパックが入ったアドオンの接頭辞は変えられません")
        namespace = namespace or namespace_of(archive)
        pack_name = pack_name or pack_name_of(archive)
        block_credited = pack_metadata.is_credited(json.loads(archive.read("BP/manifest.json"))) if credited is None else credited
        files = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
    # ゲーム内の表示は全言語 (各プレイヤーのゲームの言語)。リリースのサンプルはすべてこれ
    entries = pack_builder.build_addon(output, videos, pack_name, namespace, credited=block_credited)
    kept = {name: files[name] for name in KEPT_FILES if name in files}
    image = {}
    for prefix, inner in (("BP_image/", "BP/"), ("RP_image/", "RP/")):
        image.update({inner + n[len(prefix):]: data for n, data in files.items() if n.startswith(prefix)})
    if not kept and not image:
        return entries
    import convert_image_mode

    with zipfile.ZipFile(output) as archive:
        result = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
    result.update(kept)
    if image:
        for name, data in convert_image_mode.refresh_image_files(image, credited).items():
            outer = name.replace("BP/", "BP_image/", 1) if name.startswith("BP/") else name.replace("RP/", "RP_image/", 1)
            result[outer] = data
    pack_builder.write_file_atomic(Path(output), convert_image_mode.zip_bytes(result))
    return entries


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--name", default=None,
                        help="パック名 (既定は前の版と同じ。同じなら UUID が同じになり、上書きで更新できる)")
    parser.add_argument("--namespace", default=None,
                        help="コマンドの接頭辞 (既定は前の版と同じ。変えると別のパックになる)")
    parser.add_argument("--credit", action="store_true",
                        help="作者 (by ntk758) を書く。このプロジェクトが配布するサンプルだけに使う (省くと前の版のまま)")
    args = parser.parse_args(argv)
    entries = repack(args.source, args.output, args.name, args.namespace, credited=True if args.credit else None)
    print(f"{args.output}: {len(entries)} videos ({', '.join(e['id'] for e in entries)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
