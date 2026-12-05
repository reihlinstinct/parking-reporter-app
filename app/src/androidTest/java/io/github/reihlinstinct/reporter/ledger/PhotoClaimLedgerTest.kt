package io.github.reihlinstinct.reporter.ledger

import android.content.Context
import androidx.room.Room
import androidx.room.testing.MigrationTestHelper
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.*
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** Synthetic rows only. Real Room/SQLite: atomic cross-report photo ownership and the v1 upgrade. */
@RunWith(AndroidJUnit4::class)
class PhotoClaimLedgerTest {
    private lateinit var db: ReportDatabase
    private val dao get() = db.reports()
    private fun h(c: Char) = c.toString().repeat(64)
    private fun report(id: String, c: Char) = ReportRecord(id, h(c), "originals/$id.jpg", 0, "{}", null)
    private fun claim(id: String, c: Char, pos: Int = 1) = PhotoClaim(h(c), id, "photo-$c", "originals/$c.jpg", pos)

    @Before fun open() {
        db = Room.inMemoryDatabaseBuilder(ApplicationProvider.getApplicationContext<Context>(), ReportDatabase::class.java).build()
    }
    @After fun close() { db.close() }

    /** Room's own migration qualification: old-version databases are created from the
     * compiler-exported schemas and the migrated schema is validated by Room against
     * the compiler-exported v3 schema. No hand-written identity hash appears here. */
    @get:Rule val migrationHelper = MigrationTestHelper(
        InstrumentationRegistry.getInstrumentation(), ReportDatabase::class.java)

