"""
Core video processing module for Clipper Sederhana.
Handles YouTube download (yt-dlp), FFmpeg discovery, clipping,
aspect-ratio conversion, and auto-subtitling (faster-whisper).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Optional

LogCallback = Callable[[str], None]
ProgressCallback = Callable[[float, str], None]

ASPECT_RATIOS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
}

WHISPER_MODELS = ["tiny", "base", "small"]

LANGUAGE_OPTIONS: dict[str, Optional[str]] = {
    "Otomatis": None,
    "Indonesia (id)": "id",
    "English (en)": "en",
}


def _subprocess_kwargs() -> dict:
    """Hide flashing console windows when running subprocesses on Windows."""
    kwargs: dict = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return kwargs


def get_ffmpeg_exe() -> str:
    """Locate ffmpeg executable from bundled app dir, imageio-ffmpeg, or PATH."""
    # 1. Next to executable (PyInstaller) or inside _MEIPASS
    candidates = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "ffmpeg.exe")
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "ffmpeg.exe")

    for c in candidates:
        if c.is_file():
            return str(c)

    # 2. Bundled via imageio-ffmpeg
    try:
        import imageio_ffmpeg

        ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()
        if ffmpeg_path and Path(ffmpeg_path).is_file():
            return ffmpeg_path
    except Exception:
        pass

    # 3. System PATH
    found = shutil.which("ffmpeg")
    if found:
        return found

    raise RuntimeError(
        "FFmpeg tidak ditemukan. Pastikan imageio-ffmpeg terpasang atau install FFmpeg di Windows."
    )


def parse_timestamp(value: str) -> Optional[float]:
    """Parse SS, MM:SS, or HH:MM:SS (with optional .ms) into seconds."""
    text = value.strip()
    if not text:
        return None
    if not re.fullmatch(r"\d+(?::\d{1,2}){0,2}(?:\.\d+)?", text):
        raise ValueError(
            f"Format waktu tidak valid: '{text}'. Gunakan contoh 00:30 atau 01:15:00."
        )
    parts = [float(p) for p in text.split(":")]
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds as SRT timestamp HH:MM:SS,mmm."""
    seconds = max(0.0, seconds)
    total_ms = int(round(seconds * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def sanitize_filename(name: str) -> str:
    """Remove characters invalid in Windows filenames."""
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name).strip(" ._")
    return cleaned[:80] if cleaned else "clip_video"


def is_youtube_url(text: str) -> bool:
    """Basic check for YouTube URLs."""
    return bool(
        re.search(
            r"(?:https?://)?(?:www\.|m\.)?(?:youtube\.com|youtu\.be)/",
            text.strip(),
            re.IGNORECASE,
        )
    )


def download_youtube(
    url: str,
    dest_dir: str,
    ffmpeg_exe: str,
    log: LogCallback,
    progress: ProgressCallback,
) -> tuple[str, str]:
    """Download a YouTube video as MP4 into dest_dir. Returns (video_path, title)."""
    import yt_dlp

    log("Mengunduh video dari YouTube...")
    progress(0.05, "Mengunduh video YouTube...")

    def hook(d: dict) -> None:
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            if total > 0:
                ratio = downloaded / total
                progress(0.05 + 0.30 * ratio, f"Mengunduh YouTube... {int(ratio * 100)}%")
        elif status == "finished":
            progress(0.36, "Menggabungkan video & audio...")

    outtmpl = os.path.join(dest_dir, "yt_source.%(ext)s")
    ydl_opts = {
        "format": "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": outtmpl,
        "merge_output_format": "mp4",
        "ffmpeg_location": ffmpeg_exe,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [hook],
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        title = info.get("title") or "youtube_clip"

    # Find resulting video file
    mp4_path = os.path.join(dest_dir, "yt_source.mp4")
    if os.path.isfile(mp4_path):
        return mp4_path, sanitize_filename(title)

    for fname in os.listdir(dest_dir):
        if fname.startswith("yt_source."):
            return os.path.join(dest_dir, fname), sanitize_filename(title)

    raise RuntimeError("Gagal menemukan file video hasil unduhan YouTube.")


def _extract_audio_wav(
    input_path: str,
    wav_path: str,
    ffmpeg_exe: str,
    start_sec: Optional[float],
    end_sec: Optional[float],
) -> None:
    """Extract 16kHz mono WAV for fast Whisper transcription."""
    cmd = [ffmpeg_exe, "-y"]
    if start_sec is not None:
        cmd += ["-ss", f"{start_sec:.3f}"]
    cmd += ["-i", input_path]
    if end_sec is not None:
        duration = max(0.1, end_sec - (start_sec or 0.0))
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", "16000", "-f", "wav", wav_path]

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **_subprocess_kwargs(),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Gagal mengekstrak audio untuk subtitle:\n{proc.stderr[-600:]}")


def transcribe_to_srt(
    audio_wav: str,
    srt_path: str,
    model_size: str,
    language: Optional[str],
    log: LogCallback,
    progress: ProgressCallback,
) -> int:
    """Transcribe WAV audio with faster-whisper and write SRT file. Returns segment count."""
    from faster_whisper import WhisperModel

    log(f"Memuat model subtitle Whisper '{model_size}' (unduhan otomatis saat pertama kali)...")
    progress(0.45, f"Memuat model Whisper ({model_size})...")

    model = WhisperModel(model_size, device="cpu", compute_type="int8")

    log("Membuat transkrip & auto subtitle...")
    progress(0.55, "Membuat auto subtitle...")

    segments, info = model.transcribe(
        audio_wav,
        language=language,
        vad_filter=True,
        beam_size=3,
    )

    detected_lang = getattr(info, "language", None)
    if detected_lang:
        log(f"Bahasa terdeteksi: {detected_lang}")

    lines: list[str] = []
    count = 0
    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue
        count += 1
        start_ts = format_srt_timestamp(seg.start)
        end_ts = format_srt_timestamp(seg.end)
        lines.append(f"{count}\n{start_ts} --> {end_ts}\n{text}\n")

    Path(srt_path).write_text("\n".join(lines), encoding="utf-8")
    log(f"Subtitle selesai dibuat: {count} baris teks.")
    return count


def _build_subtitle_style(ratio_key: str) -> str:
    """Return clean ASS force_style string tuned per aspect ratio."""
    if ratio_key == "9:16":
        font_size, margin_v = 18, 45
    elif ratio_key == "4:5":
        font_size, margin_v = 18, 30
    elif ratio_key == "1:1":
        font_size, margin_v = 18, 28
    else:  # 16:9
        font_size, margin_v = 20, 24

    return (
        f"FontName=Arial,"
        f"FontSize={font_size},"
        f"PrimaryColour=&H00FFFFFF,"
        f"OutlineColour=&H00000000,"
        f"BorderStyle=1,"
        f"Outline=2,"
        f"Shadow=1,"
        f"Bold=1,"
        f"Alignment=2,"
        f"MarginV={margin_v}"
    )


def process_video(
    source_value: str,
    is_url: bool,
    output_dir: str,
    ratio_key: str,
    fit_mode: str,
    start_str: str,
    end_str: str,
    enable_subtitle: bool,
    whisper_model: str,
    language_label: str,
    log: LogCallback,
    progress: ProgressCallback,
) -> tuple[str, Optional[str]]:
    """
    Full pipeline:
    1. Download YouTube video (if URL) or use local file
    2. Parse start/end timestamps
    3. Generate SRT subtitle with faster-whisper (if enabled)
    4. Render clipped MP4 with selected aspect ratio and burned-in subtitles
    Returns (output_mp4_path, output_srt_path_or_None).
    """
    ffmpeg_exe = get_ffmpeg_exe()
    target_w, target_h = ASPECT_RATIOS[ratio_key]
    start_sec = parse_timestamp(start_str)
    end_sec = parse_timestamp(end_str)

    if start_sec is not None and end_sec is not None and end_sec <= start_sec:
        raise ValueError("Waktu selesai harus lebih besar dari waktu mulai.")

    os.makedirs(output_dir, exist_ok=True)
    language = LANGUAGE_OPTIONS.get(language_label)

    with tempfile.TemporaryDirectory(prefix="clipper_sederhana_") as tmpdir:
        if is_url:
            if not is_youtube_url(source_value):
                raise ValueError("Link yang dimasukkan bukan link YouTube yang valid.")
            input_path, base_name = download_youtube(
                source_value, tmpdir, ffmpeg_exe, log, progress
            )
        else:
            if not os.path.isfile(source_value):
                raise FileNotFoundError("File video lokal tidak ditemukan.")
            input_path = source_value
            base_name = sanitize_filename(Path(source_value).stem)
            progress(0.20, "Menyiapkan video lokal...")

        ratio_tag = ratio_key.replace(":", "x")
        out_mp4 = os.path.join(output_dir, f"{base_name}_{ratio_tag}.mp4")
        # Avoid overwriting existing file
        counter = 1
        while os.path.exists(out_mp4):
            out_mp4 = os.path.join(output_dir, f"{base_name}_{ratio_tag}_{counter}.mp4")
            counter += 1

        srt_filename = "subtitle.srt"
        tmp_srt_path = os.path.join(tmpdir, srt_filename)
        final_srt_path: Optional[str] = None
        has_subs = False

        if enable_subtitle:
            tmp_wav = os.path.join(tmpdir, "audio_16k.wav")
            log("Mengekstrak audio untuk transkripsi...")
            progress(0.40, "Mengekstrak audio...")
            _extract_audio_wav(input_path, tmp_wav, ffmpeg_exe, start_sec, end_sec)
            seg_count = transcribe_to_srt(
                tmp_wav, tmp_srt_path, whisper_model, language, log, progress
            )
            if seg_count > 0:
                has_subs = True
                final_srt_path = os.path.splitext(out_mp4)[0] + ".srt"
                shutil.copy2(tmp_srt_path, final_srt_path)
            else:
                log("Tidak ada ucapan terdeteksi; melanjutkan tanpa teks subtitle.")

        log(f"Merender video ke rasio {ratio_key} ({target_w}x{target_h})...")
        progress(0.80, f"Merender video {ratio_key}...")

        cmd = [ffmpeg_exe, "-y"]
        if start_sec is not None:
            cmd += ["-ss", f"{start_sec:.3f}"]
        cmd += ["-i", input_path]
        if end_sec is not None:
            duration = max(0.1, end_sec - (start_sec or 0.0))
            cmd += ["-t", f"{duration:.3f}"]

        style = _build_subtitle_style(ratio_key)
        sub_filter = f"subtitles={srt_filename}:charenc=UTF-8:force_style='{style}'"

        if fit_mode == "blur":
            # Blurred background fill + sharp centered foreground
            fg = f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease"
            bg = (
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                f"crop={target_w}:{target_h},boxblur=25:5"
            )
            if has_subs:
                filter_complex = (
                    f"[0:v]split=2[vbg][vfg];"
                    f"[vbg]{bg}[bg];"
                    f"[vfg]{fg}[fg];"
                    f"[bg][fg]overlay=(W-w)/2:(H-h)/2[comp];"
                    f"[comp]{sub_filter}[vout]"
                )
            else:
                filter_complex = (
                    f"[0:v]split=2[vbg][vfg];"
                    f"[vbg]{bg}[bg];"
                    f"[vfg]{fg}[fg];"
                    f"[bg][fg]overlay=(W-w)/2:(H-h)/2[vout]"
                )
            cmd += ["-filter_complex", filter_complex, "-map", "[vout]", "-map", "0:a?"]
        else:
            # Clean center crop to fill frame
            vf = (
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                f"crop={target_w}:{target_h}"
            )
            if has_subs:
                vf += f",{sub_filter}"
            cmd += ["-vf", vf]

        cmd += [
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
            out_mp4,
        ]

        # Run FFmpeg with cwd=tmpdir so relative `subtitle.srt` avoids Windows path-escaping bugs
        proc = subprocess.run(
            cmd,
            cwd=tmpdir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            **_subprocess_kwargs(),
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg gagal merender video:\n{proc.stderr[-800:]}")

    progress(1.0, "Selesai!")
    log(f"Berhasil disimpan: {out_mp4}")
    if final_srt_path:
        log(f"File SRT ikut disimpan: {final_srt_path}")
    return out_mp4, final_srt_path
