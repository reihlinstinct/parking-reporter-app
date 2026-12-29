package io.github.reihlinstinct.reporter.municipal

import java.security.MessageDigest

/** Inactive protocol model. No network, credentials, production factory or municipal writes.
 * A future adapter must durably CAS every request before returning its exact acknowledgment.
 * A lost acknowledgment is a hold, never permission to repeat a municipal effect.
 */
class NativeWireIntentSession(registrations: List<Registration>, private val persist: (Request) -> Ack) {
    data class Registration(val batchId: String, val reportId: String, val reviewedDigest: String,
        val issueIdentity: String, val originalSha256: String, val outgoingSha256: List<String>,
        val wireVersion: Int, val wireDigest: String)
    data class CaseIds(val crm: String, val web: String)
    data class Request(val registration: Registration, val digest: String, val operation: String,
        val sequence: Int, val outgoingSha256: String?, val caseIds: CaseIds?, val previousRevision: String?)
    data class Ack(val request: Request, val revision: String)
    class Held : IllegalStateException("Native batch journal held; reconcile before any further write.")
    private enum class Phase { NEW, RESERVED, CREATING, CREATED, ATTACHING, COMPLETE }
    private data class State(val registration: Registration, val digest: String,
        var phase: Phase = Phase.NEW, var revision: String? = null,
        var caseIds: CaseIds? = null, var nextPhoto: Int = 0)
    private val sha = Regex("[0-9a-f]{64}")
    private val id = Regex("[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
    private val uuid = Regex("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
    private val zeroUuid = "00000000-0000-0000-0000-000000000000"
    private var held = false
    private var inPersistence = false
    private var reserved = false
    private var active = 0
    private val states: List<State>
    // Revisions are opaque CAS tokens. Reuse across writes is not an acknowledgment.
    private val seenRevisions = mutableSetOf<String>()

    init {
        require(registrations.isNotEmpty() && registrations.size <= 50)
        val frozen = registrations.map { it.copy(outgoingSha256 = it.outgoingSha256.toList()) }
        require(frozen.map { it.batchId }.distinct().size == 1)
        require(frozen.map { it.reportId }.distinct().size == frozen.size)
        require(frozen.map { it.issueIdentity }.distinct().size == frozen.size)
        frozen.forEach {
            require(it.wireVersion == 1 && sha.matches(it.wireDigest))
            require(id.matches(it.batchId) && id.matches(it.reportId))
            require(sha.matches(it.reviewedDigest) && sha.matches(it.issueIdentity) && sha.matches(it.originalSha256))
            require(it.outgoingSha256.size in 1..5 && it.outgoingSha256.all(sha::matches))
        }
        states = frozen.map { State(it, digest(it)) }
    }

    private fun digest(r: Registration) = registrationDigest(r)
    companion object {
    fun registrationDigest(r: Registration): String {
        require(r.wireVersion == 1 && r.wireDigest.matches(Regex("[0-9a-f]{64}")))
        // Length-prefixed UTF-8 fields avoid delimiter ambiguity. Order is significant.
        val bytes = java.io.ByteArrayOutputStream()
        java.io.DataOutputStream(bytes).use { out ->
            val fields = listOf("native-wire-registration-v2", r.batchId, r.reportId,
                r.reviewedDigest, r.issueIdentity, r.originalSha256, r.wireVersion.toString(), r.wireDigest) + r.outgoingSha256
            out.writeInt(fields.size)
            fields.forEach { field -> val value = field.toByteArray(Charsets.UTF_8); out.writeInt(value.size); out.write(value) }
        }
        return MessageDigest.getInstance("SHA-256").digest(bytes.toByteArray()).joinToString("") { "%02x".format(it) }
    }
    }
    private fun hold(): Nothing { held = true; throw Held() }
    private fun check(value: Boolean) { if (held || inPersistence || !value) hold() }
    private fun current(reportId: String): State {
        check(reserved && active < states.size)
        return states[active].also { check(it.registration.reportId == reportId) }
    }
    private fun persist(s: State, op: String, sequence: Int = 0, photo: String? = null, ids: CaseIds? = s.caseIds) {
        check(true)
        // The port receives its own copy. Mutable-list casts cannot change our frozen registration.
        val request = Request(s.registration.copy(outgoingSha256 = s.registration.outgoingSha256.toList()),
            s.digest, op, sequence, photo, ids, s.revision)
        val expected = request.copy(registration = request.registration.copy(outgoingSha256 = request.registration.outgoingSha256.toList()))
        inPersistence = true
        val ack = try { persist(request) } catch (_: Exception) { hold() } finally { inPersistence = false }
        check(ack.request == expected && ack.revision.matches(Regex("[0-9a-f]{40}")) &&
            ack.revision != s.revision && ack.revision !in seenRevisions)
        seenRevisions.add(ack.revision)
        s.revision = ack.revision
    }

    /** Reserve every logical issue before allowing the first contact/create boundary. */
    @Synchronized fun reserveAll() {
        check(!reserved && states.all { it.phase == Phase.NEW })
        states.forEach { persist(it, "reserve"); it.phase = Phase.RESERVED }
        reserved = true
    }
    /** Caller re-reads reviewed bytes, not a digest supplied by an external acknowledgment. */
    @Synchronized fun beginCreate(reportId: String, reviewedDigest: String, original: String, outgoing: List<String>) {
        val s = current(reportId)
        check(s.phase == Phase.RESERVED && reviewedDigest == s.registration.reviewedDigest &&
            original == s.registration.originalSha256 && outgoing == s.registration.outgoingSha256)
        persist(s, "create-intent"); s.phase = Phase.CREATING
    }
    /** Called only with the real returned receipt, before any attachment is allowed. */
    @Synchronized fun created(reportId: String, ids: CaseIds) {
        val s = current(reportId)
        // Either identifier may be an all-zero placeholder, never a unique case identity.
        // At least one identifier must be usable. Any reused usable identifier holds across reports,
        // including a duplicate placed in the other identifier slot.
        check(s.phase == Phase.CREATING && uuid.matches(ids.crm) && uuid.matches(ids.web) &&
            (ids.crm != zeroUuid || ids.web != zeroUuid))
        val usable = listOf(ids.crm, ids.web).filter { it != zeroUuid }.toSet()
        val previous = states.filter { it !== s }.mapNotNull { it.caseIds }
            .flatMap { listOf(it.crm, it.web) }.filter { it != zeroUuid }.toSet()
        check(usable.intersect(previous).isEmpty())
        // Retain receipt in memory even if durable acknowledgment is lost. Session then holds.
        s.caseIds = ids
        persist(s, "create-result", ids = ids); s.phase = Phase.CREATED
    }
    @Synchronized fun beginAttach(reportId: String, ids: CaseIds, sequence: Int, outgoing: String) {
        val s = current(reportId)
        check(s.phase == Phase.CREATED && ids == s.caseIds && sequence == s.nextPhoto &&
            sequence in s.registration.outgoingSha256.indices && outgoing == s.registration.outgoingSha256[sequence])
        persist(s, "attach-intent", sequence, outgoing, ids); s.phase = Phase.ATTACHING
    }
    @Synchronized fun attached(reportId: String, sequence: Int) {
        val s = current(reportId)
        check(s.phase == Phase.ATTACHING && sequence == s.nextPhoto)
        persist(s, "attach-result", sequence, s.registration.outgoingSha256[sequence])
        s.nextPhoto++
        s.phase = if (s.nextPhoto == s.registration.outgoingSha256.size) Phase.COMPLETE else Phase.CREATED
        if (s.phase == Phase.COMPLETE) active++
    }
    /** Any municipal uncertainty holds the entire batch. No resume API exists in this model. */
    @Synchronized fun uncertain(): Nothing = hold()
    @Synchronized fun acceptedReceipts(): Map<String, CaseIds> = states.mapNotNull { s ->
        s.caseIds?.let { s.registration.reportId to it }
    }.toMap()
}
