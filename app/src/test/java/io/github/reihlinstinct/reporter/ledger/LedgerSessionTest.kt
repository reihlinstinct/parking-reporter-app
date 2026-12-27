package io.github.reihlinstinct.reporter.ledger

import java.util.Collections
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #1119: the session properties that matter to callers and to the database lifetime.
 *
 * These run on the JVM with a plain stand-in for the DAO. They prove the ordering the close depends
 * on; they do not prove anything about SQLite or Room, which still needs a device.
 */
class LedgerSessionTest {

    /** The close lands on the session's own scope, so a test has to wait for it, not assume it. */
    private fun awaitEvent(events: MutableList<String>, name: String, millis: Long = 5_000) {
        val deadline = System.currentTimeMillis() + millis
        while (!events.contains(name) && System.currentTimeMillis() < deadline) Thread.sleep(10)
        assertTrue("expected a '$name' event, saw $events", events.contains(name))
    }

    @Test fun refusedWorkReturnsNullAndNeverRunsTheBlock() = runBlocking {
        var touched = false
        val session = LedgerSession("dao", Dispatchers.IO) {}
        session.requestClose()
        val saved = session.withLedger { touched = true; "saved" }
        assertNull("a refused write must not look like a saved one", saved)
        assertFalse("refused work must not reach the database", touched)
    }

    @Test fun closeWaitsForAnAcceptedOperation() = runBlocking {
        val events = Collections.synchronizedList(mutableListOf<String>())
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        val session = LedgerSession("dao", Dispatchers.IO) { events += "close" }
        val job = launch(Dispatchers.Default) {
            session.withLedger<String> {
                started.countDown()
                release.await()
                events += "body"
                "value"
            }
        }
        assertTrue(started.await(5, TimeUnit.SECONDS))
        session.requestClose()
        Thread.sleep(150)
        assertFalse("the pool closed under an in-flight operation", events.contains("close"))
        release.countDown()
        job.join()
        awaitEvent(events, "close")
        assertTrue("the body must finish before the close", events.indexOf("body") < events.indexOf("close"))
        assertEquals(1, events.count { it == "close" })
    }

    @Test fun cancellingTheCallerDoesNotReleaseTheSlotBeforeTheOperationFinishes() = runBlocking {
        val events = Collections.synchronizedList(mutableListOf<String>())
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        val session = LedgerSession("dao", Dispatchers.IO) { events += "close" }
        val job = launch(Dispatchers.Default) {
            session.withLedger<String> {
                started.countDown()
                release.await()
                events += "body"
                "value"
            }
        }
        assertTrue(started.await(5, TimeUnit.SECONDS))
        session.requestClose()
        Thread.sleep(100)
        job.cancel()
        Thread.sleep(150)
        assertFalse("cancellation released the slot while the body was still running", events.contains("close"))
        release.countDown()
        job.join()
        awaitEvent(events, "close")
        assertTrue("the body must finish before the close", events.indexOf("body") < events.indexOf("close"))
        assertEquals(1, events.count { it == "close" })
    }

    @Test fun drainWaitsForEveryAcceptedOperationAndClosesLast() = runBlocking {
        val events = Collections.synchronizedList(mutableListOf<String>())
        val started = CountDownLatch(3)
        val release = CountDownLatch(1)
        val session = LedgerSession("dao", Dispatchers.IO) { events += "close" }
        val jobs = (1..3).map { i ->
            launch(Dispatchers.Default) {
                session.withLedger<String> {
                    started.countDown()
                    release.await()
                    events += "body$i"
                    "value$i"
                }
            }
        }
        assertTrue(started.await(5, TimeUnit.SECONDS))
        session.requestClose()
        Thread.sleep(150)
        assertFalse(events.contains("close"))
        release.countDown()
        jobs.forEach { it.join() }
        awaitEvent(events, "close")
        assertEquals("the close must be the last thing that happens", "close", events.last())
        assertEquals(1, events.count { it == "close" })
    }

    @Test fun closeRunsExactlyOnce() {
        val closes = AtomicInteger()
        val session = LedgerSession("dao", Dispatchers.IO) { closes.incrementAndGet() }
        session.requestClose()
        session.requestClose()
        session.requestClose()
        val deadline = System.currentTimeMillis() + 5_000
        while (closes.get() == 0 && System.currentTimeMillis() < deadline) Thread.sleep(10)
        Thread.sleep(100)
        assertEquals("the database must be closed once", 1, closes.get())
    }
}
