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

## Deployment status

The dashboard currently calls the API in the local Python bot. Publishing only the Vite frontend does not move the downloader, history, media files, or laptop controls to cloud services. Cloud deployment requires a separate backend and online data/file storage.
