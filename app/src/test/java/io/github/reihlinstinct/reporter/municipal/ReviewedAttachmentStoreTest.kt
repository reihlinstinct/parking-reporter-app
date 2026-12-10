package io.github.reihlinstinct.reporter.municipal

import io.github.reihlinstinct.reporter.core.Evidence
import io.github.reihlinstinct.reporter.core.ExtraPhoto
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.core.ReviewedPhoto
import io.github.reihlinstinct.reporter.core.ReviewedPhotoSet
import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import javax.crypto.KeyGenerator
import javax.imageio.ImageIO
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class ReviewedAttachmentStoreTest {
    @get:Rule val tmp = TemporaryFolder()
    private val key = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
    private val images = listOf(0xc04010, 0x208040, 0x104080).map { rgb ->
        val image = BufferedImage(8, 8, BufferedImage.TYPE_INT_RGB)
        for (x in 0 until 8) for (y in 0 until 8) image.setRGB(x, y, rgb)
        ByteArrayOutputStream().also { assertTrue(ImageIO.write(image, "jpeg", it)) }.toByteArray()
    }
    private val draft = ReviewDraft(evidence('a'), "", "Synthetic location", "synthetic", "Synthetic report", emptySet(),
        extraPhotos = listOf('b', 'c').map { ExtraPhoto(evidence(it), "originals/synthetic-$it.jpg") })
    private val previews = draft.photoSet().photos.zip(images).map { (original, jpg) ->
        ReviewedPhoto(original.originalSha256, hash(jpg)) to jpg
    }
    private val binding = ReviewedPhotoSet.of(draft, previews.map { it.first })!!.bindingDigest(draft)!!

    @Test fun freshStoreRestoresExactOrderedBytesAndRejectsChangedReview() {
        ReviewedAttachmentStore(tmp.root, key).save(draft, binding, previews)
        val reopened = ReviewedAttachmentStore(tmp.root, key)
        val restored = reopened.restore(draft, binding)!!
        assertEquals(previews.map { it.first.outgoingSha256 }, restored.map { it.sha256 })
        images.zip(restored).forEach { (original, saved) -> assertArrayEquals(original, saved.bytes()) }
        assertNull(reopened.restore(draft.copy(exactHebrewText = "Changed synthetic wording"), binding))
        assertNull(reopened.restore(draft.copy(extraPhotos = draft.extraPhotos.reversed()), binding))
        assertNull(reopened.restore(draft, "0".repeat(64)))
        assertNull(ReviewedAttachmentStore(tmp.root, KeyGenerator.getInstance("AES").generateKey()).restore(draft, binding))
    }

    @Test fun missingOrTamperedFileRefusesAndInvalidSaveLeavesPreviousCommit() {
        val store = ReviewedAttachmentStore(tmp.root, key)
        assertNull(store.restore(draft, binding))
        assertThrows(IllegalArgumentException::class.java) { store.save(draft, binding, previews.dropLast(1)) }
        assertEquals(0, tmp.root.listFiles()!!.size)
        store.save(draft, binding, previews)
        val file = tmp.root.listFiles()!!.single()
        val committed = file.readBytes()
        assertThrows(IllegalArgumentException::class.java) { store.save(draft, binding, previews.reversed()) }
        assertThrows(IllegalArgumentException::class.java) {
            store.save(draft, binding, listOf(previews.first().first to images[1]) + previews.drop(1))
        }
        assertArrayEquals(committed, file.readBytes())
        file.writeBytes(committed.copyOf().apply { this[lastIndex] = (last().toInt() xor 1).toByte() })
        assertNull(store.restore(draft, binding))
        file.writeBytes(committed.copyOf(64))
        assertNull(store.restore(draft, binding))
    }

    @Test fun reopenedBytesMatchTheExistingJournalAndOnlyExplicitRetryUsesStoredCase() {
        val evidenceDir = tmp.newFolder("evidence")
        val journalDir = tmp.newFolder("journal")
        fun journal() = FileSubmissionStateStore.forReport(journalDir, "synthetic-a")
        val contact = linkedMapOf<String, Any?>("FirstName" to "Synthetic")
        val report = linkedMapOf<String, Any?>("Description" to "Synthetic category")
        val fake = SyntheticCity()
        var index = 0
        val first = SubmissionStateMachine(fake) { "image-${index++}.jpg" }
        ReviewedAttachmentStore(evidenceDir, key).save(draft, binding, previews)
        val restored = ReviewedAttachmentStore(evidenceDir, key).restore(draft, binding)!!
        assertThrows(MunicipalReviewNeededException::class.java) { first.submitPhotos(journal(), contact, report, restored) }
        assertEquals(listOf(hash(images[0]), hash(images[1])), fake.attempted)
        val restarted = SubmissionStateMachine(fake)
        val afterRestart = ReviewedAttachmentStore(evidenceDir, key).restore(draft, binding)!!
        val before = fake.calls
        assertThrows(MunicipalReviewNeededException::class.java) { restarted.submitPhotos(journal(), contact, report, afterRestart) }
        assertEquals(before, fake.calls)
        // The fake confirms the second attachment did not land. This test is not a city reconciliation method.
        fake.failSecond = false
        restarted.submitPhotos(journal(), contact, report, afterRestart, retryPhotos = true)
        assertEquals(1, fake.creates)
        assertEquals(listOf(hash(images[0]), hash(images[1]), hash(images[1]), hash(images[2])), fake.attempted)
    }

    private inner class SyntheticCity : MunicipalClient {
        var failSecond = true
        var calls = 0
        var creates = 0
        val attempted = mutableListOf<String>()
        override fun login(): String { calls++; return "mock-token" }
        override fun upsertContact(token: String, contact: LinkedHashMap<String, Any?>): Map<String, Any?> {
            calls++
            return mapOf("ContactIdInCRM" to "mock-contact")
        }
        override fun createCase(token: String, contact: LinkedHashMap<String, Any?>, report: LinkedHashMap<String, Any?>): Map<String, Any?> {
            calls++; creates++
            return mapOf("CaseIdInCRM" to "mock-case", "WebCaseIdInCRM" to "mock-web-case")
        }
        override fun attachPhoto(token: String, caseIdInCRM: String, webCaseIdInCRM: String, fileName: String, jpeg: ByteArray) {
            calls++
            assertEquals("mock-case", caseIdInCRM)
            assertEquals("mock-web-case", webCaseIdInCRM)
            attempted += hash(jpeg)
            if (failSecond && jpeg.contentEquals(images[1])) throw MunicipalApiException("Mock confirmation lost")
        }
    }

    private fun evidence(id: Char) = Evidence("synthetic-$id", id.toString().repeat(64), null, null, null)
    private fun hash(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
}
