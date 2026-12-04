package id.downloadtir.app;

import android.content.ContentValues;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.ActivityNotFoundException;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Build;
import android.os.BatteryManager;
import android.os.Environment;
import android.os.StatFs;
import android.provider.MediaStore;
import android.provider.DocumentsContract;
import android.webkit.MimeTypeMap;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import org.json.JSONObject;
import com.yausername.youtubedl_android.YoutubeDL;
import com.yausername.youtubedl_android.YoutubeDLException;
import com.yausername.youtubedl_android.YoutubeDLRequest;
import com.yausername.youtubedl_android.YoutubeDL.UpdateChannel;
import com.yausername.youtubedl_android.mapper.VideoInfo;
import com.yausername.ffmpeg.FFmpeg;

import java.io.File;
import java.io.FileInputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.security.MessageDigest;
import java.security.SecureRandom;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

@CapacitorPlugin(name = "DownloadTIR")
public class DownloadTIRPlugin extends Plugin {
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final ExecutorService toolsWorker = Executors.newSingleThreadExecutor();
    private final java.util.Map<String, Uri> statusFiles = new java.util.HashMap<>();
    private File toolInput;
    private String toolInputName;
    private String toolInputId;
    private File toolPreview;
    private String toolPreviewId;
    private boolean toolPreviewSaved;
    private volatile long vaultUntil;
    private final ExecutorService authWorker = Executors.newSingleThreadExecutor();
    private static final String PREFS = "downloadtir.media";
    private static final String KEY_ITEMS = "items";
    private static final String KEY_ADMIN_SALT = "adminSalt";
    private static final String KEY_ADMIN_HASH = "adminHash";
    private static final String KEY_ADMIN_SESSION = "adminSession";
    private static final String KEY_YTDLP_UPDATE = "ytdlpUpdatedAt";
    private static final String KEY_DRIVE_FOLDER = "driveFolderUri";
    private static final String KEY_STATUS_FOLDER = "statusFolderUri";

    @Override
    public void load() {
        super.load();
        // Admin authentication is an app session. A process restart must not leave
        // admin-only controls visible on the public download screen.
        getContext().getSharedPreferences(PREFS, 0).edit().putBoolean(KEY_ADMIN_SESSION, false).apply();
        toolsWorker.execute(this::cleanToolsCache);
        worker.execute(() -> {
            try {
                YoutubeDL.getInstance().init(getContext());
                FFmpeg.getInstance().init(getContext());
                android.content.SharedPreferences prefs = getContext().getSharedPreferences(PREFS, 0);
                long lastUpdate = prefs.getLong(KEY_YTDLP_UPDATE, 0L);
                if (System.currentTimeMillis() - lastUpdate > 12L * 60 * 60 * 1000) {
                    try {
                        YoutubeDL.getInstance().updateYoutubeDL(getContext(), UpdateChannel._NIGHTLY);
                        prefs.edit().putLong(KEY_YTDLP_UPDATE, System.currentTimeMillis()).apply();
                        android.util.Log.i("DownloadTIR", "yt-dlp extractor updated");
                    } catch (Exception updateError) {
                        android.util.Log.w("DownloadTIR", "yt-dlp update skipped; bundled version remains available", updateError);
                    }
                }
            } catch (Exception error) {
                android.util.Log.e("DownloadTIR", "Media engine initialization failed", error);
            }
        });
    }

    @PluginMethod
    public void findRecording(PluginCall call) {
        String query = call.getString("query", "").trim();
        if (query.isEmpty() || query.length() > 500) { call.reject("Judul atau artis tidak valid."); return; }
        worker.execute(() -> {
            try {
                YoutubeDLRequest request = new YoutubeDLRequest("ytsearch1:" + query + " official audio");
                request.addOption("--flat-playlist");
                request.addOption("--dump-json");
                request.addOption("--socket-timeout", "12");
                JSONObject hit = new JSONObject(YoutubeDL.getInstance().execute(request).getOut().trim());
                String id = hit.getString("id");
                if (!id.matches("[A-Za-z0-9_-]{11}")) throw new Exception();
                call.resolve(new JSObject().put("url", "https://www.youtube.com/watch?v=" + id)
                        .put("title", hit.getString("title")));
            } catch (Exception error) {
                call.reject("Rekaman YouTube belum ditemukan. Periksa koneksi atau coba lagi.");
            }
        });
    }

    @PluginMethod
    public void prepareAudio(PluginCall call) {
        String url = call.getString("url", "");
        if (!validUrl(url)) { call.reject("Tautan audio tidak valid."); return; }
        worker.execute(() -> {
            File root = new File(getContext().getCacheDir(), "listen-v2");
            File folder = new File(root, UUID.nameUUIDFromBytes(url.getBytes(StandardCharsets.UTF_8)).toString());
            try {
                File[] cached = folder.listFiles(file -> file.isFile() && file.getName().matches(".+\\.(m4a|mp4|webm|opus)") && file.length() > 0);
                if (cached != null && cached.length == 1) {
                    folder.setLastModified(System.currentTimeMillis());
                    call.resolve(new JSObject().put("path", cached[0].getAbsolutePath()));
                    return;
                }
                File[] previous = root.listFiles(File::isDirectory);
                if (previous != null && previous.length >= 5) {
                    java.util.Arrays.sort(previous, java.util.Comparator.comparingLong(File::lastModified));
                    for (int i = 0; i <= previous.length - 5; i++) deleteTree(previous[i]);
                }
                deleteTree(folder);
                if (!folder.mkdirs()) throw new Exception();
                YoutubeDLRequest request = new YoutubeDLRequest(url);
                request.addOption("--no-playlist");
                request.addOption("-f", "bestaudio[ext=m4a]/bestaudio/best");
                request.addOption("-o", new File(folder, "%(id)s.%(ext)s").getAbsolutePath());
                YoutubeDL.getInstance().execute(request);
                File[] files = folder.listFiles(file -> file.isFile() && file.length() > 0 && !file.getName().endsWith(".part"));
                if (files == null || files.length != 1) throw new Exception();
                call.resolve(new JSObject().put("path", files[0].getAbsolutePath()));
            } catch (Exception error) { call.reject("Pratinjau audio belum bisa dimuat. Coba lagi."); }
        });
    }

    @PluginMethod
    public void preview(PluginCall call) {
        String url = call.getString("url", "").trim();
        if (!validUrl(url)) { call.reject("Masukkan tautan http atau https yang valid."); return; }
        if ("Spotify".equals(platform(url))) {
            call.reject("Spotify melindungi lagu dengan DRM. Pratinjau dan unduhan MP3 dari tautan Spotify tidak tersedia; gunakan unduhan offline resmi di aplikasi Spotify.");
            return;
        }
        worker.execute(() -> {
            try {
                JSObject result = new JSObject();
                if ("TikTok".equals(platform(url))) {
                    JSONObject info = getTikTokInfo(url);
                    result.put("title", info.optString("title", "TikTok Video"));
                    result.put("previewUrl", info.getString("playUrl"));
                    result.put("thumbnailUrl", info.optString("thumbnail", ""));
                    result.put("mediaType", "video");
                } else {
                    YoutubeDLRequest request = new YoutubeDLRequest(url);
                    request.addOption("-f", "best");
                    VideoInfo info = YoutubeDL.getInstance().getInfo(request);
                    result.put("title", info.getTitle());
                    result.put("previewUrl", info.getUrl());
                    result.put("thumbnailUrl", info.getThumbnail());
                    result.put("mediaType", "native");
                }
                result.put("sourceUrl", url);
                result.put("platform", platform(url));
                call.resolve(result);
            } catch (Exception error) {
                call.reject("Tautan ini tidak bisa dipratinjau di mesin unduh Android: " + safeMessage(error));
            }
        });
    }

