package io.github.reihlinstinct.reporter.municipal

import java.io.ByteArrayOutputStream
import java.io.DataOutputStream
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Inactive adapter. The store MUST implement atomic create-only/null or exact-revision CAS.
 * There is deliberately no retry, overwrite, resume, credential source or production factory.
 * Ciphertext is versioned and authenticated against the frozen issue and registration digest.
 */
class EncryptedNativeIntentJournal(private val key: SecretKey, private val store: Store) {
    interface Store {
        fun compareAndSwap(issueIdentity: String, previousRevision: String?, ciphertext: ByteArray): String
        fun read(issueIdentity: String): Stored
    }
    class Stored(val revision: String, ciphertext: ByteArray) {
        private val bytes = ciphertext.copyOf()
        fun ciphertext(): ByteArray = bytes.copyOf()
    }
    private var held = false
    private val random = SecureRandom()
    private fun encode(request: NativeWireIntentSession.Request): ByteArray {
        val bytes = ByteArrayOutputStream()
        DataOutputStream(bytes).use { out ->
            fun text(value: String?) {
                if (value == null) out.writeInt(-1) else {
                    val raw = value.toByteArray(Charsets.UTF_8); out.writeInt(raw.size); out.write(raw)
                }
            }
            out.writeInt(2)
            val r = request.registration
            listOf(r.batchId, r.reportId, r.reviewedDigest, r.issueIdentity, r.originalSha256).forEach(::text)
            out.writeInt(r.wireVersion); text(r.wireDigest)
            out.writeInt(r.outgoingSha256.size); r.outgoingSha256.forEach(::text)
            text(request.digest); text(request.operation); out.writeInt(request.sequence)
            text(request.outgoingSha256); text(request.caseIds?.crm); text(request.caseIds?.web)
            text(request.previousRevision)
        }
        return bytes.toByteArray()
    }
    @Synchronized fun persist(request: NativeWireIntentSession.Request): NativeWireIntentSession.Ack {
        check(!held) { "Native journal held." }
        // Close before entering caller-controlled transport, including on reentrant calls.
        held = true
        check(request.digest == NativeWireIntentSession.registrationDigest(request.registration)) { "Wire registration digest mismatch." }
        val plain = encode(request)
        val nonce = ByteArray(12).also(random::nextBytes)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(128, nonce))
        val aad = "native-wire-intent-v2:${request.registration.issueIdentity}:${request.digest}".toByteArray(Charsets.UTF_8)
        cipher.updateAAD(aad)
        val sealed = try { byteArrayOf(2) + nonce + cipher.doFinal(plain) } finally { plain.fill(0) }
        val revision = store.compareAndSwap(request.registration.issueIdentity, request.previousRevision, sealed.copyOf())
        check(revision.matches(Regex("[0-9a-f]{40}")) && revision != request.previousRevision) { "CAS receipt refused." }
        val actual = store.read(request.registration.issueIdentity)
        check(actual.revision == revision && actual.ciphertext().contentEquals(sealed)) { "CAS readback refused." }
        held = false
        return NativeWireIntentSession.Ack(request, revision)
    }
}

/** Receipt-bearing port, not the older boolean-only gate result callback.
 * All report registrations are reserved before the first municipal boundary.
 * A caller must provide the exact reviewed registration and ordered photo bytes.
 * No production call site constructs this runner.
 */
class NativeReceiptBatch(
    registrations: List<NativeWireIntentSession.Registration>,
    persist: (NativeWireIntentSession.Request) -> NativeWireIntentSession.Ack,
    private val port: Port,
    wireBindings: Map<String, String>,
) {
    interface Port {
        /** Includes contact upsert and create, returns the actual municipal identifiers. */
        /** Validate the complete wire binding set before reservations or municipal effects. */
        fun validateWireBindings(bindings: Map<String, String>)
        fun create(reportId: String, wireDigest: String): NativeWireIntentSession.CaseIds
        fun attach(reportId: String, ids: NativeWireIntentSession.CaseIds, sequence: Int, jpeg: ByteArray)
    }
    private val registrations = registrations.map { it.copy(outgoingSha256 = it.outgoingSha256.toList()) }
    private val session = NativeWireIntentSession(this.registrations, persist)
    private val wireBindings = wireBindings.toMap()
    private var used = false
    @Synchronized fun run(photos: Map<String, List<ByteArray>>) {
        check(!used) { "Native batch already attempted; reconcile before any new attempt." }
        used = true
        // Freeze before preflight. Never let the writer see the caller's mutable byte arrays.
        val frozen = photos.mapValues { (_, values) -> values.map(ByteArray::copyOf) }
        try {
            require(frozen.keys == registrations.map { it.reportId }.toSet())
            registrations.forEach { r ->
                require(frozen.getValue(r.reportId).map(::sha256) == r.outgoingSha256)
            }
            require(wireBindings.keys == registrations.map { it.reportId }.toSet())
            require(wireBindings.values.all { it.matches(Regex("[0-9a-f]{64}")) })
            registrations.forEach { require(it.wireVersion == 1 && wireBindings[it.reportId] == it.wireDigest) }
            port.validateWireBindings(wireBindings.toMap())
            session.reserveAll()
            registrations.forEach { r ->
                session.beginCreate(r.reportId, r.reviewedDigest, r.originalSha256, r.outgoingSha256)
                val ids = port.create(r.reportId, wireBindings.getValue(r.reportId))
                session.created(r.reportId, ids)
                frozen.getValue(r.reportId).forEachIndexed { i, jpeg ->
                    session.beginAttach(r.reportId, ids, i, sha256(jpeg))
                    port.attach(r.reportId, ids, i, jpeg.copyOf())
                    session.attached(r.reportId, i)
                }
            }
        } catch (_: Exception) { session.uncertain() }
    }
    fun acceptedReceipts(): Map<String, NativeWireIntentSession.CaseIds> = session.acceptedReceipts()
    private fun sha256(bytes: ByteArray): String = java.security.MessageDigest.getInstance("SHA-256")
        .digest(bytes).joinToString("") { "%02x".format(it) }
}
