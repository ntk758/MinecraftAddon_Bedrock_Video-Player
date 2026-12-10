"""Windows 版の画面の「URL から追加」の画面 (スクリーンシステムの Phase 5、案 A)。

URL を入れ、「この動画を使う権利があることを自分で確かめた」のチェックを入れると「取得」が押せる。取得は裏の
スレッドで url_import.download_video を呼び、終わったら映像があるか確かめる (url_import.probe_downloaded)。
result は (保存したパス, 残すか) か None。取得したファイルは、残すにしなければ画面を閉じるときに消す (PackBuilderApp)。
"""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import url_import
from gui_window import place_over

POLL_MS = 100


def _mib(n) -> str:
    return f"{n / 2 ** 20:.1f}"


class UrlImportDialog(tk.Toplevel):
    def __init__(self, master, tr, dest_dir: Path, probe, download=url_import.download_video):
        super().__init__(master)
        self.tr = tr
        self.dest_dir = Path(dest_dir)
        self.probe = probe
        self.download = download
        self.result = None
        self.busy = False
        self.canceled = threading.Event()
        self.events: queue.Queue = queue.Queue()

        self.title(tr("url.title"))
        self.transient(master)
        self.resizable(False, False)
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=tr("url.prompt")).grid(row=0, column=0, columnspan=2, sticky="w")
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(frame, textvariable=self.url_var, width=64)
        self.url_entry.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 8))
        self.rights_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text=tr("url.rights_check"), variable=self.rights_var).grid(
            row=2, column=0, columnspan=2, sticky="w")
        self.keep_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text=tr("url.keep"), variable=self.keep_var).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(2, 8))
        self.status_var = tk.StringVar()
        ttk.Label(frame, textvariable=self.status_var, wraplength=460).grid(row=4, column=0, columnspan=2, sticky="w")
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(10, 0))
        self.download_button = ttk.Button(buttons, text=tr("url.download"), command=self.start)
        self.download_button.pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text=tr("url.cancel"), command=self.cancel).pack(side="left")

        self.url_var.trace_add("write", lambda *_: self._update_button())
        self.rights_var.trace_add("write", lambda *_: self._update_button())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self._update_button()
        place_over(self, master)
        self.url_entry.focus_set()

    def _update_button(self) -> None:
        ok = not self.busy and url_import.can_download(self.url_var.get(), self.rights_var.get())
        self.download_button.configure(state="normal" if ok else "disabled")

    def start(self) -> None:
        if self.busy or not url_import.can_download(self.url_var.get(), self.rights_var.get()):
            return
        try:
            url = url_import.validate_url(self.url_var.get())
        except url_import.UrlImportError as error:
            self.status_var.set(self.tr(error.key))
            return
        self.busy = True
        self.canceled.clear()
        self._update_button()
        self.status_var.set(self.tr("url.downloading", done=_mib(0), total="?"))
        threading.Thread(target=self._work, args=(url,), daemon=True).start()
        self.after(POLL_MS, self._poll)

    def _work(self, url: str) -> None:
        try:
            path = self.download(url, self.dest_dir, progress=lambda done, total: self.events.put(("progress", done, total)),
                                 cancel=self.canceled.is_set)
            url_import.probe_downloaded(path, self.probe)
            self.events.put(("done", path))
        except url_import.UrlImportError as error:
            self.events.put(("error", error.key))
        except Exception:  # noqa: BLE001 (取得の失敗はどれも「取得できませんでした」として画面に出す)
            self.events.put(("error", "url.failed"))

    def _poll(self) -> None:
        if not self.winfo_exists():
            return
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "progress":
                    _, done, total = event
                    self.status_var.set(self.tr("url.downloading", done=_mib(done),
                                                total=_mib(total) if total else "?"))
                elif event[0] == "done":
                    self.busy = False
                    if self.canceled.is_set():
                        url_import.cleanup_downloads([(event[1], False)])
                        self.destroy()
                        return
                    self.result = (event[1], bool(self.keep_var.get()))
                    self.destroy()
                    return
                else:
                    self.busy = False
                    if self.canceled.is_set():
                        self.destroy()
                        return
                    self.status_var.set(self.tr(event[1]))
                    self._update_button()
                    return
        except queue.Empty:
            pass
        self.after(POLL_MS, self._poll)

    def cancel(self) -> None:
        """取得中なら止めてから閉じる (書きかけのファイルは download_video が消す)。取得していなければすぐ閉じる。"""
        if self.busy:
            self.canceled.set()
            self.status_var.set(self.tr("url.canceled"))
            return
        self.destroy()
