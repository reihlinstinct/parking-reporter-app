package io.github.reihlinstinct.reporter.municipal

import org.junit.Assert.*
import org.junit.Test

class NativeWireIntentSessionTest {
    private val h = "a".repeat(64)
    private val other = "b".repeat(64)
    private val ids = NativeWireIntentSession.CaseIds("00000000-0000-0000-0000-000000000000", "11111111-1111-4111-8111-111111111111")
    private val secondIds = ids.copy(web = "33333333-3333-4333-8333-333333333333")
    private fun registration(name: String = "r1", issue: String = h, photos: List<String> = listOf(h)) =
        NativeWireIntentSession.Registration("batch1", name, h, issue, h, photos,1,"c".repeat(64))
    private class Port {
        val requests = mutableListOf<NativeWireIntentSession.Request>()
        var fail: String? = null
        var alter: ((NativeWireIntentSession.Ack) -> NativeWireIntentSession.Ack)? = null
        fun save(r: NativeWireIntentSession.Request): NativeWireIntentSession.Ack {
            requests.add(r)
            if (r.operation == fail) throw IllegalStateException("synthetic acknowledgment lost")
            val ack = NativeWireIntentSession.Ack(r, requests.size.toString(16).padStart(40, '0'))
            return alter?.invoke(ack) ?: ack
        }
    }
    private fun create(s: NativeWireIntentSession, name: String = "r1") {
        s.beginCreate(name, h, h, listOf(h)); s.created(name, if (name == "r1") ids else secondIds)
    }
    @Test fun allReservationsPrecedeAnyIntentAndReceiptsBindAttachment() {
        val p = Port(); val s = NativeWireIntentSession(listOf(registration(), registration("r2", other)), p::save)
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
        val s = NativeWireIntentSession(listOf(registration(), registration("r2", other)), p::save)
        assertThrows(NativeWireIntentSession.Held::class.java) { s.reserveAll() }
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginCreate("r1", h, h, listOf(h)) }
        assertTrue(p.requests.all { it.operation == "reserve" })
    }
    @Test fun changedReviewedOriginalOrOutgoingBytesHoldBeforeCreateIntent() {
        for (field in 0..2) {
            val p = Port(); val s = NativeWireIntentSession(listOf(registration()), p::save); s.reserveAll()
            assertThrows(NativeWireIntentSession.Held::class.java) {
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
            val s = NativeWireIntentSession(listOf(registration()), p::save)
            assertThrows(NativeWireIntentSession.Held::class.java) { s.reserveAll() }
            assertThrows(NativeWireIntentSession.Held::class.java) { s.reserveAll() }
            assertEquals(1, p.requests.size)
        }
    }
    @Test fun lostCreateIntentAckCannotBeRetried() {
        val p = Port(); val s = NativeWireIntentSession(listOf(registration()), p::save); s.reserveAll(); p.fail = "create-intent"
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginCreate("r1", h, h, listOf(h)) }
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginCreate("r1", h, h, listOf(h)) }
        assertEquals(2, p.requests.size)
    }
    @Test fun lostCreateResultAckRetainsReceiptAndBlocksAttachmentAndLaterReport() {
        val p = Port(); val s = NativeWireIntentSession(listOf(registration(), registration("r2", other)), p::save)
        s.reserveAll(); s.beginCreate("r1", h, h, listOf(h)); p.fail = "create-result"
        assertThrows(NativeWireIntentSession.Held::class.java) { s.created("r1", ids) }
        assertEquals(mapOf("r1" to ids), s.acceptedReceipts())
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginAttach("r1", ids, 0, h) }
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginCreate("r2", h, h, listOf(h)) }
    }
    @Test fun attachmentRejectsWrongCaseHashOrSequence() {
        for (mode in 0..2) {
            val p = Port(); val s = NativeWireIntentSession(listOf(registration()), p::save); s.reserveAll(); create(s)
            assertThrows(NativeWireIntentSession.Held::class.java) {
                s.beginAttach("r1", if (mode == 0) ids.copy(web = "wrong") else ids, if (mode == 1) 1 else 0, if (mode == 2) other else h)
            }
            assertEquals(3, p.requests.size)
        }
    }
    @Test fun inputAndPortMutationCannotChangeFrozenBinding() {
        val photos = mutableListOf(h); val p = Port(); val s = NativeWireIntentSession(listOf(registration(photos = photos)), p::save)
        photos[0] = other
        p.alter = { ack ->
            (ack.request.registration.outgoingSha256 as MutableList<String>)[0] = other
            ack
        }
        assertThrows(NativeWireIntentSession.Held::class.java) { s.reserveAll() }
    }
    @Test fun reusedRevisionAndUncertaintyHoldWithoutFurtherRequests() {
        val p = Port(); val s = NativeWireIntentSession(listOf(registration()), p::save); s.reserveAll()
        p.alter = { it.copy(revision = "0".repeat(39) + "1") }
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginCreate("r1", h, h, listOf(h)) }
        assertThrows(NativeWireIntentSession.Held::class.java) { s.uncertain() }
        assertEquals(2, p.requests.size)
    }
    @Test fun reentrantPortCannotAdvanceOrHidePoisoning() {
        val p = Port(); lateinit var session: NativeWireIntentSession
        p.alter = { ack ->
            try { session.reserveAll() } catch (_: NativeWireIntentSession.Held) { }
            ack
        }
        session = NativeWireIntentSession(listOf(registration()), p::save)
        assertThrows(NativeWireIntentSession.Held::class.java) { session.reserveAll() }
        assertEquals(1, p.requests.size)
    }
    @Test fun orderedMultiplePhotosRequireResultAckBeforeNextIntent() {
        val p = Port(); val s = NativeWireIntentSession(listOf(registration(photos = listOf(h, other))), p::save)
        s.reserveAll(); s.beginCreate("r1", h, h, listOf(h, other)); s.created("r1", ids)
        s.beginAttach("r1", ids, 0, h); s.attached("r1", 0)
        s.beginAttach("r1", ids, 1, other); p.fail = "attach-result"
        assertThrows(NativeWireIntentSession.Held::class.java) { s.attached("r1", 1) }
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginAttach("r1", ids, 1, other) }
        assertEquals(mapOf("r1" to ids), s.acceptedReceipts())
        assertEquals(listOf(h, other), p.requests.filter { it.operation == "attach-intent" }.map { it.outgoingSha256 })
    }
    @Test fun missingReceiptAndPrematureAttachmentNeverPersistAnIntent() {
        val p = Port(); val s = NativeWireIntentSession(listOf(registration()), p::save); s.reserveAll()
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginAttach("r1", ids, 0, h) }
        assertEquals(1, p.requests.size)
        val q = Port(); val t = NativeWireIntentSession(listOf(registration()), q::save); t.reserveAll()
        t.beginCreate("r1", h, h, listOf(h))
        assertThrows(NativeWireIntentSession.Held::class.java) { t.created("r1", NativeWireIntentSession.CaseIds("000", "000")) }
        assertTrue(t.acceptedReceipts().isEmpty())
    }

    @Test fun crossReportReceiptReuseHoldsBeforeSecondResultAcknowledgment() {
        for (reuse in 0..4) {
            val p = Port(); val s = NativeWireIntentSession(listOf(registration(), registration("r2", other)), p::save)
            s.reserveAll(); s.beginCreate("r1", h, h, listOf(h))
            val first = NativeWireIntentSession.CaseIds("22222222-2222-4222-8222-222222222222", ids.web)
            s.created("r1", first); s.beginAttach("r1", first, 0, h); s.attached("r1", 0)
            s.beginCreate("r2", h, h, listOf(h))
            val second = when (reuse) {
                0 -> first
                1 -> first.copy(web = "33333333-3333-4333-8333-333333333333")
                2 -> first.copy(crm = "33333333-3333-4333-8333-333333333333")
                3 -> NativeWireIntentSession.CaseIds("33333333-3333-4333-8333-333333333333", first.crm)
                else -> NativeWireIntentSession.CaseIds(first.web, "33333333-3333-4333-8333-333333333333")
            }
            val count = p.requests.size
            assertThrows(NativeWireIntentSession.Held::class.java) { s.created("r2", second) }
            assertEquals(count, p.requests.size)
            assertEquals(mapOf("r1" to first), s.acceptedReceipts())
        }
    }
    @Test fun eachReceiptIdentifierMustBeCanonicalUuidAndAtLeastOneMustBeUsable() {
        val zero = "00000000-0000-0000-0000-000000000000"
        for (bad in listOf(ids.copy(crm = "bad"), ids.copy(web = "bad"), ids.copy(web = zero),
            ids.copy(crm = " " + zero), ids.copy(web = "ABCDEFAB-1111-4111-8111-111111111111"), ids.copy(crm = "000"))) {
            val p = Port(); val s = NativeWireIntentSession(listOf(registration()), p::save)
            s.reserveAll(); s.beginCreate("r1", h, h, listOf(h))
            assertThrows(NativeWireIntentSession.Held::class.java) { s.created("r1", bad) }
            assertEquals(2, p.requests.size)
            assertTrue(s.acceptedReceipts().isEmpty())
        }
    }

    @Test fun eitherUsableIdentifierIsDurablyRetainedBeforeAttachment() {
        val zero = "00000000-0000-0000-0000-000000000000"
        for (receipt in listOf(ids, NativeWireIntentSession.CaseIds(ids.web, zero),
            NativeWireIntentSession.CaseIds(ids.web, secondIds.web))) {
            val p = Port(); val s = NativeWireIntentSession(listOf(registration()), p::save)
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
        val first = NativeWireIntentSession.CaseIds(ids.web, zero)
        for (second in listOf(first, NativeWireIntentSession.CaseIds(zero, first.crm),
            NativeWireIntentSession.CaseIds(first.crm, secondIds.web),
            NativeWireIntentSession.CaseIds(secondIds.web, first.crm))) {
            val p = Port(); val s = NativeWireIntentSession(listOf(registration(), registration("r2", other)), p::save)
            s.reserveAll(); s.beginCreate("r1", h, h, listOf(h)); s.created("r1", first)
            s.beginAttach("r1", first, 0, h); s.attached("r1", 0); s.beginCreate("r2", h, h, listOf(h))
            val count = p.requests.size
            assertThrows(NativeWireIntentSession.Held::class.java) { s.created("r2", second) }
            assertEquals(count, p.requests.size)
            assertEquals(mapOf("r1" to first), s.acceptedReceipts())
        }
    }

    @Test fun lostCrmOnlyReceiptAckRetainsReceiptAndForbidsAttachments() {
        val receipt = NativeWireIntentSession.CaseIds(ids.web, "00000000-0000-0000-0000-000000000000")
        val p = Port(); val s = NativeWireIntentSession(listOf(registration(), registration("r2", other)), p::save)
        s.reserveAll(); s.beginCreate("r1", h, h, listOf(h)); p.fail = "create-result"
        assertThrows(NativeWireIntentSession.Held::class.java) { s.created("r1", receipt) }
        assertEquals(mapOf("r1" to receipt), s.acceptedReceipts())
        val count = p.requests.size
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginAttach("r1", receipt, 0, h) }
        assertThrows(NativeWireIntentSession.Held::class.java) { s.beginCreate("r2", h, h, listOf(h)) }
        assertEquals(count, p.requests.size)
    }

}
