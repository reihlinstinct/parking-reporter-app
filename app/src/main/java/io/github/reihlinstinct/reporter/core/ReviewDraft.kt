package io.github.reihlinstinct.reporter.core

import java.security.MessageDigest

/** Pure review model. Never authorizes a municipal or social transport. */
data class Evidence(
    val stableId: String,
    val originalSha256: String,
    val capturedAtIso: String?,
    val latitude: Double?,
    val longitude: Double?,
) {
    init {
        require(stableId.isNotBlank())
        require(originalSha256.matches(Regex("[a-f0-9]{64}")))
        require(latitude == null || latitude.isFinite() && latitude in -90.0..90.0)
        require(longitude == null || longitude.isFinite() && longitude in -180.0..180.0)
    }
}
/** A secondary photo owned by a draft. The primary photo stays in [ReviewDraft.evidence]. */
data class ExtraPhoto(val evidence: Evidence, val relativePath: String) {
    init {
        require(PATH.matches(relativePath)) { "invalid photo path" }
    }
    companion object { private val PATH = Regex("originals/[A-Za-z0-9][A-Za-z0-9._-]{0,100}") }
}
data class ReviewDraft(
    val evidence: Evidence,
    val plate: String,
    val address: String,
    val subject: String,
    val exactHebrewText: String,
    val unresolved: Set<String>,
    val confirmedTime: String? = evidence.capturedAtIso,
    val confirmedLatitude: Double? = evidence.latitude,
    val confirmedLongitude: Double? = evidence.longitude,
    val plateRequired: Boolean? = null,
    val plateClass: PlateClass = PlateClass.REGULAR,
    val pendingStreet: String = "",
    val pendingHouse: String = "",
    val pendingCross: String = "",
    /** Ordered secondary photos of the SAME report. Empty for every legacy single-photo draft. */
    val extraPhotos: List<ExtraPhoto> = emptyList(),
    /**
     * The language [exactHebrewText] is actually written in (a BCP-47 code such as "he").
     * Stamped only when the whole text is engine-generated from the bundled templates; a
     * meaningful manual edit clears it to unknown ([applyUserTextEdit]). Null for every older
     * saved draft, which must never be reinterpreted using the current UI locale. Automatic
     * detection/confirmation is separately qualified future work and is not implemented here.
     * Provenance only: excluded from [digest], whose compatibility is unchanged.
     */
    val descriptionLanguage: String? = null,
    /** Internal nonparking issue identity, never a municipal plate. Null in all legacy drafts
     * until a separately validated migration resolves it. New-issue UI persists it explicitly. */
    val nonparkingIssueId: String? = null,
    /** Exact reviewed reuse Warning. It is evidence of the person's UI choice, not a reset. */
    val reuseAcknowledgment: ReportIssueIdentity.ReuseWarning? = null,
) {
    init {
        require(nonparkingIssueId == null || Regex("[A-Za-z0-9][A-Za-z0-9_-]{0,79}").matches(nonparkingIssueId))
        require(reuseAcknowledgment == null || reuseAcknowledgment.originalSha256 == evidence.originalSha256)
        // Refuses duplicate photo ids or original hashes across the primary and secondary photos.
        if (extraPhotos.isNotEmpty()) photoSet()
    }
    /** The report id is the primary evidence id and never changes when photos are added. */
    fun photoSet(): DraftPhotoSet =
        DraftPhotoSet.restore(evidence.stableId, listOf(evidence) + extraPhotos.map { it.evidence })
    val photoCount: Int get() = 1 + extraPhotos.size
    /**
     * Adds a whole selection or none. [ownedElsewhere] are original hashes already owned by any
     * other draft or legacy row: one photo can never belong to two reports.
     * The digest changes, so a previously reviewed send-ready draft must be reviewed again.
     */
    fun addPhotos(added: List<ExtraPhoto>, ownedElsewhere: Set<String> = emptySet()): ReviewDraft {
        require(added.none { it.evidence.originalSha256 in ownedElsewhere }) { "photo already belongs to another report" }
        return copy(reuseAcknowledgment = null, extraPhotos = extraPhotos + added)
    }
    /** Removes a secondary photo. Removing the primary needs the persistence step and refuses here. */
    fun removePhoto(photoId: String): ReviewDraft {
        require(photoId != evidence.stableId) { "primary photo removal is not supported here" }
        require(extraPhotos.any { it.evidence.stableId == photoId }) { "unknown photo" }
        return copy(reuseAcknowledgment = null, extraPhotos = extraPhotos.filterNot { it.evidence.stableId == photoId })
    }
    fun needsPlate(): Boolean = plateRequired ?: TopicIdentity.needsPlate(subject)
    fun isReady(): Boolean = (unresolved - ReportTime.retiredWarnings).isEmpty() &&
        TopicIdentity.isKnownShape(subject) && (if (needsPlate()) PlateClasses.ready(plate, plateClass) else plate.isEmpty()) && address.isNotBlank() &&
        exactHebrewText.isNotBlank() &&
        confirmedLatitude?.let { it.isFinite() && it in -90.0..90.0 } == true &&
        confirmedLongitude?.let { it.isFinite() && it in -180.0..180.0 } == true
    fun digest(): String {
        // Local review digest only. M4 replaces this with proven helper parity.
        val fields = listOf(evidence.stableId, evidence.originalSha256, evidence.capturedAtIso.orEmpty(),
            evidence.latitude.toString(), evidence.longitude.toString(), plate, address, subject,
            exactHebrewText, confirmedTime.orEmpty(), confirmedLatitude.toString(), confirmedLongitude.toString()) + unresolved.sorted() + (plateRequired?.let { listOf("plateRequired=$it") } ?: emptyList()) + (if (plateClass != PlateClass.REGULAR) listOf("plateClass=${plateClass.code}") else emptyList())
        val photoFields = if (extraPhotos.isEmpty()) emptyList() else listOf("photos-v1", extraPhotos.size.toString()) +
            extraPhotos.flatMap { listOf(it.evidence.stableId, it.evidence.originalSha256, it.evidence.capturedAtIso.orEmpty(),
                it.evidence.latitude.toString(), it.evidence.longitude.toString()) }
        val issueFields = nonparkingIssueId?.let { listOf("nonparking-issue-v1", it) } ?: emptyList()
        // Acknowledgment is deliberately excluded to avoid a self-referential manifest digest.
        // It is checked against this exact digest and current history at the send boundary.
        val canonical = (fields + photoFields + issueFields).joinToString("") { "${it.toByteArray(Charsets.UTF_8).size}:$it" }
        return MessageDigest.getInstance("SHA-256").digest(canonical.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }
    }
    fun confirmEvidence(time: String, latitude: Double?, longitude: Double?): ReviewDraft =
        copy(reuseAcknowledgment = null, confirmedTime = time, confirmedLatitude = latitude, confirmedLongitude = longitude,
            unresolved = emptySet())
    fun edit(plate: String = this.plate, address: String = this.address,
             subject: String = this.subject, text: String = this.exactHebrewText,
             plateRequirement: Boolean? = if (subject == this.subject) plateRequired else null,
             plateClass: PlateClass = this.plateClass): ReviewDraft =
        copy(reuseAcknowledgment = null, plateRequired = plateRequirement, plateClass = if (plateRequirement ?: TopicIdentity.needsPlate(subject)) plateClass else PlateClass.REGULAR, plate = if (!(plateRequirement ?: TopicIdentity.needsPlate(subject))) "" else plate, address = address, subject = subject, exactHebrewText = if (subject != this.subject && text == this.exactHebrewText) "" else text,
            confirmedLatitude = if (address != this.address && (evidence.latitude == null || evidence.longitude == null)) null else confirmedLatitude,
            confirmedLongitude = if (address != this.address && (evidence.latitude == null || evidence.longitude == null)) null else confirmedLongitude,
            unresolved = if (address != this.address && (evidence.latitude == null || evidence.longitude == null)) unresolved + "location_needs_confirmation" else unresolved,
            // Safe by default: any effective text change - a manual edit through this path or the
            // subject-change clearing - clears the stamp. A re-stamp is the stamping caller's job.
            descriptionLanguage = if (subject != this.subject || text != this.exactHebrewText) null else descriptionLanguage)

    /**
     * A meaningful manual edit of the description: the user took over the text, so its language
     * is unknown until detection/confirmation ships. A no-op edit retains the stamp.
     */
    fun applyUserTextEdit(text: String): ReviewDraft =
        if (text == exactHebrewText) this else copy(exactHebrewText = text, descriptionLanguage = null)
}
