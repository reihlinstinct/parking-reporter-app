package io.github.reihlinstinct.reporter.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.os.PersistableBundle
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import io.github.reihlinstinct.reporter.i18n.LocalStrings
import io.github.reihlinstinct.reporter.i18n.ProvideStringsIfMissing
import io.github.reihlinstinct.reporter.i18n.Strings
import io.github.reihlinstinct.reporter.ledger.ReportRecord

internal fun pendingReports(records: List<ReportRecord>, sentStableIds: Set<String>): List<ReportRecord> =
    records.filter { it.stableId !in sentStableIds }

internal fun reportsOpenDraftText(strings: Strings, stableId: String): String =
    strings.t("reports.drafts.open", mapOf("id" to stableId.take(8)))

internal fun reportsOpenReadyText(strings: Strings, stableId: String): String =
    strings.t("reports.ready.open", mapOf("id" to stableId.take(8)))

/**
 * Report history plus saved drafts. Local ledger only: no municipal status
 * queries - status comes from municipal email or user-provided info. A saved
 * draft with a ready digest is "ready to send"; anything else is a draft.
 */
@Composable
fun ReportsScreen(records: List<ReportRecord>, open: (ReportRecord) -> Unit, sentIdentifiers: List<String> = emptyList(), sentStableIds: Set<String> = emptySet(), onOpenSent: ((Int) -> Unit)? = null) {
    // A report the city already accepted lives in the history only, never in drafts or ready to send.
    val pending = pendingReports(records, sentStableIds)
    val drafts = pending.filter { it.reviewedDigest == null }
    val ready = pending.filter { it.reviewedDigest != null }
    ProvideStringsIfMissing {
    val s = LocalStrings.current
    var historyQuery by remember { mutableStateOf("") }
    val visibleHistory = matchingHistoryIdentifiers(sentIdentifiers, historyQuery)
    Column(Modifier.fillMaxSize().systemBarsPadding().verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(s.t("reports.title"), style = MaterialTheme.typography.headlineMedium)
        Text(s.t("reports.drafts.title"), style = MaterialTheme.typography.titleMedium)
        if (drafts.isEmpty()) Text(s.t("reports.drafts.empty"), style = MaterialTheme.typography.bodySmall)
        drafts.forEach { record ->
            OutlinedButton(onClick = { open(record) }, modifier = Modifier.fillMaxWidth()) { Text(reportsOpenDraftText(s, record.stableId)) }
        }
        Text(s.t("reports.ready.title"), style = MaterialTheme.typography.titleMedium)
        if (ready.isEmpty()) Text(s.t("reports.ready.empty"), style = MaterialTheme.typography.bodySmall)
        ready.forEach { record ->
            OutlinedButton(onClick = { open(record) }, modifier = Modifier.fillMaxWidth()) { Text(reportsOpenReadyText(s, record.stableId)) }
        }
        Text(s.t("reports.history.title"), style = MaterialTheme.typography.titleMedium)
        if (sentIdentifiers.isEmpty()) Text(s.t("reports.history.empty"), style = MaterialTheme.typography.bodySmall)
        if (sentIdentifiers.isNotEmpty()) {
            OutlinedTextField(
                value = historyQuery,
                onValueChange = { historyQuery = it },
                modifier = Modifier.fillMaxWidth().testTag("history-search"),
                label = { Text(s.t("reports.history.search")) },
                singleLine = true,
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
            )
            if (visibleHistory.isEmpty()) Text(s.t("reports.history.no_matches"), style = MaterialTheme.typography.bodySmall)
        }
        // Retain the original index so a filtered row opens the right receipt.
        visibleHistory.forEach { (index, id) ->
            val tagged = Modifier.testTag("history-identifier")
            Text(id, style = MaterialTheme.typography.bodyLarge, modifier = if (onOpenSent == null) tagged else tagged.fillMaxWidth().clickable { onOpenSent(index) }.padding(vertical = 8.dp))
        }
    }
    }
}

/** Details of one sent report: identifier, sent date, category, address. Rows without a known value are left out. */
@Composable
internal fun SentReportDetailScreen(detail: SentReportDetail, onBack: () -> Unit) {
    ProvideStringsIfMissing {
    val s = LocalStrings.current
    val clipboard = LocalContext.current.getSystemService(ClipboardManager::class.java)
    var copyGeneration by remember(detail.identifier) { mutableStateOf(0L) }
    Column(Modifier.fillMaxSize().systemBarsPadding().verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(s.t("reports.detail.title"), style = MaterialTheme.typography.headlineMedium)
        @Composable fun row(labelKey: String, value: String?, tag: String) {
            if (value == null) return
            Column(Modifier.testTag(tag)) {
                Text(s.t(labelKey), style = MaterialTheme.typography.bodySmall)
                Text(value, style = MaterialTheme.typography.bodyLarge)
            }
        }
        row("reports.detail.case", detail.identifier, "detail-case")
        if (clipboard != null) {
            OutlinedButton(onClick = {
                val clip = ClipData.newPlainText(s.t("reports.detail.case"), detail.identifier)
                // Suppress identifier previews where Android supports sensitive clips.
                clip.description.extras = PersistableBundle().apply {
                    putBoolean("android.content.extra.IS_SENSITIVE", true)
                }
                clipboard.setPrimaryClip(clip)
                copyGeneration++
            }, modifier = Modifier.testTag("history-copy-identifier")) { Text(s.t("reports.detail.copy")) }
            // Each finished copy gets a fresh confirmation node, even when the text repeats.
            // Actual speech and interaction with the system clipboard UI need a TalkBack pass.
            if (copyGeneration > 0) key(copyGeneration) {
                Text(s.t("reports.detail.copied"), style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.testTag("history-copy-confirmation")
                        .semantics { liveRegion = LiveRegionMode.Polite })
            }
        }
        row("reports.detail.sent", detail.sentOn, "detail-sent")
        row("reports.detail.category", detail.category, "detail-category")
        row("reports.detail.address", detail.address, "detail-address")
        OutlinedButton(onClick = onBack, modifier = Modifier.fillMaxWidth()) { Text(s.t("reports.detail.back")) }
    }
    }
}
