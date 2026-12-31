package io.github.reihlinstinct.reporter.capture

internal const val CAMERA_UNAVAILABLE_KEY = "capture.camera_unavailable"

/**
 * Decides when the capture screen stops waiting for CameraX.
 *
 * CameraX can hang instead of failing: on a device or emulator whose camera is listed but not
 * usable, the provider future may never complete, so neither the ready state nor an error is
 * ever produced and the shutter stays disabled with no explanation. This policy makes the
 * outcome explicit - a bind wins, a bind failure wins, and the timeout fires only when neither
 * has happened. Pure Kotlin, so the decision is unit-tested without an emulator.
 */
internal class CameraReadinessPolicy(private val unavailableKey: String = CAMERA_UNAVAILABLE_KEY) {
    var ready: Boolean = false
        private set
    var errorKey: String? = null
        private set
    val settled: Boolean get() = ready || errorKey != null

    /** The camera bound successfully; this overrides an earlier timeout. */
    fun bound() {
        ready = true
        errorKey = null
    }

    /** The bind threw; keep the first error rather than overwrite it. */
    fun bindFailed(key: String = unavailableKey) {
        if (!ready) errorKey = key
    }

    /** The wait expired with neither a bind nor a failure: the camera is unusable here. */
    fun timedOut() {
        if (!ready && errorKey == null) errorKey = unavailableKey
    }
}

/**
 * Hand the settled values to the screen's Compose state.
 *
 * The screen does not read this object during composition - a plain object would not trigger
 * recomposition. Every mutation is followed by this call, which writes the Compose state on the
 * same main-thread callback, so the redraw follows from the Compose state itself.
 */
internal inline fun CameraReadinessPolicy.publish(onReady: (Boolean) -> Unit, onError: (String?) -> Unit) {
    onReady(ready)
    onError(errorKey)
}

/**
 * Whether the readiness timeout may still publish: only while nothing has settled the screen.
 * The guard asks this before arming and again before publishing, so a guard that was queued and
 * then overtaken by a bind, a bind failure or an earlier timeout writes nothing.
 */
internal fun CameraReadinessPolicy.shouldPublishTimeout(): Boolean = !settled
