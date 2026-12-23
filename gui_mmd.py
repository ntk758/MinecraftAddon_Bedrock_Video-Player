"""Windows 版の画面の「MMD のダンスを追加」の画面 (docs/research/mmd_image_mode_design_2026-11.md の 2 章)。

モデル・ダンス・表情と口・曲・ケースの奥の絵と、作るもの (画像モードはいつも、ブロックモードはチェック)・細かさ・表情・
物理を 1 つの画面で選ぶ。選んだ中身は dict (mmd_settings) で、動画リストの 1 行に持たせる。
"""
from __future__ import annotations

import math
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from gui_i18n import fit_comboboxes
from gui_window import place_over

DETAILS = ("standard", "high", "max", "mesh")   # mesh はなめらか (三角形)
DEFAULT_DETAIL = "high"
PHYSICS = ("off", "light", "standard", "full")
DEFAULT_PHYSICS = "standard"
DANCE_SUFFIXES = (".vmd", ".bvh")
# 「動画に描く」の大きさ (mvcodec.mmd_video.RENDER_PRESETS のうち、画面に出すもの)
RENDER_CHOICES = ("mobile", "standard", "high")
DEFAULT_RENDER = "standard"
DEFAULT_CLIP_SECONDS = 15.0
DEFAULT_BACKGROUND = "#202430"   # mmd_video.VideoJob.background の既定 (32, 36, 48) と同じ色
# 水槽の人物のテクスチャの目安 (MiB、細かさごと)。Alicia_solid と 2分ループステップ1 の 10 秒、物理 standard を
# scripts/bench_mmd_figure.py で測った値 (2026-11-28、この PC。standard = 256x1・high = 256x2・max = 384x2)。
# モデルで変わるので、画面の見込みは「おおよそ」と書いて出す。
FIGURE_TEXTURE_MIB = {"standard": 5.33, "high": 17.97, "max": 51.47,
                      # なめらか (三角形) は 1 枚のシート (既定 2048 × 2048、RGBA)。細かさはシートに合わせて決まるので、いつもこの大きさ
                      "mesh": 2048 * 2048 * 4 / 2 ** 20}
# なめらか (三角形) の書き出し方 (image_mode/rig_mesh.py の WRITERS)
MESH_WRITERS = ("plates", "polymesh")
KIND_KEYS = (("figure", "kind.show_figure"), ("rendered", "kind.show_video"), ("block", "kind.show_block"))


def default_settings() -> dict:
    """新しく追加するときの選択 (水槽の人物だけ・高精細・表情あり・物理は標準。動画に描くなら 720p の 15 秒)。"""
    return {"pmx": "", "motion": "", "face_motions": [], "camera_motion": None, "audio": None, "case_image": None,
            "case": True, "figure": True, "rendered": False, "block": False,
            "render_preset": DEFAULT_RENDER, "clip_start": 0.0, "clip_seconds": DEFAULT_CLIP_SECONDS,
            "edges": True, "shadows": True, "background": DEFAULT_BACKGROUND,
            "detail": DEFAULT_DETAIL, "mesh_writer": "plates", "expressions": True, "physics": DEFAULT_PHYSICS,
            "gpu_fast": False}


def validate(settings: dict, song_seconds: float | None = None) -> str | None:
    """足りない・おかしい所の翻訳キー。無ければ None。song_seconds (曲の長さ) があれば、始まりがそれを超えないか見る。"""
    if not settings.get("pmx") or Path(settings["pmx"]).suffix.lower() != ".pmx":
        return "mmd.need_model"
    if not settings.get("motion") or Path(settings["motion"]).suffix.lower() not in DANCE_SUFFIXES:
        return "mmd.need_dance"
    if not any(settings.get(key) for key, _ in KIND_KEYS):
        return "mmd.need_show"
    if settings.get("rendered"):
        start, length = float(settings.get("clip_start", 0)), float(settings.get("clip_seconds", 0))
        if not (math.isfinite(start) and math.isfinite(length)) or start < 0 or length <= 0:
            return "mmd.bad_clip"
        if song_seconds is not None and start >= song_seconds:
            return "mmd.bad_clip"
    return None


