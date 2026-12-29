# Clipper Sederhana (Windows)

Aplikasi desktop sederhana untuk memotong video dari **link YouTube** atau **file perangkat lokal**, mengubah rasio ke **9:16, 16:9, 4:5, atau 1:1**, serta membuat **auto subtitle** lokal (tanpa biaya API) yang langsung tertanam di video `.mp4` (plus file `.srt` terpisah).

---

## Cara 1: Build Otomatis lewat GitHub (Paling Mudah — Tanpa Install Python)

1. Buat repository baru di GitHub.
2. Ekstrak file ZIP ini, lalu upload semua isinya (termasuk folder `.github/workflows/build-windows.yml`) ke repository tersebut.
3. Buka tab **Actions** di repository GitHub Anda → tunggu workflow **Build Windows Installer** selesai (sekitar 3–5 menit).
4. Unduh artifact **ClipperSederhana-Windows-Installer** → di dalamnya langsung tersedia file `ClipperSederhana_Setup_1.0.0.exe`.

---

## Cara 2: Build Langsung di Komputer Windows

1. Install **Python 3.11+** (centang **Add Python to PATH**).
2. *(Opsional)* Install **Inno Setup 6** jika ingin file installer `Setup.exe`.
3. Ekstrak folder ini, lalu klik dua kali **`build.bat`**.
4. Hasilnya:
   - Installer: `installer_output\ClipperSederhana_Setup_1.0.0.exe` (jika Inno Setup terpasang)
   - Versi portabel: `dist\ClipperSederhana\ClipperSederhana.exe`

---

## Catatan Penggunaan
- **Model Subtitle (`tiny`, `base`, `small`)**: Saat pertama kali dipakai, aplikasi akan mengunduh model Whisper otomatis (berjalan offline setelahnya).
  - `tiny`: paling cepat (~75 MB)
  - `base`: seimbang untuk Bahasa Indonesia/Inggris (~145 MB) — *disarankan*
  - `small`: lebih akurat (~465 MB)
- **Mode Rasio**:
  - `Crop Penuh`: memotong tengah agar memenuhi layar.
  - `Fit + Blur`: menjaga seluruh gambar asli dengan latar belakang blur.
- **Output**: File `.mp4` (dan `.srt` jika auto subtitle aktif) disimpan di folder `Videos\ClipperSederhana`, siap dipindahkan ke aplikasi editing lain untuk tambah audio/finishing.
