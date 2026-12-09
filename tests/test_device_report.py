"""mvcodec/device_report.py (動作の報告: OS・GPU・onnxruntime・DirectML の 1 回の推論、TODO.md の P2-5) のテスト。

PowerShell・onnxruntime・モデルは使わない (偽物の関数を渡す)。
"""
import json
import subprocess
from pathlib import Path

import pytest

from mvcodec import device_report as dr


def fake_run(stdout="", returncode=0, raises=None):
    def run(cmd, **kwargs):
        if raises:
            raise raises
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr="")
    return run


def test_gpus_are_read_from_one_powershell_call():
    text = json.dumps([{"Name": "NVIDIA GeForce RTX 4060", "DriverVersion": "32.0.15.6094"},
                       {"Name": "Intel(R) UHD Graphics", "DriverVersion": "31.0.101.4502"}])
    assert dr.gpu_info(run=fake_run(text)) == [
        {"name": "NVIDIA GeForce RTX 4060", "driver": "32.0.15.6094"},
        {"name": "Intel(R) UHD Graphics", "driver": "31.0.101.4502"}]
    # GPU が 1 つだと ConvertTo-Json は配列でなく 1 つの物を返す
    one = json.dumps({"Name": "AMD Radeon RX 9070 XT", "DriverVersion": "32.0.21001.9024"})
    assert dr.gpu_info(run=fake_run(one)) == [{"name": "AMD Radeon RX 9070 XT", "driver": "32.0.21001.9024"}]


@pytest.mark.parametrize("run", [fake_run(raises=FileNotFoundError("powershell")), fake_run(returncode=1),
                                 fake_run("not json"), fake_run(raises=subprocess.TimeoutExpired("x", 1))])
def test_a_failing_gpu_query_gives_an_empty_list(run):
    assert dr.gpu_info(run=run) == []


def test_directml_probe_is_skipped_without_a_model(tmp_path):
    assert dr.directml_probe(tmp_path / "none.onnx", providers=["DmlExecutionProvider"]) == {"status": "skipped"}


def test_directml_probe_is_skipped_without_the_provider(tmp_path):
    model = tmp_path / "m.onnx"
    model.write_bytes(b"x")
    assert dr.directml_probe(model, providers=["CPUExecutionProvider"]) == {"status": "no_directml"}


def test_directml_probe_reports_time_and_providers(tmp_path):
    model = tmp_path / "isnetis.onnx"
    model.write_bytes(b"x")

    class Session:
        def __init__(self, path, providers):
            self.path, self.asked = path, providers

        def get_inputs(self):
            return [type("I", (), {"name": "img", "shape": [1, 3, 8, 8]})()]

        def get_providers(self):
            return ["DmlExecutionProvider", "CPUExecutionProvider"]

        def run(self, _out, feed):
            assert feed["img"].shape == (1, 3, 8, 8)
            return [feed["img"]]

    result = dr.directml_probe(model, providers=["DmlExecutionProvider", "CPUExecutionProvider"], session_factory=Session)
    assert result["status"] == "ok" and result["model"] == "isnetis.onnx"
    assert result["providers"] == ["DmlExecutionProvider", "CPUExecutionProvider"] and result["ms"] >= 0


def test_directml_probe_failure_is_reported_not_raised(tmp_path):
    model = tmp_path / "m.onnx"
    model.write_bytes(b"x")

    def broken(path, providers):
        raise RuntimeError(f"DirectML failed at {Path.home() / 'secret'}")

    result = dr.directml_probe(model, providers=["DmlExecutionProvider"], session_factory=broken)
    assert result["status"] == "failed" and str(Path.home()) not in result["error"]


def test_report_is_a_markdown_table_without_the_home_path():
    info = {"app": "6.45.0", "os": "Windows 10.0.26300", "python": "3.12.7",
            "gpus": [{"name": "NVIDIA GeForce RTX 4060", "driver": "32.0.15.6094"}],
            "providers": ["DmlExecutionProvider", "CPUExecutionProvider"],
            "directml": {"status": "ok", "ms": 41.5, "model": "isnetis.onnx", "providers": ["DmlExecutionProvider"]}}
    text = dr.report_markdown(info)
    assert text.splitlines()[0].startswith("| ") and "| --- |" in text.replace("|---|", "| --- |")
    for part in ("6.45.0", "Windows 10.0.26300", "NVIDIA GeForce RTX 4060", "32.0.15.6094", "DmlExecutionProvider",
                 "41.5"):
        assert part in text
    assert str(Path.home()) not in text


def test_report_says_when_nothing_was_found():
    text = dr.report_markdown({"app": "1", "os": "x", "python": "3", "gpus": [], "providers": None,
                               "directml": {"status": "skipped"}})
    assert "(not found)" in text and "skipped" in text


