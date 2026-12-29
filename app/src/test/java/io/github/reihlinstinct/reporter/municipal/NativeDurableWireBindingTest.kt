package io.github.reihlinstinct.reporter.municipal
import org.junit.Assert.*
import org.junit.Test
import javax.crypto.spec.SecretKeySpec
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import java.io.DataInputStream
import java.io.ByteArrayInputStream

class NativeDurableWireBindingTest {
    private fun r(id:String="report",wire:String="c".repeat(64),version:Int=1)=NativeWireIntentSession.Registration(
        "batch",id,"a".repeat(64),if(id=="report") "1".repeat(64) else "2".repeat(64),"b".repeat(64),listOf("d".repeat(64)),version,wire)
    private class Store:EncryptedNativeIntentJournal.Store {
        var writes=0;var bytes=byteArrayOf();var revision=""
        override fun compareAndSwap(issueIdentity:String,previousRevision:String?,ciphertext:ByteArray):String {
            writes++;bytes=ciphertext.copyOf();revision=writes.toString(16).padStart(40,'0');return revision
        }
        override fun read(issueIdentity:String)=EncryptedNativeIntentJournal.Stored(revision,bytes)
    }
    @Test fun wireDigestChangesAuthenticatedRegistrationAndUnknownVersionsRefuse() {
        assertNotEquals(NativeWireIntentSession.registrationDigest(r()),NativeWireIntentSession.registrationDigest(r(wire="e".repeat(64))))
        for(v in listOf(0,2,-1)) assertThrows(IllegalArgumentException::class.java) {NativeWireIntentSession(listOf(r(version=v))) {error("must not persist")}}
        assertThrows(IllegalArgumentException::class.java) {NativeWireIntentSession(listOf(r(wire=""))) {error("must not persist")}}
    }
    @Test fun encryptedPlaintextContainsRequiredVersionAndWireDigestAndAadBindsIt() {
        val store=Store();val key=SecretKeySpec(ByteArray(32){7},"AES");val journal=EncryptedNativeIntentJournal(key,store)
        var request:NativeWireIntentSession.Request?=null
        NativeWireIntentSession(listOf(r())) {q->request=q;journal.persist(q)}.reserveAll()
        val q=request!!;assertEquals(2,store.bytes[0].toInt())
        fun decrypt(digest:String):ByteArray {
            val c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.DECRYPT_MODE,key,GCMParameterSpec(128,store.bytes.copyOfRange(1,13)))
            c.updateAAD("native-wire-intent-v2:${q.registration.issueIdentity}:$digest".toByteArray())
            return c.doFinal(store.bytes.copyOfRange(13,store.bytes.size))
        }
        val input=DataInputStream(ByteArrayInputStream(decrypt(q.digest)))
        fun text():String {val n=input.readInt();return String(ByteArray(n).also(input::readFully),Charsets.UTF_8)}
        assertEquals(2,input.readInt());repeat(5){text()};assertEquals(1,input.readInt());assertEquals(r().wireDigest,text())
        assertThrows(javax.crypto.AEADBadTagException::class.java) {decrypt(NativeWireIntentSession.registrationDigest(r(wire="e".repeat(64))))}
    }
    @Test fun changedRegistrationWithCopiedOldDigestRefusesBeforeStore() {
        var request:NativeWireIntentSession.Request?=null
        NativeWireIntentSession(listOf(r())) {q->request=q;NativeWireIntentSession.Ack(q,"1".repeat(40))}.reserveAll()
        val store=Store();val journal=EncryptedNativeIntentJournal(SecretKeySpec(ByteArray(32){7},"AES"),store)
        assertThrows(IllegalStateException::class.java) {journal.persist(request!!.copy(registration=r(wire="e".repeat(64))))}
        assertEquals(0,store.writes)
    }
    @Test fun laterReportBindingMismatchRefusesBeforeAnyReservationOrPortValidation() {
        var writes=0;var calls=0
        val port=object:NativeReceiptBatch.Port {
            override fun validateWireBindings(bindings:Map<String,String>){calls++}
            override fun create(reportId:String,wireDigest:String):NativeWireIntentSession.CaseIds {calls++;error("must not create")}
            override fun attach(reportId:String,ids:NativeWireIntentSession.CaseIds,sequence:Int,jpeg:ByteArray){calls++}
        }
        val bytes=byteArrayOf(1);val hash=java.security.MessageDigest.getInstance("SHA-256").digest(bytes).joinToString(""){"%02x".format(it)}
        val regs=listOf(r().copy(outgoingSha256=listOf(hash)),r("later").copy(outgoingSha256=listOf(hash)))
        val runner=NativeReceiptBatch(regs,{writes++;error("must not persist")},port,mapOf("report" to r().wireDigest,"later" to "e".repeat(64)))
        assertThrows(NativeWireIntentSession.Held::class.java) {runner.run(mapOf("report" to listOf(bytes),"later" to listOf(bytes)))}
        assertEquals(0,writes);assertEquals(0,calls)
    }
    @Test fun ciphertextWirePlaintextTamperFailsAuthentication() {
        val store=Store();val key=SecretKeySpec(ByteArray(32){7},"AES")
        val journal=EncryptedNativeIntentJournal(key,store)
        var request:NativeWireIntentSession.Request?=null
        NativeWireIntentSession(listOf(r())) {q->request=q;journal.persist(q)}.reserveAll()
        val q=request!!;val changed=store.bytes.copyOf()
        changed[20]=(changed[20].toInt() xor 1).toByte()
        val c=Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE,key,GCMParameterSpec(128,changed.copyOfRange(1,13)))
        c.updateAAD("native-wire-intent-v2:${q.registration.issueIdentity}:${q.digest}".toByteArray(Charsets.UTF_8))
        assertThrows(javax.crypto.AEADBadTagException::class.java) {c.doFinal(changed.copyOfRange(13,changed.size))}
    }
}
