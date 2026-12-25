package io.github.reihlinstinct.reporter.core

import io.github.reihlinstinct.reporter.ledger.DraftCodec
import org.junit.Assert.*
import org.junit.Test

class ReuseWarningReviewTest {
    private fun draft() = ReviewDraft(Evidence("synthetic-id", "a".repeat(64), null, 31.77, 35.21),
        "", "synthetic street 1", "municipal:1280", "synthetic infrastructure request", emptySet(),
        nonparkingIssueId = "synthetic-issue")
    private fun warning(d: ReviewDraft) = ReportIssueIdentity.ReuseWarning(d.evidence.originalSha256,
        "b".repeat(64), d.digest(), "c".repeat(64))
    @Test fun persistentIssueAndAcknowledgmentRoundTripWithoutChangingManifest() {
        val d = draft(); val w = warning(d); val reviewed = ReuseWarningReview.acknowledge(d,w)
        assertEquals(d.digest(), reviewed.digest()); assertTrue(ReuseWarningReview.current(reviewed,w))
        assertEquals(reviewed, DraftCodec.decode(DraftCodec.encode(reviewed)))
    }
    @Test fun oldDraftNeverGetsAnInventedIssueIdOrAck() {
        val old = draft().copy(nonparkingIssueId = null)
        val decoded = DraftCodec.decode(DraftCodec.encode(old))
        assertNull(decoded.nonparkingIssueId); assertNull(decoded.reuseAcknowledgment)
        assertThrows(IllegalArgumentException::class.java) { ReuseWarningReview.acknowledge(decoded,warning(decoded)) }
    }
    @Test fun editsInvalidateAcknowledgmentAndIssueIdentityRemainsStable() {
        val d = draft(); val w = warning(d); val a = ReuseWarningReview.acknowledge(d,w)
        val edited = a.edit(text="changed")
        assertEquals(d.nonparkingIssueId,edited.nonparkingIssueId); assertNull(edited.reuseAcknowledgment)
        assertFalse(ReuseWarningReview.current(a.copy(exactHebrewText="changed"),w))
        assertFalse(ReuseWarningReview.current(a,w.copy(evidenceSnapshot="d".repeat(64))))
    }
    @Test fun parkingCannotUseNonparkingWarningAcknowledgment() {
        val d = draft().copy(subject="municipal:1145",plate="1111111")
        assertThrows(IllegalArgumentException::class.java) { ReuseWarningReview.acknowledge(d,warning(d)) }
    }
    @Test fun issueIdIsDigestBoundAndMalformedStateRefuses() {
        val d = draft(); assertNotEquals(d.digest(),d.copy(nonparkingIssueId="other-issue").digest())
        assertThrows(IllegalArgumentException::class.java) { d.copy(nonparkingIssueId="bad issue") }
        assertThrows(IllegalArgumentException::class.java) { d.copy(reuseAcknowledgment=warning(d).copy(originalSha256="f".repeat(64))) }
    }
    @Test fun evidenceChangeThenRevertNeverRevivesAck() {
        val d = draft().copy(confirmedTime="2026-11-24T08:00:00+02:00")
        val w = warning(d); val reviewed = ReuseWarningReview.acknowledge(d,w)
        val reverted = reviewed.confirmEvidence("2026-11-24T08:01:00+02:00",31.77,35.21)
            .confirmEvidence("2026-11-24T08:00:00+02:00",31.77,35.21)
        assertEquals(d.digest(),reverted.digest()); assertFalse(ReuseWarningReview.current(reverted,w))
        val photo = ExtraPhoto(Evidence("second", "e".repeat(64), null, null, null), "originals/second.jpg")
        val removed = reviewed.addPhotos(listOf(photo)).removePhoto("second")
        assertEquals(d.digest(),removed.digest()); assertFalse(ReuseWarningReview.current(removed,w))
    }
    @Test fun contradictoryParkingOverrideAndReopenRefuseAck() {
        for (subject in listOf("municipal:1144", "municipal:1145")) {
            val d = draft().copy(subject=subject,plateRequired=false)
            assertThrows(IllegalArgumentException::class.java) { ReuseWarningReview.acknowledge(d,warning(d)) }
        }
        val d = draft(); val w = warning(d)
        val persisted = DraftCodec.decode(DraftCodec.encode(ReuseWarningReview.acknowledge(d,w)))
        assertFalse(ReuseWarningReview.current(ReuseWarningReview.reopen(persisted),w))
    }
}