    @PluginMethod
    public void download(PluginCall call) {
        String url = call.getString("url", "").trim();
        String mode = call.getString("mode", "video");
        String category = platform(url);
        if (!validUrl(url)) { call.reject("Masukkan tautan http atau https yang valid."); return; }
        if ("Spotify".equals(category)) { call.reject("Spotify melindungi lagu dengan DRM. Unduhan MP3 dari tautan Spotify tidak tersedia; gunakan fitur offline resmi Spotify."); return; }
        worker.execute(() -> {
            File workDir = new File(getContext().getCacheDir(), "media-" + UUID.randomUUID());
            if (!workDir.mkdirs()) { call.reject("Tidak bisa menyiapkan folder sementara."); return; }
            try {
                File[] files;
                if ("TikTok".equals(category)) {
                    String mediaUrl = call.getString("mediaUrl", "").trim();
                    String titleText = call.getString("title", "TikTok Video");
                    if (mediaUrl.isEmpty()) {
                        JSONObject info = getTikTokInfo(url);
                        mediaUrl = info.getString("playUrl");
                        titleText = info.optString("title", titleText);
                    }
                    if (!validUrl(mediaUrl)) throw new Exception("URL video hasil pratinjau tidak valid.");
                    File video = new File(workDir, MediaFileNames.fromTitle(titleText, "TikTok Video", ".mp4"));
                    downloadFile(mediaUrl, video);
                    files = new File[]{video};
                } else {
                    String output = new File(workDir, "%(title).180B.%(ext)s").getAbsolutePath();
                    YoutubeDLRequest request = new YoutubeDLRequest(url);
                    request.addOption("--yes-playlist");
                    request.addOption("--playlist-end", "100");
                    request.addOption("--no-mtime");
                    request.addOption("-o", output);
                    if ("audio".equalsIgnoreCase(mode)) {
                        request.addOption("-x");
                        request.addOption("--audio-format", "mp3");
                        request.addOption("--audio-quality", "0");
                    } else {
                        request.addOption("-f", "best[ext=mp4]/best");
                        request.addOption("--merge-output-format", "mp4");
                    }
                    YoutubeDL.getInstance().execute(request);
                    files = workDir.listFiles(file -> file.isFile() && !file.getName().endsWith(".part") && !file.getName().endsWith(".ytdl"));
                }
                if (files == null || files.length == 0) throw new Exception("Mesin unduh tidak menghasilkan file.");
                JSArray savedItems = new JSArray();
                for (File downloaded : files) {
                    JSObject item = call.getBoolean("saveToDrive", false) ? saveToDrive(downloaded, category, url) : saveMedia(downloaded, category, url);
                    saveItem(item);
                    savedItems.put(item);
                }
                JSObject result = new JSObject();
                result.put("items", savedItems);
                result.put("count", savedItems.length());
                call.resolve(result);
            } catch (Exception error) {
                call.reject("Unduhan gagal: " + safeMessage(error));
            } finally {
                deleteTree(workDir);
            }
        });
    }