def normalize_show(glass: dict | None) -> dict:
    """行の設定の見せ方をそろえる。見せ方を持たない古い設定 (v6.42.0 まで) は、水槽あり・動画なし・ブロックは前の値
    (無ければあり。前の _kind_label と同じ読み方)。"""
    glass = dict(glass or {})
    glass.setdefault("figure", True)
    glass.setdefault("rendered", False)
    glass.setdefault("block", True)
    return glass


def kind_key(glass: dict | None) -> tuple:
    """動画リストの「種類」に並べる、選んだ見せ方の翻訳キー。"""
    show = normalize_show(glass)
    return tuple(key for name, key in KIND_KEYS if show.get(name))


def clip_estimate(clip_seconds: float, preset: str, tier: int, priority: str, figure_detail: str | None) -> dict:
    """見せ場の動画が、画像モードの予算 (Tier) にどう入るかの見込み。水槽の人物も同じアドオンに入れるなら
    (figure_detail が細かさ)、その分を目安 (FIGURE_TEXTURE_MIB) で先に引く。fits_as_rendered は描いた大きさ・fps・長さの
    まま入るか。人物の分は目安なので approximate はいつも真。"""
    from image_mode import budget
    from mvcodec.mmd_video import RENDER_PRESETS

    width, height, fps = RENDER_PRESETS[preset]
    reserved = int(FIGURE_TEXTURE_MIB[figure_detail] * 1024 * 1024) if figure_detail else 0
    plan = budget.plan([float(clip_seconds)], width, height, fps, priority, tier, reserved_bytes=reserved)
    return {"width": plan["width"], "height": plan["height"], "fps": plan["fps"], "seconds": plan["seconds"][0],
            "fits_as_rendered": not plan["changed"] and bool(plan.get("fits", True)), "approximate": True}


def glass_settings(settings: dict) -> dict:
    """動画リストの行に持たせる、画像モードの人物の設定 (_build_image_pack の figure に渡す形)。"""
    return {"audio": settings.get("audio") or None, "case_image": settings.get("case_image") or None,
            "case": bool(settings.get("case", True)),
            "face_motions": list(settings.get("face_motions") or []), "physics": settings.get("physics", DEFAULT_PHYSICS),
            "camera_motion": settings.get("camera_motion") or None,
            "expressions": bool(settings.get("expressions", True)), "detail": settings.get("detail", DEFAULT_DETAIL),
            "mesh_writer": settings.get("mesh_writer") if settings.get("mesh_writer") in MESH_WRITERS else "plates",
            "block": bool(settings.get("block", False)), "figure": bool(settings.get("figure", True)),
            "rendered": bool(settings.get("rendered", False)),
            "render_preset": settings.get("render_preset", DEFAULT_RENDER),
            "clip_start": float(settings.get("clip_start", 0.0)),
            "clip_seconds": float(settings.get("clip_seconds", DEFAULT_CLIP_SECONDS)),
            "edges": bool(settings.get("edges", True)), "shadows": bool(settings.get("shadows", True)),
            "background": settings.get("background") or DEFAULT_BACKGROUND,
            "gpu_fast": bool(settings.get("gpu_fast", False))}


