package io.github.reihlinstinct.reporter.core

import java.security.MessageDigest

/** Inactive read-only resolver. Callers must supply every primary/secondary legacy alias and
 * journal, including corrupt/unreadable entries as Unknown. Never removes or rewrites history.
 * State existence, not a successful receipt alone, holds the old logical issue.
 */
object LegacyIssueResolver {
    data class Entry(val reportId: String, val originalSha256: String,
        val kind: ReportIssueIdentity.Kind, val category: String, val realPlate: String? = null,
        val issueId: String? = null, val manifestSha256: String, val journalSha256: String? = null)
    data class Unknown(val originalSha256: String?, val sourceSha256: String)
    data class Snapshot(val digest: String, val reused: Boolean, val sameIssueHeld: Boolean)
    private val hash = Regex("[a-f0-9]{64}")
    fun inspect(originalSha256: String, identity: String, currentReportId: String,
        keyId: String, seed: ByteArray, entries: List<Entry>, unknown: List<Unknown>): Snapshot {
        require(hash.matches(originalSha256) && hash.matches(identity) && currentReportId.isNotBlank())
        // Unknown global records cannot be classified as harmless evidence reuse.
        check(unknown.none { it.originalSha256 == null || it.originalSha256 == originalSha256 }) {
            "legacy history unresolved; reconcile without replay"
        }
        require(unknown.all { hash.matches(it.sourceSha256) && (it.originalSha256 == null || hash.matches(it.originalSha256)) })
        val seen = mutableSetOf<Pair<String, String>>()
        val rows = entries.map { entry ->
            require(entry.reportId.matches(Regex("[A-Za-z0-9][A-Za-z0-9_-]{0,119}")) && hash.matches(entry.manifestSha256) &&
                (entry.journalSha256 == null || hash.matches(entry.journalSha256)))
            check(seen.add(entry.reportId to entry.originalSha256)) { "duplicate legacy alias" }
            val oldIdentity = ReportIssueIdentity.identity(entry.originalSha256, keyId, seed,
                entry.kind, entry.category, entry.realPlate, entry.issueId)
            // A current draft without a journal is the item being reviewed, not a prior effect.
            val holds = entry.reportId != currentReportId || entry.journalSha256 != null
            listOf(entry.reportId, entry.originalSha256, oldIdentity, entry.manifestSha256,
                entry.journalSha256.orEmpty(), holds.toString())
        }
        val canonical = (rows.sortedBy { it.joinToString(":") }.flatten() +
            unknown.map { listOf(it.originalSha256.orEmpty(), it.sourceSha256) }
                .sortedBy { it.joinToString(":") }.flatten()).joinToString("") {
            "${it.toByteArray(Charsets.UTF_8).size}:$it"
        }
        val digest = MessageDigest.getInstance("SHA-256").digest(canonical.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }
        return Snapshot(digest,
            rows.any { it[1] == originalSha256 && (it[0] != currentReportId || it[4].isNotEmpty()) },
            rows.any { it[2] == identity && it[5] == "true" })
    }
}
