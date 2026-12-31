package io.github.reihlinstinct.reporter.capture

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class CameraReadinessPolicyTest {
    @Test fun aBindMakesTheScreenReadyWithNoError() {
        val policy = CameraReadinessPolicy()
        assertFalse(policy.settled)
        policy.bound()
        assertTrue(policy.ready)
        assertNull(policy.errorKey)
        assertTrue(policy.settled)
    }

    @Test fun aBindFailureShowsItsOwnKey() {
        val policy = CameraReadinessPolicy()
        policy.bindFailed()
        assertFalse(policy.ready)
        assertEquals("capture.camera_unavailable", policy.errorKey)
        assertTrue(policy.settled)
    }

    @Test fun anExpiredWaitResolvesInsteadOfHanging() {
        // The regression this covers: with a provider future that never completes, nothing
        // used to be set at all and the shutter stayed disabled with no message.
        val policy = CameraReadinessPolicy()
        policy.timedOut()
        assertEquals("capture.camera_unavailable", policy.errorKey)
        assertFalse(policy.ready)
        assertTrue(policy.settled)
    }

    @Test fun publishingHandsTheSettledValuesToTheScreenState() {
        // What the screen actually does after every mutation: copy the outcome into Compose state,
        // because a plain object read during composition would not trigger recomposition.
        val policy = CameraReadinessPolicy()
        var shownReady: Boolean? = null
        var shownError: String? = null
        policy.timedOut()
        policy.publish({ shownReady = it }, { shownError = it })
        assertEquals(false, shownReady)
        assertEquals("capture.camera_unavailable", shownError)
    }

    @Test fun publishingAfterABindClearsTheErrorOnScreen() {
        val policy = CameraReadinessPolicy()
        policy.timedOut()
        policy.bound()
        var shownReady: Boolean? = null
        var shownError: String? = null
        policy.publish({ shownReady = it }, { shownError = it })
        assertEquals(true, shownReady)
        assertNull(shownError)
    }

    @Test fun aLateBindOverridesTheTimeout() {
        val policy = CameraReadinessPolicy()
        policy.timedOut()
        policy.bound()
        assertTrue(policy.ready)
        assertNull(policy.errorKey)
    }

    @Test fun theTimeoutNeverOverwritesARealFailure() {
        val policy = CameraReadinessPolicy()
        policy.bindFailed("capture.failed")
        policy.timedOut()
        assertEquals("capture.failed", policy.errorKey)
    }

    @Test fun aBindFailureAfterABindDoesNotUndoIt() {
        val policy = CameraReadinessPolicy()
        policy.bound()
        policy.bindFailed()
        assertTrue(policy.ready)
        assertNull(policy.errorKey)
    }

    @Test fun theTimeoutOnlyPublishesWhileReadinessIsUnresolved() {
        // The screen's guard asks this before arming and again before publishing, so a guard that
        // was queued and then overtaken cannot write a stale error over the screen.
        val policy = CameraReadinessPolicy()
        assertTrue(policy.shouldPublishTimeout())
        policy.bound()
        assertFalse(policy.shouldPublishTimeout())
        val failed = CameraReadinessPolicy()
        failed.bindFailed()
        assertFalse(failed.shouldPublishTimeout())
        val expired = CameraReadinessPolicy()
        expired.timedOut()
        assertFalse(expired.shouldPublishTimeout())
    }
}
