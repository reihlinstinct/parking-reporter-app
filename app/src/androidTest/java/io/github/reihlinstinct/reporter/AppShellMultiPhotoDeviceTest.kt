package io.github.reihlinstinct.reporter

import android.net.Uri
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.ComposeTimeoutException
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.platform.app.InstrumentationRegistry
import io.github.reihlinstinct.reporter.ledger.ReportDatabase
import io.github.reihlinstinct.reporter.municipal.StreetDirectory
import io.github.reihlinstinct.reporter.security.ReporterSettings
import io.github.reihlinstinct.reporter.ui.AppShell
import io.github.reihlinstinct.reporter.ui.theme.AppTheme
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test

/**
 * Same-case multi-photo on the REAL AppShell: gallery append, camera append,
 * remove, reopen, limit, duplicate, cancel and a stale picker result - all
 * through the real review UI, the real add/remove wiring and the real
 * photo-claim ledger. No network, no municipal client, no real photos.
 *
 * Only two system surfaces are replaced, through AppShell test seams, because
 * an instrumented test cannot drive them: the system photo picker (the test
 * delivers the same result the picker would, through the same recipient-bound
 * result path) and the CameraX capture surface (a synthetic shutter/cancel in
 * place of CaptureScreen; the append, permission, claim and temp-delete
 * wiring around it is the shell's own). Picker Activity recreation is NOT tested;
 * pending recipient persistence needs separate qualification. CameraAppendE2eTest still owns the
 * real-camera run on devices that have one; these tests never skip for a
 * missing camera.
 *
 * Every fixture photo comes from a PER-RUN provider path (/u/<run-id>/...),
 * whose bytes are derived from the path itself: no other run or test class
 * can hold a row or claim for them, so a pre-existing ledger entry fails
 * loudly instead of skipping, and cleanup removes exactly the rows, claims
 * and files these fixtures created - including a second report's - whatever
 * step failed.
 */
class AppShellMultiPhotoDeviceTest {
    @get:Rule val compose = createComposeRule()

    private val context get() = InstrumentationRegistry.getInstrumentation().targetContext

    // JUnit creates a fresh test instance per method, so each test owns a fresh run id.
    private val runId = UUID.randomUUID().toString()
    private fun fixture(name: String) = Uri.parse("content://il.sidewalks.reporter.testshare/u/$runId/$name.jpg")

    private val primaryUri get() = fixture("primary")
    private val secondUri get() = fixture("second")
    private val redUri get() = fixture("red")
    private val greenUri get() = fixture("green")
    private val yellowUri get() = fixture("yellow")
    private val magentaUri get() = fixture("magenta")
    private val cyanUri get() = fixture("cyan")

    /** The result callback the shell hands the picker seam at the tap; the test fires it explicitly. */
    private var pickDelivery: ((List<Uri>) -> Unit)? = null
    /** The temp file the synthetic shutter wrote, so the test can watch the shell claim then delete it. */
    private var cameraFile: File? = null
    private val cameraRequestObserved = AtomicBoolean()
    private val captureFixtureComposed = AtomicBoolean()

    @Before fun resetLocale() {
        seedSyntheticCityTopics()
        io.github.reihlinstinct.reporter.i18n.UiPrefsLanguageStore.of(context)
            .set(io.github.reihlinstinct.reporter.i18n.AppCatalog.defaultCode(context))
    }

    private fun hashOf(uri: Uri): String =
        MessageDigest.getInstance("SHA-256")
            .digest(requireNotNull(context.contentResolver.openInputStream(uri)).use { it.readBytes() })
            .joinToString("") { "%02x".format(it) }