def test_collect_survives_every_part_failing(monkeypatch):
    info = dr.collect("9.9.9", run=fake_run(raises=OSError("no shell")), providers=None, model=None)
    assert info["app"] == "9.9.9" and info["gpus"] == [] and info["directml"] == {"status": "skipped"}
    assert info["os"]


def test_report_shows_whether_the_gpu_renderer_can_draw():
    base = {"app": "1", "os": "x", "python": "3", "gpus": [], "providers": None, "directml": {"status": "skipped"}}
    ok = dr.report_markdown({**base, "gpu_renderer": {"status": "ok", "ms": 12.3, "adapter": "AMD Radeon RX 9070 XT",
                                                      "backend": "Vulkan"}})
    assert "| GPU renderer (wgpu) | ok (12.3 ms, AMD Radeon RX 9070 XT, Vulkan) |" in ok
    off = dr.report_markdown({**base, "gpu_renderer": {"status": "unavailable", "reason": "no wgpu"}})
    assert "| GPU renderer (wgpu) | unavailable, drawing on the CPU (no wgpu) |" in off
    failed = dr.report_markdown({**base, "gpu_renderer": {"status": "failed", "error": "boom"}})
    assert "| GPU renderer (wgpu) | failed, drawing on the CPU (boom) |" in failed


def test_collect_asks_the_gpu_renderer(monkeypatch):
    from mvcodec import mmd_render_gpu

    monkeypatch.setattr(mmd_render_gpu, "self_test", lambda: {"status": "unavailable", "reason": "test"})
    info = dr.collect("9.9.9", run=fake_run(raises=OSError("no shell")), providers=None, model=None)
    assert info["gpu_renderer"] == {"status": "unavailable", "reason": "test"}


def test_collect_survives_the_gpu_renderer_check_breaking(monkeypatch):
    from mvcodec import mmd_render_gpu

    def broken():
        raise OSError("dll")

    monkeypatch.setattr(mmd_render_gpu, "self_test", broken)
    info = dr.collect("9.9.9", run=fake_run(raises=OSError("no shell")), providers=None, model=None)
    assert info["gpu_renderer"]["status"] == "failed" and "dll" in info["gpu_renderer"]["error"]


def test_self_check_prints_the_report_before_the_last_line(monkeypatch, capsys):
    import video_player_gui

    monkeypatch.setattr(dr, "collect", lambda version, **_k: {
        "app": version, "os": "Windows test", "python": "3", "gpus": [], "providers": None,
        "directml": {"status": "skipped"}})
    assert video_player_gui.self_check([]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[-1].startswith("self-check ok (v")
    assert any("Windows test" in line for line in lines[:-1])


def test_self_check_survives_a_console_that_cannot_show_japanese(monkeypatch):
    """英語の Windows のコンソール (cp1252) では日本語を書けない。GPU の描き手が使えない理由は日本語なので、
    それが報告に入っても自己診断は落ちない (GitHub の windows のランナーで落ちた)。"""
    import io
    import sys
    import video_player_gui

    monkeypatch.setattr(dr, "collect", lambda version, **_k: {
        "app": version, "os": "Windows test", "python": "3", "gpus": [], "providers": None,
        "directml": {"status": "skipped"},
        "gpu_renderer": {"status": "unavailable", "reason": "wgpu-py を読み込めません"}})
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252", errors="strict"))
    assert video_player_gui.self_check([]) == 0
    sys.stdout.flush()
    lines = raw.getvalue().decode("cp1252").strip().splitlines()
    assert lines[-1].startswith("self-check ok (v")
    assert any("GPU renderer (wgpu)" in line and "unavailable" in line for line in lines)


def test_self_check_still_passes_when_the_report_breaks(monkeypatch, capsys):
    import video_player_gui

    def broken(version, **_k):
        raise RuntimeError("boom")

    monkeypatch.setattr(dr, "collect", broken)
    assert video_player_gui.self_check([]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("self-check ok (v")


def test_device_report_texts_exist():
    from gui_i18n import Translator

    tr = Translator("ja")
    for key in ("help.device_report", "help.device_report_copied"):
        assert tr(key) != key


def test_gui_report_text_for_the_clipboard(monkeypatch):
    import video_player_gui

    monkeypatch.setattr(dr, "collect", lambda version, **_k: {
        "app": version, "os": "Windows test", "python": "3", "gpus": [], "providers": None,
        "directml": {"status": "skipped"}})
    assert "| OS | Windows test |" in video_player_gui.device_report_text()

    def broken(version, **_k):
        raise RuntimeError("boom")

    monkeypatch.setattr(dr, "collect", broken)
    assert "unavailable (boom)" in video_player_gui.device_report_text()
