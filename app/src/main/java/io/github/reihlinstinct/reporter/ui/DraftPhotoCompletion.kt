package io.github.reihlinstinct.reporter.ui

import io.github.reihlinstinct.reporter.core.ExtraPhoto
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.evidence.MultiPhotoImport
import io.github.reihlinstinct.reporter.ledger.DraftCodec
import io.github.reihlinstinct.reporter.ledger.PhotoClaim
import io.github.reihlinstinct.reporter.ledger.LedgerSession
import io.github.reihlinstinct.reporter.ledger.ReportDao
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.withContext
import java.io.File

/**
 * Binding rules for photo add/remove results (issue #763 review follow-up).
 *
 * A picker or camera session takes real time, and while it is open the person can
 * back out, open another record, or save edits. Two bindings keep a late result
 * from landing on the wrong record:
 *
 * 1. [recipientMatches] binds the result to the draft the picker/camera was
 *    LAUNCHED for, not the draft open when the result arrives. A result without
 *    a launch binding (process recreated while the system picker/camera was up)
 *    is refused: attaching it to whatever draft happens to be open is exactly
 *    the failure this binding exists to prevent.
 * 2. [applicationFor] lets a committed result overwrite the open in-memory
 *    draft only while that draft is still the exact record and revision the
 *    operation started from; otherwise the ledger already holds the truth and
 *    the UI just refreshes its list.
 */
internal object DraftPhotoCompletion {
    /** True when the draft open at result arrival is the one the picker/camera was
     *  launched for. A null binding (lost launch state) never matches. */
    fun recipientMatches(openStableId: String?, boundRecipientId: String?): Boolean =
        boundRecipientId != null && openStableId == boundRecipientId

    /** The revision the open draft should advance to when a committed result may be
     *  applied to it, or null when the result must NOT touch the open draft: the
     *  open record changed (A -> B), the same record advanced past the operation's
     *  starting revision, or no draft is open. */
    fun applicationFor(openStableId: String?, openRevision: Long, opStableId: String, opStartRevision: Long): Long? =
        if (openStableId == opStableId && openRevision == opStartRevision) opStartRevision + 1 else null

    /** A photo add/remove completion is announced only on the draft its result was
     *  actually applied to. A superseded result (the person moved to another record
     *  or the record advanced) still landed in the ledger, but a "photos added" /
     *  "removed" banner over a DIFFERENT open draft would mislead, so none shows. */
    fun announcesCompletion(applyTo: Long?): Boolean = applyTo != null

    /** A photo add/remove REFUSAL or FAILURE (duplicate/limit refusal, import or
     *  commit error) is announced only while the open draft is still the exact record
     *  AND revision the operation started on. Over another record (A -> B) or over
     *  the same record at an advanced revision, the message would misattribute A's
     *  failure to state that is no longer A's operation context. */
    fun announcesFailure(openStableId: String?, openRevision: Long, opStableId: String, opStartRevision: Long): Boolean =
        applicationFor(openStableId, openRevision, opStableId, opStartRevision) != null

    /** The message key for an immediate recipient rejection at result arrival. EVERY
     *  rejection announces - a lost picker/camera action is never silent, whatever is
     *  on screen - and always with the SAME neutral, non-attributing retry text: the
     *  bound recipient may be closed or recreated, and another record may be open, so
     *  the message neither names the bound record nor reads as a failure of the
     *  record on screen. */
    fun immediateRefusalMessageKey(openStableId: String?, boundRecipientId: String?): String =
        "shell.photos.not_added_retry"
}

/**
 * Claims the prepared copies and stores the updated draft in one SQLite transaction.
 *
 * Ownership invariant: the commit and the [committed] bookkeeping are one
 * non-cancellable region, so there is no window - including cancellation landing
 * on the dispatcher return - in which the ledger has claimed the copies but this
 * function would still discard them. Copies are discarded ONLY while unclaimed,
 * and the discard itself is non-cancellable so a cancelled caller cannot leak
 * unclaimed copies either. Whatever fails after the commit ([afterCommit], UI
 * state, a reload) never deletes the now-claimed originals.
 *
 * [afterCommit] runs inside the no-discard region right after the commit; it
 * exists so tests can inject a post-commit failure or hold the operation
 * in flight at the exact completion boundary.
 */