    /**
     * Distinct picks need distinct bytes: asserts every fixture this test uses hashes
     * differently, and fails loudly if any pre-existing row or claim already owns one
     * (unique per-run paths make that a real bug, never a skip).
     */
    private fun assertFixturesFreshAndDistinct(uris: List<Uri>) {
        val hashes = uris.map { hashOf(it) }
        assertEquals("synthetic fixtures must hash distinctly", hashes.size, hashes.toSet().size)
        val db = ReportDatabase.open(context, "report-ledger.db")
        try {
            for (hash in hashes) {
                assertEquals("fresh fixture already has a report", null, runBlocking { db.reports().findPhoto(hash) })
                assertEquals("fresh fixture already claimed", null, runBlocking { db.reports().findClaim(hash) })
            }
        } finally {
            db.close()
        }
    }

    /** Remove only the rows, claims and files created from this test's own fixture photos. */
    private fun cleanOwnedState(vararg uris: Uri) {
        for (uri in uris) {
            val hash = hashOf(uri)
            val db = ReportDatabase.open(context, "report-ledger.db")
            try {
                val record = runBlocking { db.reports().findPhoto(hash) } ?: continue
                runBlocking { db.reports().claimsFor(record.stableId) }
                    .forEach { File(context.noBackupFilesDir, it.originalRelativePath).delete() }
                db.openHelper.writableDatabase.execSQL("DELETE FROM photo_claims WHERE stableId = ?", arrayOf(record.stableId))
                db.openHelper.writableDatabase.execSQL("DELETE FROM reports WHERE stableId = ? AND originalSha256 = ?",
                    arrayOf(record.stableId, hash))
                File(context.noBackupFilesDir, record.originalRelativePath).delete()
                File(context.noBackupFilesDir, "submissions/${record.stableId}.json").delete()
            } finally {
                db.close()
            }
        }
        // A shutter temp the shell never claimed (early failure) is ours too.
        cameraFile?.delete()
        cameraFile = null
        // Ask the test-APK provider to delete from its OWN cache, not the app cache.
        // primary is always materialized by assertFixturesFreshAndDistinct.
        for (name in listOf("primary", "second", "red", "green", "yellow", "magenta", "cyan", "camera")) {
            val deleted = context.contentResolver.delete(fixture(name), null, null)
            if (name == "primary") assertEquals("owned primary fixture must be removed", 1, deleted)
            else assertTrue("unexpected fixture cleanup count", deleted in 0..2)
            assertEquals("owned provider cleanup must be idempotent", 0,
                context.contentResolver.delete(fixture(name), null, null))
        }
    }

    /** Synthetic directory injected in memory; never edits an installed file. */
    private fun syntheticStreetDirectory(): StreetDirectory = StreetDirectory.load(
        """{"version":1,"streets":[{"StreetCode":"900001","StreetName":"רחוב בדיקה"}],"addresses":[[31.77,35.2137,"1","רחוב בדיקה"]]}""")

    private fun launchApp(entryUri: Uri = primaryUri): MutableState<EntrySignal> {
        pickDelivery = null
        cameraFile = null
        cameraRequestObserved.set(false)
        captureFixtureComposed.set(false)
        // Completed-onboarding settings: null settings land on the first-run screen,
        // which defers the shared-photo entry and the review never appears.
        val settings = ReporterSettings(
            firstName = "ישראל", lastName = "ישראלי", phone = "123",
            idNumber = "000000018", email = "synthetic@example.invalid",
            municipalSubscriptionKey = "synthetic-key",
            municipalUsername = "synthetic-user", municipalPassword = "synthetic-pass")
        val signal = mutableStateOf(EntrySignal(1, EntryIntents.Request.SharedPhoto(entryUri.toString())))
        compose.setContent {
            AppTheme {
                AppShell(authenticate = { _, _, action -> action() }, requestCamera = { resume ->
                    cameraRequestObserved.set(true)
                    resume()
                },
                    readSettings = { settings }, saveSettings = {}, entry = signal,
                    streetDirectoryLoader = { syntheticStreetDirectory() },
                    pickAdditionalPhotos = { deliver -> pickDelivery = deliver },
                    captureScreen = { onCaptured, onCancel -> SyntheticCaptureScreen(onCaptured, onCancel) })
            }
        }
        return signal
    }

