package io.github.reihlinstinct.reporter.municipal

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/**
 * Sequential multi-report runner semantics. Synthetic ids and outcomes only;
 * [submitOne] is scripted, no network, no municipal contract claimed.
 */
class BatchSubmitterTest {
    @get:Rule val tmp = TemporaryFolder()

    private lateinit var dir: File
    private fun journal(ids: List<String>): BatchJournal {
        dir = tmp.newFolder("batches")
        return BatchJournalStore.create(dir, ids, nowEpochMs = 1000)
    }
    private fun store(journal: BatchJournal) = BatchJournalStore.forBatch(dir, journal.batchId)

    private fun submitted(case: String?) = SubmissionCoordinator.Outcome.Submitted(case)
    private fun blocked(reason: SubmissionCoordinator.Reason) =
        SubmissionCoordinator.Outcome.Blocked(reason, "synthetic-detail")

    @Test fun allSucceedInJournalOrderWithCaseNumbers() {
        val j = journal(listOf("r1", "r2", "r3"))
        val calls = mutableListOf<String>()
        val result = BatchSubmitter(store(j), clock = { 2000 }, submitOne = { id ->
            calls += id; submitted("0000-00000$id")
        }).run()
        assertEquals(listOf("r1", "r2", "r3"), calls)
        assertEquals(BatchJournal.COMPLETE, result.journal.status)
        assertEquals(3, result.sent)
        assertNull(result.stoppedAt)
        assertEquals(listOf("0000-00000r1", "0000-00000r2", "0000-00000r3"),
            result.journal.reports.map { it.caseNumber })
        // Durable: a fresh load sees the final receipts.
        assertEquals(BatchJournal.COMPLETE, store(j).load()!!.status)
    }

    @Test fun alreadySubmittedCountsAsSentAndContinues() {
        val j = journal(listOf("r1", "r2"))
        val result = BatchSubmitter(store(j), submitOne = { id ->
            if (id == "r1") SubmissionCoordinator.Outcome.AlreadySubmitted("0000-9") else submitted("0000-8")
        }).run()
        assertEquals(BatchJournal.COMPLETE, result.journal.status)
        assertEquals(listOf("0000-9", "0000-8"), result.journal.reports.map { it.caseNumber })
    }

    @Test fun preNetworkRefusalStopsRunAndLeavesRestPending() {
        val j = journal(listOf("r1", "r2", "r3"))
        val calls = mutableListOf<String>()
        val result = BatchSubmitter(store(j), submitOne = { id ->
            calls += id
            if (id == "r2") blocked(SubmissionCoordinator.Reason.NOT_READY) else submitted(null)
        }).run()
        assertEquals(listOf("r1", "r2"), calls)
        assertEquals("r2", result.stoppedAt)
        assertEquals(BatchJournal.STOPPED, result.journal.status)
        assertEquals(BatchReportReceipt.SENT, result.journal.receipt("r1")!!.status)
        assertEquals(BatchReportReceipt.BLOCKED, result.journal.receipt("r2")!!.status)
        assertEquals("NOT_READY", result.journal.receipt("r2")!!.reason)
        assertEquals(BatchReportReceipt.PENDING, result.journal.receipt("r3")!!.status)
    }

    @Test fun uncertainOutcomeStopsAndIsNeverRetriedOrSkipped() {
        val j = journal(listOf("r1", "r2"))
        val calls = mutableListOf<String>()
        val first = BatchSubmitter(store(j), submitOne = { id ->
            calls += id
            if (id == "r1") blocked(SubmissionCoordinator.Reason.MUNICIPAL_REVIEW_NEEDED) else submitted(null)
        }).run()
        assertEquals(BatchReportReceipt.UNCERTAIN, first.journal.receipt("r1")!!.status)
        assertEquals(BatchReportReceipt.PENDING, first.journal.receipt("r2")!!.status)
        // A new explicit run must not re-attempt the uncertain report and must
        // not skip past it to r2: zero calls, still stopped at r1.
        val second = BatchSubmitter(store(j), submitOne = { id -> calls += id; submitted(null) }).run()
        assertEquals(listOf("r1"), calls)
        assertEquals("r1", second.stoppedAt)
        assertEquals(BatchJournal.STOPPED, second.journal.status)
        assertEquals(BatchReportReceipt.PENDING, second.journal.receipt("r2")!!.status)
    }

