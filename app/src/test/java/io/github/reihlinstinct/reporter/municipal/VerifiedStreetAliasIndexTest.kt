package io.github.reihlinstinct.reporter.municipal

import java.io.File
import org.junit.Assert.*
import org.junit.Test

/** Indexed production selection with synthetic house/point data, never a real report. */
class VerifiedStreetAliasIndexTest {
    private val full = "הרב חיים ברלין"
    private val short = "הרב ברלין"
    private val regions = setOf("cbs-30001223", "cbs-30001444")
    private val raw by lazy {
        listOf(File("src/main/assets/address-index.json"), File("app/src/main/assets/address-index.json"))
            .first { it.isFile }.readText(Charsets.UTF_8)
    }
    @Test fun canonicalSelectionIncludesEveryPinnedAliasRegion() {
        assertEquals(regions, AddressShardIndex(raw).forStreets(listOf(full)))
    }
    @Test fun indexedProductionLoaderResolvesCanonicalSyntheticHouse() {
        val loaded = mutableSetOf<String>()
        val directory = AddressShardIndex(raw).loadForStreets(listOf(full)) { id ->
            loaded.add(id)
            mapOf("version" to 1L, "addresses" to listOf(listOf(31.78, 35.22, "42", short)))
        }
        assertEquals(regions, loaded)
        assertEquals(full + " 42", directory.findConfirmedAddress(full, "42").address)
    }
    @Test fun differentIndexBytesCannotUseTheReviewedRegionSupplement() {
        assertThrows(IllegalArgumentException::class.java) {
            AddressShardIndex(raw + "\n").forStreets(listOf(full))
        }
    }
    @Test fun abbreviatedManualInputIsNotClaimedAsAnIndexedEntryPoint() {
        assertThrows(IllegalArgumentException::class.java) {
            AddressShardIndex(raw).forStreets(listOf(short))
        }
    }
    @Test fun allPinnedPointRegionsMatchTheReviewedSupplement() {
        val index = AddressShardIndex(raw)
        val root = listOf(File("tools/address-lookup/data/v1"), File("../tools/address-lookup/data/v1"))
            .first { it.isDirectory }
        val actual = index.shards.filter { shard ->
            val bytes = File(root, shard.id + ".json").readBytes()
            assertEquals(shard.sha256, java.security.MessageDigest.getInstance("SHA-256")
                .digest(bytes).joinToString("") { "%02x".format(it) })
            val document = PythonJson.loads(bytes.toString(Charsets.UTF_8)) as Map<*, *>
            (document["addresses"] as List<*>).any { row -> (row as List<*>)[3] in setOf(short, full) }
        }.map { it.id }.toSet()
        assertEquals(regions, actual)
    }
}
