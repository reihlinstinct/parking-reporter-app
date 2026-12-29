package io.github.reihlinstinct.reporter.municipal

/** Shared complete-tree fence. No production transport or credentials are constructed here.
 * Backend must read complete immutable path/blob maps and perform fixed-destination CAS.
 * Every acknowledged write is checked as an exact Git blob and exact tree delta.
 */
class FencedNativeJournalStore(private val backend: Backend) : EncryptedNativeIntentJournal.Store {
    data class Trees(val archive: Map<String, String>, val ledger: Map<String, String>)
    interface Backend {
        fun currentTrees(): Trees
        fun compareAndSwap(path: String, previousRevision: String?, ciphertext: ByteArray): String
        fun read(path: String): EncryptedNativeIntentJournal.Stored
    }
    private val oid = Regex("[0-9a-f]{40}")
    private var expected = freeze(backend.currentTrees())
    private var held = false
    private fun freeze(trees: Trees): Trees {
        require((trees.archive.values + trees.ledger.values).all(oid::matches))
        return Trees(trees.archive.toMap(), trees.ledger.toMap())
    }
    private fun path(identity: String): String {
        require(identity.matches(Regex("[0-9a-f]{64}")))
        return "api-native-wire-intents-v2/$identity.aesgcm"
    }
    @Synchronized fun checkCurrent() {
        check(!held) { "Native tree fence held." }
        try { check(freeze(backend.currentTrees()) == expected) } catch (_: Exception) {
            held = true; error("Native tree fence moved or unavailable.")
        }
    }
    @Synchronized override fun compareAndSwap(issueIdentity: String, previousRevision: String?, ciphertext: ByteArray): String {
        checkCurrent()
        held = true
        val path = path(issueIdentity)
        check(expected.archive[path] == previousRevision) { "Native issue revision moved." }
        val bytes = ciphertext.copyOf()
        val blob = java.security.MessageDigest.getInstance("SHA-1").run {
            update("blob ${bytes.size}\u0000".toByteArray(Charsets.UTF_8)); digest(bytes)
        }.joinToString("") { "%02x".format(it) }
        val revision = backend.compareAndSwap(path, previousRevision, bytes.copyOf())
        check(revision == blob) { "Native ciphertext blob not acknowledged." }
        val stored = backend.read(path)
        check(stored.revision == blob && stored.ciphertext().contentEquals(bytes)) { "Native ciphertext readback mismatch." }
        val advanced = Trees(expected.archive + (path to blob), expected.ledger)
        check(freeze(backend.currentTrees()) == advanced) { "Unrelated private tree changed." }
        expected = advanced
        held = false
        return revision
    }
    @Synchronized override fun read(issueIdentity: String): EncryptedNativeIntentJournal.Stored {
        checkCurrent()
        try {
            val path = path(issueIdentity)
            val result = backend.read(path)
            check(result.revision == expected.archive[path])
            checkCurrent()
            return result
        } catch (_: Exception) { held = true; error("Native readback held.") }
    }
}

/** Inactive, receipt-bearing MunicipalClient adapter. No login/credential factory or UI call site.
 * Per-report payloads are copied and restricted to immutable JSON-like values. The shared
 * tree fence is checked before login, contact, CreateCase, and AddFileToCase. Session
 * reservation/intent/result ordering is owned by NativeReceiptBatch, not this port alone.
 */
class NativeMunicipalReceiptPort(
    payloads: Map<String, Payload>,
    private val client: MunicipalClient,
    private val fence: FencedNativeJournalStore,
) : NativeReceiptBatch.Port {
    data class Payload(val contact: LinkedHashMap<String, Any?>, val report: LinkedHashMap<String, Any?>)
    private val payloads = payloads.mapValues { (_, payload) -> Payload(copyMap(payload.contact), copyMap(payload.report)) }
    private val used = mutableSetOf<String>()
    private var validatedBindings: Map<String, String>? = null
    @Synchronized override fun validateWireBindings(bindings: Map<String, String>) {
        try {
            ready()
            check(validatedBindings == null && used.isEmpty())
            check(bindings.keys == payloads.keys)
            bindings.forEach { (id, digest) ->
                check(digest == NativeWireBinding.digest(payloads.getValue(id)))
            }
            validatedBindings = bindings.toMap()
        } catch (_: Exception) { held = true; error("Native wire binding held before municipal effects.") }
    }
    private val receipts = mutableMapOf<String, NativeWireIntentSession.CaseIds>()
    private val attached = mutableMapOf<String, Int>()
    private var held = false
    private var token: String? = null
    private fun copyValue(value: Any?): Any? = when (value) {
        null, is String, is Boolean, is Int, is Long -> value

        is List<*> -> value.map(::copyValue)
        is Map<*, *> -> LinkedHashMap<String, Any?>().also { out ->
            value.forEach { (key, item) -> require(key is String); out[key] = copyValue(item) }
        }
        else -> error("Unsupported native payload value.")
    }
    @Suppress("UNCHECKED_CAST") private fun copyMap(map: Map<String, Any?>) = copyValue(map) as LinkedHashMap<String, Any?>
    private fun ready() { check(!held); fence.checkCurrent() }
    @Synchronized override fun create(reportId: String, wireDigest: String): NativeWireIntentSession.CaseIds {
        try {
            ready(); check(reportId !in used)
            check(validatedBindings?.get(reportId) == wireDigest)
            check(NativeWireBinding.digest(payloads.getValue(reportId)) == wireDigest)
            used.add(reportId)
            val payload = payloads.getValue(reportId)
            val session = token ?: client.login().also { require(it.isNotBlank()); token = it }
            ready()
            val contact = copyMap(payload.contact)
            contact["Token"] = session
            val contactId = client.upsertContact(session, copyMap(contact))["ContactIdInCRM"] as? String
            require(!contactId.isNullOrBlank())
            contact["ContactIdInCRM"] = contactId
            ready()
            val result = client.createCase(session, copyMap(contact), copyMap(payload.report))
            val crm = result["CaseIdInCRM"] as? String
            val web = result["WebCaseIdInCRM"] as? String
            require(!crm.isNullOrBlank() && !web.isNullOrBlank())
            return NativeWireIntentSession.CaseIds(crm, web).also { receipts[reportId] = it }
        } catch (_: Exception) { held = true; error("Native municipal create held; reconcile before continuing.") }
    }
    @Synchronized override fun attach(reportId: String, ids: NativeWireIntentSession.CaseIds, sequence: Int, jpeg: ByteArray) {
        try {
            ready(); check(receipts[reportId] == ids && sequence == (attached[reportId] ?: 0))
            attached[reportId] = sequence + 1
            client.attachPhoto(requireNotNull(token), ids.crm, ids.web, "photo-$sequence.jpg", jpeg.copyOf())
        } catch (_: Exception) { held = true; error("Native municipal attachment held; reconcile before continuing.") }
    }
}
