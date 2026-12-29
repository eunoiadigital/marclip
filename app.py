"""
Clipper Sederhana - Desktop GUI (Windows)
Simple video clipper with YouTube/local input, aspect ratio picker
(9:16, 16:9, 4:5, 1:1), and automatic local subtitles (faster-whisper).
"""

from __future__ import annotations

import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import (
    ASPECT_RATIOS,
    LANGUAGE_OPTIONS,
    WHISPER_MODELS,
    process_video,
)

APP_NAME = "Clipper Sederhana"
APP_VERSION = "1.0.0"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class ClipperApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry("760x760")
        self.minsize(680, 680)

        default_out = Path.home() / "Videos" / "ClipperSederhana"
        self.output_dir_var = tk.StringVar(value=str(default_out))
        self.source_mode_var = tk.StringVar(value="youtube")
        self.yt_url_var = tk.StringVar()
        self.local_file_var = tk.StringVar()
        self.start_var = tk.StringVar(value="00:00")
        self.end_var = tk.StringVar(value="")
        self.ratio_var = tk.StringVar(value="9:16")
        self.fit_mode_var = tk.StringVar(value="crop")
        self.subtitle_enabled_var = tk.BooleanVar(value=True)
        self.whisper_model_var = tk.StringVar(value="base")
        self.language_var = tk.StringVar(value="Otomatis")
        self.is_running = False

        self._build_ui()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)

        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=24, pady=(20, 8), sticky="ew")
        ctk.CTkLabel(
            header,
            text=APP_NAME,
            font=ctk.CTkFont(size=24, weight="bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="Potong video dari YouTube atau file lokal, pilih rasio, dan tambah auto subtitle.",
            font=ctk.CTkFont(size=13),
            text_color=("gray40", "gray70"),
        ).pack(anchor="w", pady=(2, 0))

        # 1. Source Input Card
        src_card = ctk.CTkFrame(self, corner_radius=12)
        src_card.grid(row=1, column=0, padx=24, pady=8, sticky="ew")
        src_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            src_card,
            text="1. Sumber Video",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=16, pady=(14, 8), sticky="w")

        mode_seg = ctk.CTkSegmentedButton(
            src_card,
            values=["Link YouTube", "File dari Perangkat"],
            command=self._on_source_mode_change,
        )
        mode_seg.set("Link YouTube")
        mode_seg.grid(row=1, column=0, padx=16, pady=(0, 10), sticky="ew")

        # YouTube frame
        self.yt_frame = ctk.CTkFrame(src_card, fg_color="transparent")
        self.yt_frame.grid(row=2, column=0, padx=16, pady=(0, 14), sticky="ew")
        self.yt_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkEntry(
            self.yt_frame,
            textvariable=self.yt_url_var,
            placeholder_text="Tempel link YouTube di sini (contoh: https://www.youtube.com/watch?v=...)",
            height=38,
        ).grid(row=0, column=0, sticky="ew")

        # Local file frame
        self.local_frame = ctk.CTkFrame(src_card, fg_color="transparent")
        self.local_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkEntry(
            self.local_frame,
            textvariable=self.local_file_var,
            placeholder_text="Pilih file video (.mp4, .mov, .mkv, .avi, .webm)...",
            height=38,
        ).grid(row=0, column=0, padx=(0, 8), sticky="ew")
        ctk.CTkButton(
            self.local_frame,
            text="Pilih File",
            width=110,
            height=38,
            command=self._browse_video,
        ).grid(row=0, column=1)

        # 2. Trim & Aspect Ratio Card
        cfg_card = ctk.CTkFrame(self, corner_radius=12)
        cfg_card.grid(row=2, column=0, padx=24, pady=8, sticky="ew")
        cfg_card.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            cfg_card,
            text="2. Potong Durasi & Rasio Video",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, columnspan=2, padx=16, pady=(14, 10), sticky="w")

        # Start / End
        time_frame = ctk.CTkFrame(cfg_card, fg_color="transparent")
        time_frame.grid(row=1, column=0, columnspan=2, padx=16, pady=(0, 12), sticky="ew")
        time_frame.grid_columnconfigure((1, 3), weight=1)

        ctk.CTkLabel(time_frame, text="Mulai:").grid(row=0, column=0, padx=(0, 6))
        ctk.CTkEntry(
            time_frame,
            textvariable=self.start_var,
            placeholder_text="00:00",
            height=34,
        ).grid(row=0, column=1, padx=(0, 18), sticky="ew")

        ctk.CTkLabel(time_frame, text="Selesai (kosong = akhir):").grid(row=0, column=2, padx=(0, 6))
        ctk.CTkEntry(
            time_frame,
            textvariable=self.end_var,
            placeholder_text="01:00",
            height=34,
        ).grid(row=0, column=3, sticky="ew")

        # Aspect ratio
        ratio_frame = ctk.CTkFrame(cfg_card, fg_color="transparent")
        ratio_frame.grid(row=2, column=0, columnspan=2, padx=16, pady=(0, 14), sticky="ew")
        ratio_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(ratio_frame, text="Rasio:").grid(row=0, column=0, padx=(0, 10))
        ratio_seg = ctk.CTkSegmentedButton(
            ratio_frame,
            values=list(ASPECT_RATIOS.keys()),
            variable=self.ratio_var,
        )
        ratio_seg.grid(row=0, column=1, padx=(0, 16), sticky="ew")

        fit_menu = ctk.CTkOptionMenu(
            ratio_frame,
            values=["Crop Penuh", "Fit + Blur"],
            command=self._on_fit_mode_change,
            width=130,
        )
        fit_menu.set("Crop Penuh")
        fit_menu.grid(row=0, column=2)

        # 3. Auto Subtitle Card
        sub_card = ctk.CTkFrame(self, corner_radius=12)
        sub_card.grid(row=3, column=0, padx=24, pady=8, sticky="ew")
        sub_card.grid_columnconfigure((1, 3), weight=1)

        ctk.CTkLabel(
            sub_card,
            text="3. Auto Subtitle (Offline / Gratis)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, columnspan=4, padx=16, pady=(14, 8), sticky="w")

        ctk.CTkSwitch(
            sub_card,
            text="Aktifkan Auto Subtitle (langsung tertanam di video + simpan file .srt)",
            variable=self.subtitle_enabled_var,
        ).grid(row=1, column=0, columnspan=4, padx=16, pady=(0, 10), sticky="w")

        ctk.CTkLabel(sub_card, text="Bahasa:").grid(row=2, column=0, padx=(16, 6), pady=(0, 14), sticky="w")
        ctk.CTkOptionMenu(
            sub_card,
            values=list(LANGUAGE_OPTIONS.keys()),
            variable=self.language_var,
        ).grid(row=2, column=1, padx=(0, 16), pady=(0, 14), sticky="ew")

        ctk.CTkLabel(sub_card, text="Akurasi Model:").grid(row=2, column=2, padx=(0, 6), pady=(0, 14), sticky="w")
        ctk.CTkOptionMenu(
            sub_card,
            values=WHISPER_MODELS,
            variable=self.whisper_model_var,
        ).grid(row=2, column=3, padx=(0, 16), pady=(0, 14), sticky="ew")

        # 4. Output Directory Card
        out_card = ctk.CTkFrame(self, corner_radius=12)
        out_card.grid(row=4, column=0, padx=24, pady=8, sticky="ew")
        out_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            out_card,
            text="4. Folder Hasil",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, columnspan=2, padx=16, pady=(12, 6), sticky="w")

        ctk.CTkEntry(out_card, textvariable=self.output_dir_var, height=34).grid(
            row=1, column=0, padx=(16, 8), pady=(0, 14), sticky="ew"
        )
        ctk.CTkButton(
            out_card,
            text="Ubah Folder",
            width=110,
            height=34,
            command=self._browse_output_dir,
        ).grid(row=1, column=1, padx=(0, 16), pady=(0, 14))

        # Action Button & Progress
        action_frame = ctk.CTkFrame(self, fg_color="transparent")
        action_frame.grid(row=5, column=0, padx=24, pady=(8, 4), sticky="ew")
        action_frame.grid_columnconfigure(0, weight=1)

        self.run_btn = ctk.CTkButton(
            action_frame,
            text="Proses & Ekspor Video (.mp4)",
            height=44,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self._start_processing,
        )
        self.run_btn.grid(row=0, column=0, sticky="ew")

        self.progress_bar = ctk.CTkProgressBar(action_frame, height=10)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, pady=(10, 4), sticky="ew")

        self.status_label = ctk.CTkLabel(
            action_frame,
            text="Siap memproses video.",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray75"),
        )
        self.status_label.grid(row=2, column=0, sticky="w")

        # Log Box
        self.log_box = ctk.CTkTextbox(self, height=110, font=ctk.CTkFont(size=12))
        self.log_box.grid(row=6, column=0, padx=24, pady=(6, 18), sticky="nsew")
        self.grid_rowconfigure(6, weight=1)
        self.log_box.configure(state="disabled")

    def _on_source_mode_change(self, label: str) -> None:
        if label == "Link YouTube":
            self.source_mode_var.set("youtube")
            self.local_frame.grid_forget()
            self.yt_frame.grid(row=2, column=0, padx=16, pady=(0, 14), sticky="ew")
        else:
            self.source_mode_var.set("local")
            self.yt_frame.grid_forget()
            self.local_frame.grid(row=2, column=0, padx=16, pady=(0, 14), sticky="ew")

    def _on_fit_mode_change(self, label: str) -> None:
        self.fit_mode_var.set("blur" if "Blur" in label else "crop")

    def _browse_video(self) -> None:
        path = filedialog.askopenfilename(
            title="Pilih Video",
            filetypes=[
                ("Video Files", "*.mp4 *.mov *.mkv *.avi *.webm *.m4v"),
                ("All Files", "*.*"),
            ],
        )
        if path:
            self.local_file_var.set(path)

    def _browse_output_dir(self) -> None:
        folder = filedialog.askdirectory(title="Pilih Folder Penyimpanan")
        if folder:
            self.output_dir_var.set(folder)

    def _append_log(self, message: str) -> None:
        def _update() -> None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", message + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.after(0, _update)

    def _set_progress(self, value: float, text: str) -> None:
        def _update() -> None:
            self.progress_bar.set(max(0.0, min(1.0, value)))
            self.status_label.configure(text=text)

        self.after(0, _update)

    def _start_processing(self) -> None:
        if self.is_running:
            return

        is_url = self.source_mode_var.get() == "youtube"
        source = (self.yt_url_var.get() if is_url else self.local_file_var.get()).strip()
        if not source:
            messagebox.showwarning(
                "Input Kosong",
                "Masukkan link YouTube atau pilih file video terlebih dahulu.",
            )
            return

        self.is_running = True
        self.run_btn.configure(state="disabled", text="Sedang memproses...")
        self.progress_bar.set(0)
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

        args = {
            "source_value": source,
            "is_url": is_url,
            "output_dir": self.output_dir_var.get().strip(),
            "ratio_key": self.ratio_var.get(),
            "fit_mode": self.fit_mode_var.get(),
            "start_str": self.start_var.get(),
            "end_str": self.end_var.get(),
            "enable_subtitle": self.subtitle_enabled_var.get(),
            "whisper_model": self.whisper_model_var.get(),
            "language_label": self.language_var.get(),
        }

        thread = threading.Thread(target=self._worker, kwargs=args, daemon=True)
        thread.start()

    def _worker(self, **kwargs) -> None:
        try:
            out_mp4, out_srt = process_video(
                log=self._append_log,
                progress=self._set_progress,
                **kwargs,
            )
            self.after(0, lambda: self._on_success(out_mp4, out_srt))
        except Exception as exc:
            err_msg = str(exc)
            self._append_log(f"[ERROR] {err_msg}")
            self._set_progress(0.0, "Gagal memproses video.")
            self.after(0, lambda: messagebox.showerror("Terjadi Kesalahan", err_msg))
        finally:
            self.after(0, self._reset_button)

    def _reset_button(self) -> None:
        self.is_running = False
        self.run_btn.configure(state="normal", text="Proses & Ekspor Video (.mp4)")

    def _on_success(self, out_mp4: str, out_srt: str | None) -> None:
        info = f"Video berhasil disimpan:\n{out_mp4}"
        if out_srt:
            info += f"\n\nSubtitle SRT:\n{out_srt}"
        if messagebox.askyesno("Selesai!", info + "\n\nBuka folder hasil sekarang?"):
            folder = os.path.dirname(out_mp4)
            if os.name == "nt":
                os.startfile(folder)  # type: ignore[attr-defined]


if __name__ == "__main__":
    app = ClipperApp()
    app.mainloop()
