@echo off
title Telegram Media Downloader Bot - Windows Setup
cd /d "C:\Downloader\bot"

echo ====================================================
echo    Telegram Media Downloader Bot - Setup Windows
echo ====================================================
echo.

:: Cek Python
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] Python tidak ditemukan di PATH Windows!
    echo Silakan install Python dari python.org atau Microsoft Store.
    pause
    exit /b 1
)

:: Buat virtual environment jika belum ada
if not exist "venv\Scripts\python.exe" (
    echo [*] Membuat virtual environment venv di Windows...
    python -m venv venv
    if %errorlevel% neq 0 (
        echo [!] Gagal membuat venv!
        pause
        exit /b 1
    )
)

echo [*] Mengupdate pip dan menginstall library requirements...
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

echo.
echo ====================================================
echo    Setup Selesai! Menjalankan Bot Telegram...
echo ====================================================
echo Bot aktif melayani download. Tekan Ctrl+C untuk berhenti.
echo.
python bot.py
pause
