package io.github.reihlinstinct.reporter.municipal

import io.github.reihlinstinct.reporter.core.LegacyIssueResolver
import io.github.reihlinstinct.reporter.core.ReportIssueIdentity

/** Inactive Android-free send-boundary port. The production UI must obtain the warning
 * acknowledgment from the person and persist its issue ID before calling this controller.
 * Snapshot/review checks run again immediately before and after a durable reservation.
 */
class IssueSubmissionBoundary(private val store: IssueReservationStore) {
    sealed interface Result<out T> {
        data class Warning(val warning: ReportIssueIdentity.ReuseWarning) : Result<Nothing>
        data object Held : Result<Nothing>
        data class Completed<T>(val value: T) : Result<T>
    }
    data class Request(val kind: ReportIssueIdentity.Kind, val originalSha256: String,
        val identity: String, val reportId: String, val manifestSha256: String,
        val acknowledgment: ReportIssueIdentity.ReuseWarning? = null)
    fun <T> execute(request: Request, history: () -> LegacyIssueResolver.Snapshot,
        reviewUnchanged: () -> Boolean, submit: () -> T): Result<T> {
        check(reviewUnchanged()) { "review changed" }
        val before = history()
        val admission = ReportIssueIdentity.admit(request.kind, request.originalSha256,
            request.identity, request.manifestSha256, before.digest, before.reused,
            before.sameIssueHeld, request.acknowledgment)
        if (!admission.mayReserve) return Result.Warning(requireNotNull(admission.warning))
        check(reviewUnchanged() && history() == before) { "review or history changed" }
        when (store.reserve(request.identity, request.reportId, request.manifestSha256)) {
            is IssueReservationStore.Result.Held -> return Result.Held
            is IssueReservationStore.Result.Reserved -> Unit
        }
        // Any failure after reservation preserves the hold. There is no reset or implicit retry.
        check(reviewUnchanged() && history() == before) { "review or history changed after reservation" }
        return Result.Completed(submit())
    }
}
