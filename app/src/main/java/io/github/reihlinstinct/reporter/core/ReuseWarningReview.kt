package io.github.reihlinstinct.reporter.core

/** Review-only Warning state. The person's explicit Continue choice binds the current
 * manifest and history. Mutations invalidate it; a production open handler must call
 * reopen() before presenting persisted state. Never transport authority.
 */
object ReuseWarningReview {
    fun reopen(draft: ReviewDraft): ReviewDraft = draft.copy(reuseAcknowledgment = null)
    private fun nonparking(draft: ReviewDraft): Boolean = !draft.needsPlate() &&
        draft.subject !in setOf("municipal:1144", "municipal:1145") && draft.plate.isEmpty() &&
        draft.nonparkingIssueId != null
    fun acknowledge(draft: ReviewDraft, warning: ReportIssueIdentity.ReuseWarning): ReviewDraft {
        require(nonparking(draft))
        require(draft.evidence.originalSha256 == warning.originalSha256 && draft.digest() == warning.manifestSha256)
        return draft.copy(reuseAcknowledgment = warning)
    }
    fun current(draft: ReviewDraft, warning: ReportIssueIdentity.ReuseWarning): Boolean =
        nonparking(draft) &&
            draft.evidence.originalSha256 == warning.originalSha256 &&
            draft.digest() == warning.manifestSha256 && draft.reuseAcknowledgment == warning
}
