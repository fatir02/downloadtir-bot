import os
import re
import shutil
import subprocess
import time
import datetime
import threading
import requests
import html
import json
import hashlib
import hmac
import glob
import socket
import sys
import secrets
import ctypes
import mimetypes
import http.cookies
from contextlib import ExitStack
import http.server
import urllib.parse
import PIL.ImageGrab
import telebot
from telebot import apihelper, types

# Setup timeout panjang agar tidak terjadi Read timed out pada upload file besar
apihelper.READ_TIMEOUT = 300
apihelper.CONNECT_TIMEOUT = 60
apihelper.RETRY_ON_ERROR = True

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOADS_DIR = os.path.join(BASE_DIR, "downloads")
os.makedirs(DOWNLOADS_DIR, exist_ok=True)

IS_WINDOWS = (os.name == 'nt')

# Folder penyimpanan permanen di Drive Windows C:
if IS_WINDOWS:
    WINDOWS_BASE = r"C:\Downloader"
else:
    WINDOWS_BASE = "/run/media/alfattir/Windows/Downloader"
FALLBACK_BASE = os.path.expanduser("~/Downloads/Downloader")

def get_save_dir(category):
    if IS_WINDOWS:
        target = os.path.join(WINDOWS_BASE, category)
    elif os.path.exists("/run/media/alfattir/Windows") and os.access("/run/media/alfattir/Windows", os.W_OK):
        target = os.path.join(WINDOWS_BASE, category)
    else:
        target = os.path.join(FALLBACK_BASE, category)
    os.makedirs(target, exist_ok=True)
    return target

def get_media_dir(media_type, platform):
    """Return an organized local or Google Drive for desktop sync folder."""
    if media_type not in ("Audio", "Video", "Pictures"):
        raise ValueError("Jenis media tidak valid.")
    if platform not in ("Spotify", "YouTube", "TikTok", "Instagram", "WhatsApp", "Threads", "X"):
        raise ValueError("Platform tidak valid.")
    configured_drive = os.environ.get("GOOGLE_DRIVE_ROOT", "").strip().strip('"')
    if configured_drive and os.path.isdir(configured_drive) and os.access(configured_drive, os.W_OK):
        root = os.path.join(configured_drive, "DownloadTIR")
    else:
        root = WINDOWS_BASE if IS_WINDOWS else FALLBACK_BASE
    target = os.path.join(root, media_type, platform)
    os.makedirs(target, exist_ok=True)
    return target

def _drive_sync_available():
    configured_drive = os.environ.get("GOOGLE_DRIVE_ROOT", "").strip().strip('"')
    return bool(configured_drive and os.path.isdir(configured_drive) and os.access(configured_drive, os.W_OK))

# Load environment variable dari .env jika tersedia
env_file = os.path.join(BASE_DIR, ".env")
if os.path.exists(env_file):
    try:
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, val = line.split("=", 1)
                    os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))
    except Exception as e:
        print(f"[!] Gagal membaca .env: {e}")

# Konfigurasi Token Bot & ID Admin
TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = os.environ.get("ADMIN_ID", "6900598972")
DASHBOARD_PASSWORD = os.environ.get("DASHBOARD_PASSWORD", "")
START_TIME = time.time()

if not TOKEN or ":" not in TOKEN:
    print("\n[!] Token Bot Telegram belum diatur. Silakan isi BOT_TOKEN di file .env\n", flush=True)
    exit(1)

# Inisialisasi bot dengan 15 worker thread
bot = telebot.TeleBot(TOKEN, threaded=True, num_threads=24)

# Path binaries di venv dan sistem
if IS_WINDOWS:
    VENV_BIN = os.path.join(BASE_DIR, "venv", "Scripts")
    SPOTDL_BIN = os.path.join(VENV_BIN, "spotdl.exe") if os.path.exists(os.path.join(VENV_BIN, "spotdl.exe")) else "spotdl"
    YTDLP_BIN = os.path.join(VENV_BIN, "yt-dlp.exe") if os.path.exists(os.path.join(VENV_BIN, "yt-dlp.exe")) else "yt-dlp"
    PARTH_BIN = os.path.join(VENV_BIN, "parth-dl.exe") if os.path.exists(os.path.join(VENV_BIN, "parth-dl.exe")) else "parth-dl"
else:
    VENV_BIN = os.path.join(BASE_DIR, "venv", "bin")
    SPOTDL_BIN = os.path.join(VENV_BIN, "spotdl")
    YTDLP_BIN = os.path.join(VENV_BIN, "yt-dlp")
    PARTH_BIN = os.path.join(VENV_BIN, "parth-dl")

# Registries in-memory untuk callback
LYRICS_REGISTRY = {}
RESEND_REGISTRY = {}
YT_REGISTRY = {}
AUDIO_FILE_REGISTRY = {}
_DASHBOARD_SESSIONS = {}
_DASHBOARD_LOGIN_ATTEMPTS = {}
_DASHBOARD_PREVIEWS = {}
_DASHBOARD_PREVIEW_LOCK = threading.RLock()
_DASHBOARD_PREVIEW_DIR = os.path.join(DOWNLOADS_DIR, "panel_previews")
_PUBLIC_PREVIEW_REQUESTS = {}
_PUBLIC_PREVIEW_RATE_LOCK = threading.Lock()
_DRIVE_MIGRATION_LOCK = threading.Lock()
_DRIVE_MIGRATION_STARTED = False

def _start_legacy_drive_migration():
    """Copy old flat-folder downloads into Drive once, keeping local originals."""
    global _DRIVE_MIGRATION_STARTED
    if not _drive_sync_available():
        return
    with _DRIVE_MIGRATION_LOCK:
        if _DRIVE_MIGRATION_STARTED:
            return
        _DRIVE_MIGRATION_STARTED = True

    def copy_legacy_files():
        media_ext = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".mp4", ".mkv", ".webm", ".mov", ".avi", ".jpg", ".jpeg", ".png", ".webp"}
        for platform in ("Spotify", "YouTube", "TikTok", "Instagram", "WhatsApp"):
            old_folder = get_save_dir(platform)
            for root, dirs, files in os.walk(old_folder):
                dirs[:] = [name for name in dirs if not name.startswith(".")]
                for filename in files:
                    extension = os.path.splitext(filename)[1].lower()
                    if extension not in media_ext:
                        continue
                    source = os.path.join(root, filename)
                    media_type = "Audio" if extension in {".mp3", ".m4a", ".aac", ".wav", ".ogg"} else "Pictures" if extension in {".jpg", ".jpeg", ".png", ".webp"} and platform == "Instagram" else "Video"
                    try:
                        relative = os.path.relpath(source, old_folder)
                        destination = os.path.join(get_media_dir(media_type, platform), relative)
                        os.makedirs(os.path.dirname(destination), exist_ok=True)
                        if not os.path.exists(destination):
                            shutil.copy2(source, destination)
                    except OSError as error:
                        log(f"Sinkronisasi Drive gagal untuk {platform}/{filename}: {error}")

    threading.Thread(target=copy_legacy_files, name="drive-media-migration", daemon=True).start()

# Sesi streaming live CCTV (MJPEG lewat browser)
STREAM_PORT = 8090
STREAM_SERVER = None
STREAM_HUBS = {}
STREAM_TUNNEL_PROC = None
STREAM_PUBLIC_URL = None
CCTV_RETENTION_DAYS = int(os.environ.get("CCTV_RETENTION_DAYS", "3"))
CCTV_SEGMENT_SECONDS = int(os.environ.get("CCTV_SEGMENT_SECONDS", "60"))
CCTV_TELEGRAM_MAX_FILE_BYTES = 49 * 1024 * 1024
CCTV_TELEGRAM_SEND_COOLDOWN = 3
_CCTV_TELEGRAM_SEND_LOCK = threading.Lock()
_CCTV_TELEGRAM_SEND_LAST = {}

# File penyimpanan statistik bot
STATS_FILE = os.path.join(BASE_DIR, "stats.json")
_STATS_LOCK = threading.RLock()

def load_stats():
    with _STATS_LOCK:
        try:
            if os.path.exists(STATS_FILE):
                with open(STATS_FILE, "r", encoding="utf-8") as f:
                    stats = json.load(f)
                    stats.setdefault("users", {})
                    stats.setdefault("downloads", 0)
                    stats.setdefault("download_history", [])
                    return stats
        except (OSError, ValueError):
            pass
    return {"users": {}, "downloads": 0, "admin_alerts": True}

def save_stats(stats):
    with _STATS_LOCK:
        try:
            temp_path = STATS_FILE + ".tmp"
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(stats, f, indent=2)
            os.replace(temp_path, STATS_FILE)
        except OSError as error:
            log(f"Gagal menyimpan statistik: {error}")

def record_activity(user_id, username, action_name, detail=""):
    str_id = str(user_id)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    safe_detail = str(detail or "")[:160]
    parsed_detail = urllib.parse.urlsplit(safe_detail)
    if parsed_detail.scheme in ("http", "https") and parsed_detail.netloc:
        safe_detail = urllib.parse.urlunsplit((parsed_detail.scheme, parsed_detail.netloc, parsed_detail.path, "", ""))[:160]
    with _STATS_LOCK:
        stats = load_stats()
        if str_id not in stats["users"]:
            stats["users"][str_id] = {
                "username": username or "",
                "first_seen": now_str,
                "downloads": 0
            }
        stats["users"][str_id]["last_seen"] = now_str
        stats["users"][str_id]["username"] = username or ""
        stats["users"][str_id]["downloads"] = stats["users"][str_id].get("downloads", 0) + 1
        stats["downloads"] = stats.get("downloads", 0) + 1
        history = stats.setdefault("download_history", [])
        history.append({"user_id": str_id, "username": username or "", "action": str(action_name)[:80], "detail": safe_detail, "time": now_str})
        stats["download_history"] = history
        save_stats(stats)

    # Notifikasi live ke Telegram Admin jika pengguna lain memakai bot
    if str_id != str(ADMIN_ID) and stats.get("admin_alerts", True) and ADMIN_ID and str(ADMIN_ID).isdigit():
        try:
            bot.send_message(
                ADMIN_ID,
                f"🔔 <b>[Notifikasi Admin - Pengguna Bot]</b>\n"
                f"👤 User: @{username or 'tanpa_username'} (ID: <code>{user_id}</code>)\n"
                f"⚡ Aksi: <b>{action_name}</b>\n"
                f"📄 Detail: <code>{detail[:120]}</code>\n"
                f"⏰ Jam: {datetime.datetime.now().strftime('%H:%M:%S')}",
                parse_mode="HTML"
            )
        except Exception as e:
            log(f"Admin alert gagal: {e}")

# Regex URL untuk masing-masing platform
SPOTIFY_REGEX = r"https?://(open\.spotify\.com|spotify\.link)/[^\s]+"
YOUTUBE_REGEX = r"https?://(www\.|m\.)?(youtube\.com/(watch\?|shorts/|embed/|playlist\?)|youtu\.be/)[^\s]+"
TIKTOK_REGEX = r"https?://([a-zA-Z0-9_\.]+\.)?tiktok\.com/[^\s]+"
INSTAGRAM_REGEX = r"https?://([a-zA-Z0-9_\.]+\.)?(instagram\.com|instagr\.am)/[^\s]+"
WHATSAPP_REGEX = r"https?://([a-zA-Z0-9_\.]+\.)?(whatsapp\.com|wa\.me)/[^\s]+"
THREADS_REGEX = r"https?://(?:www\.)?threads\.(?:net|com)/[^\s]+"
X_REGEX = r"https?://(?:www\.|mobile\.)?(?:x\.com|twitter\.com)/[^\s]+"
DIRECT_VIDEO_REGEX = r"https?://[^\s]+\.(mp4|mov|webm|mkv|avi)(\?[^\s]*)?"

def log(msg):
    now = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {msg}", flush=True)

def run_dashboard_download(url, mode):
    """Run a website download through the same Telegram delivery handlers as chat links."""
    try:
        admin_chat_id = int(ADMIN_ID)
        anchor = bot.send_message(admin_chat_id, f"📥 Permintaan unduh dari panel: {html.escape(url)}", parse_mode="HTML")
        message_data = {
            "message_id": anchor.message_id,
            "date": int(time.time()),
            "chat": anchor.chat.to_dict(),
            "from": {"id": admin_chat_id, "is_bot": False, "first_name": "Admin"},
            "text": url,
        }
        message = types.Message.de_json(json.dumps(message_data), bot)
        if re.search(SPOTIFY_REGEX, url, re.IGNORECASE):
            process_spotify(message, url)
        elif re.search(YOUTUBE_REGEX, url, re.IGNORECASE):
            download_youtube_task(admin_chat_id, admin_chat_id, "admin", anchor.message_id, url, mode)
        elif re.search(TIKTOK_REGEX, url, re.IGNORECASE):
            process_tiktok(message, url)
        elif re.search(INSTAGRAM_REGEX, url, re.IGNORECASE):
            process_instagram(message, url)
        else:
            process_universal_video(message, url)
    except Exception as error:
        log(f"Unduhan dari dashboard gagal: {error}")
        try:
            bot.send_message(int(ADMIN_ID), f"❌ Unduhan dashboard gagal: {html.escape(str(error)[:300])}", parse_mode="HTML")
        except Exception:
            pass

def _prepare_dashboard_preview(preview_id, url, mode, job_dir):
    """Create a browser preview in a private temporary folder; never deliver to Telegram."""
    try:
        if re.search(SPOTIFY_REGEX, url, re.IGNORECASE):
            if mode != "audio":
                raise ValueError("Tautan Spotify hanya tersedia sebagai audio.")
            command = [SPOTDL_BIN, "download", url, "--format", "mp3", "--output", os.path.join(job_dir, "{artists} - {title}.{output-ext}"), "--threads", "4", "--headless"]
        else:
            output_template = os.path.join(job_dir, "media.%(ext)s")
            command = [YTDLP_BIN, "--no-playlist", "--no-warnings", "--no-progress", "-o", output_template]
            if mode == "audio":
                command += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
            else:
                command += ["-f", "best[ext=mp4]/best"]
            command.append(url)
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=900, env=get_env_with_paths(), cwd=job_dir)
        allowed = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".mp4", ".mkv", ".webm", ".mov", ".jpg", ".jpeg", ".png", ".webp"}
        candidates = [os.path.join(job_dir, name) for name in os.listdir(job_dir) if os.path.isfile(os.path.join(job_dir, name)) and not name.endswith((".part", ".ytdl")) and os.path.splitext(name)[1].lower() in allowed and os.path.getsize(os.path.join(job_dir, name)) > 0]
        if result.returncode != 0 or not candidates:
            detail = (result.stderr or result.stdout or "Tidak ada media yang berhasil dibuat.").strip()
            raise RuntimeError(detail[-600:])
        candidates.sort(key=lambda candidate: (os.path.getmtime(candidate), os.path.basename(candidate).casefold()))
        candidates = candidates[:PLAYLIST_MAX_ITEMS]
        path = candidates[0]
        extension = os.path.splitext(path)[1].lower()
        with _DASHBOARD_PREVIEW_LOCK:
            media_type = "image" if extension in {".jpg", ".jpeg", ".png", ".webp"} else "audio" if extension in {".mp3", ".m4a", ".aac", ".wav", ".ogg"} else "video"
            _DASHBOARD_PREVIEWS[preview_id].update({"status": "ready", "path": path, "paths": candidates, "filename": os.path.basename(path), "media_type": media_type})
    except Exception as error:
        log(f"Pratinjau unduhan panel gagal: {str(error)[:300]}")
        with _DASHBOARD_PREVIEW_LOCK:
            if preview_id in _DASHBOARD_PREVIEWS:
                _DASHBOARD_PREVIEWS[preview_id].update({"status": "error", "error": "Gagal menyiapkan pratinjau. Pastikan tautannya publik dan coba lagi."})

def get_env_with_paths():
    env = os.environ.copy()
    if IS_WINDOWS:
        local_bin = os.path.join(BASE_DIR, "bin")
        paths = [p for p in [local_bin, VENV_BIN] if os.path.exists(p)]
        if paths:
            env["PATH"] = ";".join(paths) + ";" + env.get("PATH", "")
    else:
        local_bin = os.path.expanduser("~/.local/bin")
        spotdl_bin = os.path.expanduser("~/.config/spotdl")
        paths = [p for p in [local_bin, spotdl_bin, VENV_BIN] if p not in env.get("PATH", "")]
        if paths:
            env["PATH"] = ":".join(paths) + ":" + env.get("PATH", "")
    return env

def yt_dlp_command(*args):
    """Use the bot's Python environment so installed yt-dlp plugins are loaded."""
    return [sys.executable, "-m", "yt_dlp", *args]

def setup_bot_commands():
    """Mendaftarkan tombol Menu Telegram dengan Scope terpisah (Publik vs Khusus Admin)"""
    try:
        # 1. Menu Publik (Untuk orang lain / teman)
        public_commands = [
            types.BotCommand("start", "Menu Utama"),
            types.BotCommand("cari", "Cari Lagu via Judul"),
            types.BotCommand("help", "Panduan Penggunaan"),
            types.BotCommand("ping", "Cek Status Server")
        ]
        bot.set_my_commands(public_commands, scope=types.BotCommandScopeDefault())

        # 2. Menu Khusus Akun Admin (HANYA MUNCUL DI AKUN TELEGRAM MILIK KAMU!)
        if ADMIN_ID:
            admin_commands = [
                types.BotCommand("admin", "Panel Kontrol Admin"),
                types.BotCommand("live", "Live Kamera / Layar Real-time"),
                types.BotCommand("start", "Menu Utama"),
                types.BotCommand("cari", "Cari Lagu via Judul"),
                types.BotCommand("help", "Panduan Penggunaan"),
                types.BotCommand("ping", "Cek Status Server")
            ]
            bot.set_my_commands(admin_commands, scope=types.BotCommandScopeChat(chat_id=int(ADMIN_ID)))
        log("Tombol menu Telegram berhasil didaftarkan (Publik & Khusus Admin terpisah tanpa ikon).")
    except Exception as e:
        log(f"Peringatan register bot commands: {e}")

# ==================== KEYBOARD MARKUPS ====================

def get_main_menu_markup(is_admin=False):
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn_spotify = types.InlineKeyboardButton("🎵 Spotify MP3 & Playlist", callback_data="menu_spotify")
    btn_youtube = types.InlineKeyboardButton("▶️ YouTube & Shorts", callback_data="menu_youtube")
    btn_cari = types.InlineKeyboardButton("🔍 Cari Lagu Judul", callback_data="menu_cari")
    btn_tiktok = types.InlineKeyboardButton("🎬 TikTok Video HD", callback_data="menu_tiktok")
    btn_insta = types.InlineKeyboardButton("📸 Instagram Video", callback_data="menu_instagram")
    btn_wa = types.InlineKeyboardButton("💬 WhatsApp / Video", callback_data="menu_whatsapp")
    btn_status = types.InlineKeyboardButton("⚡ Status Bot", callback_data="menu_ping")
    btn_close = types.InlineKeyboardButton("🗑️ Tutup Menu", callback_data="menu_close")

    markup.add(btn_spotify, btn_youtube)
    markup.add(btn_cari, btn_tiktok)
    markup.add(btn_insta, btn_wa)
    if is_admin:
        markup.add(types.InlineKeyboardButton("Panel Kontrol Admin & Laptop", callback_data="adm_refresh"))
    markup.add(btn_status, btn_close)
    return markup

def get_back_markup():
    markup = types.InlineKeyboardMarkup()
    btn_back = types.InlineKeyboardButton("⬅️ Kembali ke Menu Utama", callback_data="menu_main")
    markup.add(btn_back)
    return markup

# ==================== TEKS MENU ====================

def get_main_menu_text(user_name=""):
    greet_name = f" <b>{user_name}</b>" if user_name else ""
    return (
        f"🌟 <b>All-in-One Multi Downloader Bot v7.0 (Ultimate Edition)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"Halo{greet_name}! Selamat datang di bot pengunduh otomatis multifungsi.\n\n"
        f"Kirimkan tautan atau gunakan perintah berikut:\n\n"
        f"🎵 <b>Spotify</b>   : Single Track, Album, atau Playlist MP3 Full\n"
        f"▶️ <b>YouTube</b>   : Video HD & Shorts MP4 atau Audio MP3\n"
        f"🔍 <b>Cari Lagu</b> : Ketik <code>/cari judul lagu</code> langsung di chat!\n"
        f"🎬 <b>TikTok</b>    : Video MP4 HD (Tanpa Watermark)\n"
        f"📸 <b>Instagram</b> : Reels, Video Feed & Story MP4\n"
        f"🧵 <b>Threads</b>  : Video dari postingan publik\n"
        f"𝕏 <b>X</b>        : Video dari postingan publik\n"
        f"💬 <b>WhatsApp</b>  : Video Channel / Tautan Video Langsung\n\n"
        f"⚡ <b>Fitur Canggih:</b>\n"
        f"• <b>Tombol Lirik Otomatis</b> di setiap audio yang dikirim\n"
        f"• <b>Pemisah Audio:</b> Tombol Ambil Vokal atau Instrumen Karaoke\n"
        f"• <b>Anti-Dobel Playlist:</b> Lagu yang sama tidak akan numpuk di player kamu\n"
        f"• Otomatis tersimpan di laptop: <code>C:\\Downloader\\</code>\n\n"
        f"Silakan pilih menu di bawah atau <b>langsung tempel (paste) link</b> di chat!"
    )

def get_spotify_info():
    return (
        "🎵 <b>Panduan Spotify Downloader:</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "1. Salin tautan lagu, album, atau playlist dari Spotify.\n"
        "2. Tempelkan link langsung ke chat bot ini.\n\n"
        "• Single Lagu: <code>https://open.spotify.com/track/...</code>\n"
        "• Playlist: <code>https://open.spotify.com/playlist/...</code>\n\n"
        "<i>Lagu playlist dikirim sebagai grup audio di chat dan disimpan dalam folder playlist di C:\\Downloader\\Spotify.</i>"
    )

def get_youtube_info():
    return (
        "▶️ <b>Panduan YouTube & Shorts Downloader:</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "1. Salin link video YouTube reguler atau YouTube Shorts.\n"
        "2. Tempel langsung ke chat bot ini.\n"
        "3. Bot akan menampilkan tombol pilihan: <b>🎬 Video MP4 HD</b> atau <b>🎵 Audio MP3</b>. Playlist dikirim langsung ke chat dalam grup media.\n\n"
        "• Contoh: <code>https://youtu.be/...</code> atau <code>https://youtube.com/shorts/...</code>\n\n"
        "<i>Hasil tersimpan rapi di C:\\Downloader\\YouTube</i>"
    )