    @Test fun selectionIsClaimedAtomicallyWithTheDraft(): Unit = runBlocking {
        dao.reserveChecked(report("r1", 'a'))
        dao.addPhotos("r1", 0, listOf(claim("r1", 'b'), claim("r1", 'c', 2)), "{\"v\":1}", null)
        assertEquals(listOf(h('b'), h('c')), dao.claimsFor("r1").map { it.originalSha256 })
        assertEquals(1L, dao.find("r1")!!.revision)
    }
    @Test fun duplicateAnywhereRollsBackTheWholeSelection(): Unit = runBlocking {
        dao.reserveChecked(report("r1", 'a')); dao.reserveChecked(report("r2", 'd'))
        dao.addPhotos("r2", 0, listOf(claim("r2", 'e')), "{}", null)
        for (dup in listOf('a', 'd', 'e')) {
            val before = dao.find("r1")!!
            assertThrows(Exception::class.java) { runBlocking { dao.addPhotos("r1", 0, listOf(claim("r1", 'f'), claim("r1", dup, 2)), "{\"x\":1}", null) } }
            assertEquals(before, dao.find("r1")); assertTrue(dao.claimsFor("r1").isEmpty())
        }
    }
    @Test fun staleRevisionRollsBackClaims(): Unit = runBlocking {
        dao.reserveChecked(report("r1", 'a'))
        assertThrows(Exception::class.java) { runBlocking { dao.addPhotos("r1", 5, listOf(claim("r1", 'b')), "{}", null) } }
        assertTrue(dao.claimsFor("r1").isEmpty())
    }
    @Test fun newReportCannotTakeASecondaryPhoto(): Unit = runBlocking {
        dao.reserveChecked(report("r1", 'a')); dao.addPhotos("r1", 0, listOf(claim("r1", 'b')), "{}", null)
        assertThrows(Exception::class.java) { runBlocking { dao.reserveChecked(report("r2", 'b')) } }
        assertNull(dao.find("r2"))
    }
    @Test fun racingImportsOfTheSamePhotoLeaveExactlyOneOwner(): Unit = runBlocking {
        dao.reserveChecked(report("r1", 'a')); dao.reserveChecked(report("r2", 'd'))
        val results = listOf("r1", "r2").map { id ->
            async(Dispatchers.IO) { runCatching { dao.addPhotos(id, 0, listOf(claim(id, 'z')), "{}", null) }.isSuccess }
        }.awaitAll()
        assertEquals(1, results.count { it })
        assertEquals(1, dao.allClaims().size)
    }
    @Test fun localLimitOfFivePhotosIncludingPrimaryHoldsAcrossRacingImports(): Unit = runBlocking {
        dao.reserveChecked(report("r1", 'a'))
        val letters = "bcdef1"
        val results = letters.mapIndexed { i, c ->
            async(Dispatchers.IO) { runCatching { dao.addPhotos("r1", 0, listOf(claim("r1", c, i + 1)), "{}", null) }.isSuccess }
        }.awaitAll()
        assertEquals(1, results.count { it }) // revision check lets exactly one writer win
        dao.addPhotos("r1", 1, listOf(claim("r1", 'h'), claim("r1", 'i', 2), claim("r1", 'j', 3)), "{}", null)
        assertEquals(5, 1 + dao.claimsFor("r1").size)
        assertThrows(Exception::class.java) { runBlocking { dao.addPhotos("r1", 2, listOf(claim("r1", 'k'), claim("r1", 'l', 2)), "{}", null) } }
        assertEquals(5, 1 + dao.claimsFor("r1").size)
    }
    @Test fun removeReleasesOwnershipAndAllowsReuse(): Unit = runBlocking {
        dao.reserveChecked(report("r1", 'a')); dao.addPhotos("r1", 0, listOf(claim("r1", 'b')), "{}", null)
        dao.removePhoto("r1", 1, h('b'), "{}", null)
        assertTrue(dao.claimsFor("r1").isEmpty())
        dao.addPhotos("r1", 2, listOf(claim("r1", 'b')), "{}", null)
        assertThrows(Exception::class.java) { runBlocking { dao.removePhoto("r2", 0, h('b'), "{}", null) } }
    }
    @Test fun explicitReusableDraftPreservesAllEvidenceAliases(): Unit = runBlocking {
        dao.reserveChecked(report("r1", 'a'))
        dao.reserveReusableDraft(report("r2", 'a'))
        assertEquals(listOf("r1", "r2"), dao.primaryAliases(h('a')).map { it.stableId })
        assertThrows(Exception::class.java) { runBlocking { dao.reserveChecked(report("r3", 'a')) } }
        assertEquals(2, dao.all().size)
    }
    @Test fun version2MigrationPreservesPrimarySecondaryDraftAndReceiptAdjacentData() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.deleteDatabase("aliases-v2-upgrade.db")
        migrationHelper.createDatabase("aliases-v2-upgrade.db", 2).apply {
            execSQL("INSERT INTO reports VALUES('legacy','${h('a')}','originals/legacy.jpg',7,'exact-old-draft','reviewed-digest')")
            execSQL("INSERT INTO photo_claims VALUES('${h('b')}','legacy','photo-b','originals/b.jpg',1)")
            close()
        }
        migrationHelper.runMigrationsAndValidate("aliases-v2-upgrade.db", 3, true, ReportDatabase.MIGRATION_2_3)
        val upgraded = ReportDatabase.open(context, "aliases-v2-upgrade.db")
        try {
            runBlocking {
                assertEquals(ReportRecord("legacy", h('a'), "originals/legacy.jpg", 7,
                    "exact-old-draft", "reviewed-digest"), upgraded.reports().find("legacy"))
                assertEquals(listOf(claim("legacy", 'b')), upgraded.reports().secondaryAliases(h('b')))
                upgraded.reports().reserveReusableDraft(report("new", 'a'))
                assertEquals(2, upgraded.reports().primaryAliases(h('a')).size)
                assertEquals(7L, upgraded.reports().find("legacy")!!.revision)
            }
        } finally { upgraded.close(); context.deleteDatabase("aliases-v2-upgrade.db") }
    }
    @Test fun version1DatabaseUpgradesAndKeepsLegacyRows() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.deleteDatabase("claims-upgrade.db")
        migrationHelper.createDatabase("claims-upgrade.db", 1).apply {
            execSQL("INSERT INTO reports VALUES('legacy','${h('a')}','originals/legacy.jpg',3,'{}',NULL)")
            close()
        }
        migrationHelper.runMigrationsAndValidate("claims-upgrade.db", 3, true,
            ReportDatabase.MIGRATION_1_2, ReportDatabase.MIGRATION_2_3)
        val upgraded = ReportDatabase.open(context, "claims-upgrade.db")
        try {
            runBlocking {
                assertEquals(3L, upgraded.reports().find("legacy")!!.revision)
                upgraded.reports().addPhotos("legacy", 3, listOf(claim("legacy", 'b')), "{}", null)
                assertThrows(Exception::class.java) { runBlocking { upgraded.reports().addPhotos("legacy", 4, listOf(claim("legacy", 'a')), "{}", null) } }
            }
        } finally { upgraded.close(); context.deleteDatabase("claims-upgrade.db") }
    }
}
