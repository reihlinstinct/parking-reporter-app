package io.github.reihlinstinct.reporter.municipal

import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith

/** Proves that the installed app can read the same bundled alias data as JVM tests. */
@RunWith(AndroidJUnit4::class)
class VerifiedStreetAliasResourceTest {
    @Test
    fun installedAppLoadsVerifiedAliasData() {
        val full = "הרב חיים ברלין"
        val short = "הרב ברלין"
        val directory = StreetDirectory.load(
            """{"version":1,"streets":[{"StreetCode":"7001","StreetName":"$full"}],"addresses":[[31.78,35.22,"42","$short"]]}""",
        )
        assertEquals(
            directory.findConfirmedAddress(full, "42"),
            directory.findConfirmedAddress(short, "42"),
        )
        assertEquals("7001", directory.resolve(full, "42", null).streetCode)
    }
}
