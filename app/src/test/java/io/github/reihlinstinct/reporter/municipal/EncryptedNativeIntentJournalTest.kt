package io.github.reihlinstinct.reporter.municipal

import org.junit.Assert.*
import org.junit.Test
import javax.crypto.spec.SecretKeySpec
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec

class EncryptedNativeIntentJournalTest {
    private val jpeg = byteArrayOf(1, 2, 3)
    private fun hash(bytes: ByteArray) = java.security.MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    private fun registrations() = listOf("vehicle", "infrastructure").mapIndexed { i, name ->
        NativeWireIntentSession.Registration("batch", name, "a".repeat(64), (i+1).toString().repeat(64), "b".repeat(64), listOf(hash(jpeg)),1,"c".repeat(64))
    }
    private class Store : EncryptedNativeIntentJournal.Store {
        val rows = mutableMapOf<String, EncryptedNativeIntentJournal.Stored>()
        var n = 0
        var failAt = -1
        var corruptRead = false
        override fun compareAndSwap(issueIdentity: String, previousRevision: String?, ciphertext: ByteArray): String {
            check(rows[issueIdentity]?.revision == previousRevision)
            val rev = (++n).toString(16).padStart(40, '0')
            rows[issueIdentity] = EncryptedNativeIntentJournal.Stored(rev, ciphertext)
            if (n == failAt) error("lost acknowledgment")
            return rev
        }
        override fun read(issueIdentity: String): EncryptedNativeIntentJournal.Stored {
            val row = rows.getValue(issueIdentity)
            return if (corruptRead) EncryptedNativeIntentJournal.Stored(row.revision, byteArrayOf(1)) else row
        }
    }
    private class Port : NativeReceiptBatch.Port {
        val calls = mutableListOf<String>()
        override fun validateWireBindings(bindings: Map<String,String>) {}
        var failAttach = false
        var duplicateReceipt = false
        var failSecondCreate = false
        override fun create(reportId: String, wireDigest: String): NativeWireIntentSession.CaseIds {
            calls.add("create:$reportId")
            if (failSecondCreate && reportId == "infrastructure") error("uncertain second create")
            return NativeWireIntentSession.CaseIds("00000000-0000-0000-0000-000000000000",
                if (reportId == "vehicle" || duplicateReceipt) "11111111-1111-1111-1111-111111111111" else "22222222-2222-2222-2222-222222222222")
        }
        override fun attach(reportId: String, ids: NativeWireIntentSession.CaseIds, sequence: Int, jpeg: ByteArray) {
            calls.add("attach:$reportId")
            if (failAttach) error("uncertain attachment")
        }
    }
    private fun journal(store: Store) = EncryptedNativeIntentJournal(SecretKeySpec(ByteArray(32) { 7 }, "AES"), store)
    private fun photos() = registrations().associate { it.reportId to listOf(jpeg.copyOf()) }
    @Test fun mixedBatchPersistsEncryptedExactReceiptsBeforeAttachments() {
        val store = Store(); val port = Port(); val runner = NativeReceiptBatch(registrations(), journal(store)::persist, port, registrations().associate { it.reportId to "c".repeat(64) })
        runner.run(photos())
        assertEquals(listOf("create:vehicle", "attach:vehicle", "create:infrastructure", "attach:infrastructure"), port.calls)
        assertEquals(2, runner.acceptedReceipts().size)
        assertEquals(10, store.n)
        val r = registrations()[0]
        val encrypted = store.rows.getValue(r.issueIdentity).ciphertext()
        val captured = mutableListOf<NativeWireIntentSession.Request>()
        val mirror = NativeWireIntentSession(registrations()) { request ->
            captured.add(request); NativeWireIntentSession.Ack(request, captured.size.toString(16).padStart(40, '0'))
        }
        mirror.reserveAll()
        val digest = captured.first().digest
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(ByteArray(32) { 7 }, "AES"), GCMParameterSpec(128, encrypted.copyOfRange(1,13)))
        cipher.updateAAD("native-wire-intent-v2:${r.issueIdentity}:$digest".toByteArray())
        val actualPlain = String(cipher.doFinal(encrypted.copyOfRange(13,encrypted.size)))
        assertTrue(actualPlain.contains("11111111-1111-1111-1111-111111111111"))
        assertTrue(actualPlain.contains("attach-result"))
        fun decryptBad(bytes: ByteArray, auth: String) {
            val bad = Cipher.getInstance("AES/GCM/NoPadding")
            bad.init(Cipher.DECRYPT_MODE, SecretKeySpec(ByteArray(32) { 7 }, "AES"), GCMParameterSpec(128, bytes.copyOfRange(1,13)))
            bad.updateAAD(auth.toByteArray()); bad.doFinal(bytes.copyOfRange(13,bytes.size))
        }
        assertThrows(javax.crypto.AEADBadTagException::class.java) { decryptBad(encrypted,"wrong-AAD") }
        val tampered=encrypted.copyOf();tampered[13]=(tampered[13].toInt() xor 1).toByte()
        assertThrows(javax.crypto.AEADBadTagException::class.java) { decryptBad(tampered,"native-wire-intent-v2:${r.issueIdentity}:$digest") }
        store.rows.values.forEach { assertFalse(String(it.ciphertext()).contains("11111111")) }
    }
    @Test fun acceptedCreateThenAttachmentFailureHoldsSecondCreateAndRetainsReceipt() {
        val store = Store(); val port = Port().also { it.failAttach = true }
        val runner = NativeReceiptBatch(registrations(), journal(store)::persist, port, registrations().associate { it.reportId to "c".repeat(64) })
        assertThrows(NativeWireIntentSession.Held::class.java) { runner.run(photos()) }
        assertEquals(listOf("create:vehicle", "attach:vehicle"), port.calls)
        assertEquals(setOf("vehicle"), runner.acceptedReceipts().keys)
        assertThrows(IllegalStateException::class.java) { runner.run(photos()) }
    }
    @Test fun resultAcknowledgmentLostRetainsReceiptAndPreventsAttachOrSecondCreate() {
        val store = Store().also { it.failAt = 4 }; val port = Port()
        val runner = NativeReceiptBatch(registrations(), journal(store)::persist, port, registrations().associate { it.reportId to "c".repeat(64) })
        assertThrows(NativeWireIntentSession.Held::class.java) { runner.run(photos()) }
        assertEquals(listOf("create:vehicle"), port.calls)
        assertEquals(1, runner.acceptedReceipts().size)
        // New process with the same durable rows cannot create fresh reservations.
        val reconstructed = NativeReceiptBatch(registrations(), journal(store)::persist, port, registrations().associate { it.reportId to "c".repeat(64) })
        assertThrows(NativeWireIntentSession.Held::class.java) { reconstructed.run(photos()) }
        assertEquals(listOf("create:vehicle"), port.calls)
    }
    @Test fun laterReservationConflictPreventsAllMunicipalEffects() {
        val store = Store()
        store.rows[registrations()[1].issueIdentity] = EncryptedNativeIntentJournal.Stored("f".repeat(40), byteArrayOf(1))
        val port = Port(); val runner = NativeReceiptBatch(registrations(), journal(store)::persist, port, registrations().associate { it.reportId to "c".repeat(64) })
        assertThrows(NativeWireIntentSession.Held::class.java) { runner.run(photos()) }
        assertEquals(emptyList<String>(), port.calls)
    }
    @Test fun wrongReadbackRefusesBeforeMunicipalEffects() {
        val store = Store().also { it.corruptRead = true }; val port = Port()
        val runner = NativeReceiptBatch(registrations(), journal(store)::persist, port, registrations().associate { it.reportId to "c".repeat(64) })
        assertThrows(NativeWireIntentSession.Held::class.java) { runner.run(photos()) }
        assertEquals(emptyList<String>(), port.calls)
    }
    @Test fun changedPhotoBytesRefusedBeforeReservation() {
        val store = Store(); val port = Port(); val runner = NativeReceiptBatch(registrations(), journal(store)::persist, port, registrations().associate { it.reportId to "c".repeat(64) })
        assertThrows(NativeWireIntentSession.Held::class.java) { runner.run(photos() + ("vehicle" to listOf(byteArrayOf(9)))) }
        assertEquals(0, store.n); assertEquals(emptyList<String>(), port.calls)
    }
    @Test fun secondCreateFailureKeepsFirstCompleteReceiptAndHolds() {
        val store=Store();val port=Port().also { it.failSecondCreate=true }
        val runner=NativeReceiptBatch(registrations(),journal(store)::persist,port,registrations().associate { it.reportId to "c".repeat(64) })
        assertThrows(NativeWireIntentSession.Held::class.java) { runner.run(photos()) }
        assertEquals(listOf("create:vehicle","attach:vehicle","create:infrastructure"),port.calls)
        assertEquals(setOf("vehicle"),runner.acceptedReceipts().keys)
        assertThrows(IllegalStateException::class.java) { runner.run(photos()) }
    }
    @Test fun duplicateReceiptStopsSecondAttachment() {
        val store = Store(); val port = Port().also { it.duplicateReceipt = true }
        val runner = NativeReceiptBatch(registrations(), journal(store)::persist, port, registrations().associate { it.reportId to "c".repeat(64) })
        assertThrows(NativeWireIntentSession.Held::class.java) { runner.run(photos()) }
        assertEquals(listOf("create:vehicle", "attach:vehicle", "create:infrastructure"), port.calls)
    }
}
