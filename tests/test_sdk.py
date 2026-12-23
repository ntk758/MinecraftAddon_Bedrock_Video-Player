"""開発者向けの部品 (packages/minecraft-video-engine): 写しが元と同じこと、復号が Python と同じこと、型の書き漏れ、npm に入るもの。"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build_sdk  # noqa: E402
from mvcodec.decode import iter_decoded_frames  # noqa: E402
from test_playback_control import drive, scene  # noqa: E402,F401 (scene はフィクスチャ)
from test_screen_block import screen_record  # noqa: E402
from test_screen_commands import READY  # noqa: E402
from test_volume import convert_volume, make_blob_frames  # noqa: E402

PACKAGE = ROOT / "packages" / "minecraft-video-engine"
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def node(*args):
    return subprocess.run(["node", *map(str, args)], capture_output=True, text=True, encoding="utf-8", cwd=ROOT)


def test_the_copied_modules_are_the_ones_the_addon_uses():
    assert build_sdk.outdated() == [], "python scripts/build_sdk.py で写し直す"
    # 写しが読むのは、写しの中のファイルだけ (アドオンの外で動くように、Minecraft の API も読まない)
    for name in build_sdk.MODULES:
        for target in re.findall(r'^import .* from "(.+)";', (PACKAGE / "lib" / name).read_text(encoding="utf-8"), re.M):
            assert target.removeprefix("./") in build_sdk.MODULES, (name, target)


def test_a_stale_copy_is_reported_and_refreshed(tmp_path):
    package = tmp_path / "package"
    build_sdk.build(package)
    assert build_sdk.outdated(package) == []
    (package / "lib" / "codec.js").write_text("old", encoding="utf-8")
    (package / "lib" / "gone.js").write_text("removed upstream", encoding="utf-8")
    assert build_sdk.outdated(package) == ["lib/codec.js", "lib/gone.js"]
    build_sdk.build(package)
    assert build_sdk.outdated(package) == []


@needs_node
def test_client():
    result = node("--test", "tests/js/sdk_client_test.mjs")
    assert result.returncode == 0, result.stdout + result.stderr


@needs_node
@pytest.mark.parametrize("encoding", ["planes", "voxels"])
def test_decoder_matches_the_python_decoder_for_volumes(tmp_path, encoding):
    make_blob_frames(tmp_path / "frames")
    out = tmp_path / "frames_demo.js"
    check_decoder(convert_volume(tmp_path / "frames", out, "relief", "--volume-encoding", encoding), out)


@needs_node
def test_decoder_matches_the_python_decoder_for_flat_videos(tmp_path):
    data = json.loads((ROOT / "web" / "media" / "hero_blocks.json").read_text(encoding="utf-8"))["frameData"]
    path = tmp_path / "hero.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    check_decoder(data, path)


def check_decoder(data, path):
    result = node("tests/js/sdk_decode.mjs", path)
    assert result.returncode == 0, result.stderr
    got = json.loads(result.stdout)
    depth = data.get("depth") or 1
    assert got["size"] == [data["width"], data["height"], depth]
    assert got["duration"] == pytest.approx(data["frame_count"] / data["fps"])
    assert got["at"] == int(0.25 * data["fps"])
    boards = [board.reshape(-1) for board, _rgb in iter_decoded_frames(data)]
    assert len(got["frames"]) == len(boards) == data["frame_count"]
    assert got["frames"] == [board.tolist() for board in boards]
    assert got["seekMismatches"] == [] and got["afterCancel"]
    gop = 0
    for frame, (first, last) in enumerate(got["blocks"]):
        while data["gop_boundaries"][gop + 1] <= frame:
            gop += 1
        palette = data["level_blocks"][gop] if data["adaptive_palette"] else data["level_blocks"]
        for level, block in ((boards[frame][0], first), (boards[frame][-1], last)):
            assert block == (palette[level] if 0 <= level < len(palette) else None)


@needs_node
def test_unknown_data_is_refused():
    script = ("import { VideoDecoder } from './packages/minecraft-video-engine/index.js';"
              "for (const data of [null, {}, { format: 'other' }]) {"
              " try { new VideoDecoder(data); console.log('accepted'); } catch (e) { console.log(e.name); } }")
    assert node("--input-type=module", "-e", script).stdout.split() == ["TypeError"] * 3


@needs_node
def test_every_export_has_a_type():
    listed = node("--input-type=module", "-e", "import * as sdk from './packages/minecraft-video-engine/index.js';"
                                               "console.log(Object.keys(sdk).sort().join('\\n'))")
    assert listed.returncode == 0, listed.stderr
    types = (PACKAGE / "index.d.ts").read_text(encoding="utf-8")
    declared = re.findall(r"^export (?:declare )?(?:const|function|class) (\w+)", types, re.M)
    assert sorted(declared) == listed.stdout.split()


@pytest.mark.skipif(shutil.which("npm") is None, reason="npm が必要")
def test_the_npm_package_holds_only_what_it_needs():
    result = subprocess.run([shutil.which("npm"), "pack", "--dry-run", "--json", "--ignore-scripts"],
                            capture_output=True, text=True, encoding="utf-8", cwd=PACKAGE)
    assert result.returncode == 0, result.stderr
    packed = json.loads(result.stdout)
    packed = packed[0] if isinstance(packed, list) else next(iter(packed.values()))
    assert packed["name"] == "@ntk758/minecraft-video-engine"
    assert sorted(f["path"] for f in packed["files"]) == sorted([
        "LICENSE", "README.md", "client.js", "decoder.js", "index.d.ts", "index.js", "package.json",
        *(f"lib/{name}" for name in build_sdk.MODULES)])


@needs_node
def test_the_addon_accepts_what_the_client_sends_and_the_client_reads_what_it_announces(scene, tmp_path):  # noqa: F811
    """SDK が送った文を本物の main.js (モックの Minecraft) に渡し、main.js の知らせを SDK に渡す。"""
    script = """
