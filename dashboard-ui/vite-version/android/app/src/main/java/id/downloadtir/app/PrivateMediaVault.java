package id.downloadtir.app;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;

import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.UUID;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class PrivateMediaVault {
    static final int AUTH_SECONDS = 180;
    private static final String ALIAS = "downloadtir.media.vault.v1";
    private static final int BLOCK = 64 * 1024;
    private final File directory;

    PrivateMediaVault(Context context) {
        directory = new File(context.getNoBackupFilesDir(), "private-media");
    }

    void add(InputStream source, String name, String mime) throws Exception {
        if (!directory.isDirectory() && !directory.mkdirs()) throw new IOException("Brankas tidak bisa dibuat.");
        String id = UUID.randomUUID().toString();
        File target = file(id);
        File staging = new File(directory, id + ".part");
        try {
            try (FileOutputStream raw = new FileOutputStream(staging);
                 DataOutputStream out = new DataOutputStream(new BufferedOutputStream(raw))) {
                SecretKey key = key(true);
                byte[] metadata = new JSONObject().put("name", name).put("mime", mime)
                        .toString().getBytes(StandardCharsets.UTF_8);
                write(out, key, id, 0, metadata, metadata.length);
                byte[] buffer = new byte[BLOCK];
                int block = 1;
                int length;
                while ((length = source.read(buffer)) != -1) {
                    if (length != 0) write(out, key, id, block++, buffer, length);
                }
                write(out, key, id, block, buffer, 0);
                out.flush();
                raw.getFD().sync();
            }
            if (!staging.renameTo(target)) throw new IOException("File brankas tidak bisa disimpan.");
        } finally {
            if (staging.exists()) staging.delete();
        }
    }

    File[] entries() {
        File[] files = directory.listFiles((dir, name) -> name.endsWith(".vault"));
        return files == null ? new File[0] : files;
    }

    String id(File file) {
        return file.getName().substring(0, file.getName().length() - ".vault".length());
    }

    JSONObject metadata(String id) throws Exception {
        try (DataInputStream in = open(id)) {
            return new JSONObject(new String(read(in, key(false), id, 0), StandardCharsets.UTF_8));
        }
    }

    void export(String id, OutputStream output) throws Exception {
        try (DataInputStream in = open(id)) {
            SecretKey key = key(false);
            read(in, key, id, 0);
            for (int block = 1; ; block++) {
                byte[] data = read(in, key, id, block);
                if (data.length == 0) {
                    if (in.read() != -1) throw new IOException("File brankas rusak.");
                    return;
                }
                output.write(data);
            }
        }
    }

    void delete(String id) throws IOException {
        if (!file(id).delete()) throw new IOException("File di brankas tidak bisa dihapus.");
    }

    private File file(String id) {
        UUID parsed = UUID.fromString(id);
        if (!parsed.toString().equals(id)) throw new IllegalArgumentException("File brankas tidak ditemukan.");
        return new File(directory, id + ".vault");
    }

    private DataInputStream open(String id) throws IOException {
        return new DataInputStream(new BufferedInputStream(new FileInputStream(file(id))));
    }

    private static SecretKey key(boolean create) throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        SecretKey existing = (SecretKey) store.getKey(ALIAS, null);
        if (existing != null) return existing;
        if (!create) throw new IOException("Kunci brankas tidak ditemukan.");
        KeyGenParameterSpec.Builder spec = new KeyGenParameterSpec.Builder(ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .setUserAuthenticationRequired(true);
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            spec.setUserAuthenticationParameters(AUTH_SECONDS,
                    KeyProperties.AUTH_DEVICE_CREDENTIAL | KeyProperties.AUTH_BIOMETRIC_STRONG);
        } else {
            spec.setUserAuthenticationValidityDurationSeconds(AUTH_SECONDS);
        }
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        generator.init(spec.build());
        return generator.generateKey();
    }

    private static byte[] aad(String id, int block) {
        return ByteBuffer.allocate(40).put(id.getBytes(StandardCharsets.US_ASCII)).putInt(block).array();
    }

    private static void write(DataOutputStream out, SecretKey key, String id, int block, byte[] clear, int length) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key);
        cipher.updateAAD(aad(id, block));
        byte[] data = cipher.doFinal(clear, 0, length);
        out.writeInt(data.length);
        out.write(cipher.getIV());
        out.write(data);
    }

    private static byte[] read(DataInputStream in, SecretKey key, String id, int block) throws Exception {
        int length = in.readInt();
        if (length < 16 || length > BLOCK + 16) throw new IOException("File brankas rusak.");
        byte[] iv = new byte[12];
        byte[] data = new byte[length];
        in.readFully(iv);
        in.readFully(data);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, iv));
        cipher.updateAAD(aad(id, block));
        return cipher.doFinal(data);
    }
}
