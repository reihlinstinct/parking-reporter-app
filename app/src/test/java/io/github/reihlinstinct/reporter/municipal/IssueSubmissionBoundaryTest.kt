package io.github.reihlinstinct.reporter.municipal

import io.github.reihlinstinct.reporter.core.LegacyIssueResolver
import io.github.reihlinstinct.reporter.core.ReportIssueIdentity
import java.nio.file.Files
import org.junit.Assert.*
import org.junit.Test

class IssueSubmissionBoundaryTest {
    private val photo = "a".repeat(64)
    private val identity = "b".repeat(64)
    private val manifest = "c".repeat(64)
    private val snapshot = LegacyIssueResolver.Snapshot("d".repeat(64), true, false)
    private fun request(ack: ReportIssueIdentity.ReuseWarning? = null) =
        IssueSubmissionBoundary.Request(ReportIssueIdentity.Kind.NONVEHICLE,
            photo, identity, "synthetic-report", manifest, ack)
    private fun store() = IssueReservationStore(Files.createTempDirectory("synthetic-boundary").toFile())
    @Test fun warningHasNoReservationOrTransportAndAckBindsExactSnapshot() {
        val store = store(); val boundary = IssueSubmissionBoundary(store); var effects = 0
        val warning = boundary.execute(request(), { snapshot }, { true }) { effects++ }
            as IssueSubmissionBoundary.Result.Warning
        assertEquals(0, effects)
        val done = boundary.execute(request(warning.warning), { snapshot }, { true }) { ++effects }
        assertTrue(done is IssueSubmissionBoundary.Result.Completed); assertEquals(1, effects)
        assertTrue(boundary.execute(request(warning.warning), { snapshot }, { true }) { ++effects }
            is IssueSubmissionBoundary.Result.Held)
        assertEquals(1, effects)
    }
    @Test fun changedManifestOrHistoryNeedsNewWarning() {
        val boundary = IssueSubmissionBoundary(store())
        val old = ReportIssueIdentity.ReuseWarning(photo, identity, manifest, snapshot.digest)
        assertTrue(boundary.execute(request(old).copy(manifestSha256 = "e".repeat(64)),
            { snapshot }, { true }) { fail("must not send") } is IssueSubmissionBoundary.Result.Warning)
        assertTrue(boundary.execute(request(old), { snapshot.copy(digest = "f".repeat(64)) },
            { true }) { fail("must not send") } is IssueSubmissionBoundary.Result.Warning)
    }
    @Test fun uncertaintyCannotBeAcknowledgedAndTransportFailureKeepsHold() {
        val store = store(); val boundary = IssueSubmissionBoundary(store())
        val old = ReportIssueIdentity.ReuseWarning(photo, identity, manifest, snapshot.digest)
        assertThrows(IllegalStateException::class.java) {
            boundary.execute(request(old), { snapshot.copy(sameIssueHeld = true) }, { true }) { fail("must not send") }
        }
        val b = IssueSubmissionBoundary(store)
        assertThrows(IllegalStateException::class.java) {
            b.execute(request(old), { snapshot }, { true }) { error("uncertain transport") }
        }
        assertTrue(b.execute(request(old), { snapshot }, { true }) { fail("must not retry") }
            is IssueSubmissionBoundary.Result.Held)
    }
    @Test fun changeAfterReservationKeepsHoldAndNeverSends() {
        val store = store(); val b = IssueSubmissionBoundary(store); var reads = 0
        val old = ReportIssueIdentity.ReuseWarning(photo, identity, manifest, snapshot.digest)
        assertThrows(IllegalStateException::class.java) {
            b.execute(request(old), { if (++reads < 3) snapshot else snapshot.copy(digest = "e".repeat(64)) },
                { true }) { fail("must not send") }
        }
        assertTrue(b.execute(request(old), { snapshot }, { true }) { fail("must not retry") }
            is IssueSubmissionBoundary.Result.Held)
    }
}
