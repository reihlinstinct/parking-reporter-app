package io.github.reihlinstinct.reporter

import android.graphics.Bitmap
import android.os.Process
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import androidx.test.platform.app.InstrumentationRegistry
import io.github.reihlinstinct.reporter.core.Evidence
import io.github.reihlinstinct.reporter.core.ExtraPhoto
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.core.ReviewedPhoto
import io.github.reihlinstinct.reporter.core.ReviewedPhotoSet
import io.github.reihlinstinct.reporter.municipal.ReviewedAttachmentStore
import java.io.ByteArrayOutputStream
import java.io.File
import java.security.KeyStore
import java.security.MessageDigest
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import org.junit.Assert.*
import org.junit.Test

/** Synthetic only. Normal CI tests fresh Keystore handles; the opt-in two-process run also force-stops. */
class ReviewedAttachmentKeystoreTest {
    private val context = InstrumentationRegistry.getInstrumentation().targetContext
    private val dir = File(context.noBackupFilesDir, "synthetic-reviewed-attachments-test")
    private val alias = "test-only-reviewed-attachments-aes-v1"
    private val checkpoint = File(dir, "synthetic-checkpoint")
    private val restartMarker = File(context.noBackupFilesDir, "synthetic-attachment-restart-mode")
    private val draft = ReviewDraft(evidence('a'), "", "Synthetic location", "synthetic", "Synthetic report", emptySet(),
        extraPhotos = listOf(ExtraPhoto(evidence('b'), "originals/synthetic-b.jpg")))

    @Test fun exactBytesRestoreThroughFreshKeystoreHandle() {
        // Only the disposable-emulator host script creates this app-private marker.
        val mode = if (restartMarker.isFile) {
            check(restartMarker.length() in 1L..8L)
            restartMarker.readText()
        } else null
        when (mode) {
            "prepare" -> { clean(); seed() }
            "restore" -> try {
                assertNotEquals("Must relaunch in another process", checkpoint.readLines().first().toInt(), Process.myPid())
                verifyAndRemoveKey()
            } finally { clean() }
            null -> try {
                clean(); seed(); verifyAndRemoveKey()
            } finally { clean() }
            else -> error("Unexpected synthetic restart phase")
        }
    }

    private fun seed() {
        val generated = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
            init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true).build())
            generateKey()
        }
        assertNull(generated.encoded)
        val images = listOf(0xffb04020.toInt(), 0xff1060a0.toInt()).map(::jpeg)
        val previews = draft.photoSet().photos.zip(images).map { (photo, bytes) ->
            ReviewedPhoto(photo.originalSha256, sha(bytes)) to bytes
        }
        val binding = ReviewedPhotoSet.of(draft, previews.map { it.first })!!.bindingDigest(draft)!!
        ReviewedAttachmentStore(dir, generated).save(draft, binding, previews)
        // Only synthetic digests and PID persist outside the encrypted bundle, for the test oracle.
        checkpoint.writeText((listOf(Process.myPid().toString(), binding) + images.map(::sha)).joinToString("\n"))
    }

    private fun verifyAndRemoveKey() {
        val lines = checkpoint.readLines()
        val key = load().getKey(alias, null) as SecretKey
        val reopened = ReviewedAttachmentStore(dir, key)
        val binding = lines[1]
        val restored = reopened.restore(draft, binding)!!
        assertEquals(lines.drop(2), restored.map { sha(it.bytes()) })
        assertNull(reopened.restore(draft.copy(exactHebrewText = "Changed synthetic report"), binding))
        load().deleteEntry(alias)
        assertFalse(load().containsAlias(alias))
        // Same alias with different Keystore key must not decrypt the old bundle.
        val replacement = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
            init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
            generateKey()
        }
        assertNull(ReviewedAttachmentStore(dir, replacement).restore(draft, binding))
    }

    private fun clean() { load().deleteEntry(alias); dir.deleteRecursively() }
    private fun load() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    private fun evidence(id: Char) = Evidence("synthetic-$id", id.toString().repeat(64), null, null, null)
    private fun sha(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    private fun jpeg(color: Int): ByteArray {
        val bitmap = Bitmap.createBitmap(8, 8, Bitmap.Config.ARGB_8888)
        return try {
            bitmap.eraseColor(color)
            ByteArrayOutputStream().also { assertTrue(bitmap.compress(Bitmap.CompressFormat.JPEG, 90, it)) }.toByteArray()
        } finally { bitmap.recycle() }
    }
}
