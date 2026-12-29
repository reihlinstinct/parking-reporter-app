package io.github.reihlinstinct.reporter.municipal

import org.junit.Assert.assertEquals
import org.json.JSONObject
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/** State-machine integration using the real transport and shared Python server.
 * The state store alone is in-memory; no transport or response is intercepted.
 */
class SharedMunicipalSubmissionContractTest {
    private fun client(server: SharedPythonMunicipalServer) = OkHttpMunicipalClient.forTesting(
        server.baseUrl, "synthetic-key", "synthetic-user", "synthetic-password",
    )
    private val jpeg = byteArrayOf(0xff.toByte(), 0xd8.toByte(), 0xff.toByte(), 1)

    // /__mock/stats.requests is a flat object of integer endpoint counters.
    // Compare every key and value, independent of JSON object key order.
    private fun JSONObject.requestCounts(): Map<String, Int> =
        keys().asSequence().associateWith { get(it) as Int }

    @Test fun requestCounterComparisonRetainsEveryEndpointAndCount() {
        val original = JSONObject().put("Login", 1).put("CreateCase", 1)
        val reordered = JSONObject().put("CreateCase", 1).put("Login", 1)
        assertEquals(original.requestCounts(), reordered.requestCounts())
        assertNotEquals(original.requestCounts(), JSONObject().put("Login", 1).requestCounts())
        assertNotEquals(original.requestCounts(), JSONObject().put("Login", 1).put("CreateCase", 1)
            .put("AddFileToCase", 1).requestCounts())
        assertNotEquals(original.requestCounts(), JSONObject().put("Login", 2).put("CreateCase", 1).requestCounts())
    }

    @Test fun confirmedCompletionShortCircuitsWithoutAnyFurtherHttp() {
        SharedPythonMunicipalServer.start().use { server ->
            val store = InMemorySubmissionStateStore()
            val machine = SubmissionStateMachine(client(server))
            val result = machine.submit(store, linkedMapOf(), linkedMapOf(), jpeg)
            assertTrue(result is SubmissionResult.Submitted)
            assertEquals("0000-0000001", result.case["CaseNumberInCRM"])
            assertEquals(listOf("prepared", "contact_writing", "contact_ready", "creating", "created", "attaching", "complete"), store.writes)
            val before = server.counts()
            assertTrue(machine.submit(store, linkedMapOf(), linkedMapOf(), jpeg) is SubmissionResult.AlreadySubmitted)
            assertEquals(before.requestCounts(), server.counts().requestCounts())
            assertEquals(1, before.getInt("CreateCase"))
            assertEquals(1, before.getInt("AddFileToCase"))
        }
    }

    @Test fun queuedCaseCompletesWithTheExactReturnedPairAndHistoryUsesWebFallback() {
        SharedPythonMunicipalServer.start().use { server ->
            server.failNext("queued_case", "CreateCase")
            val store = InMemorySubmissionStateStore()
            val result = SubmissionStateMachine(client(server)).submit(store, linkedMapOf(), linkedMapOf(), jpeg)
            assertTrue(result is SubmissionResult.Submitted)
            assertEquals("00000000-0000-0000-0000-000000000000", result.case["CaseIdInCRM"])
            assertEquals("mock-web-1", result.case["WebCaseIdInCRM"])
            assertEquals(null, result.case["CaseNumberInCRM"])
            assertEquals("complete", store.stored!!["status"])
            assertEquals("mock-web-1", historyIdentifier(store.stored!!))
            assertEquals(1, server.counts().getInt("CreateCase"))
            assertEquals(1, server.counts().getInt("AddFileToCase"))
        }
    }

    @Test fun uncertainCreationStaysHeldAndCannotBeBlindlyRetried() {
        SharedPythonMunicipalServer.start().use { server ->
            for (mode in listOf("drop", "rate_limit", "server_error", "bad_success", "missing_success", "bad_json")) {
                server.reset()
                server.failNext(mode, "CreateCase")
                val store = InMemorySubmissionStateStore()
                val machine = SubmissionStateMachine(client(server))
                assertThrows(mode, MunicipalReviewNeededException::class.java) {
                    machine.submit(store, linkedMapOf(), linkedMapOf(), jpeg)
                }
                assertEquals(mode, "creating", store.stored!!["status"])
                val before = server.counts()
                assertEquals(mode, 1, before.getInt("CreateCase"))
                assertFalse(before.has("AddFileToCase"))
                assertThrows(mode, MunicipalReviewNeededException::class.java) {
                    machine.submit(store, linkedMapOf(), linkedMapOf(), jpeg)
                }
                assertEquals(mode, before.requestCounts(), server.counts().requestCounts())
            }
        }
    }

    @Test fun uncertainAttachmentKeepsTheCaseAndExplicitRetryNeverRecreatesIt() {
        SharedPythonMunicipalServer.start().use { server ->
            for (mode in listOf("drop", "rate_limit", "server_error", "bad_success", "missing_success", "bad_json")) {
                server.reset()
                server.failNext(mode, "AddFileToCase")
                val store = InMemorySubmissionStateStore()
                val machine = SubmissionStateMachine(client(server))
                assertThrows(mode, MunicipalReviewNeededException::class.java) {
                    machine.submit(store, linkedMapOf(), linkedMapOf(), jpeg)
                }
                assertEquals(mode, "attaching", store.stored!!["status"])
                val savedCase = store.stored!!["case"]
                val before = server.counts()
                assertEquals(mode, 1, before.getInt("CreateCase"))
                assertEquals(mode, 1, before.getInt("AddFileToCase"))
                assertThrows(mode, MunicipalReviewNeededException::class.java) {
                    machine.submit(store, linkedMapOf(), linkedMapOf(), jpeg)
                }
                assertEquals(mode, before.requestCounts(), server.counts().requestCounts())
                val result = machine.submit(store, linkedMapOf(), linkedMapOf(), jpeg, retryPhoto = true)
                assertTrue(mode, result is SubmissionResult.Submitted)
                assertEquals(mode, savedCase, result.case)
                assertEquals(mode, "complete", store.stored!!["status"])
                val resumed = server.counts()
                assertEquals(mode, 1, resumed.getInt("CreateCase"))
                assertEquals(mode, 1, resumed.getInt("createupdatecontact"))
                assertEquals(mode, 2, resumed.getInt("Login"))
                assertEquals(mode, 2, resumed.getInt("AddFileToCase"))
            }
        }
    }
}
