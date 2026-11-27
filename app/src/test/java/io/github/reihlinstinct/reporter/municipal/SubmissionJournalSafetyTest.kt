package io.github.reihlinstinct.reporter.municipal

import org.junit.Assert.*
import org.junit.Test

/** Synthetic, offline crash/restart tests. No municipal traffic. */
class SubmissionJournalSafetyTest {
    private val bytes = byteArrayOf(-1, -40, -1, 1)
    private val digest = io.github.reihlinstinct.reporter.intake.EncryptedPackage.sha256(bytes)
    private val contact = linkedMapOf<String, Any?>("name" to "synthetic")
    private val report = linkedMapOf<String, Any?>("description" to "synthetic")
    private class Store : SubmissionStateStore {
        var snapshot: MutableMap<String, Any?>? = null
        var failAt: String? = null
        var failAfterAt: String? = null
        var writes = 0
        override fun read() = snapshot?.let { LinkedHashMap(it) }
        override fun write(state: Map<String, Any?>) {
            if (state["status"] == failAt) throw IllegalStateException("synthetic disk fault")
            snapshot = PythonJson.loads(PythonJson.dumps(state)) as MutableMap<String, Any?>
            writes++
            if (state["status"] == failAfterAt) throw IllegalStateException("synthetic failure after durable write")
        }
        override fun <T> withSubmissionLock(block: () -> T): T = block()
    }
    private class Client : MunicipalClient {
        val calls = mutableListOf<String>()
        var timeoutContact = false
        override fun login(): String { calls += "login"; return "synthetic-token" }
        override fun upsertContact(token: String, contact: LinkedHashMap<String, Any?>): Map<String, Any?> {
            calls += "contact"
            if (timeoutContact) throw MunicipalApiException("synthetic accepted then timeout")
            return mapOf("ContactIdInCRM" to "synthetic-contact")
        }
        override fun createCase(token: String, contact: LinkedHashMap<String, Any?>, report: LinkedHashMap<String, Any?>): Map<String, Any?> {
            calls += "create"
            assertEquals("synthetic-contact", contact["ContactIdInCRM"])
            return mapOf("CaseIdInCRM" to "synthetic-case", "WebCaseIdInCRM" to "synthetic-web")
        }
        override fun attachPhoto(token: String, caseIdInCRM: String, webCaseIdInCRM: String, fileName: String, jpeg: ByteArray) { calls += "attach" }
    }
    private fun send(multi: Boolean, store: Store, client: Client) =
        if (multi) SubmissionStateMachine(client).submitPhotos(store, contact, report, listOf(SubmissionPhoto(bytes, digest)))
        else SubmissionStateMachine(client).submit(store, contact, report, bytes)

