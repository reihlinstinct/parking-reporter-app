package io.github.reihlinstinct.reporter.municipal

import java.text.Normalizer

/** A pinned index carries all aliases, so partial point downloads cannot hide name ambiguity. */
class AddressShardIndex(json: String) {
    @Suppress("UNCHECKED_CAST")
    private val root = PythonJson.loads(json) as Map<String, Any?>
    private val indexSha256 = java.security.MessageDigest.getInstance("SHA-256")
        .digest(json.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }
    @Suppress("UNCHECKED_CAST")
    val streets = root["streets"] as List<Any?>
    data class Shard(val id: String, val sha256: String, val bbox: List<Double>?, val codes: Set<String>)
    @Suppress("UNCHECKED_CAST")
    val shards: List<Shard> = (root["regions"] as List<Map<String, Any?>>).map { row ->
        val id = row["id"] as String
        val hash = row["sha256"] as String
        require(id.matches(Regex("[a-z0-9-]+")) && hash.matches(Regex("[a-f0-9]{64}")))
        val bbox = (row["bbox"] as? List<Number>)?.map { it.toDouble() }
        if (bbox != null) require(bbox.size == 4 && bbox.all { it.isFinite() } &&
            bbox[0] <= bbox[2] && bbox[1] <= bbox[3])
        Shard(id, hash, bbox, (row["streetCodes"] as List<String>).toSet())
    }
    init {
        require(root["version"] == 1L && shards.isNotEmpty() && shards.size <= 1024)
        require(shards.map { it.id }.distinct().size == shards.size)
        require(streets.size <= 10000)
    }

    @Suppress("UNCHECKED_CAST")
    fun forStreets(names: List<String>): Set<String> {
        val codes = names.map { wanted ->
            val matching = streets.map { it as Map<String, Any?> }.filter { row ->
                val aliases = listOfNotNull(row["StreetName"] as? String, row["StreetArabicName"] as? String) +
                    ((row["aliases"] as? List<*>)?.filterIsInstance<String>() ?: emptyList())
                aliases.any { normalize(it) == normalize(wanted) }
            }.map { it["StreetCode"].toString() }.toSet()
            require(matching.size == 1) { "Street has no unique address-data match" }
            matching.single()
        }.toSet()
        // This immutable index predates the verified street-name binding. Its point rows
        // are present but their two regions omit this code. Only the exact reviewed index
        // bytes may use this supplement; normal per-file hash checks still apply.
        val supplemental = if (indexSha256 == "3d56c9386db6d48d655ce72141bc224da1233f6ba90374ba7f2471f084ef5dd8" && "823" in codes)
            setOf("cbs-30001223", "cbs-30001444") else emptySet()
        val selected = shards.filter { it.codes.any { code -> code in codes } }.map { it.id }.toSet() + supplemental
        require(selected.isNotEmpty()) { "Street has no address data" }
        return selected
    }

    /** Submission needs every contributing street shard, not just prior GPS candidates. */
    @Suppress("UNCHECKED_CAST")
    fun loadForStreets(names: List<String>, document: (String) -> Map<String, Any?>): StreetDirectory {
        val rows = forStreets(names).sorted().flatMap { document(it)["addresses"] as List<Any?> }.distinct()
        return StreetDirectory.loadRows(streets, rows.asSequence())
    }

    /** Only candidates, never a claim of point-in-polygon membership. Full geometry is in each shard. */
    fun candidates(latitude: Double, longitude: Double): Set<String> {
        require(latitude.isFinite() && latitude in -90.0..90.0)
        require(longitude.isFinite() && longitude in -180.0..180.0)
        // Conservative halo exceeds resolver150m neighbor radius throughout Jerusalem.
        return shards.filter { shard -> shard.bbox?.let { b ->
            longitude >= b[0] - 0.003 && longitude <= b[2] + 0.003 &&
                latitude >= b[1] - 0.003 && latitude <= b[3] + 0.003
        } ?: false }.map { it.id }.toSet()
    }

    private val suggestionDirectory by lazy { StreetDirectory.loadRows(streets, emptySequence()) }

    /** Index-only, bounded, no point download and no exact address confirmation. */
    fun suggestStreets(query: String, limit: Int = 5) = suggestionDirectory.suggestStreets(query, limit)

    /** Production GPS orchestration: outside rows may disambiguate, never establish coverage. */
    @Suppress("UNCHECKED_CAST")
    fun loadForLocation(latitude: Double, longitude: Double,
        document: (String) -> Map<String, Any?>): StreetDirectory {
        val ids = candidates(latitude, longitude)
        require(ids.isNotEmpty()) { "Location has no address-data region" }
        val documents = ids.associateWith(document)
        val regions = documents.map { (id, root) ->
            val polygons = (root["polygons"] as List<List<List<List<Number>>>>).map { polygon -> polygon.map { ring ->
                ring.map { point -> require(point.size == 2); AddressPolygons.Point(point[0].toDouble(), point[1].toDouble()) }
            } }
            AddressPolygons.Region(id, polygons)
        }
        require(AddressPolygons.select(regions, latitude, longitude).isNotEmpty()) {
            "Location outside CBS2022 coverage; supply a manual address"
        }
        // Null-bbox rows are the pinned outside-coverage shard, not a polygon.
        // Its points must compete with near-edge points to avoid false uniqueness.
        val ambiguityDocuments = shards.filter { it.bbox == null }.map { document(it.id) }
        val rows = (documents.values + ambiguityDocuments).flatMap { it["addresses"] as List<Any?> }.distinct()
        return StreetDirectory.loadRows(streets, rows.asSequence())
    }

    private fun normalize(text: String): String {
        val finals = mapOf('ך' to 'כ', 'ם' to 'מ', 'ן' to 'נ', 'ף' to 'פ', 'ץ' to 'צ')
        return Normalizer.normalize(text, Normalizer.Form.NFKC).map { finals[it] ?: it }
            .filter { it.isLetterOrDigit() }.joinToString("")
    }
}
