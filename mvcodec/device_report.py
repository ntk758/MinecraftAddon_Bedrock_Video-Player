"""動作の報告 (TODO.md の P2-5)。OS・GPU とドライバの版・onnxruntime の提供者・DirectML の 1 回の推論を集め、
端末の報告 (.github/ISSUE_TEMPLATE/device_report.yml) に貼れる Markdown の表にする。

- 新しい依存は足さない。GPU は PowerShell の Get-CimInstance Win32_VideoController を 1 回呼んで読む
- DirectML の推論は、人物の切り抜きのモデル (初回にダウンロードしたもの) が手元にあるときだけ。無ければ飛ばす
- どの項目が失敗しても例外は出さず、その項目を「無い」「失敗」として残す (EXE の --self-check の結果を変えないため)
- 報告にはメールアドレス・ユーザー名・パスを入れない。モデルはファイル名だけ、エラーの文のホームのフォルダは ~ にする
"""
from __future__ import annotations

import json
import platform
import subprocess
import time
from pathlib import Path

GPU_QUERY = ("Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion | "
             "ConvertTo-Json -Compress")
GPU_TIMEOUT_S = 20
DIRECTML = "DmlExecutionProvider"


def _scrub(text: str) -> str:
    home = str(Path.home())
    return text.replace(home, "~").replace(home.replace("\\", "/"), "~")


def gpu_info(run=subprocess.run) -> list[dict]:
    """[{"name", "driver"}]。PowerShell が無い・失敗した・読めないときは []。"""
    try:
        result = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", GPU_QUERY], capture_output=True,
                     text=True, encoding="utf-8", errors="replace", timeout=GPU_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    try:
        data = json.loads(result.stdout or "null")
    except ValueError:
        return []
    items = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
    return [{"name": str(item.get("Name") or "").strip(), "driver": str(item.get("DriverVersion") or "").strip()}
            for item in items if isinstance(item, dict) and item.get("Name")]


def onnx_providers() -> list[str] | None:
    """onnxruntime の使える提供者の一覧。onnxruntime が無ければ None。"""
    try:
        import onnxruntime
    except ImportError:
        return None
    try:
        return list(onnxruntime.get_available_providers())
    except Exception:  # noqa: BLE001 (報告のための読み取り。失敗は「無い」として出す)
        return None


def default_model() -> Path | None:
    """人物の切り抜きのモデル (ダウンロード済みのもの) のパス。読めなければ None。"""
    try:
        from mvcodec.person import ANIME_MODEL_FILE, model_dir
    except ImportError:
        return None
    return model_dir() / ANIME_MODEL_FILE


def _zeros_for(input_info):
    import numpy as np

    shape = [dim if isinstance(dim, int) and dim > 0 else 1 for dim in (input_info.shape or [1])]
    return np.zeros(shape, np.float32)


def directml_probe(model: Path | None, providers: list[str] | None, session_factory=None) -> dict:
    """DirectML で 1 回推論する。返すのは {"status": "ok" | "failed" | "skipped" | "no_directml", ...}。

    ok なら "ms" (推論 1 回の時間)・"model" (ファイル名)・"providers" (セッションが実際に使うもの) が付く。"""
    if model is None or not Path(model).is_file():
        return {"status": "skipped"}
    if not providers or DIRECTML not in providers:
        return {"status": "no_directml"}
    try:
        if session_factory is None:
            import onnxruntime

            session_factory = onnxruntime.InferenceSession
        session = session_factory(str(model), providers=[DIRECTML, "CPUExecutionProvider"])
        first = session.get_inputs()[0]
        feed = {first.name: _zeros_for(first)}
        start = time.perf_counter()
        session.run(None, feed)
        ms = (time.perf_counter() - start) * 1000
        used = list(session.get_providers())
    except Exception as error:  # noqa: BLE001 (DirectML の失敗も報告の中身)
        return {"status": "failed", "model": Path(model).name, "error": _scrub(str(error))[:300]}
    return {"status": "ok", "ms": round(ms, 1), "model": Path(model).name, "providers": used}


def collect(version: str, run=subprocess.run, providers=..., model=...) -> dict:
    """報告の中身を集める。providers・model を渡さなければ、この PC から読む。"""
    if providers is ...:
        providers = onnx_providers()
    if model is ...:
        model = default_model()
    return {"app": version, "os": f"{platform.system()} {platform.version()}".strip() or "unknown",
            "python": platform.python_version(), "gpus": gpu_info(run=run), "providers": providers,
            "directml": directml_probe(model, providers), "gpu_renderer": gpu_renderer_probe()}


def gpu_renderer_probe() -> dict:
    """GPU の描き手 (wgpu-py。MMD の「GPU で速く作る」) で 1 枚描けるか。mmd_render_gpu.self_test の結果。"""
    try:
        from mvcodec import mmd_render_gpu

        return mmd_render_gpu.self_test()
    except Exception as error:  # noqa: BLE001 (報告は付け足し)
        return {"status": "failed", "error": _scrub(f"{type(error).__name__}: {error}")[:300]}


def _gpu_renderer_text(probe: dict) -> str:
    status = probe.get("status")
    if status == "ok":
        return f"ok ({probe['ms']} ms, {probe.get('adapter', '')}, {probe.get('backend', '')})"
    if status == "unavailable":
        return f"unavailable, drawing on the CPU ({probe.get('reason', '')})"
    if status == "failed":
        return f"failed, drawing on the CPU ({probe.get('error', '')})"
    return "not checked"


def _directml_text(probe: dict) -> str:
    status = probe.get("status", "skipped")
    if status == "ok":
        return f"ok ({probe['ms']} ms, {probe.get('model', '')}, {', '.join(probe.get('providers') or [])})"
    if status == "failed":
        return f"failed ({probe.get('model', '')}: {probe.get('error', '')})"
    if status == "no_directml":
        return "DirectML not available"
    return "skipped (no person-cutout model downloaded)"


def report_markdown(info: dict) -> str:
    """device_report.yml に貼る Markdown の表。"""
    def cell(text) -> str:
        return _scrub(str(text)).replace("|", "/").replace("\n", " ")

    gpus = "; ".join(f"{g['name']} (driver {g['driver'] or '?'})" for g in info.get("gpus") or []) or "(not found)"
    providers = ", ".join(info["providers"]) if info.get("providers") else "(not found)"
    rows = [("App", info.get("app", "")), ("OS", info.get("os", "")), ("Python", info.get("python", "")),
            ("GPU", gpus), ("onnxruntime providers", providers),
            ("DirectML inference", _directml_text(info.get("directml") or {})),
            ("GPU renderer (wgpu)", _gpu_renderer_text(info.get("gpu_renderer") or {}))]
    lines = ["| Item | Value |", "|---|---|"] + [f"| {name} | {cell(value)} |" for name, value in rows]
    return "\n".join(lines) + "\n"
