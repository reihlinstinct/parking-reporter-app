package io.github.reihlinstinct.reporter.ledger

import kotlinx.coroutines.CompletableDeferred

/**
 * #1119: admission and drain accounting for one database lifetime.
 *
 * Admitting an operation and counting it are the same atomic step, so nothing can start after
 * [close] has been requested. [release] is the only place the count falls, and the session calls
 * it once the database work itself has finished - never on cancellation alone, which would let a
 * close land on a statement that is still running.
 */
class LedgerGate {
    private val lock = Any()
    private var open = true
    private var active = 0
    private var drain: CompletableDeferred<Unit>? = null

    /** True when the operation was admitted and counted; false once the gate is closing. */
    fun admit(): Boolean = synchronized(lock) {
        if (!open) return false
        active += 1
        true
    }

    /** Drops one admitted operation. Called after the database work returned, or threw. */
    fun release() {
        val signal = synchronized(lock) {
            check(active > 0) { "release() without a matching admit()" }
            active -= 1
            if (!open && active == 0) drain else null
        }
        signal?.complete(Unit)
    }

    /**
     * Stops admission. Returns the signal to await when work was still in flight, or null when
     * nothing was, in which case the caller may close immediately. Idempotent.
     */
    fun close(): CompletableDeferred<Unit>? = synchronized(lock) {
        open = false
        if (active == 0) {
            drain = null
            null
        } else {
            drain ?: CompletableDeferred<Unit>().also { drain = it }
        }
    }

    val activeCount: Int get() = synchronized(lock) { active }
}
