package id.downloadtir.app;

import static org.junit.Assert.*;

import android.content.Context;
import android.media.MediaMetadataRetriever;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;

@RunWith(AndroidJUnit4.class)
public class OfflineMediaDeviceTest {
    @Test
    public void nativeFfmpegHandlesAllEditorModes() throws Exception {
        var instrumentation = InstrumentationRegistry.getInstrumentation();
        Context app = instrumentation.getTargetContext();
        File dir = new File(app.getCacheDir(), "android-qa");
        assertTrue(dir.isDirectory() || dir.mkdir());
        File source = new File(dir, "input.mp4");
        try (InputStream in = instrumentation.getContext().getAssets().open("input.mp4");
             FileOutputStream out = new FileOutputStream(source)) {
            byte[] data = new byte[32768];
            int bytes;
            while ((bytes = in.read(data)) != -1) out.write(data, 0, bytes);
        }
        Object[][] cases = {
            {"trim-video", "", 0.4, 1.5, 0.0}, {"compress", "", 0.0, 0.0, 480.0},
            {"extract", "mp3", 0.0, 0.0, 0.0}, {"extract", "m4a", 0.0, 0.0, 0.0},
            {"trim-audio", "", 0.5, 1.5, 0.0}, {"convert", "mp3", 0.0, 0.0, 0.0},
            {"convert", "m4a", 0.0, 0.0, 0.0}, {"convert", "wav", 0.0, 0.0, 0.0},
            {"convert", "flac", 0.0, 0.0, 0.0}, {"volume", "", 0.0, 0.0, 8.0},
            {"normalize", "", 0.0, 0.0, 0.0}, {"speed", "", 0.0, 0.0, 1.5}
        };
        for (Object[] c : cases) {
            String action = (String)c[0], format = (String)c[1];
            File result = new File(dir, action + "." + OfflineMediaTools.extension(action, format));
            File log = new File(dir, "ffmpeg.log");
            try {
                OfflineMediaTools.run(app, source, result,
                        OfflineMediaTools.arguments(action, format, (double)c[2], (double)c[3], (double)c[4]), log);
                assertTrue(action, result.length() > 0);
                if (action.equals("compress")) assertTrue(result.length() < source.length());
                if (action.startsWith("trim") || action.equals("speed")) {
                    MediaMetadataRetriever info = new MediaMetadataRetriever();
                    try {
                        info.setDataSource(result.getPath());
                        assertTrue(Long.parseLong(info.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)) < 1800);
                    } finally { info.release(); }
                }
                System.out.println(action + " " + result.getName() + " OK");
            } catch (Exception error) {
                try (InputStream in = new java.io.FileInputStream(log)) {
                    throw new AssertionError(action + ": " + new String(in.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8), error);
                }
            }
        }
    }
}
