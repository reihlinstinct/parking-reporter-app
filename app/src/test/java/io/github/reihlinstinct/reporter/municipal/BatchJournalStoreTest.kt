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
}
