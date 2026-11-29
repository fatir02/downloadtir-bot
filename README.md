# DownloadTIR

Private source for the DownloadTIR Telegram bot and its Vite web dashboard.

## Project contents

- `bot.py` — Telegram bot, local dashboard API, media download jobs, and laptop device controls.
- `dashboard-ui/vite-version/` — responsive React/Vite dashboard.
- `run_silent.vbs` — starts the bot in the background on Windows.

## Run locally on Windows

1. Copy `.env.example` to `.env` and fill in `BOT_TOKEN`, `ADMIN_ID`, and `DASHBOARD_PASSWORD`.
2. Install Python dependencies with `python -m pip install -r requirements.txt`.
3. Install the media tools used by the bot (`ffmpeg`, `ffprobe`, `yt-dlp`, `spotdl`, and `parth-dl`) and make them available to the bot.
4. Start the bot with `run_bot.bat`.
5. In `dashboard-ui/vite-version`, run `npm install` and `npm run dev` to start the dashboard.

The `.env`, `stats.json`, `downloads/`, virtual environments, and local executables are intentionally excluded from Git. Do not add credentials or downloaded media to commits.

## Android app

The Vite UI is packaged with Capacitor, and the Android build includes an on-device yt-dlp/FFmpeg engine. Build the ARM64 installer from `dashboard-ui/vite-version` with `npm install` and `npm run android:apk` after installing Android Studio and its SDK. The APK is written to `android/app/build/outputs/apk/debug/app-debug.apk`; copy it to an ARM64 Android phone and install it as a debug APK.

Android downloads and their history are stored on that phone. Video and image files are added to Android media storage; audio is saved under Music. This data does not automatically sync to Google Drive or other phones. The Android downloader relies on yt-dlp extractors, so support can vary by site and may change when sites change. Spotify's desktop `spotdl` path is not bundled into the Android APK. The laptop-only Device page needs the laptop bot online and reachable over the same Wi-Fi; configure its local IP and bot admin password in app settings.

The Android downloader library is GPL-3.0 licensed. Review that license before redistributing the APK or a modified build.

## Deployment status

The dashboard currently calls the API in the local Python bot. Publishing only the Vite frontend does not move the downloader, history, media files, or laptop controls to cloud services. Cloud deployment requires a separate backend and online data/file storage.
