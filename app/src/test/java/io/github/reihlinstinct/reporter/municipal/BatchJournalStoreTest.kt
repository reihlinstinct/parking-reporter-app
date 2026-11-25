package io.github.reihlinstinct.reporter.municipal

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** Durable local receipt journal: persistence shape, fail-closed reads, atomic writes. */
class BatchJournalStoreTest {
    @get:Rule val tmp = TemporaryFolder()

    @Test fun createPersistsAndLoadsRoundTrip() {
        val dir = tmp.newFolder("batches")
        val journal = BatchJournalStore.create(dir, listOf("r1", "r2"), nowEpochMs = 1234)
        val loaded = BatchJournalStore.forBatch(dir, journal.batchId).load()!!
        assertEquals(journal.batchId, loaded.batchId)
        assertEquals(1234, loaded.createdAtEpochMs)
        assertEquals(BatchJournal.OPEN, loaded.status)
        assertEquals(listOf("r1", "r2"), loaded.reports.map { it.stableId })
        assertTrue(loaded.reports.all { it.status == BatchReportReceipt.PENDING })
        // No tmp file is left behind.
        assertEquals(listOf("${journal.batchId}.json"), File(dir, "").listFiles()!!.map { it.name }.sorted())
    }

    @Test fun receiptUpdateSurvivesReload() {
        val dir = tmp.newFolder("batches")
        val journal = BatchJournalStore.create(dir, listOf("r1"))
        val store = BatchJournalStore.forBatch(dir, journal.batchId)
        val loaded = store.load()!!
        loaded.receipt("r1")!!.apply {
            status = BatchReportReceipt.SENT; caseNumber = "0000-1"; updatedAtEpochMs = 42
        }
        loaded.status = BatchJournal.COMPLETE
        store.save(loaded)
        val again = store.load()!!
        assertEquals(BatchJournal.COMPLETE, again.status)
        assertEquals("0000-1", again.receipt("r1")!!.caseNumber)
        assertEquals(42, again.receipt("r1")!!.updatedAtEpochMs)
    }

    @Test fun createRefusesEmptyDuplicateAndBadIds() {
        val dir = tmp.newFolder("batches")
        assertThrows(IllegalArgumentException::class.java) { BatchJournalStore.create(dir, emptyList()) }
        assertThrows(IllegalArgumentException::class.java) { BatchJournalStore.create(dir, listOf("r1", "r1")) }
        assertThrows(IllegalArgumentException::class.java) { BatchJournalStore.create(dir, listOf("../escape")) }
    }

    @Test fun missingJournalLoadsNullAndMalformedRefuses() {
        val dir = tmp.newFolder("batches")
        val store = BatchJournalStore.forBatch(dir, "b-1")
        assertNull(store.load())
        File(dir, "b-1.json").writeText("{\"version\":1,\"batch_id\":\"b-1\",\"status\":\"bogus\",\"reports\":[]}")
        assertThrows(IllegalStateException::class.java) { store.load() }
    }

    @Test fun midAttemptSendingEntryLoadsAsRecorded() {
        val dir = tmp.newFolder("batches")
        val journal = BatchJournalStore.create(dir, listOf("r1"))
        val store = BatchJournalStore.forBatch(dir, journal.batchId)
        val loaded = store.load()!!
        loaded.receipt("r1")!!.status = BatchReportReceipt.SENDING
        store.save(loaded)
        // The unknown outcome is visible as SENDING, never silently re-marked.
        assertEquals(BatchReportReceipt.SENDING, store.load()!!.receipt("r1")!!.status)
    }

    @Test fun coldStartDiscoversNewestUnfinishedBatchAndSkipsComplete() {
        val dir = tmp.newFolder("batches")
        val done = BatchJournalStore.create(dir, listOf("a1"), nowEpochMs = 3000)
        done.status = BatchJournal.COMPLETE
        BatchJournalStore.forBatch(dir, done.batchId).save(done)
        val older = BatchJournalStore.create(dir, listOf("b1"), nowEpochMs = 1000)
        val newer = BatchJournalStore.create(dir, listOf("c1", "c2"), nowEpochMs = 2000)
        val found = BatchJournalStore.discoverIncomplete(dir)
        assertEquals(newer.batchId, found.journal!!.batchId)
        assertEquals(0, found.unreadable)
        assertTrue(older.batchId != found.journal!!.batchId)
    }

    @Test fun coldStartCountsUnreadableJournalInsteadOfHidingIt() {
        val dir = tmp.newFolder("batches")
        File(dir, "broken.json").writeText("not json")
        val found = BatchJournalStore.discoverIncomplete(dir)
        assertNull(found.journal)
        assertEquals(1, found.unreadable)
        assertNull(BatchJournalStore.discoverIncomplete(File(dir, "missing")).journal)
    }

    @Test fun uncertainOrCrashedSendingEntryIsAnUnresolvedOutcome() {
        val dir = tmp.newFolder("batches")
        val journal = BatchJournalStore.create(dir, listOf("r1", "r2"), nowEpochMs = 1)
        assertTrue(!journal.hasUnresolvedOutcome())
        journal.reports[0].status = BatchReportReceipt.SENT
        journal.reports[1].status = BatchReportReceipt.SENDING
        assertTrue(journal.hasUnresolvedOutcome())
        journal.reports[1].status = BatchReportReceipt.UNCERTAIN
        assertTrue(journal.hasUnresolvedOutcome())
        journal.reports[1].status = BatchReportReceipt.BLOCKED
        assertTrue(!journal.hasUnresolvedOutcome())
    }

    @Test fun corruptJournalIsReportedEvenWhenAUsableJournalExists() {
        val dir = tmp.newFolder("batches")
        val good = BatchJournalStore.create(dir, listOf("g1"), nowEpochMs = 5)
        File(dir, "broken.json").writeText("{\"version\": 1")
        File(dir, "bad id.json").writeText("{}")
        val found = BatchJournalStore.discoverIncomplete(dir)
        assertEquals(good.batchId, found.journal!!.batchId)
        assertEquals(2, found.unreadable)
    }

    @Test fun batchesPathThatIsAFileIsAnErrorNotAnEmptyResult() {
        val file = tmp.newFile("batches")
        val found = BatchJournalStore.discoverIncomplete(file)
        assertNull(found.journal)
        assertEquals(1, found.unreadable)
    }

    @Test fun missingBatchesDirectoryIsHealthyEmpty() {
        val found = BatchJournalStore.discoverIncomplete(File(tmp.root, "never-created"))
        assertNull(found.journal)
        assertEquals(0, found.unreadable)
    }
}