    /** Replaces only the CameraX surface; writes a real JPEG the shell then imports through its own path. */
    @Composable
    private fun SyntheticCaptureScreen(onCaptured: (File) -> Unit, onCancel: () -> Unit) {
        SideEffect { captureFixtureComposed.set(true) }
        Column(Modifier.fillMaxSize()) {
            Button(onClick = {
                val file = File(context.cacheDir, "synthetic-capture-${UUID.randomUUID()}.jpg")
                // The shutter source is unique to this test lifecycle too, not a fixed bitmap.
                val shutterUri = fixture("camera")
                requireNotNull(context.contentResolver.openInputStream(shutterUri)).use { input ->
                    FileOutputStream(file).use { output -> input.copyTo(output) }
                }
                cameraFile = file
                onCaptured(file)
            }, modifier = Modifier.testTag("synthetic-shutter")) { Text("synthetic shutter") }
            TextButton(onClick = onCancel, modifier = Modifier.testTag("synthetic-capture-cancel")) { Text("synthetic cancel") }
        }
    }

    /** Wait for the review of the freshly imported primary photo. */
    private fun awaitReviewWithOnePhoto() {
        compose.waitUntil(30_000) {
            compose.onAllNodesWithText("נמצא מיקום בתמונה").fetchSemanticsNodes().isNotEmpty() ||
                compose.onAllNodesWithText("תמונות בפנייה 1/5").fetchSemanticsNodes().isNotEmpty()
        }
        // Shown only when the import found GPS in the photo: decline so the
        // address path below is exercised the same way on every run.
        if (compose.onAllNodesWithText("נמצא מיקום בתמונה").fetchSemanticsNodes().isNotEmpty()) {
            compose.onNodeWithText("ללא מיקום").performClick()
        }
        compose.waitUntil(30_000) { compose.onAllNodesWithText("תמונות בפנייה 1/5").fetchSemanticsNodes().isNotEmpty() }
    }

