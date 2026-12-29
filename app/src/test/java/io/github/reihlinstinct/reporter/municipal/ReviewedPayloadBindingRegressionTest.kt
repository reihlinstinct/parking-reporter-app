package io.github.reihlinstinct.reporter.municipal

import org.junit.Assert.*
import org.junit.Test
import javax.crypto.spec.SecretKeySpec

/** Synthetic-only boundary proof. No network client, credentials, filesystem or production factory. */
class ReviewedPayloadBindingRegressionTest {
    private class Backend : FencedNativeJournalStore.Backend {
        private var archive = emptyMap<String,String>()
        private val rows = mutableMapOf<String,EncryptedNativeIntentJournal.Stored>()
        override fun currentTrees() = FencedNativeJournalStore.Trees(archive, emptyMap())
        override fun compareAndSwap(path:String, previousRevision:String?, ciphertext:ByteArray):String {
            check(archive[path] == previousRevision)
            val hash=java.security.MessageDigest.getInstance("SHA-1").run {
                update("blob ${ciphertext.size}\u0000".toByteArray());digest(ciphertext)
            }.joinToString("") { "%02x".format(it) }
            archive=archive+(path to hash);rows[path]=EncryptedNativeIntentJournal.Stored(hash,ciphertext)
            return hash
        }
        override fun read(path:String)=rows.getValue(path)
    }
    private class Client : MunicipalClient {
        val calls=mutableListOf<String>()
        var actualReport:Map<String,Any?>?=null
        var actualContact:Map<String,Any?>?=null
        override fun login():String {calls.add("login");return "synthetic-session"}
        override fun upsertContact(token:String, contact:LinkedHashMap<String,Any?>):Map<String,Any?> {
            calls.add("contact");actualContact=LinkedHashMap(contact);return mapOf("ContactIdInCRM" to "synthetic-contact")
        }
        override fun createCase(token:String, contact:LinkedHashMap<String,Any?>, report:LinkedHashMap<String,Any?>):Map<String,Any?> {
            calls.add("create");actualReport=LinkedHashMap(report)
            return mapOf("CaseIdInCRM" to "00000000-0000-0000-0000-000000000000", "WebCaseIdInCRM" to "11111111-1111-1111-1111-111111111111")
        }
        override fun attachPhoto(token:String,caseIdInCRM:String,webCaseIdInCRM:String,fileName:String,jpeg:ByteArray) {calls.add("attach")}
    }
    private var lastClient: Client?=null
    private var journalWrites=0
    private val jpeg=byteArrayOf(1,2,3)
    private val hash=java.security.MessageDigest.getInstance("SHA-256").digest(jpeg).joinToString("") {"%02x".format(it)}
    // Opaque externally reviewed digest, unchanged across controls. No new canonical encoding is invented here.
    private val registration=NativeWireIntentSession.Registration("batch","report","a".repeat(64),"1".repeat(64),"b".repeat(64),listOf(hash),1,NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(linkedMapOf("syntheticContact" to "reviewed-contact"),linkedMapOf("syntheticReport" to "reviewed-report"))))
    private fun run(contact:String,report:String):Client {
        val backend=Backend();val fence=FencedNativeJournalStore(backend);val client=Client();lastClient=client;journalWrites=0
        val port=NativeMunicipalReceiptPort(mapOf("report" to NativeMunicipalReceiptPort.Payload(
            linkedMapOf("syntheticContact" to contact),linkedMapOf("syntheticReport" to report))),client,fence)
        val journal=EncryptedNativeIntentJournal(SecretKeySpec(ByteArray(32){7},"AES"),fence)
        NativeReceiptBatch(listOf(registration),{ request -> journalWrites++;journal.persist(request) },port,mapOf("report" to NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(linkedMapOf("syntheticContact" to "reviewed-contact"),linkedMapOf("syntheticReport" to "reviewed-report"))))).run(mapOf("report" to listOf(jpeg)))
        return client
    }
    @Test fun unchangedSyntheticPayloadPositiveControlCompletes() {
        val client=run("reviewed-contact","reviewed-report")
        assertEquals(listOf("login","contact","create","attach"),client.calls)
        assertEquals("reviewed-report",client.actualReport?.get("syntheticReport"))
    }
    @Test fun substitutedReportUnderSameRegistrationMustBeRejected() {
        // Desired safety property. Current API accepts a separately supplied report map under the same reportId.
        assertThrows(NativeWireIntentSession.Held::class.java) {run("reviewed-contact","UNREVIEWED-report")}
        assertEquals(emptyList<String>(),lastClient!!.calls);assertEquals(0,journalWrites)
    }
    @Test fun substitutedContactUnderSameRegistrationMustBeRejected() {
        assertThrows(NativeWireIntentSession.Held::class.java) {run("UNREVIEWED-contact","reviewed-report")}
        assertEquals(emptyList<String>(),lastClient!!.calls);assertEquals(0,journalWrites)
    }
    @Test fun callerNestedMutationCannotChangeFrozenPayload() {
        val client=Client();val nested=linkedMapOf<String,Any?>("v" to "reviewed")
        val payload=NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf("nested" to nested))
        val binding=NativeWireBinding.digest(payload)
        val port=NativeMunicipalReceiptPort(mapOf("report" to payload),client,FencedNativeJournalStore(Backend()))
        nested["v"]="changed";payload.report["extra"]="changed"
        port.validateWireBindings(mapOf("report" to binding));port.create("report",binding)
        assertEquals(mapOf("v" to "reviewed"),client.actualReport?.get("nested"))
        assertFalse(client.actualReport!!.containsKey("extra"))
    }
    @Test fun directCreateWithoutPreflightRefusesBeforeLogin() {
        val client=Client();val payload=NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf())
        val port=NativeMunicipalReceiptPort(mapOf("report" to payload),client,FencedNativeJournalStore(Backend()))
        assertThrows(IllegalStateException::class.java) {port.create("report",NativeWireBinding.digest(payload))}
        assertEquals(emptyList<String>(),client.calls)
    }
    @Test fun wireDigestDistinguishesTypesAndNestedValues() {
        fun digest(v:Any?)=NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(linkedMapOf(),linkedMapOf("v" to v)))
        assertNotEquals(digest(1),digest("1"))
        assertNotEquals(digest(mapOf("x" to 1)),digest(mapOf("x" to "1")))
        assertNotEquals(digest(listOf(1,2)),digest(listOf(2,1)))
        assertThrows(MunicipalInputException::class.java) {digest(1.5)}
    }
    @Test fun onlySessionTokenIsDynamicBeforeUpsert() {
        fun digest(token:String,id:String,name:String)=NativeWireBinding.digest(NativeMunicipalReceiptPort.Payload(
            linkedMapOf("Token" to token,"ContactIdInCRM" to id,"FirstName" to name),linkedMapOf()))
        assertEquals(digest("old","old","synthetic"),digest("new","old","synthetic"))
        assertNotEquals(digest("old","old","synthetic"),digest("old","new","synthetic"))
        assertNotEquals(digest("old","old","synthetic"),digest("old","old","changed"))
    }
    @Test fun absentContactIdIsNotEquivalentToPresentEmptyId() {
        val absent=NativeMunicipalReceiptPort.Payload(linkedMapOf("FirstName" to "synthetic"),linkedMapOf())
        val present=NativeMunicipalReceiptPort.Payload(linkedMapOf("FirstName" to "synthetic","ContactIdInCRM" to ""),linkedMapOf())
        assertNotEquals(NativeWireBinding.digest(absent),NativeWireBinding.digest(present))
    }
    @Test fun originalUpsertContactIdSubstitutionRefusesBeforeLogin() {
        val client=Client()
        val expected=NativeMunicipalReceiptPort.Payload(linkedMapOf("ContactIdInCRM" to "original"),linkedMapOf())
        val actual=NativeMunicipalReceiptPort.Payload(linkedMapOf("ContactIdInCRM" to "substituted"),linkedMapOf())
        val port=NativeMunicipalReceiptPort(mapOf("report" to actual),client,FencedNativeJournalStore(Backend()))
        assertThrows(IllegalStateException::class.java) {port.validateWireBindings(mapOf("report" to NativeWireBinding.digest(expected)))}
        assertEquals(emptyList<String>(),client.calls)
    }
    @Test fun originalUpsertContactIdMustRemainBound() {
        fun payload(id:String)=NativeMunicipalReceiptPort.Payload(
            linkedMapOf("ContactIdInCRM" to id,"FirstName" to "synthetic"),linkedMapOf())
        val old=payload("synthetic-old-contact")
        val changed=payload("synthetic-other-contact")
        assertNotEquals("Upsert bodies retain caller contact ID before returned ID exists",
            PythonJson.dumps(old.contact),PythonJson.dumps(changed.contact))
        assertNotEquals("Different non-dynamic upsert ContactId must change commitment",
            NativeWireBinding.digest(old),NativeWireBinding.digest(changed))
    }
}
