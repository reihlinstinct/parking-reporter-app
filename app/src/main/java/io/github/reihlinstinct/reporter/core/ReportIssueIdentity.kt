package io.github.reihlinstinct.reporter.core

import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/** Inactive shared identity policy. Does not authorize sending or replace durable legacy holds. */
object ReportIssueIdentity {
    private val hash = Regex("[a-f0-9]{64}")
    private val opaque = Regex("[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
    enum class Kind { VEHICLE, NONVEHICLE }
    data class ReuseWarning(val originalSha256: String, val issueIdentity: String,
        val manifestSha256: String, val evidenceSnapshot: String) {
        init { require(listOf(originalSha256, issueIdentity, manifestSha256, evidenceSnapshot).all { hash.matches(it) }) }
        val code: String get() = "REUSED_PHOTO"
    }
    data class Admission(val mayReserve: Boolean, val warning: ReuseWarning?)

    /** Regular vehicles retain exact existing helper HMAC domain and canonical JSON bytes. */
    fun identity(originalSha256: String, keyId: String, seed: ByteArray, kind: Kind,
        category: String, realPlate: String? = null, issueId: String? = null): String {
        require(hash.matches(originalSha256))
        require(Regex("[A-Za-z0-9][A-Za-z0-9_.-]{0,63}").matches(keyId) && seed.size >= 16)
        require(Regex("[1-9][0-9]{0,9}").matches(category))
        val parking = category in setOf("1144", "1145")
        val canonical = if (kind == Kind.VEHICLE) {
            require(parking && issueId == null && realPlate != null &&
                Regex("[0-9]{7,8}|[0-9]{2}-[0-9]{3}-[0-9]{2}|[0-9]{3}-[0-9]{2}-[0-9]{3}").matches(realPlate))
            val plate = realPlate.replace("-", "")
            "{\"domain\":\"parking-report/photo-vehicle/v1\",\"key_id\":\"$keyId\",\"photo_sha256\":\"$originalSha256\",\"plate\":\"$plate\"}"
        } else {
            require(!parking && realPlate == null && issueId != null && opaque.matches(issueId))
            "{\"domain\":\"parking-report/photo-issue/v1\",\"issue\":\"$issueId\",\"key_id\":\"$keyId\",\"photo_sha256\":\"$originalSha256\"}"
        }
        return Mac.getInstance("HmacSHA256").run {
            init(SecretKeySpec(seed, "HmacSHA256")); doFinal(canonical.toByteArray(Charsets.UTF_8))
        }.joinToString("") { "%02x".format(it) }
    }

    /** Acknowledgment binds conscious evidence reuse. It never overrides a same-issue effect hold. */
    fun admit(kind: Kind, originalSha256: String, identity: String, manifestSha256: String,
        evidenceSnapshot: String, evidenceReused: Boolean, sameIssueHeld: Boolean,
        acknowledgment: ReuseWarning? = null): Admission {
        check(!sameIssueHeld) { "same issue held; reconcile without replay" }
        val warning = ReuseWarning(originalSha256, identity, manifestSha256, evidenceSnapshot)
        if (kind == Kind.NONVEHICLE && evidenceReused) return Admission(acknowledgment == warning, warning)
        require(acknowledgment == null)
        return Admission(true, null)
    }
}
