package id.downloadtir.app;

import org.junit.Test;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

public class MediaFileNamesTest {
    @Test
    public void limitsLongCaptionsWithoutBreakingEmoji() throws Exception {
        String caption = "POV: ".repeat(6) + "💀🌏".repeat(160);
        String name = MediaFileNames.fromTitle(caption, "TikTok Video", ".mp4");
        assertTrue(name.endsWith(".mp4"));
        assertTrue(name.getBytes(StandardCharsets.UTF_8).length <= 84);
        assertFalse(name.contains("\uFFFD"));
        assertEquals(name, new String(name.getBytes(StandardCharsets.UTF_8), StandardCharsets.UTF_8));

        Path folder = Files.createTempDirectory("downloadtir-name");
        Path file = folder.resolve(name);
        try {
            Files.createFile(file);
            assertTrue(Files.isRegularFile(file));
        } finally {
            Files.deleteIfExists(file);
            Files.delete(folder);
        }
    }

    @Test
    public void preservesShortTitlesAndUsesFallbackForBlankCaptions() {
        assertEquals("Video pendek.mp4", MediaFileNames.fromTitle("Video pendek", "TikTok Video", ".mp4"));
        assertEquals("Status baru.jpg", MediaFileNames.fromTitle("Status\u00a0baru", "Status", ".jpg"));
        assertEquals("Taman _ Kota.mp4", MediaFileNames.fromTitle("Taman / Kota", "TikTok Video", ".mp4"));
        assertEquals("TikTok Video.mp4", MediaFileNames.fromTitle(" ... ", "TikTok Video", ".mp4"));
    }

    @Test
    public void boundsImportedAudioNamesAndKeepsExtension() {
        String name = MediaFileNames.importedAudio("é".repeat(200) + ".m4a");
        assertTrue(name.endsWith(".m4a"));
        assertTrue(name.getBytes(StandardCharsets.UTF_8).length <= 84);
        assertEquals("media.mp3", MediaFileNames.importedAudio("..."));
    }
}
