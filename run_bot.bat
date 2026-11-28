@echo off
cd /d "C:\Downloader\bot"

:: Jika venv belum ada, inisialisasi otomatis
if not exist "venv\Scripts\python.exe" (
    echo [*] Inisialisasi awal environment di Windows...
    python -m venv venv
    venv\Scripts\python.exe -m pip install --upgrade pip
    venv\Scripts\python.exe -m pip install -r requirements.txt
)

:: Jalankan bot
venv\Scripts\python.exe bot.py
