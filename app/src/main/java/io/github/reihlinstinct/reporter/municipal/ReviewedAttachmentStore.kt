package io.github.reihlinstinct.reporter.municipal

import io.github.reihlinstinct.reporter.core.DraftPhotoSet
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.core.ReviewedPhoto
import io.github.reihlinstinct.reporter.core.ReviewedPhotoSet
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.nio.channels.FileChannel
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.nio.file.StandardOpenOption
import java.security.GeneralSecurityException
import java.security.MessageDigest
import javax.crypto.Cipher
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Inactive offline adapter. Supply an app-private no-backup directory and durable AES-GCM key.
 * The independently retained review binding is required on save and restore. This does not establish
 * approval, recover a case reference, choose whether to retry, or call any transport. Do all IO off-main.
 */
internal class ReviewedAttachmentStore(private val dir: File, private val key: SecretKey) {
    /** The same bytes as the rendered previews; caller supplies a snapshot, not a fresh recompression. */
    fun save(draft: ReviewDraft, binding: String, previews: List<Pair<ReviewedPhoto, ByteArray>>) {
        require(validCount(previews.size))
        val snapshots = previews.map { (photo, bytes) ->
            require(bytes.size in 4..MAX_JPEG)
            photo to bytes.copyOf()
        }
        val references = snapshots.map { (photo, bytes) ->
            require(jpeg(bytes) && sha(bytes) == photo.outgoingSha256) { "Preview bytes did not match review" }
            photo
        }
        require(matches(draft, binding, references)) { "Preview set did not match review" }
        require(dir.mkdirs() || dir.isDirectory)
        val plain = ByteArrayOutputStream().also { buf ->
            DataOutputStream(buf).use { out ->
                out.writeInt(snapshots.size)
                for ((photo, bytes) in snapshots) {
                    out.writeUTF(photo.originalSha256)
                    out.writeUTF(photo.outgoingSha256)
                    out.writeInt(bytes.size)
                    out.write(bytes)
                }
            }
        }.toByteArray()
        val encrypted = try {
            cipher().run {
                init(Cipher.ENCRYPT_MODE, key)
                check(iv.size == IV_BYTES)
                updateAAD(aad(draft, binding))
                iv + doFinal(plain)
            }
        } finally { plain.fill(0) }
        val tmp = Files.createTempFile(dir.toPath(), ".review-", ".new")
        try {
            FileOutputStream(tmp.toFile()).use { it.write(encrypted); it.fd.sync() }
            Files.move(tmp, file(draft).toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
            // Some filesystems do not support fsync on directories; never fall back to a non-atomic move.
            try { FileChannel.open(dir.toPath(), StandardOpenOption.READ).use { it.force(true) } }
            catch (_: IOException) { }
        } finally { Files.deleteIfExists(tmp) }
    }

    /** Null is fail-closed: no partial set, regenerated JPEG, or original-photo fallback. */
    fun restore(draft: ReviewDraft, binding: String): List<SubmissionPhoto>? {
        if (!HASH.matches(binding)) return null
        val file = file(draft)
        if (!file.isFile || file.length() !in (IV_BYTES + 16L)..MAX_FILE.toLong()) return null
        try {
            val storage = file.inputStream().use { stream ->
                val data = ByteArray(MAX_FILE + 1)
                var used = 0
                while (used < data.size) {
                    val next = stream.read(data, used, data.size - used)
                    if (next < 0) break
                    used += next
                }
                if (used !in (IV_BYTES + 16)..MAX_FILE) return null
                data.copyOf(used)
            }
            val plain = cipher().run {
                init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, storage.copyOfRange(0, IV_BYTES)))
                updateAAD(aad(draft, binding))
                doFinal(storage, IV_BYTES, storage.size - IV_BYTES)
            }
            try {
                DataInputStream(ByteArrayInputStream(plain)).use { input ->
                    val count = input.readInt()
                    if (!validCount(count)) return null
                    val refs = ArrayList<ReviewedPhoto>(count)
                    val photos = ArrayList<SubmissionPhoto>(count)
                    repeat(count) {
                        val ref = ReviewedPhoto(input.readUTF(), input.readUTF())
                        val length = input.readInt()
                        if (length !in 4..MAX_JPEG || length > input.available()) return null
                        val bytes = ByteArray(length)
                        input.readFully(bytes)
                        if (!jpeg(bytes) || sha(bytes) != ref.outgoingSha256) return null
                        refs += ref
                        photos += SubmissionPhoto(bytes, ref.outgoingSha256)
                    }
                    return photos.takeIf { input.read() == -1 && matches(draft, binding, refs) }
                }
            } finally { plain.fill(0) }
        } catch (_: IOException) { return null }
          catch (_: GeneralSecurityException) { return null }
          catch (_: IllegalArgumentException) { return null }
    }

    private fun file(draft: ReviewDraft): File = File(dir, sha(draft.evidence.stableId.toByteArray()) + ".attachments")
    private fun aad(draft: ReviewDraft, binding: String) = "reviewed-attachments-v1:${draft.digest()}:$binding".toByteArray()
    private fun matches(draft: ReviewDraft, binding: String, refs: List<ReviewedPhoto>) =
        HASH.matches(binding) && ReviewedPhotoSet.of(draft, refs)?.bindingDigest(draft) == binding

    private companion object {
        const val IV_BYTES = 12
        const val MAX_JPEG = 1_100_000 // Existing app derivative ceiling, not a municipal limit.
        const val MAX_FILE = DraftPhotoSet.MAX_PHOTOS * (MAX_JPEG + 140) + 128
        val HASH = Regex("[a-f0-9]{64}")
        fun validCount(count: Int) = count in 2..DraftPhotoSet.MAX_PHOTOS
        fun cipher(): Cipher = Cipher.getInstance("AES/GCM/NoPadding")
        fun sha(bytes: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        fun jpeg(bytes: ByteArray) = bytes[0] == 0xff.toByte() && bytes[1] == 0xd8.toByte() &&
            bytes[bytes.size - 2] == 0xff.toByte() && bytes.last() == 0xd9.toByte()
    }
}
