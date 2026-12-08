"""専用サーバー (BDS) にアドオンを入れて起動し、読み込みのエラーを見る (TODO.md の P1-1)。

    python scripts/bds_smoke.py --bds D:\\bds --addon out\\check\\badapple.mcaddon --addon out\\check\\badapple_img.mcaddon

- BDS はダウンロードしない。Microsoft のページから入れたフォルダ (bedrock_server.exe のある所) を --bds で渡す
- .mcaddon の中のパック (manifest.json のあるフォルダ) を worlds/<ワールド>/behavior_packs・resource_packs に入れ、
  world_behavior_packs.json・world_resource_packs.json に pack_id と version を足す (同じ ID は置き換える)
- server.properties の level-name をそのワールドに、texturepack-required を true にする (元は .bak に残す)
- 起動して「Server started」の行まで待ち、その間の [Scripting] と ERROR の行を集めて、stop で終わらせる。
  エラーの行があれば終了コード 1
- 行の形 (「Server started」・[Scripting]) は BDS の版で変わるかもしれない。最初は手で 1 回起動して確かめる
"""
from __future__ import annotations

import argparse
import json
import queue
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mvcodec.resources import use_utf8_for_pipes  # noqa: E402

DEFAULT_WORLD = "bvp_smoke"
STARTED = "Server started"


def _safe_members(z: zipfile.ZipFile) -> list[str]:
    names = z.namelist()
    for name in names:
        path = PurePosixPath(name.replace("\\", "/"))
        # ":" はどの部分でも断る (BP/C:/x は Windows で target / "C:/x" が C: の直下になる)
        if path.is_absolute() or ".." in path.parts or any(":" in part for part in path.parts):
            raise ValueError(f"アドオンの中に、外へ出るパスがあります: {name}")
    return names


def _pack_type(manifest: dict) -> str:
    types = {m.get("type") for m in manifest.get("modules", [])}
    return "resource" if "resources" in types else "behavior"


def _register(path: Path, pack_id: str, version) -> None:
    entries = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    entries = [e for e in entries if e.get("pack_id") != pack_id] + [{"pack_id": pack_id, "version": version}]
    path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")


def _set_properties(bds_dir: Path, world: str) -> None:
    props = bds_dir / "server.properties"
    if not props.is_file():
        raise RuntimeError(f"server.properties がありません: {props}")
    backup = bds_dir / "server.properties.bak"
    if not backup.exists():
        shutil.copy(props, backup)
    lines = props.read_text(encoding="utf-8").splitlines()
    wanted = {"level-name": world, "texturepack-required": "true"}
    out, seen = [], set()
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if key in wanted and not line.lstrip().startswith("#"):
            out.append(f"{key}={wanted[key]}")
            seen.add(key)
        else:
            out.append(line)
    out += [f"{k}={v}" for k, v in wanted.items() if k not in seen]
    props.write_text("\n".join(out) + "\n", encoding="utf-8")


def install_packs(bds_dir: Path, world: str, addon: Path) -> list[dict]:
    """アドオンのパックをワールドに入れて登録する。返すのは [{"type", "pack_id", "version", "folder"}]。"""
    bds_dir, addon = Path(bds_dir), Path(addon)
    world_dir = bds_dir / "worlds" / world
    packs = []
    with zipfile.ZipFile(addon) as z:
        names = _safe_members(z)
        roots = sorted({str(PurePosixPath(n).parent) for n in names if PurePosixPath(n).name == "manifest.json"})
        for root in roots:
            manifest = json.loads(z.read(f"{root}/manifest.json" if root != "." else "manifest.json"))
            kind = _pack_type(manifest)
            folder = f"{addon.stem}_{PurePosixPath(root).name or 'pack'}"
            target = world_dir / f"{kind}_packs" / folder
            if target.exists():
                shutil.rmtree(target)
            prefix = "" if root == "." else root + "/"
            for name in names:
                if name.startswith(prefix) and not name.endswith("/"):
                    out = target / name[len(prefix):]
                    if not out.resolve().is_relative_to(target.resolve()):
                        raise ValueError(f"アドオンの中に、外へ出るパスがあります: {name}")
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(z.read(name))
            header = manifest["header"]
            _register(world_dir / f"world_{kind}_packs.json", header["uuid"], header["version"])
            packs.append({"type": kind, "pack_id": header["uuid"], "version": header["version"], "folder": str(target)})
    _set_properties(bds_dir, world)
    return packs


