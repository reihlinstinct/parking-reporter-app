package io.github.reihlinstinct.reporter.core

import java.security.MessageDigest

/** Immutable draft grouping only. This does not authorize or send a municipal request.
 *
 * The report identity survives removal of its first photo. Attachment ownership must
 * be persisted atomically by the ledger before this model is wired to capture/import.
 * A sender must also recompute every original/outgoing byte digest before any write.
 */
class DraftPhotoSet private constructor(
    val reportId: String,
    photos: List<Evidence>,
) {
    private val entries = photos.toList()
    val photos: List<Evidence> get() = entries.toList()
    val size: Int get() = entries.size

    init {
        require(reportId.isNotBlank())
        require(entries.isNotEmpty())
        require(entries.map { it.stableId }.distinct().size == entries.size)
        require(entries.map { it.originalSha256 }.distinct().size == entries.size)
    }

    fun append(photo: Evidence): DraftPhotoSet = appendAll(listOf(photo))

    /** One gallery selection is accepted as a whole, never a partly appended set. */
    fun appendAll(photos: List<Evidence>): DraftPhotoSet =
        if (photos.isEmpty()) this else restore(reportId, entries + photos)

    fun remove(photoId: String): DraftPhotoSet {
        require(entries.any { it.stableId == photoId })
        return restore(reportId, entries.filterNot { it.stableId == photoId })
    }

    /** Commitment to exact review metadata, never proof of human approval or byte identity.
     * A missing/extra derivative, duplicate outgoing image, or malformed digest refuses.
     * Iteration follows the displayed photo order, not a map's iteration order.
     */
    fun bindingDigest(draftDigest: String, outgoingByOriginal: Map<String, String>): String {
        val outgoing = outgoingByOriginal.toMap()
        require(HASH.matches(draftDigest))
        require(outgoing.keys == entries.map { it.originalSha256 }.toSet())
        require(outgoing.values.all { HASH.matches(it) })
        require(outgoing.values.distinct().size == entries.size)
        val fields = mutableListOf("draft-photo-set-v1", reportId, draftDigest)
        entries.forEach { photo ->
            fields += photo.stableId
            fields += photo.originalSha256
            fields += if (photo.capturedAtIso == null) "absent" else "present:${photo.capturedAtIso}"
            fields += photo.latitude.toString()
            fields += photo.longitude.toString()
            fields += outgoing.getValue(photo.originalSha256)
        }
        val canonical = fields.joinToString("") { "${it.toByteArray(Charsets.UTF_8).size}:$it" }
        return MessageDigest.getInstance("SHA-256").digest(canonical.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }
    }

    override fun toString(): String = "DraftPhotoSet(redacted, count=$size)"

    companion object {
        private val HASH = Regex("[a-f0-9]{64}")
        fun start(photo: Evidence): DraftPhotoSet = DraftPhotoSet(photo.stableId, listOf(photo))
        fun restore(reportId: String, photos: List<Evidence>): DraftPhotoSet = DraftPhotoSet(reportId, photos)
    }
}
