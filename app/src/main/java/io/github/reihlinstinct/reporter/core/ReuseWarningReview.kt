package io.github.reihlinstinct.reporter.core

/** Review-only Warning state. The person's explicit Continue choice binds the current
 * manifest and history; a re-open/edit/snapshot change requires fresh review. Not transport.
 */
object ReuseWarningReview {
    fun acknowledge(draft: ReviewDraft, warning: ReportIssueIdentity.ReuseWarning): ReviewDraft {
        require(!draft.needsPlate() && draft.plate.isEmpty() && draft.nonparkingIssueId != null)
        require(draft.evidence.originalSha256 == warning.originalSha256 && draft.digest() == warning.manifestSha256)
        return draft.copy(reuseAcknowledgment = warning)
    }
    fun current(draft: ReviewDraft, warning: ReportIssueIdentity.ReuseWarning): Boolean =
        !draft.needsPlate() && draft.plate.isEmpty() && draft.nonparkingIssueId != null &&
            draft.evidence.originalSha256 == warning.originalSha256 &&
            draft.digest() == warning.manifestSha256 && draft.reuseAcknowledgment == warning
}
