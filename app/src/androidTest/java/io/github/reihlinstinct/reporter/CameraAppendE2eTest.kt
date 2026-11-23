package io.github.reihlinstinct.reporter

import android.Manifest
import android.hardware.camera2.CameraManager
import android.net.Uri
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.SemanticsNodeInteraction
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.room.Room
import androidx.test.platform.app.InstrumentationRegistry
import io.github.reihlinstinct.reporter.ledger.ReportDatabase
import io.github.reihlinstinct.reporter.security.ReporterSettings
import io.github.reihlinstinct.reporter.ui.AppShell
import io.github.reihlinstinct.reporter.ui.theme.AppTheme
import java.io.File
import java.security.MessageDigest
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Before
import org.junit.Test

/**
 * Camera append on the real AppShell and the real CameraX CaptureScreen, with the emulator's own camera.
 * The synthetic shared photo is the primary photo; one shot is taken from the emulator camera and must be added
 * to the SAME report through the photo-claim ledger. What this proves: app integration (permission path,
 * CaptureScreen in append mode, MultiPhotoImport, the ledger claim, return to the same review). What it does
 * NOT prove: a physical camera, real-world capture quality or any municipal behaviour. When the emulator has no
 * usable camera the test is SKIPPED with that reason, never passed with a fake. No network, no real photos.
 */
class CameraAppendE2eTest {
    @get:Rule val compose = createComposeRule()

    // Grant CAMERA via the platform UiAutomation shell (no androidx.test:rules dependency).
    // createComposeRule() launches no activity by itself, so granting in @Before precedes capture.
    @Before fun grantCameraPermission() {
        val pkg = InstrumentationRegistry.getInstrumentation().targetContext.packageName
        InstrumentationRegistry.getInstrumentation().uiAutomation
            .executeShellCommand("pm grant $pkg ${Manifest.permission.CAMERA}").close()
    }

    private val sharedUri = Uri.parse("content://il.sidewalks.reporter.testshare/with-metadata.jpg")

