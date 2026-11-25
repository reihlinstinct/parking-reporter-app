package io.github.reihlinstinct.reporter;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.ParcelFileDescriptor;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;

/**
 * Serves one generated JPEG as content:// so the share-entry instrumented
 * test exercises the real content:// path (file:// is refused by
 * EntryIntents). Written in plain Java ON PURPOSE: the provider runs in the
 * test package's own process, whose classloader has no kotlin-stdlib (the
 * Kotlin version died with NoClassDefFoundError: Intrinsics, and the app's
 * openInputStream then blocked until the test timed out). The image is
 * generated into this package's cacheDir on first use, never read from the
 * app's storage.
 */
public class TestShareProvider extends ContentProvider {
    @Override
    public boolean onCreate() {
        return true;
    }

    private synchronized File jpeg(int variant) throws Exception {
        String name = variant == 2 ? "testshare-synthetic-metadata2-v1.jpg"
            : variant == 1 ? "testshare-synthetic-metadata-v2.jpg" : "testshare-synthetic.jpg";
        File file = new File(getContext().getCacheDir(), name);
        if (!file.isFile()) {
            File tmp = new File(getContext().getCacheDir(), name + ".tmp");
            Bitmap bmp = Bitmap.createBitmap(48, 32, Bitmap.Config.ARGB_8888);
            bmp.setPixel(1, 1, variant == 2 ? Color.RED : Color.BLUE);
            FileOutputStream out = new FileOutputStream(tmp);
            try {
                bmp.compress(Bitmap.CompressFormat.JPEG, 95, out);
            } finally {
                out.close();
            }
            // Synthetic-only fixture metadata. Never changes a real/live photo.
            if (variant > 0) {
            android.media.ExifInterface exif = new android.media.ExifInterface(tmp.getAbsolutePath());
            exif.setAttribute(android.media.ExifInterface.TAG_DATETIME_ORIGINAL, "2026:01:01 12:00:00");
            exif.setAttribute(android.media.ExifInterface.TAG_GPS_LATITUDE, "31/1,46/1,12/1");
            exif.setAttribute(android.media.ExifInterface.TAG_GPS_LATITUDE_REF, "N");
            exif.setAttribute(android.media.ExifInterface.TAG_GPS_LONGITUDE, "35/1,12/1,4932/100");
            exif.setAttribute(android.media.ExifInterface.TAG_GPS_LONGITUDE_REF, "E");
            exif.saveAttributes();
            }
            if (!tmp.renameTo(file)) {
                throw new IllegalStateException("could not stage synthetic JPEG");
            }
        }
        return file;
    }

    /** Per-run fixture family: /u/<run-id>/<name>.jpg. A fresh run id means fresh bytes, so a
     *  leftover row or claim from another run can never match this run's photos (no skip paths). */
    private static boolean isUniquePath(String path) {
        return path != null && path.startsWith("/u/") && path.endsWith(".jpg");
    }

    /** Content derived from the WHOLE path string, painted across EVERY pixel: distinct paths yield different input patterns. Tests assert actual JPEG hashes
     *  differ rather than assuming quantization preserves every input distinction. */
    private synchronized File uniqueJpeg(String path) throws Exception {
        byte[] digest = java.security.MessageDigest.getInstance("SHA-256").digest(path.getBytes("UTF-8"));
        StringBuilder hex = new StringBuilder();
        for (int i = 0; i < 8; i++) {
            hex.append(String.format("%02x", digest[i]));
        }
        String name = "testshare-unique-" + hex + ".jpg";
        File file = new File(getContext().getCacheDir(), name);
        if (!file.isFile()) {
            File tmp = new File(getContext().getCacheDir(), name + ".tmp");
            Bitmap bmp = Bitmap.createBitmap(48, 32, Bitmap.Config.ARGB_8888);
            for (int y = 0; y < 32; y++) {
                for (int x = 0; x < 48; x++) {
                    int i = (x + y * 48) % digest.length;
                    int rgb = ((digest[i] & 0xFF) << 16)
                            | ((digest[(i + 11) % digest.length] & 0xFF) << 8)
                            | (digest[(i + 23) % digest.length] & 0xFF);
                    bmp.setPixel(x, y, 0xFF000000 | rgb);
                }
            }
            FileOutputStream out = new FileOutputStream(tmp);
            try {
                bmp.compress(Bitmap.CompressFormat.JPEG, 95, out);
            } finally {
                out.close();
            }
            if (!tmp.renameTo(file)) {
                throw new IllegalStateException("could not stage synthetic JPEG");
            }
        }
        return file;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        try {
            String path = uri.getPath();
            if (path != null && isUniquePath(path)) {
                return ParcelFileDescriptor.open(uniqueJpeg(path), ParcelFileDescriptor.MODE_READ_ONLY);
            }
            // "/with-metadata.jpg" keeps its historical bytes; "/with-metadata-2.jpg"
            // is a SECOND GPS/time-bearing synthetic photo (different bytes).
            int variant = "/with-metadata.jpg".equals(path) ? 1
                : "/with-metadata-2.jpg".equals(path) ? 2 : 0;
            return ParcelFileDescriptor.open(jpeg(variant), ParcelFileDescriptor.MODE_READ_ONLY);
        } catch (Exception e) {
            FileNotFoundException failure = new FileNotFoundException(String.valueOf(e.getMessage()));
            failure.initCause(e);
            throw failure;
        }
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection, String[] selectionArgs, String sortOrder) {
        return null;
    }

    @Override
    public String getType(Uri uri) {
        return "image/jpeg";
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        return null;
    }

    @Override
    public synchronized int delete(Uri uri, String selection, String[] selectionArgs) {
        String path = uri.getPath();
        if (!isUniquePath(path) || selection != null || selectionArgs != null) return 0;
        try {
            byte[] digest = java.security.MessageDigest.getInstance("SHA-256").digest(path.getBytes("UTF-8"));
            StringBuilder hex = new StringBuilder();
            for (int i = 0; i < 8; i++) hex.append(String.format("%02x", digest[i]));
            String name = "testshare-unique-" + hex + ".jpg";
            int count = 0;
            for (String suffix : new String[] { "", ".tmp" }) {
                File owned = new File(getContext().getCacheDir(), name + suffix);
                if (owned.exists()) {
                    if (!owned.delete()) throw new IllegalStateException("owned fixture cleanup failed");
                    count++;
                }
            }
            return count;
        } catch (RuntimeException failure) {
            throw failure;
        } catch (Exception failure) {
            throw new IllegalStateException("owned fixture cleanup failed", failure);
        }
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) {
        return 0;
    }
}
