package io.github.reihlinstinct.reporter.municipal

import java.nio.file.Files
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import org.junit.Assert.*
import org.junit.Test

class IssueReservationStoreTest {
    @Test fun durableHoldSurvivesReopenAndChangedReportCannotReplaceIt() {
        val dir = Files.createTempDirectory("synthetic-issue-").toFile()
        try {
            assertTrue(IssueReservationStore(dir).reserve("a".repeat(64), "synthetic-one", "b".repeat(64)) is IssueReservationStore.Result.Reserved)
            val bytes = File(dir, "a".repeat(64)+".hold").readBytes()
            val held = IssueReservationStore(dir).reserve("a".repeat(64), "synthetic-other", "c".repeat(64)) as IssueReservationStore.Result.Held
            assertEquals("synthetic-one", held.hold.reportId)
            assertArrayEquals(bytes, File(dir, "a".repeat(64)+".hold").readBytes())
        } finally { dir.deleteRecursively() }
    }
    @Test fun concurrentSameIdentityHasOneReservation() {
        val dir = Files.createTempDirectory("synthetic-issue-race-").toFile()
        val pool = Executors.newFixedThreadPool(2); val start = CountDownLatch(1)
        try {
            val jobs = (0..1).map { index -> pool.submit<IssueReservationStore.Result> {
                start.await(); IssueReservationStore(dir).reserve("a".repeat(64), "synthetic-$index", "b".repeat(64))
            } }
            start.countDown(); val outcomes = jobs.map { it.get() }
            assertEquals(1, outcomes.count { it is IssueReservationStore.Result.Reserved })
            assertEquals(1, outcomes.count { it is IssueReservationStore.Result.Held })
        } finally { pool.shutdownNow(); dir.deleteRecursively() }
    }
    @Test fun corruptedOrPartialHoldNeverTurnsIntoFreshReservation() {
        val dir = Files.createTempDirectory("synthetic-issue-corrupt-").toFile()
        try {
            val path = File(dir,"a".repeat(64)+".hold"); path.writeText("partial")
            assertThrows(IllegalStateException::class.java) { IssueReservationStore(dir).reserve("a".repeat(64),"synthetic","b".repeat(64)) }
            assertEquals("partial",path.readText())
        } finally { dir.deleteRecursively() }
    }
    @Test fun distinctIssuesCanShareEvidenceWithoutSharingHold() {
        val dir = Files.createTempDirectory("synthetic-issue-distinct-").toFile()
        try {
            val store = IssueReservationStore(dir)
            assertTrue(store.reserve("a".repeat(64),"synthetic-one","b".repeat(64)) is IssueReservationStore.Result.Reserved)
            assertTrue(store.reserve("c".repeat(64),"synthetic-two","b".repeat(64)) is IssueReservationStore.Result.Reserved)
        } finally { dir.deleteRecursively() }
    }
    @Test fun firstRootCreationAndReopenRetainHold() {
        val parent = Files.createTempDirectory("synthetic-new-parent-").toFile()
        try {
            val root = File(parent, "new-issue-store")
            assertFalse(root.exists())
            assertTrue(IssueReservationStore(root).reserve("a".repeat(64), "synthetic", "b".repeat(64)) is IssueReservationStore.Result.Reserved)
            assertTrue(IssueReservationStore(root).reserve("a".repeat(64), "synthetic", "b".repeat(64)) is IssueReservationStore.Result.Held)
        } finally { parent.deleteRecursively() }
    }
    @Test fun missingParentNeverCreatesUnsyncedAncestorChain() {
        val parent = Files.createTempDirectory("synthetic-parent-missing-").toFile()
        try {
            val root = File(parent, "missing/new-issue-store")
            assertThrows(IllegalArgumentException::class.java) { IssueReservationStore(root).reserve("a".repeat(64), "synthetic", "b".repeat(64)) }
            assertFalse(root.exists())
        } finally { parent.deleteRecursively() }
    }
    @Test fun failedRootSyncMustBeRetriedBeforeHeldAcknowledgment() {
        val parent = Files.createTempDirectory("synthetic-sync-retry-").toFile()
        val root = File(parent, "holds")
        var failRoot = true
        val calls = mutableListOf<File>()
        val store = IssueReservationStore(root) { directory ->
            calls.add(directory)
            if (directory == root && failRoot) throw java.io.IOException("synthetic fsync failure")
        }
        try {
            assertThrows(java.io.IOException::class.java) { store.reserve("a".repeat(64), "synthetic", "b".repeat(64)) }
            val target = File(root, "a".repeat(64) + ".hold")
            val bytes = target.readBytes()
            calls.clear()
            assertThrows(java.io.IOException::class.java) { store.reserve("a".repeat(64), "other", "c".repeat(64)) }
            assertEquals(listOf(parent, root), calls)
            assertArrayEquals(bytes, target.readBytes())
            failRoot = false
            calls.clear()
            val result = store.reserve("a".repeat(64), "other", "c".repeat(64)) as IssueReservationStore.Result.Held
            assertEquals("synthetic", result.hold.reportId)
            assertEquals(listOf(parent, root), calls)
            assertArrayEquals(bytes, target.readBytes())
        } finally { parent.deleteRecursively() }
    }
    @Test fun firstRootCreationLostRaceAcceptsTheNowExistingDirectory() {
        val parent = Files.createTempDirectory("synthetic-root-race-").toFile()
        val root = object : File(parent, "holds") {
            override fun mkdir(): Boolean {
                assertTrue(super.mkdir()) // another process wins after the first isDirectory check
                return false
            }
        }
        try {
            assertTrue(IssueReservationStore(root).reserve("a".repeat(64), "synthetic", "b".repeat(64)) is IssueReservationStore.Result.Reserved)
        } finally { parent.deleteRecursively() }
    }
}
