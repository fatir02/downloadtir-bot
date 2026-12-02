package id.downloadtir.app;

import java.nio.charset.StandardCharsets;

final class MediaFileNames {
    private static final int MAX_TITLE_BYTES = 80;

    private MediaFileNames() {}

    static String fromTitle(String title, String fallback, String extension) {
        String clean = title.replaceAll("[\\p{Cntrl}\\\\/:*?\"<>|]", "_")
                .replaceAll("[\\s\\p{Z}]+", " ")
                .replaceAll("^[ .]+|[ .]+$", "");
        StringBuilder shortTitle = new StringBuilder();
        int bytes = 0;
        for (int offset = 0; offset < clean.length();) {
            int codePoint = clean.codePointAt(offset);
            String character = new String(Character.toChars(codePoint));
            int length = character.getBytes(StandardCharsets.UTF_8).length;
            if (bytes + length > MAX_TITLE_BYTES) break;
            shortTitle.append(character);
            bytes += length;
            offset += Character.charCount(codePoint);
        }
        String stem = shortTitle.toString().replaceAll("[ .]+$", "");
        return (stem.isEmpty() ? fallback : stem) + extension;
    }

    static String importedAudio(String filename) {
        int lastDot = filename.lastIndexOf('.');
        String extension = lastDot > 0 ? filename.substring(lastDot) : "";
        if (!extension.matches("\\.[A-Za-z0-9]{1,10}")) {
            return fromTitle(filename, "media", ".mp3");
        }
        return fromTitle(filename.substring(0, lastDot), "media", extension);
    }
}