    /** Navigate the real exit contract, including an unsaved-edits confirmation if shown. */
    private fun leaveReviewAndShowOwnedReport(): String {
        compose.onNodeWithText("חזור").performScrollTo().performClick()
        compose.waitUntil(10_000) {
            compose.onAllNodesWithText("הדיווחים שלי").fetchSemanticsNodes().isNotEmpty() ||
                compose.onAllNodesWithText("בטל שינויים וחזור").fetchSemanticsNodes().isNotEmpty()
        }
        // Discard only in-memory changes. The test already saved the owned row;
        // the production dialog explicitly preserves that saved row.
        if (compose.onAllNodesWithText("בטל שינויים וחזור").fetchSemanticsNodes().isNotEmpty()) {
            android.util.Log.i("APPSHELL_MULTIPHOTO_TEST", "exit_branch=discard_unsaved_saved_row_preserved")
            compose.onNodeWithText("בטל שינויים וחזור").performClick()
        } else {
            android.util.Log.i("APPSHELL_MULTIPHOTO_TEST", "exit_branch=home_without_dialog")
        }
        compose.waitUntil(10_000) { compose.onAllNodesWithText("הדיווחים שלי").fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithText("הדיווחים שלי").performClick()
        val db = ReportDatabase.open(context, "report-ledger.db")
        val record = try {
            requireNotNull(runBlocking { db.reports().findPhoto(hashOf(primaryUri)) })
        } finally { db.close() }
        // The reopen assertion pins the exact owned saved identity, not whether
        // its record is displayed in the draft or ready section.
        val strings = io.github.reihlinstinct.reporter.i18n.Strings(
            io.github.reihlinstinct.reporter.i18n.AppCatalog.get(context),
            io.github.reihlinstinct.reporter.i18n.AppCatalog.defaultCode(context))
        val labels = listOf(
            io.github.reihlinstinct.reporter.ui.reportsOpenDraftText(strings, record.stableId),
            io.github.reihlinstinct.reporter.ui.reportsOpenReadyText(strings, record.stableId))
        compose.waitUntil(10_000) {
            labels.any { compose.onAllNodesWithText(it).fetchSemanticsNodes().isNotEmpty() }
        }
        return labels.single { compose.onAllNodesWithText(it).fetchSemanticsNodes().isNotEmpty() }
    }

    /** Taps the real gallery button, then delivers the picker result through the seam. */
    private fun tapGalleryAndDeliver(uris: List<Uri>) {
        compose.onNodeWithText("הוסף תמונות מהגלריה").performScrollTo().performClick()
        val deliver = requireNotNull(pickDelivery) { "gallery tap did not reach the picker seam" }
        compose.runOnIdle { deliver(uris) }
    }

    @Test fun galleryPhotosAppendToSameReportAndSurviveReopen() {
        assertFixturesFreshAndDistinct(listOf(primaryUri, redUri, greenUri, yellowUri))
        try {
            launchApp()
            awaitReviewWithOnePhoto()
            // Two gallery photos join the SAME report through the real claim ledger.
            tapGalleryAndDeliver(listOf(redUri, greenUri))
            compose.waitUntil(15_000) { compose.onAllNodesWithText("תמונות בפנייה 3/5").fetchSemanticsNodes().isNotEmpty() }
            compose.waitUntil(10_000) { compose.onAllNodesWithText("התמונות נוספו, יש לבדוק את הפנייה מחדש לפני שליחה").fetchSemanticsNodes().isNotEmpty() }
            // The outgoing review gate: every photo gets a derivative, then the ready note.
            compose.waitUntil(15_000) { compose.onAllNodesWithText("תצוגה מקדימה זמינה לכל התמונות").fetchSemanticsNodes().isNotEmpty() }
            compose.onNodeWithText("שליחת פנייה עם כמה תמונות עדיין לא פעילה, לא נשלח דבר").performScrollTo().assertExists()
            val db = ReportDatabase.open(context, "report-ledger.db")
            try {
                val record = requireNotNull(runBlocking { db.reports().findPhoto(hashOf(primaryUri)) })
                val claims = runBlocking { db.reports().claimsFor(record.stableId) }
                assertEquals(2, claims.size)
                assertEquals(listOf(2, 3), claims.map { it.position })
                assertEquals(setOf(hashOf(redUri), hashOf(greenUri)), claims.map { it.originalSha256 }.toSet())
                claims.forEach { assertTrue(File(context.noBackupFilesDir, it.originalRelativePath).isFile) }
                FlowDriver(compose).screenshot("appshell-multiphoto-gallery.png")
                // A photo already in the report is refused; nothing is added.
                tapGalleryAndDeliver(listOf(redUri))
                compose.waitUntil(10_000) { compose.onAllNodesWithText("אחת התמונות כבר שייכת לפנייה, לא נוספה אף תמונה").fetchSemanticsNodes().isNotEmpty() }
                compose.onNodeWithText("תמונות בפנייה 3/5").assertExists()
                // Two copies of one new photo in one selection are the same refusal.
                tapGalleryAndDeliver(listOf(yellowUri, yellowUri))
                compose.waitUntil(10_000) { compose.onAllNodesWithText("אחת התמונות כבר שייכת לפנייה, לא נוספה אף תמונה").fetchSemanticsNodes().isNotEmpty() }
                compose.onNodeWithText("תמונות בפנייה 3/5").assertExists()
                assertEquals(2, runBlocking { db.reports().claimsFor(record.stableId) }.size)
                // A cancelled picker changes nothing.
                tapGalleryAndDeliver(emptyList())
                compose.onNodeWithText("תמונות בפנייה 3/5").assertExists()
                // Removing one extra updates the strip and the ledger claim.
                compose.onAllNodesWithText("הסר")[0].performScrollTo().performClick()
                compose.waitUntil(15_000) { compose.onAllNodesWithText("תמונות בפנייה 2/5").fetchSemanticsNodes().isNotEmpty() }
                compose.waitUntil(10_000) { compose.onAllNodesWithText("התמונה הוסרה, יש לבדוק את הפנייה מחדש לפני שליחה").fetchSemanticsNodes().isNotEmpty() }
                val afterRemove = runBlocking { db.reports().claimsFor(record.stableId) }
                assertEquals(1, afterRemove.size)
                assertEquals(hashOf(greenUri), afterRemove[0].originalSha256)
            } finally {
                db.close()
            }
            // Save and reopen: the photo set survives through the ledger, not memory.
            FlowDriver(compose).driveToSaved(FlowFields(
                text = "רכב 1234567 חונה על המדרכה בתרחיש בדיקה סינתטי", plate = "1234567",
                address = "רחוב בדיקה 1", capturedAtIso = "2026-01-01T12:00:00+02:00",
                latitude = "31.77", longitude = "35.2137", categoryLabel = "חניה על המדרכה"))
            compose.onNodeWithText(leaveReviewAndShowOwnedReport()).performScrollTo().performClick()
            compose.waitUntil(15_000) { compose.onAllNodesWithText("תמונות בפנייה 2/5").fetchSemanticsNodes().isNotEmpty() }
        } finally {
            cleanOwnedState(primaryUri, redUri, greenUri, yellowUri)
        }
    }

    @Test fun cameraCaptureAppendsThroughRealAppendWiringAndTempFileIsClaimedThenDeleted() {
        assertFixturesFreshAndDistinct(listOf(primaryUri))
        try {
            launchApp()
            awaitReviewWithOnePhoto()
            // Cancel first: the append wiring returns to the same review untouched.
            compose.onNodeWithText("צלם תמונה נוספת").performScrollTo().performClick()
            try {
                compose.waitUntil(10_000) {
                    compose.onAllNodesWithTag("synthetic-capture-cancel").fetchSemanticsNodes().isNotEmpty()
                }
            } catch (timeout: ComposeTimeoutException) {
                throw AssertionError(
                    "Synthetic camera Cancel did not appear: requestObserved=${cameraRequestObserved.get()}, " +
                        "captureFixtureComposed=${captureFixtureComposed.get()}", timeout)
            }
            compose.onNodeWithTag("synthetic-capture-cancel").performClick()
            compose.waitUntil(10_000) { compose.onAllNodesWithText("תמונות בפנייה 1/5").fetchSemanticsNodes().isNotEmpty() }
            // The capture joins the SAME report; the claimed copy is kept, the temp source deleted.
            compose.onNodeWithText("צלם תמונה נוספת").performScrollTo().performClick()
            compose.waitUntil(10_000) { compose.onAllNodesWithTag("synthetic-shutter").fetchSemanticsNodes().isNotEmpty() }
            compose.onNodeWithTag("synthetic-shutter").performClick()
            compose.waitUntil(15_000) { compose.onAllNodesWithText("תמונות בפנייה 2/5").fetchSemanticsNodes().isNotEmpty() }
            compose.waitUntil(10_000) { compose.onAllNodesWithText("התמונות נוספו, יש לבדוק את הפנייה מחדש לפני שליחה").fetchSemanticsNodes().isNotEmpty() }
            val temp = requireNotNull(cameraFile)
            compose.waitUntil(10_000) { !temp.exists() }
            val db = ReportDatabase.open(context, "report-ledger.db")
            try {
                val record = requireNotNull(runBlocking { db.reports().findPhoto(hashOf(primaryUri)) })
                val claims = runBlocking { db.reports().claimsFor(record.stableId) }
                assertEquals(1, claims.size)
                assertEquals(2, claims[0].position)
                assertEquals(hashOf(fixture("camera")), claims[0].originalSha256)
                assertTrue(File(context.noBackupFilesDir, claims[0].originalRelativePath).isFile)
            } finally {
                db.close()
            }
            FlowDriver(compose).screenshot("appshell-multiphoto-camera.png")
        } finally {
            cleanOwnedState(primaryUri)
        }
    }

    @Test fun photoLimitTrimsSelectionAndDisablesBothAddButtons() {
        assertFixturesFreshAndDistinct(listOf(primaryUri, redUri, greenUri, yellowUri, magentaUri, cyanUri))
        try {
            launchApp()
            awaitReviewWithOnePhoto()
            // Six picks into a 1-photo report: 4 fit the 5-photo limit, 1 is trimmed, loudly.
            tapGalleryAndDeliver(listOf(redUri, greenUri, yellowUri, magentaUri, cyanUri))
            compose.waitUntil(15_000) { compose.onAllNodesWithText("תמונות בפנייה 5/5").fetchSemanticsNodes().isNotEmpty() }
            compose.waitUntil(10_000) { compose.onAllNodesWithText("אפשר עד 5 תמונות לפנייה", substring = true).fetchSemanticsNodes().isNotEmpty() }
            compose.onNodeWithText("הוסף תמונות מהגלריה").performScrollTo().assertIsNotEnabled()
            compose.onNodeWithText("צלם תמונה נוספת").performScrollTo().assertIsNotEnabled()
            val db = ReportDatabase.open(context, "report-ledger.db")
            try {
                val record = requireNotNull(runBlocking { db.reports().findPhoto(hashOf(primaryUri)) })
                assertEquals(4, runBlocking { db.reports().claimsFor(record.stableId) }.size)
            } finally {
                db.close()
            }
        } finally {
            cleanOwnedState(primaryUri, redUri, greenUri, yellowUri, magentaUri, cyanUri)
        }
    }

    @Test fun pickerResultForASwitchedAwayDraftIsRefusedNeutrallyAndClaimsNothing() {
        assertFixturesFreshAndDistinct(listOf(primaryUri, secondUri, redUri))
        try {
            val signal = launchApp()
            awaitReviewWithOnePhoto()
            // Save the first draft so it can be reopened while the picker result is outstanding.
            FlowDriver(compose).driveToSaved(FlowFields(
                text = "רכב 1234567 חונה על המדרכה בתרחיש בדיקה סינתטי", plate = "1234567",
                address = "רחוב בדיקה 1", capturedAtIso = "2026-01-01T12:00:00+02:00",
                latitude = "31.77", longitude = "35.2137", categoryLabel = "חניה על המדרכה"))
            leaveReviewAndShowOwnedReport()
            // A second share opens a NEW draft; the gallery tap binds the picker to IT.
            compose.runOnIdle { signal.value = EntrySignal(2, EntryIntents.Request.SharedPhoto(secondUri.toString())) }
            compose.waitUntil(30_000) { compose.onAllNodesWithText("תמונות בפנייה 1/5").fetchSemanticsNodes().isNotEmpty() }
            compose.onNodeWithText("הוסף תמונות מהגלריה").performScrollTo().performClick()
            val deliver = requireNotNull(pickDelivery) { "gallery tap did not reach the picker seam" }
            // Switch records BEFORE the picker answers: back to home, reopen the saved draft.
            compose.onNodeWithText(leaveReviewAndShowOwnedReport()).performScrollTo().performClick()
            compose.waitUntil(15_000) { compose.onAllNodesWithText("תמונות בפנייה 1/5").fetchSemanticsNodes().isNotEmpty() }
            compose.runOnIdle { deliver(listOf(redUri)) }
            // The result lands on the record it was launched for, which is no longer open:
            // neutral retry note, no claim, no copy kept.
            compose.waitUntil(10_000) { compose.onAllNodesWithText("התמונות לא נוספו, יש לנסות שוב").fetchSemanticsNodes().isNotEmpty() }
            compose.onNodeWithText("תמונות בפנייה 1/5").assertExists()
            val db = ReportDatabase.open(context, "report-ledger.db")
            try {
                val record = requireNotNull(runBlocking { db.reports().findPhoto(hashOf(primaryUri)) })
                assertEquals(0, runBlocking { db.reports().claimsFor(record.stableId) }.size)
                assertEquals(null, runBlocking { db.reports().findClaim(hashOf(redUri)) })
            } finally {
                db.close()
            }
        } finally {
            // Both reports this test created: the saved primary draft AND the second share's.
            cleanOwnedState(primaryUri, secondUri, redUri)
        }
    }
}
