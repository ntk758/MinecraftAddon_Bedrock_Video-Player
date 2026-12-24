// ブラウザ版 (web/) と同じ Pyodide (32bit の WebAssembly の Python) で、convert.py と pack_builder.py を最後まで動かす。
// 64bit の Python では起きない型の違い (np.intp が 32bit など) をブラウザを使わずに見つけるため (CI で実行)。
// 使い方: node tests/js/pyodide_smoke.mjs <scripts/build_web.py で作ったフォルダ>
import { loadPyodide } from "pyodide";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const site = process.argv[2];
const pyodide = await loadPyodide();
await pyodide.loadPackage(["numpy", "pillow"]);
for (const path of JSON.parse(readFileSync(join(site, "files.json"), "utf8"))) {
  pyodide.FS.mkdirTree("/app/" + path.split("/").slice(0, -1).join("/"));
  pyodide.FS.writeFile("/app/" + path, readFileSync(join(site, "app", path)));
}
// ブラウザ版と同じく、変換の進み具合を JS の関数で受け取る
pyodide.runPython(`
import sys
sys.path.insert(0, "/app")
import convert
`);
const progress = [];
pyodide.globals.get("convert").PROGRESS_HOOK = (done, total) => progress.push([done, total]);
const result = pyodide.runPython(`
import sys, io, zipfile, json
sys.path.insert(0, "/app")
import numpy as np
from PIL import Image
import convert, pack_builder
from mvcodec.decode import iter_decoded_frames

# 動く模様の 20 コマを PPM で書く (ブラウザ版と同じ形式)
import os
os.makedirs("/work/frames", exist_ok=True)
for t in range(20):
    y, x = np.mgrid[0:36, 0:64]
    img = np.stack([(x * 4 + t * 7) % 256, (y * 6 + t * 3) % 256, ((x + y) * 3) % 256], -1).astype(np.uint8)
    Image.fromarray(img).save(f"/work/frames/f{t:03d}.ppm")
counts = {}
# どのパックにも、リポジトリの LICENSE の全文が付いた LICENSE.txt と、プレイヤーの部分の作者が分かる metadata が入る
def check_license(archive):
    own = open("/app/LICENSE", encoding="utf-8").read()
    for folder in ("BP", "RP"):
        text = archive.read(folder + "/LICENSE.txt").decode("utf-8")
        assert "MIT License" in own and text.endswith(own) and "for the player in this pack" in text, folder
        metadata = json.loads(archive.read(folder + "/manifest.json"))["metadata"]
        assert metadata["authors"] == ["ntk758 (video player code)"], metadata
for mode in ("screen", "relief"):
    out = f"/work/{mode}.js"
    assert convert.main(["--frames-dir", "/work/frames", "--output", out, "--width", "64", "--height", "36", "--fps", "10",
                         "--palette", "auto", "--dither-method", "blue_noise" if mode == "screen" else "none",
                         "--device", "cpu", "--threads", "1", "--mode", mode, "--depth", "8"]) == 0
    text = open(out, encoding="utf-8").read()
    data = json.loads(text[text.index("{"):text.rindex("}") + 1])
    counts[mode] = sum(1 for _ in iter_decoded_frames(data))
    addon = pack_builder.build_addon_bytes([{"id": mode, "title": mode, "frames_js": text, "thumbnail": None, "sounds": []}],
                                           "Smoke", "smoke")
    assert "BP/scripts/frames_%s.js" % mode in zipfile.ZipFile(io.BytesIO(addon)).namelist()
    check_license(zipfile.ZipFile(io.BytesIO(addon)))
# MagicaVoxel の立体アニメ (ブラウザ版は .vox をそのまま渡し、サムネイルも Python で作る)
from mvcodec.volume import write_vox
vox_palette = np.zeros((256, 4), np.uint8)
vox_palette[0] = (230, 40, 40, 255)
models = [((8, 3, 4), np.array([[x, y, z, 1] for x in range(t, t + 3) for y in range(3) for z in range(4)], np.uint8))
          for t in range(5)]
with open("/work/walk.vox", "wb") as f:
    f.write(write_vox(models, vox_palette))
thumb = pack_builder.vox_thumbnail_png("/work/walk.vox", 256, "auto")
assert convert.main(["--input-vox", "/work/walk.vox", "--mode", "vox", "--output", "/work/vox.js", "--fps", "10",
                     "--palette", "auto", "--device", "cpu", "--threads", "1"]) == 0
text = open("/work/vox.js", encoding="utf-8").read()
counts["vox"] = sum(1 for _ in iter_decoded_frames(json.loads(text[text.index("{"):text.rindex("}") + 1])))
pack_builder.build_addon_bytes([{"id": "walk", "title": "walk", "frames_js": text, "thumbnail": thumb, "sounds": []}],
                               "Smoke", "smoke")
# 旧版の Minecraft 向け (web/worker.js と同じ組み立て。legacy_target.py)
import legacy_target
legacy = zipfile.ZipFile(io.BytesIO(pack_builder.build_addon_bytes(
    [{"id": "walk", "title": "walk", "frames_js": text, "thumbnail": thumb, "sounds": []}], "Smoke", "smoke",
    main_text=legacy_target.main_text(pack_builder.MAIN_SCRIPT.read_text(encoding="utf-8")),
    manifest_text=legacy_target.manifest_text(pack_builder.MANIFEST.read_text(encoding="utf-8")),
    lang_transform=legacy_target.lang_text)))
assert json.loads(legacy.read("BP/manifest.json"))["header"]["min_engine_version"] == [1, 21, 80]
assert "CustomCommand" not in legacy.read("BP/scripts/main.js").decode("utf-8")
check_license(legacy)
# だまし絵 (--view anamorphic) の .vox は、閉じた空洞を埋める (Pyodide には scipy が無いので、numpy だけの処理が動く)
shell = np.array([[x, y, z, 1] for x in range(1, 8) for y in range(1, 8) for z in range(1, 8) if {x, y, z} & {1, 7}], np.uint8)
with open("/work/shell.vox", "wb") as f:
    f.write(write_vox([((9, 9, 9), shell)], vox_palette))
assert convert.main(["--input-vox", "/work/shell.vox", "--mode", "vox", "--view", "anamorphic", "--output", "/work/shell.js",
                     "--fps", "10", "--palette", "auto", "--device", "cpu", "--threads", "1"]) == 0
text = open("/work/shell.js", encoding="utf-8").read()
*_, (shell_volume, _rgb) = iter_decoded_frames(json.loads(text[text.index("{"):text.rindex("}") + 1]))
counts["shell"] = int((shell_volume != 127).sum())
# 画像モード (web/worker.js の buildImageAddon と同じ: ffmpeg を使わず、コマと音声のチャンクから作る)
import convert_image_mode
_frames = [np.full((36, 64, 3), n * 20, np.uint8) for n in range(12)]
_files, _report = convert_image_mode.build_files(
    [{"id": "clip", "title": "clip", "fps": 10, "frames": iter(_frames), "audio": lambda seconds: [(0, "ogg", b"OggS")]}],
    width=64, height=36, methods=["a", "c"], namespace="smoke_img", pack_name="Smoke (Image)", audio_chunk_seconds=10,
    log=lambda _text: None)
_image = zipfile.ZipFile(io.BytesIO(convert_image_mode.zip_bytes(_files)))
assert "BP/scripts/image_main.js" in _image.namelist() and "RP/sounds/bvp_image/clip/chunk_0.ogg" in _image.namelist()
check_license(_image)
counts["image"] = _report["videos"][0]["frame_count"]
# 高画質の画像モード (web/image_frames.js・worker.js の planImage と buildImageAddon): Windows 版と同じ予算の計算で
# 大きさを決め、2 倍で描いた PNG を reduce(2) で縮めてから build_files に渡す (32bit の Pyodide でも動く)
from image_mode import budget
_plan = budget.plan([1.0], 512, 288, 30.0, "quality", 2, snap=True, source_size=(1920, 1080))
assert _plan["fits"], _plan
_w, _h = int(_plan["width"]), int(_plan["height"])
os.makedirs("/work/img/clip", exist_ok=True)
for _n in range(4):
    Image.fromarray(np.full((_h * 2, _w * 2, 3), _n * 40, np.uint8)).save(f"/work/img/clip/{_n:06d}.png")
_hq = [np.asarray(Image.open(f"/work/img/clip/{_n:06d}.png").convert("RGB").reduce(2)) for _n in range(4)]
_files, _report = convert_image_mode.build_files(
    [{"id": "clip", "title": "clip", "fps": float(_plan["fps"]), "frames": iter(_hq), "audio": None}],
    width=_w, height=_h, methods=["a"], namespace="smoke_img", pack_name="Smoke (Image)", audio_chunk_seconds=4,
    log=lambda _text: None)
counts["image_hq"] = [_report["videos"][0]["frame_count"], _report["videos"][0]["width"] == _w,
                      _report["videos"][0]["height"] == _h]
# 色が一定の面の塗り方 (--flat-areas smooth): 平らな面の判定と減色が 32bit の Pyodide でも最後まで動く
assert convert.main(["--frames-dir", "/work/frames", "--output", "/work/flat.js", "--width", "64", "--height", "36",
                     "--fps", "10", "--palette", "auto", "--dither-method", "blue_noise", "--device", "cpu", "--threads", "1",
                     "--flat-areas", "smooth"]) == 0
_text = open("/work/flat.js", encoding="utf-8").read()
counts["flat"] = sum(1 for _ in iter_decoded_frames(json.loads(_text[_text.index("{"):_text.rindex("}") + 1])))
json.dumps(counts)
`);
const counts = JSON.parse(result);
console.log(JSON.stringify(counts));
if (counts.screen !== 20 || counts.relief !== 20 || counts.vox !== 5 || counts.flat !== 20) process.exit(1);
// 7×7×7 の殻の中の閉じた空洞 (5×5×5) が埋まって、詰まった立方体 (343 マス) になる
if (counts.shell !== 343) process.exit(1);
// 画像モードのアドオンに 12 コマ全部が入る
if (counts.image !== 12) process.exit(1);
// 高画質の画像モード: 4 コマ全部が、予算の大きさで入る
if (JSON.stringify(counts.image_hq) !== JSON.stringify([4, true, true])) process.exit(1);
// 最後の進み具合は「全部済んだ」(各変換の最後に必ず呼ばれる)
console.log("progress calls", progress.length);
if (progress.length === 0 || progress.some(([done, total]) => done > total)) process.exit(1);
