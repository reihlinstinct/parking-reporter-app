package io.github.reihlinstinct.reporter.ledger

import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.concurrent.atomic.AtomicBoolean

/**
 * #1119: one database lifetime, owned explicitly instead of by a composition.
 *
 * Three properties, in the order they matter:
 *
 * 1. Refused work returns null. A caller can never mistake a refused write for a saved one; every
 *    call site maps null to the failure path it already has.
 * 2. Accepted work finishes. [withLedger] runs the block under [NonCancellable], so cancelling the
 *    caller - disposal, rotation, a closed screen - cannot abandon a statement halfway or release
 *    its slot while SQLite is still stepping a cursor.
 * 3. The close waits and never blocks the UI. [requestClose] only flips the gate and returns; the
 *    drain and the pool close run on this session's own scope, off the caller's thread, and the
 *    close happens exactly once.
 *
 * The session's scope is deliberately not a composition scope: the same disposal that requests the
 * close would cancel a composition-scoped drain, and the database would stay open.
 */
class LedgerSession<D>(
    private val dao: D,
    private val io: CoroutineDispatcher,
    private val closeDatabase: () -> Unit,
) {
    private val gate = LedgerGate()
    private val closing = AtomicBoolean(false)
    private val scope = CoroutineScope(SupervisorJob() + io)

    /** Runs [block] against the dao, or returns null when this session has stopped admitting. */
    suspend fun <T> withLedger(block: suspend (D) -> T): T? {
        if (!gate.admit()) return null
        try {
            return withContext(NonCancellable + io) { block(dao) }
        } finally {
            gate.release()
        }
    }

    /** Stops admitting and closes the database once the admitted work drains. Never blocks. */
    fun requestClose() {
        if (!closing.compareAndSet(false, true)) return
        val drained = gate.close()
        if (drained == null) scope.launch { closeNow() } else scope.launch { drained.await(); closeNow() }
    }

    private fun closeNow() {
        try {
            closeDatabase()
        } finally {
            scope.cancel()
        }
    }
}
