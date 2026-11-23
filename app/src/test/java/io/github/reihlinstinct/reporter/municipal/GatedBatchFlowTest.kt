package io.github.reihlinstinct.reporter.municipal

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

/**
 * The native batch send path per report: the unchanged single-report state
 * machine behind the batch write gate (#548/#558), with an in-memory
 * shared-journal fake. Proves the per-report authorization order, that case
 * IDs the gate returned are the ones attached to, and that an ambiguous
 * failure poisons the gate instead of replaying. Synthetic values only.
 */
class GatedBatchFlowTest {
    private class InMemoryStore : SubmissionStateStore {
        var state: MutableMap<String, Any?>? = null
        var locked = false
        override fun read(): MutableMap<String, Any?>? = state
        override fun write(state: Map<String, Any?>) {
            @Suppress("UNCHECKED_CAST")
            this.state = PythonJson.loads(PythonJson.dumps(state)) as MutableMap<String, Any?>
        }
        override fun <T> withSubmissionLock(block: () -> T): T {
            check(!locked); locked = true
            try { return block() } finally { locked = false }
        }
    }

    private class FakeCity(val dropCreates: Set<Int> = emptySet()) : MunicipalClient {
        val writes = mutableListOf<String>()
        var createCount = 0
        override fun login(): String = "synthetic-token"
        override fun upsertContact(token: String, contact: LinkedHashMap<String, Any?>): Map<String, Any?> {
            writes += "contact"; return mapOf("ContactIdInCRM" to "contact-1")
        }
        override fun createCase(token: String, contact: LinkedHashMap<String, Any?>, report: LinkedHashMap<String, Any?>): Map<String, Any?> {
            createCount += 1
            if (createCount in dropCreates) throw java.io.IOException("synthetic drop")
            writes += "create:$createCount"
            return mapOf("CaseIdInCRM" to "case-$createCount",
                "WebCaseIdInCRM" to "web-$createCount", "CaseNumberInCRM" to "0000-$createCount")
        }
        override fun attachPhoto(token: String, caseIdInCRM: String, webCaseIdInCRM: String, fileName: String, jpeg: ByteArray) {
            writes += "attach:$caseIdInCRM"
        }
    }

    private val jpeg = byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 0xFF.toByte(), 1)
    private fun contact() = LinkedHashMap<String, Any?>(mapOf("FirstName" to "a"))
    private fun report() = LinkedHashMap<String, Any?>(mapOf("CaseDescription" to "b"))

    private class FakeJournal {
        val intents = mutableListOf<String>()
        fun authorizer(): BatchWriteAuthorizer = BatchWriteAuthorizer { op, reportId, sequence, sha ->
            intents += "$op:$reportId:$sequence:${sha != null}"
            true
        }
    }

    @Test fun twoReportsAuthorizeEachWriteInOrderAndKeepTheirOwnCases() {
        val city = FakeCity()
        val journal = FakeJournal()
        val stores = listOf(InMemoryStore(), InMemoryStore())
        stores.forEachIndexed { index, store ->
            val reportId = "r${index + 1}"
            val gated = GatedMunicipalClient(city, reportId, journal.authorizer())
            SubmissionStateMachine(gated).submit(store, contact(), report(), jpeg)
            assertEquals("complete", store.state!!["status"])
        }
        assertEquals(
            listOf("create:r1:0:false", "attach:r1:0:true", "create:r2:0:false", "attach:r2:0:true"),
            journal.intents)
        // Each report attached to the case its own gate created, in run order. The
        // coordinator resolves the contact per report by existing design; the gate
        // authorizes the create/attach writes only.
        assertEquals(listOf("contact", "create:1", "attach:case-1", "contact", "create:2", "attach:case-2"), city.writes)
        @Suppress("UNCHECKED_CAST")
        val case2 = stores[1].state!!["case"] as Map<String, Any?>
        assertEquals("case-2", case2["CaseIdInCRM"])
        assertEquals("0000-2", case2["CaseNumberInCRM"])
    }

    @Test fun ambiguousCreateFailurePoisonsTheGateAndNothingIsRetried() {
        val city = FakeCity(dropCreates = setOf(1))
        val journal = FakeJournal()
        val gated = GatedMunicipalClient(city, "r1", journal.authorizer())
        val store = InMemoryStore()
        assertThrows(MunicipalReviewNeededException::class.java) {
            SubmissionStateMachine(gated).submit(store, contact(), report(), jpeg)
        }
        assertEquals("creating", store.state!!["status"])
        // Any later write through the poisoned gate is refused before transport.
        assertThrows(MunicipalReviewNeededException::class.java) {
            SubmissionStateMachine(gated).submit(InMemoryStore(), contact(), report(), jpeg)
        }
        assertEquals(listOf("contact"), city.writes)
        assertEquals(listOf("create:r1:0:false"), journal.intents)
    }

    @Test fun completedReportShortCircuitsWithZeroWrites() {
        val city = FakeCity()
        val journal = FakeJournal()
        val gated = GatedMunicipalClient(city, "r1", journal.authorizer())
        val store = InMemoryStore()
        SubmissionStateMachine(gated).submit(store, contact(), report(), jpeg)
        val result = SubmissionStateMachine(gated).submit(store, contact(), report(), jpeg)
        assertEquals(2, journal.intents.size)
        assertEquals(listOf("contact", "create:1", "attach:case-1"), city.writes)
        assertEquals("0000-1", result.case["CaseNumberInCRM"])
    }
}