    @Test fun blockedReportIsRetriedOnlyOnANewExplicitRun() {
        val j = journal(listOf("r1", "r2"))
        val calls = mutableListOf<String>()
        var r1Fails = true
        fun attempt(id: String): SubmissionCoordinator.Outcome {
            calls += id
            if (id == "r1" && r1Fails) return blocked(SubmissionCoordinator.Reason.MISSING_CREDENTIALS)
            return submitted(null)
        }
        BatchSubmitter(store(j), submitOne = ::attempt).run()
        assertEquals(listOf("r1"), calls)
        r1Fails = false
        val second = BatchSubmitter(store(j), submitOne = ::attempt).run()
        assertEquals(listOf("r1", "r1", "r2"), calls)
        assertEquals(BatchJournal.COMPLETE, second.journal.status)
    }

    @Test fun sentReportsAreNeverReplayedAcrossRuns() {
        val j = journal(listOf("r1", "r2"))
        val calls = mutableListOf<String>()
        BatchSubmitter(store(j), submitOne = { id ->
            calls += id
            if (id == "r2") blocked(SubmissionCoordinator.Reason.MUNICIPAL_API_FAILURE) else submitted("0000-1")
        }).run()
        // r1 is durably sent; r2 is uncertain. A new run makes no calls at all.
        val second = BatchSubmitter(store(j), submitOne = { id -> calls += id; submitted("0000-2") }).run()
        assertEquals(listOf("r1", "r2"), calls)
        assertEquals("r2", second.stoppedAt)
        assertEquals("0000-1", second.journal.receipt("r1")!!.caseNumber)
    }

    @Test fun crashMidAttemptReconcilesThroughSubmitOne() {
        val j = journal(listOf("r1", "r2"))
        // Simulate a crash: intent journaled for r1, no outcome, no batch status.
        val loaded = store(j).load()!!
        loaded.receipt("r1")!!.status = BatchReportReceipt.SENDING
        store(j).save(loaded)
        // The per-report state machine (inside submitOne) is authoritative: it
        // short-circuits an already-filed report without any network call.
        val result = BatchSubmitter(store(j), submitOne = { id ->
            if (id == "r1") SubmissionCoordinator.Outcome.AlreadySubmitted("0000-7") else submitted("0000-6")
        }).run()
        assertEquals(BatchJournal.COMPLETE, result.journal.status)
        assertEquals(listOf("0000-7", "0000-6"), result.journal.reports.map { it.caseNumber })
    }

    @Test fun callerCrashIsLocalFailureAndStops() {
        val j = journal(listOf("r1"))
        val result = BatchSubmitter(store(j), submitOne = { throw IllegalStateException("synthetic crash") }).run()
        assertEquals(BatchReportReceipt.UNCERTAIN, result.journal.receipt("r1")!!.status)
        assertEquals("LOCAL_FAILURE", result.journal.receipt("r1")!!.reason)
        assertEquals(BatchJournal.STOPPED, result.journal.status)
    }

    @Test fun concurrentRunIsRefused() {
        val j = journal(listOf("r1"))
        val s = store(j)
        s.withRunLock<Unit> {
            assertThrows(MunicipalReviewNeededException::class.java) {
                BatchSubmitter(s, submitOne = { submitted(null) }).run()
            }
        }
    }

    @Test fun uncertainStopSurvivesColdRecreationWithZeroLaterEffects() {
        val j = journal(listOf("r1", "r2", "r3"))
        val first = mutableListOf<String>()
        BatchSubmitter(store(j), submitOne = { id ->
            first += id
            if (id == "r2") blocked(SubmissionCoordinator.Reason.MUNICIPAL_REVIEW_NEEDED) else submitted("0000-1")
        }).run()
        assertEquals(listOf("r1", "r2"), first)
        // "Cold" recreation: rediscover from disk with brand-new objects only.
        val reborn = BatchJournalStore.discoverIncomplete(dir).journal!!
        assertEquals(j.batchId, reborn.batchId)
        assertTrue(reborn.hasUnresolvedOutcome())
        val second = mutableListOf<String>()
        val result = BatchSubmitter(BatchJournalStore.forBatch(dir, reborn.batchId), submitOne = { id ->
            second += id; submitted("0000-2")
        }).run()
        assertTrue("no report may be attempted after cold recreation: $second", second.isEmpty())
        assertEquals("r2", result.stoppedAt)
        assertEquals(BatchReportReceipt.SENT, result.journal.receipt("r1")!!.status)
        assertEquals(BatchReportReceipt.PENDING, result.journal.receipt("r3")!!.status)
    }
}