def get_cari_info():
    return (
        "🔍 <b>Panduan Cari Lagu via Judul:</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "Tidak perlu repot buka Spotify dan salin link!\n"
        "Cukup ketik perintah <code>/cari</code> diikuti nama penyanyi & judul lagu.\n\n"
        "<b>Contoh perintah:</b>\n"
        "• <code>/cari Noah Separuh Aku</code>\n"
        "• <code>/cari Bryan Adams Heaven</code>\n"
        "• <code>/cari Bernadya Satu Bulan</code>\n\n"
        "<i>Bot akan menampilkan 4 pilihan lagu teratas, klik untuk langsung download!</i>"
    )

def get_tiktok_info():
    return (
        "🎬 <b>Panduan TikTok Video Downloader:</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "1. Buka aplikasi TikTok.\n"
        "2. Pilih video yang ingin Anda download.\n"
        "3. Klik <b>Bagikan (Share)</b> → <b>Salin Tautan (Copy Link)</b>.\n"
        "4. Tempel link ke bot ini.\n\n"
        "<b>Contoh link:</b>\n"
        "<code>https://vt.tiktok.com/xxxxxx/</code>\n\n"
        "<i>Hasil: Video MP4 jernih TANPA WATERMARK (Tersimpan di C:\\Downloader\\TikTok)</i>"
    )

def get_instagram_info():
    return (
        "📸 <b>Panduan Instagram Downloader:</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "1. Buka aplikasi Instagram.\n"
        "2. Buka Reels, Video Post, atau Story publik.\n"
        "3. Salin tautan (Copy link).\n"
        "4. Tempel link ke bot ini.\n\n"
        "<i>Hasil: Video MP4 langsung terkirim & tersimpan di C:\\Downloader\\Instagram</i>"
    )

def get_whatsapp_info():
    return (
        "💬 <b>Panduan WhatsApp / Video Downloader:</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "• Link Status WhatsApp / Saluran (Channel)\n"
        "• Tautan file video langsung (.mp4, .mov, .mkv, .webm)\n\n"
        "<i>Hasil: Video langsung terkirim & tersimpan di C:\\Downloader\\WhatsApp</i>"
    )

# ==================== HANDLERS COMMAND & MENU ====================

