package io.github.reihlinstinct.reporter.ledger

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.runBlocking

/** #1119: the admission/drain accounting that keeps a close from landing on a running statement. */
class LedgerGateTest {

    @Test fun admissionIsRefusedOnceClosing() {
        val gate = LedgerGate()
        assertTrue(gate.admit())
        gate.release()
        assertNull(gate.close())
        assertFalse("a closed gate must not admit new work", gate.admit())
        assertEquals(0, gate.activeCount)
    }

    @Test fun drainCompletesOnlyWhenTheLastAdmittedOperationReleases() = runBlocking {
        val gate = LedgerGate()
        assertTrue(gate.admit())
        assertTrue(gate.admit())
        val drained = gate.close()
        assertTrue("close must hand back a signal while work is in flight", drained != null)
        assertFalse(drained!!.isCompleted)
        gate.release()
        assertFalse("two operations were admitted", drained.isCompleted)
        gate.release()
        assertTrue("the last release must complete the drain", drained.isCompleted)
    }

    @Test fun closeIsIdempotentAndKeepsOneSignal() {
        val gate = LedgerGate()
        assertTrue(gate.admit())
        val first = gate.close()
        val second = gate.close()
        assertSame(first, second)
        gate.release()
        assertTrue(first!!.isCompleted)
    }

    @Test fun releasingWithoutAdmittingFails() {
        val gate = LedgerGate()
        val failure = runCatching { gate.release() }.exceptionOrNull()
        assertTrue("release without admit must fail loudly: $failure", failure is IllegalStateException)
    }

    @Test fun concurrentAdmissionAndCloseNeverAdmitsAfterCloseReturns() {
        val gate = LedgerGate()
        val pool = Executors.newFixedThreadPool(8)
        val start = CountDownLatch(1)
        val admitted = AtomicInteger()
        val released = AtomicInteger()
        try {
            repeat(8) {
                pool.submit {
                    start.await()
                    repeat(2000) {
                        if (gate.admit()) {
                            admitted.incrementAndGet()
                            released.incrementAndGet()
                            gate.release()
                        }
                    }
                }
            }
            start.countDown()
            Thread.sleep(2)
            val drained = gate.close()
            repeat(100) { assertFalse("admission survived the close", gate.admit()) }
            drained?.let {
                val deadline = System.currentTimeMillis() + 30_000
                while (!it.isCompleted && System.currentTimeMillis() < deadline) Thread.sleep(10)
                assertTrue("the drain must finish once workers stop", it.isCompleted)
            }
            assertEquals("every admitted operation was released", admitted.get(), released.get())
            assertEquals(0, gate.activeCount)
        } finally {
            pool.shutdown()
            pool.awaitTermination(30, TimeUnit.SECONDS)
        }
    }
}
