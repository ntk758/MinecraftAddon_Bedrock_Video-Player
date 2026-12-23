"""ブラウザ版の「人物を切り抜いて立体に (AI)」(web/cutout.js) が使うモデルと実行部品を取ってくる。

どれも版を決めて取り、SHA-256 を確かめる。リポジトリには置かず、公開するサイトを組み立てるときに入れる:

    python scripts/fetch_cutout.py --out cutout_files
    python scripts/build_web.py --out web_dist --cutout cutout_files

--cutout を付けずに組み立てたサイトには、この表示モードが出ない。

- 実行部品: onnxruntime-web (MIT)。Wasm だけの版 (約 15 MB)。WebGPU の版は約 29 MB で、この小さいモデルには要らない
- モデル: MediaPipe Selfie Segmentation (Apache-2.0、約 0.5 MB) を ONNX にしたもの。実写の人物向け
"""
import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

ORT_VERSION = "1.31.1"
ORT_URL = f"https://cdn.jsdelivr.net/npm/onnxruntime-web@{ORT_VERSION}/dist/"
MODEL_REVISION = "be49485c8e027524be38591817fc5cd31bd9d00e"
MODEL_URL = f"https://huggingface.co/onnx-community/mediapipe_selfie_segmentation/resolve/{MODEL_REVISION}/onnx/model.onnx"
# サイトの cutout/ に置く名前 → (場所, SHA-256)
FILES = {
    "ort.wasm.min.js": (ORT_URL + "ort.wasm.min.js", "b8a78c408c40da65fdc8ba0846f7b2948e92a4c6d6b23cc8e4165e428ad95443"),
    "ort-wasm-simd-threaded.mjs": (ORT_URL + "ort-wasm-simd-threaded.mjs",
                                   "30ed0b5cd1182ede931fea448afb567d4dc705ec957af09f108a2be5f770dac3"),
    "ort-wasm-simd-threaded.wasm": (ORT_URL + "ort-wasm-simd-threaded.wasm",
                                    "4b884c203b0fa48d057be3332c65513ff85aa3c5bddd6946acc0fab7ecda001d"),
    "person.onnx": (MODEL_URL, "3241ac4ad8aa35bdaf33946776db29f7c283a413aa0b0dacb9483594b4531aad"),
}
LICENSES_NAME = "LICENSES.txt"
APACHE = Path(__file__).resolve().parent / "licenses" / "Apache-2.0.txt"
MIT = """MIT License

Copyright (c) Microsoft Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "block-video-player-build"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def licenses() -> str:
    return (f"onnxruntime-web {ORT_VERSION} (ort.wasm.min.js, ort-wasm-simd-threaded.*)\n"
            "https://github.com/microsoft/onnxruntime\n"
            "Notices of the software it contains: "
            f"https://github.com/microsoft/onnxruntime/blob/v{ORT_VERSION}/ThirdPartyNotices.txt\n\n{MIT}\n"
            f"{'=' * 78}\n\nMediaPipe Selfie Segmentation by Google, converted to ONNX (person.onnx)\n{MODEL_URL}\n\n"
            + APACHE.read_text(encoding="utf-8"))


def build(out) -> list[str]:
    """全部を取って確かめてから、out に書く (途中で失敗したら何も書かない)。ほかのファイルのあるフォルダには書かない。"""
    out = Path(out)
    others = [p.name for p in out.iterdir() if p.name not in (*FILES, LICENSES_NAME)] if out.is_dir() else []
    if others:
        raise ValueError(f"{out} にほかのファイルがあります。空のフォルダを指定してください: {', '.join(sorted(others)[:5])}")
    contents = {}
    for name, (url, expected) in FILES.items():
        data = fetch(url)
        if sha256(data) != expected:
            raise ValueError(f"{name} の SHA-256 が違います (取ってきたものが変わっている): {sha256(data)}")
        contents[name] = data
    out.mkdir(parents=True, exist_ok=True)
    for name, data in contents.items():
        (out / name).write_bytes(data)
    (out / LICENSES_NAME).write_text(licenses(), encoding="utf-8")
    return [*contents, LICENSES_NAME]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, help="置くフォルダ (前に取ってきたものは入れ替える)")
    args = parser.parse_args(argv)
    try:
        written = build(args.out)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"{len(written)} files -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
