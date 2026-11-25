package io.github.reihlinstinct.reporter.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import io.github.reihlinstinct.reporter.i18n.LocalStrings
import io.github.reihlinstinct.reporter.i18n.ProvideStringsIfMissing
import io.github.reihlinstinct.reporter.i18n.Strings
import io.github.reihlinstinct.reporter.ledger.ReportRecord
import io.github.reihlinstinct.reporter.municipal.BatchJournal
import io.github.reihlinstinct.reporter.municipal.BatchReportReceipt
import io.github.reihlinstinct.reporter.municipal.SubmissionCoordinator

/** One receipt line, in the active language: exactly what the batch run recorded, nothing derived. */
internal fun batchReceiptText(strings: Strings, receipt: BatchReportReceipt, ready: Boolean): String = when (receipt.status) {
    BatchReportReceipt.SENT ->
        if (receipt.caseNumber == null) strings.t("shell.submit.sent_unassigned")
        else strings.t("shell.submit.sent", mapOf("case_number" to receipt.caseNumber))
    BatchReportReceipt.SENDING -> strings.t("batch.row.sending")
    BatchReportReceipt.UNCERTAIN -> strings.t("batch.row.uncertain")
    BatchReportReceipt.BLOCKED -> {
        val reason = receipt.reason?.let { runCatching { SubmissionCoordinator.Reason.valueOf(it) }.getOrNull() }
        if (reason == null) strings.t("shell.status.error_generic")
        else municipalOutcomeText(strings, SubmissionCoordinator.Outcome.Blocked(reason, receipt.detail ?: ""))
    }
    else -> strings.t(if (ready) "batch.row.ready" else "batch.row.draft")
}

/**
 * Which stop notice a STOPPED batch shows. A report with an unknown municipal outcome
 * (UNCERTAIN, or SENDING left by a crash) must never get the generic "fix and try again"
 * advice: the city may already hold it. Only a certain pre-network refusal keeps the retry copy.
 */
internal fun batchStopNoticeKey(journal: BatchJournal): String =
    if (journal.hasUnresolvedOutcome()) "batch.stopped_uncertain" else "batch.stopped"

/**
 * Multi-report batch screen: one row per report (tap to open its normal
 * review), per-report receipts, and the single send-all action. Sending is
 * one user action gated by one device unlock; the production gate stays
 * disabled until the shared-journal transport is reviewed (the caller then
 * passes a real authorizer factory and no note).
 */
@Composable
fun BatchScreen(
    journal: BatchJournal,
    records: List<ReportRecord>,
    running: Boolean,
    sendDisabledNote: String?,
    summary: String?,
    onOpen: (String) -> Unit,
    onSendAll: () -> Unit,
    onBack: () -> Unit,
) {
    ProvideStringsIfMissing {
    val s = LocalStrings.current
    Column(Modifier.fillMaxSize().systemBarsPadding().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(s.t("batch.title"), style = MaterialTheme.typography.headlineMedium)
        Text(s.t("batch.subtitle"), style = MaterialTheme.typography.bodyMedium)
        val pendingCount = journal.reports.count {
            it.status != BatchReportReceipt.SENT && it.status != BatchReportReceipt.UNCERTAIN
        }
        // Outcome first: a long batch scrolls, so the warning must not sit below every row.
        if (summary != null) {
            Text(summary, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.testTag("batch-summary"))
        }
        if (journal.status == BatchJournal.STOPPED) {
            Text(s.t(batchStopNoticeKey(journal)), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.testTag("batch-stop-notice"))
        }
        journal.reports.forEach { receipt ->
            val record = records.firstOrNull { it.stableId == receipt.stableId }
            val ready = record?.reviewedDigest != null
            // The receipt/status line is read-only information, so it sits outside the button:
            // a disabled button dims its whole content, which made the status unreadable.
            OutlinedButton(
                onClick = { onOpen(receipt.stableId) },
                enabled = !running && record != null,
                modifier = Modifier.fillMaxWidth().testTag("batch-row-" + receipt.stableId),
            ) {
                Text(s.t("batch.open", mapOf("id" to receipt.stableId.take(8))), modifier = Modifier.fillMaxWidth())
            }
            Text(batchReceiptText(s, receipt, ready), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.fillMaxWidth().testTag("batch-status-" + receipt.stableId))
        }
        if (pendingCount > 0 && journal.status != BatchJournal.COMPLETE) {
            Button(
                onClick = onSendAll,
                enabled = !running && sendDisabledNote == null,
                modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp).testTag("batch-send-all"),
            ) {
                Text(if (running) s.t("batch.row.sending") else s.t("batch.send_all", mapOf("count" to pendingCount)))
            }
            if (sendDisabledNote != null) {
                Text(sendDisabledNote, style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.testTag("batch-send-note"))
            }
        }
        OutlinedButton(onClick = onBack, enabled = !running, modifier = Modifier.fillMaxWidth()) {
            Text(s.t("reports.detail.back"))
        }
    }
    }
}