def run_smoke(bds_dir: Path, timeout_s: float = 120, command: list[str] | None = None) -> dict:
    """BDS を起動し、「Server started」まで (最大 timeout_s 秒) の [Scripting] と ERROR の行を集めて、stop で終わらせる。"""
    bds_dir = Path(bds_dir)
    command = command or [str(bds_dir / "bedrock_server.exe")]
    began = time.monotonic()
    process = subprocess.Popen(command, cwd=bds_dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    lines: queue.Queue = queue.Queue()

    def reader():
        assert process.stdout is not None
        for line in process.stdout:
            lines.put(line.rstrip("\r\n"))
        lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    errors, warnings, started = [], [], False
    while True:
        left = timeout_s - (time.monotonic() - began)
        if left <= 0:
            break
        try:
            line = lines.get(timeout=left)
        except queue.Empty:
            break
        if line is None:
            break
        if " ERROR]" in line or line.startswith("ERROR"):
            errors.append(line)
        elif "[Scripting]" in line:
            warnings.append(line)
        if STARTED in line:
            started = True
            break
    try:
        if process.poll() is None and process.stdin:
            process.stdin.write("stop\n")
            process.stdin.flush()
        process.wait(timeout=30 if started else 1)
    except (OSError, subprocess.TimeoutExpired):
        process.kill()
        process.wait()
    return {"started": started, "errors": errors, "warnings": warnings,
            "seconds": round(time.monotonic() - began, 1)}


def main(argv=None) -> int:
    use_utf8_for_pipes()
    parser = argparse.ArgumentParser(description="BDS にアドオンを入れて起動し、読み込みのエラーを見る")
    parser.add_argument("--bds", default=None, help="BDS のフォルダ (bedrock_server.exe のある所)")
    parser.add_argument("--addon", action="append", default=[], help="入れる .mcaddon (複数可)")
    parser.add_argument("--world", default=DEFAULT_WORLD, help=f"ワールドの名前 (既定 {DEFAULT_WORLD})")
    parser.add_argument("--timeout", type=float, default=120, help="起動を待つ秒 (既定 120)")
    args = parser.parse_args(argv)
    if not args.bds:
        print("エラー: BDS のフォルダを --bds で渡してください (BDS は Microsoft のページから入れます。このスクリプトは"
              "ダウンロードしません)", file=sys.stderr)
        return 1
    bds_dir = Path(args.bds)
    if not (bds_dir / "bedrock_server.exe").is_file() and not (bds_dir / "bedrock_server").is_file():
        print(f"エラー: bedrock_server が見つかりません: {bds_dir}", file=sys.stderr)
        return 1
    try:
        for addon in args.addon:
            for pack in install_packs(bds_dir, args.world, Path(addon)):
                print(f"入れました: {pack['type']} {pack['pack_id']} {pack['version']}")
    except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile) as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1
    exe = "bedrock_server.exe" if (bds_dir / "bedrock_server.exe").is_file() else "bedrock_server"
    result = run_smoke(bds_dir, args.timeout, [str(bds_dir / exe)])
    print(f"起動: {'できた' if result['started'] else 'できなかった (時間切れか途中で終わった)'} ({result['seconds']} 秒)")
    for line in result["warnings"]:
        print(f"  警告: {line}")
    for line in result["errors"]:
        print(f"  エラー: {line}")
    return 0 if result["started"] and not result["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
