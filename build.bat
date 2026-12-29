@echo off
setlocal
echo === Build Clipper Sederhana (Windows) ===

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python tidak ditemukan. Install Python 3.11+ dari python.org dan centang "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv" (
    echo Membuat virtual environment...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

echo Menjalankan PyInstaller...
pyinstaller --noconfirm --clean clipper.spec

if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" (
    echo Membuat installer .exe dengan Inno Setup...
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
    echo.
    echo [SELESAI] Installer tersedia di folder: installer_output\
) else (
    echo.
    echo [SELESAI] File aplikasi tersedia di folder: dist\ClipperSederhana\ClipperSederhana.exe
    echo Tips: Install Inno Setup 6 agar skrip ini otomatis membuat file installer Setup.exe.
)

pause
