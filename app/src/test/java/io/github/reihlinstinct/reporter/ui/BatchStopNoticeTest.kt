package io.github.reihlinstinct.reporter.ui

import io.github.reihlinstinct.reporter.i18n.I18nTestFiles
import io.github.reihlinstinct.reporter.municipal.BatchJournal
import io.github.reihlinstinct.reporter.municipal.BatchReportReceipt
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The stop notice must match what is actually known about the stopped report (issue 799). */
class BatchStopNoticeTest {
    private fun journal(vararg statuses: String) = BatchJournal(
        "b1", 1L,
        statuses.mapIndexed { i, st -> BatchReportReceipt("r$i", st) }.toMutableList(),
        BatchJournal.STOPPED)

    @Test fun uncertainStopNeverGetsTheGenericRetryAdvice() {
        assertEquals("batch.stopped_uncertain",
            batchStopNoticeKey(journal(BatchReportReceipt.SENT, BatchReportReceipt.UNCERTAIN, BatchReportReceipt.PENDING)))
    }

    @Test fun crashedSendingEntryNeverGetsTheGenericRetryAdvice() {
        assertEquals("batch.stopped_uncertain",
            batchStopNoticeKey(journal(BatchReportReceipt.SENT, BatchReportReceipt.SENDING, BatchReportReceipt.PENDING)))
    }

    @Test fun certainPreNetworkRefusalKeepsTheRetryCopy() {
        assertEquals("batch.stopped",
            batchStopNoticeKey(journal(BatchReportReceipt.SENT, BatchReportReceipt.BLOCKED, BatchReportReceipt.PENDING)))
    }

    @Test fun uncertainWinsWhenBlockedAndUncertainCoexist() {
        assertEquals("batch.stopped_uncertain",
            batchStopNoticeKey(journal(BatchReportReceipt.BLOCKED, BatchReportReceipt.UNCERTAIN)))
    }

    @Test fun uncertainTextIsTranslatedAndHasNoRetryAdvice() {
        val raw = JSONObject(I18nTestFiles.realCatalogText()).getJSONObject("strings")
        val entry = raw.getJSONObject("batch.stopped_uncertain")
        for (code in I18nTestFiles.languageCodes()) {
            assertTrue("batch.stopped_uncertain/$code", entry.optString(code).isNotBlank())
        }
        // Languages come from the catalog helpers, never as literal codes in a test (td423).
        val english = I18nTestFiles.codeNamed("English")
        val source = I18nTestFiles.defaultCode()
        // The generic copy tells the user to fix and try again; the uncertain copy must not.
        assertTrue(raw.getJSONObject("batch.stopped").getString(english).contains("try again"))
        assertFalse(entry.getString(english).contains("try again", ignoreCase = true))
        assertFalse(entry.getString(source).contains("נסה שוב"))
        assertTrue(entry.getString(english).contains("do not send it again", ignoreCase = true))
    }
}