    @PluginMethod
    public void importRemoteMedia(PluginCall call) {
        String url = call.getString("url", "").trim();
        String filename = new File(call.getString("filename", "media.mp3")).getName();
        String category = call.getString("platform", "Spotify");
        boolean saveToDrive = call.getBoolean("saveToDrive", false);
        if (!validUrl(url) || filename.isEmpty()) { call.reject("Tautan hasil unduhan tidak valid."); return; }
        worker.execute(() -> {
            File temp = new File(getContext().getCacheDir(), "import-" + UUID.randomUUID() + "-" + MediaFileNames.importedAudio(filename));
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection) new URL(url).openConnection();
                connection.setConnectTimeout(20000);
                connection.setReadTimeout(120000);
                connection.setInstanceFollowRedirects(true);
                connection.setRequestProperty("Accept", "audio/*,application/octet-stream,*/*");
                int response = connection.getResponseCode();
                if (response < 200 || response >= 300) throw new Exception("Bot laptop gagal mengirim file (HTTP " + response + ").");
                try (java.io.InputStream input = connection.getInputStream(); OutputStream output = new java.io.FileOutputStream(temp)) {
                    byte[] buffer = new byte[64 * 1024];
                    int read;
                    while ((read = input.read(buffer)) >= 0) output.write(buffer, 0, read);
                }
                if (temp.length() <= 0) throw new Exception("File hasil kosong.");
                JSObject item = saveToDrive ? saveToDrive(temp, category, url) : saveMedia(temp, category, url);
                saveItem(item);
                JSObject result = new JSObject();
                result.put("item", item);
                call.resolve(result);
            } catch (Exception error) {
                call.reject("Gagal menyimpan hasil Spotify ke HP: " + safeMessage(error));
            } finally {
                if (connection != null) connection.disconnect();
                temp.delete();
            }
        });
    }

    @PluginMethod
    public void listMedia(PluginCall call) {
        JSArray items = getItems();
        JSObject result = new JSObject();
        result.put("items", items);
        result.put("history", items);
        call.resolve(result);
    }

    @PluginMethod
    public void appStatus(PluginCall call) {
      try {
        JSArray items = getItems();
        JSObject storage = new JSObject();
        long totalBytes = 0;
        for (int i = 0; i < items.length(); i++) {
            JSONObject item = items.optJSONObject(i);
            if (item == null) continue;
            String category = item.optString("category", "Lainnya");
            JSObject summary = storage.getJSObject(category);
            if (summary == null) summary = new JSObject().put("count", 0).put("size_mb", 0.0);
            summary.put("count", summary.optInt("count") + 1);
            long size = item.optLong("size", 0);
            summary.put("size_mb", summary.optDouble("size_mb") + size / (1024.0 * 1024.0));
            storage.put(category, summary);
            totalBytes += size;
        }
        StatFs disk = new StatFs(Environment.getExternalStorageDirectory().getPath());
        long available = disk.getAvailableBytes();
        Intent battery = getContext().registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        int level = battery == null ? -1 : battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
        int scale = battery == null ? -1 : battery.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
        String batteryText = level >= 0 && scale > 0 ? Math.round(level * 100f / scale) + "%" : "—";
        String network = "Offline";
        ConnectivityManager cm = (ConnectivityManager) getContext().getSystemService(android.content.Context.CONNECTIVITY_SERVICE);
        if (cm != null && cm.getActiveNetwork() != null) {
            NetworkCapabilities caps = cm.getNetworkCapabilities(cm.getActiveNetwork());
            if (caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) network = "Wi-Fi";
            else if (caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) network = "Seluler";
            else if (caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)) network = "Online";
        }
        JSObject result = new JSObject();
        result.put("downloads", items.length());
        result.put("size_mb", totalBytes / (1024.0 * 1024.0));
        result.put("free_gb", Math.round((available / (1024.0 * 1024.0 * 1024.0)) * 10.0) / 10.0);
        result.put("battery", batteryText);
        result.put("network", network);
        result.put("storage", storage);
        call.resolve(result);
      } catch (Exception error) {
        android.util.Log.e("DownloadTIR", "Unable to read device status", error);
        call.reject("Gagal membaca kondisi perangkat. Coba segarkan halaman admin.");
      }
    }

    @PluginMethod
    public void adminState(PluginCall call) {
        android.content.SharedPreferences prefs = getContext().getSharedPreferences(PREFS, 0);
        JSObject state = new JSObject();
        state.put("configured", prefs.contains(KEY_ADMIN_HASH));
        state.put("authenticated", prefs.getBoolean(KEY_ADMIN_SESSION, false));
        state.put("driveFolderConfigured", !prefs.getString(KEY_DRIVE_FOLDER, "").isEmpty());
        call.resolve(state);
    }

    @PluginMethod
    public void chooseDriveFolder(PluginCall call) {
        android.content.SharedPreferences prefs = getContext().getSharedPreferences(PREFS, 0);
        if (!prefs.getBoolean(KEY_ADMIN_SESSION, false)) { call.reject("Masuk admin dulu untuk menghubungkan Google Drive."); return; }
        try {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
            startActivityForResult(call, intent, "driveFolderResult");
        } catch (ActivityNotFoundException error) { call.reject("Pemilih folder Android tidak tersedia di perangkat ini."); }
    }

    @ActivityCallback
    private void driveFolderResult(PluginCall call, ActivityResult result) {
        if (call == null) return;
        if (result == null || result.getResultCode() != android.app.Activity.RESULT_OK || result.getData() == null || result.getData().getData() == null) {
            call.reject("Pemilihan folder Google Drive dibatalkan."); return;
        }
        Uri folder = result.getData().getData();
        try {
            int flags = result.getData().getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            getContext().getContentResolver().takePersistableUriPermission(folder, flags);
            getContext().getSharedPreferences(PREFS, 0).edit().putString(KEY_DRIVE_FOLDER, folder.toString()).apply();
            call.resolve(new JSObject().put("uri", folder.toString()).put("name", "Folder Google Drive terpilih"));
        } catch (Exception error) { call.reject("Izin folder tidak dapat disimpan. Pilih folder Drive lagi."); }
    }

    @PluginMethod
    public void setupAdmin(PluginCall call) {
        String password = call.getString("password", "");
        if (password.length() < 8) { call.reject("Kata sandi harus sedikitnya 8 karakter."); return; }
        android.content.SharedPreferences prefs = getContext().getSharedPreferences(PREFS, 0);
        if (prefs.contains(KEY_ADMIN_HASH)) { call.reject("Kata sandi admin sudah dibuat."); return; }
        authWorker.execute(() -> {
            try {
                byte[] salt = new byte[16];
                new SecureRandom().nextBytes(salt);
                String encodedSalt = android.util.Base64.encodeToString(salt, android.util.Base64.NO_WRAP);
                String hash = passwordHash(password, salt);
                prefs.edit().putString(KEY_ADMIN_SALT, encodedSalt).putString(KEY_ADMIN_HASH, hash).putBoolean(KEY_ADMIN_SESSION, true).apply();
                call.resolve();
            } catch (Exception error) { call.reject("Gagal mengatur kata sandi admin."); }
        });
    }

    @PluginMethod
    public void loginAdmin(PluginCall call) {
        String password = call.getString("password", "");
        android.content.SharedPreferences prefs = getContext().getSharedPreferences(PREFS, 0);
        authWorker.execute(() -> {
            try {
                String saltText = prefs.getString(KEY_ADMIN_SALT, "");
                String expected = prefs.getString(KEY_ADMIN_HASH, "");
                if (saltText.isEmpty() || expected.isEmpty()) { call.reject("Atur kata sandi admin terlebih dahulu."); return; }
                byte[] salt = android.util.Base64.decode(saltText, android.util.Base64.NO_WRAP);
                boolean matches = MessageDigest.isEqual(expected.getBytes(java.nio.charset.StandardCharsets.UTF_8), passwordHash(password, salt).getBytes(java.nio.charset.StandardCharsets.UTF_8));
                if (!matches) { call.reject("Kata sandi admin tidak cocok."); return; }
                prefs.edit().putBoolean(KEY_ADMIN_SESSION, true).apply();
                call.resolve();
            } catch (Exception error) { call.reject("Gagal memeriksa kata sandi admin."); }
        });
    }

    @PluginMethod
    public void logoutAdmin(PluginCall call) {
        getContext().getSharedPreferences(PREFS, 0).edit().putBoolean(KEY_ADMIN_SESSION, false).apply();
        call.resolve();
    }

    private static String passwordHash(String password, byte[] salt) throws Exception {
        PBEKeySpec spec = new PBEKeySpec(password.toCharArray(), salt, 180000, 256);
        try {
            byte[] hash = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
            return android.util.Base64.encodeToString(hash, android.util.Base64.NO_WRAP);
        } finally { spec.clearPassword(); }
    }

    @PluginMethod
    public synchronized void deleteMedia(PluginCall call) {
        String id = call.getString("id", "");
        JSArray oldItems = getItems();
        JSArray kept = new JSArray();
        boolean found = false;
        for (int i = 0; i < oldItems.length(); i++) {
            JSONObject item = oldItems.optJSONObject(i);
            if (item == null) continue;
            if (id.equals(item.optString("id"))) {
                found = true;
                try { getContext().getContentResolver().delete(Uri.parse(item.getString("uri")), null, null); }
                catch (Exception error) { call.reject("File tidak bisa dihapus dari penyimpanan HP."); return; }
            } else kept.put(item);
        }
        if (!found) { call.reject("File tidak ditemukan."); return; }
        getContext().getSharedPreferences(PREFS, 0).edit().putString(KEY_ITEMS, kept.toString()).apply();
        call.resolve();
    }

    @PluginMethod
    public void openMedia(PluginCall call) {
        try {
            String id = call.getString("id", "");
            JSArray items = getItems();
            for (int i = 0; i < items.length(); i++) {
                JSONObject item = items.optJSONObject(i);
                if (item != null && id.equals(item.optString("id"))) {
                    Intent intent = new Intent(Intent.ACTION_VIEW);
                    intent.setDataAndType(Uri.parse(item.getString("uri")), item.getString("mimeType"));
                    intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
                    getContext().startActivity(intent);
                    call.resolve();
                    return;
                }
            }
            call.reject("File tidak ditemukan.");
        } catch (Exception error) { call.reject("File tidak bisa dibuka."); }
    }

    @PluginMethod
    public void getCollectionThumbnail(PluginCall call) {
        toolsWorker.execute(() -> {
            android.graphics.Bitmap bitmap = null;
            try {
                JSONObject item = collectionItem(call);
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q && "Video".equals(item.optString("mediaType"))) {
                    Uri source = Uri.parse(item.getString("uri"));
                    bitmap = getContext().getContentResolver().loadThumbnail(source, new android.util.Size(240, 136), null);
                    java.io.ByteArrayOutputStream data = new java.io.ByteArrayOutputStream();
                    if (bitmap.compress(android.graphics.Bitmap.CompressFormat.JPEG, 75, data)) {
                        String encoded = android.util.Base64.encodeToString(data.toByteArray(), android.util.Base64.NO_WRAP);
                        call.resolve(new JSObject().put("thumbnail", "data:image/jpeg;base64," + encoded));
                        return;
                    }
                }
            } catch (Exception ignored) {
                // The file may have been moved or the provider may not offer thumbnails.
            } finally {
                if (bitmap != null) bitmap.recycle();
            }
            call.resolve(new JSObject());
        });
    }

    @PluginMethod
    public void saveCollectionCopy(PluginCall call) {
        try {
            JSONObject item = collectionItem(call);
            Uri source = Uri.parse(item.getString("uri"));
            // Verify that the input is still present before creating an output document.
            toolsWorker.execute(() -> {
                try (java.io.InputStream input = openInput(source)) {
                    String name = item.getString("name");
                    Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType(item.optString("mimeType", "application/octet-stream"));
                    int dot = name.lastIndexOf('.');
                    String extension = dot > 0 && name.substring(dot).matches("\\.[a-zA-Z0-9]{1,12}") ? name.substring(dot) : "";
                    String stem = extension.isEmpty() ? name : name.substring(0, dot);
                    intent.putExtra(Intent.EXTRA_TITLE, MediaFileNames.fromTitle(stem, "Media", extension));
                    getActivity().runOnUiThread(() -> {
                        try { startActivityForResult(call, intent, "collectionCopySelection"); }
                        catch (ActivityNotFoundException error) { call.reject("Pemilih tujuan tidak tersedia."); }
                    });
                } catch (Exception error) {
                    call.reject("File asli tidak ditemukan. Jika masih ada tautannya, gunakan Unduh lagi.");
                }
            });
        } catch (Exception error) {
            call.reject("File tidak ditemukan di Koleksi HP.");
        }
    }

    @ActivityCallback
    private void collectionCopySelection(PluginCall call, ActivityResult result) {
        Uri destination = selectedUri(call, result);
        if (destination == null) return;
        toolsWorker.execute(() -> {
            try {
                JSONObject item = collectionItem(call);
                Uri source = Uri.parse(item.getString("uri"));
                if (source.equals(destination)) throw new java.io.IOException("Pilih tujuan yang berbeda dari file asli.");
                try (java.io.InputStream input = openInput(source);
                     OutputStream out = getContext().getContentResolver().openOutputStream(destination, "w")) {
                    if (out == null) throw new java.io.IOException("File tujuan tidak dapat dibuka.");
                    copy(input, out);
                }
                call.resolve(new JSObject().put("name", item.getString("name")));
            } catch (Exception error) {
                call.reject("Salinan gagal disimpan. Periksa ruang penyimpanan dan lokasi yang dipilih.");
            }
        });
    }

    private JSONObject collectionItem(PluginCall call) throws java.io.IOException {
        String id = call.getString("id", "");
        JSArray items = getItems();
        for (int i = 0; i < items.length(); i++) {
            JSONObject item = items.optJSONObject(i);
            if (item != null && id.equals(item.optString("id")) && !"Google Drive".equals(item.optString("storage"))) return item;
        }
        throw new java.io.IOException("File tidak ditemukan di Koleksi HP.");
    }

    @PluginMethod
    public void pickToolMedia(PluginCall call) {
        pickDocument(call, call.getBoolean("videoOnly", false) ? "video/*" : "*/*", false, "toolSelection");
    }

    @ActivityCallback
    private void toolSelection(PluginCall call, ActivityResult result) {
        Uri uri = selectedUri(call, result);
        if (uri != null) toolsWorker.execute(() -> {
            File staged = null;
            try {
                String name = documentName(uri);
                String mime = documentMime(uri, name);
                if (!mime.startsWith("video/") && !mime.startsWith("audio/")) {
                    throw new java.io.IOException("Pilih file audio atau video.");
                }
                String extension = name.lastIndexOf('.') > 0 ? name.substring(name.lastIndexOf('.')) : "";
                if (!extension.matches("\\.[a-zA-Z0-9]{1,12}")) extension = ".media";
                File dir = new File(getContext().getCacheDir(), "tool-input");
                if (!dir.isDirectory() && !dir.mkdirs()) throw new java.io.IOException("Penyimpanan sementara tidak tersedia.");
                staged = File.createTempFile("input-", extension, dir);
                try (java.io.InputStream input = openInput(uri); java.io.OutputStream out = new java.io.FileOutputStream(staged)) {
                    copy(input, out);
                }
                double duration = 0;
                try {
                    android.media.MediaMetadataRetriever info = new android.media.MediaMetadataRetriever();
                    try {
                        info.setDataSource(staged.getPath());
                        String millis = info.extractMetadata(android.media.MediaMetadataRetriever.METADATA_KEY_DURATION);
                        if (millis != null) duration = Double.parseDouble(millis) / 1000;
                    } finally { info.release(); }
                } catch (Exception ignored) {
                    // FFmpeg can decode formats that the Android metadata reader does not support.
                }
                clearToolPreview();
                clearToolInput();
                toolInput = staged;
                toolInputName = name;
                toolInputId = UUID.randomUUID().toString();
                call.resolve(new JSObject().put("id", toolInputId).put("name", name).put("mime", mime)
                        .put("path", staged.getPath()).put("size", staged.length()).put("duration", duration));
            } catch (Exception error) {
                if (staged != null) staged.delete();
                call.reject(toolError(error));
            }
        });
    }

    @PluginMethod
    public void clearToolMedia(PluginCall call) {
        toolsWorker.execute(() -> {
            if (call.getString("id", "").equals(toolInputId)) {
                clearToolPreview();
                clearToolInput();
            }
            call.resolve();
        });
    }

    private void cleanToolsCache() {
        File[] directories = getContext().getCacheDir().listFiles((dir, name) -> name.equals("tool-input")
                || name.startsWith("edit-") || name.startsWith("status-"));
        if (directories == null) return;
        for (File directory : directories) {
            File[] files = directory.listFiles();
            if (files == null) continue;
            for (File file : files) file.delete();
            directory.delete();
        }
    }

    private void clearToolInput() {
        if (toolInput != null) toolInput.delete();
        toolInput = null;
        toolInputId = null;
        toolInputName = null;
    }

    private void clearToolPreview() {
        if (toolPreview != null) {
            File directory = toolPreview.getParentFile();
            toolPreview.delete();
            if (directory != null) {
                new File(directory, "ffmpeg.log").delete();
                directory.delete();
            }
        }
        toolPreview = null;
        toolPreviewId = null;
        toolPreviewSaved = false;
    }

    @PluginMethod
    public void processToolMedia(PluginCall call) {
        toolsWorker.execute(() -> {
            File directory = null;
            File output = null;
            File log = null;
            boolean ready = false;
            try {
                if (toolInput == null || !call.getString("id", "").equals(toolInputId)) {
                    throw new java.io.IOException("Pilih file media lagi.");
                }
                clearToolPreview();
                String operation = call.getString("operation", "");
                String format = call.getString("format", "");
                String extension = OfflineMediaTools.extension(operation, format);
                java.util.List<String> options = OfflineMediaTools.arguments(operation, format,
                        call.getDouble("start", 0.0), call.getDouble("end", 0.0), call.getDouble("value", 0.0));
                directory = new File(getContext().getCacheDir(), "edit-" + UUID.randomUUID());
                if (!directory.mkdir()) throw new java.io.IOException("Penyimpanan sementara tidak tersedia.");
                String stem = toolInputName.replaceFirst("\\.[^./]+$", "");
                output = new File(directory, MediaFileNames.fromTitle(stem + " - " + toolSuffix(operation), "Media", "." + extension));
                log = new File(directory, "ffmpeg.log");
                OfflineMediaTools.run(getContext(), toolInput, output, options, log);
                toolPreview = output;
                toolPreviewId = UUID.randomUUID().toString();
                toolPreviewSaved = false;
                ready = true;
                call.resolve(new JSObject().put("preview", new JSObject()
                        .put("id", toolPreviewId).put("name", output.getName())
                        .put("mime", mimeType(output.getName())).put("path", output.getPath())
                        .put("size", output.length()).put("duration", 0))
                        .put("sourceSize", toolInput.length()));
            } catch (Exception error) {
                call.reject(toolError(error));
            } finally {
                if (log != null) log.delete();
                if (!ready) {
                    if (output != null) output.delete();
                    if (directory != null) directory.delete();
                }
            }
        });
    }

    @PluginMethod
    public void saveProcessedToolMedia(PluginCall call) {
        toolsWorker.execute(() -> {
            try {
                if (toolPreview == null || !call.getString("id", "").equals(toolPreviewId)) {
                    throw new java.io.IOException("Pratinjau sudah tidak tersedia. Proses media lagi.");
                }
                if (toolPreviewSaved) throw new java.io.IOException("Hasil ini sudah disimpan.");
                JSObject item = saveToolOutput(toolPreview, "Alat");
                saveItem(item);
                toolPreviewSaved = true;
                call.resolve(new JSObject().put("item", item));
            } catch (Exception error) {
                call.reject(toolError(error));
            }
        });
    }

    @PluginMethod
    public void discardProcessedToolMedia(PluginCall call) {
        toolsWorker.execute(() -> {
            if (toolPreview != null && call.getString("id", "").equals(toolPreviewId)) clearToolPreview();
            call.resolve();
        });
    }

    private static String toolSuffix(String operation) {
        switch (operation) {
            case "trim-audio":
            case "trim-video": return "potong";
            case "compress": return "kompres";
            case "extract": return "ekstrak audio";
            case "convert": return "konversi";
            case "volume": return "volume";
            case "normalize": return "normalisasi";
            default: return "kecepatan";
        }
    }

    private JSObject saveToolOutput(File source, String category) throws Exception {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) return saveMedia(source, category, "");
        File base = getContext().getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
        if (base == null) throw new java.io.IOException("Penyimpanan HP tidak tersedia.");
        File directory = new File(base, UUID.randomUUID().toString());
        if (!directory.mkdir()) throw new java.io.IOException("Folder hasil tidak dapat dibuat.");
        File target = new File(directory, source.getName());
        try {
            try (FileInputStream input = new FileInputStream(source); OutputStream out = new java.io.FileOutputStream(target)) {
                copy(input, out);
            }
            String mime = mimeType(target.getName());
            Uri uri = androidx.core.content.FileProvider.getUriForFile(getContext(), getContext().getPackageName() + ".fileprovider", target);
            return new JSObject().put("id", UUID.randomUUID().toString()).put("name", target.getName())
                    .put("category", category).put("mediaType", mediaLabel(mime)).put("mimeType", mime)
                    .put("uri", uri.toString()).put("size", target.length()).put("modified", System.currentTimeMillis())
                    .put("sourceUrl", "");
        } catch (Exception error) {
            target.delete();
            directory.delete();
            throw error;
        }
    }

    @PluginMethod
    public void chooseStatusFolder(PluginCall call) {
        try {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
            String saved = getContext().getSharedPreferences(PREFS, 0).getString(KEY_STATUS_FOLDER, "");
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !saved.isEmpty()) {
                intent.putExtra(DocumentsContract.EXTRA_INITIAL_URI, Uri.parse(saved));
            }
            startActivityForResult(call, intent, "statusFolderSelection");
        } catch (ActivityNotFoundException error) { call.reject("Pemilih folder tidak tersedia."); }
    }

    @ActivityCallback
    private void statusFolderSelection(PluginCall call, ActivityResult result) {
        Uri tree = selectedUri(call, result);
        if (tree != null) {
            try {
                getContext().getContentResolver().takePersistableUriPermission(tree, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                getContext().getSharedPreferences(PREFS, 0).edit().putString(KEY_STATUS_FOLDER, tree.toString()).apply();
                toolsWorker.execute(() -> resolveStatusFiles(call, tree));
            } catch (Exception error) { call.reject("Izin folder tidak bisa disimpan. Pilih folder Media WhatsApp lagi."); }
        }
    }

    @PluginMethod
    public void listStatusFiles(PluginCall call) {
        String saved = getContext().getSharedPreferences(PREFS, 0).getString(KEY_STATUS_FOLDER, "");
        if (saved.isEmpty()) { call.resolve(new JSObject().put("connected", false).put("items", new JSArray())); return; }
        toolsWorker.execute(() -> resolveStatusFiles(call, Uri.parse(saved)));
    }

    private void resolveStatusFiles(PluginCall call, Uri tree) {
        try {
            statusFiles.clear();
            java.util.List<JSObject> files = findStatuses(tree, DocumentsContract.getTreeDocumentId(tree), 0);
            files.sort((left, right) -> Long.compare(right.optLong("modified"), left.optLong("modified")));
            JSArray items = new JSArray();
            for (JSObject file : files) items.put(file);
            call.resolve(new JSObject().put("connected", true).put("items", items));
        } catch (Exception error) { call.reject("Folder status tidak bisa dibaca. Pilih folder Media WhatsApp lagi."); }
    }

    private java.util.List<JSObject> findStatuses(Uri tree, String parent, int depth) throws Exception {
        String[] columns = {DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE, DocumentsContract.Document.COLUMN_LAST_MODIFIED};
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parent);
        java.util.List<JSObject> items = new java.util.ArrayList<>();
        boolean inStatuses = parent.toLowerCase(java.util.Locale.ROOT).endsWith(".statuses");
        try (android.database.Cursor rows = getContext().getContentResolver().query(children, columns, null, null, null)) {
            if (rows == null) throw new java.io.IOException("Folder tidak terbaca.");
            while (rows.moveToNext()) {
                String id = rows.getString(0);
                String name = rows.getString(1);
                String mime = rows.getString(2);
                if (name == null || mime == null) continue;
                if (!inStatuses && depth < 3 && DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)
                        && (".Statuses".equalsIgnoreCase(name) || "Media".equalsIgnoreCase(name)
                        || "WhatsApp".equalsIgnoreCase(name) || "WhatsApp Business".equalsIgnoreCase(name))) {
                    return findStatuses(tree, id, depth + 1);
                }
                if (!inStatuses || !(mime.startsWith("image/") || mime.startsWith("video/"))) continue;
                String token = UUID.randomUUID().toString();
                Uri document = DocumentsContract.buildDocumentUriUsingTree(tree, id);
                statusFiles.put(token, document);
                items.add(new JSObject().put("id", token).put("name", name).put("mime", mime)
                        .put("modified", rows.getLong(3)).put("preview", statusThumbnail(document, mime)));
            }
        }
        return items;
    }

    private String statusThumbnail(Uri uri, String mime) {
        android.graphics.Bitmap bitmap = null;
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                try {
                    bitmap = getContext().getContentResolver().loadThumbnail(uri, new android.util.Size(240, 240), null);
                } catch (Exception ignored) { }
            }
            if (bitmap == null && mime.startsWith("image/")) {
                android.graphics.BitmapFactory.Options options = new android.graphics.BitmapFactory.Options();
                options.inJustDecodeBounds = true;
                try (java.io.InputStream input = openInput(uri)) { android.graphics.BitmapFactory.decodeStream(input, null, options); }
                options.inJustDecodeBounds = false;
                options.inSampleSize = Math.max(1, Math.min(options.outWidth, options.outHeight) / 240);
                try (java.io.InputStream input = openInput(uri)) { bitmap = android.graphics.BitmapFactory.decodeStream(input, null, options); }
            }
            if (bitmap == null && mime.startsWith("video/")) {
                android.media.MediaMetadataRetriever video = new android.media.MediaMetadataRetriever();
                try {
                    video.setDataSource(getContext(), uri);
                    bitmap = video.getFrameAtTime(0);
                } finally { video.release(); }
            }
            if (bitmap == null) return "";
            int width = bitmap.getWidth();
            int height = bitmap.getHeight();
            int scaledWidth = Math.max(1, Math.round(width * Math.min(1f, 240f / Math.max(width, height))));
            int scaledHeight = Math.max(1, Math.round(height * Math.min(1f, 240f / Math.max(width, height))));
            if (scaledWidth != width || scaledHeight != height) {
                android.graphics.Bitmap smaller = android.graphics.Bitmap.createScaledBitmap(bitmap, scaledWidth, scaledHeight, true);
                bitmap.recycle();
                bitmap = smaller;
            }
            java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
            bitmap.compress(android.graphics.Bitmap.CompressFormat.JPEG, 72, bytes);
            return "data:image/jpeg;base64," + android.util.Base64.encodeToString(bytes.toByteArray(), android.util.Base64.NO_WRAP);
        } catch (Exception error) {
            return "";
        } finally {
            if (bitmap != null) bitmap.recycle();
        }
    }

    @PluginMethod
    public void openStatusFile(PluginCall call) {
        toolsWorker.execute(() -> {
            Uri uri = statusFiles.get(call.getString("id", ""));
            if (uri == null) { call.reject("Status tidak ditemukan. Segarkan daftar lalu coba lagi."); return; }
            String mime = documentMime(uri, documentName(uri));
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(uri, mime);
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            getActivity().runOnUiThread(() -> {
                try { getActivity().startActivity(intent); call.resolve(); }
                catch (ActivityNotFoundException error) { call.reject("Tidak ada aplikasi untuk membuka status ini."); }
            });
        });
    }

    @PluginMethod
    public void importStatus(PluginCall call) {
        pickDocument(call, "*/*", false, "statusFileSelection");
    }

    @ActivityCallback
    private void statusFileSelection(PluginCall call, ActivityResult result) {
        Uri uri = selectedUri(call, result);
        if (uri != null) toolsWorker.execute(() -> saveStatus(call, uri));
    }

    @PluginMethod
    public void saveStatusFile(PluginCall call) {
        toolsWorker.execute(() -> saveStatus(call, statusFiles.get(call.getString("id", ""))));
    }

    private void saveStatus(PluginCall call, Uri uri) {
        File directory = null;
        File copy = null;
        try {
            if (uri == null) throw new java.io.IOException("Pilih folder atau file status lagi.");
            String name = documentName(uri);
            String mime = documentMime(uri, name);
            if (!(mime.startsWith("image/") || mime.startsWith("video/"))) throw new java.io.IOException("Pilih foto atau video.");
            String extension = MimeTypeMap.getSingleton().getExtensionFromMimeType(mime);
            if (extension == null) throw new java.io.IOException("Format status ini tidak didukung.");
            directory = new File(getContext().getCacheDir(), "status-" + UUID.randomUUID());
            if (!directory.mkdir()) throw new java.io.IOException("Penyimpanan sementara tidak tersedia.");
            copy = new File(directory, MediaFileNames.fromTitle(name.replaceFirst("\\.[^./]+$", ""), "Status", "." + extension));
            try (java.io.InputStream input = openInput(uri); OutputStream out = new java.io.FileOutputStream(copy)) {
                copy(input, out);
            }
            if (copy.length() == 0) throw new java.io.IOException("File status kosong.");
            JSObject item = saveToolOutput(copy, "WhatsApp");
            saveItem(item);
            call.resolve(new JSObject().put("item", item));
        } catch (Exception error) {
            call.reject(toolError(error));
        } finally {
            if (copy != null) copy.delete();
            if (directory != null) directory.delete();
        }
    }

    @PluginMethod
    public void unlockVault(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            android.app.KeyguardManager security = getContext().getSystemService(android.app.KeyguardManager.class);
            if (security == null || !security.isDeviceSecure()) {
                call.reject("Atur PIN, pola, atau kata sandi layar kunci HP terlebih dahulu.");
                return;
            }
            if (Build.VERSION.SDK_INT >= 30) {
                try {
                    new android.hardware.biometrics.BiometricPrompt.Builder(getActivity())
                            .setTitle("Buka brankas DownloadTIR")
                            .setAllowedAuthenticators(android.hardware.biometrics.BiometricManager.Authenticators.BIOMETRIC_STRONG
                                    | android.hardware.biometrics.BiometricManager.Authenticators.DEVICE_CREDENTIAL)
                            .build().authenticate(new android.os.CancellationSignal(), getContext().getMainExecutor(),
                                    new android.hardware.biometrics.BiometricPrompt.AuthenticationCallback() {
                                        @Override
                                        public void onAuthenticationSucceeded(android.hardware.biometrics.BiometricPrompt.AuthenticationResult result) {
                                            vaultUnlocked(call);
                                        }

                                        @Override
                                        public void onAuthenticationError(int code, CharSequence error) {
                                            call.reject("Brankas belum dibuka. " + error);
                                        }
                                    });
                } catch (Exception error) { call.reject("Autentikasi layar kunci belum tersedia."); }
                return;
            }
            Intent intent = security.createConfirmDeviceCredentialIntent("Buka brankas DownloadTIR", "Konfirmasi layar kunci HP.");
            if (intent == null) { call.reject("Layar kunci belum siap."); return; }
            startActivityForResult(call, intent, "vaultCredential");
        });
    }

    @ActivityCallback
    private void vaultCredential(PluginCall call, ActivityResult result) {
        if (call == null) return;
        if (result != null && result.getResultCode() == android.app.Activity.RESULT_OK) vaultUnlocked(call);
        else call.reject("Brankas belum dibuka.");
    }

    private void vaultUnlocked(PluginCall call) {
        vaultUntil = android.os.SystemClock.elapsedRealtime() + PrivateMediaVault.AUTH_SECONDS * 1000L;
        toolsWorker.execute(() -> {
            try {
                call.resolve(new JSObject().put("items", vaultItems()).put("seconds", PrivateMediaVault.AUTH_SECONDS));
            } catch (Exception error) {
                vaultUntil = 0;
                call.reject("Brankas tidak bisa dibuka dengan kunci perangkat saat ini.");
            }
        });
    }

    @PluginMethod
    public void lockVault(PluginCall call) {
        vaultUntil = 0;
        call.resolve();
    }

    private void requireVault() throws java.io.IOException {
        if (android.os.SystemClock.elapsedRealtime() >= vaultUntil) throw new java.io.IOException("Buka kunci brankas lagi.");
    }

    private JSArray vaultItems() throws Exception {
        PrivateMediaVault store = new PrivateMediaVault(getContext());
        File[] files = store.entries();
        java.util.Arrays.sort(files, (left, right) -> Long.compare(right.lastModified(), left.lastModified()));
        JSArray items = new JSArray();
        for (File file : files) {
            String id = store.id(file);
            JSONObject metadata = store.metadata(id);
            items.put(new JSObject().put("id", id).put("name", metadata.getString("name")));
        }
        return items;
    }

    @PluginMethod
    public void addVaultMedia(PluginCall call) {
        try {
            requireVault();
            pickDocument(call, "*/*", call.getBoolean("move", false), "vaultMediaSelection");
        } catch (Exception error) { call.reject(toolError(error)); }
    }

    @ActivityCallback
    private void vaultMediaSelection(PluginCall call, ActivityResult result) {
        Uri uri = selectedUri(call, result);
        if (uri != null) toolsWorker.execute(() -> {
            try {
                requireVault();
                String name = documentName(uri);
                String mime = documentMime(uri, name);
                if (!(mime.startsWith("image/") || mime.startsWith("video/") || mime.startsWith("audio/"))) {
                    throw new java.io.IOException("Pilih foto, video, atau audio untuk brankas.");
                }
                try (java.io.InputStream input = openInput(uri)) {
                    new PrivateMediaVault(getContext()).add(input, name, mime);
                }
                boolean moved = false;
                if (call.getBoolean("move", false)) {
                    try { moved = DocumentsContract.deleteDocument(getContext().getContentResolver(), uri); }
                    catch (Exception ignored) { }
                }
                call.resolve(new JSObject().put("items", vaultItems()).put("moved", moved));
            } catch (Exception error) { call.reject(toolError(error)); }
        });
    }

    @PluginMethod
    public void exportVaultMedia(PluginCall call) {
        toolsWorker.execute(() -> {
            try {
                requireVault();
                JSONObject metadata = new PrivateMediaVault(getContext()).metadata(call.getString("id", ""));
                Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType(metadata.getString("mime"));
                intent.putExtra(Intent.EXTRA_TITLE, metadata.getString("name"));
                getActivity().runOnUiThread(() -> {
                    try { startActivityForResult(call, intent, "vaultExportSelection"); }
                    catch (ActivityNotFoundException error) { call.reject("Pemilih tujuan tidak tersedia."); }
                });
            } catch (Exception error) { call.reject(toolError(error)); }
        });
    }

    @ActivityCallback
    private void vaultExportSelection(PluginCall call, ActivityResult result) {
        Uri uri = selectedUri(call, result);
        if (uri != null) toolsWorker.execute(() -> {
            try {
                requireVault();
                try (OutputStream output = getContext().getContentResolver().openOutputStream(uri, "w")) {
                    if (output == null) throw new java.io.IOException("File tujuan tidak dapat dibuka.");
                    new PrivateMediaVault(getContext()).export(call.getString("id", ""), output);
                }
                call.resolve();
            } catch (Exception error) {
                try { DocumentsContract.deleteDocument(getContext().getContentResolver(), uri); }
                catch (Exception ignored) { }
                call.reject(toolError(error));
            }
        });
    }

    @PluginMethod
    public void deleteVaultMedia(PluginCall call) {
        toolsWorker.execute(() -> {
            try {
                requireVault();
                new PrivateMediaVault(getContext()).delete(call.getString("id", ""));
                call.resolve(new JSObject().put("items", vaultItems()));
            } catch (Exception error) { call.reject(toolError(error)); }
        });
    }

    private void pickDocument(PluginCall call, String mime, boolean write, String callback) {
        try {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType(mime);
            if ("*/*".equals(mime)) {
                String[] formats = callback.equals("toolSelection") ? new String[]{"video/*", "audio/*"}
                        : callback.equals("statusFileSelection") ? new String[]{"video/*", "image/*"}
                        : new String[]{"video/*", "image/*", "audio/*"};
                intent.putExtra(Intent.EXTRA_MIME_TYPES, formats);
            }
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | (write ? Intent.FLAG_GRANT_WRITE_URI_PERMISSION : 0));
            startActivityForResult(call, intent, callback);
        } catch (ActivityNotFoundException error) { call.reject("Pemilih file Android tidak tersedia."); }
    }

    private Uri selectedUri(PluginCall call, ActivityResult result) {
        if (call == null) return null;
        if (result == null || result.getResultCode() != android.app.Activity.RESULT_OK || result.getData() == null
                || result.getData().getData() == null) {
            call.reject("Pemilihan dibatalkan.");
            return null;
        }
        return result.getData().getData();
    }

    private String documentName(Uri uri) {
        try (android.database.Cursor cursor = getContext().getContentResolver().query(uri,
                new String[]{android.provider.OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst() && cursor.getString(0) != null) return cursor.getString(0);
        }
        return "Media";
    }

    private String documentMime(Uri uri, String name) {
        String mime = getContext().getContentResolver().getType(uri);
        return mime == null || "application/octet-stream".equals(mime) ? mimeType(name) : mime;
    }

    private java.io.InputStream openInput(Uri uri) throws Exception {
        java.io.InputStream input = getContext().getContentResolver().openInputStream(uri);
        if (input == null) throw new java.io.IOException("File sumber tidak bisa dibuka.");
        return input;
    }

    private static void copy(java.io.InputStream input, OutputStream output) throws java.io.IOException {
        byte[] buffer = new byte[64 * 1024];
        int size;
        while ((size = input.read(buffer)) != -1) output.write(buffer, 0, size);
    }

    private static String mediaLabel(String mime) {
        if (mime.startsWith("audio/")) return "Audio";
        if (mime.startsWith("image/")) return "Pictures";
        return "Video";
    }

    private static String toolError(Exception error) {
        if (error instanceof java.io.IOException || error instanceof IllegalArgumentException) {
            String message = error.getMessage();
            if (message != null && !message.contains("/")) return message;
        }
        return "File tidak bisa diproses. Periksa izin, format, dan ruang penyimpanan.";
    }

    private JSArray getItems() {
        try { return new JSArray(getContext().getSharedPreferences(PREFS, 0).getString(KEY_ITEMS, "[]")); }
        catch (Exception error) { return new JSArray(); }
    }

    private synchronized void saveItem(JSObject item) {
        JSArray items = getItems();
        items.put(item);
        getContext().getSharedPreferences(PREFS, 0).edit().putString(KEY_ITEMS, items.toString()).apply();
    }

    private JSObject saveMedia(File downloaded, String category, String url) throws Exception {
        String mime = mimeType(downloaded.getName());
        Uri collection = mime.startsWith("audio/") ? MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
                : (mime.startsWith("image/") ? MediaStore.Images.Media.EXTERNAL_CONTENT_URI : MediaStore.Video.Media.EXTERNAL_CONTENT_URI);
        String relative = mime.startsWith("audio/") ? Environment.DIRECTORY_MUSIC + "/DownloadTIR/" + category
                : (mime.startsWith("image/") ? Environment.DIRECTORY_PICTURES : Environment.DIRECTORY_MOVIES) + "/DownloadTIR/" + category;
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, downloaded.getName());
        values.put(MediaStore.MediaColumns.MIME_TYPE, mime);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            values.put(MediaStore.MediaColumns.RELATIVE_PATH, relative);
            values.put(MediaStore.MediaColumns.IS_PENDING, 1);
        }
        Uri saved = getContext().getContentResolver().insert(collection, values);
        if (saved == null) throw new Exception("Android tidak bisa membuat file di penyimpanan media.");
        try (FileInputStream input = new FileInputStream(downloaded); OutputStream outputStream = getContext().getContentResolver().openOutputStream(saved)) {
            if (outputStream == null) throw new Exception("Android tidak bisa membuka file tujuan.");
            byte[] buffer = new byte[64 * 1024];
            int read;
            while ((read = input.read(buffer)) >= 0) outputStream.write(buffer, 0, read);
        } catch (Exception copyError) {
            getContext().getContentResolver().delete(saved, null, null);
            throw copyError;
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            ContentValues published = new ContentValues();
            published.put(MediaStore.MediaColumns.IS_PENDING, 0);
            getContext().getContentResolver().update(saved, published, null, null);
        }
        JSObject item = new JSObject();
        item.put("id", UUID.randomUUID().toString());
        item.put("name", downloaded.getName());
        item.put("category", category);
        item.put("mediaType", mime.startsWith("audio/") ? "Audio" : mime.startsWith("image/") ? "Pictures" : "Video");
        item.put("mimeType", mime);
        item.put("uri", saved.toString());
        item.put("size", downloaded.length());
        item.put("modified", System.currentTimeMillis());
        item.put("sourceUrl", url);
        return item;
    }

    private JSObject saveToDrive(File downloaded, String category, String url) throws Exception {
        android.content.SharedPreferences prefs = getContext().getSharedPreferences(PREFS, 0);
        if (!prefs.getBoolean(KEY_ADMIN_SESSION, false)) throw new Exception("Sesi admin berakhir. Masuk admin lalu ulangi unduhan.");
        String folderText = prefs.getString(KEY_DRIVE_FOLDER, "");
        if (folderText.isEmpty()) throw new Exception("Pilih folder Google Drive dari menu penyimpanan admin terlebih dahulu.");
        Uri tree = Uri.parse(folderText);
        Uri parent = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree));
        String mime = mimeType(downloaded.getName());
        Uri saved = DocumentsContract.createDocument(getContext().getContentResolver(), parent, mime, downloaded.getName());
        if (saved == null) throw new Exception("Google Drive tidak dapat membuat file di folder terpilih.");
        try (FileInputStream input = new FileInputStream(downloaded); OutputStream out = getContext().getContentResolver().openOutputStream(saved, "w")) {
            if (out == null) throw new Exception("Google Drive tidak dapat membuka file tujuan.");
            byte[] buffer = new byte[64 * 1024]; int read;
            while ((read = input.read(buffer)) >= 0) out.write(buffer, 0, read);
        } catch (Exception error) {
            try { DocumentsContract.deleteDocument(getContext().getContentResolver(), saved); } catch (Exception ignored) { }
            throw error;
        }
        JSObject item = new JSObject();
        item.put("id", UUID.randomUUID().toString()); item.put("name", downloaded.getName()); item.put("category", category);
        item.put("mediaType", mime.startsWith("audio/") ? "Audio" : mime.startsWith("image/") ? "Pictures" : "Video");
        item.put("mimeType", mime); item.put("uri", saved.toString()); item.put("size", downloaded.length());
        item.put("modified", System.currentTimeMillis()); item.put("sourceUrl", url); item.put("storage", "Google Drive");
        return item;
    }

    private static boolean validUrl(String value) { return value.startsWith("https://") || value.startsWith("http://"); }
    private static String platform(String url) {
        String host = Uri.parse(url).getHost();
        if (host == null) return "Lainnya";
        host = host.toLowerCase();
        if (host.contains("youtube") || host.equals("youtu.be")) return "YouTube";
        if (host.contains("tiktok")) return "TikTok";
        if (host.contains("instagram")) return "Instagram";
        if (host.contains("threads")) return "Threads";
        if (host.equals("x.com") || host.contains("twitter")) return "X";
        if (host.contains("spotify")) return "Spotify";
        if (host.contains("whatsapp")) return "WhatsApp";
        return "Lainnya";
    }
    private static String mimeType(String name) {
        int dot = name.lastIndexOf('.');
        String extension = dot >= 0 ? name.substring(dot + 1).toLowerCase() : "";
        String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension);
        return mime == null ? "application/octet-stream" : mime;
    }
    private static String safeMessage(Exception error) {
        String message = error.getMessage();
        return message == null || message.isEmpty() ? "periksa tautan dan koneksi internet." : message;
    }

    private JSONObject getTikTokInfo(String sourceUrl) throws Exception {
        String endpoint = "https://www.tikwm.com/api/?url=" + URLEncoder.encode(sourceUrl, "UTF-8");
        HttpURLConnection connection = (HttpURLConnection) new URL(endpoint).openConnection();
        connection.setConnectTimeout(20000);
        connection.setReadTimeout(60000);
        connection.setInstanceFollowRedirects(true);
        connection.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36");
        connection.setRequestProperty("Accept", "application/json");
        try {
            int status = connection.getResponseCode();
            if (status < 200 || status >= 300) throw new Exception("Layanan TikTok memberi HTTP " + status + ". Coba lagi nanti.");
            StringBuilder body = new StringBuilder();
            try (java.io.InputStream input = connection.getInputStream(); java.io.InputStreamReader reader = new java.io.InputStreamReader(input, StandardCharsets.UTF_8); java.io.BufferedReader buffered = new java.io.BufferedReader(reader)) {
                String line;
                while ((line = buffered.readLine()) != null) body.append(line);
            }
            JSONObject response = new JSONObject(body.toString());
            if (response.optInt("code", -1) != 0) throw new Exception(response.optString("msg", "TikTok tidak menyediakan media untuk tautan ini."));
            JSONObject data = response.optJSONObject("data");
            if (data == null) throw new Exception("Respons TikTok tidak memuat data video.");
            String playUrl = data.optString("play", "");
            if (playUrl.isEmpty() || "null".equals(playUrl)) playUrl = data.optString("wmplay", "");
            if (playUrl.isEmpty() || "null".equals(playUrl)) throw new Exception("Tautan video TikTok tidak tersedia.");
            JSONObject result = new JSONObject();
            result.put("title", data.optString("title", "TikTok Video"));
            result.put("playUrl", playUrl);
            result.put("thumbnail", data.optString("cover", data.optString("origin_cover", "")));
            return result;
        } finally {
            connection.disconnect();
        }
    }

    private void downloadFile(String sourceUrl, File destination) throws Exception {
        HttpURLConnection connection = (HttpURLConnection) new URL(sourceUrl).openConnection();
        connection.setConnectTimeout(20000);
        connection.setReadTimeout(120000);
        connection.setInstanceFollowRedirects(true);
        connection.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36");
        try {
            int status = connection.getResponseCode();
            if (status < 200 || status >= 300) throw new Exception("Gagal mengambil file video (HTTP " + status + ").");
            try (java.io.InputStream input = connection.getInputStream(); OutputStream output = new java.io.FileOutputStream(destination)) {
                byte[] buffer = new byte[64 * 1024];
                int read;
                while ((read = input.read(buffer)) != -1) output.write(buffer, 0, read);
            }
            if (destination.length() == 0) throw new Exception("File video yang diterima kosong.");
        } finally {
            connection.disconnect();
        }
    }

    private static void deleteTree(File file) {
        File[] children = file.listFiles();
        if (children != null) for (File child : children) deleteTree(child);
        file.delete();
    }
}
