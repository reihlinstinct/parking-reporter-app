package io.github.reihlinstinct.reporter.municipal

import org.junit.Assert.*
import org.junit.Test

class NativeBatchIntentSessionTest {
    private val h = "a".repeat(64)
    private val other = "b".repeat(64)
    private val ids = NativeBatchIntentSession.CaseIds("00000000-0000-0000-0000-000000000000", "11111111-1111-4111-8111-111111111111")
    private val secondIds = ids.copy(web = "33333333-3333-4333-8333-333333333333")
    private fun registration(name: String = "r1", issue: String = h, photos: List<String> = listOf(h)) =
        NativeBatchIntentSession.Registration("batch1", name, h, issue, h, photos)
    private class Port {
        val requests = mutableListOf<NativeBatchIntentSession.Request>()
        var fail: String? = null
        var alter: ((NativeBatchIntentSession.Ack) -> NativeBatchIntentSession.Ack)? = null
        fun save(r: NativeBatchIntentSession.Request): NativeBatchIntentSession.Ack {
            requests.add(r)
            if (r.operation == fail) throw IllegalStateException("synthetic acknowledgment lost")
            val ack = NativeBatchIntentSession.Ack(r, requests.size.toString(16).padStart(40, '0'))
            return alter?.invoke(ack) ?: ack
        }
    }
    private fun create(s: NativeBatchIntentSession, name: String = "r1") {
        s.beginCreate(name, h, h, listOf(h)); s.created(name, if (name == "r1") ids else secondIds)
    }
    @Test fun allReservationsPrecedeAnyIntentAndReceiptsBindAttachment() {
        val p = Port(); val s = NativeBatchIntentSession(listOf(registration(), registration("r2", other)), p::save)
        s.reserveAll(); create(s)
        s.beginAttach("r1", ids, 0, h); s.attached("r1", 0)
        create(s, "r2"); s.beginAttach("r2", secondIds, 0, h); s.attached("r2", 0)
        assertEquals(listOf("reserve", "reserve", "create-intent", "create-result", "attach-intent", "attach-result",
            "create-intent", "create-result", "attach-intent", "attach-result"), p.requests.map { it.operation })
        assertEquals(mapOf("r1" to ids, "r2" to secondIds), s.acceptedReceipts())
        assertEquals(ids, p.requests[4].caseIds)
        assertEquals(p.requests[0].digest, p.requests[4].digest)
        assertEquals("0000000000000000000000000000000000000003", p.requests[3].previousRevision)
    }
    @Test fun laterReservationConflictPermitsNoCreate() {
        val p = Port(); p.alter = { ack -> if (ack.request.registration.reportId == "r2") throw IllegalStateException() else ack }
        val s = NativeBatchIntentSession(listOf(registration(), registration("r2", other)), p::save)
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.reserveAll() }
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginCreate("r1", h, h, listOf(h)) }
        assertTrue(p.requests.all { it.operation == "reserve" })
    }
    @Test fun changedReviewedOriginalOrOutgoingBytesHoldBeforeCreateIntent() {
        for (field in 0..2) {
            val p = Port(); val s = NativeBatchIntentSession(listOf(registration()), p::save); s.reserveAll()
            assertThrows(NativeBatchIntentSession.Held::class.java) {
                s.beginCreate("r1", if (field == 0) other else h, if (field == 1) other else h, listOf(if (field == 2) other else h))
            }
            assertEquals(1, p.requests.size)
        }
    }
    @Test fun mismatchedOrStaleAcknowledgmentsPoisonSession() {
        for (mode in 0..4) {
            val p = Port(); p.alter = { ack -> when (mode) {
                0 -> ack.copy(request = ack.request.copy(registration = registration("wrong")))
                1 -> ack.copy(request = ack.request.copy(digest = other))
                2 -> ack.copy(request = ack.request.copy(previousRevision = "1".repeat(40)))
                3 -> ack.copy(revision = "bad")
                else -> ack.copy(request = ack.request.copy(operation = "create-intent"))
            } }
            val s = NativeBatchIntentSession(listOf(registration()), p::save)
            assertThrows(NativeBatchIntentSession.Held::class.java) { s.reserveAll() }
            assertThrows(NativeBatchIntentSession.Held::class.java) { s.reserveAll() }
            assertEquals(1, p.requests.size)
        }
    }
    @Test fun lostCreateIntentAckCannotBeRetried() {
        val p = Port(); val s = NativeBatchIntentSession(listOf(registration()), p::save); s.reserveAll(); p.fail = "create-intent"
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginCreate("r1", h, h, listOf(h)) }
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginCreate("r1", h, h, listOf(h)) }
        assertEquals(2, p.requests.size)
    }
    @Test fun lostCreateResultAckRetainsReceiptAndBlocksAttachmentAndLaterReport() {
        val p = Port(); val s = NativeBatchIntentSession(listOf(registration(), registration("r2", other)), p::save)
        s.reserveAll(); s.beginCreate("r1", h, h, listOf(h)); p.fail = "create-result"
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.created("r1", ids) }
        assertEquals(mapOf("r1" to ids), s.acceptedReceipts())
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginAttach("r1", ids, 0, h) }
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginCreate("r2", h, h, listOf(h)) }
    }
    @Test fun attachmentRejectsWrongCaseHashOrSequence() {
        for (mode in 0..2) {
            val p = Port(); val s = NativeBatchIntentSession(listOf(registration()), p::save); s.reserveAll(); create(s)
            assertThrows(NativeBatchIntentSession.Held::class.java) {
                s.beginAttach("r1", if (mode == 0) ids.copy(web = "wrong") else ids, if (mode == 1) 1 else 0, if (mode == 2) other else h)
            }
            assertEquals(3, p.requests.size)
        }
    }
    @Test fun inputAndPortMutationCannotChangeFrozenBinding() {
        val photos = mutableListOf(h); val p = Port(); val s = NativeBatchIntentSession(listOf(registration(photos = photos)), p::save)
        photos[0] = other
        p.alter = { ack ->
            (ack.request.registration.outgoingSha256 as MutableList<String>)[0] = other
            ack
        }
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.reserveAll() }
    }
    @Test fun reusedRevisionAndUncertaintyHoldWithoutFurtherRequests() {
        val p = Port(); val s = NativeBatchIntentSession(listOf(registration()), p::save); s.reserveAll()
        p.alter = { it.copy(revision = "0".repeat(39) + "1") }
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginCreate("r1", h, h, listOf(h)) }
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.uncertain() }
        assertEquals(2, p.requests.size)
    }
    @Test fun reentrantPortCannotAdvanceOrHidePoisoning() {
        val p = Port(); lateinit var session: NativeBatchIntentSession
        p.alter = { ack ->
            try { session.reserveAll() } catch (_: NativeBatchIntentSession.Held) { }
            ack
        }
        session = NativeBatchIntentSession(listOf(registration()), p::save)
        assertThrows(NativeBatchIntentSession.Held::class.java) { session.reserveAll() }
        assertEquals(1, p.requests.size)
    }
    @Test fun orderedMultiplePhotosRequireResultAckBeforeNextIntent() {
        val p = Port(); val s = NativeBatchIntentSession(listOf(registration(photos = listOf(h, other))), p::save)
        s.reserveAll(); s.beginCreate("r1", h, h, listOf(h, other)); s.created("r1", ids)
        s.beginAttach("r1", ids, 0, h); s.attached("r1", 0)
        s.beginAttach("r1", ids, 1, other); p.fail = "attach-result"
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.attached("r1", 1) }
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginAttach("r1", ids, 1, other) }
        assertEquals(mapOf("r1" to ids), s.acceptedReceipts())
        assertEquals(listOf(h, other), p.requests.filter { it.operation == "attach-intent" }.map { it.outgoingSha256 })
    }
    @Test fun missingReceiptAndPrematureAttachmentNeverPersistAnIntent() {
        val p = Port(); val s = NativeBatchIntentSession(listOf(registration()), p::save); s.reserveAll()
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginAttach("r1", ids, 0, h) }
        assertEquals(1, p.requests.size)
        val q = Port(); val t = NativeBatchIntentSession(listOf(registration()), q::save); t.reserveAll()
        t.beginCreate("r1", h, h, listOf(h))
        assertThrows(NativeBatchIntentSession.Held::class.java) { t.created("r1", NativeBatchIntentSession.CaseIds("000", "000")) }
        assertTrue(t.acceptedReceipts().isEmpty())
    }

    @Test fun crossReportReceiptReuseHoldsBeforeSecondResultAcknowledgment() {
        for (reuse in 0..4) {
            val p = Port(); val s = NativeBatchIntentSession(listOf(registration(), registration("r2", other)), p::save)
            s.reserveAll(); s.beginCreate("r1", h, h, listOf(h))
            val first = NativeBatchIntentSession.CaseIds("22222222-2222-4222-8222-222222222222", ids.web)
            s.created("r1", first); s.beginAttach("r1", first, 0, h); s.attached("r1", 0)
            s.beginCreate("r2", h, h, listOf(h))
            val second = when (reuse) {
                0 -> first
                1 -> first.copy(web = "33333333-3333-4333-8333-333333333333")
                2 -> first.copy(crm = "33333333-3333-4333-8333-333333333333")
                3 -> NativeBatchIntentSession.CaseIds("33333333-3333-4333-8333-333333333333", first.crm)
                else -> NativeBatchIntentSession.CaseIds(first.web, "33333333-3333-4333-8333-333333333333")
            }
            val count = p.requests.size
            assertThrows(NativeBatchIntentSession.Held::class.java) { s.created("r2", second) }
            assertEquals(count, p.requests.size)
            assertEquals(mapOf("r1" to first), s.acceptedReceipts())
        }
    }
    @Test fun eachReceiptIdentifierMustBeCanonicalUuidAndAtLeastOneMustBeUsable() {
        val zero = "00000000-0000-0000-0000-000000000000"
        for (bad in listOf(ids.copy(crm = "bad"), ids.copy(web = "bad"), ids.copy(web = zero),
            ids.copy(crm = " " + zero), ids.copy(web = "ABCDEFAB-1111-4111-8111-111111111111"), ids.copy(crm = "000"))) {
            val p = Port(); val s = NativeBatchIntentSession(listOf(registration()), p::save)
            s.reserveAll(); s.beginCreate("r1", h, h, listOf(h))
            assertThrows(NativeBatchIntentSession.Held::class.java) { s.created("r1", bad) }
            assertEquals(2, p.requests.size)
            assertTrue(s.acceptedReceipts().isEmpty())
        }
    }

    @Test fun eitherUsableIdentifierIsDurablyRetainedBeforeAttachment() {
        val zero = "00000000-0000-0000-0000-000000000000"
        for (receipt in listOf(ids, NativeBatchIntentSession.CaseIds(ids.web, zero),
            NativeBatchIntentSession.CaseIds(ids.web, secondIds.web))) {
            val p = Port(); val s = NativeBatchIntentSession(listOf(registration()), p::save)
            s.reserveAll(); s.beginCreate("r1", h, h, listOf(h)); s.created("r1", receipt)
            assertEquals(mapOf("r1" to receipt), s.acceptedReceipts())
            assertEquals("create-result", p.requests.last().operation)
            assertEquals(receipt, p.requests.last().caseIds)
            s.beginAttach("r1", receipt, 0, h); s.attached("r1", 0)
            assertEquals(listOf("reserve", "create-intent", "create-result", "attach-intent", "attach-result"),
                p.requests.map { it.operation })
        }
    }
    @Test fun crmOnlyReceiptReuseInEitherSlotHoldsAcrossReports() {
        val zero = "00000000-0000-0000-0000-000000000000"
        val first = NativeBatchIntentSession.CaseIds(ids.web, zero)
        for (second in listOf(first, NativeBatchIntentSession.CaseIds(zero, first.crm),
            NativeBatchIntentSession.CaseIds(first.crm, secondIds.web),
            NativeBatchIntentSession.CaseIds(secondIds.web, first.crm))) {
            val p = Port(); val s = NativeBatchIntentSession(listOf(registration(), registration("r2", other)), p::save)
            s.reserveAll(); s.beginCreate("r1", h, h, listOf(h)); s.created("r1", first)
            s.beginAttach("r1", first, 0, h); s.attached("r1", 0); s.beginCreate("r2", h, h, listOf(h))
            val count = p.requests.size
            assertThrows(NativeBatchIntentSession.Held::class.java) { s.created("r2", second) }
            assertEquals(count, p.requests.size)
            assertEquals(mapOf("r1" to first), s.acceptedReceipts())
        }
    }

    @Test fun lostCrmOnlyReceiptAckRetainsReceiptAndForbidsAttachments() {
        val receipt = NativeBatchIntentSession.CaseIds(ids.web, "00000000-0000-0000-0000-000000000000")
        val p = Port(); val s = NativeBatchIntentSession(listOf(registration(), registration("r2", other)), p::save)
        s.reserveAll(); s.beginCreate("r1", h, h, listOf(h)); p.fail = "create-result"
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.created("r1", receipt) }
        assertEquals(mapOf("r1" to receipt), s.acceptedReceipts())
        val count = p.requests.size
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginAttach("r1", receipt, 0, h) }
        assertThrows(NativeBatchIntentSession.Held::class.java) { s.beginCreate("r2", h, h, listOf(h)) }
        assertEquals(count, p.requests.size)
    }

}
