package io.github.reihlinstinct.reporter.municipal

import org.junit.Assert.assertEquals
import org.junit.Assert.fail
import org.junit.Test

class VerifiedStreetAliasTest {
    private val full = "הרב חיים ברלין"
    private val short = "הרב ברלין"
    private fun directory(pointName: String, extraStreets: String = "", extraPoint: String = ""): StreetDirectory =
        StreetDirectory.load("""{"version":1,"streets":[{"StreetCode":"7001","StreetName":"$full"}$extraStreets],"addresses":[[31.78,35.22,"42","$pointName"]$extraPoint]}""")
    private fun refused(block: () -> Unit) {
        try { block(); fail("ambiguous or unsupported alias must stay refused") }
        catch (_: MunicipalInputException) { }
    }
    @Test fun verifiedShortAndFullNamesResolveTheSameSyntheticHouse() {
        for (pointName in listOf(short, full)) {
            val d = directory(pointName)
            assertEquals(d.findConfirmedAddress(full, "42"), d.findConfirmedAddress(short, "42"))
            assertEquals("7001", d.resolve(full, "42", null).streetCode)
        }
    }
    @Test fun existingOfficialShortNameCannotBeRebound() {
        val d = directory(short, extraStreets = """,{"StreetCode":"7002","StreetName":"$short"}""")
        refused { d.findConfirmedAddress(full, "42") }
        assertEquals("7002", d.resolve(short, "42", null).streetCode)
    }
    @Test fun duplicateCanonicalNameCannotGainAnAlias() {
        val d = directory(short, extraStreets = """,{"StreetCode":"7002","StreetName":"$full"}""")
        refused { d.findConfirmedAddress(short, "42") }
        refused { d.findConfirmedAddress(full, "42") }
    }
    @Test fun aliasDoesNotRelaxMultipleLocationRefusal() {
        val d = directory(short, extraPoint = """,[31.79,35.23,"42","$short"]""")
        refused { d.findConfirmedAddress(full, "42") }
    }
    @Test fun unverifiedGivenNameAbbreviationIsNotAnAlias() {
        refused { directory("הרב ח ברלין").findConfirmedAddress(full, "42") }
    }
}
