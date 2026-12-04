package id.downloadtir.app;

import android.content.Context;
import android.os.SystemClock;
import com.yausername.ffmpeg.FFmpeg;
import com.yausername.youtubedl_android.YoutubeDL;

import java.io.File;
import java.io.BufferedReader;
import java.io.FileReader;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.TimeUnit;

final class OfflineMediaTools {
    private OfflineMediaTools() {}

    static String extension(String operation, String format) {
        switch (operation) {
            case "trim-video":
            case "compress": return "mp4";
            case "extract":
                if ("mp3".equals(format) || "m4a".equals(format)) return format;
                break;
            case "convert":
                if ("mp3".equals(format) || "m4a".equals(format) || "wav".equals(format) || "flac".equals(format)) return format;
                break;
            case "trim-audio":
            case "volume":
            case "normalize":
            case "speed": return "mp3";
        }
        throw new IllegalArgumentException("Pilih alat dan format yang tersedia.");
    }

    static List<String> arguments(String operation, String format, double start, double end, double value) {
        boolean video = "mp4".equals(extension(operation, format));
        List<String> options = new ArrayList<>();
        if (operation.startsWith("trim-")) {
            if (!Double.isFinite(start) || !Double.isFinite(end) || start < 0 || end <= start) {
                throw new IllegalArgumentException("Waktu selesai harus lebih besar dari waktu mulai.");
            }
            Collections.addAll(options, "-ss", Double.toString(start), "-t", Double.toString(end - start));
        }
        if (video) {
            Collections.addAll(options, "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264",
                    "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart");
            if ("compress".equals(operation)) {
                if (value != 480 && value != 720 && value != 1080 && value != 1440 && value != 2160) {
                    throw new IllegalArgumentException("Pilih resolusi 480p hingga 4K (2160p).");
                }
                if (value == 2160) {
                    Collections.addAll(options, "-vf", "scale=if(gte(iw\\,ih)\\,3840\\,2160):if(gte(iw\\,ih)\\,2160\\,3840):force_original_aspect_ratio=decrease:force_divisible_by=2",
                            "-crf", "18", "-b:a", "192k");
                } else {
                    Collections.addAll(options, "-vf", "scale=-2:trunc(min(ih\\," + (int) value + ")/2)*2", "-crf", "30", "-b:a", "96k");
                }
            } else {
                Collections.addAll(options, "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-crf", "21", "-b:a", "128k");
            }
        } else {
            Collections.addAll(options, "-map", "0:a:0", "-vn");
            if ("volume".equals(operation)) {
                if (!Double.isFinite(value) || value < -18 || value > 12) throw new IllegalArgumentException("Volume harus di antara −18 dan +12 dB.");
                Collections.addAll(options, "-af", "volume=" + value + "dB,alimiter=limit=0.95:level=false");
            } else if ("normalize".equals(operation)) {
                Collections.addAll(options, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11");
            } else if ("speed".equals(operation)) {
                if (!Double.isFinite(value) || value < 0.2 || value > 5) throw new IllegalArgumentException("Kecepatan harus di antara 0,2 dan 5 kali.");
                Collections.addAll(options, "-af", tempoFilter(value));
            }
            switch (extension(operation, format)) {
                case "mp3": Collections.addAll(options, "-c:a", "libmp3lame", "-q:a", "3"); break;
                case "m4a": Collections.addAll(options, "-c:a", "aac", "-b:a", "160k"); break;
                case "wav": Collections.addAll(options, "-c:a", "pcm_s16le"); break;
                case "flac": Collections.addAll(options, "-c:a", "flac"); break;
            }
        }
        return options;
    }

    private static String tempoFilter(double value) {
        List<String> filters = new ArrayList<>();
        while (value < 0.5) {
            filters.add("atempo=0.5");
            value /= 0.5;
        }
        while (value > 2) {
            filters.add("atempo=2");
            value /= 2;
        }
        filters.add("atempo=" + value);
        StringBuilder filter = new StringBuilder();
        for (String part : filters) {
            if (filter.length() > 0) filter.append(',');
            filter.append(part);
        }
        return filter.toString();
    }

    static void run(Context context, File input, File output, List<String> options, File log) throws Exception {
        YoutubeDL.getInstance().init(context);
        FFmpeg.getInstance().init(context);
        File nativeLibraries = new File(context.getApplicationInfo().nativeLibraryDir);
        File ffmpegLibraries = new File(context.getNoBackupFilesDir(), "youtubedl-android/packages/ffmpeg/usr/lib");
        File pythonLibraries = new File(context.getNoBackupFilesDir(), "youtubedl-android/packages/python/usr/lib");
        List<String> command = new ArrayList<>();
        Collections.addAll(command, new File(nativeLibraries, "libffmpeg.so").getPath(), "-hide_banner",
                "-loglevel", "error", "-nostdin", "-y", "-protocol_whitelist", "file", "-i", input.getPath());
        command.addAll(options);
        command.add(output.getPath());
        ProcessBuilder builder = new ProcessBuilder(command).redirectErrorStream(true).redirectOutput(log);
        builder.environment().put("LD_LIBRARY_PATH", ffmpegLibraries.getPath() + ":" + pythonLibraries.getPath() + ":" + nativeLibraries.getPath());
        Process process = builder.start();
        try {
            int exitCode = waitFor(process);
            if (exitCode != 0 || output.length() == 0) {
                throw new IOException(failureMessage(log));
            }
        } finally {
            process.destroy();
        }
    }

    private static String failureMessage(File log) {
        try (BufferedReader reader = new BufferedReader(new FileReader(log))) {
            String line;
            while ((line = reader.readLine()) != null) {
                if (line.contains("No space left on device")) return "Ruang penyimpanan HP tidak cukup untuk memproses media.";
                if (line.contains("matches no streams") && line.contains("0:a:0")) return "File ini tidak memiliki trek audio.";
                if (line.contains("matches no streams") && line.contains("0:v:0")) return "File ini tidak memiliki trek video.";
                if (line.contains("Invalid data found when processing input")) return "Format file tidak didukung atau berkas rusak.";
            }
        } catch (IOException ignored) {
            // Keep a useful fallback when FFmpeg could not write a log.
        }
        return "Media gagal diproses. Coba format lain atau pastikan ruang penyimpanan cukup.";
    }

    // Process.waitFor(timeout) is unavailable on the oldest supported Android versions.
    private static int waitFor(Process process) throws IOException, InterruptedException {
        long deadline = SystemClock.elapsedRealtime() + TimeUnit.MINUTES.toMillis(15);
        while (true) {
            try {
                return process.exitValue();
            } catch (IllegalThreadStateException running) {
                if (SystemClock.elapsedRealtime() >= deadline) throw new IOException("Waktu pemrosesan habis.");
                Thread.sleep(200);
            }
        }
    }
}