    @Test fun missingFutureFractionalAndWrongTypedSchemasRefuseWithoutMutation() {
        for (multi in listOf(false, true)) for (version in listOf(null, 0, 3, 1.5, 2.5, "1", true, 1.0, 2.0)) {
            val store = Store(); store.snapshot = mutableMapOf("version" to version, "status" to "prepared")
            val client = Client()
            assertThrows(MunicipalReviewNeededException::class.java) { send(multi, store, client) }
            assertTrue(client.calls.isEmpty()); assertEquals(0, store.writes)
        }
    }
    @Test fun legacyPreparedAndDigestlessRecoveryNeverBootstrap() {
        for (multi in listOf(false, true)) for (status in listOf("prepared", "created", "attaching")) {
            val store = Store(); store.snapshot = mutableMapOf("version" to if (multi) 2 else 1, "status" to status)
            val client = Client()
            assertThrows(MunicipalReviewNeededException::class.java) { send(multi, store, client) }
            assertTrue(client.calls.isEmpty()); assertEquals(0, store.writes)
        }
    }
    @Test fun wrongSuppliedSingleDigestRefusesBeforeAnyWriteOrNetwork() {
        val store = Store(); val client = Client()
        assertThrows(MunicipalInputException::class.java) {
            SubmissionStateMachine(client).submit(store, contact, report, bytes, photoSha256 = "0".repeat(64))
        }
        assertTrue(client.calls.isEmpty()); assertEquals(0, store.writes)
    }
    @Test fun acceptedContactTimeoutStaysUncertainAcrossRestart() {
        for (multi in listOf(false, true)) {
            val store = Store(); val client = Client(); client.timeoutContact = true
            assertThrows(MunicipalReviewNeededException::class.java) { send(multi, store, client) }
            assertEquals("contact_writing", store.snapshot!!["status"])
            client.calls.clear(); client.timeoutContact = false
            assertThrows(MunicipalReviewNeededException::class.java) { send(multi, store, client) }
            assertTrue(client.calls.isEmpty())
        }
    }
    @Test fun everyContactPersistenceBoundaryIsFailClosed() {
        for (multi in listOf(false, true)) for (fault in listOf("prepared", "contact_writing", "contact_ready", "creating")) {
            val store = Store(); store.failAt = fault; val client = Client()
            assertThrows(Exception::class.java) { send(multi, store, client) }
            assertEquals(0, client.calls.count { it == "create" || it == "attach" })
            val firstContacts = client.calls.count { it == "contact" }
            assertEquals(if (fault in listOf("contact_ready", "creating")) 1 else 0, firstContacts)
            store.failAt = null; client.calls.clear()
            if (fault == "contact_ready") {
                assertThrows(MunicipalReviewNeededException::class.java) { send(multi, store, client) }
                assertTrue(client.calls.isEmpty())
            } else {
                assertTrue(send(multi, store, client) is SubmissionResult.Submitted)
                assertEquals(if (fault == "creating") 0 else 1, client.calls.count { it == "contact" })
                assertEquals(1, client.calls.count { it == "create" })
            }
        }
    }
    @Test fun caseAndAttachmentPersistenceFaultsNeverReplayCaseOrUncertainPhoto() {
        for (multi in listOf(false, true)) for (fault in listOf("created", "attaching", "complete")) {
            val store = Store(); store.failAt = fault; val client = Client()
            assertThrows(Exception::class.java) { send(multi, store, client) }
            assertEquals(1, client.calls.count { it == "create" })
            assertEquals(if (fault == "complete") 1 else 0, client.calls.count { it == "attach" })
            store.failAt = null; client.calls.clear()
            if (fault == "attaching" || (multi && fault == "complete")) {
                assertTrue(send(multi, store, client) is SubmissionResult.Submitted)
                assertEquals(if (fault == "attaching") listOf("login", "attach") else listOf("login"), client.calls)
            } else {
                assertThrows(MunicipalReviewNeededException::class.java) { send(multi, store, client) }
                assertTrue(client.calls.isEmpty())
            }
        }
    }
    @Test fun durablePreparedAfterLoginFailureCanRetryButContactReadyCannotBecomePhotoRetry() {
        for (multi in listOf(false, true)) {
            val store = Store(); store.failAt = "contact_writing"; val client = Client()
            assertThrows(Exception::class.java) { send(multi, store, client) }
            assertEquals("prepared", store.snapshot!!["status"])
            assertNotNull(store.snapshot!!["text_sha256"])
            store.failAt = "creating"
            assertThrows(Exception::class.java) { send(multi, store, client) }
            assertEquals("contact_ready", store.snapshot!!["status"])
            client.calls.clear()
            assertThrows(MunicipalInputException::class.java) {
                if (multi) SubmissionStateMachine(client).submitPhotos(store, contact, report,
                    listOf(SubmissionPhoto(bytes, digest)), retryPhotos = true)
                else SubmissionStateMachine(client).submit(store, contact, report, bytes, retryPhoto = true)
            }
            assertTrue(client.calls.isEmpty())
        }
    }
    @Test fun missingContactOrCaseReferencesRefuseBeforeNetworkAndWrites() {
        for (multi in listOf(false, true)) for (status in listOf("contact_ready", "created", "attaching")) {
            val store = Store(); val client = Client()
            store.snapshot = mutableMapOf("version" to if (multi) 2 else 1, "status" to status,
                "contact_intent_version" to 1, "text_sha256" to submissionTextIdentity(contact, report),
                "file_name" to "synthetic.jpg", "photo_sha256" to digest,
                "photos" to listOf(mapOf("file_name" to "synthetic.jpg", "sha256" to digest, "status" to "pending")))
            assertThrows(MunicipalReviewNeededException::class.java) { send(multi, store, client) }
            assertTrue(client.calls.isEmpty()); assertEquals(0, store.writes)
        }
    }

    @Test fun exceptionAfterDurableContactReadyResumesWithoutRepeatedContact() {
        for (multi in listOf(false, true)) {
            val store = Store(); store.failAfterAt = "contact_ready"; val client = Client()
            assertThrows(MunicipalReviewNeededException::class.java) { send(multi, store, client) }
            assertEquals("contact_ready", store.snapshot!!["status"])
            assertEquals(listOf("login", "contact"), client.calls)
            store.failAfterAt = null; client.calls.clear()
            assertTrue(send(multi, store, client) is SubmissionResult.Submitted)
            assertEquals(listOf("login", "create", "attach"), client.calls)
        }
    }

}
