package io.github.reihlinstinct.reporter.municipal

import org.junit.Assert.*
import org.junit.Test
import javax.crypto.Cipher
import javax.crypto.spec.SecretKeySpec
import javax.crypto.spec.GCMParameterSpec

class FencedNativeJournalStoreTest {
    private class Backend : FencedNativeJournalStore.Backend {
        var archive = emptyMap<String,String>(); var ledger = emptyMap<String,String>()
        val rows = mutableMapOf<String,EncryptedNativeIntentJournal.Stored>()
        var unrelatedOnWrite = false
        override fun currentTrees() = FencedNativeJournalStore.Trees(archive, ledger)
        override fun compareAndSwap(path: String, previousRevision: String?, ciphertext: ByteArray): String {
            check(archive[path] == previousRevision)
            val blob = java.security.MessageDigest.getInstance("SHA-1").run {
                update("blob ${ciphertext.size}\u0000".toByteArray()); digest(ciphertext)
            }.joinToString("") { "%02x".format(it) }
            archive = archive + (path to blob)
            if (unrelatedOnWrite) ledger = mapOf("unrelated" to "c".repeat(40))
            rows[path] = EncryptedNativeIntentJournal.Stored(blob,ciphertext)
            return blob
        }
        override fun read(path: String) = rows.getValue(path)
    }
    private val identity = "1".repeat(64)
    @Test fun exactOwnBlobProgressAllowedButUnrelatedLedgerMovementHolds() {
        val backend = Backend(); val store = FencedNativeJournalStore(backend)
        val rev = store.compareAndSwap(identity,null,byteArrayOf(1))
        assertEquals(rev,store.read(identity).revision)
        backend.ledger = mapOf("other" to "d".repeat(40))
        assertThrows(IllegalStateException::class.java) { store.checkCurrent() }
        backend.ledger = emptyMap()
        assertThrows(IllegalStateException::class.java) { store.checkCurrent() }
    }
    @Test fun unrelatedMovementDuringOwnWriteIsNotAcknowledged() {
        val backend = Backend().also { it.unrelatedOnWrite = true }; val store = FencedNativeJournalStore(backend)
        assertThrows(IllegalStateException::class.java) { store.compareAndSwap(identity,null,byteArrayOf(1)) }
        assertEquals(1,backend.rows.size)
    }
    private class Client : MunicipalClient {
        val calls = mutableListOf<String>(); var onContact: () -> Unit = {}
        var contactSent: Map<String,Any?>?=null
        var upsertSent: Map<String,Any?>?=null
        var reportSent: Map<String,Any?>?=null
        override fun login(): String { calls.add("login"); return "synthetic" }
        override fun upsertContact(token: String, contact: LinkedHashMap<String,Any?>): Map<String,Any?> {
            calls.add("contact"); upsertSent=LinkedHashMap(contact); contact["sentinel"]="mutated-by-client"
            onContact(); return mapOf("ContactIdInCRM" to "contact", "responseOnly" to "must-not-copy", "sentinel" to "response-must-not-replace")
        }
        override fun createCase(token: String, contact: LinkedHashMap<String,Any?>, report: LinkedHashMap<String,Any?>): Map<String,Any?> {
            calls.add("create");contactSent=LinkedHashMap(contact);reportSent=LinkedHashMap(report); return mapOf("CaseIdInCRM" to "00000000-0000-0000-0000-000000000000", "WebCaseIdInCRM" to "11111111-1111-1111-1111-111111111111")
        }
        override fun attachPhoto(token: String, caseIdInCRM: String, webCaseIdInCRM: String, fileName: String, jpeg: ByteArray) { calls.add("attach") }
    }
    @Test fun realMunicipalClientInterfaceReturnsReceiptAndRefusesSecondCreate() {
        val backend = Backend(); val store = FencedNativeJournalStore(backend); val client = Client()
        val port = NativeMunicipalReceiptPort(mapOf("report" to NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf())),client,store)
        val binding=NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf()))
        port.validateWireBindings(mapOf("report" to binding))
        val ids = port.create("report",binding)
        assertEquals("11111111-1111-1111-1111-111111111111",ids.web)
        port.attach("report",ids,0,byteArrayOf(1))
        assertEquals(listOf("login","contact","create","attach"),client.calls)
        assertThrows(IllegalStateException::class.java) { port.create("report",binding) }
    }
    @Test fun receiptRunnerWithActualClientAdapterAndEncryptedFencedStore() {
        val backend=Backend();val fence=FencedNativeJournalStore(backend);val client=Client()
        val jpeg=byteArrayOf(1,2,3)
        val hash=java.security.MessageDigest.getInstance("SHA-256").digest(jpeg).joinToString("") { "%02x".format(it) }
        val r=NativeWireIntentSession.Registration("batch","report","a".repeat(64),identity,"b".repeat(64),listOf(hash),1,NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf())))
        val port=NativeMunicipalReceiptPort(mapOf("report" to NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf())),client,fence)
        val journal=EncryptedNativeIntentJournal(SecretKeySpec(ByteArray(32){7},"AES"),fence)
        val runner=NativeReceiptBatch(listOf(r),journal::persist,port,mapOf("report" to NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf()))))
        runner.run(mapOf("report" to listOf(jpeg)))
        assertEquals(listOf("login","contact","create","attach"),client.calls)
        assertEquals("11111111-1111-1111-1111-111111111111",runner.acceptedReceipts().getValue("report").web)
        fence.checkCurrent()
        val restarted=NativeReceiptBatch(listOf(r),EncryptedNativeIntentJournal(SecretKeySpec(ByteArray(32){7},"AES"),FencedNativeJournalStore(backend))::persist,port,mapOf("report" to NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf()))))
        assertThrows(NativeWireIntentSession.Held::class.java) { restarted.run(mapOf("report" to listOf(jpeg))) }
        assertEquals(4,client.calls.size)
    }
    @Test fun frozenOriginalContactSurvivesUpsertAndOnlyReturnedIdIsAdded() {
        val backend=Backend();val client=Client()
        val original=linkedMapOf<String,Any?>("sentinel" to "original", "Token" to "stale", "ContactIdInCRM" to "old", "nested" to linkedMapOf("phoneSentinel" to "preserved"))
        val report=linkedMapOf<String,Any?>("reportSentinel" to "report-original")
        val port=NativeMunicipalReceiptPort(mapOf("report" to NativeMunicipalReceiptPort.Payload(original,report)),client,FencedNativeJournalStore(backend))
        val binding=NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(original,report))
        port.validateWireBindings(mapOf("report" to binding))
        original["sentinel"]="caller-mutation"; report["reportSentinel"]="caller-mutation"
        port.create("report",binding)
        assertEquals("original",client.upsertSent?.get("sentinel"))
        assertEquals("synthetic",client.upsertSent?.get("Token"))
        assertEquals("original",client.contactSent?.get("sentinel"))
        assertEquals("synthetic",client.contactSent?.get("Token"))
        assertEquals("contact",client.contactSent?.get("ContactIdInCRM"))
        assertEquals(mapOf("phoneSentinel" to "preserved"),client.contactSent?.get("nested"))
        assertFalse(client.contactSent!!.containsKey("responseOnly"))
        assertEquals("report-original",client.reportSent?.get("reportSentinel"))
    }
    @Test fun treeMovedAfterContactPreventsCreate() {
        val backend = Backend(); val client = Client().also { it.onContact = { backend.archive=mapOf("other" to "f".repeat(40)) } }
        val port = NativeMunicipalReceiptPort(mapOf("report" to NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf())),client,FencedNativeJournalStore(backend))
        val binding=NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf()))
        port.validateWireBindings(mapOf("report" to binding))
        assertThrows(IllegalStateException::class.java) { port.create("report",binding) }
        assertEquals(listOf("login","contact"),client.calls)
    }
    @Test fun wrongAadAndTamperedCiphertextFailAuthentication() {
        val key = SecretKeySpec(ByteArray(32){7},"AES")
        val encrypt = Cipher.getInstance("AES/GCM/NoPadding")
        val nonce=ByteArray(12){3}; val aad="native-intent-v1:$identity:registration".toByteArray()
        encrypt.init(Cipher.ENCRYPT_MODE,key,GCMParameterSpec(128,nonce)); encrypt.updateAAD(aad)
        val ciphertext=encrypt.doFinal("synthetic receipt".toByteArray())
        fun decrypt(bytes: ByteArray, auth: ByteArray): ByteArray {
            val cipher=Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE,key,GCMParameterSpec(128,nonce));cipher.updateAAD(auth)
            return cipher.doFinal(bytes)
        }
        assertThrows(javax.crypto.AEADBadTagException::class.java) { decrypt(ciphertext,"wrong".toByteArray()) }
        val changed=ciphertext.copyOf();changed[0]=(changed[0].toInt() xor 1).toByte()
        assertThrows(javax.crypto.AEADBadTagException::class.java) { decrypt(changed,aad) }
    }
}