class MmdDialog(tk.Toplevel):
    """「MMD のダンスを追加」の画面。閉じた後の result が選んだ設定 (やめたら None)。"""

    def __init__(self, parent, tr, initial: dict | None = None, tier: int = 2, priority: str = "smooth",
                 ffmpeg: str | None = None):
        super().__init__(parent)
        self.tr = tr
        self.result = None
        # 見込みに使う、親の画面の Tier と優先 (MMD の画面には別の Tier を置かない)
        self.tier, self.priority = int(tier), priority
        self.ffmpeg = ffmpeg  # 曲の長さを読む (始まりが曲を超えていないか)
        settings = {**default_settings(), **(initial or {})}
        self.title(tr("mmd.title"))
        self.transient(parent)
        self.resizable(True, False)
        self.columnconfigure(1, weight=1)
        self.pmx = tk.StringVar(value=settings["pmx"])
        self.motion = tk.StringVar(value=settings["motion"])
        self.audio = tk.StringVar(value=settings["audio"] or "")
        self.camera = tk.StringVar(value=settings["camera_motion"] or "")
        self.case_image = tk.StringVar(value=settings["case_image"] or "")
        self.case = tk.BooleanVar(value=bool(settings.get("case", True)))
        self.file_widgets = {}
        self.face_motions = list(settings["face_motions"])
        self.figure = tk.BooleanVar(value=settings["figure"])
        self.rendered = tk.BooleanVar(value=settings["rendered"])
        self.block = tk.BooleanVar(value=settings["block"])
        self.render_labels = [tr(f"mmd.render.{key}") for key in RENDER_CHOICES]
        preset = settings["render_preset"] if settings["render_preset"] in RENDER_CHOICES else DEFAULT_RENDER
        self.render_size = tk.StringVar(value=self.render_labels[RENDER_CHOICES.index(preset)])
        self.clip_start = tk.StringVar(value=f"{float(settings['clip_start']):g}")
        self.clip_seconds = tk.StringVar(value=f"{float(settings['clip_seconds']):g}")
        self.edges = tk.BooleanVar(value=settings["edges"])
        self.shadows = tk.BooleanVar(value=settings["shadows"])
        self.background = settings["background"] or DEFAULT_BACKGROUND
        self.estimate_text = tk.StringVar(value="")
        self.expressions = tk.BooleanVar(value=settings["expressions"])
        self.gpu_fast = tk.BooleanVar(value=bool(settings.get("gpu_fast", False)))
        self.detail_labels = [tr(f"mmd.detail.{key}") for key in DETAILS]
        self.physics_labels = [tr(f"mmd.physics.{key}") for key in PHYSICS]
        self.detail = tk.StringVar(value=self.detail_labels[DETAILS.index(settings["detail"])])
        self.physics = tk.StringVar(value=self.physics_labels[PHYSICS.index(settings["physics"])])
        self.polymesh = tk.BooleanVar(value=settings.get("mesh_writer") == "polymesh")

        row = 0
        files = [
            ("mmd.model", self.pmx, [(tr("dialog.mmd_files"), "*.pmx")]),
            ("mmd.dance", self.motion, [(tr("dialog.dance_files"), "*.vmd *.bvh")]),
            ("mmd.camera", self.camera, [("VMD", "*.vmd")]),
            ("mmd.song", self.audio, [(tr("dialog.audio_files"), "*.wav *.mp3 *.ogg *.m4a *.flac")]),
            ("mmd.case_image", self.case_image, [(tr("dialog.image_files"), "*.png *.jpg *.jpeg *.webp *.bmp")]),
        ]
        for key, variable, types in files[:2]:
            row = self._file_row(row, key, variable, types)
        # 表情・口は複数選べる
        ttk.Label(self, text=tr("mmd.face")).grid(row=row, column=0, sticky="w", padx=8, pady=3)
        self.face_label = ttk.Label(self, text="", width=48)
        self.face_label.grid(row=row, column=1, sticky="ew", padx=4)
        face_buttons = ttk.Frame(self)
        face_buttons.grid(row=row, column=2, sticky="e", padx=8)
        ttk.Button(face_buttons, text=tr("mmd.choose"), command=self._add_faces).pack(side="left")
        ttk.Button(face_buttons, text=tr("mmd.clear"), command=self._clear_faces).pack(side="left", padx=(4, 0))
        self._show_faces()
        row += 1
        for key, variable, types in files[2:]:
            row = self._file_row(row, key, variable, types, clearable=True)
        # ケース (床と壁) を置くか。外すと奥の壁の絵は使えない
        self.case_image_widgets = self.file_widgets["mmd.case_image"]
        ttk.Checkbutton(self, text=tr("mmd.case"), variable=self.case).grid(row=row, column=1, sticky="w", padx=4)
        row += 1
        self.case_image_notice = ttk.Label(self, text=tr("mmd.case_image_needs_case"), foreground="#555")
        self.case_image_notice_row = row
        row += 1
        self.case.trace_add("write", lambda *_: self._case_changed())

        show = ttk.LabelFrame(self, text=tr("mmd.show"))
        show.grid(row=row, column=0, columnspan=3, sticky="ew", padx=8, pady=(8, 4))
        show.columnconfigure(1, weight=1)
        ttk.Checkbutton(show, text=tr("mmd.show_figure"), variable=self.figure).grid(row=0, column=0, columnspan=4, sticky="w", padx=6, pady=2)
        ttk.Checkbutton(show, text=tr("mmd.show_video"), variable=self.rendered).grid(row=1, column=0, columnspan=4, sticky="w", padx=6, pady=2)
        # 「動画に描く」の設定 (選んだときだけ使える)
        video = ttk.Frame(show)
        video.grid(row=2, column=0, columnspan=4, sticky="ew", padx=(28, 6), pady=(0, 4))
        size_box = ttk.Combobox(video, textvariable=self.render_size, values=self.render_labels, state="readonly",
                                width=18)
        start_entry = ttk.Entry(video, textvariable=self.clip_start, width=7)
        length_entry = ttk.Entry(video, textvariable=self.clip_seconds, width=7)
        fit_button = ttk.Button(video, text=tr("mmd.clip_fit"), command=self.fit_clip)
        edges_check = ttk.Checkbutton(video, text=tr("mmd.edges"), variable=self.edges)
        shadows_check = ttk.Checkbutton(video, text=tr("mmd.shadows"), variable=self.shadows)
        background_button = ttk.Button(video, text=tr("mmd.background"), command=self._choose_background)
        ttk.Label(video, text=tr("mmd.render_size")).grid(row=0, column=0, sticky="w")
        size_box.grid(row=0, column=1, sticky="w", padx=4)
        ttk.Label(video, text=tr("mmd.clip_start")).grid(row=1, column=0, sticky="w", pady=(4, 0))
        start_entry.grid(row=1, column=1, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(video, text=tr("mmd.clip_seconds")).grid(row=1, column=2, sticky="w", pady=(4, 0))
        length_entry.grid(row=1, column=3, sticky="w", padx=4, pady=(4, 0))
        fit_button.grid(row=1, column=4, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(video, textvariable=self.estimate_text, wraplength=480, foreground="#555").grid(
            row=2, column=0, columnspan=5, sticky="w", pady=(4, 0))
        edges_check.grid(row=3, column=0, sticky="w", pady=(4, 0))
        shadows_check.grid(row=3, column=1, sticky="w", pady=(4, 0))
        background_button.grid(row=3, column=2, columnspan=2, sticky="w", pady=(4, 0))
        self.render_widgets = [size_box, start_entry, length_entry, fit_button, edges_check, shadows_check,
                               background_button]
        ttk.Checkbutton(show, text=tr("mmd.show_block"), variable=self.block).grid(
            row=3, column=0, columnspan=4, sticky="w", padx=6, pady=2)
        self.rendered.trace_add("write", lambda *_: self._show_changed())
        self.figure.trace_add("write", lambda *_: self.refresh_estimate())
        for variable in (self.render_size, self.clip_seconds):
            variable.trace_add("write", lambda *_: self.refresh_estimate())
        row += 1
        options = ttk.Frame(self)
        options.grid(row=row, column=0, columnspan=3, sticky="ew", padx=8, pady=4)
        ttk.Label(options, text=tr("mmd.detail")).grid(row=0, column=0, sticky="w")
        ttk.Combobox(options, textvariable=self.detail, values=self.detail_labels, state="readonly",
                     width=28).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(options, text=tr("mmd.physics")).grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Combobox(options, textvariable=self.physics, values=self.physics_labels, state="readonly",
                     width=28).grid(row=1, column=1, sticky="w", padx=6, pady=(4, 0))
        ttk.Checkbutton(options, text=tr("mmd.expressions"), variable=self.expressions).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        # GPU で速く作る: 動画に描く (GPU の描き手) と人物 (姿勢のまとめ計算) の両方に効く
        self.gpu_fast_check = ttk.Checkbutton(options, text=tr("mmd.gpu_fast"), variable=self.gpu_fast)
        self.gpu_fast_check.grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(options, text=tr("mmd.gpu_fast_note"), wraplength=480, foreground="#555").grid(
            row=6, column=0, columnspan=2, sticky="w", padx=(24, 0))
        # なめらか (三角形) を選んだときだけ出す: poly_mesh のチェックと注意
        self.polymesh_check = ttk.Checkbutton(options, text=tr("mmd.polymesh"), variable=self.polymesh)
        self.polymesh_notice = ttk.Label(options, text=tr("mmd.polymesh_notice"), wraplength=480, foreground="#555")
        self.detail.trace_add("write", lambda *_: self._detail_changed())
        row += 1
        ttk.Label(self, text=tr("mmd.notice"), wraplength=520, foreground="#555").grid(
            row=row, column=0, columnspan=3, sticky="w", padx=8, pady=(6, 2))
        row += 1
        buttons = ttk.Frame(self)
        buttons.grid(row=row, column=0, columnspan=3, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text=tr("mmd.add"), command=self._accept).pack(side="left", padx=4)
        ttk.Button(buttons, text=tr("mmd.cancel"), command=self.destroy).pack(side="left")
        self.bind("<Escape>", lambda _e: self.destroy())
        # 選択肢の文字が切れない幅に (以前は「1080p (scharf, schwer)」などが 6 言語で切れていた)
        fit_comboboxes(self)
        self._show_changed()
        self._detail_changed()
        self._case_changed()
        place_over(self, parent)
        self.grab_set()

    def _file_row(self, row, key, variable, types, clearable=False):
        ttk.Label(self, text=self.tr(key)).grid(row=row, column=0, sticky="w", padx=8, pady=3)
        entry = ttk.Entry(self, textvariable=variable, width=48)
        entry.grid(row=row, column=1, sticky="ew", padx=4)
        frame = ttk.Frame(self)
        frame.grid(row=row, column=2, sticky="e", padx=8)
        all_files = (self.tr("dialog.all_files"), "*.*")

        def choose():
            path = filedialog.askopenfilename(parent=self, title=self.tr(key), filetypes=[*types, all_files])
            if path:
                variable.set(path)
        widgets = [entry, ttk.Button(frame, text=self.tr("mmd.choose"), command=choose)]
        widgets[-1].pack(side="left")
        if clearable:
            widgets.append(ttk.Button(frame, text=self.tr("mmd.clear"), command=lambda: variable.set("")))
            widgets[-1].pack(side="left", padx=(4, 0))
        self.file_widgets[key] = widgets
        return row + 1

    def _add_faces(self):
        paths = filedialog.askopenfilenames(parent=self, title=self.tr("mmd.face"),
                                            filetypes=[("VMD", "*.vmd"), (self.tr("dialog.all_files"), "*.*")])
        for path in paths:
            if path not in self.face_motions:
                self.face_motions.append(path)
        self._show_faces()

    def _clear_faces(self):
        self.face_motions = []
        self._show_faces()

    def _show_faces(self):
        names = [Path(p).name for p in self.face_motions]
        self.face_label.configure(text=", ".join(names) if names else "—")

    def _show_changed(self):
        on = bool(self.rendered.get())
        for widget in self.render_widgets:
            if isinstance(widget, ttk.Combobox):
                widget.configure(state="readonly" if on else "disabled")
            else:
                widget.configure(state="normal" if on else "disabled")
        self.refresh_estimate()

    def _case_changed(self):
        """ケースを置かないときは、奥の壁の絵の欄とボタンを止め、そのわけを出す (選んだ絵は消さずに持っておく)。"""
        on = bool(self.case.get())
        for widget in self.case_image_widgets:
            widget.configure(state="normal" if on else "disabled")
        if on:
            self.case_image_notice.grid_remove()
        else:
            self.case_image_notice.grid(row=self.case_image_notice_row, column=1, columnspan=2, sticky="w", padx=4)

    def _choose_background(self):
        from tkinter import colorchooser
        _, colour = colorchooser.askcolor(color=self.background, parent=self, title=self.tr("mmd.background"))
        if colour:
            self.background = colour

    def _preset(self) -> str:
        return RENDER_CHOICES[self.render_labels.index(self.render_size.get())]

    def _detail_changed(self):
        if DETAILS[self.detail_labels.index(self.detail.get())] == "mesh":
            self.polymesh_check.grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
            self.polymesh_notice.grid(row=4, column=0, columnspan=2, sticky="w")
        else:
            self.polymesh_check.grid_remove()
            self.polymesh_notice.grid_remove()
        self.refresh_estimate()

    def _figure_detail(self) -> str | None:
        return DETAILS[self.detail_labels.index(self.detail.get())] if self.figure.get() else None

    @staticmethod
    def _number(variable, default: float) -> float:
        try:
            return float(variable.get())
        except (TypeError, ValueError):
            return default

    def refresh_estimate(self):
        """見込みの 1 行を書き直す (動画に描くときだけ)。"""
        seconds = self._number(self.clip_seconds, 0.0)
        if not self.rendered.get() or seconds <= 0:
            self.estimate_text.set("")
            return
        estimate = clip_estimate(seconds, self._preset(), self.tier, self.priority, self._figure_detail())
        key = "mmd.estimate_fits" if estimate["fits_as_rendered"] else "mmd.estimate_shrinks"
        self.estimate_text.set(self.tr(key, w=estimate["width"], h=estimate["height"], fps=f"{estimate['fps']:g}",
                                       seconds=f"{estimate['seconds']:.1f}"))

    def fit_clip(self):
        """長さを、描いた大きさ・fps のまま入る一番長い値にする (0.5 秒きざみで切り捨て)。"""
        preset, detail = self._preset(), self._figure_detail()
        best, step = 0.0, 0.5
        seconds = step
        while seconds <= 600 and clip_estimate(seconds, preset, self.tier, self.priority, detail)["fits_as_rendered"]:
            best = seconds
            seconds += step
        if best > 0:
            self.clip_seconds.set(f"{best:g}")

    def settings(self) -> dict:
        return {"pmx": self.pmx.get().strip(), "motion": self.motion.get().strip(),
                "face_motions": list(self.face_motions), "audio": self.audio.get().strip() or None,
                "camera_motion": self.camera.get().strip() or None,
                "case_image": (self.case_image.get().strip() or None) if self.case.get() else None,
                "case": bool(self.case.get()), "block": bool(self.block.get()),
                "figure": bool(self.figure.get()), "rendered": bool(self.rendered.get()),
                "render_preset": self._preset(), "clip_start": self._number(self.clip_start, -1.0),
                "clip_seconds": self._number(self.clip_seconds, 0.0), "edges": bool(self.edges.get()),
                "shadows": bool(self.shadows.get()), "background": self.background,
                "detail": DETAILS[self.detail_labels.index(self.detail.get())],
                "mesh_writer": "polymesh" if self.polymesh.get() else "plates",
                "expressions": bool(self.expressions.get()),
                "physics": PHYSICS[self.physics_labels.index(self.physics.get())],
                "gpu_fast": bool(self.gpu_fast.get())}

    def _accept(self):
        settings = self.settings()
        song_seconds = None
        if settings["rendered"] and settings["audio"] and self.ffmpeg:
            from image_mode import atlas
            song_seconds = atlas.probe_duration(settings["audio"], self.ffmpeg)
        problem = validate(settings, song_seconds)
        if problem:
            messagebox.showerror(self.tr("mmd.title"), self.tr(problem), parent=self)
            return
        self.result = settings
        self.destroy()