    private fun hash(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    @Test fun cameraShotIsAddedToTheSameReportAndClaimed() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        // Probe BEFORE driving the UI: android.yml configures no virtual camera, and CameraX
        // then hangs binding instead of failing, so the capture screen shows neither shutter
        // nor the unavailable message (run 45032927389 timed out on all three APIs). Skip
        // ONLY on a successfully queried empty list: a missing service or a query failure is
        // a broken environment and must fail loudly, never masquerade as "no camera".
        val cameraManager = requireNotNull(context.getSystemService(CameraManager::class.java)) {
            "CameraManager service unavailable; environment is broken, not camera-less"
        }
        io.github.reihlinstinct.reporter.ui.trace646("fixture.cameraProbe")
        val cameraIds = cameraManager.cameraIdList.toList()
        assumeTrue("Emulator has no camera device (android.yml configures no virtual camera); append not exercised",
            cameraIds.isNotEmpty())
        seedSyntheticCityTopics()
        io.github.reihlinstinct.reporter.i18n.UiPrefsLanguageStore.of(context)
            .set(io.github.reihlinstinct.reporter.i18n.AppCatalog.defaultCode(context))
        val primaryHash = hash(requireNotNull(context.contentResolver.openInputStream(sharedUri)).use { it.readBytes() })
        val db = ReportDatabase.open(context, "report-ledger.db")
        try {
            assumeTrue("Test photo already has a report; leave it untouched", runBlocking { db.reports().findPhoto(primaryHash) } == null)
            val signal = mutableStateOf(EntrySignal(1, EntryIntents.Request.SharedPhoto(sharedUri.toString())))
            io.github.reihlinstinct.reporter.ui.trace646("fixture.beforeSetContent")
            compose.setContent {
                // Completed-onboarding settings: null settings land on the first-run screen,
                // which defers the shared-photo entry and the review never appears (run 45030012055).
                val settings = ReporterSettings(
                    firstName = "ישראל", lastName = "ישראלי", phone = "123",
                    idNumber = "000000018", email = "synthetic@example.invalid",
                    municipalSubscriptionKey = "synthetic-key",
                    municipalUsername = "synthetic-user", municipalPassword = "synthetic-pass")
                AppTheme { AppShell(authenticate = { _, _, action -> action() }, requestCamera = { it() },
                    readSettings = { settings }, saveSettings = {}, entry = signal) }
            }
            // The retained primary fixture has EXIF GPS. Follow the real import-consent
            // path before waiting for Review; otherwise pendingImport deliberately holds it.
            io.github.reihlinstinct.reporter.ui.trace646("fixture.waitConsent")
            compose.waitUntil(30_000) {
                compose.onAllNodesWithText("נמצא מיקום בתמונה").fetchSemanticsNodes().isNotEmpty() ||
                    compose.onAllNodesWithText("תמונות בפנייה 1/5").fetchSemanticsNodes().isNotEmpty()
            }
            if (compose.onAllNodesWithText("נמצא מיקום בתמונה").fetchSemanticsNodes().isNotEmpty()) {
                io.github.reihlinstinct.reporter.ui.trace646("fixture.consentWithoutLocation")
                compose.onNodeWithText("ללא מיקום").performClick()
            }
            compose.waitUntil(30_000) { compose.onAllNodesWithText("תמונות בפנייה 1/5").fetchSemanticsNodes().isNotEmpty() }
            io.github.reihlinstinct.reporter.ui.trace646("fixture.beforeCameraEntry")
            compose.onNodeWithText("צלם תמונה נוספת").performScrollTo().performClick()
            // Either the real camera preview becomes ready (shutter enabled) or the emulator has no camera.
            compose.waitUntil(30_000) {
                compose.onAllNodesWithText("צלם").fetchSemanticsNodes().isNotEmpty() ||
                    compose.onAllNodesWithText("המצלמה אינה זמינה").fetchSemanticsNodes().isNotEmpty()
            }
            assumeTrue("Emulator has no usable camera: camera append not exercised",
                compose.onAllNodesWithText("המצלמה אינה זמינה").fetchSemanticsNodes().isEmpty())
            compose.waitUntil(30_000) {
                runCatching { compose.onNodeWithText("צלם").assertIsEnabledCompat() }.isSuccess
            }
            io.github.reihlinstinct.reporter.ui.trace646("fixture.beforeShutter")
            compose.onNodeWithText("צלם").performClick()
            compose.waitUntil(30_000) { compose.onAllNodesWithText("תמונות בפנייה 2/5").fetchSemanticsNodes().isNotEmpty() }
            io.github.reihlinstinct.reporter.ui.trace646("fixture.beforeLedger")
            val record = requireNotNull(runBlocking { db.reports().findPhoto(primaryHash) })
            val claims = runBlocking { db.reports().claimsFor(record.stableId) }
            assertEquals(1, claims.size)
            assertEquals(2, claims[0].position)
            assertTrue(File(context.noBackupFilesDir, claims[0].originalRelativePath).isFile)
            assertEquals(null, record.reviewedDigest)
        } finally {
            io.github.reihlinstinct.reporter.ui.trace646("fixture.finally")
            val record = runBlocking { db.reports().findPhoto(primaryHash) }
            if (record != null) {
                val claims = runBlocking { db.reports().claimsFor(record.stableId) }
                claims.forEach { File(context.noBackupFilesDir, it.originalRelativePath).delete() }
                db.openHelper.writableDatabase.execSQL("DELETE FROM photo_claims WHERE stableId = ?", arrayOf(record.stableId))
                db.openHelper.writableDatabase.execSQL("DELETE FROM reports WHERE stableId = ? AND originalSha256 = ?", arrayOf(record.stableId, primaryHash))
                File(context.noBackupFilesDir, record.originalRelativePath).delete()
            }
            db.close()
        }
    }
}

private fun SemanticsNodeInteraction.assertIsEnabledCompat() = this.assertIsEnabled()
