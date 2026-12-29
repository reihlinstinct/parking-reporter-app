package io.github.reihlinstinct.reporter.ledger

import io.github.reihlinstinct.reporter.core.Evidence
import io.github.reihlinstinct.reporter.core.ExtraPhoto
import io.github.reihlinstinct.reporter.core.ReviewDraft
import org.json.JSONArray
import org.json.JSONObject

/** No reporter profile or credentials belong in the ledger. */
object DraftCodec {
    fun encode(d: ReviewDraft): String = JSONObject().apply {
        d.nonparkingIssueId?.let { put("nonparkingIssueId", it) }
        d.reuseAcknowledgment?.let { a -> put("reuseAcknowledgment", JSONObject().apply {
            put("originalSha256", a.originalSha256); put("issueIdentity", a.issueIdentity)
            put("manifestSha256", a.manifestSha256); put("evidenceSnapshot", a.evidenceSnapshot)
        }) }
        put("id", d.evidence.stableId); put("hash", d.evidence.originalSha256)
        put("originalTime", d.evidence.capturedAtIso); put("originalLat", d.evidence.latitude); put("originalLon", d.evidence.longitude)
        put("plateRequired", d.plateRequired); put("time", d.confirmedTime); put("lat", d.confirmedLatitude); put("lon", d.confirmedLongitude)
        put("plate", d.plate); put("address", d.address); put("subject", d.subject); put("text", d.exactHebrewText)
        // Absent when unknown: legacy rows keep their exact shape and never inherit a language.
        if (d.descriptionLanguage != null) put("descriptionLanguage", d.descriptionLanguage)
        if (d.plateClass != io.github.reihlinstinct.reporter.core.PlateClass.REGULAR) put("plateClass", d.plateClass.code)
        put("unresolved", JSONArray(d.unresolved.sorted()))
        // Draft-only unfinished lookup inputs. Never substitute for approved address.
        if (d.extraPhotos.isNotEmpty()) put("photos", JSONArray(d.extraPhotos.map { x -> JSONObject().apply {
            put("id", x.evidence.stableId); put("hash", x.evidence.originalSha256); put("path", x.relativePath)
            put("time", x.evidence.capturedAtIso); put("lat", x.evidence.latitude); put("lon", x.evidence.longitude)
        } }))
        put("pendingStreet", d.pendingStreet); put("pendingHouse", d.pendingHouse); put("pendingCross", d.pendingCross)
    }.toString()
    fun decode(value: String): ReviewDraft {
        val j = JSONObject(value)
        fun text(k: String): String? = if (j.has(k) && !j.isNull(k)) j.getString(k) else null
        fun number(k: String): Double? = if (j.has(k) && !j.isNull(k)) j.getDouble(k) else null
        val questions = j.getJSONArray("unresolved")
        return ReviewDraft(Evidence(j.getString("id"), j.getString("hash"), text("originalTime"), number("originalLat"), number("originalLon")),
            j.getString("plate"), j.getString("address"), j.getString("subject"), j.getString("text"),
            (0 until questions.length()).map { questions.getString(it) }.toSet(),
            confirmedTime = text("time"), confirmedLatitude = number("lat"), confirmedLongitude = number("lon"), plateRequired = if (j.has("plateRequired") && !j.isNull("plateRequired")) j.getBoolean("plateRequired") else null,
            plateClass = io.github.reihlinstinct.reporter.core.PlateClass.fromCode(text("plateClass")),
            pendingStreet = text("pendingStreet").orEmpty(), pendingHouse = text("pendingHouse").orEmpty(),
            pendingCross = text("pendingCross").orEmpty(), descriptionLanguage = text("descriptionLanguage"),
            nonparkingIssueId = text("nonparkingIssueId"),
            reuseAcknowledgment = if (j.has("reuseAcknowledgment") && !j.isNull("reuseAcknowledgment"))
                j.getJSONObject("reuseAcknowledgment").let { a -> io.github.reihlinstinct.reporter.core.ReportIssueIdentity.ReuseWarning(
                    a.getString("originalSha256"), a.getString("issueIdentity"),
                    a.getString("manifestSha256"), a.getString("evidenceSnapshot")) } else null,
            extraPhotos = if (j.has("photos") && !j.isNull("photos")) j.getJSONArray("photos").let { a ->
                (0 until a.length()).map { i -> a.getJSONObject(i).let { x ->
                    fun xt(k: String): String? = if (x.has(k) && !x.isNull(k)) x.getString(k) else null
                    fun xn(k: String): Double? = if (x.has(k) && !x.isNull(k)) x.getDouble(k) else null
                    ExtraPhoto(Evidence(x.getString("id"), x.getString("hash"), xt("time"), xn("lat"), xn("lon")), x.getString("path"))
                } }
            } else emptyList())
    }
}
