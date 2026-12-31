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
}