import { VideoClient } from "./packages/minecraft-video-engine/index.js";
const sent = [];
const video = new VideoClient({ sendScriptEvent: (id, message) => sent.push([id, message]) });
const screen = video.screen(1);
screen.volume(0.4); screen.loop(true); screen.redstone("toggle"); screen.ambientLight(true); screen.particles("smoke");
screen.spatialAudio(true); screen.addCue(0.2, "say hi"); screen.setPlaylist(["a", "a"]); screen.seek(0.1);
screen.pause(); screen.clearCues();
video.allScreens().stop();
console.log(JSON.stringify(sent));
"""
    result = node("--input-type=module", "-e", script)
    assert result.returncode == 0, result.stderr
    sent = json.loads(result.stdout)
    path, _ = scene
    steps = [*READY]
    for event_id, message in sent:
        steps += [{"event": event_id, "message": message}, {"run": 2}, {"dp": message}]
    out = drive(tmp_path / "addon", {"a": path}, steps)
    assert out["errors"] == [] and out["warnings"] == []

    def saved(label):
        return screen_record(out, label)

    assert saved("1 volume 40")["volume"] == 0.4 and saved("1 loop on")["loop"] is True
    effects = saved("1 spatial on")
    assert (effects["redstone"], effects["ambient"], effects["particles"], effects["spatial"]) == ("toggle", True, "smoke", True)
    assert saved("1 cue 0.2 say hi")["cues"] == [[0.2, "say hi"]] and saved("1 cueclear")["cues"] == []
    assert saved("1 list add a")["list"] == ["a", "a"]
    assert saved("1 pause")["state"] == "paused" and saved("all stop")["state"] == "stopped"

    announced = [[event_id, message] for _, event_id, message in out["scriptEvents"]]
    reader = f"""
import {{ VideoClient }} from "./packages/minecraft-video-engine/index.js";
let receive;
const video = new VideoClient({{ afterEvents: {{ scriptEventReceive: {{ subscribe: (callback) => (receive = callback) }} }} }});
const seen = [];
video.on("*", (event) => seen.push([event.type, event.screen, event.video]));
for (const [id, message] of {json.dumps(announced)}) receive({{ id, message }});
console.log(JSON.stringify(seen));
"""
    seen = json.loads(node("--input-type=module", "-e", reader).stdout)
    assert len(seen) == len(announced)
    assert ["play", 1, "a"] in seen and ["pause", 1, "a"] in seen and ["stop", 1, "a"] in seen


@pytest.mark.skipif(shutil.which("tsc") is None, reason="TypeScript (tsc) がある所だけ")
def test_the_types_compile(tmp_path):
    (tmp_path / "use.ts").write_text('''
import { VideoClient, VideoDecoder, PlaybackClock, ScreenManager, averageColor, BLOCK_COLORS, type ScreenRenderer } from "sdk";
declare const system: any; declare const renderer: ScreenRenderer;
const video = new VideoClient(system, { namespace: "movie" });
video.screen(1).redstone("follow");
// @ts-expect-error 決まった値だけ
video.screen(1).redstone("sometimes");
const stop: () => void = video.on("subtitle", (event) => event.text?.length);
const decoder = new VideoDecoder({ width: 1, height: 1, fps: 10, frame_count: 1, format: "varint_rle_v6" });
const job: Generator<void, Int16Array, void> = decoder.decodeJob(0);
const color: number | undefined = averageColor(decoder.board, (level) => BLOCK_COLORS[decoder.palette[level]?.block])?.light;
const ticks: number = new PlaybackClock().advance(0, 1);
const store = new Map<string, string | undefined>();
new ScreenManager({ storage: { read: (key) => store.get(key), write: (key, value) => { store.set(key, value); } }, createRenderer: () => renderer });
''', encoding="utf-8")
    (tmp_path / "tsconfig.json").write_text(json.dumps({
        "compilerOptions": {"strict": True, "noEmit": True, "target": "es2022", "module": "esnext", "moduleResolution": "bundler",
                            "types": [], "lib": ["es2022", "dom"], "paths": {"sdk": [(PACKAGE / "index.d.ts").as_posix()]}},
        "files": ["use.ts"]}), encoding="utf-8")
    result = subprocess.run([shutil.which("tsc"), "-p", str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stdout
