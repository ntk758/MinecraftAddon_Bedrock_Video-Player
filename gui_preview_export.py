"""Windows 版の「プレビュー動画を書き出す」: 作り終わった後に、ブロックモードの動画のプレビュー (GIF と同じ復元) か、MMD を描いた
見せ場 (MP4) を、横 16:9 か縦 9:16 の MP4 にする (mvcodec/preview_video.py)。

書き出せるもの (source) は dict:
  {"kind": "preview", "id": 動画 ID, "frames_js": frames_*.js の中身, "audio": 音のある元のファイル or None}
  {"kind": "clip", "id": 動画 ID, "path": MMD を描いた MP4}
"""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from gui_window import place_over
from mvcodec import preview_video

ASPECT_CHOICES = ("9:16", "16:9")  # 縦 (Shorts・TikTok) を先に
DEFAULT_ASPECT = "9:16"
# 書き出すプレビューのコマの上限 (GIF の 4 倍。1920 の枠に広げるのは 1 コマずつなので、上限は元の小さなコマの合計)
EXPORT_MAX_BYTES = 64 * 1024 * 1024


def source_label(tr, source: dict) -> str:
    key = "export.source_clip" if source["kind"] == "clip" else "export.source_preview"
    return tr(key, id=source["id"])


def default_output(build_output: Path, source: dict, aspect: str) -> Path:
    """作ったアドオンの隣の <名前>_<ID>_<16x9 か 9x16>.mp4。"""
    build_output = Path(build_output)
    return build_output.with_name(f"{build_output.stem}_{source['id']}_{aspect.replace(':', 'x')}.mp4")


def export_source(source: dict, output, aspect: str = DEFAULT_ASPECT, credit: str | None = None,
                  ffmpeg: str = "ffmpeg", sound: bool = True) -> Path:
    """source を MP4 にする。クレジットは前後の空白を除き、空なら付けない。sound が偽なら元の音声を入れない。"""
    credit = (credit or "").strip() or None
    if source["kind"] == "clip":
        return preview_video.reframe_video(source["path"], output, aspect=aspect, credit=credit, ffmpeg=ffmpeg,
                                           sound=sound)
    from mvcodec.preview import render_preview

    text = source["frames_js"]
    data = json.loads(text[text.index("{"):text.rindex("}") + 1])
    preview = render_preview(data, max_bytes=EXPORT_MAX_BYTES)
    return preview_video.write_preview_video(preview, output, aspect=aspect, credit=credit,
                                             audio=source.get("audio") if sound else None, ffmpeg=ffmpeg)


class ExportDialog(tk.Toplevel):
    """書き出すもの・形・クレジット・音声を選ぶ小さな画面。閉じた後の result は {"source", "aspect", "credit", "sound"}
    (やめたら None)。"""

    def __init__(self, parent, tr, sources: list[dict]):
        super().__init__(parent)
        self.tr = tr
        self.sources = sources
        self.result = None
        self.title(tr("export.title"))
        self.transient(parent)
        self.resizable(False, False)
        pad = {"padx": 8, "pady": 4}
        ttk.Label(self, text=tr("export.source")).grid(row=0, column=0, sticky="w", **pad)
        self.labels = [source_label(tr, s) for s in sources]
        self.source = tk.StringVar(value=self.labels[0] if self.labels else "")
        ttk.Combobox(self, textvariable=self.source, values=self.labels, state="readonly", width=40).grid(
            row=0, column=1, sticky="ew", **pad)
        ttk.Label(self, text=tr("export.aspect")).grid(row=1, column=0, sticky="w", **pad)
        self.aspect = tk.StringVar(value=DEFAULT_ASPECT)
        shapes = ttk.Frame(self)
        shapes.grid(row=1, column=1, sticky="w", **pad)
        for column, aspect in enumerate(ASPECT_CHOICES):
            key = "export.vertical" if aspect == "9:16" else "export.horizontal"
            ttk.Radiobutton(shapes, text=tr(key), value=aspect, variable=self.aspect).grid(row=0, column=column,
                                                                                          padx=(0, 12))
        ttk.Label(self, text=tr("export.credit")).grid(row=2, column=0, sticky="w", **pad)
        self.credit = tk.StringVar(value="")
        ttk.Entry(self, textvariable=self.credit, width=40).grid(row=2, column=1, sticky="ew", **pad)
        self.sound = tk.BooleanVar(value=True)
        ttk.Checkbutton(self, text=tr("export.sound"), variable=self.sound).grid(row=3, column=1, sticky="w", **pad)
        ttk.Label(self, text=tr("export.hint"), wraplength=420, foreground="#555555").grid(
            row=4, column=0, columnspan=2, sticky="w", **pad)
        buttons = ttk.Frame(self)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", **pad)
        ttk.Button(buttons, text=tr("export.ok"), command=self._accept).grid(row=0, column=0, padx=4)
        ttk.Button(buttons, text=tr("export.cancel"), command=self.destroy).grid(row=0, column=1)
        place_over(self, parent)

    def _accept(self) -> None:
        if self.source.get() not in self.labels:
            return
        self.result = {"source": self.sources[self.labels.index(self.source.get())], "aspect": self.aspect.get(),
                       "credit": self.credit.get().strip(), "sound": bool(self.sound.get())}
        self.destroy()
