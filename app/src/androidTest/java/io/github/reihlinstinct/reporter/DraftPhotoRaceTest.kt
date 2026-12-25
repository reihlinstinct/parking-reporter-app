package io.github.reihlinstinct.reporter

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import io.github.reihlinstinct.reporter.core.Evidence
import io.github.reihlinstinct.reporter.core.ExtraPhoto
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.evidence.MultiPhotoImport
import io.github.reihlinstinct.reporter.ledger.DraftCodec
import io.github.reihlinstinct.reporter.ledger.LedgerSession
import io.github.reihlinstinct.reporter.ledger.ReportDao
import io.github.reihlinstinct.reporter.ledger.ReportDatabase
import io.github.reihlinstinct.reporter.ledger.ReportRecord
import io.github.reihlinstinct.reporter.ui.DraftPhotoCompletion
import io.github.reihlinstinct.reporter.ui.commitPreparedPhotos
import io.github.reihlinstinct.reporter.ui.commitRemovedPhoto
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlin.coroutines.coroutineContext
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import java.io.File

/**
 * Regressions for the #763 review finding (pullrequestreview-6014181321): a photo
 * add/remove result must bind to the exact record AND revision it started on, a
 * result whose launch binding was lost must be refused, and a failure or
 * cancellation at/after the ledger commit must never delete claimed originals.
 * The A -> B switches are exercised as REAL in-flight interleavings: the switch
 * happens inside the operation's post-commit window, behind a latch.
 */
class DraftPhotoRaceTest {
    private lateinit var db: ReportDatabase
    private lateinit var ledger: LedgerSession<ReportDao>
    private lateinit var dir: File

