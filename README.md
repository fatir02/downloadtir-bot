# DownloadTIR

DownloadTIR membantu kamu menyimpan video atau audio MP3 dari tautan publik. Misalnya, salin tautan video TikTok milikmu, tempel di aplikasi, cek pratinjau, lalu simpan ke HP.

## Unduh untuk Android

1. Dari HP, buka [rilis terbaru DownloadTIR](https://github.com/fatir02/downloadtir-bot/releases/latest) dan ketuk file `.apk` di bagian **Assets**.
2. Buka file yang sudah diunduh, lalu ketuk **Instal**. Jika diminta, izinkan pemasangan aplikasi dari browser atau pengelola file yang membuka APK.
3. Buka **DownloadTIR** dan pilih menu **Unduh**.

APK mendukung Android 7.0 atau lebih baru dengan prosesor ARM64. Kamu bisa memasangnya langsung dari HP.

## Pilih cara pakai

| Versi | Cara kerja |
| --- | --- |
| **Aplikasi Android** | Memproses tautan langsung di HP dan menyimpan hasil di perangkat. Unduhan biasa bisa dilakukan tanpa login aplikasi dan tanpa menjalankan bot di laptop. |
| **Bot Telegram dan dashboard web** | Bot yang berjalan di komputermu memproses unduhan. Hasilnya bisa diakses dari Telegram atau dashboard web. Komputer harus tetap menyala saat memproses permintaan. |

## Mulai di Android

1. Buka menu **Unduh**, lalu tempel tautan publik dari TikTok, YouTube, Instagram, Threads, atau X.
2. Pilih **Video** atau **Audio MP3**, lalu ketuk **Cari pratinjau**.
3. Periksa hasilnya dan ketuk **Simpan hasil ke HP**. Video dan foto bisa dilihat di Galeri, audio tersimpan di folder Music, dan riwayatnya ada di **Koleksi**.

Kamu juga bisa mencari lagu dari judul atau lirik, atau memakai fitur pengenal lagu dari cuplikan audio. Untuk tautan Spotify publik, aplikasi bisa menampilkan hingga 100 judul dalam satu playlist. Saat memilih versi MP3 di Android, aplikasi mencari rekaman yang cocok di YouTube.

Unduhan dan pencarian memerlukan internet. Dukungan tautan dan pratinjau bisa berubah mengikuti situs sumber. Gunakan DownloadTIR untuk media milikmu atau yang kamu punya izin untuk simpan.

### Alat media offline

Di Android, buka tab **Alat** untuk memotong atau mengompres video, mengekstrak audio, memotong atau mengonversi audio, menyesuaikan volume, dan mengubah tempo. Pilih file dari HP, atur hasilnya, lalu simpan. Hasil edit muncul di **Koleksi** bersama unduhan lokal.

- **Simpan status WhatsApp** memakai pemilih folder Android untuk memberi izin ke `Android/media/com.whatsapp/WhatsApp/Media` (atau folder Media WhatsApp Business). Izin disimpan di HP; foto dan video dari `.Statuses` tampil dalam galeri pratinjau, dapat dibuka, disegarkan, dan disalin ke Koleksi. Kamu juga bisa memilih file yang sudah tersedia di HP.
- **Brankas pribadi** menyimpan media terenkripsi dan memakai PIN, pola, sandi, atau biometrik yang didukung perangkat. Ekspor file penting sebelum menghapus aplikasi atau pindah HP.

### Penyimpanan dan fitur admin

File dan riwayat Android tersimpan di HP secara bawaan. Admin dapat memilih folder Google Drive untuk menyimpan hasil unduhan. Riwayat tetap tersimpan di perangkat.

Untuk memakai menu **Device**, jalankan bot di laptop, sambungkan HP dan laptop ke Wi-Fi yang sama, lalu isi alamat IP laptop dan kata sandi admin bot di pengaturan aplikasi.

## Jalankan bot dan dashboard di Windows

1. Salin [`.env.example`](.env.example) menjadi `.env`. Isi `BOT_TOKEN` dari BotFather di Telegram, `ADMIN_ID` dengan ID Telegram admin, dan `DASHBOARD_PASSWORD` dengan kata sandi dashboard.
2. Jalankan `python -m pip install -r requirements.txt`. Pasang juga `ffmpeg`, `ffprobe`, `yt-dlp`, `spotdl`, dan `parth-dl` agar bisa dipanggil oleh bot.
3. Jalankan [`run_bot.bat`](run_bot.bat). Untuk menjalankan bot di latar belakang, tersedia [`run_silent.vbs`](run_silent.vbs).
4. Di terminal terpisah, buka folder [`dashboard-ui/vite-version`](dashboard-ui/vite-version/), jalankan `npm install` dan `npm run dev`, lalu buka alamat yang ditampilkan Vite.

Dashboard memakai API dari bot Python. Jika ingin menjalankan dashboard dari server cloud, siapkan juga backend dan penyimpanan untuk riwayat serta file unduhan.

## Buat APK Android

Pasang Node.js, Android Studio dengan Android SDK 36, dan JDK 21. Di folder repositori, jalankan perintah berikut di Windows.

```powershell
cd dashboard-ui/vite-version
npm install
npm run android:apk
```

APK debug akan tersedia di `dashboard-ui/vite-version/android/app/build/outputs/apk/debug/app-debug.apk`. Salin ke HP ARM64 untuk memasangnya. Android memerlukan APK dengan tanda tangan yang sama untuk memperbarui aplikasi yang sudah terpasang.

## Kode sumber

- [`bot.py`](bot.py) menjalankan bot Telegram, API dashboard, dan proses unduhan di komputer.
- [`dashboard-ui/vite-version/`](dashboard-ui/vite-version/) berisi dashboard React/Vite dan proyek aplikasi Android berbasis Capacitor.
- Simpan kredensial di `.env`. File konfigurasi lokal, statistik, dan unduhan pribadi dikecualikan dari Git.
- Mesin unduh Android memakai [youtubedl-android](https://github.com/JunkFood02/youtubedl-android) berlisensi GPL-3.0.