@bot.message_handler(commands=["cari", "play", "search"])
def handle_cari(message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2 or not args[1].strip():
        bot.reply_to(
            message,
            "🔍 <b>Cara Mencari Lagu Tanpa Link:</b>\n"
            "Ketik perintah <code>/cari nama penyanyi & judul</code> di chat.\n\n"
            "<b>Contoh:</b>\n"
            "• <code>/cari Noah Separuh Aku</code>\n"
            "• <code>/cari Bryan Adams Heaven</code>\n"
            "• <code>/cari Bernadya Satu Bulan</code>",
            parse_mode="HTML"
        )
        return

    query = args[1].strip()
    user_name = message.from_user.username or message.from_user.first_name
    log(f"Pencarian lagu dari @{user_name}: {query}")
    search_msg = bot.reply_to(message, f"🔍 <i>Sedang mencari lagu \"{query}\"...</i>", parse_mode="HTML")
    threading.Thread(target=process_song_search, args=(message, search_msg, query), daemon=True).start()

@bot.message_handler(commands=["admin", "stats"])
def handle_admin(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return

    bot.reply_to(
        message,
        get_admin_dashboard_text(),
        parse_mode="HTML",
        reply_markup=get_admin_dashboard_markup()
    )

@bot.message_handler(commands=["ss", "screenshot"])
def handle_cmd_screenshot(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return
    st_m = bot.reply_to(message, "📸 <i>Mengambil tangkapan layar desktop...</i>", parse_mode="HTML")
    tmp_ss = os.path.join(DOWNLOADS_DIR, f"ss_{int(time.time())}.jpg")
    if capture_screenshot(tmp_ss):
        with open(tmp_ss, "rb") as p:
            bot.send_photo(
                message.chat.id,
                p,
                caption=f"📸 <b>Screenshot Desktop Laptop</b>\n⏰ Jam: {datetime.datetime.now().strftime('%H:%M:%S')}\n💻 OS: {'Windows' if IS_WINDOWS else 'Kali Linux'}",
                parse_mode="HTML",
                reply_to_message_id=message.message_id
            )
        try:
            os.remove(tmp_ss)
            bot.delete_message(message.chat.id, st_m.message_id)
        except:
            pass
    else:
        bot.edit_message_text("❌ Gagal mengambil screenshot layar desktop.", chat_id=message.chat.id, message_id=st_m.message_id)

@bot.message_handler(commands=["mata", "cam", "cctv", "webcam"])
def handle_cmd_webcam(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return
    st_m = bot.reply_to(message, "👁️ <i>Mengaktifkan kamera CCTV webcam diam-diam...</i>", parse_mode="HTML")
    tmp_cam = os.path.join(DOWNLOADS_DIR, f"cam_{int(time.time())}.jpg")
    if capture_webcam(tmp_cam):
        with open(tmp_cam, "rb") as p:
            bot.send_photo(
                message.chat.id,
                p,
                caption=f"👁️ <b>Foto CCTV Webcam Laptop (Sentinel)</b>\n⏰ Jam: {datetime.datetime.now().strftime('%H:%M:%S')}\n💻 OS: {'Windows' if IS_WINDOWS else 'Kali Linux'}",
                parse_mode="HTML",
                reply_to_message_id=message.message_id
            )
        try:
            os.remove(tmp_cam)
            bot.delete_message(message.chat.id, st_m.message_id)
        except:
            pass
    else:
        bot.edit_message_text("❌ Gagal mengambil foto webcam. Pastikan kamera tidak sedang dipakai aplikasi lain.", chat_id=message.chat.id, message_id=st_m.message_id)

@bot.message_handler(commands=["live", "pantau", "monitor"])
def handle_cmd_live(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return

    parts = (message.text or "").split(maxsplit=1)
    arg = parts[1].strip().lower() if len(parts) > 1 else ""

    if arg in ["stop", "off", "berhenti", "matikan", "tutup"]:
        if stop_live(message.chat.id):
            bot.reply_to(message, "⏹️ <b>Sinyal stop dikirim. Live berhenti setelah frame terakhir.</b>", parse_mode="HTML")
        else:
            bot.reply_to(message, "ℹ️ Tidak ada sesi live yang sedang berjalan.")
        return

    tokens = arg.split()
    device_index = None
    if tokens and tokens[0] in ["layar", "screen", "desktop"]:
        mode = "screen"
    elif tokens and tokens[0] in ["kamera", "cam", "cctv", "webcam"]:
        mode = "cam"
        if len(tokens) > 1 and tokens[1].isdigit():
            device_index = int(tokens[1]) - 1
    else:
        bot.reply_to(message, get_live_menu_text(), parse_mode="HTML", reply_markup=get_live_menu_markup())
        return

    if not start_live(message.chat.id, mode, device_index=device_index):
        bot.reply_to(message, "⚠️ Gagal menyalakan live. Cek log bot.", parse_mode="HTML")

@bot.message_handler(commands=["jepret", "snap", "foto"])
def handle_cmd_snap(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return
    parts = (message.text or "").split(maxsplit=1)
    arg = parts[1].strip().lower() if len(parts) > 1 else ""
    source = "screen" if arg in ["layar", "screen", "desktop"] else "cam"
    hub = STREAM_HUBS.get(source)
    frame = hub.frame if hub else None
    if not frame:
        tmp = os.path.join(DOWNLOADS_DIR, f"snap_{int(time.time() * 1000)}.jpg")
        ok = capture_screenshot(tmp) if source == "screen" else capture_webcam(tmp)
        if ok:
            try:
                with open(tmp, "rb") as f:
                    frame = f.read()
            except:
                frame = None
        try:
            os.remove(tmp)
        except:
            pass
    if not frame:
        bot.reply_to(message, "❌ Gagal jepret. Kamera mungkin sedang dipakai aplikasi lain.")
        return
    name = _save_snapshot(source, frame)
    label = "Layar" if source == "screen" else "Kamera"
    try:
        with open(os.path.join(_cctv_snap_dir(), name), "rb") as p:
            bot.send_photo(
                message.chat.id,
                p,
                caption=(
                    f"📸 <b>Jepretan {label} tersimpan</b>\n"
                    f"🕐 {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                    f"📁 <code>C:\\Downloader\\CCTV\\snapshots\\{name}</code>\n"
                    f"<i>Buka /history di halaman CCTV untuk melihat semua jepretan.</i>"
                ),
                parse_mode="HTML",
                reply_to_message_id=message.message_id
            )
    except Exception as e:
        log(f"Gagal kirim jepretan: {e}")

@bot.message_handler(commands=["lock"])
def handle_cmd_lock(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return
    lock_laptop()
    bot.reply_to(message, "🔒 <b>Layar laptop berhasil dikunci!</b>", parse_mode="HTML")

@bot.message_handler(commands=["baterai", "battery"])
def handle_cmd_battery(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return
    bot.reply_to(message, f"🔋 <b>Status Daya Laptop:</b>\n━━━━━━━━━━━━━━━━━━━━━\n{get_battery_info()}", parse_mode="HTML")

@bot.message_handler(commands=["sleep", "suspend"])
def handle_cmd_sleep(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return
    bot.reply_to(message, "💤 <b>Laptop beralih ke Mode Tidur (Sleep / Suspend).</b>\n<i>Bot akan berhenti sampai laptop dinyalakan kembali.</i>", parse_mode="HTML")
    time.sleep(1)
    sleep_laptop()

@bot.message_handler(commands=["shutdown"])
def handle_cmd_shutdown(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return
    mk = types.InlineKeyboardMarkup()
    mk.add(
        types.InlineKeyboardButton("⚠️ Ya, Matikan Sekarang", callback_data="adm_confirm_shutdown"),
        types.InlineKeyboardButton("❌ Batal", callback_data="adm_close")
    )
    bot.reply_to(
        message,
        "⚠️ <b>Konfirmasi Matikan Laptop:</b>\nApakah Anda yakin ingin mematikan laptop dari jarak jauh?",
        parse_mode="HTML",
        reply_markup=mk
    )

@bot.message_handler(commands=["dengar", "rekam", "sadap", "mic"])
def handle_cmd_record_mic(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return
    text = (message.text or "").strip()
    parts = text.split(maxsplit=1)
    arg_str = parts[1] if len(parts) > 1 else ""
    sec, dur_lbl = parse_audio_duration(arg_str)
    threading.Thread(target=process_audio_spy, args=(message.chat.id, sec, dur_lbl), daemon=True).start()

@bot.message_handler(commands=["wifi", "ip", "network", "jaringan", "lokasi"])
def handle_cmd_network(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return
    net_text = get_network_info()
    bot.reply_to(message, net_text, parse_mode="HTML")

@bot.message_handler(commands=["start"])
def handle_start(message):
    first_name = message.from_user.first_name or "Pengguna"
    is_admin = (str(message.from_user.id) == str(ADMIN_ID))
    log(f"Command /start dari @{message.from_user.username or first_name} ({message.chat.id})")
    bot.reply_to(
        message,
        get_main_menu_text(first_name),
        parse_mode="HTML",
        reply_markup=get_main_menu_markup(is_admin=is_admin)
    )

@bot.message_handler(commands=["help"])
def handle_help(message):
    is_admin = (str(message.from_user.id) == str(ADMIN_ID))
    bot.reply_to(
        message,
        get_main_menu_text(message.from_user.first_name or ""),
        parse_mode="HTML",
        reply_markup=get_main_menu_markup(is_admin=is_admin)
    )

@bot.message_handler(commands=["ping"])
def handle_ping(message):
    start_time = time.time()
    msg = bot.reply_to(message, "🏓 Mengecek status sistem...")
    latency = round((time.time() - start_time) * 1000)
    bot.edit_message_text(
        f"⚡ <b>Status Sistem Bot:</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"🟢 Server: <b>Online (Fast Multi-Thread 4x)</b>\n"
        f"⏱️ Latensi: <b>{latency} ms</b>\n"
        f"🎵 Spotify: <b>Single & Playlist (Streaming Realtime)</b>\n"
        f"🎬 TikTok: <b>TikWM HD API Ready</b>\n"
        f"📸 Instagram: <b>Ready</b>\n"
        f"📁 Penyimpanan: <b>C:\\Downloader\\ Aktif</b>",
        chat_id=message.chat.id,
        message_id=msg.message_id,
        parse_mode="HTML",
        reply_markup=get_back_markup()
    )

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    chat_id = call.message.chat.id
    msg_id = call.message.message_id
    user_name = call.from_user.first_name or ""

    try:
        if call.data == "menu_main":
            is_admin = (str(call.from_user.id) == str(ADMIN_ID))
            bot.edit_message_text(
                get_main_menu_text(user_name),
                chat_id=chat_id,
                message_id=msg_id,
                parse_mode="HTML",
                reply_markup=get_main_menu_markup(is_admin=is_admin)
            )
        elif call.data == "menu_spotify":
            bot.edit_message_text(
                get_spotify_info(),
                chat_id=chat_id,
                message_id=msg_id,
                parse_mode="HTML",
                reply_markup=get_back_markup()
            )
        elif call.data == "menu_youtube":
            bot.edit_message_text(
                get_youtube_info(),
                chat_id=chat_id,
                message_id=msg_id,
                parse_mode="HTML",
                reply_markup=get_back_markup()
            )
        elif call.data == "menu_cari":
            bot.edit_message_text(
                get_cari_info(),
                chat_id=chat_id,
                message_id=msg_id,
                parse_mode="HTML",
                reply_markup=get_back_markup()
            )
        elif call.data == "menu_tiktok":
            bot.edit_message_text(
                get_tiktok_info(),
                chat_id=chat_id,
                message_id=msg_id,
                parse_mode="HTML",
                reply_markup=get_back_markup()
            )
        elif call.data == "menu_instagram":
            bot.edit_message_text(
                get_instagram_info(),
                chat_id=chat_id,
                message_id=msg_id,
                parse_mode="HTML",
                reply_markup=get_back_markup()
            )
        elif call.data == "menu_whatsapp":
            bot.edit_message_text(
                get_whatsapp_info(),
                chat_id=chat_id,
                message_id=msg_id,
                parse_mode="HTML",
                reply_markup=get_back_markup()
            )
        elif call.data == "menu_ping":
            bot.answer_callback_query(call.id, "⚡ Semua engine aktif!")
            bot.edit_message_text(
                "⚡ <b>Status Engine Downloader:</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━\n"
                "🟢 Core Engine: <b>Aktif (Multi-Thread 4x)</b>\n"
                "🎵 Spotify MP3 & Playlist: <b>Tersedia (Kirim Realtime)</b>\n"
                "🎬 TikTok (No Watermark): <b>Tersedia</b>\n"
                "📸 Instagram Video: <b>Tersedia</b>\n"
                "💬 Direct Video: <b>Tersedia</b>\n"
                "📁 Auto-Save: <b>C:\\Downloader\\</b>\n\n"
                "Siap memproses tautan kapan saja tanpa delay.",
                chat_id=chat_id,
                message_id=msg_id,
                parse_mode="HTML",
                reply_markup=get_back_markup()
            )
        elif call.data == "menu_close":
            bot.delete_message(chat_id=chat_id, message_id=msg_id)
        elif call.data == "adm_close":
            bot.delete_message(chat_id=chat_id, message_id=msg_id)
        elif call.data == "adm_refresh":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.edit_message_text(
                    get_admin_dashboard_text(),
                    chat_id=chat_id,
                    message_id=msg_id,
                    parse_mode="HTML",
                    reply_markup=get_admin_dashboard_markup()
                )
                bot.answer_callback_query(call.id, "Data diperbarui!")
        elif call.data == "adm_toggle_alert":
            if str(call.from_user.id) == str(ADMIN_ID):
                st = load_stats()
                st["admin_alerts"] = not st.get("admin_alerts", True)
                save_stats(st)
                bot.edit_message_text(
                    get_admin_dashboard_text(),
                    chat_id=chat_id,
                    message_id=msg_id,
                    parse_mode="HTML",
                    reply_markup=get_admin_dashboard_markup()
                )
                bot.answer_callback_query(call.id, f"Notifikasi {'diaktifkan' if st['admin_alerts'] else 'dimatikan'}")
        elif call.data == "adm_users":
            if str(call.from_user.id) == str(ADMIN_ID):
                st = load_stats()
                users = st.get("users", {})
                txt = "👥 <b>Daftar Pengguna Bot:</b>\n━━━━━━━━━━━━━━━━━━━━━\n"
                for uid, udata in list(users.items())[-15:]:
                    uname = udata.get("username") or "tanpa_username"
                    dls = udata.get("downloads", 0)
                    last = udata.get("last_seen", "")
                    txt += f"• @{uname} (<code>{uid}</code>) : {dls} download\n  <i>Terakhir: {last}</i>\n"
                if not users:
                    txt += "Belum ada riwayat pengguna."
                bot.send_message(chat_id, txt, parse_mode="HTML")
                bot.answer_callback_query(call.id)
        elif call.data == "adm_clean_temp":
            if str(call.from_user.id) == str(ADMIN_ID):
                cleaned = 0
                for item in os.listdir(DOWNLOADS_DIR):
                    p = os.path.join(DOWNLOADS_DIR, item)
                    try:
                        if os.path.isdir(p):
                            shutil.rmtree(p)
                        else:
                            os.remove(p)
                        cleaned += 1
                    except:
                        pass
                bot.answer_callback_query(call.id, f"Bersih! {cleaned} folder/file temp dihapus.")
                bot.edit_message_text(
                    get_admin_dashboard_text(),
                    chat_id=chat_id,
                    message_id=msg_id,
                    parse_mode="HTML",
                    reply_markup=get_admin_dashboard_markup()
                )
        elif call.data == "adm_ss":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.answer_callback_query(call.id, "Mengambil screenshot...")
                tmp_ss = os.path.join(DOWNLOADS_DIR, f"ss_{int(time.time())}.jpg")
                if capture_screenshot(tmp_ss):
                    with open(tmp_ss, "rb") as p:
                        bot.send_photo(
                            chat_id,
                            p,
                            caption=f"📸 <b>Screenshot Desktop Laptop</b>\n⏰ Jam: {datetime.datetime.now().strftime('%H:%M:%S')}\n💻 OS: {'Windows' if IS_WINDOWS else 'Kali Linux'}",
                            parse_mode="HTML"
                        )
                    try:
                        os.remove(tmp_ss)
                    except:
                        pass
                else:
                    bot.send_message(chat_id, "❌ Gagal mengambil screenshot layar desktop.")
        elif call.data == "adm_cam":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.answer_callback_query(call.id, "Mengaktifkan kamera CCTV diam-diam...")
                tmp_cam = os.path.join(DOWNLOADS_DIR, f"cam_{int(time.time())}.jpg")
                if capture_webcam(tmp_cam):
                    with open(tmp_cam, "rb") as p:
                        bot.send_photo(
                            chat_id,
                            p,
                            caption=f"👁️ <b>Foto CCTV Webcam Laptop (Sentinel)</b>\n⏰ Jam: {datetime.datetime.now().strftime('%H:%M:%S')}\n💻 OS: {'Windows' if IS_WINDOWS else 'Kali Linux'}",
                            parse_mode="HTML"
                        )
                    try:
                        os.remove(tmp_cam)
                    except:
                        pass
                else:
                    bot.send_message(chat_id, "❌ Gagal mengambil foto webcam. Pastikan kamera tidak sedang dipakai aplikasi lain.")
        elif call.data == "adm_live_menu":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.answer_callback_query(call.id, "Mode Live Monitoring")
                bot.edit_message_text(
                    get_live_menu_text(),
                    chat_id=chat_id,
                    message_id=msg_id,
                    parse_mode="HTML",
                    reply_markup=get_live_menu_markup()
                )
        elif call.data == "adm_live_screen":
            if str(call.from_user.id) == str(ADMIN_ID):
                if start_live(chat_id, "screen"):
                    bot.answer_callback_query(call.id, "🔴 Live layar dimulai...")
                else:
                    bot.answer_callback_query(call.id, "Live sudah berjalan. Stop dulu.", show_alert=True)
        elif call.data == "adm_live_cam":
            if str(call.from_user.id) == str(ADMIN_ID):
                if start_live(chat_id, "cam"):
                    bot.answer_callback_query(call.id, "🔴 Live kamera dimulai...")
                else:
                    bot.answer_callback_query(call.id, "Live sudah berjalan. Stop dulu.", show_alert=True)
        elif call.data == "adm_live_stop":
            if str(call.from_user.id) == str(ADMIN_ID):
                if stop_live(chat_id):
                    bot.answer_callback_query(call.id, "Menghentikan live...")
                else:
                    bot.answer_callback_query(call.id, "Tidak ada sesi live aktif.", show_alert=True)
        elif call.data == "adm_mic_menu":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.answer_callback_query(call.id, "Pilih Durasi Rekam")
                bot.edit_message_text(
                    "🎙️ <b>Pilih Durasi Sadap Suara Ruangan:</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━━\n"
                    "Pilih berapa lama laptop akan merekam audio lewat mikrofon.\n"
                    "<i>Proses berjalan senyap di background tanpa mengganggu download.</i>",
                    chat_id=chat_id,
                    message_id=msg_id,
                    parse_mode="HTML",
                    reply_markup=get_mic_duration_markup()
                )
        elif call.data.startswith("adm_rec_"):
            if str(call.from_user.id) == str(ADMIN_ID):
                dur_map = {
                    "adm_rec_30s": (30, "30 Detik"),
                    "adm_rec_1m": (60, "1 Menit"),
                    "adm_rec_5m": (300, "5 Menit"),
                    "adm_rec_15m": (900, "15 Menit"),
                    "adm_rec_30m": (1800, "30 Menit")
                }
                sec, lbl = dur_map.get(call.data, (60, "1 Menit"))
                bot.answer_callback_query(call.id, f"Mulai merekam {lbl}...")
                bot.edit_message_text(
                    f"🎙️ <b>Perekaman Suara Ruangan ({lbl}) Dimulai!</b>\n"
                    f"<i>Mesin laptop sedang merekam audio di background... File audio akan otomatis dikirimkan ke chat ini saat selesai.</i>",
                    chat_id=chat_id,
                    message_id=msg_id,
                    parse_mode="HTML"
                )
                threading.Thread(target=process_audio_spy, args=(chat_id, sec, lbl), daemon=True).start()
        elif call.data == "adm_wifi":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.answer_callback_query(call.id, "Memeriksa Jaringan...")
                net_text = get_network_info()
                bot.send_message(chat_id, net_text, parse_mode="HTML")
        elif call.data == "adm_battery":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.answer_callback_query(call.id, "Status Baterai")
                bot.send_message(
                    chat_id,
                    f"🔋 <b>Status Daya Laptop:</b>\n━━━━━━━━━━━━━━━━━━━━━\n{get_battery_info()}",
                    parse_mode="HTML"
                )
        elif call.data == "adm_lock":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.answer_callback_query(call.id, "Mengunci layar...")
                lock_laptop()
                bot.send_message(chat_id, "🔒 <b>Layar laptop berhasil dikunci!</b>", parse_mode="HTML")
        elif call.data == "adm_sleep":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.answer_callback_query(call.id, "Mode tidur (Sleep)...")
                bot.send_message(
                    chat_id,
                    "💤 <b>Laptop beralih ke Mode Tidur (Sleep / Suspend).</b>\n<i>Bot akan berhenti sampai laptop dinyalakan kembali.</i>",
                    parse_mode="HTML"
                )
                time.sleep(1)
                sleep_laptop()
        elif call.data == "adm_confirm_shutdown":
            if str(call.from_user.id) == str(ADMIN_ID):
                bot.answer_callback_query(call.id, "Mematikan laptop...")
                bot.send_message(chat_id, "🛑 <b>Laptop sedang dimatikan (Shutdown)...</b>", parse_mode="HTML")
                time.sleep(1)
                shutdown_laptop()
        elif call.data.startswith("lyr_"):
            token = call.data.replace("lyr_", "")
            if token in LYRICS_REGISTRY:
                art, tit = LYRICS_REGISTRY[token]
                bot.answer_callback_query(call.id, "Mencari lirik...")
                def _bg_lyr():
                    lyrics = fetch_lyrics(art, tit)
                    if lyrics:
                        clean_lyr = html.escape(lyrics[:3500])
                        bot.send_message(
                            chat_id,
                            f"📝 <b>Lirik Lagu: {tit}</b>\n👤 <b>Artis: {art}</b>\n━━━━━━━━━━━━━━━━━━━━━\n\n{clean_lyr}",
                            parse_mode="HTML",
                            reply_to_message_id=call.message.message_id
                        )
                    else:
                        bot.send_message(
                            chat_id,
                            f"❌ Maaf, lirik untuk lagu <b>{tit}</b> ({art}) belum ditemukan.",
                            parse_mode="HTML",
                            reply_to_message_id=call.message.message_id
                        )
                threading.Thread(target=_bg_lyr, daemon=True).start()
            else:
                bot.answer_callback_query(call.id, "Data lagu sudah kedaluwarsa.")
        elif call.data.startswith("resend_"):
            token = call.data.replace("resend_", "")
            if token in RESEND_REGISTRY and os.path.exists(RESEND_REGISTRY[token]):
                target_file = RESEND_REGISTRY[token]
                song_name = os.path.basename(target_file).replace(".mp3", "")
                bot.answer_callback_query(call.id, "Mengirim audio...")
                bot.send_chat_action(chat_id, "upload_audio")
                p_art = "Spotify"
                p_tit = song_name
                if " - " in song_name:
                    pts = song_name.split(" - ", 1)
                    p_art, p_tit = pts[0].strip(), pts[1].strip()
                resend_mk = make_audio_markup(p_art, p_tit, file_path=target_file)
                with open(target_file, "rb") as aud:
                    bot.send_audio(
                        chat_id=chat_id,
                        audio=aud,
                        title=song_name,
                        caption=f"🎵 <b>{song_name}</b>\n📁 <i>Tersimpan di: C:\\Downloader\\Spotify</i>",
                        parse_mode="HTML",
                        reply_to_message_id=call.message.message_id,
                        reply_markup=resend_mk,
                        timeout=300
                    )
            else:
                bot.answer_callback_query(call.id, "File tidak ditemukan atau kedaluwarsa.")
        elif call.data.startswith("yt_vid:"):
            token = call.data.replace("yt_vid:", "")
            if token in YT_REGISTRY:
                url = YT_REGISTRY[token]
                bot.answer_callback_query(call.id, "Memulai unduh video YouTube...")
                threading.Thread(target=download_youtube_task, args=(chat_id, call.from_user.id, call.from_user.username, call.message.message_id, url, "video"), daemon=True).start()
            else:
                bot.answer_callback_query(call.id, "Tautan kedaluwarsa.")
        elif call.data.startswith("yt_aud:"):
            token = call.data.replace("yt_aud:", "")
            if token in YT_REGISTRY:
                url = YT_REGISTRY[token]
                bot.answer_callback_query(call.id, "Memulai unduh audio MP3...")
                threading.Thread(target=download_youtube_task, args=(chat_id, call.from_user.id, call.from_user.username, call.message.message_id, url, "audio"), daemon=True).start()
            else:
                bot.answer_callback_query(call.id, "Tautan kedaluwarsa.")
        elif call.data.startswith("play_yt:"):
            vid_id = call.data.replace("play_yt:", "")
            yt_url = f"https://www.youtube.com/watch?v={vid_id}"
            bot.answer_callback_query(call.id, "Mengunduh lagu pilihan...")
            threading.Thread(target=download_youtube_task, args=(chat_id, call.from_user.id, call.from_user.username, call.message.message_id, yt_url, "audio"), daemon=True).start()
        elif call.data.startswith("sp_inst:") or call.data.startswith("sp_voc:") or call.data.startswith("sp_both:"):
            if call.data.startswith("sp_inst:"):
                token = call.data.replace("sp_inst:", "")
                mode = "inst"
                txt_wait = "Memproses Instrumen..."
            elif call.data.startswith("sp_voc:"):
                token = call.data.replace("sp_voc:", "")
                mode = "voc"
                txt_wait = "Memproses Vokal..."
            else:
                token = call.data.replace("sp_both:", "")
                mode = "both"
                txt_wait = "Memproses Vokal & Instrumen..."

            target_f = AUDIO_FILE_REGISTRY.get(token)
            if not target_f or not os.path.exists(target_f):
                # Fallback: cari di folder C:\Downloader\ jika path sementara terhapus
                if target_f:
                    fname = os.path.basename(target_f)
                    for folder in [get_save_dir("Spotify"), get_save_dir("YouTube")]:
                        cand = os.path.join(folder, fname)
                        if os.path.exists(cand):
                            target_f = cand
                            break

            if target_f and os.path.exists(target_f):
                bot.answer_callback_query(call.id, txt_wait)
                threading.Thread(target=process_audio_split_task, args=(chat_id, call.from_user.id, call.from_user.username, call.message.message_id, target_f, mode), daemon=True).start()
            else:
                bot.answer_callback_query(call.id, "File tidak ditemukan atau kedaluwarsa.")
    except Exception as e:
        log(f"Error callback {call.data}: {e}")

# ==================== HELPER METADATA & DEDUPLIKASI SPOTIFY ====================

def clean_song_query(title):
    """Membersihkan judul lagu dari embel-embel YouTube seperti (Official Music Video), [HD], dll"""
    if not title:
        return ""
    # Buang isi dalam tanda kurung / kurung siku
    t = re.sub(r"[\(\[\{].*?[\)\]\}]", "", title)
    # Buang kata-kata noise umum
    noise = ["official music video", "official video", "music video", "official audio", "lyric video", "lirik video", "audio", "mv", "hd", "hq", "4k", "remastered", "live", "cover"]
    for n in noise:
        t = re.sub(rf"\b{re.escape(n)}\b", "", t, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", t).strip()

def fetch_lyrics(artist, title):
    """Mengambil lirik dari API LRCLIB dengan pembersihan judul otomatis dan multiple fallback"""
    try:
        clean_tit = clean_song_query(title)
        clean_art = clean_song_query(artist)
        if clean_art.lower() in ["youtube", "spotify"]:
            clean_art = ""

        # 1. Coba exact get dengan judul bersih
        url = "https://lrclib.net/api/get"
        if clean_art:
            params = {"artist_name": clean_art, "track_name": clean_tit or title}
            r = requests.get(url, params=params, timeout=5)
            if r.status_code == 200:
                data = r.json()
                l = data.get("plainLyrics") or data.get("syncedLyrics")
                if l:
                    return l

        # 2. Coba search query gabungan bersih: Artist + Title
        queries = []
        if clean_art and clean_tit:
            queries.append(f"{clean_art} {clean_tit}")
        if clean_tit:
            queries.append(clean_tit)
        queries.append(f"{artist} {title}")

        s_url = "https://lrclib.net/api/search"
        for q in queries:
            sr = requests.get(s_url, params={"q": q}, timeout=5)
            if sr.status_code == 200:
                items = sr.json()
                if items and isinstance(items, list):
                    for item in items:
                        l = item.get("plainLyrics") or item.get("syncedLyrics")
                        if l:
                            return l
    except Exception as e:
        log(f"Fetch lyrics error: {e}")
    return None

def make_audio_markup(artist, title, file_path=None):
    """Membuat inline keyboard tombol Lihat Lirik, Instrumen Karaoke, Vokal, dan Keduanya"""
    markup = types.InlineKeyboardMarkup(row_width=2)
    token = hashlib.md5(f"{artist}_{title}_{time.time()}".encode()).hexdigest()[:8]
    LYRICS_REGISTRY[token] = (artist, title)

    btn_lyrics = types.InlineKeyboardButton("📝 Lihat Lirik", callback_data=f"lyr_{token}")
    markup.add(btn_lyrics)

    if file_path:
        f_token = hashlib.md5(f"{file_path}_{time.time()}".encode()).hexdigest()[:8]
        AUDIO_FILE_REGISTRY[f_token] = file_path
        btn_inst = types.InlineKeyboardButton("🎹 Instrumen", callback_data=f"sp_inst:{f_token}")
        btn_voc = types.InlineKeyboardButton("🎤 Vokal Saja", callback_data=f"sp_voc:{f_token}")
        btn_both = types.InlineKeyboardButton("⚡ Ambil Keduanya (Vokal + Instrumen)", callback_data=f"sp_both:{f_token}")
        markup.add(btn_inst, btn_voc)
        markup.add(btn_both)

    return markup

def split_audio_track(source_path, mode="inst"):
    """
    Memisahkan audio menjadi Karaoke (Instrumen) atau Vokal
    mode='inst' : OOB center-channel cancellation (karaoke)
    mode='voc'  : Bandpass & center-channel isolation
    """
    tmp_out = os.path.join(DOWNLOADS_DIR, f"split_{mode}_{int(time.time())}_{os.path.basename(source_path)}")
    try:
        ffmpeg_bin = os.path.join(BASE_DIR, "bin", "ffmpeg.exe") if IS_WINDOWS and os.path.exists(os.path.join(BASE_DIR, "bin", "ffmpeg.exe")) else "ffmpeg"
        if mode == "inst":
            af_filter = "pan=stereo|c0=c0-c1|c1=c1-c0"
        else:
            af_filter = "pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1,equalizer=f=1000:t=q:w=1.5:g=6,highpass=f=220,lowpass=f=3600"

        cmd = [
            ffmpeg_bin, "-i", source_path,
            "-af", af_filter,
            "-b:a", "192k",
            tmp_out, "-y"
        ]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        if res.returncode == 0 and os.path.exists(tmp_out) and os.path.getsize(tmp_out) > 1000:
            return tmp_out
    except Exception as e:
        log(f"Error split audio ({mode}): {e}")
    if os.path.exists(tmp_out):
        try:
            os.remove(tmp_out)
        except:
            pass
    return None

def process_audio_split_task(chat_id, user_id, username, orig_msg_id, file_path, mode):
    song_name = os.path.basename(file_path).replace(".mp3", "")
    if mode == "both":
        st_msg = bot.send_message(
            chat_id,
            f"⏳ <b>Memproses Pemisahan Suara (Vokal + Instrumen)...</b>\n"
            f"Lagu: <b>{song_name}</b>\n"
            f"<i>Sedang memproses frekuensi audio, bot akan mengirimkan 2 file sekaligus...</i>",
            parse_mode="HTML",
            reply_to_message_id=orig_msg_id
        )
        modes_to_run = ["inst", "voc"]
    else:
        mode_name = "🎹 Instrumen (Karaoke)" if mode == "inst" else "🎤 Vokal Saja"
        st_msg = bot.send_message(
            chat_id,
            f"⏳ <b>Memproses Pemisahan Suara ({mode_name})...</b>\n"
            f"Lagu: <b>{song_name}</b>\n"
            f"<i>Sedang memproses frekuensi audio, mohon tunggu sebentar...</i>",
            parse_mode="HTML",
            reply_to_message_id=orig_msg_id
        )
        modes_to_run = [mode]

    for m in modes_to_run:
        out_file = split_audio_track(file_path, mode=m)
        if out_file and os.path.exists(out_file):
            try:
                bot.send_chat_action(chat_id, "upload_audio")
                with open(out_file, "rb") as aud:
                    bot.send_audio(
                        chat_id=chat_id,
                        audio=aud,
                        title=f"{song_name} ({'Karaoke' if m == 'inst' else 'Vocal Only'})",
                        performer="Audio Splitter",
                        caption=(
                            f"{'🎹' if m == 'inst' else '🎤'} <b>{song_name}</b>\n"
                            f"Versi: <b>{'Instrumen (Karaoke)' if m == 'inst' else 'Vokal Saja (Acapella)'}</b>"
                        ),
                        parse_mode="HTML",
                        reply_to_message_id=orig_msg_id,
                        timeout=300
                    )
                record_activity(user_id, username, f"Audio Split ({m})", song_name)
            except Exception as e:
                log(f"Error send split audio ({m}): {e}")
            finally:
                try:
                    os.remove(out_file)
                except:
                    pass

    try:
        bot.delete_message(chat_id, st_msg.message_id)
    except:
        pass

def get_folder_stats(folder_path):
    if not os.path.exists(folder_path):
        return 0, 0.0
    count = 0
    total_bytes = 0
    for root, dirs, files in os.walk(folder_path):
        for f in files:
            count += 1
            try:
                total_bytes += os.path.getsize(os.path.join(root, f))
            except:
                pass
    return count, round(total_bytes / (1024 * 1024), 1)

def get_platform_media_stats(platform):
    media_types = ("Audio",) if platform == "Spotify" else (("Audio", "Video") if platform == "YouTube" else (("Video", "Pictures") if platform == "Instagram" else ("Video",)))
    folders = [get_media_dir(media_type, platform) for media_type in media_types]
    if platform in ("Spotify", "YouTube", "TikTok", "Instagram", "WhatsApp"):
        folders.append(get_save_dir(platform))
    seen = set()
    total_bytes = 0
    for folder in folders:
        for root, dirs, files in os.walk(folder):
            dirs[:] = [name for name in dirs if not name.startswith(".")]
            for filename in files:
                full = os.path.join(root, filename)
                try:
                    stat = os.stat(full)
                    relative = os.path.relpath(full, folder).casefold()
                    identity = (relative, stat.st_size, int(stat.st_mtime))
                    if stat.st_size > 0 and identity not in seen:
                        seen.add(identity)
                        total_bytes += stat.st_size
                except OSError:
                    continue
    return len(seen), round(total_bytes / (1024 * 1024), 1)

def get_admin_dashboard_text():
    stats = load_stats()
    users = stats.get("users", {})
    user_count = len(users)
    total_dl = stats.get("downloads", 0)
    alerts_on = stats.get("admin_alerts", True)

    if IS_WINDOWS:
        target_drive = r"C:\\"
    else:
        target_drive = "/run/media/alfattir/Windows" if os.path.exists("/run/media/alfattir/Windows") else os.path.expanduser("~")
    tot, used, free = shutil.disk_usage(target_drive)
    free_gb = round(free / (1024**3), 1)
    used_gb = round(used / (1024**3), 1)

    sp_c, sp_mb = get_folder_stats(get_save_dir("Spotify"))
    yt_c, yt_mb = get_folder_stats(get_save_dir("YouTube"))
    tt_c, tt_mb = get_folder_stats(get_save_dir("TikTok"))
    ig_c, ig_mb = get_folder_stats(get_save_dir("Instagram"))

    uptime_sec = int(time.time() - START_TIME)
    hours = uptime_sec // 3600
    mins = (uptime_sec % 3600) // 60

    return (
        f"👑 <b>Panel Kontrol Pemilik Bot (Admin)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>Total Pengguna Unik:</b> {user_count} orang\n"
        f"📥 <b>Total Media Diunduh:</b> {total_dl} kali\n"
        f"⏱️ <b>Uptime Server:</b> {hours} jam {mins} menit\n\n"
        f"📁 <b>Penyimpanan Laptop (C:\\Downloader):</b>\n"
        f"• 🎵 Spotify   : <b>{sp_c} lagu</b> ({sp_mb} MB)\n"
        f"• ▶️ YouTube   : <b>{yt_c} file</b> ({yt_mb} MB)\n"
        f"• 🎬 TikTok    : <b>{tt_c} video</b> ({tt_mb} MB)\n"
        f"• 📸 Instagram : <b>{ig_c} media</b> ({ig_mb} MB)\n\n"
        f"💾 <b>Kapasitas Drive Windows C:</b>\n"
        f"• Sisa Ruang Bebas : <b>{free_gb} GB</b> free\n"
        f"• Terpakai         : {used_gb} GB\n\n"
        f"🔔 <b>Notifikasi Live Admin:</b> {'AKTIF 🟢' if alerts_on else 'NONAKTIF 🔴'}"
    )

# ==================== REMOTE PC CONTROLLER & CCTV ENGINE ====================

def capture_screenshot(out_path):
    """Mengambil tangkapan layar desktop (Windows & Linux X11)"""
    try:
        im = PIL.ImageGrab.grab()
        im.save(out_path, "JPEG", quality=85)
        return True
    except Exception as e:
        log(f"Error capture_screenshot: {e}")
        if not IS_WINDOWS:
            try:
                res = subprocess.run(["import", "-window", "root", out_path], check=False)
                return os.path.exists(out_path)
            except:
                pass
        return False

def _hidden_proc_kwargs():
    """Argumen subprocess agar jendela console tidak muncul di laptop (Windows)."""
    if IS_WINDOWS:
        return {"creationflags": 0x08000000}
    return {}

def capture_webcam(out_path):
    """Mengambil foto dari kamera webcam laptop diam-diam (Silent Sentinel)"""
    try:
        if IS_WINDOWS:
            cmd_cam = os.path.join(BASE_DIR, "bin", "CommandCam.exe")
            if os.path.exists(cmd_cam):
                subprocess.run([cmd_cam, "/filename", out_path, "/delay", "250"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, **_hidden_proc_kwargs())
            else:
                ffmpeg_bin = os.path.join(BASE_DIR, "bin", "ffmpeg.exe") if os.path.exists(os.path.join(BASE_DIR, "bin", "ffmpeg.exe")) else "ffmpeg"
                subprocess.run([ffmpeg_bin, "-f", "dshow", "-i", "video=Integrated Camera", "-vframes", "1", "-update", "1", out_path, "-y"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, **_hidden_proc_kwargs())
        else:
            dev = "/dev/video0" if os.path.exists("/dev/video0") else "/dev/video1"
            subprocess.run(["ffmpeg", "-f", "v4l2", "-i", dev, "-vframes", "1", "-update", "1", out_path, "-y"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        return os.path.exists(out_path) and os.path.getsize(out_path) > 1000
    except Exception as e:
        log(f"Error capture_webcam: {e}")
        return False

LIVE_PAGE_HTML = """<!doctype html>
<html lang="id"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CCTV Live</title>
<style>
 html,body{margin:0;height:100%;background:#000;color:#eee;font-family:system-ui,sans-serif}
 body{display:flex;flex-direction:column}
 header{padding:10px;text-align:center;font-size:16px;background:#111;letter-spacing:1px}
 #wrap{flex:1;display:flex;align-items:center;justify-content:center;min-height:0}
 img{max-width:100%;max-height:100%;display:block;transition:transform .15s}
 .bar{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;padding:8px 10px;background:#111}
 button,select{flex:1 1 40%;max-width:220px;padding:12px;border:0;border-radius:10px;background:#6b21a8;color:#fff;font-size:14px}
 select{background:#222;color:#eee}
 button:active{background:#7e22ce}
 .dot{color:#ef4444}
 #notice{min-height:20px;padding:4px;text-align:center;color:#c4b5fd;font-size:13px}
</style></head><body>
<header><span class="dot">&#9679;</span> LIVE CCTV</header>
<div id="wrap"><img id="v" src="/api/dashboard/live/cam" alt="stream"></div>
<div class="bar">
 <button data-source="cam" onclick="setSrc('/cam')">Kamera</button>
 <button data-source="screen" onclick="setSrc('/screen')">Layar</button>
 <button id="mbtn" onclick="toggleMirror()">Mirror: OFF</button>
 <button onclick="rotate()">Rotate</button>
</div>
<div class="bar">
 <select id="cam" onchange="setCam(this.value)"></select>
 <button onclick="snap()">&#128248; Jepret</button>
 <button onclick="window.open('/api/dashboard/live/history-page','_blank')">&#128337; History</button>
 <button onclick="location.reload()">Reload</button>
</div>
<div id="notice" aria-live="polite"></div>
<script>
var mirror=false, rot=0, cur='cam';
function setSrc(s){cur=s.indexOf('screen')>=0?'screen':'cam';var v=document.getElementById('v');v.src='/api/dashboard/live/'+cur+'?t='+Date.now();document.querySelectorAll('[data-source]').forEach(function(b){b.style.outline=b.dataset.source===cur?'2px solid #c084fc':'none';});}
function apply(){var v=document.getElementById('v');v.style.transform='scaleX('+(mirror?-1:1)+') rotate('+rot+'deg)';}
function toggleMirror(){mirror=!mirror;document.getElementById('mbtn').textContent='Mirror: '+(mirror?'ON':'OFF');apply();}
function rotate(){rot=(rot+90)%360;apply();}
function setCam(i){cur='cam';var v=document.getElementById('v');v.src='/api/dashboard/live/cam?device='+i+'&t='+Date.now();}
function snap(){var n=document.getElementById('notice');n.textContent='Menyimpan jepretan...';fetch('/api/dashboard/live/snapshot?src='+cur).then(function(r){return r.json();}).then(function(d){n.textContent=d.ok?(d.sentTelegram?'Jepretan tersimpan dan dikirim ke Telegram.':'Jepretan tersimpan, tetapi pengiriman Telegram gagal.'):'Gagal jepret: '+(d.error||'tidak ada frame');}).catch(function(){n.textContent='Gagal mengambil jepretan.';});}
var requestedSource=new URLSearchParams(location.search).get('source');
if(requestedSource==='screen')setSrc('/screen');
document.querySelector('[data-source="cam"]').style.outline=cur==='cam'?'2px solid #c084fc':'none';
fetch('/api/dashboard/live/cameras').then(function(r){return r.json();}).then(function(list){
  var s=document.getElementById('cam');
  list.forEach(function(n,i){var o=document.createElement('option');o.value=i;o.text=n;s.appendChild(o);});
}).catch(function(){});
apply();
</script>
</body></html>"""

HISTORY_PAGE_HTML = """<!doctype html>
<html lang="id"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>History CCTV</title>
<style>
 html,body{margin:0;background:#0b0b0f;color:#eee;font-family:system-ui,sans-serif}
 header{padding:12px;background:#111;text-align:center;font-size:17px}
 .wrap{padding:12px;max-width:900px;margin:0 auto}
 select,button{padding:10px;border-radius:8px;border:0;background:#6b21a8;color:#fff;font-size:14px}
 select{background:#222;color:#eee;width:100%;margin-bottom:10px}
 video{width:100%;background:#000;border-radius:10px;margin-bottom:10px}
 .chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px}
 .chip{padding:8px 10px;border-radius:8px;background:#1c1c26;color:#ddd;font-size:13px;cursor:pointer;border:1px solid #333}
 .chip.active{background:#6b21a8}
 .send{padding:8px 10px;border-radius:8px;background:#166534;color:#fff;font-size:13px;cursor:pointer;border:1px solid #22c55e;margin:0 0 8px 6px}
 .row{display:flex;align-items:center;flex-wrap:wrap;gap:4px;margin-bottom:6px}
 #notice{min-height:20px;color:#c4b5fd;font-size:13px;margin-top:8px}
 h3{margin:16px 0 8px;font-size:14px;color:#bbb;text-transform:uppercase;letter-spacing:1px}
 .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:8px}
 .grid img{width:100%;border-radius:8px;display:block}
 .empty{color:#777;font-size:13px;padding:10px 0}
 a{color:#c084fc}
</style></head><body>
<header>&#128247; History CCTV</header>
<div class="wrap">
 <select id="date" onchange="loadDate(this.value)"></select>
 <video id="p" controls playsinline></video>
 <h3>Rekaman</h3>
 <div class="chips" id="chips"></div>
 <h3>Jepretan</h3>
 <div class="grid" id="snaps"></div>
 <div id="notice" aria-live="polite"></div>
</div>
<script>
function fmtSize(n){return n>1048576?(n/1048576).toFixed(1)+' MB':Math.max(1,Math.round(n/1024))+' KB';}
function loadDates(){
 fetch('/api/dashboard/live/history-data').then(function(r){return r.json();}).then(function(d){
   var s=document.getElementById('date');
   if(!d.dates || !d.dates.length){s.innerHTML='<option>Tidak ada rekaman</option>';return;}
   d.dates.forEach(function(x){var o=document.createElement('option');o.value=x;o.text=x;s.appendChild(o);});
   var last=d.dates[d.dates.length-1]; s.value=last; loadDate(last);
 }).catch(function(){});
}
function loadDate(date){
 if(!date) return;
 fetch('/api/dashboard/live/history-data?date='+encodeURIComponent(date)).then(function(r){return r.json();}).then(function(d){
   var chips=document.getElementById('chips'); chips.innerHTML='';
   if(!d.record || !d.record.length){chips.innerHTML='<div class="empty">Belum ada rekaman di tanggal ini.</div>';}
   else d.record.forEach(function(it){
     var row=document.createElement('div'); row.className='row';
     var b=document.createElement('button'); b.className='chip';
     b.textContent=it.time+' ('+fmtSize(it.size)+')';
     b.onclick=function(){play(it.name,b);};
     var send=document.createElement('button'); send.className='send'; send.textContent='Kirim video ke Telegram';
     send.onclick=function(){sendToTelegram('record',it.name,send);};
     row.appendChild(b); row.appendChild(send); chips.appendChild(row);
   });
   var snaps=document.getElementById('snaps'); snaps.innerHTML='';
   if(!d.snapshots || !d.snapshots.length){snaps.innerHTML='<div class="empty">Belum ada jepretan.</div>';}
   else d.snapshots.forEach(function(it){
     var box=document.createElement('div');
     var a=document.createElement('a'); a.href='/api/dashboard/live/files/snapshot/'+it.name; a.target='_blank';
     var img=document.createElement('img'); img.src='/api/dashboard/live/files/snapshot/'+it.name; img.loading='lazy';
     a.appendChild(img); box.appendChild(a);
     var send=document.createElement('button'); send.className='send'; send.textContent='Kirim ke Telegram';
     send.onclick=function(){sendToTelegram('snapshot',it.name,send);};
     box.appendChild(send); snaps.appendChild(box);
   });
 }).catch(function(){});
}
function play(name,btn){
 var p=document.getElementById('p'); p.src='/api/dashboard/live/files/record/'+name; p.play();
 document.querySelectorAll('.chip').forEach(function(c){c.classList.remove('active');});
 if(btn) btn.classList.add('active');
}
function sendToTelegram(kind,name,button){
 var notice=document.getElementById('notice'); button.disabled=true; button.textContent='Mengirim...';
 fetch('/api/send-file',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:kind,name:name})})
 .then(function(r){return r.json();}).then(function(d){notice.textContent=d.ok?'File masuk ke chat Telegram.':(d.error||'Gagal mengirim file.');})
 .catch(function(){notice.textContent='Gagal mengirim file.';})
 .finally(function(){button.disabled=false;button.textContent=kind==='record'?'Kirim video ke Telegram':'Kirim ke Telegram';});
}
loadDates();
</script>
</body></html>"""

class _FrameHub:
    """Buffer frame JPEG terbaru yang dibagikan ke semua penonton."""
    def __init__(self):
        self.frame = None
        self.seq = 0
        self.cond = threading.Condition()
        self.stop = threading.Event()
        self.proc = None
        self.device = None

    def publish(self, jpg):
        with self.cond:
            self.frame = jpg
            self.seq += 1
            self.cond.notify_all()

    def wait(self, last_seq, timeout=15):
        with self.cond:
            if self.seq == last_seq:
                self.cond.wait(timeout)
            return self.seq, self.frame

    def close(self):
        self.stop.set()
        with self.cond:
            self.cond.notify_all()

class _MJPEGHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = urllib.parse.parse_qs(parsed.query)
        if path in ("/cam", "/screen"):
            if "text/html" in self.headers.get("Accept", ""):
                self.send_response(302)
                self.send_header("Location", "/app/device")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            self._serve_stream(path[1:], qs)
        elif path == "/api/dashboard/live":
            if not self._dashboard_authorized():
                return
            source = qs.get("source", ["cam"])[0]
            if source in ("cam", "screen"):
                _start_stream_source(source)
            self._serve_html(LIVE_PAGE_HTML)
        elif path in ("/api/dashboard/live/cam", "/api/dashboard/live/screen"):
            self._serve_stream(path.rsplit("/", 1)[-1], qs)
        elif path == "/api/dashboard/live/cameras":
            self._serve_cameras()
        elif path == "/api/dashboard/live/snapshot":
            self._serve_snapshot(qs)
        elif path == "/api/dashboard/live/history-page":
            if not self._dashboard_authorized():
                return
            self._serve_html(HISTORY_PAGE_HTML)
        elif path == "/api/dashboard/live/history-data":
            self._serve_history(qs)
        elif path.startswith("/api/dashboard/live/files/record/"):
            self._serve_file("record", path.rsplit("/", 1)[-1])
        elif path.startswith("/api/dashboard/live/files/snapshot/"):
            self._serve_file("snapshot", path.rsplit("/", 1)[-1])
        elif path in ("/", "/index.html"):
            self.send_response(302)
            self.send_header("Location", "/app/")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        elif path == "/history":
            if not self._dashboard_authorized():
                return
            self._serve_html(HISTORY_PAGE_HTML)
        elif path == "/app" or path.startswith("/app/"):
            self._serve_dashboard_static(path)
        elif path == "/api/dashboard/history":
            self._serve_dashboard_history()
        elif path == "/api/dashboard/status":
            self._serve_dashboard_status()
        elif path == "/api/dashboard/session":
            if self._dashboard_authorized():
                self._send_json({"ok": True, "authorized": True})
        elif path == "/api/dashboard/network":
            self._serve_dashboard_network()
        elif path == "/api/dashboard/users":
            self._serve_dashboard_users()
        elif path == "/api/dashboard/file":
            self._serve_dashboard_file(qs)
        elif path == "/api/dashboard/preview/status":
            self._dashboard_preview_status(qs)
        elif path == "/api/dashboard/preview/file":
            self._serve_dashboard_preview(qs)
        elif path == "/api/cameras":
            self._serve_cameras()
        elif path == "/api/history":
            self._serve_history(qs)
        elif path == "/snapshot":
            self._serve_snapshot(qs)
        elif path.startswith("/files/record/"):
            self._serve_file("record", path[len("/files/record/"):])
        elif path.startswith("/files/snapshot/"):
            self._serve_file("snapshot", path[len("/files/snapshot/"):])
        else:
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Not found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/dashboard/login":
            self._dashboard_login()
            return
        if parsed.path == "/api/dashboard/logout":
            self._dashboard_logout()
            return
        if parsed.path in ("/api/dashboard/download", "/api/dashboard/preview"):
            self._dashboard_preview_request()
            return
        if parsed.path == "/api/dashboard/delete":
            self._dashboard_delete_file()
            return
        if parsed.path != "/api/send-file":
            self.send_response(404)
            self.end_headers()
            return
        if not self._dashboard_authorized():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 2048:
                raise ValueError("Permintaan tidak valid.")
            request_data = json.loads(self.rfile.read(length).decode("utf-8"))
            kind = request_data.get("kind")
            name = os.path.basename(str(request_data.get("name", "")))
            if kind not in ("record", "snapshot") or not _CCTV_FILE_RE.fullmatch(name):
                raise ValueError("File CCTV tidak valid.")
            expected_ext = ".mp4" if kind == "record" else ".jpg"
            if not name.lower().endswith(expected_ext):
                raise ValueError("Jenis file tidak sesuai.")
            folder = _cctv_record_dir() if kind == "record" else _cctv_snap_dir()
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                self._send_json({"ok": False, "error": "File tidak ditemukan."}, 404)
                return
            ok, error = _send_cctv_file_to_telegram(path, kind, name, self.client_address[0])
            self._send_json({"ok": ok, "error": error})
        except ValueError as e:
            self._send_json({"ok": False, "error": str(e)}, 400)
        except Exception as e:
            log(f"Request kirim file CCTV gagal: {e}")
            self._send_json({"ok": False, "error": "Gagal mengirim file ke Telegram."}, 500)

    def _send_json(self, payload, status=200, headers=None):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _dashboard_login(self):
        if not DASHBOARD_PASSWORD:
            self._send_json({"ok": False, "error": "DASHBOARD_PASSWORD belum diatur di file .env."}, 503)
            return
        remote = self.client_address[0]
        now = time.time()
        attempts, started = _DASHBOARD_LOGIN_ATTEMPTS.get(remote, (0, now))
        if now - started > 300:
            attempts, started = 0, now
        if attempts >= 8:
            self._send_json({"ok": False, "error": "Terlalu banyak percobaan. Coba lagi beberapa menit."}, 429)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 2048:
                raise ValueError
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            supplied = str(payload.get("password", ""))
        except Exception:
            self._send_json({"ok": False, "error": "Permintaan masuk tidak valid."}, 400)
            return
        if not hmac.compare_digest(supplied.encode("utf-8"), DASHBOARD_PASSWORD.encode("utf-8")):
            _DASHBOARD_LOGIN_ATTEMPTS[remote] = (attempts + 1, started)
            self._send_json({"ok": False, "error": "Kata sandi tidak cocok."}, 401)
            return
        _DASHBOARD_LOGIN_ATTEMPTS.pop(remote, None)
        session = secrets.token_urlsafe(32)
        expires = now + 8 * 60 * 60
        _DASHBOARD_SESSIONS[session] = expires
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").lower() == "https" else ""
        cookie = f"DownloadTIRSession={session}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800{secure}"
        self._send_json({"ok": True}, headers={"Set-Cookie": cookie})

    def _dashboard_logout(self):
        cookies = http.cookies.SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
            session = cookies.get("DownloadTIRSession")
            if session:
                _DASHBOARD_SESSIONS.pop(session.value, None)
        except Exception:
            pass
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").lower() == "https" else ""
        cookie = f"DownloadTIRSession=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0{secure}"
        self._send_json({"ok": True}, headers={"Set-Cookie": cookie})

    def _dashboard_preview_request(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 4096:
                raise ValueError("Permintaan tautan tidak valid.")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            url = str(payload.get("url", "")).strip()
            mode = str(payload.get("mode", "video")).lower()
            parsed = urllib.parse.urlparse(url)
            host = (parsed.hostname or "").lower().removeprefix("www.")
            supported_hosts = ("spotify.com", "spotify.link", "youtube.com", "youtu.be", "tiktok.com", "instagram.com", "instagr.am", "threads.net", "threads.com", "x.com", "twitter.com", "whatsapp.com", "wa.me")
            supported = any(host == domain or host.endswith("." + domain) for domain in supported_hosts)
            if parsed.scheme != "https" or not supported:
                raise ValueError("Gunakan tautan HTTPS dari platform yang didukung.")
            if mode not in ("audio", "video"):
                raise ValueError("Pilih audio atau video.")
            remote = self.client_address[0]
            now = time.time()
            with _PUBLIC_PREVIEW_RATE_LOCK:
                requests_for_ip = [stamp for stamp in _PUBLIC_PREVIEW_REQUESTS.get(remote, []) if now - stamp < 900]
                if len(requests_for_ip) >= 12:
                    self._send_json({"ok": False, "error": "Terlalu banyak permintaan dari jaringan ini. Coba lagi 15 menit lagi."}, 429)
                    return
                requests_for_ip.append(now)
                _PUBLIC_PREVIEW_REQUESTS[remote] = requests_for_ip
            preview_id = secrets.token_urlsafe(32)
            job_dir = os.path.join(_DASHBOARD_PREVIEW_DIR, preview_id)
            os.makedirs(job_dir, exist_ok=False)
            with _DASHBOARD_PREVIEW_LOCK:
                _DASHBOARD_PREVIEWS[preview_id] = {"status": "processing", "path": "", "filename": "", "mode": mode, "created": now, "error": "", "url": url, "delivered": False}
            threading.Thread(target=_prepare_dashboard_preview, args=(preview_id, url, mode, job_dir), name="dashboard-preview", daemon=True).start()
            self._send_json({"ok": True, "id": preview_id}, 202)
        except (ValueError, json.JSONDecodeError) as error:
            self._send_json({"ok": False, "error": str(error)}, 400)
        except Exception as error:
            log(f"Permintaan unduhan dashboard gagal: {error}")
            self._send_json({"ok": False, "error": "Gagal menambahkan unduhan ke antrean."}, 500)

    def _dashboard_preview_status(self, qs):
        preview_id = qs.get("id", [""])[0]
        with _DASHBOARD_PREVIEW_LOCK:
            job = _DASHBOARD_PREVIEWS.get(preview_id)
            data = dict(job) if job else None
        if not data or time.time() - data["created"] > 3 * 3600:
            self._send_json({"ok": False, "error": "Pratinjau sudah kedaluwarsa. Buat ulang dari tautan."}, 404)
            return
        if data["status"] == "ready":
            files = data.get("paths") or [data.get("path", "")]
            files = [path for path in files if path and os.path.isfile(path)][:PLAYLIST_MAX_ITEMS]
            file_items = [{
                "filename": os.path.basename(path),
                "media_type": data.get("media_type", data["mode"]),
                "size": os.path.getsize(path),
                "preview_url": f"/api/dashboard/preview/file?id={urllib.parse.quote(preview_id)}&index={index}&inline=1",
                "download_url": f"/api/dashboard/preview/file?id={urllib.parse.quote(preview_id)}&index={index}",
            } for index, path in enumerate(files)]
            first = file_items[0] if file_items else {}
            self._send_json({"ok": True, "status": "ready", "filename": data["filename"], "mode": data["mode"], "media_type": data.get("media_type", data["mode"]), "preview_url": first.get("preview_url", ""), "download_url": first.get("download_url", ""), "files": file_items})
        elif data["status"] == "error":
            self._send_json({"ok": True, "status": "error", "error": data["error"]})
        else:
            self._send_json({"ok": True, "status": "processing"})

    def _serve_dashboard_preview(self, qs):
        preview_id = qs.get("id", [""])[0]
        with _DASHBOARD_PREVIEW_LOCK:
            job = dict(_DASHBOARD_PREVIEWS.get(preview_id) or {})
        paths = job.get("paths") or [job.get("path", "")]
        try:
            file_index = int(qs.get("index", ["0"])[0])
        except (TypeError, ValueError):
            file_index = 0
        path = os.path.realpath(paths[file_index]) if job.get("status") == "ready" and 0 <= file_index < len(paths) else ""
        root = os.path.realpath(os.path.join(_DASHBOARD_PREVIEW_DIR, preview_id))
        try:
            if not path or os.path.commonpath((root, path)) != root or not os.path.isfile(path):
                raise ValueError
            size = os.path.getsize(path)
            media = open(path, "rb")
        except (OSError, ValueError):
            self._send_json({"ok": False, "error": "File pratinjau tidak ditemukan."}, 404)
            return
        inline = qs.get("inline", [""])[0] == "1"
        if not inline:
            try:
                self._persist_public_preview(job, path, file_index)
            except OSError as error:
                log(f"Hasil publik gagal ditambahkan ke Koleksi: {error}")
        try:
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(size))
            disposition = "inline" if inline else "attachment"
            self.send_header("Content-Disposition", f"{disposition}; filename*=UTF-8''{urllib.parse.quote(os.path.basename(path))}")
            self.send_header("Cache-Control", "private, no-store")
            self.end_headers()
            with media:
                shutil.copyfileobj(media, self.wfile)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            media.close()

    def _persist_public_preview(self, job, path, file_index=0):
        with _DASHBOARD_PREVIEW_LOCK:
            current = _DASHBOARD_PREVIEWS.get(os.path.basename(os.path.dirname(path)))
            if not current:
                return
            delivered = current.setdefault("delivered_indices", set())
            persisting = current.setdefault("persisting_indices", set())
            if file_index in delivered or file_index in persisting:
                return
            persisting.add(file_index)
        host = (urllib.parse.urlparse(job.get("url", "")).hostname or "").lower().removeprefix("www.")
        platform = next((name for domains, name in ((("spotify.com", "spotify.link"), "Spotify"), (("youtube.com", "youtu.be"), "YouTube"), (("tiktok.com",), "TikTok"), (("instagram.com", "instagr.am"), "Instagram"), (("threads.net", "threads.com"), "Threads"), (("x.com", "twitter.com"), "X"), (("whatsapp.com", "wa.me"), "WhatsApp")) if any(host == domain or host.endswith("." + domain) for domain in domains)), "YouTube")
        extension = os.path.splitext(path)[1].lower()
        media_type = "Audio" if extension in {".mp3", ".m4a", ".aac", ".wav", ".ogg"} else "Pictures" if extension in {".jpg", ".jpeg", ".png", ".webp"} else "Video"
        folder = get_media_dir(media_type, platform)
        stem, suffix = os.path.splitext(os.path.basename(path))
        target = os.path.join(folder, os.path.basename(path))
        counter = 1
        while os.path.exists(target):
            target = os.path.join(folder, f"{stem} ({counter}){suffix}")
            counter += 1
        try:
            temporary = target + ".paneltmp"
            shutil.copy2(path, temporary)
            os.replace(temporary, target)
        except OSError:
            with _DASHBOARD_PREVIEW_LOCK:
                current.setdefault("persisting_indices", set()).discard(file_index)
            raise
        with _DASHBOARD_PREVIEW_LOCK:
            current.setdefault("delivered_indices", set()).add(file_index)
            current.setdefault("persisting_indices", set()).discard(file_index)
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _STATS_LOCK:
            stats = load_stats()
            stats["downloads"] = stats.get("downloads", 0) + 1
            history = stats.setdefault("download_history", [])
            history.append({"user_id": "public-web", "username": "Pengguna web (tanpa login)", "action": f"Unduh web · {platform}", "detail": os.path.basename(target), "time": now_str})
            stats["download_history"] = history
            save_stats(stats)

    def _dashboard_authorized(self):
        if not DASHBOARD_PASSWORD:
            self._send_json({"ok": False, "error": "DASHBOARD_PASSWORD belum diatur di file .env."}, 503)
            return False
        cookies = http.cookies.SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
            morsel = cookies.get("DownloadTIRSession")
            expires = _DASHBOARD_SESSIONS.get(morsel.value) if morsel else None
        except Exception:
            expires = None
        if not expires or expires < time.time():
            self._send_json({"ok": False, "error": "Sesi habis. Masuk lagi untuk melihat koleksi."}, 401)
            return False
        return True

    def _serve_dashboard_history(self):
        if not self._dashboard_authorized():
            return
        _start_legacy_drive_migration()
        roots = [
            ("Audio/Spotify", "Audio", "Spotify", get_media_dir("Audio", "Spotify")),
            ("Audio/YouTube", "Audio", "YouTube", get_media_dir("Audio", "YouTube")),
            ("Video/YouTube", "Video", "YouTube", get_media_dir("Video", "YouTube")),
            ("Video/TikTok", "Video", "TikTok", get_media_dir("Video", "TikTok")),
            ("Video/Instagram", "Video", "Instagram", get_media_dir("Video", "Instagram")),
            ("Video/WhatsApp", "Video", "WhatsApp", get_media_dir("Video", "WhatsApp")),
            ("Video/Threads", "Video", "Threads", get_media_dir("Video", "Threads")),
            ("Video/X", "Video", "X", get_media_dir("Video", "X")),
            *[(f"Pictures/{platform}", "Pictures", platform, get_media_dir("Pictures", platform)) for platform in ("Instagram", "TikTok", "YouTube", "WhatsApp", "Threads", "X")],
            # Read files saved by older versions from their original flat folders.
            *[(name, "Legacy", name, get_save_dir(name)) for name in ("Spotify", "YouTube", "TikTok", "Instagram", "WhatsApp")],
        ]
        extensions = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".mp4", ".mkv", ".webm", ".mov", ".avi", ".jpg", ".jpeg", ".png", ".webp"}
        items = []
        seen_items = set()
        for root_key, media_type, platform, source_folder in roots:
            folder = os.path.realpath(source_folder)
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for filename in files:
                    if os.path.splitext(filename)[1].lower() not in extensions:
                        continue
                    full = os.path.realpath(os.path.join(root, filename))
                    try:
                        if os.path.commonpath((folder, full)) != folder:
                            continue
                        stat = os.stat(full)
                        if not os.path.isfile(full) or stat.st_size <= 0:
                            continue
                        relative = os.path.relpath(full, folder).replace(os.sep, "/")
                        identity = (platform.casefold(), relative.casefold(), stat.st_size, int(stat.st_mtime))
                        if identity in seen_items:
                            continue
                        seen_items.add(identity)
                        items.append({
                            "name": filename,
                            "category": platform,
                            "storage_category": f"Legacy:{platform}" if media_type == "Legacy" else root_key,
                            "relative_path": relative,
                            "media_type": media_type if media_type != "Legacy" else ("Audio" if os.path.splitext(filename)[1].lower() in {".mp3", ".m4a", ".aac", ".wav", ".ogg"} else "Pictures" if os.path.splitext(filename)[1].lower() in {".jpg", ".jpeg", ".png", ".webp"} else "Video"),
                            "storage": "Google Drive" if _drive_sync_available() else "Laptop",
                            "size": stat.st_size,
                            "modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                            "download_url": "/api/dashboard/file?" + urllib.parse.urlencode({"category": root_key, "name": relative}),
                        })
                    except (OSError, ValueError):
                        continue
        items.sort(key=lambda item: item["modified"], reverse=True)
        stats = load_stats()
        download_history = []
        for event in reversed(stats.get("download_history", [])):
            clean_event = dict(event)
            if clean_event.get("username") == "panel" and clean_event.get("action") == "Unduhan panel":
                clean_event["username"] = "Pengguna web"
                clean_event["action"] = "Unduhan web (riwayat versi lama)"
            download_history.append(clean_event)
        self._send_json({"ok": True, "items": items, "total": len(items), "history": download_history, "storage": {"drive_configured": bool(os.environ.get("GOOGLE_DRIVE_ROOT", "").strip()), "drive_online": _drive_sync_available()}})

    def _dashboard_delete_file(self):
        if not self._dashboard_authorized():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 4096:
                raise ValueError("Permintaan hapus tidak valid.")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            category = str(payload.get("category", ""))
            relative = str(payload.get("name", "")).replace("\\", "/")
            roots = {
                "Audio/Spotify": get_media_dir("Audio", "Spotify"),
                "Audio/YouTube": get_media_dir("Audio", "YouTube"),
                "Video/YouTube": get_media_dir("Video", "YouTube"),
                "Video/TikTok": get_media_dir("Video", "TikTok"),
                "Video/Instagram": get_media_dir("Video", "Instagram"),
                "Video/WhatsApp": get_media_dir("Video", "WhatsApp"),
                "Video/Threads": get_media_dir("Video", "Threads"),
                "Video/X": get_media_dir("Video", "X"),
                "Pictures/Instagram": get_media_dir("Pictures", "Instagram"),
                **{f"Pictures/{platform}": get_media_dir("Pictures", platform) for platform in ("TikTok", "YouTube", "WhatsApp", "Threads", "X")},
                **{f"Legacy:{name}": get_save_dir(name) for name in ("Spotify", "YouTube", "TikTok", "Instagram", "WhatsApp")},
            }
            if category.startswith("Legacy:"):
                legacy_name = category.split(":", 1)[1]
                category = f"Legacy:{legacy_name}" if legacy_name in ("Spotify", "YouTube", "TikTok", "Instagram", "WhatsApp") else ""
            if category not in roots:
                raise ValueError("Kategori file tidak valid.")
            root = os.path.realpath(roots[category])
            path = os.path.realpath(os.path.join(root, relative))
            allowed = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".mp4", ".mkv", ".webm", ".mov", ".avi", ".jpg", ".jpeg", ".png", ".webp"}
            if not root or not relative or os.path.commonpath((root, path)) != root or os.path.splitext(path)[1].lower() not in allowed or not os.path.isfile(path):
                raise ValueError("File tidak ditemukan atau tidak bisa dihapus.")
            os.remove(path)
            self._send_json({"ok": True})
        except (ValueError, json.JSONDecodeError) as error:
            self._send_json({"ok": False, "error": str(error)}, 400)
        except OSError as error:
            log(f"Gagal menghapus media dari koleksi: {error}")
            self._send_json({"ok": False, "error": "File tidak bisa dihapus. Mungkin sedang dipakai atau Drive belum siap."}, 409)

    def _serve_dashboard_status(self):
        if not self._dashboard_authorized():
            return
        # A successful response comes from the bot's live HTTP server itself.
        storage = {}
        for platform in ("Spotify", "YouTube", "TikTok", "Instagram", "WhatsApp", "Threads", "X"):
            count, size = get_platform_media_stats(platform)
            storage[platform] = {"count": count, "size_mb": size}
        target = r"C:\\" if IS_WINDOWS else "/"
        try:
            free_gb = round(shutil.disk_usage(target).free / (1024 ** 3), 1)
        except OSError:
            free_gb = None
        stats = load_stats()
        battery = "Tidak terdeteksi"
        network = "Terhubung ke bot"
        if IS_WINDOWS:
            try:
                class _PowerStatus(ctypes.Structure):
                    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte), ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte), ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
                power = _PowerStatus()
                if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)):
                    percent = power.BatteryLifePercent
                    if percent != 255:
                        battery = f"{percent}% · {'Sedang dicas' if power.ACLineStatus == 1 else 'Menggunakan baterai'}"
            except Exception:
                pass
        self._send_json({"online": True, "bot": True, "downloads": stats.get("downloads", 0), "free_gb": free_gb, "battery": battery, "network": network, "storage": storage, "drive_online": _drive_sync_available()})

    def _serve_dashboard_network(self):
        if not self._dashboard_authorized():
            return
        try:
            self._send_json({"ok": True, **get_dashboard_network_info()})
        except Exception as error:
            log(f"Gagal membaca informasi jaringan dashboard: {error}")
            self._send_json({"ok": False, "error": "Informasi jaringan laptop gagal dibaca."}, 500)

    def _serve_dashboard_users(self):
        if not self._dashboard_authorized():
            return
        stats = load_stats()
        users = []
        for user_id, data in stats.get("users", {}).items():
            users.append({
                "id": str(user_id),
                "username": str(data.get("username") or ""),
                "first_seen": str(data.get("first_seen") or ""),
                "last_seen": str(data.get("last_seen") or ""),
                "downloads": int(data.get("downloads", 0) or 0),
            })
        users.sort(key=lambda user: user["last_seen"], reverse=True)
        history = []
        for event in stats.get("download_history", []):
            clean_event = dict(event)
            if clean_event.get("username") == "panel" and clean_event.get("action") == "Unduhan panel":
                clean_event["username"] = "Pengguna web"
                clean_event["action"] = "Unduhan web (riwayat versi lama)"
            history.append(clean_event)
        self._send_json({
            "ok": True,
            "downloads": int(stats.get("downloads", 0) or 0),
            "users": users,
            "history": list(reversed(history)),
            "history_limit": None,
            "history_started": history[0].get("time", "") if history else "",
        })

    def _serve_dashboard_file(self, qs):
        if not self._dashboard_authorized():
            return
        category = qs.get("category", [""])[0]
        relative = qs.get("name", [""])[0].replace("\\", "/")
        root_map = {
            "Audio/Spotify": get_media_dir("Audio", "Spotify"),
            "Audio/YouTube": get_media_dir("Audio", "YouTube"),
            "Video/YouTube": get_media_dir("Video", "YouTube"),
            "Video/TikTok": get_media_dir("Video", "TikTok"),
            "Video/Instagram": get_media_dir("Video", "Instagram"),
            "Video/WhatsApp": get_media_dir("Video", "WhatsApp"),
            "Video/Threads": get_media_dir("Video", "Threads"),
            "Video/X": get_media_dir("Video", "X"),
            **{f"Pictures/{platform}": get_media_dir("Pictures", platform) for platform in ("Instagram", "TikTok", "YouTube", "WhatsApp", "Threads", "X")},
            **{name: get_save_dir(name) for name in ("Spotify", "YouTube", "TikTok", "Instagram", "WhatsApp")},
        }
        if category not in root_map or not relative:
            self._send_json({"ok": False, "error": "File tidak valid."}, 400)
            return
        folder = os.path.realpath(root_map[category])
        path = os.path.realpath(os.path.join(folder, relative))
        allowed = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".mp4", ".mkv", ".webm", ".mov", ".avi", ".jpg", ".jpeg", ".png", ".webp"}
        try:
            if os.path.commonpath((folder, path)) != folder or os.path.splitext(path)[1].lower() not in allowed or not os.path.isfile(path):
                raise ValueError
            size = os.path.getsize(path)
            filename = urllib.parse.quote(os.path.basename(path))
            media = open(path, "rb")
        except (OSError, ValueError):
            self._send_json({"ok": False, "error": "File tidak ditemukan."}, 404)
            return
        try:
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{filename}")
            self.send_header("Cache-Control", "private, no-store")
            self.end_headers()
            with media:
                shutil.copyfileobj(media, self.wfile)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            media.close()

    def _serve_html(self, page):
        body = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_dashboard_static(self, url_path):
        root = os.path.realpath(os.path.join(BASE_DIR, "dashboard-ui", "vite-version", "dist"))
        if not os.path.isdir(root):
            self.send_error(503, "Dashboard belum dibangun")
            return
        relative = "index.html" if url_path in ("/app", "/app/") else urllib.parse.unquote(url_path[len("/app/"):])
        target = os.path.realpath(os.path.join(root, relative.replace("/", os.sep)))
        try:
            if os.path.commonpath((root, target)) != root:
                raise ValueError
            if not os.path.isfile(target):
                # Client-side app routes (for example /app/library) share the SPA shell.
                if "." in os.path.basename(relative):
                    raise FileNotFoundError
                target = os.path.join(root, "index.html")
            with open(target, "rb") as page:
                body = page.read()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(target)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache" if target.endswith("index.html") else "public, max-age=31536000, immutable")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
        except (OSError, ValueError):
            self.send_error(404, "File dashboard tidak ditemukan")

    def _serve_cameras(self):
        if not self._dashboard_authorized():
            return
        try:
            names = _list_camera_names()
        except Exception:
            names = []
        body = json.dumps(names).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_history(self, qs):
        if not self._dashboard_authorized():
            return
        date = qs.get("date", [None])[0]
        if date:
            payload = {
                "date": date,
                "record": _list_cctv_files("record", date),
                "snapshots": _list_cctv_files("snapshot", date),
            }
        else:
            payload = {"dates": _cctv_dates()}
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_snapshot(self, qs):
        if not self._dashboard_authorized():
            return
        source = qs.get("src", ["cam"])[0]
        if source not in ("cam", "screen"):
            source = "cam"
        hub = STREAM_HUBS.get(source)
        frame = hub.frame if hub else None
        if not frame:
            tmp = os.path.join(DOWNLOADS_DIR, f"snap_{int(time.time() * 1000)}.jpg")
            ok = capture_screenshot(tmp) if source == "screen" else capture_webcam(tmp)
            if ok:
                try:
                    with open(tmp, "rb") as f:
                        frame = f.read()
                except:
                    frame = None
            try:
                os.remove(tmp)
            except:
                pass
        if not frame:
            body = json.dumps({"ok": False, "error": "tidak ada frame"}).encode()
            self.send_response(503)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        name = _save_snapshot(source, frame)
        path = os.path.join(_cctv_snap_dir(), name)
        sent, send_error = _send_cctv_file_to_telegram(path, "snapshot", name, self.client_address[0])
        body = json.dumps({
            "ok": True, "name": name, "url": f"/files/snapshot/{name}",
            "sentTelegram": sent, "sendError": send_error,
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, kind, name):
        if not self._dashboard_authorized():
            return
        name = os.path.basename(name)
        folder = _cctv_record_dir() if kind == "record" else _cctv_snap_dir()
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"File not found")
            return
        ctype = "video/mp4" if name.lower().endswith(".mp4") else "image/jpeg"
        size = os.path.getsize(path)
        range_header = self.headers.get("Range")
        start, end = 0, size - 1
        status = 200
        if range_header and range_header.startswith("bytes="):
            try:
                spec = range_header[6:]
                s, _, e = spec.partition("-")
                start = int(s) if s else 0
                end = int(e) if e else size - 1
                if start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                end = min(end, size - 1)
                status = 206
            except Exception:
                start, end, status = 0, size - 1, 200
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(path, "rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def _serve_stream(self, source, qs=None):
        if not self._dashboard_authorized():
            return
        qs = qs or {}
        if source == "cam":
            try:
                dev_idx = int(qs.get("device", ["-1"])[0])
            except Exception:
                dev_idx = -1
            if dev_idx >= 0:
                names = _list_camera_names()
                if dev_idx < len(names):
                    hub_now = STREAM_HUBS.get("cam")
                    if hub_now is None or hub_now.device != names[dev_idx]:
                        _start_stream_source("cam", device=names[dev_idx])
        hub = STREAM_HUBS.get(source)
        if not hub:
            self.send_response(503)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Stream belum aktif. Jalankan /live kamera dari bot.")
            return
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.end_headers()
        last = -1
        try:
            while not hub.stop.is_set():
                seq, frame = hub.wait(last, timeout=15)
                if frame is None or seq == last:
                    continue
                last = seq
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(frame)).encode() + b"\r\n\r\n")
                self.wfile.write(frame)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

_CAMERA_NAME_CACHE = {"name": None}

def _list_camera_names():
    ffmpeg_bin = os.path.join(BASE_DIR, "bin", "ffmpeg.exe") if IS_WINDOWS and os.path.exists(os.path.join(BASE_DIR, "bin", "ffmpeg.exe")) else "ffmpeg"
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            timeout=15, **_hidden_proc_kwargs()
        )
        return re.findall(r'"([^"]+)"\s*\(video\)', res.stdout)
    except Exception as e:
        log(f"Gagal enumerasi kamera: {e}")
        return []

def _detect_camera_name():
    if _CAMERA_NAME_CACHE["name"]:
        return _CAMERA_NAME_CACHE["name"]
    names = _list_camera_names()
    preferred = ["PC Camera", "Integrated Camera", "USB Video Device", "HD Webcam"]
    chosen = None
    for p in preferred:
        for n in names:
            if p.lower() in n.lower():
                chosen = n
                break
        if chosen:
            break
    if not chosen and names:
        chosen = names[0]
    _CAMERA_NAME_CACHE["name"] = chosen or "Integrated Camera"
    log(f"Kamera terdeteksi: {_CAMERA_NAME_CACHE['name']} (semua: {names})")
    return _CAMERA_NAME_CACHE["name"]

def _cctv_record_dir():
    path = os.path.join(get_save_dir("CCTV"), "record")
    os.makedirs(path, exist_ok=True)
    return path

def _cctv_snap_dir():
    path = os.path.join(get_save_dir("CCTV"), "snapshots")
    os.makedirs(path, exist_ok=True)
    return path

def _cctv_cleanup():
    cutoff = time.time() - CCTV_RETENTION_DAYS * 86400
    for folder in (_cctv_record_dir(), _cctv_snap_dir()):
        try:
            for f in os.listdir(folder):
                p = os.path.join(folder, f)
                try:
                    if os.path.isfile(p) and os.path.getmtime(p) < cutoff:
                        os.remove(p)
                except:
                    pass
        except:
            pass
    try:
        for f in os.listdir(_cctv_record_dir()):
            p = os.path.join(_cctv_record_dir(), f)
            try:
                if os.path.getsize(p) < 10240 and (time.time() - os.path.getmtime(p)) > 600:
                    os.remove(p)
            except:
                pass
    except:
        pass

_CCTV_FILE_RE = re.compile(r"^(cam|screen)_(\d{4}-\d{2}-\d{2})_(\d{2})-(\d{2})-(\d{2})(?:-\d{1,3})?\.(mp4|jpg)$")

def _list_cctv_files(kind, date=None):
    folder = _cctv_record_dir() if kind == "record" else _cctv_snap_dir()
    ext = ".mp4" if kind == "record" else ".jpg"
    items = []
    try:
        for f in os.listdir(folder):
            m = _CCTV_FILE_RE.match(f)
            if not m or not f.endswith(ext):
                continue
            if date and m.group(2) != date:
                continue
            try:
                size = os.path.getsize(os.path.join(folder, f))
            except:
                size = 0
            if kind == "record" and size < 10240:
                continue
            items.append({
                "name": f,
                "source": m.group(1),
                "date": m.group(2),
                "time": f"{m.group(3)}:{m.group(4)}:{m.group(5)}",
                "size": size,
            })
    except Exception as e:
        log(f"List CCTV error: {e}")
    items.sort(key=lambda x: (x["date"], x["time"]))
    return items

def _cctv_dates():
    dates = set()
    for kind in ("record", "snapshot"):
        for it in _list_cctv_files(kind):
            dates.add(it["date"])
    return sorted(dates)

def _save_snapshot(source, frame_bytes):
    folder = _cctv_snap_dir()
    stamp = datetime.datetime.now()
    name = f"{source}_{stamp.strftime('%Y-%m-%d_%H-%M-%S')}.jpg"
    path = os.path.join(folder, name)
    if os.path.exists(path):
        name = f"{source}_{stamp.strftime('%Y-%m-%d_%H-%M-%S')}-{int(stamp.timestamp() * 1000) % 1000:03d}.jpg"
        path = os.path.join(folder, name)
    with open(path, "wb") as f:
        f.write(frame_bytes)
    return name

def _send_cctv_file_to_telegram(path, kind, name, requester):
    if not ADMIN_ID or not str(ADMIN_ID).isdigit():
        return False, "ID chat Telegram admin belum valid."
    try:
        size = os.path.getsize(path)
    except OSError:
        return False, "File CCTV tidak ditemukan."
    if size > CCTV_TELEGRAM_MAX_FILE_BYTES:
        return False, "File lebih besar dari batas kirim Telegram (49 MB)."

    now = time.time()
    with _CCTV_TELEGRAM_SEND_LOCK:
        previous = _CCTV_TELEGRAM_SEND_LAST.get(requester, 0)
        if now - previous < CCTV_TELEGRAM_SEND_COOLDOWN:
            return False, "Tunggu sebentar sebelum mengirim file berikutnya."
        _CCTV_TELEGRAM_SEND_LAST[requester] = now

    try:
        with open(path, "rb") as media:
            if kind == "record":
                bot.send_video(
                    chat_id=int(ADMIN_ID), video=media,
                    caption=f"🎥 Rekaman CCTV · {name}",
                    supports_streaming=True, timeout=300,
                )
            elif size <= 9 * 1024 * 1024:
                bot.send_photo(
                    chat_id=int(ADMIN_ID), photo=media,
                    caption=f"📸 Jepretan CCTV · {name}", timeout=300,
                )
            else:
                bot.send_document(
                    chat_id=int(ADMIN_ID), document=media,
                    caption=f"📸 Jepretan CCTV · {name}", timeout=300,
                )
        return True, None
    except Exception as e:
        log(f"Gagal kirim file CCTV ke Telegram ({name}): {e}")
        return False, "Telegram gagal menerima file. Coba lagi sebentar."

def _ffmpeg_stream_cmd(source, device=None, record=True):
    ffmpeg_bin = os.path.join(BASE_DIR, "bin", "ffmpeg.exe") if IS_WINDOWS and os.path.exists(os.path.join(BASE_DIR, "bin", "ffmpeg.exe")) else "ffmpeg"
    if source == "screen":
        if IS_WINDOWS:
            inp = ["-f", "gdigrab", "-framerate", "15", "-i", "desktop"]
        else:
            inp = ["-f", "x11grab", "-framerate", "15", "-i", os.environ.get("DISPLAY", ":0")]
        scale = "scale=1280:-2"
    elif IS_WINDOWS:
        inp = ["-f", "dshow", "-rtbufsize", "256M", "-framerate", "15", "-i", f"video={device or _detect_camera_name()}"]
        scale = "scale=640:-2"
    else:
        dev = "/dev/video0" if os.path.exists("/dev/video0") else "/dev/video1"
        inp = ["-f", "v4l2", "-framerate", "15", "-i", dev]
        scale = "scale=640:-2"

    cmd = [ffmpeg_bin] + inp + [
        "-map", "0:v", "-vf", scale, "-f", "mjpeg", "-q:v", "6", "-r", "15", "-an", "-"
    ]

    if record:
        rec_dir = _cctv_record_dir()
        out = os.path.join(rec_dir, f"{source}_%Y-%m-%d_%H-%M-%S.mp4")
        gop = max(5, 5 * CCTV_SEGMENT_SECONDS)
        cmd += [
            "-map", "0:v", "-vf", scale, "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
            "-r", "5", "-g", str(gop), "-keyint_min", str(gop), "-sc_threshold", "0",
            "-an", "-f", "segment", "-segment_time", str(CCTV_SEGMENT_SECONDS),
            "-reset_timestamps", "1",
            "-segment_format_options", "movflags=+frag_keyframe+empty_moov+default_base_moof",
            "-strftime", "1", out
        ]
    return cmd

def _stream_producer_worker(source, hub, device=None):
    cmd = _ffmpeg_stream_cmd(source, device=device)
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
            **_hidden_proc_kwargs()
        )
    except Exception as e:
        log(f"Stream producer gagal start ({source}): {e}")
        return
    hub.proc = proc
    buf = b""
    try:
        while not hub.stop.is_set():
            chunk = proc.stdout.read(16384)
            if not chunk:
                break
            buf += chunk
            while True:
                start = buf.find(b"\xff\xd8")
                if start == -1:
                    buf = b""
                    break
                end = buf.find(b"\xff\xd9", start + 2)
                if end == -1:
                    if start > 0:
                        buf = buf[start:]
                    break
                jpg = buf[start:end + 2]
                buf = buf[end + 2:]
                if len(jpg) > 1000:
                    hub.publish(jpg)
    except Exception as e:
        log(f"Stream producer error ({source}): {e}")
    finally:
        try:
            proc.stdin.write(b"q")
            proc.stdin.flush()
            proc.stdin.close()
        except:
            pass
        try:
            proc.wait(timeout=8)
        except:
            try:
                proc.terminate()
            except:
                pass
            try:
                proc.wait(timeout=3)
            except:
                pass

def _try_open_firewall():
    if not IS_WINDOWS:
        return
    try:
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "add", "rule", "name=TelegramCCTV",
             "dir=in", "action=allow", "protocol=TCP", f"localport={STREAM_PORT}", "profile=private"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=6,
            **_hidden_proc_kwargs()
        )
    except:
        pass

def _ensure_stream_server():
    global STREAM_SERVER
    if STREAM_SERVER is not None:
        return True
    _try_open_firewall()
    try:
        httpd = http.server.ThreadingHTTPServer(("0.0.0.0", STREAM_PORT), _MJPEGHandler)
        httpd.daemon_threads = True
        STREAM_SERVER = httpd
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        log(f"Stream server CCTV aktif di port {STREAM_PORT}")
        return True
    except Exception as e:
        log(f"Gagal start stream server: {e}")
        return False

def _start_stream_source(source, device=None):
    if not _ensure_stream_server():
        return False
    _cctv_cleanup()
    hub = STREAM_HUBS.get(source)
    if hub and hub.proc and hub.proc.poll() is None:
        if source != "cam" or device is None or hub.device == device:
            return True
    if hub:
        hub.close()
        for _ in range(40):
            if hub.proc is None or hub.proc.poll() is not None:
                break
            time.sleep(0.1)
    if source == "cam":
        device = device or _detect_camera_name()
    new_hub = _FrameHub()
    new_hub.device = device
    STREAM_HUBS[source] = new_hub
    threading.Thread(target=_stream_producer_worker, args=(source, new_hub, device), daemon=True).start()
    return True

def _get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def get_dashboard_network_info():
    """Read local adapter details for the authenticated admin panel."""
    details = {"connection_type": "Tidak terdeteksi", "network_name": "-", "local_ip": _get_lan_ip(), "signal": "-", "receive_mbps": "-", "transmit_mbps": "-", "adapter_speed": "-", "speed_note": "Kecepatan link adapter; bukan hasil speed test internet."}
    if details["local_ip"] == "127.0.0.1":
        details["local_ip"] = "Tidak tersedia"
    if IS_WINDOWS:
        try:
            res = subprocess.run(["netsh", "wlan", "show", "interfaces"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=4, **_hidden_proc_kwargs())
            output = res.stdout or ""
            ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", output, re.MULTILINE)
            state = re.search(r"^\s*State\s*:\s*(.+)$", output, re.MULTILINE)
            signal = re.search(r"^\s*Signal\s*:\s*(.+)$", output, re.MULTILINE)
            receive = re.search(r"^\s*Receive rate \(Mbps\)\s*:\s*(.+)$", output, re.MULTILINE | re.IGNORECASE)
            transmit = re.search(r"^\s*Transmit rate \(Mbps\)\s*:\s*(.+)$", output, re.MULTILINE | re.IGNORECASE)
            if ssid and ssid.group(1).strip() and not ssid.group(1).strip().startswith("<"):
                details["connection_type"] = "Wi-Fi"
                details["network_name"] = ssid.group(1).strip()
                details["signal"] = signal.group(1).strip() if signal else "-"
                details["receive_mbps"] = receive.group(1).strip() if receive else "-"
                details["transmit_mbps"] = transmit.group(1).strip() if transmit else "-"
                details["connection_state"] = state.group(1).strip() if state else "Terhubung"
        except Exception:
            pass
        if details["connection_type"] == "Tidak terdeteksi":
            try:
                res = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | Select-Object -First 1 Name,LinkSpeed | ConvertTo-Json -Compress"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=5, **_hidden_proc_kwargs())
                adapter = json.loads(res.stdout) if res.stdout.strip() else None
                if adapter:
                    details["connection_type"] = "Ethernet / adapter"
                    details["network_name"] = str(adapter.get("Name", "Adapter aktif"))
                    details["adapter_speed"] = str(adapter.get("LinkSpeed", "-"))
                    details["connection_state"] = "Terhubung"
            except Exception:
                pass
    else:
        try:
            res = subprocess.run(["nmcli", "-t", "-f", "TYPE,NAME,STATE", "connection", "show", "--active"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=4)
            active = next((line.split(":", 2) for line in res.stdout.splitlines() if line.strip()), None)
            if active:
                details["connection_type"] = active[0]
                details["network_name"] = active[1] if len(active) > 1 else "-"
                details["connection_state"] = active[2] if len(active) > 2 else "Terhubung"
        except Exception:
            pass
    return details

def _announce_public_tunnel(chat_id, source):
    global STREAM_TUNNEL_PROC, STREAM_PUBLIC_URL
    if STREAM_PUBLIC_URL:
        try:
            bot.send_message(chat_id, f"🌍 Buka panel admin untuk kontrol live: {STREAM_PUBLIC_URL}/app/device", disable_web_page_preview=True)
        except:
            pass
        return
    cloudflared = os.path.join(BASE_DIR, "bin", "cloudflared.exe") if IS_WINDOWS and os.path.exists(os.path.join(BASE_DIR, "bin", "cloudflared.exe")) else shutil.which("cloudflared")
    if not cloudflared:
        return
    try:
        proc = subprocess.Popen(
            [cloudflared, "tunnel", "--url", f"http://127.0.0.1:{STREAM_PORT}", "--no-autoupdate"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, **_hidden_proc_kwargs()
        )
        STREAM_TUNNEL_PROC = proc
        deadline = time.time() + 20
        while time.time() < deadline:
            line = proc.stdout.readline()
            if not line:
                break
            m = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", line)
            if m:
                STREAM_PUBLIC_URL = m.group(0)
                bot.send_message(
                    chat_id,
                    f"🌍 <b>Buka panel admin untuk kontrol live:</b>\n{STREAM_PUBLIC_URL}/app/device",
                    parse_mode="HTML", disable_web_page_preview=True
                )
                return
    except Exception as e:
        log(f"Tunnel gagal: {e}")

def get_live_menu_text():
    return (
        "🎥 <b>Live CCTV (Streaming Real-time + History)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "Ini bukan foto beruntun. Laptop berubah jadi server streaming, "
        "lalu kamu buka linknya di browser HP → gerakan langsung seperti CCTV.\n\n"
        "<b>Fitur di halaman CCTV:</b>\n"
        "• 📷 <b>Jepret</b> — simpan foto momen sekarang\n"
        "• 🕘 <b>History</b> — putar ulang rekaman per tanggal & jam (seperti CCTV)\n"
        "• 🔁 <b>Mirror</b> & <b>Rotate</b> — balik/putar gambar\n"
        "• 🎚️ <b>Pilih kamera</b> — ganti device/angle kamera\n\n"
        "Rekaman otomatis tersimpan per 1 menit dan dibersihkan setelah "
        f"{CCTV_RETENTION_DAYS} hari.\n\n"
        "<b>Cara pakai:</b>\n"
        "1. Tekan <b>Live Kamera</b> atau <b>Live Layar</b>.\n"
        "2. Buka link yang dikirim bot di browser HP.\n"
        "3. HP & laptop sebaiknya di WiFi yang sama (atau pakai link publik).\n\n"
        "Perintah: <code>/live kamera</code> • <code>/live layar</code> • <code>/live stop</code> • "
        "<code>/jepret</code>\n\n"
        "<i>Telegram tidak bisa memutar video live di dalam chat, jadi streaming dibuka lewat browser. "
        "Jika cloudflared terpasang, bot juga mengirim link publik agar bisa diakses dari luar WiFi.</i>"
    )

def get_live_menu_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("📷 Live Kamera CCTV (Browser)", callback_data="adm_live_cam"),
        types.InlineKeyboardButton("🖥️ Live Layar Desktop (Browser)", callback_data="adm_live_screen"),
        types.InlineKeyboardButton("⏹️ Stop Live", callback_data="adm_live_stop"),
        types.InlineKeyboardButton("⬅️ Kembali ke Panel Admin", callback_data="adm_refresh")
    )
    return markup

def get_live_stop_markup():
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("⏹️ Stop Live", callback_data="adm_live_stop"))
    return markup

def stop_live(chat_id=None):
    """Menghentikan stream kamera/layar. Server & history tetap hidup."""
    stopped = False
    for hub in list(STREAM_HUBS.values()):
        hub.close()
        stopped = True
    STREAM_HUBS.clear()
    return stopped

def start_live(chat_id, mode, device_index=None):
    """Menyalakan server streaming MJPEG + rekaman history, lalu mengirim link ke HP."""
    source = "screen" if mode == "screen" else "cam"
    device = None
    if source == "cam" and device_index is not None:
        names = _list_camera_names()
        if 0 <= device_index < len(names):
            device = names[device_index]
    if not _start_stream_source(source, device=device):
        try:
            bot.send_message(chat_id, "❌ Gagal menyalakan server live. Cek log bot.")
        except:
            pass
        return False
    ip = _get_lan_ip()
    label = "Layar Desktop" if source == "screen" else "Kamera CCTV"
    page = f"http://{ip}:{STREAM_PORT}/app/device"
    try:
        bot.send_message(
            chat_id,
            f"🔴 <b>LIVE {label.upper()} AKTIF (Real-time)</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"Buka panel di browser HP dan masuk sebagai admin:\n"
            f"📺 Kontrol perangkat: {page}\n\n"
            f"<i>Streaming MJPEG real-time + rekaman otomatis tersimpan per 1 menit "
            f"(retensi {CCTV_RETENTION_DAYS} hari). Di halaman ada tombol Jepret, Mirror, "
            f"Rotate, dan pilih kamera. Tekan Stop Live / /live stop untuk mematikan.</i>",
            parse_mode="HTML",
            reply_markup=get_live_stop_markup(),
            disable_web_page_preview=True
        )
    except Exception as e:
        log(f"Gagal kirim link live: {e}")
    threading.Thread(target=_announce_public_tunnel, args=(chat_id, source), daemon=True).start()
    return True

def lock_laptop():
    """Mengunci sesi layar laptop"""
    try:
        if IS_WINDOWS:
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"])
        else:
            subprocess.run(["xflock4"], check=False)
    except Exception as e:
        log(f"Error lock: {e}")

def sleep_laptop():
    """Memasukkan laptop ke mode tidur (Sleep / Suspend)"""
    try:
        if IS_WINDOWS:
            subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        else:
            subprocess.run(["systemctl", "suspend"], check=False)
    except Exception as e:
        log(f"Error sleep: {e}")

def shutdown_laptop():
    """Mematikan laptop"""
    try:
        if IS_WINDOWS:
            subprocess.run(["shutdown", "/s", "/t", "10"])
        else:
            subprocess.run(["systemctl", "poweroff"], check=False)
    except Exception as e:
        log(f"Error shutdown: {e}")

def get_battery_info():
    """Mengambil status baterai dan pengisian daya laptop"""
    try:
        if IS_WINDOWS:
            cmd = ["powershell", "-NoProfile", "-Command", "Get-CimInstance -ClassName Win32_Battery | Select-Object -Property EstimatedChargeRemaining, BatteryStatus"]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            charge = re.search(r"(\d+)", res.stdout)
            pct = charge.group(1) if charge else "Unknown"
            status = "Sedang Dicas ⚡" if "2" in res.stdout else "Menggunakan Baterai 🔋"
            return f"🔋 Persentase: <b>{pct}%</b>\n⚡ Status: <b>{status}</b>"
        else:
            cap_file = "/sys/class/power_supply/BAT0/capacity"
            stat_file = "/sys/class/power_supply/BAT0/status"
            if not os.path.exists(cap_file):
                for p in glob.glob("/sys/class/power_supply/BAT*/capacity"):
                    cap_file = p
                    stat_file = p.replace("capacity", "status")
                    break
            if os.path.exists(cap_file):
                with open(cap_file) as f:
                    pct = f.read().strip()
                with open(stat_file) as f:
                    st = f.read().strip()
                st_txt = "Sedang Dicas ⚡" if "Charging" in st else "Menggunakan Baterai 🔋"
                return f"🔋 Persentase: <b>{pct}%</b>\n⚡ Status: <b>{st_txt} ({st})</b>"
    except Exception as e:
        return f"Status baterai tidak terbaca: {e}"
    return "Baterai tidak terdeteksi (PC Desktop / Colokan Langsung)"

def get_network_info():
    """Mengambil informasi WiFi, Sinyal, IP Lokal, IP Publik, ISP, dan Lokasi Geografis"""
    ssid = "Tidak terhubung WiFi / Kabel LAN"
    signal = "-"
    try:
        if IS_WINDOWS:
            res = subprocess.run(["netsh", "wlan", "show", "interfaces"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            m_ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", res.stdout, re.MULTILINE)
            m_sig = re.search(r"^\s*Signal\s*:\s*(.+)$", res.stdout, re.MULTILINE)
            if m_ssid:
                ssid = m_ssid.group(1).strip()
            if m_sig:
                signal = m_sig.group(1).strip()
        else:
            res = subprocess.run(["nmcli", "-t", "-f", "name,type", "connection", "show", "--active"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            for line in res.stdout.splitlines():
                if "wireless" in line or "802-11" in line:
                    ssid = line.split(":")[0]
                    break
            # Ambil sinyal
            res_sig = subprocess.run(["nmcli", "-t", "-f", "active,signal", "dev", "wifi"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            for line in res_sig.stdout.splitlines():
                if line.startswith("yes:"):
                    signal = f"{line.split(':')[1]}%"
                    break
    except Exception as e:
        ssid = f"Error: {e}"

    local_ip = "-"
    try:
        if IS_WINDOWS:
            res = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notlike '*Loopback*' -and $_.IPAddress -notlike '169.254*' }).IPAddress"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            ips = [x.strip() for x in res.stdout.splitlines() if x.strip()]
            if ips:
                local_ip = ips[0]
        else:
            res = subprocess.run(["hostname", "-I"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            local_ip = res.stdout.strip().split()[0] if res.stdout.strip() else "-"
    except Exception as e:
        local_ip = f"Error: {e}"

    pub_ip = "-"
    isp = "-"
    location = "-"
    try:
        r = requests.get("http://ip-api.com/json", timeout=5)
        if r.status_code == 200:
            data = r.json()
            if data.get("status") == "success":
                pub_ip = data.get("query", "-")
                isp = data.get("isp", "-")
                city = data.get("city", "")
                reg = data.get("regionName", "")
                country = data.get("country", "")
                location = f"{city}, {reg}, {country}".strip(", ")
    except Exception as e:
        pub_ip = f"Gagal mengambil: {e}"

    return (
        f"📡 <b>Status Jaringan & Lokasi Laptop:</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📶 <b>WiFi Terhubung :</b> <code>{ssid}</code>\n"
        f"📶 <b>Kekuatan Sinyal :</b> {signal}\n"
        f"🏠 <b>IP Lokal (LAN)  :</b> <code>{local_ip}</code>\n"
        f"🌐 <b>IP Publik       :</b> <code>{pub_ip}</code>\n"
        f"🏢 <b>ISP / Provider  :</b> {isp}\n"
        f"📍 <b>Perkiraan Lokasi:</b> {location}\n"
        f"💻 <b>Sistem Operasi  :</b> {'Windows' if IS_WINDOWS else 'Kali Linux'}\n"
        f"⏰ <b>Waktu Laptop    :</b> {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )

def capture_audio_recording(out_path, duration_seconds):
    """Merekam audio mikrofon laptop diam-diam (Windows & Linux)"""
    try:
        if IS_WINDOWS:
            import ctypes
            windll = getattr(ctypes, "windll", None)
            if windll and hasattr(windll, "winmm"):
                winmm = windll.winmm
                wav_tmp = out_path.replace(".mp3", ".wav")
                winmm.mciSendStringW("open new type waveaudio alias recsound", None, 0, None)
                winmm.mciSendStringW("record recsound", None, 0, None)
                time.sleep(duration_seconds)
                winmm.mciSendStringW("stop recsound", None, 0, None)
                winmm.mciSendStringW(f'save recsound "{wav_tmp}"', None, 0, None)
                winmm.mciSendStringW("close recsound", None, 0, None)
                if os.path.exists(wav_tmp):
                    ffmpeg_bin = os.path.join(BASE_DIR, "bin", "ffmpeg.exe") if os.path.exists(os.path.join(BASE_DIR, "bin", "ffmpeg.exe")) else "ffmpeg"
                    subprocess.run([ffmpeg_bin, "-i", wav_tmp, "-ac", "1", "-ar", "24000", "-b:a", "64k", out_path, "-y"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    try:
                        os.remove(wav_tmp)
                    except:
                        pass
        else:
            subprocess.run(["ffmpeg", "-f", "alsa", "-i", "default", "-t", str(duration_seconds), "-ac", "1", "-ar", "24000", "-b:a", "64k", out_path, "-y"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=duration_seconds + 30)
        return os.path.exists(out_path) and os.path.getsize(out_path) > 1000
    except Exception as e:
        log(f"Error capture_audio_recording: {e}")
        return False

def parse_audio_duration(arg_str):
    """Mengubah teks durasi menjadi detik (minimal 5s, maksimal 30m / 1800s)"""
    if not arg_str:
        return 60, "1 Menit"
    arg = arg_str.strip().lower()
    try:
        if arg.endswith("s") or arg.endswith("detik"):
            num = int(re.sub(r"[^\d]", "", arg))
            sec = max(5, min(num, 1800))
            return sec, f"{sec} Detik"
        elif arg.endswith("m") or arg.endswith("menit"):
            num = int(re.sub(r"[^\d]", "", arg))
            sec = max(5, min(num * 60, 1800))
            mins = sec // 60
            return sec, f"{mins} Menit"
        elif arg.isdigit():
            val = int(arg)
            if val <= 30:
                sec = val * 60
                return sec, f"{val} Menit"
            else:
                sec = min(val, 1800)
                return sec, f"{sec} Detik"
    except:
        pass
    return 60, "1 Menit"

def process_audio_spy(chat_id, sec, dur_label):
    status_m = bot.send_message(
        chat_id,
        f"🎙️ <b>Perekaman Suara Ruangan Dimulai</b>\n"
        f"⏱️ Durasi: <b>{dur_label}</b>\n"
        f"<i>Laptop sedang merekam suara sekitar diam-diam lewat mikrofon... File audio akan otomatis dikirim ke sini begitu selesai.</i>",
        parse_mode="HTML"
    )
    tmp_rec = os.path.join(DOWNLOADS_DIR, f"spy_{int(time.time())}.mp3")
    ok = capture_audio_recording(tmp_rec, sec)
    if ok and os.path.exists(tmp_rec) and os.path.getsize(tmp_rec) > 1000:
        try:
            file_size_mb = round(os.path.getsize(tmp_rec) / (1024 * 1024), 2)
            caption = (
                f"🎙️ <b>Hasil Sadap Suara Ruangan (Silent Sentinel)</b>\n"
                f"⏱️ Durasi: <b>{dur_label}</b> ({sec} detik)\n"
                f"📦 Ukuran File: <b>{file_size_mb} MB</b>\n"
                f"💻 OS: {'Windows' if IS_WINDOWS else 'Kali Linux'}\n"
                f"⏰ Waktu: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )
            with open(tmp_rec, "rb") as audio:
                if file_size_mb < 20:
                    bot.send_voice(chat_id, audio, caption=caption, parse_mode="HTML")
                else:
                    bot.send_audio(chat_id, audio, title=f"Sadap Ruangan {dur_label}", performer="Laptop Sentinel", caption=caption, parse_mode="HTML")
            try:
                bot.delete_message(chat_id, status_m.message_id)
            except:
                pass
        except Exception as e:
            log(f"Error sending spy audio: {e}")
        finally:
            try:
                os.remove(tmp_rec)
            except:
                pass
    else:
        try:
            bot.edit_message_text(
                "❌ Gagal merekam audio mikrofon laptop. Pastikan mikrofon tidak sedang dikunci sistem.",
                chat_id=chat_id,
                message_id=status_m.message_id
            )
        except:
            pass

def get_mic_duration_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("30 Detik", callback_data="adm_rec_30s"),
        types.InlineKeyboardButton("1 Menit", callback_data="adm_rec_1m")
    )
    markup.add(
        types.InlineKeyboardButton("5 Menit", callback_data="adm_rec_5m"),
        types.InlineKeyboardButton("15 Menit", callback_data="adm_rec_15m")
    )
    markup.add(
        types.InlineKeyboardButton("30 Menit (Maks)", callback_data="adm_rec_30m"),
        types.InlineKeyboardButton("Kembali ke Dashboard", callback_data="adm_refresh")
    )
    return markup

def get_admin_dashboard_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    stats = load_stats()
    alerts_on = stats.get("admin_alerts", True)
    alert_btn_text = "Matikan Notif Live" if alerts_on else "Nyalakan Notif Live"

    markup.add(
        types.InlineKeyboardButton("Segarkan Data", callback_data="adm_refresh"),
        types.InlineKeyboardButton(alert_btn_text, callback_data="adm_toggle_alert")
    )
    markup.add(
        types.InlineKeyboardButton("Tangkap Layar (SS)", callback_data="adm_ss"),
        types.InlineKeyboardButton("Foto Kamera (CCTV)", callback_data="adm_cam")
    )
    markup.add(
        types.InlineKeyboardButton("🎥 Live Kamera & Layar (Real-time)", callback_data="adm_live_menu")
    )
    markup.add(
        types.InlineKeyboardButton("Sadap Suara (Mic)", callback_data="adm_mic_menu"),
        types.InlineKeyboardButton("Info WiFi & Lokasi", callback_data="adm_wifi")
    )
    markup.add(
        types.InlineKeyboardButton("Info Baterai", callback_data="adm_battery"),
        types.InlineKeyboardButton("Kunci Layar", callback_data="adm_lock")
    )
    markup.add(
        types.InlineKeyboardButton("Daftar Pengguna", callback_data="adm_users"),
        types.InlineKeyboardButton("Bersihkan Temp", callback_data="adm_clean_temp")
    )
    markup.add(
        types.InlineKeyboardButton("Mode Tidur (Sleep)", callback_data="adm_sleep"),
        types.InlineKeyboardButton("Tutup Panel", callback_data="adm_close")
    )
    return markup

def is_file_ready(filepath, min_size=700*1024):
    """Mengecek apakah file sudah selesai ditulis dan ditutup oleh proses downloader"""
    if not os.path.exists(filepath):
        return False
    try:
        s = os.path.getsize(filepath)
        if s < min_size:
            return False
        if IS_WINDOWS:
            with open(filepath, "r+b"):
                pass
            return True
        else:
            res = subprocess.run(["fuser", filepath], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return res.returncode != 0
    except:
        return False

def get_spotify_track_meta(url):
    """Mengambil metadata artis & judul lagu dari Spotify URL"""
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, timeout=5)
        m = re.search(r"<title>([^<]+)</title>", r.text)
        if m:
            clean = html.unescape(m.group(1)).replace(" | Spotify", "").replace(" - Spotify", "")
            if " by " in clean:
                parts = clean.split(" by ", 1)
                title = re.sub(r" - (Song|Single|Album|Lyrics).*", "", parts[0], flags=re.I).strip()
                artist = parts[1].strip()
                return artist, title
            elif " - " in clean:
                parts = clean.split(" - ", 1)
                return parts[0].strip(), parts[1].strip()
    except Exception as e:
        log(f"Meta lookup error: {e}")
    return None, None

def find_existing_track(save_dir, artist, title):
    """Mengecek apakah lagu sudah pernah diunduh dan tersimpan di laptop"""
    if not os.path.exists(save_dir) or not title:
        return None

    def norm(s):
        return re.sub(r"[^a-zA-Z0-9]", "", s).lower()

    norm_artist = norm(artist or "")
    norm_title = norm(title)
    try:
        for root, _, files in os.walk(save_dir):
            for f in files:
                if not f.lower().endswith(".mp3"):
                    continue
                norm_f = norm(f)
                if norm_title in norm_f and (norm_artist in norm_f or len(norm_title) >= 5):
                    full_path = os.path.join(root, f)
                    if os.path.getsize(full_path) > 1024 * 700:
                        return full_path
    except Exception as e:
        log(f"find_existing_track error: {e}")
    return None

# ==================== ENGINE DOWNLOADERS ====================

def playlist_audio_metadata(path, label):
    title = os.path.splitext(os.path.basename(path))[0]
    is_youtube = label.startswith("YouTube")
    if is_youtube:
        title = re.sub(r"^\d{1,3}\s+-\s+", "", title)
    if " - " in title:
        artist, title = [part.strip() for part in title.split(" - ", 1)]
    else:
        artist = "YouTube" if is_youtube else "Spotify"
    return artist, title

def make_playlist_lyrics_markup(media_files, label):
    markup = types.InlineKeyboardMarkup(row_width=1)
    for path in media_files:
        artist, title = playlist_audio_metadata(path, label)
        token = hashlib.md5(f"{path}_{time.time()}".encode()).hexdigest()[:8]
        LYRICS_REGISTRY[token] = (artist, title)
        markup.add(types.InlineKeyboardButton(f"Lirik: {title[:40]}", callback_data=f"lyr_{token}"))
    return markup

PLAYLIST_GROUP_SIZE = 10
PLAYLIST_MAX_ITEMS = 50

def call_telegram_with_retry(method, **kwargs):
    for attempt in range(3):
        try:
            return method(**kwargs)
        except apihelper.ApiTelegramException as error:
            retry_after = (error.result_json or {}).get("parameters", {}).get("retry_after")
            if error.error_code != 429 or attempt == 2:
                raise
            time.sleep(max(1, int(retry_after or 2)) + 1)

def send_one_playlist_file(chat_id, path, reply_to_message_id, media_kind, label):
    title = os.path.splitext(os.path.basename(path))[0]
    if media_kind == "audio":
        artist, song_title = playlist_audio_metadata(path, label)
        markup = make_audio_markup(artist, song_title, file_path=path)
        with open(path, "rb") as media:
            sent = call_telegram_with_retry(
                bot.send_audio, chat_id=chat_id, audio=media, title=song_title,
                performer=artist, caption=f"{label} - {title}",
                reply_to_message_id=reply_to_message_id, reply_markup=markup, timeout=300,
            )
        time.sleep(1.1)
        return sent
    with open(path, "rb") as media:
        sent = call_telegram_with_retry(
            bot.send_video, chat_id=chat_id, video=media, caption=f"{label} - {title}",
            supports_streaming=True, reply_to_message_id=reply_to_message_id, timeout=300,
        )
    time.sleep(1.1)
    return sent

def send_playlist_media_groups(chat_id, media_files, reply_to_message_id, media_kind, label):
    """Send up to 50 playlist items as Telegram albums of at most ten."""
    media_files = sorted(media_files, key=lambda path: os.path.basename(path).casefold())[:PLAYLIST_MAX_ITEMS]
    result = {"groups": 0, "sent": 0, "failed": []}
    for offset in range(0, len(media_files), PLAYLIST_GROUP_SIZE):
        batch = media_files[offset:offset + PLAYLIST_GROUP_SIZE]
        if len(batch) == 1:
            try:
                send_one_playlist_file(chat_id, batch[0], reply_to_message_id, media_kind, label)
                result["groups"] += 1
                result["sent"] += 1
            except Exception as error:
                result["failed"].append(os.path.basename(batch[0]))
                log(f"Gagal mengirim item playlist {batch[0]}: {error}")
            continue

        try:
            with ExitStack() as stack:
                album = []
                for index, path in enumerate(batch):
                    media_file = stack.enter_context(open(path, "rb"))
                    title = os.path.splitext(os.path.basename(path))[0]
                    caption = f"{label} ({offset + 1}-{offset + len(batch)})" if index == 0 else None
                    if media_kind == "audio":
                        artist, song_title = playlist_audio_metadata(path, label)
                        album.append(types.InputMediaAudio(
                            media=media_file, title=song_title, performer=artist, caption=caption,
                        ))
                    else:
                        album.append(types.InputMediaVideo(
                            media=media_file, supports_streaming=True, caption=caption,
                        ))
                sent = call_telegram_with_retry(
                    bot.send_media_group, chat_id=chat_id, media=album,
                    reply_to_message_id=reply_to_message_id, timeout=300,
                )
            time.sleep(1.1)
            result["groups"] += 1
            result["sent"] += len(batch)
            if media_kind == "audio" and sent:
                try:
                    markup = make_playlist_lyrics_markup(batch, label)
                    call_telegram_with_retry(
                        bot.send_message, chat_id=chat_id, text="Pilih lagu untuk melihat lirik:",
                        reply_to_message_id=sent[0].message_id, reply_markup=markup,
                    )
                    time.sleep(1.1)
                except Exception as error:
                    log(f"Album terkirim tetapi tombol lirik gagal dibuat: {error}")
        except Exception as group_error:
            log(f"Grup playlist gagal, mencoba item satu per satu untuk batch ini: {group_error}")
            if isinstance(group_error, apihelper.ApiTelegramException) and group_error.error_code == 429:
                result["failed"].extend(os.path.basename(path) for path in batch)
                continue
            for path in batch:
                try:
                    send_one_playlist_file(chat_id, path, reply_to_message_id, media_kind, label)
                    result["sent"] += 1
                except Exception as item_error:
                    result["failed"].append(os.path.basename(path))
                    log(f"Gagal mengirim item playlist {path}: {item_error}")
    return result

def process_spotify(message, url):
    user_info = f"@{message.from_user.username or message.from_user.first_name}"
    is_playlist = bool(re.search(r"/(playlist|album)/", url, re.IGNORECASE))
    save_folder = get_media_dir("Audio", "Spotify")

    artist = None
    title = None

    # 1. Cek jika Single Track dan sudah ada di penyimpanan laptop
    if not is_playlist:
        artist, title = get_spotify_track_meta(url)
        if artist and title:
            existing_path = find_existing_track(save_folder, artist, title)
            if existing_path:
                file_name = os.path.basename(existing_path)
                song_title = file_name.replace(".mp3", "")
                log(f"[SPOTIFY] Lagu sudah ada di lokal: {file_name}")

                # Catat statistik aktivitas
                record_activity(message.from_user.id, message.from_user.username, "Spotify Track (Dari Cache Lokal)", song_title)

                # Tombol Resend dan Lirik agar tidak dobel otomatis di playlist Telegram
                resend_token = hashlib.md5(f"{file_name}_{time.time()}".encode()).hexdigest()[:8]
                RESEND_REGISTRY[resend_token] = existing_path
                LYRICS_REGISTRY[resend_token] = (artist, title)

                resend_markup = types.InlineKeyboardMarkup(row_width=2)
                resend_markup.add(
                    types.InlineKeyboardButton("📝 Lihat Lirik", callback_data=f"lyr_{resend_token}"),
                    types.InlineKeyboardButton("🔁 Tetap Kirim Audio", callback_data=f"resend_{resend_token}")
                )

                bot.reply_to(
                    message,
                    f"⚠️ <b>Lagu ini sudah ada di daftar putar / penyimpanan!</b>\n\n"
                    f"🎵 <b>{song_title}</b>\n"
                    f"<i>Lagu sengaja tidak dikirim ulang otomatis agar playlist musik di Telegram kamu tidak berantakan & dobel.</i>\n\n"
                    f"📁 <i>Tersimpan di laptop:</i> <code>C:\\Downloader\\Spotify\\{file_name}</code>\n\n"
                    f"<i>Klik tombol di bawah jika ingin membaca lirik atau tetap ingin dikirimkan audionya:</i>",
                    parse_mode="HTML",
                    reply_markup=resend_markup
                )
                return

    # 2. Proses Download Baru
    if is_playlist:
        log(f"[SPOTIFY PLAYLIST] Mulai download dari {user_info}: {url}")
        status_msg = bot.reply_to(
            message,
            "⚡ <b>Mendeteksi Playlist/Album Spotify!</b>\n"
            "⏳ Playlist akan dikirim langsung ke chat sebagai grup audio, sampai 50 lagu.",
            parse_mode="HTML"
        )
        timeout_seconds = 1800
    else:
        log(f"[SPOTIFY TRACK] Mulai download dari {user_info}: {url}")
        status_msg = bot.reply_to(
            message,
            "⏳ [1/2] Sedang mengunduh lagu full & konversi ke MP3...",
            parse_mode="HTML"
        )
        timeout_seconds = 240

    task_dir = os.path.join(DOWNLOADS_DIR, f"spotify_{message.chat.id}_{message.message_id}")
    os.makedirs(task_dir, exist_ok=True)
    sent_files = set()
    playlist_files = []
    playlist_overflow = [0]
    playlist_folder = os.path.join(save_folder, f"Playlist_{message.message_id}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}") if is_playlist else None
    if playlist_folder:
        os.makedirs(playlist_folder, exist_ok=True)

    cmd = [
        SPOTDL_BIN, "download", url,
        "--format", "mp3",
        "--output", task_dir,
        "--threads", "4",
        "--headless"
    ]

    try:
        if not is_playlist:
            # UNTUK SINGLE TRACK: Tunggu sampai proses spotdl 100% tuntas
            # File dijamin berdurasi penuh (tidak terpotong 1 menitan)
            proc = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout_seconds,
                env=get_env_with_paths()
            )

            mp3_files = [
                os.path.join(task_dir, f)
                for f in os.listdir(task_dir)
                if f.lower().endswith(".mp3")
            ]

            if not mp3_files:
                log(f"Spotify download gagal: {proc.stderr[:200]}")
                bot.edit_message_text(
                    "❌ <b>Gagal mengunduh lagu Spotify.</b>\nPastikan link benar dan dapat diputar publik.",
                    chat_id=message.chat.id,
                    message_id=status_msg.message_id,
                    parse_mode="HTML"
                )
                return

            bot.edit_message_text(
                "📤 [2/2] Lagu full berhasil diproses. Sedang mengirim ke Telegram...",
                chat_id=message.chat.id,
                message_id=status_msg.message_id,
                parse_mode="HTML"
            )

            for mp3_path in mp3_files:
                file_name = os.path.basename(mp3_path)
                song_title = file_name.replace(".mp3", "")

                # Simpan permanen ke Windows C:\Downloader\Spotify
                try:
                    shutil.copy2(mp3_path, os.path.join(save_folder, file_name))
                except Exception as copy_err:
                    log(f"Warning copy ke Windows C: {copy_err}")

                # Siapkan tombol Lirik & Split Audio (Gunakan path permanen di C:\Downloader)
                perm_path = os.path.join(save_folder, file_name)
                art_guess = artist if artist else "Spotify"
                tit_guess = title if title else song_title
                markup_lyrics = make_audio_markup(art_guess, tit_guess, file_path=perm_path if os.path.exists(perm_path) else mp3_path)

                # Kirim ke Telegram dengan tombol lirik
                bot.send_chat_action(message.chat.id, "upload_audio")
                with open(mp3_path, "rb") as audio:
                    bot.send_audio(
                        chat_id=message.chat.id,
                        audio=audio,
                        title=song_title,
                        caption=(
                            f"🎵 <b>{song_title}</b>\n"
                            f"📁 <i>Tersimpan di: C:\\Downloader\\Spotify</i>"
                        ),
                        parse_mode="HTML",
                        reply_to_message_id=message.message_id,
                        reply_markup=markup_lyrics,
                        timeout=300
                    )
                record_activity(message.from_user.id, message.from_user.username, "Spotify Track", song_title)
                log(f"Sukses kirim Spotify MP3 Full: {song_title}")

            try:
                bot.delete_message(chat_id=message.chat.id, message_id=status_msg.message_id)
            except:
                pass

        else:
            # UNTUK PLAYLIST: Jalankan tanpa buffering stdout agar tidak terjadi deadlock pipe
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                env=get_env_with_paths()
            )

            start_time = time.time()
            last_update = 0
            skipped_files = set()
            delivery = {"groups": 0, "sent": 0, "failed": []}
            next_delivery_index = [0]

            def send_ready_batches(final=False):
                while True:
                    remaining = len(playlist_files) - next_delivery_index[0]
                    if remaining < PLAYLIST_GROUP_SIZE and not (final and remaining > 0):
                        return
                    batch = playlist_files[next_delivery_index[0]:next_delivery_index[0] + PLAYLIST_GROUP_SIZE]
                    try:
                        bot.edit_message_text(
                            f"Mengirim grup playlist; {delivery['sent']} lagu sudah masuk. Unduhan berlanjut...",
                            chat_id=message.chat.id, message_id=status_msg.message_id,
                        )
                    except Exception:
                        pass
                    try:
                        batch_result = send_playlist_media_groups(
                            message.chat.id, batch, message.message_id, "audio", "Spotify Playlist",
                        )
                        delivery["groups"] += batch_result["groups"]
                        delivery["sent"] += batch_result["sent"]
                        delivery["failed"].extend(batch_result["failed"])
                    except Exception as send_error:
                        delivery["failed"].extend(os.path.basename(path) for path in batch)
                        log(f"Gagal mengirim grup playlist Spotify: {send_error}")
                    next_delivery_index[0] += len(batch)

            def collect_finished_file(file_path):
                if file_path in sent_files or not os.path.exists(file_path):
                    return
                if not is_file_ready(file_path, min_size=700 * 1024):
                    return

                file_name = os.path.basename(file_path)
                song_title = file_name[:-4] if file_name.lower().endswith(".mp3") else file_name
                dest_file = os.path.join(playlist_folder, file_name)
                track_parts = song_title.split(" - ", 1)
                existing_track = find_existing_track(
                    save_folder,
                    track_parts[0] if len(track_parts) == 2 else "Spotify",
                    track_parts[1] if len(track_parts) == 2 else song_title,
                )
                if existing_track and existing_track != dest_file:
                    skipped_files.add(file_name)
                    sent_files.add(file_path)
                    log(f"Lagu playlist dilewati karena sudah ada di laptop: {song_title}")
                    return
                if len(playlist_files) >= PLAYLIST_MAX_ITEMS:
                    playlist_overflow[0] += 1
                    sent_files.add(file_path)
                    return

                try:
                    shutil.copy2(file_path, dest_file)
                    playlist_files.append(dest_file)
                    sent_files.add(file_path)
                    record_activity(message.from_user.id, message.from_user.username, "Spotify Playlist Song", song_title)
                    log(f"Selesai unduh lagu playlist: {song_title}")
                except Exception as copy_error:
                    log(f"Gagal menyimpan lagu playlist {song_title}: {copy_error}")

            while proc.poll() is None:
                if time.time() - start_time > timeout_seconds:
                    proc.kill()
                    raise subprocess.TimeoutExpired(cmd, timeout_seconds)

                if os.path.exists(task_dir):
                    for f in os.listdir(task_dir):
                        if f.lower().endswith(".mp3"):
                            full_p = os.path.join(task_dir, f)
                            collect_finished_file(full_p)
                send_ready_batches()

                if time.time() - last_update > 6:
                    try:
                        ready_count = len(playlist_files)
                        skip_txt = f" ({len(skipped_files)} lagu sudah ada)" if skipped_files else ""
                        bot.edit_message_text(
                            f"Sedang mengunduh playlist. Siap: <b>{ready_count}</b>; sudah masuk chat: <b>{delivery['sent']}</b>{skip_txt}.",
                            chat_id=message.chat.id, message_id=status_msg.message_id, parse_mode="HTML",
                        )
                        last_update = time.time()
                    except Exception:
                        pass

                time.sleep(2)

            proc.wait()

            # Sapu bersih file yang baru selesai terakhir
            if os.path.exists(task_dir):
                for f in os.listdir(task_dir):
                    if f.lower().endswith(".mp3"):
                        full_p = os.path.join(task_dir, f)
                        collect_finished_file(full_p)

            send_ready_batches(final=True)

            if not playlist_files and not skipped_files:
                log(f"Playlist gagal untuk {url}; spotdl tidak menghasilkan lagu yang siap.")
                bot.edit_message_text(
                    "Gagal mengunduh Playlist Spotify. Pastikan link playlist benar dan publik.",
                    chat_id=message.chat.id,
                    message_id=status_msg.message_id,
                )
            else:
                skip_msg = f" {len(skipped_files)} lagu dilewati karena sudah tersimpan sebelumnya." if skipped_files else ""
                result_text = (
                    f"Playlist Spotify selesai. {delivery['sent']} dari {len(playlist_files)} lagu berhasil dikirim langsung ke chat."
                    if playlist_files else "Semua lagu playlist sudah tersimpan sebelumnya; tidak ada yang dikirim ulang."
                )
                overflow_msg = f" {playlist_overflow[0]} lagu berikutnya dilewati (batas 50 lagu per playlist)." if playlist_overflow[0] else ""
                failed_msg = f" {len(delivery['failed'])} lagu gagal dikirim; coba kirim ulang tautannya." if delivery["failed"] else ""
                bot.edit_message_text(
                    f"{result_text}{skip_msg}{overflow_msg}{failed_msg}\nFolder laptop: <code>{playlist_folder}</code>",
                    chat_id=message.chat.id,
                    message_id=status_msg.message_id,
                    parse_mode="HTML",
                )

    except subprocess.TimeoutExpired:
        log(f"Timeout download Spotify untuk {url}")
        bot.reply_to(message, "⚠️ Waktu unduh habis (timeout). Silakan coba lagi.")
    except Exception as e:
        log(f"Error Spotify: {e}")
        try:
            bot.reply_to(message, f"❌ Terjadi kesalahan: <code>{str(e)}</code>", parse_mode="HTML")
        except:
            pass
    finally:
        shutil.rmtree(task_dir, ignore_errors=True)

def process_tiktok(message, url):
    user_info = f"@{message.from_user.username or message.from_user.first_name}"
    log(f"[TIKTOK] Mulai download dari {user_info}: {url}")
    status_msg = bot.reply_to(message, "⏳ [1/3] Menghubungkan ke TikTok (mengambil HD No Watermark)...")

    task_dir = os.path.join(DOWNLOADS_DIR, f"tiktok_{message.chat.id}_{message.message_id}")
    os.makedirs(task_dir, exist_ok=True)
    video_path = os.path.join(task_dir, "tiktok_video.mp4")
    video_title = "TikTok Video"
    save_folder = get_media_dir("Video", "TikTok")

    try:
        downloaded = False
        try:
            api_url = f"https://www.tikwm.com/api/?url={url}"
            resp = requests.get(api_url, timeout=15).json()
            if resp.get("code") == 0 and "data" in resp:
                data = resp["data"]
                play_url = data.get("play") or data.get("wmplay")
                video_title = data.get("title") or "TikTok Video"
                if play_url:
                    bot.edit_message_text("📥 [2/3] Mengunduh video TikTok...", chat_id=message.chat.id, message_id=status_msg.message_id)
                    with requests.get(play_url, stream=True, timeout=60) as r:
                        r.raise_for_status()
                        with open(video_path, "wb") as f:
                            for chunk in r.iter_content(chunk_size=16384):
                                f.write(chunk)
                    downloaded = True
        except Exception as err:
            log(f"TikWM gagal, mencoba yt-dlp: {err}")

        if not downloaded:
            bot.edit_message_text("📥 [2/3] Mengunduh via engine cadangan...", chat_id=message.chat.id, message_id=status_msg.message_id)
            out_tmpl = os.path.join(task_dir, "tiktok_video.%(ext)s")
            cmd = yt_dlp_command("--format", "mp4/best", "-o", out_tmpl, url)
            subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, env=get_env_with_paths())
            for f in os.listdir(task_dir):
                if f.endswith((".mp4", ".mov", ".mkv", ".webm")):
                    video_path = os.path.join(task_dir, f)
                    downloaded = True
                    break

        if not downloaded or not os.path.exists(video_path) or os.path.getsize(video_path) == 0:
            bot.edit_message_text("❌ Gagal mengunduh video TikTok. Pastikan video tidak di-private.", chat_id=message.chat.id, message_id=status_msg.message_id)
            return

        # Simpan permanen ke Windows C:\Downloader\TikTok
        clean_name = re.sub(r'[\\/*?:"<>|]', "", video_title)[:40].strip() or "video"
        dest_filename = f"{clean_name}_{int(time.time())}.mp4"
        try:
            shutil.copy2(video_path, os.path.join(save_folder, dest_filename))
        except Exception as copy_err:
            log(f"Warning copy TikTok ke Windows C: {copy_err}")

        bot.edit_message_text("📤 [3/3] Mengirim video ke Telegram...", chat_id=message.chat.id, message_id=status_msg.message_id)
        bot.send_chat_action(message.chat.id, "upload_video")

        clean_caption = (
            f"🎬 <b>{video_title[:100]}</b>\n\n"
            f"✅ <i>Tanpa Watermark</i>\n"
            f"📁 <i>Tersimpan di: {html.escape(save_folder)}</i>"
        )
        with open(video_path, "rb") as vid:
            bot.send_video(
                chat_id=message.chat.id,
                video=vid,
                caption=clean_caption,
                parse_mode="HTML",
                supports_streaming=True,
                reply_to_message_id=message.message_id,
                timeout=300
            )
        record_activity(message.from_user.id, message.from_user.username, "TikTok Video", video_title)
        log(f"Sukses kirim TikTok Video ke {user_info}")
        bot.delete_message(chat_id=message.chat.id, message_id=status_msg.message_id)
    except Exception as e:
        log(f"Error TikTok: {e}")
        try:
            bot.edit_message_text(f"❌ Terjadi kesalahan: <code>{str(e)}</code>", chat_id=message.chat.id, message_id=status_msg.message_id, parse_mode="HTML")
        except:
            pass
    finally:
        shutil.rmtree(task_dir, ignore_errors=True)

def process_instagram(message, url):
    user_info = f"@{message.from_user.username or message.from_user.first_name}"
    log(f"[INSTAGRAM] Mulai download dari {user_info}: {url}")
    status_msg = bot.reply_to(message, "⏳ [1/3] Menemukan konten Instagram (Reel/Post)...")

    task_dir = os.path.join(DOWNLOADS_DIR, f"ig_{message.chat.id}_{message.message_id}")
    os.makedirs(task_dir, exist_ok=True)
    save_folder = get_media_dir("Video", "Instagram")

    try:
        bot.edit_message_text("📥 [2/3] Mengunduh media Instagram...", chat_id=message.chat.id, message_id=status_msg.message_id)

        # 1. Coba dengan parth-dl
        cmd = [PARTH_BIN, url, "-P", task_dir, "-q", "best", "--no-banner"]
        subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, env=get_env_with_paths())

        files = [os.path.join(task_dir, f) for f in os.listdir(task_dir) if os.path.isfile(os.path.join(task_dir, f))]

        # 2. Fallback dengan yt-dlp jika belum ada file
        if not files:
            out_tmpl = os.path.join(task_dir, "instagram_%(title).50s.%(ext)s")
            cmd_yt = yt_dlp_command("--format", "mp4/best", "-o", out_tmpl, url)
            subprocess.run(cmd_yt, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, env=get_env_with_paths())
            files = [os.path.join(task_dir, f) for f in os.listdir(task_dir) if os.path.isfile(os.path.join(task_dir, f))]

        if not files:
            bot.edit_message_text("❌ Gagal mengunduh media Instagram. Pastikan akun tidak diprivat.", chat_id=message.chat.id, message_id=status_msg.message_id)
            return

        bot.edit_message_text("📤 [3/3] Mengirim media ke Telegram...", chat_id=message.chat.id, message_id=status_msg.message_id)

        for media_file in files:
            ext = os.path.splitext(media_file)[1].lower()
            fname = os.path.basename(media_file)

            # Pisahkan video dan foto Instagram dalam koleksi.
            destination_folder = get_media_dir("Pictures" if ext in [".jpg", ".jpeg", ".png", ".webp"] else "Video", "Instagram")
            try:
                shutil.copy2(media_file, os.path.join(destination_folder, fname))
            except Exception as copy_err:
                log(f"Warning copy IG ke Windows C: {copy_err}")

            if ext in [".mp4", ".mov", ".mkv", ".webm"]:
                bot.send_chat_action(message.chat.id, "upload_video")
                with open(media_file, "rb") as vid:
                    bot.send_video(
                        chat_id=message.chat.id,
                        video=vid,
                        caption=f"📸 <b>Instagram Video</b>\n📁 <i>Tersimpan di: {html.escape(destination_folder)}</i>",
                        parse_mode="HTML",
                        supports_streaming=True,
                        reply_to_message_id=message.message_id,
                        timeout=300
                    )
            elif ext in [".jpg", ".jpeg", ".png", ".webp"]:
                bot.send_chat_action(message.chat.id, "upload_photo")
                with open(media_file, "rb") as pic:
                    bot.send_photo(
                        chat_id=message.chat.id,
                        photo=pic,
                        caption=f"📸 <b>Instagram Photo</b>\n📁 <i>Tersimpan di: {html.escape(destination_folder)}</i>",
                        parse_mode="HTML",
                        reply_to_message_id=message.message_id,
                        timeout=300
                    )
            record_activity(message.from_user.id, message.from_user.username, "Instagram Media", fname)
            log(f"Sukses kirim media Instagram: {fname} ke {user_info}")

        bot.delete_message(chat_id=message.chat.id, message_id=status_msg.message_id)
    except Exception as e:
        log(f"Error Instagram: {e}")
        try:
            bot.edit_message_text(f"❌ Terjadi kesalahan: <code>{str(e)}</code>", chat_id=message.chat.id, message_id=status_msg.message_id, parse_mode="HTML")
        except:
            pass
    finally:
        shutil.rmtree(task_dir, ignore_errors=True)

def process_universal_video(message, url):
    user_info = f"@{message.from_user.username or message.from_user.first_name}"
    log(f"[VIDEO/WA] Mulai download dari {user_info}: {url}")
    status_msg = bot.reply_to(message, "⏳ [1/3] Menemukan file video dari link...")

    task_dir = os.path.join(DOWNLOADS_DIR, f"vid_{message.chat.id}_{message.message_id}")
    os.makedirs(task_dir, exist_ok=True)
    video_path = os.path.join(task_dir, "downloaded_video.mp4")
    source_platform = "WhatsApp"
    if re.search(THREADS_REGEX, url, re.IGNORECASE):
        source_platform = "Threads"
    elif re.search(X_REGEX, url, re.IGNORECASE):
        source_platform = "X"
    save_folder = get_media_dir("Video", source_platform)

    try:
        downloaded = False
        bot.edit_message_text("📥 [2/3] Mengunduh video langsung...", chat_id=message.chat.id, message_id=status_msg.message_id)

        # 1. Jika direct video link (.mp4/.mov)
        if re.search(r"\.(mp4|mov|webm|mkv|avi)(\?.*)?$", url, re.IGNORECASE):
            with requests.get(url, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(video_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=16384):
                        f.write(chunk)
            downloaded = True

        # 2. Jika bukan direct, gunakan yt-dlp universal
        if not downloaded:
            out_tmpl = os.path.join(task_dir, "video_%(title).50s.%(ext)s")
            cmd = yt_dlp_command("--format", "mp4/best", "-o", out_tmpl, url)
            subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180, env=get_env_with_paths())
            for f in os.listdir(task_dir):
                if f.endswith((".mp4", ".mov", ".mkv", ".webm")):
                    video_path = os.path.join(task_dir, f)
                    downloaded = True
                    break

        if not downloaded or not os.path.exists(video_path) or os.path.getsize(video_path) == 0:
            bot.edit_message_text("❌ Gagal mengunduh video. Pastikan link video valid dan dapat diakses.", chat_id=message.chat.id, message_id=status_msg.message_id)
            return

        # Simpan permanen sesuai platform di koleksi Video.
        original_ext = os.path.splitext(video_path)[1] or ".mp4"
        dest_filename = f"{source_platform.lower()}_{int(time.time())}{original_ext}"
        try:
            shutil.copy2(video_path, os.path.join(save_folder, dest_filename))
        except Exception as copy_err:
            log(f"Warning copy Video ke Windows C: {copy_err}")

        bot.edit_message_text("📤 [3/3] Mengirim video ke Telegram...", chat_id=message.chat.id, message_id=status_msg.message_id)
        bot.send_chat_action(message.chat.id, "upload_video")

        with open(video_path, "rb") as vid:
            bot.send_video(
                chat_id=message.chat.id,
                video=vid,
                caption=f"🎬 <b>{source_platform} Video Berhasil Diunduh</b>\n📁 <i>Tersimpan di koleksi Video/{source_platform}</i>",
                parse_mode="HTML",
                supports_streaming=True,
                reply_to_message_id=message.message_id,
                timeout=300
            )
        record_activity(message.from_user.id, message.from_user.username, f"{source_platform} Video", url)
        log(f"Sukses kirim Video ke {user_info}")
        bot.delete_message(chat_id=message.chat.id, message_id=status_msg.message_id)
    except Exception as e:
        log(f"Error Video: {e}")
        try:
            bot.edit_message_text(f"❌ Terjadi kesalahan: <code>{str(e)}</code>", chat_id=message.chat.id, message_id=status_msg.message_id, parse_mode="HTML")
        except:
            pass
    finally:
        shutil.rmtree(task_dir, ignore_errors=True)

# ==================== FITUR YOUTUBE & CARI LAGU ====================

def prompt_youtube_choice(message, url):
    """Menampilkan pilihan format unduh untuk YouTube (Video MP4 atau Audio MP3)"""
    token = hashlib.md5(f"{url}_{time.time()}".encode()).hexdigest()[:8]
    YT_REGISTRY[token] = url

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🎬 Video MP4 HD", callback_data=f"yt_vid:{token}"),
        types.InlineKeyboardButton("🎵 Audio MP3", callback_data=f"yt_aud:{token}")
    )
    markup.add(types.InlineKeyboardButton("❌ Batal", callback_data="menu_close"))

    bot.reply_to(
        message,
        "▶️ <b>Tautan YouTube Terdeteksi!</b>\n\n"
        "Silakan pilih format yang ingin Anda unduh:",
        parse_mode="HTML",
        reply_markup=markup
    )

def download_youtube_task(chat_id, user_id, username, orig_msg_id, url, mode):
    save_folder = get_media_dir("Audio" if mode == "audio" else "Video", "YouTube")
    task_dir = os.path.join(DOWNLOADS_DIR, f"yt_{chat_id}_{orig_msg_id}")
    os.makedirs(task_dir, exist_ok=True)
    is_playlist = bool(re.search(r"(?:[?&]list=|youtube\.com/playlist\?)", url, re.IGNORECASE))
    playlist_folder = os.path.join(save_folder, f"Playlist_{orig_msg_id}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}") if is_playlist else None

    status_text = "Playlist YouTube sedang diunduh. Hasilnya nanti dikirim langsung ke chat dalam grup media." if is_playlist else "Sedang memproses dan mengunduh media dari YouTube..."
    status_msg = bot.send_message(chat_id, status_text, reply_to_message_id=orig_msg_id)

    try:
        output_name = "%(playlist_index)03d - %(title)s.%(ext)s" if is_playlist else "%(title)s.%(ext)s"
        out_tmpl = os.path.join(task_dir, output_name)
        max_size = "45M" if is_playlist else "50M"
        if mode == "audio":
            cmd = yt_dlp_command(
                "-x", "--audio-format", "mp3", "--audio-quality", "0",
                "-o", out_tmpl, "--max-filesize", max_size,
            )
        else:
            cmd = yt_dlp_command(
                "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "-o", out_tmpl, "--max-filesize", max_size,
            )
        if is_playlist:
            cmd.extend(["--yes-playlist", "--ignore-errors", "--playlist-end", str(PLAYLIST_MAX_ITEMS)])
        cmd.append(url)

        timeout_seconds = 1800 if is_playlist else 180
        res = subprocess.run(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=timeout_seconds, env=get_env_with_paths(),
        )
        media_extensions = (".mp3",) if mode == "audio" else (".mp4", ".mkv", ".webm", ".mov")
        files = sorted(
            os.path.join(task_dir, f) for f in os.listdir(task_dir)
            if os.path.isfile(os.path.join(task_dir, f)) and f.lower().endswith(media_extensions)
        )
        if not files:
            log(f"YouTube dl gagal: {res.stderr[:200]}")
            bot.edit_message_text(
                "Gagal mengunduh dari YouTube. Playlist mungkin privat, dibatasi, atau tidak berisi file yang bisa diunduh.",
                chat_id=chat_id, message_id=status_msg.message_id,
            )
            return

        if is_playlist:
            os.makedirs(playlist_folder, exist_ok=True)
            saved_files = []
            for source_path in files:
                destination = os.path.join(playlist_folder, os.path.basename(source_path))
                try:
                    shutil.copy2(source_path, destination)
                    saved_files.append(destination)
                    record_activity(user_id, username, f"YouTube Playlist ({mode.upper()})", os.path.basename(source_path))
                except Exception as copy_error:
                    log(f"Gagal menyimpan item playlist YouTube: {copy_error}")
            if not saved_files:
                bot.edit_message_text(
                    "File playlist gagal disimpan ke folder YouTube.",
                    chat_id=chat_id, message_id=status_msg.message_id,
                )
                return

            bot.edit_message_text(
                f"{len(saved_files)} file selesai diunduh. Mengirim grup ke chat Telegram...",
                chat_id=chat_id, message_id=status_msg.message_id,
            )
            media_kind = "audio" if mode == "audio" else "video"
            delivery = send_playlist_media_groups(
                chat_id, saved_files, orig_msg_id, media_kind, f"YouTube Playlist ({mode})",
            )
            failed_text = f" {len(delivery['failed'])} file gagal dikirim." if delivery["failed"] else ""
            bot.edit_message_text(
                f"Playlist selesai. {delivery['sent']} dari {len(saved_files)} file terkirim langsung ke chat."
                f"{failed_text}\nFolder laptop: <code>{playlist_folder}</code>",
                chat_id=chat_id, message_id=status_msg.message_id, parse_mode="HTML",
            )
            return

        for target_file in files:
            fname = os.path.basename(target_file)
            clean_title = os.path.splitext(fname)[0]
            dest_file = os.path.join(save_folder, fname)
            try:
                shutil.copy2(target_file, dest_file)
            except Exception as copy_error:
                log(f"Warning copy YouTube ke Windows: {copy_error}")
            perm_yt_path = dest_file if os.path.exists(dest_file) else target_file

            if mode == "audio" or fname.lower().endswith(".mp3"):
                p_art, p_tit = "YouTube", clean_title
                if " - " in clean_title:
                    p_art, p_tit = [part.strip() for part in clean_title.split(" - ", 1)]
                markup = make_audio_markup(p_art, p_tit, file_path=perm_yt_path)
                bot.send_chat_action(chat_id, "upload_audio")
                with open(target_file, "rb") as audio:
                    bot.send_audio(
                        chat_id=chat_id, audio=audio, title=clean_title,
                        caption=f"<b>{html.escape(clean_title)}</b>\n<i>Tersimpan di: {html.escape(save_folder)}</i>",
                        parse_mode="HTML", reply_to_message_id=orig_msg_id,
                        reply_markup=markup, timeout=300,
                    )
            else:
                bot.send_chat_action(chat_id, "upload_video")
                with open(target_file, "rb") as video:
                    bot.send_video(
                        chat_id=chat_id, video=video,
                        caption=f"<b>{html.escape(clean_title)}</b>\n<i>Tersimpan di: {html.escape(save_folder)}</i>",
                        parse_mode="HTML", supports_streaming=True,
                        reply_to_message_id=orig_msg_id, timeout=300,
                    )
            record_activity(user_id, username, f"YouTube ({mode.upper()})", clean_title)
            log(f"Sukses kirim YouTube {mode}: {clean_title} ke {chat_id}")

        try:
            bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
        except Exception:
            pass

    except subprocess.TimeoutExpired:
        bot.edit_message_text(
            "Waktu unduh YouTube habis. Playlist terlalu besar atau koneksi unduh terhenti.",
            chat_id=chat_id, message_id=status_msg.message_id,
        )
    except Exception as e:
        log(f"Error YouTube task: {e}")
        try:
            bot.edit_message_text(
                f"Terjadi kesalahan: <code>{html.escape(str(e))}</code>",
                chat_id=chat_id, message_id=status_msg.message_id, parse_mode="HTML",
            )
        except Exception:
            pass
    finally:
        shutil.rmtree(task_dir, ignore_errors=True)

def process_song_search(message, search_msg, query):
    """Mencari 4 lagu via judul di YouTube Music / YouTube dengan timeout lebih panjang dan retry"""
    try:
        cmd = yt_dlp_command(
            f"ytsearch4:{query}",
            "--print", "%(id)s||%(title)s||%(duration_string)s",
            "--no-warnings",
            "--no-playlist",
            "--socket-timeout", "15"
        )
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60, env=get_env_with_paths())
        lines = [l.strip() for l in res.stdout.strip().split("\n") if "||" in l]

        if not lines:
            bot.edit_message_text(f"❌ Tidak ditemukan hasil untuk lagu: \"<b>{query}</b>\"", chat_id=message.chat.id, message_id=search_msg.message_id, parse_mode="HTML")
            return

        markup = types.InlineKeyboardMarkup()
        text = f"🔍 <b>Hasil Pencarian: \"{query}\"</b>\nKlik salah satu tombol untuk langsung mengunduh lagu:\n\n"

        for i, line in enumerate(lines[:4], 1):
            parts = line.split("||", 2)
            vid_id = parts[0]
            title = parts[1][:42]
            dur = parts[2] if len(parts) > 2 else ""
            dur_str = f" ({dur})" if dur else ""
            text += f"<b>{i}.</b> {title}{dur_str}\n"
            markup.add(types.InlineKeyboardButton(f"🎵 {i}. {title[:28]}{dur_str}", callback_data=f"play_yt:{vid_id}"))

        markup.add(types.InlineKeyboardButton("❌ Tutup Menu", callback_data="menu_close"))
        bot.edit_message_text(text, chat_id=message.chat.id, message_id=search_msg.message_id, parse_mode="HTML", reply_markup=markup)
    except subprocess.TimeoutExpired:
        log("Timeout search YouTube")
        try:
            bot.edit_message_text(
                "⚠️ <b>Pencarian Memakan Waktu Terlalu Lama</b>\n"
                "Koneksi ke YouTube sempat lambat/padat. Silakan coba klik /cari sekali lagi.",
                chat_id=message.chat.id,
                message_id=search_msg.message_id,
                parse_mode="HTML"
            )
        except:
            pass
    except Exception as e:
        log(f"Error search: {e}")
        try:
            bot.edit_message_text(f"❌ Terjadi kesalahan saat mencari lagu: {e}", chat_id=message.chat.id, message_id=search_msg.message_id)
        except:
            pass

# ==================== MAIN MESSAGE ROUTER (NON-BLOCKING) ====================

@bot.message_handler(func=lambda msg: True)
def handle_all_messages(message):
    text = (message.text or "").strip()

    # Cek jika pengguna mengetik kata 'admin' langsung tanpa tanda slash
    low_text = text.lower()
    if low_text in ["admin", "stats", "status admin"]:
        if str(message.from_user.id) == str(ADMIN_ID):
            bot.reply_to(
                message,
                get_admin_dashboard_text(),
                parse_mode="HTML",
                reply_markup=get_admin_dashboard_markup()
            )
        else:
            bot.reply_to(message, "⛔ Perintah ini khusus untuk pemilik bot.")
        return

    # Trigger Remote PC & CCTV langsung lewat teks khusus Admin
    if str(message.from_user.id) == str(ADMIN_ID):
        if low_text in ["ss", "screenshot", "cek layar", "tangkap layar"]:
            handle_cmd_screenshot(message)
            return
        elif low_text in ["mata", "cam", "cctv", "webcam", "cek kamera", "foto cctv"]:
            handle_cmd_webcam(message)
            return
        elif low_text in ["stop live", "matikan live", "live stop", "stop pantau", "berhenti live"]:
            if stop_live(message.chat.id):
                bot.reply_to(message, "⏹️ <b>Live dihentikan. History tetap bisa dibuka di link CCTV yang sama.</b>", parse_mode="HTML")
            else:
                bot.reply_to(message, "ℹ️ Tidak ada sesi live yang sedang berjalan.")
            return
        elif low_text in ["live", "pantau", "monitor", "live kamera", "live layar", "pantau kamera", "pantau layar"]:
            handle_cmd_live(message)
            return
        elif low_text in ["jepret", "snap", "jepret kamera", "jepret layar", "foto kamera", "foto layar"]:
            handle_cmd_snap(message)
            return
        elif low_text in ["history", "riwayat", "riwayat cctv", "history cctv"]:
            start_live(message.chat.id, "cam")
            return
        elif low_text in ["lock", "kunci", "kunci layar"]:
            handle_cmd_lock(message)
            return
        elif low_text in ["baterai", "battery", "cek baterai"]:
            handle_cmd_battery(message)
            return
        elif low_text in ["sleep", "tidur", "suspend"]:
            handle_cmd_sleep(message)
            return
        elif low_text in ["wifi", "ip", "network", "jaringan", "lokasi", "cek wifi", "cek ip"]:
            handle_cmd_network(message)
            return
        elif low_text.startswith("dengar") or low_text.startswith("rekam") or low_text.startswith("sadap") or low_text.startswith("mic"):
            handle_cmd_record_mic(message)
            return

    # 1. Cek apakah link Spotify (Track atau Playlist) -> jalankan di background thread
    if re.search(SPOTIFY_REGEX, text):
        match = re.search(SPOTIFY_REGEX, text)
        url = match.group(0)
        threading.Thread(target=process_spotify, args=(message, url), daemon=True).start()
        return

    # 2. Cek apakah link YouTube / Shorts -> tampilkan prompt pilihan (Video MP4 atau Audio MP3)
    yt_match = re.search(YOUTUBE_REGEX, text)
    if yt_match:
        url = yt_match.group(0)
        prompt_youtube_choice(message, url)
        return

    # 3. Cek apakah link TikTok -> jalankan di background thread
    if re.search(TIKTOK_REGEX, text):
        match = re.search(TIKTOK_REGEX, text)
        url = match.group(0)
        threading.Thread(target=process_tiktok, args=(message, url), daemon=True).start()
        return

    # 4. Cek apakah link Instagram -> jalankan di background thread
    if re.search(INSTAGRAM_REGEX, text):
        match = re.search(INSTAGRAM_REGEX, text)
        url = match.group(0)
        threading.Thread(target=process_instagram, args=(message, url), daemon=True).start()
        return

    # 5. Threads/X memakai yt-dlp; Threads memerlukan plugin extractor.
    threads_match = re.search(THREADS_REGEX, text, re.IGNORECASE)
    if threads_match:
        threading.Thread(target=process_universal_video, args=(message, threads_match.group(0)), daemon=True).start()
        return
    x_match = re.search(X_REGEX, text, re.IGNORECASE)
    if x_match:
        threading.Thread(target=process_universal_video, args=(message, x_match.group(0)), daemon=True).start()
        return

    # 6. Cek apakah link WhatsApp -> jalankan di background thread
    if re.search(WHATSAPP_REGEX, text):
        match = re.search(WHATSAPP_REGEX, text)
        url = match.group(0)
        threading.Thread(target=process_universal_video, args=(message, url), daemon=True).start()
        return

    # 7. Cek apakah direct link video (.mp4 dll) -> jalankan di background thread
    if re.search(DIRECT_VIDEO_REGEX, text):
        match = re.search(DIRECT_VIDEO_REGEX, text)
        url = match.group(0)
        threading.Thread(target=process_universal_video, args=(message, url), daemon=True).start()
        return

    # 8. Pesan teks biasa (bukan link) -> tampilkan menu panduan langsung
    user_name = message.from_user.first_name or "Pengguna"
    username = f"@{message.from_user.username}" if message.from_user.username else str(message.chat.id)
    log(f"Pesan non-link dari {username}: '{text}'")

    response = (
        f"👋 Halo <b>{user_name}</b>!\n\n"
        f"Pesan <i>\"{text}\"</i> bukan tautan yang didukung.\n"
        f"Untuk mengunduh, kirim tautan Spotify, YouTube, TikTok, Instagram, Threads, X, atau WhatsApp.\n"
        f"Atau ketik <code>/cari nama lagu</code> untuk mencari lagu langsung!\n\n"
        f"Pilih salah satu menu di bawah untuk panduan lengkap:"
    )
    bot.reply_to(
        message,
        response,
        parse_mode="HTML",
        reply_markup=get_main_menu_markup()
    )

if __name__ == "__main__":
    print("\n" + "="*50, flush=True)
    print("   ALL-IN-ONE MULTI DOWNLOADER BOT v6.0 (FAST PARALLEL)", flush=True)
    print("   [Spotify Track/Playlist | TikTok | Instagram | WhatsApp]", flush=True)
    print("   [Auto-Save: C:\\Downloader\\]", flush=True)
    print("="*50, flush=True)
    setup_bot_commands()
    try:
        _cctv_cleanup()
        if _ensure_stream_server():
            log(f"CCTV history server siap di port {STREAM_PORT} (buka /history)")
    except Exception as e:
        log(f"CCTV server gagal start saat boot: {e}")
    log("Bot siap melayani download lagu & video! Tekan Ctrl+C untuk berhenti.\n")
    bot.infinity_polling(timeout=10, long_polling_timeout=5)
