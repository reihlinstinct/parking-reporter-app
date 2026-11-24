package io.github.reihlinstinct.reporter.core

import org.junit.Assert.*
import org.junit.Test

class LegacyIssueResolverTest {
    private val photo = "a".repeat(64)
    private val seed = ByteArray(32) { it.toByte() }
    private fun identity(plate: String = "1234567") = ReportIssueIdentity.identity(photo,
        "test-v1", seed, ReportIssueIdentity.Kind.VEHICLE, "1145", realPlate = plate)
    private fun entry(id: String = "old", plate: String = "1234567", journal: String? = null) =
        LegacyIssueResolver.Entry(id, photo, ReportIssueIdentity.Kind.VEHICLE, "1145", plate,
            manifestSha256 = "b".repeat(64), journalSha256 = journal)
    private fun inspect(entries: List<LegacyIssueResolver.Entry>, unknown: List<LegacyIssueResolver.Unknown> = emptyList()) =
        LegacyIssueResolver.inspect(photo, identity(), "current", "test-v1", seed, entries, unknown)
    @Test fun samePhotoSameRealPlateRemainsHeldEvenWithoutReceipt() {
        val result = inspect(listOf(entry())); assertTrue(result.reused); assertTrue(result.sameIssueHeld)
    }
    @Test fun differentCarIsEvidenceReuseNotSameLogicalIssue() {
        val result = inspect(listOf(entry(plate = "1234568")))
        assertTrue(result.reused); assertFalse(result.sameIssueHeld)
    }
    @Test fun currentUnsentDraftIsNotPriorEffectButAnyJournalHolds() {
        assertFalse(inspect(listOf(entry(id = "current"))).sameIssueHeld)
        assertTrue(inspect(listOf(entry(id = "current", journal = "c".repeat(64)))).sameIssueHeld)
    }
    @Test fun unknownRelevantOrUnscopedRecordsNeverBecomeWarningOverride() {
        for (scope in listOf(photo, null)) assertThrows(IllegalStateException::class.java) {
            inspect(emptyList(), listOf(LegacyIssueResolver.Unknown(scope, "d".repeat(64))))
        }
    }
    @Test fun missingNonvehicleIssueIdCannotBeInventedByResolver() {
        val old = LegacyIssueResolver.Entry("old", photo, ReportIssueIdentity.Kind.NONVEHICLE,
            "1280", manifestSha256 = "b".repeat(64))
        assertThrows(IllegalArgumentException::class.java) { inspect(listOf(old)) }
    }
    @Test fun snapshotIsOrderStableButBindsEveryManifestAndJournal() {
        val a = entry(id = "one"); val b = entry(id = "two", plate = "1234568")
        assertEquals(inspect(listOf(a,b)).digest, inspect(listOf(b,a)).digest)
        assertNotEquals(inspect(listOf(a)).digest, inspect(listOf(a.copy(journalSha256 = "c".repeat(64)))).digest)
        assertNotEquals(inspect(listOf(a)).digest, inspect(listOf(a.copy(manifestSha256 = "d".repeat(64)))).digest)
    }
    @Test fun duplicateAliasesRefuseRatherThanCollapsingEvidence() {
        assertThrows(IllegalStateException::class.java) { inspect(listOf(entry(), entry())) }
    }
}
