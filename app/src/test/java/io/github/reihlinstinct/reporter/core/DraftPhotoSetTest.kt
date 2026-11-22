package io.github.reihlinstinct.reporter.core

import org.junit.Assert.*
import org.junit.Test

/** Synthetic metadata only. No private photos, user locations, or municipal traffic. */
class DraftPhotoSetTest {
    private fun photo(id: String, hash: Char) = Evidence(id, hash.toString().repeat(64),
        "2026-01-01T12:00:00Z", 31.0, 35.0)
    private val first = photo("synthetic-first", 'a')
    private val second = photo("synthetic-second", 'b')
    private val third = photo("synthetic-third", 'c')
    private val draft = "d".repeat(64)
    private fun outgoing() = linkedMapOf(first.originalSha256 to "e".repeat(64),
        second.originalSha256 to "f".repeat(64))
    private fun pair() = DraftPhotoSet.start(first).append(second)
    private fun refused(action: () -> Unit) { assertThrows(IllegalArgumentException::class.java, action) }

    @Test fun threePhotosKeepOneExplicitReportIdentity() {
        val original = DraftPhotoSet.start(first)
        val group = original.append(second).append(third)
        assertEquals(first.stableId, group.reportId)
        assertEquals(listOf(first, second, third), group.photos)
        assertEquals(1, original.size)
        assertEquals(3, group.size)
    }

    @Test fun galleryBatchAddsSeveralPhotosTogetherWithoutRenamingTheReport() {
        val original = DraftPhotoSet.start(first)
        val group = original.appendAll(listOf(second, third))
        assertEquals(original.reportId, group.reportId)
        assertEquals(listOf(first, second, third), group.photos)
        assertEquals(listOf(first), original.photos)
    }

    @Test fun invalidBatchDoesNotLeaveItsEarlierValidPhotoAppended() {
        val original = DraftPhotoSet.start(first)
        refused { original.appendAll(listOf(second, first.copy(stableId = "duplicate-original"))) }
        assertEquals(listOf(first), original.photos)
        refused { original.appendAll(listOf(second, second)) }
        assertEquals(listOf(first), original.photos)
    }

    @Test fun cancelledGallerySelectionKeepsTheSameSnapshot() {
        val original = pair()
        assertSame(original, original.appendAll(emptyList()))
    }

    @Test fun removalOfFirstPhotoDoesNotRenameTheReport() {
        val before = pair()
        val after = before.remove(first.stableId)
        assertEquals(before.reportId, after.reportId)
        assertEquals(listOf(second), after.photos)
        assertEquals(2, before.size)
    }

    @Test fun duplicateOriginalIsRejectedEvenWithAnotherPhotoId() {
        refused { DraftPhotoSet.start(first).append(first.copy(stableId = "another-synthetic-id")) }
    }

    @Test fun duplicatePhotoIdIsRejectedEvenWithDifferentBytes() {
        refused { DraftPhotoSet.start(first).append(second.copy(stableId = first.stableId)) }
    }

    @Test fun restorationRejectsEmptyIdentityAndEmptyPhotoSet() {
        refused { DraftPhotoSet.restore("", listOf(first)) }
        refused { DraftPhotoSet.restore("synthetic-report", emptyList()) }
        refused { DraftPhotoSet.restore("synthetic-report", listOf(first, first)) }
    }

    @Test fun removalMustNameAnExistingPhotoAndCannotEmptyTheSet() {
        val group = DraftPhotoSet.start(first)
        refused { group.remove("missing-synthetic-photo") }
        refused { group.remove(first.stableId) }
        assertEquals(listOf(first), group.photos)
    }

    @Test fun neitherConstructorInputNorReturnedListCanMutateTheGroup() {
        val input = mutableListOf(first, second)
        val group = DraftPhotoSet.restore("synthetic-report", input)
        input.clear()
        val returned = group.photos as MutableList<Evidence>
        returned.clear()
        assertEquals(listOf(first, second), group.photos)
    }

    @Test fun outgoingMapOrderDoesNotChangeTheDisplayedSetBinding() {
        val group = pair()
        val forward = outgoing()
        val reversed = forward.entries.reversed().associate { it.toPair() }
        assertEquals(group.bindingDigest(draft, forward), group.bindingDigest(draft, reversed))
    }

    @Test fun displayedPhotoOrderIsBound() {
        val group = pair()
        val reverse = DraftPhotoSet.restore(group.reportId, listOf(second, first))
        assertNotEquals(group.bindingDigest(draft, outgoing()), reverse.bindingDigest(draft, outgoing()))
    }

    @Test fun reviewReportAndEveryOutgoingIdentityAreBound() {
        val group = pair()
        val expected = group.bindingDigest(draft, outgoing())
        assertNotEquals(expected, group.bindingDigest("1".repeat(64), outgoing()))
        assertNotEquals(expected, DraftPhotoSet.restore("different-synthetic-report", group.photos)
            .bindingDigest(draft, outgoing()))
        outgoing().keys.forEach { key ->
            val changed = outgoing().apply { put(key, "2".repeat(64)) }
            assertNotEquals(expected, group.bindingDigest(draft, changed))
        }
    }

    @Test fun originalMetadataAndEachPhotoIdAreBound() {
        val expected = pair().bindingDigest(draft, outgoing())
        val changes = listOf(first.copy(stableId = "different-synthetic-photo"),
            first.copy(capturedAtIso = null), first.copy(latitude = 32.0), first.copy(longitude = 36.0))
        changes.forEach { changed ->
            val group = DraftPhotoSet.restore(first.stableId, listOf(changed, second))
            assertNotEquals(expected, group.bindingDigest(draft, outgoing()))
        }
    }

    @Test fun nullTimeIsNotAnEmptyTimeString() {
        val absent = DraftPhotoSet.restore(first.stableId, listOf(first.copy(capturedAtIso = null), second))
        val empty = DraftPhotoSet.restore(first.stableId, listOf(first.copy(capturedAtIso = ""), second))
        assertNotEquals(absent.bindingDigest(draft, outgoing()), empty.bindingDigest(draft, outgoing()))
    }

    @Test fun bindingRequiresExactlyOneDistinctValidOutgoingForEachOriginal() {
        val group = pair()
        refused { group.bindingDigest("not-a-digest", outgoing()) }
        refused { group.bindingDigest(draft, outgoing().apply { remove(first.originalSha256) }) }
        refused { group.bindingDigest(draft, outgoing().apply { put(third.originalSha256, "3".repeat(64)) }) }
        refused { group.bindingDigest(draft, outgoing().apply { put(first.originalSha256, "NOT-A-DIGEST") }) }
        refused { group.bindingDigest(draft, outgoing().apply { put(first.originalSha256, getValue(second.originalSha256)) }) }
    }

    @Test fun diagnosticsDoNotPrintPhotoOrReportIdentity() {
        val text = pair().toString()
        assertTrue(text.contains("count=2"))
        assertFalse(text.contains(first.stableId))
        assertFalse(text.contains(first.originalSha256))
        assertFalse(text.contains(first.capturedAtIso!!))
    }
}