internal suspend fun commitPreparedPhotos(
    ledger: LedgerSession<ReportDao>,
    draft: ReviewDraft,
    startRevision: Long,
    prepared: MultiPhotoImport.Prepared.Ready,
    afterCommit: suspend () -> Unit = {},
    deleteOrphaned: (File) -> Boolean,
): ReviewDraft {
    var committed = false
    try {
        val updated = draft.addPhotos(prepared.photos)
        // Whole-set 1-based position: the primary is 1, the first extra is 2,
        // matching the strip's displayed numbering (extra #1 shows as photo 2).
        val position = draft.extraPhotos.size + 1
        val claims = prepared.photos.mapIndexed { i, p ->
            PhotoClaim(p.evidence.originalSha256, draft.evidence.stableId,
                p.evidence.stableId, p.relativePath, position + i + 1)
        }
        // One non-cancellable region from the ledger commit through the ownership
        // flag: after this block, [committed] is the ground truth about who owns
        // the copies, however the caller's job is cancelled.
        // One admitted, non-cancellable unit: the session refuses instead of touching a closed
        // pool, and it cannot release the slot before the transaction has finished. [committed] is
        // set INSIDE that block: cancellation landing on the dispatcher return must not leave the
        // copies looking unclaimed after the transaction has already committed them.
        val admitted = ledger.withLedger { dao ->
            // reviewedDigest is cleared: a changed photo set must be reviewed again.
            dao.addPhotos(draft.evidence.stableId, startRevision, claims, DraftCodec.encode(updated), null)
            committed = true
            true
        } ?: false
        check(admitted) { "ledger session closed before the photo commit" }
        afterCommit()
        return updated
    } catch (e: Exception) {
        if (!committed) withContext(Dispatchers.IO + NonCancellable) { prepared.discard(deleteOrphaned) }
        throw e
    }
}

/**
 * Releases one secondary photo and stores the updated draft in one SQLite
 * transaction, then deletes the now-unowned original file. The release commit
 * and the file delete are one non-cancellable region: the file is deleted only
 * after the ledger no longer references it, and cancellation cannot interrupt
 * the pair halfway.
 *
 * [afterCommit] runs after the ledger commit; it exists so tests can inject a
 * post-commit failure or hold the operation in flight at the completion boundary.
 */
internal suspend fun commitRemovedPhoto(
    ledger: LedgerSession<ReportDao>,
    draft: ReviewDraft,
    startRevision: Long,
    target: ExtraPhoto,
    noBackupFilesDir: File,
    afterCommit: suspend () -> Unit = {},
    deleteOrphaned: (File) -> Boolean,
): ReviewDraft {
    val updated = draft.removePhoto(target.evidence.stableId)
    // removePhoto is a transaction that returns Unit: it throws when the claim is not this report's
    // or the draft moved on, so there is no count to compare. Only admission can be refused here,
    // and a refusal means nothing was released.
    //
    // The delete of the now-unowned original happens INSIDE the admitted, non-cancellable block,
    // right after the transaction commits. Outside it, a caller cancelled on the way back from
    // withLedger would leave the claim released and the draft stored while the original stayed on
    // disk - a removal that landed but looked failed, with an orphaned file.
    val admitted = ledger.withLedger { dao ->
        dao.removePhoto(draft.evidence.stableId, startRevision,
            target.evidence.originalSha256, DraftCodec.encode(updated), null)
        // The row no longer references the file: delete the now-unowned original.
        deleteOrphaned(File(noBackupFilesDir, target.relativePath))
        true
    } ?: false
    // A refused admission is a failed removal: the claim is intact and the file stays.
    check(admitted) { "ledger session closed before the photo removal" }
    afterCommit()
    return updated
}
