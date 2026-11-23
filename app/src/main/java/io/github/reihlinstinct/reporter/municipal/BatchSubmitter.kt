package io.github.reihlinstinct.reporter.municipal

/**
 * Sequential sender for one multi-report batch. Pure orchestration over the
 * EXISTING single-report submit path ([submitOne] runs the unchanged
 * SubmissionCoordinator flow for one ledger report): one municipal case per
 * report, in journal order, each with its own durable state file.
 *
 * Partial-failure and no-replay rules (deliberately strict; the CI batch
 * bridge uses the same poison semantics):
 * - reports are sent strictly in journal order; no skip, reorder or parallel;
 * - a report already SENT in the journal is never submitted again, even if
 *   its outcome line was lost after the per-report state reached the city
 *   (the journal is rewritten from its own durable copy);
 * - the first non-success outcome STOPS the run: an "uncertain" outcome
 *   (the city may have written something) is never retried by the batch and
 *   blocks any later report until a human reconciles it; a "blocked"
 *   outcome is a certain pre-network refusal - a NEW explicit user tap may
 *   re-attempt it, but the same run never loops;
 * - an entry left as "sending" by a crash is re-attempted only through the
 *   fail-closed per-report state machine, which short-circuits a completed
 *   report and refuses an uncertain one;
 * - every intent and every outcome is journaled before the next step.
 */
class BatchSubmitter(
    private val store: BatchJournalStore,
    private val clock: () -> Long = { System.currentTimeMillis() },
    private val submitOne: (stableId: String) -> SubmissionCoordinator.Outcome,
) {
    data class Result(
        val journal: BatchJournal,
        /** stableId of the report the run stopped at; null when it ran to the end. */
        val stoppedAt: String?,
        val sent: Int,
        val total: Int,
    )

    fun run(onUpdate: () -> Unit = {}): Result = store.withRunLock {
        val journal = store.load() ?: throw MunicipalInputException("Batch journal missing.")
        journal.status = BatchJournal.SENDING
        store.save(journal)
        onUpdate()
        var stoppedAt: String? = null
        for (entry in journal.reports) {
            when (entry.status) {
                BatchReportReceipt.SENT -> continue
                BatchReportReceipt.UNCERTAIN -> {
                    // Never auto-retry an uncertain municipal outcome, and
                    // never skip past it to a later report.
                    stoppedAt = entry.stableId
                    break
                }
                else -> Unit
            }
            if (stoppedAt != null) break
            entry.status = BatchReportReceipt.SENDING
            entry.updatedAtEpochMs = clock()
            store.save(journal)
            onUpdate()
            val outcome = try {
                submitOne(entry.stableId)
            } catch (e: Exception) {
                // A caller-side crash is not a municipal answer; label it
                // local and stop, exactly like the single-report path.
                SubmissionCoordinator.Outcome.Blocked(
                    SubmissionCoordinator.Reason.LOCAL_FAILURE, e.javaClass.simpleName)
            }
            entry.updatedAtEpochMs = clock()
            when (outcome) {
                is SubmissionCoordinator.Outcome.Submitted -> {
                    entry.status = BatchReportReceipt.SENT
                    entry.caseNumber = outcome.caseNumber
                    entry.reason = null; entry.detail = null
                }
                is SubmissionCoordinator.Outcome.AlreadySubmitted -> {
                    entry.status = BatchReportReceipt.SENT
                    entry.caseNumber = outcome.caseNumber
                    entry.reason = null; entry.detail = null
                }
                is SubmissionCoordinator.Outcome.Blocked -> {
                    val uncertain = outcome.reason in setOf(
                        SubmissionCoordinator.Reason.MUNICIPAL_REVIEW_NEEDED,
                        SubmissionCoordinator.Reason.MUNICIPAL_API_FAILURE,
                        SubmissionCoordinator.Reason.LOCAL_FAILURE,
                    )
                    entry.status = if (uncertain) BatchReportReceipt.UNCERTAIN else BatchReportReceipt.BLOCKED
                    entry.reason = outcome.reason.name
                    entry.detail = outcome.detail
                    stoppedAt = entry.stableId
                }
            }
            store.save(journal)
            onUpdate()
            if (stoppedAt != null) break
        }
        journal.status = when {
            journal.reports.all { it.status == BatchReportReceipt.SENT } -> BatchJournal.COMPLETE
            stoppedAt != null -> BatchJournal.STOPPED
            else -> BatchJournal.OPEN
        }
        store.save(journal)
        onUpdate()
        Result(journal.copy(), stoppedAt, journal.reports.count { it.status == BatchReportReceipt.SENT }, journal.reports.size)
    }
}