    @Before fun setUp() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        db = Room.inMemoryDatabaseBuilder(context, ReportDatabase::class.java).build()
        // #1119: the helpers take the session, not the raw database.
        ledger = LedgerSession(db.reports(), Dispatchers.IO) { db.close() }
        dir = File(context.cacheDir, "race-test-${System.nanoTime()}")
        File(dir, "originals").mkdirs()
    }

    @After fun tearDown() {
        db.close()
        dir.deleteRecursively()
    }

    private fun evidence(id: String, hash: String) = Evidence(id, hash, "2026-01-01T12:00:00Z", 31.0, 35.0)
    private fun draft(id: String, hash: String) = ReviewDraft(evidence(id, hash), "", "", "", "", emptySet())

    private suspend fun seed(d: ReviewDraft) {
        db.reports().reserveChecked(ReportRecord(d.evidence.stableId, d.evidence.originalSha256,
            "originals/${d.evidence.stableId}.jpg", 0L, DraftCodec.encode(d), null))
    }

    private fun preparedExtra(copyName: String, id: String, hash: String): Pair<MultiPhotoImport.Prepared.Ready, File> {
        val copy = File(dir, "originals/$copyName").apply { writeBytes(byteArrayOf(4, 5, 6)) }
        return MultiPhotoImport.Prepared.Ready(listOf(ExtraPhoto(evidence(id, hash), "originals/$copyName")), listOf(copy), 0) to copy
    }

    @Test fun recipientBindsToLaunchDraft() {
        assertTrue(DraftPhotoCompletion.recipientMatches("reportA", "reportA"))
        // Arrival finds another record open (A -> B while the picker/camera was up).
        assertFalse(DraftPhotoCompletion.recipientMatches("reportB", "reportA"))
        // Arrival finds no draft open at all.
        assertFalse(DraftPhotoCompletion.recipientMatches(null, "reportA"))
        // The launch binding was lost (process recreated under the system
        // picker/camera): refuse instead of attaching to whatever is open.
        assertFalse(DraftPhotoCompletion.recipientMatches("reportB", null))
        assertFalse(DraftPhotoCompletion.recipientMatches(null, null))
    }

    @Test fun completionAppliesOnlyToSameRecordAndRevision() {
        assertEquals(1L, DraftPhotoCompletion.applicationFor("reportA", 0L, "reportA", 0L))
        assertNull(DraftPhotoCompletion.applicationFor("reportB", 0L, "reportA", 0L))
        assertNull(DraftPhotoCompletion.applicationFor("reportA", 1L, "reportA", 0L))
        assertNull(DraftPhotoCompletion.applicationFor(null, 0L, "reportA", 0L))
    }

    @Test fun completionAnnouncedOnlyWhenApplied() {
        assertTrue(DraftPhotoCompletion.announcesCompletion(1L))
        assertFalse(DraftPhotoCompletion.announcesCompletion(null))
    }

    @Test fun failureAnnouncedOnlyOnSameRecordAndRevision() {
        // Same record, same starting revision: A's refusal/failure shows over A.
        assertTrue(DraftPhotoCompletion.announcesFailure("reportA", 0L, "reportA", 0L))
        // A -> B switch during the import: A's refusal/failure must not post over B.
        assertFalse(DraftPhotoCompletion.announcesFailure("reportB", 0L, "reportA", 0L))
        // Same record but the revision advanced meanwhile: A's newer state is not
        // the context the failed operation started from.
        assertFalse(DraftPhotoCompletion.announcesFailure("reportA", 1L, "reportA", 0L))
        // Nothing open at all.
        assertFalse(DraftPhotoCompletion.announcesFailure(null, 0L, "reportA", 0L))
    }

    @Test fun immediateRejectionAlwaysAnnouncesNeutrally() {
        // EVERY immediate rejection announces - a lost action is never silent - and
        // always with the SAME neutral, non-attributing retry key: lost binding
        // (process recreation), a different open record, and no open draft alike.
        val key = "shell.photos.not_added_retry"
        assertEquals(key, DraftPhotoCompletion.immediateRefusalMessageKey(null, null))
        assertEquals(key, DraftPhotoCompletion.immediateRefusalMessageKey("reportB", "reportA"))
        assertEquals(key, DraftPhotoCompletion.immediateRefusalMessageKey(null, "reportA"))
        assertEquals(key, DraftPhotoCompletion.immediateRefusalMessageKey("reportB", null))
    }

    @Test fun inFlightAddDoesNotOverwriteSwitchedDraft() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val b = draft("reportB", "c".repeat(64)); seed(b)
        val (prepared, copy) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        // Stand-in for the shell's open-draft state.
        var openId: String? = "reportA"
        var openRevision = 0L
        val switched = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val job = async {
            commitPreparedPhotos(ledger, a, 0L, prepared,
                afterCommit = {
                    // A's commit has landed; BEFORE its result is applied, the
                    // person opens record B. Hold the operation in flight here.
                    openId = "reportB"; openRevision = 0L
                    switched.complete(Unit)
                    release.await()
                },
                deleteOrphaned = { true })
        }
        switched.await()
        release.complete(Unit)
        val updatedA = job.await()
        assertEquals(1, updatedA.extraPhotos.size)
        // The shell's actual application decision for this arrival: B stays B.
        val applyTo = DraftPhotoCompletion.applicationFor(openId, openRevision, a.evidence.stableId, 0L)
        assertNull("A's result must not overwrite the open B draft", applyTo)
        // ...and no "photos added" banner or failure status appears over B for A's result.
        assertFalse(DraftPhotoCompletion.announcesCompletion(applyTo))
        assertFalse(DraftPhotoCompletion.announcesFailure(openId, openRevision, a.evidence.stableId, 0L))
        assertEquals("reportB", openId)
        assertEquals(0L, openRevision)
        // A's ledger update stands and its original is claimed and kept.
        assertEquals(1, db.reports().allClaims().count { it.stableId == "reportA" })
        assertTrue(copy.isFile)
    }

    @Test fun inFlightRemoveDoesNotOverwriteSwitchedDraft() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val b = draft("reportB", "c".repeat(64)); seed(b)
        val (prepared, copy) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        val withExtra = commitPreparedPhotos(ledger, a, 0L, prepared, deleteOrphaned = { true })
        var openId: String? = "reportA"
        var openRevision = 1L
        val switched = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val job = async {
            commitRemovedPhoto(ledger, withExtra, 1L, withExtra.extraPhotos.first(), dir,
                afterCommit = {
                    openId = "reportB"; openRevision = 0L
                    switched.complete(Unit)
                    release.await()
                },
                deleteOrphaned = { f -> f.delete() || !f.exists() })
        }
        switched.await()
        release.complete(Unit)
        job.await()
        // The shell's actual application decision for this arrival: B stays B.
        val applyTo = DraftPhotoCompletion.applicationFor(openId, openRevision, a.evidence.stableId, 1L)
        assertNull(applyTo)
        assertFalse(DraftPhotoCompletion.announcesCompletion(applyTo))
        assertFalse(DraftPhotoCompletion.announcesFailure(openId, openRevision, a.evidence.stableId, 1L))
        assertEquals("reportB", openId)
        assertEquals(0L, openRevision)
        // A's ledger update stands: claim released, removed original deleted.
        assertTrue(db.reports().allClaims().isEmpty())
        assertFalse(copy.exists())
    }

    @Test fun cancellationAtCommitKeepsClaimedOriginal() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val (prepared, copy) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        val discards = java.util.Collections.synchronizedList(mutableListOf<File>())
        val atCommit = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val job = Job()
        val scope = CoroutineScope(coroutineContext + job)
        val deferred = scope.async {
            commitPreparedPhotos(ledger, a, 0L, prepared,
                afterCommit = {
                    // The ledger commit has landed; hold the boundary open so the
                    // caller's cancellation lands HERE, mid-completion.
                    atCommit.complete(Unit)
                    release.await()
                },
                deleteOrphaned = { f -> discards += f; true })
        }
        atCommit.await()
        job.cancel()  // real external cancellation at the actual commit boundary
        release.complete(Unit)
        try {
            deferred.await()
            fail("a cancelled Deferred throws from await even when the ledger work finished")
        } catch (expected: CancellationException) {}
        assertEquals("a committed original is never discarded, cancelled or not", emptyList<File>(), discards)
        assertTrue(copy.isFile)
        assertEquals(1, db.reports().allClaims().size)
        assertEquals(1L, db.reports().all().first { it.stableId == "reportA" }.revision)
    }

    @Test fun rollbackBeforeCommitDiscardsUnclaimedCopies() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val (prepared, copy) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        val discarded = mutableListOf<File>()
        // Revision 7 never existed: the transaction fails BEFORE the commit, so the
        // unclaimed copies are discarded as before.
        val failure = runCatching {
            commitPreparedPhotos(ledger, a, 7L, prepared, deleteOrphaned = { f -> discarded += f; true })
        }.exceptionOrNull()
        assertLedgerRefusal("draft changed, refusing to add photos", failure)
        assertEquals(listOf(copy), discarded)
        assertTrue(db.reports().allClaims().isEmpty())
        assertEquals(0L, db.reports().all().first { it.stableId == "reportA" }.revision)
    }

    @Test fun cancelledCallerStillCannotLeakOrLoseCopies() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val (prepared, copy) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        val discarded = java.util.Collections.synchronizedList(mutableListOf<File>())
        // The caller is cancelled EXTERNALLY while the operation runs: the
        // commit/ownership region and the cleanup are non-cancellable, so the
        // stale-revision rollback still discards the unclaimed copies.
        val started = CompletableDeferred<Unit>()
        val job = Job()
        val scope = CoroutineScope(coroutineContext + job)
        val deferred = scope.async {
            started.complete(Unit)
            runCatching { commitPreparedPhotos(ledger, a, 7L, prepared, deleteOrphaned = { f -> discarded += f; true }) }
        }
        started.await()
        job.cancel()
        // A cancelled Deferred throws JobCancellationException from await even
        // when its body caught the failure; both outcomes are acceptable here -
        // the invariants below are what matter.
        try { deferred.await() } catch (expected: CancellationException) {}
        assertTrue(db.reports().allClaims().isEmpty())
        assertEquals("the rolled-back copies are discarded even under cancellation", listOf(copy), discarded)
    }

    @Test fun removeCommitReleasesClaimAndDeletesOnlyThatOriginal() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val (prepared, copy) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        val withExtra = commitPreparedPhotos(ledger, a, 0L, prepared, deleteOrphaned = { true })
        val updated = commitRemovedPhoto(ledger, withExtra, 1L, withExtra.extraPhotos.first(), dir,
            deleteOrphaned = { f -> f.delete() || !f.exists() })
        assertTrue(updated.extraPhotos.isEmpty())
        assertTrue(db.reports().allClaims().isEmpty())
        assertFalse("the released original is deleted", copy.exists())
        assertEquals(2L, db.reports().all().first { it.stableId == "reportA" }.revision)
    }

    @Test fun removeWithStaleRevisionKeepsClaimAndFile() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val (prepared, copy) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        val withExtra = commitPreparedPhotos(ledger, a, 0L, prepared, deleteOrphaned = { true })
        val failure = runCatching {
            commitRemovedPhoto(ledger, withExtra, 9L, withExtra.extraPhotos.first(), dir,
                deleteOrphaned = { f -> f.delete() || !f.exists() })
        }.exceptionOrNull()
        assertLedgerRefusal("draft changed, refusing to remove photo", failure)
        assertEquals("the claim survives a rolled-back removal", 1, db.reports().allClaims().size)
        assertTrue("the still-owned original is never deleted", copy.isFile)
    }

    private fun assertLedgerRefusal(message: String, failure: Throwable?) {
        assertEquals("unexpected ledger failure: $failure", IllegalStateException::class.java, failure?.javaClass)
        assertEquals(message, failure?.message)
    }

    /** #1120 review: a refused admission must fail the add without keeping or claiming any copy. */
    @Test fun aClosedSessionRefusesTheCommitWithoutClaimingOrKeepingCopies() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val (prepared, _) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        val closed = LedgerSession(db.reports(), Dispatchers.IO) {}
        closed.requestClose()
        var discarded = 0
        val failure = runCatching {
            commitPreparedPhotos(closed, a, 0L, prepared, deleteOrphaned = { discarded += 1; true })
        }.exceptionOrNull()
        assertLedgerRefusal("ledger session closed before the photo commit", failure)
        assertEquals("every copy is discarded because none was claimed", prepared.photos.size, discarded)
        assertTrue("no claim may survive a refused commit", db.reports().allClaims().isEmpty())
    }

    /** #1120 review: a refused admission must fail the removal and leave the original in place. */
    @Test fun aClosedSessionRefusesTheRemovalWithoutDeletingTheOriginal() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val (prepared, copy) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        val withExtra = commitPreparedPhotos(ledger, a, 0L, prepared, deleteOrphaned = { true })
        val closed = LedgerSession(db.reports(), Dispatchers.IO) {}
        closed.requestClose()
        var deleted = 0
        val failure = runCatching {
            commitRemovedPhoto(closed, withExtra, 1L, withExtra.extraPhotos.first(), dir,
                deleteOrphaned = { deleted += 1; true })
        }.exceptionOrNull()
        assertLedgerRefusal("ledger session closed before the photo removal", failure)
        assertEquals("a refused removal must not delete the original", 0, deleted)
        assertEquals("the claim survives a refused removal", 1, db.reports().allClaims().size)
        assertTrue("the still-owned original is never deleted", copy.isFile)
    }

    /** #1120 re-review: cancelling the caller at the removal boundary must not orphan the original. */
    @Test fun cancellingAtTheRemovalBoundaryStillDeletesTheOriginal() = runBlocking {
        val a = draft("reportA", "a".repeat(64)); seed(a)
        val (prepared, copy) = preparedExtra("extra1.jpg", "extra1", "b".repeat(64))
        val withExtra = commitPreparedPhotos(ledger, a, 0L, prepared, deleteOrphaned = { true })
        var deleted = 0
        val job = launch(Dispatchers.Default) {
            val caller = coroutineContext[Job]
            commitRemovedPhoto(ledger, withExtra, 1L, withExtra.extraPhotos.first(), dir,
                // Cancel the caller at the exact boundary: the ledger transaction has committed and
                // the file delete is the next thing to run.
                deleteOrphaned = { f -> caller?.cancel(); deleted += 1; f.delete() || !f.exists() })
        }
        job.join()
        assertEquals("the delete must still run when the caller is cancelled at the boundary", 1, deleted)
        assertFalse("the released original is deleted", copy.exists())
        assertTrue("the claim is gone", db.reports().allClaims().isEmpty())
    }
}
