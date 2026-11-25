package io.github.reihlinstinct.reporter

import android.net.Uri
import io.github.reihlinstinct.reporter.ui.theme.AppTheme
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.room.Room
import androidx.test.platform.app.InstrumentationRegistry
import io.github.reihlinstinct.reporter.ledger.ReportDatabase
import io.github.reihlinstinct.reporter.municipal.BatchJournal
import io.github.reihlinstinct.reporter.municipal.BatchJournalStore
import io.github.reihlinstinct.reporter.municipal.BatchReportReceipt
import io.github.reihlinstinct.reporter.municipal.BatchWriteAuthorizer
import io.github.reihlinstinct.reporter.municipal.FileSubmissionStateStore
import io.github.reihlinstinct.reporter.municipal.MunicipalClient
import io.github.reihlinstinct.reporter.municipal.OkHttpMunicipalClient
import io.github.reihlinstinct.reporter.municipal.StreetDirectory
import io.github.reihlinstinct.reporter.municipal.historyIdentifier
import io.github.reihlinstinct.reporter.security.ReporterSettings
import io.github.reihlinstinct.reporter.ui.AppShell
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.runBlocking
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Before
import org.junit.Rule
import org.junit.Test

/**
 * Native multi-report submission, end to end on the real AppShell: multi-share
 * entry, batch intake (one consent dialog for the selection), per-report
 * review through the same FlowDriver the single-report E2E uses, then one
 * send-all action running the reports sequentially behind the batch write
 * gate with an in-memory shared-journal fake.
 *
 * Stub-only: loopback MockWebServer, synthetic settings and photos. The
 * production transport is deliberately absent (docs/NATIVE_MULTI_REPORT.md);
 * the disabled-gate case is asserted here instead.
 */
class MultiReportSubmissionDeviceTest {
    @get:Rule val compose = createComposeRule()

    @Before fun pinHebrewUiLanguage() {
        seedSyntheticCityTopics()
        InstrumentationRegistry.getInstrumentation().targetContext.let {
            io.github.reihlinstinct.reporter.i18n.UiPrefsLanguageStore.of(it).set(
                io.github.reihlinstinct.reporter.i18n.AppCatalog.defaultCode(it))
        }
    }

    private val uri1 = Uri.parse("content://il.sidewalks.reporter.testshare/with-metadata.jpg")
    private val uri2 = Uri.parse("content://il.sidewalks.reporter.testshare/with-metadata-2.jpg")
    private var ownedIds = mutableListOf<String>()

    private fun hashOf(uri: Uri): String {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val bytes = requireNotNull(context.contentResolver.openInputStream(uri)).use { it.readBytes() }
        return MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    }

    /** Track only the rows this test's two synthetic photos created. */
    private fun claimSyntheticPhotos() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val db = Room.databaseBuilder(context, ReportDatabase::class.java, "report-ledger.db").build()
        try {
            for (uri in listOf(uri1, uri2)) {
                val hash = hashOf(uri)
                org.junit.Assume.assumeTrue("Test photo already has a report; leave it untouched",
                    runBlocking { db.reports().findPhoto(hash) } == null)
            }
        } finally { db.close() }
    }

    private fun rememberOwnedRows() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val db = Room.databaseBuilder(context, ReportDatabase::class.java, "report-ledger.db").build()
        try {
            for (uri in listOf(uri1, uri2)) {
                runBlocking { db.reports().findPhoto(hashOf(uri)) }?.let { ownedIds += it.stableId }
            }
        } finally { db.close() }
    }

    /** Remove only the rows, files, journals and submission records this test created. */
    private fun cleanOwnedState() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val db = Room.databaseBuilder(context, ReportDatabase::class.java, "report-ledger.db").build()
        try {
            for (id in ownedIds) {
                val record = runBlocking { db.reports().find(id) } ?: continue
                db.openHelper.writableDatabase.execSQL(
                    "DELETE FROM reports WHERE stableId = ? AND originalSha256 = ?",
                    arrayOf(record.stableId, record.originalSha256))
                File(context.noBackupFilesDir, record.originalRelativePath).delete()
                File(context.noBackupFilesDir, "submissions/$id.json").delete()
            }
            // Ownership comes from the journal's own content: delete a batch file only when
            // every report in it is one of the ledger rows this test's synthetic photos
            // created. Any other journal (concurrent, unrelated, unreadable) is left alone.
            val batchesDir = File(context.noBackupFilesDir, "batches")
            batchesDir.listFiles()?.forEach { file ->
                val journal = runCatching {
                    BatchJournalStore.forBatch(batchesDir, file.name.removeSuffix(".json")).load()
                }.getOrNull()
                if (journal != null && journal.reports.isNotEmpty() &&
                    journal.reports.all { it.stableId in ownedIds }) file.delete()
            }
        } finally {
            db.close()
            ownedIds = mutableListOf()
        }
    }

    private fun syntheticStreetDirectory(): StreetDirectory = StreetDirectory.load(
        """{"version":1,"streets":[{"StreetCode":"900001","StreetName":"רחוב בדיקה"}],"addresses":[[31.77,35.2137,"1","רחוב בדיקה"]]}""")

    private fun settings() = ReporterSettings(
        firstName = "ישראל", lastName = "ישראלי", phone = "+972501234567",
        idNumber = "000000018", email = "synthetic@example.com",
        municipalSubscriptionKey = "synthetic-key",
        municipalUsername = "synthetic-user",
        municipalPassword = "synthetic-pass")

    private fun launchBatch(settings: ReporterSettings,
                            factory: ((ReporterSettings) -> MunicipalClient)?,
                            authorizerFactory: ((String) -> BatchWriteAuthorizer)?) {
        val signal = mutableStateOf(EntrySignal(1,
            EntryIntents.Request.SharedPhotos(listOf(uri1.toString(), uri2.toString()))))
        compose.setContent {
            AppTheme {
                AppShell(authenticate = { _, _, action -> action() }, requestCamera = { it() },
                    readSettings = { settings }, saveSettings = {}, entry = signal,
                    municipalClientFactory = factory,
                    streetDirectoryLoader = { syntheticStreetDirectory() },
                    batchAuthorizerFactory = authorizerFactory)
            }
        }
    }

    /** From the batch screen: one consent dialog, then both reports as rows. */
    private fun awaitBatchScreen() {
        compose.waitUntil(15_000) {
            compose.onAllNodesWithText("נמצא מיקום בתמונות").fetchSemanticsNodes().isNotEmpty() ||
                compose.onAllNodesWithText("דיווח מרובה").fetchSemanticsNodes().isNotEmpty()
        }
        if (compose.onAllNodesWithText("נמצא מיקום בתמונות").fetchSemanticsNodes().isNotEmpty()) {
            compose.onNodeWithText("השתמש במיקום").performClick()
        }
        compose.waitUntil(15_000) {
            compose.onAllNodesWithText("דיווח מרובה").fetchSemanticsNodes().isNotEmpty()
        }
    }

    private fun completeOneReport(stableId: String, plate: String?, text: String,
                                  category: String = "חניה על המדרכה") {
        compose.waitUntil(10_000) {
            compose.onAllNodesWithText(stableId.take(8), substring = true).fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithText(stableId.take(8), substring = true).performScrollTo().performClick()
        FlowDriver(compose).driveToSaved(FlowFields(
            text = text, plate = plate, address = "רחוב בדיקה 1",
            capturedAtIso = "2026-01-01T12:00:00+02:00", latitude = "31.77", longitude = "35.2137",
            categoryLabel = category))
        compose.onNodeWithText("חזור").performScrollTo().performClick()
        compose.waitUntil(10_000) {
            compose.onAllNodesWithText("דיווח מרובה").fetchSemanticsNodes().isNotEmpty()
        }
    }

    private fun enqueueOk(server: MockWebServer, caseNumber: String) {
        server.enqueue(MockResponse.Builder().body("""{"Success":true,"Token":"synthetic-token"}""").build())
        server.enqueue(MockResponse.Builder().body("""{"Success":true,"ContactIdInCRM":"synthetic-contact-id"}""").build())
        server.enqueue(MockResponse.Builder().body(
            """{"Success":true,"CaseIdInCRM":"synthetic-case-$caseNumber","WebCaseIdInCRM":"synthetic-web-$caseNumber","CaseNumberInCRM":"$caseNumber"}""").build())
        server.enqueue(MockResponse.Builder().body("""{"Success":true}""").build())
    }

    @Test fun twoReportsSendSequentiallyWithPerReportReceiptsAndHistory() {
        claimSyntheticPhotos()
        val intents = CopyOnWriteArrayList<String>()
        MockWebServer().apply { start() }.use { server ->
            enqueueOk(server, "2000-0000001")
            enqueueOk(server, "2000-0000002")
            try {
                launchBatch(settings(), { s ->
                    OkHttpMunicipalClient.forTesting(server.url("/"),
                        s.municipalSubscriptionKey, s.municipalUsername, s.municipalPassword)
                }) { reportId -> BatchWriteAuthorizer { op, id, seq, sha ->
                    assertEquals(reportId, id); intents += "$op:$id:$seq"; true
                } }
                awaitBatchScreen()
                rememberOwnedRows()
                assertEquals(2, ownedIds.size)
                FlowDriver(compose).screenshot("batch-intake-synthetic.png")
                completeOneReport(ownedIds[0], "12345678", "רכב 12345678 חונה על המדרכה בתרחיש בדיקה סינתטי ראשון")
                completeOneReport(ownedIds[1], "22345678", "רכב 22345678 חונה על המדרכה בתרחיש בדיקה סינתטי שני")
                compose.onNodeWithTag("batch-send-all").performScrollTo().performClick()
                // The catalog bidi-isolates interpolated digits, so wait for the
                // summary by tag and compare its text with the marks stripped.
                compose.waitUntil(30_000) {
                    compose.onAllNodesWithTag("batch-summary").fetchSemanticsNodes().isNotEmpty()
                }
                val summaryText = compose.onNodeWithTag("batch-summary")
                    .fetchSemanticsNode().config[SemanticsProperties.Text].joinToString("") { it.text }
                    .filterNot { it in "\u2066\u2067\u2068\u2069" }
                assertEquals("נשלחו 2 מתוך 2 דיווחים", summaryText)
                FlowDriver(compose).screenshot("batch-sent-synthetic.png")
                // 4 calls per report, sequentially, in journal order.
                assertEquals(8, server.requestCount)
                val targets = (1..8).map {
                    requireNotNull(server.takeRequest(5, TimeUnit.SECONDS)).target
                }
                assertEquals(listOf("/Login", "/createupdatecontact", "/CreateCase", "/AddFileToCase",
                    "/Login", "/createupdatecontact", "/CreateCase", "/AddFileToCase"), targets)
                // The gate authorized each write of each report before transport.
                assertEquals(ownedIds.flatMap { id -> listOf("create:$id:0", "attach:$id:0") },
                    intents.toList())
                // Durable per-report receipts: journal complete with both case numbers.
                val context = InstrumentationRegistry.getInstrumentation().targetContext
                val journals = File(context.noBackupFilesDir, "batches").listFiles()!!
                assertEquals(1, journals.size)
                val journal = BatchJournalStore.forBatch(
                    File(context.noBackupFilesDir, "batches"),
                    journals.single().name.removeSuffix(".json")).load()!!
                assertEquals(BatchJournal.COMPLETE, journal.status)
                assertEquals(listOf(BatchReportReceipt.SENT, BatchReportReceipt.SENT),
                    journal.reports.map { it.status })
                assertEquals(listOf("2000-0000001", "2000-0000002"),
                    journal.reports.map { it.caseNumber })
                // Per-report authoritative state files carry the real returned case IDs.
                ownedIds.forEachIndexed { index, id ->
                    val state = FileSubmissionStateStore.forReport(
                        File(context.noBackupFilesDir, "submissions"), id).read()
                    assertEquals("complete", state?.get("status"))
                    @Suppress("UNCHECKED_CAST")
                    val case = state?.get("case") as Map<String, Any?>
                    assertEquals("synthetic-case-2000-000000${index + 1}", case["CaseIdInCRM"])
                    assertEquals("2000-000000${index + 1}", historyIdentifier(state))
                }
                // Persisted history, visible to the user: the reports tab lists both
                // sent reports with the case numbers the stub returned. The batch
                // screen has no bottom bar (it renders only on home/settings/reports),
                // so leave the batch first, then open the reports tab - the path a
                // user takes. The hold keeps the screen on the recording.
                compose.onNodeWithText("חזרה").performScrollTo().performClick()
                compose.waitUntil(10_000) {
                    compose.onAllNodesWithText("הדיווחים שלי").fetchSemanticsNodes().isNotEmpty()
                }
                compose.onNodeWithText("הדיווחים שלי").performClick()
                compose.waitUntil(15_000) {
                    compose.onAllNodesWithTag("history-identifier").fetchSemanticsNodes().size == 2
                }
                val shown = compose.onAllNodesWithTag("history-identifier").fetchSemanticsNodes()
                    .map { it.config[SemanticsProperties.Text].joinToString("") { t -> t.text } }
                assertEquals(listOf("2000-0000001", "2000-0000002"), shown.sorted())
                FlowDriver(compose).screenshot("batch-history-synthetic.png")
                Thread.sleep(4_000)
            } finally {
                cleanOwnedState()
            }
        }
    }

    @Test fun uncertainSecondReportStopsBatchAndIsNeverRetried() {
        claimSyntheticPhotos()
        MockWebServer().apply { start() }.use { server ->
            enqueueOk(server, "2000-0000001")
            server.enqueue(MockResponse.Builder().body("""{"Success":true,"Token":"synthetic-token"}""").build())
            server.enqueue(MockResponse.Builder().body("""{"Success":true,"ContactIdInCRM":"synthetic-contact-id"}""").build())
            // The CreateCase answer is a municipal failure: the result is
            // uncertain, the batch must stop, and a re-tap must not replay it.
            server.enqueue(MockResponse.Builder().code(500).body("""{"Success":false}""").build())
            try {
                launchBatch(settings(), { s ->
                    OkHttpMunicipalClient.forTesting(server.url("/"),
                        s.municipalSubscriptionKey, s.municipalUsername, s.municipalPassword)
                }) { reportId -> BatchWriteAuthorizer { _, _, _, _ -> true } }
                awaitBatchScreen()
                rememberOwnedRows()
                completeOneReport(ownedIds[0], "12345678", "רכב 12345678 חונה על המדרכה בתרחיש בדיקה סינתטי ראשון")
                completeOneReport(ownedIds[1], "22345678", "רכב 22345678 חונה על המדרכה בתרחיש בדיקה סינתטי שני")
                compose.onNodeWithTag("batch-send-all").performScrollTo().performClick()
                compose.waitUntil(30_000) {
                    compose.onAllNodesWithText("אינה ודאית", substring = true).fetchSemanticsNodes().isNotEmpty()
                }
                FlowDriver(compose).screenshot("batch-stopped-synthetic.png")
                // report1 fully filed; report2 stopped after its uncertain create.
                assertEquals(7, server.requestCount)
                val context = InstrumentationRegistry.getInstrumentation().targetContext
                val journalFile = File(context.noBackupFilesDir, "batches").listFiles()!!.single()
                val journal = BatchJournalStore.forBatch(
                    File(context.noBackupFilesDir, "batches"),
                    journalFile.name.removeSuffix(".json")).load()!!
                assertEquals(BatchJournal.STOPPED, journal.status)
                assertEquals(BatchReportReceipt.SENT, journal.reports[0].status)
                assertEquals(BatchReportReceipt.UNCERTAIN, journal.reports[1].status)
                // The uncertain report's own state file proves where it stopped.
                val state = FileSubmissionStateStore.forReport(
                    File(context.noBackupFilesDir, "submissions"), ownedIds[1]).read()
                assertEquals("creating", state?.get("status"))
                // An uncertain report is never retried: with nothing replayable
                // left, the send-all control is not rendered at all, and the stub
                // sees no further traffic.
                compose.waitUntil(5_000) {
                    compose.onAllNodesWithTag("batch-send-all").fetchSemanticsNodes().isEmpty()
                }
                Thread.sleep(2_000)
                assertEquals(7, server.requestCount)
            } finally {
                cleanOwnedState()
            }
        }
    }

    /** Production wiring passes no authorizer: send-all stays visibly disabled. */
    @Test fun sendAllDisabledWithoutSharedJournalTransport() {
        claimSyntheticPhotos()
        try {
            launchBatch(settings(), null, null)
            awaitBatchScreen()
            rememberOwnedRows()
            completeOneReport(ownedIds[0], "12345678", "רכב 12345678 חונה על המדרכה בתרחיש בדיקה סינתטי ראשון")
            completeOneReport(ownedIds[1], "22345678", "רכב 22345678 חונה על המדרכה בתרחיש בדיקה סינתטי שני")
            compose.onNodeWithText("שליחה מרובה תיפתח לאחר חיבור מאובטח ליומן המשותף").assertExists()
            compose.onNodeWithTag("batch-send-all").assertIsNotEnabled()
            FlowDriver(compose).screenshot("batch-send-disabled-synthetic.png")
        } finally {
            cleanOwnedState()
        }
    }

    /**
     * The batch journal this test created, found by content: the journal whose report ids are
     * exactly this test's own ledger rows. Never "the only file" and never a directory guess.
     */
    private fun ownedJournalOrNull(): BatchJournal? {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val dir = File(context.noBackupFilesDir, "batches")
        val mine = ownedIds.toSet()
        if (mine.isEmpty()) return null
        return dir.listFiles()?.mapNotNull { file ->
            runCatching { BatchJournalStore.forBatch(dir, file.name.removeSuffix(".json")).load() }.getOrNull()
        }?.singleOrNull { journal -> journal.reports.map { it.stableId }.toSet() == mine }
    }

    private fun awaitJournalStatus(wanted: String, millis: Long = 30_000): BatchJournal {
        var last: BatchJournal? = null
        compose.waitUntil(millis) {
            last = ownedJournalOrNull()
            last?.status == wanted
        }
        return requireNotNull(last)
    }

    /**
     * Multi-category GUI batch (user's explicit requirement): two photos from the real
     * multi-share intake, one reviewed in the parking category 1145 with a plate and one in
     * the plate-less pole/bollard category 1280, sent by ONE send-all through the real
     * AppShell with a loopback fake transport. Each CreateCase must carry its own subject
     * code, in journal order. Synthetic only: no municipal call, no extra photos.
     */
    @Test fun mixedCategoryBatchSendsEachReportUnderItsOwnSubjectCode() {
        claimSyntheticPhotos()
        MockWebServer().apply { start() }.use { server ->
            enqueueOk(server, "2000-0000001")
            enqueueOk(server, "2000-0000002")
            try {
                launchBatch(settings(), { s ->
                    OkHttpMunicipalClient.forTesting(server.url("/"),
                        s.municipalSubscriptionKey, s.municipalUsername, s.municipalPassword)
                }) { _ -> BatchWriteAuthorizer { _, _, _, _ -> true } }
                awaitBatchScreen()
                rememberOwnedRows()
                assertEquals(2, ownedIds.size)
                completeOneReport(ownedIds[0], "12345678",
                    "רכב 12345678 חונה על המדרכה בתרחיש בדיקה סינתטי", "חניה על המדרכה")
                completeOneReport(ownedIds[1], null,
                    "מחסום פגום בתרחיש בדיקה סינתטי ללא רכב", "עמוד / מחסום פגום")
                FlowDriver(compose).screenshot("batch-mixed-category-ready-synthetic.png")
                compose.onNodeWithTag("batch-send-all").performScrollTo().performClick()
                val journal = awaitJournalStatus(BatchJournal.COMPLETE)
                FlowDriver(compose).screenshot("batch-mixed-category-sent-synthetic.png")
                assertEquals(listOf(BatchReportReceipt.SENT, BatchReportReceipt.SENT),
                    journal.reports.map { it.status })
                assertEquals(ownedIds.toList(), journal.reports.map { it.stableId })
                assertEquals(8, server.requestCount)
                val requests = (1..8).map { requireNotNull(server.takeRequest(5, TimeUnit.SECONDS)) }
                assertEquals(listOf("/Login", "/createupdatecontact", "/CreateCase", "/AddFileToCase",
                    "/Login", "/createupdatecontact", "/CreateCase", "/AddFileToCase"), requests.map { it.target })
                assertEquals("1145", JSONObject(requests[2].body!!.utf8()).getString("CaseSubjectCode"))
                assertEquals("1280", JSONObject(requests[6].body!!.utf8()).getString("CaseSubjectCode"))
                // Per-report authoritative state files each carry their own case.
                val context = InstrumentationRegistry.getInstrumentation().targetContext
                ownedIds.forEachIndexed { index, id ->
                    val state = requireNotNull(FileSubmissionStateStore.forReport(
                        File(context.noBackupFilesDir, "submissions"), id).read()) { "missing submission state for a sent report" }
                    assertEquals("complete", state["status"])
                    assertEquals("2000-000000${index + 1}", historyIdentifier(state))
                }
            } finally {
                cleanOwnedState()
            }
        }
    }

    /**
     * Issue 799: a report whose stored draft no longer matches the digest it was
     * reviewed under is refused at the real send boundary before any network
     * effect, while the earlier report in the batch is still sent normally.
     */
    @Test fun draftChangedAfterReviewIsRefusedBeforeAnyNetworkEffect() {
        claimSyntheticPhotos()
        MockWebServer().apply { start() }.use { server ->
            enqueueOk(server, "2000-0000001")
            try {
                launchBatch(settings(), { s ->
                    OkHttpMunicipalClient.forTesting(server.url("/"),
                        s.municipalSubscriptionKey, s.municipalUsername, s.municipalPassword)
                }) { _ -> BatchWriteAuthorizer { _, _, _, _ -> true } }
                awaitBatchScreen()
                rememberOwnedRows()
                completeOneReport(ownedIds[0], "12345678", "רכב 12345678 חונה על המדרכה בתרחיש בדיקה סינתטי ראשון")
                completeOneReport(ownedIds[1], "22345678", "רכב 22345678 חונה על המדרכה בתרחיש בדיקה סינתטי שני")
                // Change report 2's stored draft WITHOUT touching its reviewed digest:
                // the state a stale or tampered draft would leave behind.
                val context = InstrumentationRegistry.getInstrumentation().targetContext
                val db = Room.databaseBuilder(context, ReportDatabase::class.java, "report-ledger.db").build()
                try {
                    val record = runBlocking { db.reports().find(ownedIds[1]) }!!
                    assertNotNull(record.reviewedDigest)
                    val changed = io.github.reihlinstinct.reporter.ledger.DraftCodec.decode(record.draftJson)
                        .let { it.copy(address = it.address + " ב") }
                    db.openHelper.writableDatabase.execSQL(
                        "UPDATE reports SET draftJson = ? WHERE stableId = ?",
                        arrayOf(io.github.reihlinstinct.reporter.ledger.DraftCodec.encode(changed), record.stableId))
                } finally { db.close() }
                compose.onNodeWithTag("batch-send-all").performScrollTo().performClick()
                val journal = awaitJournalStatus(BatchJournal.STOPPED)
                FlowDriver(compose).screenshot("batch-digest-refused-synthetic.png")
                assertEquals(BatchReportReceipt.SENT, journal.reports[0].status)
                assertEquals(BatchReportReceipt.BLOCKED, journal.reports[1].status)
                assertEquals("NOT_READY", journal.reports[1].reason)
                // Report 1 made its 4 calls; report 2 made none, and has no state file.
                Thread.sleep(1_500)
                assertEquals(4, server.requestCount)
                assertEquals(false, File(context.noBackupFilesDir, "submissions/${ownedIds[1]}.json").exists())
            } finally {
                cleanOwnedState()
            }
        }
    }

    /**
     * Issue 799: an interrupted batch with an uncertain report is rediscovered on
     * a cold start (fresh composition, no entry intent, no saved batch id), shows
     * the uncertain row, keeps Send disabled with the explanation, and makes zero
     * network calls. Seeds only a journal file this test owns.
     */
    @Test fun coldStartRestoresUncertainBatchWithSendDisabledAndNoNetwork() {
        MockWebServer().apply { start() }.use { server ->
            val context = InstrumentationRegistry.getInstrumentation().targetContext
            val dir = File(context.noBackupFilesDir, "batches")
            org.junit.Assume.assumeTrue("A real batch journal exists; leave it untouched",
                dir.listFiles().isNullOrEmpty())
            val ownedFiles = mutableListOf<File>()
            try {
                val seeded = BatchJournalStore.create(dir, listOf("cold-r1", "cold-r2", "cold-r3"))
                ownedFiles += File(dir, seeded.batchId + ".json")
                val store = BatchJournalStore.forBatch(dir, seeded.batchId)
                seeded.reports[0].status = BatchReportReceipt.SENT
                seeded.reports[0].caseNumber = "2000-0000001"
                seeded.reports[1].status = BatchReportReceipt.UNCERTAIN
                seeded.status = BatchJournal.STOPPED
                store.save(seeded)
                val before = ownedFiles.single().readText()
                compose.setContent {
                    AppTheme {
                        AppShell(authenticate = { _, _, action -> action() }, requestCamera = { it() },
                            readSettings = { settings() }, saveSettings = {},
                            municipalClientFactory = { s ->
                                OkHttpMunicipalClient.forTesting(server.url("/"),
                                    s.municipalSubscriptionKey, s.municipalUsername, s.municipalPassword)
                            },
                            streetDirectoryLoader = { syntheticStreetDirectory() },
                            batchAuthorizerFactory = { _ -> BatchWriteAuthorizer { _, _, _, _ -> true } })
                    }
                }
                compose.waitUntil(15_000) {
                    compose.onAllNodesWithText("המשך דיווח מרובה").fetchSemanticsNodes().isNotEmpty()
                }
                FlowDriver(compose).screenshot("batch-cold-start-home-synthetic.png")
                compose.onNodeWithText("המשך דיווח מרובה").performScrollTo().performClick()
                compose.waitUntil(10_000) {
                    compose.onAllNodesWithTag("batch-send-note").fetchSemanticsNodes().isNotEmpty()
                }
                compose.onNodeWithText("התוצאה מול העירייה אינה ודאית", substring = true).assertExists()
                compose.onNodeWithTag("batch-send-all").assertIsNotEnabled()
                compose.onNodeWithText("דיווח אחד נעצר במצב לא ודאי", substring = true).assertExists()
                // The stop notice for an uncertain report must not carry the generic fix-and-retry advice.
                compose.onNodeWithTag("batch-stop-notice").assertExists()
                compose.onNodeWithText("אין לשלוח אותו שוב", substring = true).assertExists()
                assertEquals(0, compose.onAllNodesWithText("נסה שוב", substring = true).fetchSemanticsNodes().size)
                assertEquals(0, compose.onAllNodesWithText("תקן את הדיווח שנכשל", substring = true).fetchSemanticsNodes().size)
                FlowDriver(compose).screenshot("batch-cold-start-uncertain-synthetic.png")
                // The page scrolls: the warning and Back must be reachable and actually displayed.
                compose.onNodeWithTag("batch-send-note").performScrollTo().assertIsDisplayed()
                compose.onNodeWithText("חזרה").performScrollTo().assertIsDisplayed()
                FlowDriver(compose).screenshot("batch-cold-start-scrolled-synthetic.png")
                Thread.sleep(1_500)
                assertEquals(0, server.requestCount)
                assertEquals(before, ownedFiles.single().readText())
            } finally {
                ownedFiles.forEach { it.delete() }
            }
        }
    }

    /**
     * Issue 799: a corrupt journal next to a usable one is reported, not hidden, and
     * the usable batch is still restored. Owns only the two files it writes.
     */
    @Test fun corruptJournalIsAnnouncedAlongsideARestoredBatch() {
        MockWebServer().apply { start() }.use { server ->
            val context = InstrumentationRegistry.getInstrumentation().targetContext
            val dir = File(context.noBackupFilesDir, "batches")
            org.junit.Assume.assumeTrue("A real batch journal exists; leave it untouched",
                dir.listFiles().isNullOrEmpty())
            val ownedFiles = mutableListOf<File>()
            try {
                val good = BatchJournalStore.create(dir, listOf("corrupt-r1", "corrupt-r2"))
                ownedFiles += File(dir, good.batchId + ".json")
                // Unique name reserved atomically: createNewFile succeeds only if no such file
                // existed, and the file is tracked as owned only after that success.
                val broken = File(dir, "corrupt-" + java.util.UUID.randomUUID() + ".json")
                check(broken.createNewFile()) { "could not reserve a unique corrupt-journal file" }
                ownedFiles += broken
                broken.writeText("{\"version\": 1")
                compose.setContent {
                    AppTheme {
                        AppShell(authenticate = { _, _, action -> action() }, requestCamera = { it() },
                            readSettings = { settings() }, saveSettings = {},
                            streetDirectoryLoader = { syntheticStreetDirectory() },
                            batchAuthorizerFactory = { _ -> BatchWriteAuthorizer { _, _, _, _ -> true } })
                    }
                }
                compose.waitUntil(15_000) {
                    compose.onAllNodesWithText("המשך דיווח מרובה").fetchSemanticsNodes().isNotEmpty()
                }
                compose.onNodeWithText("לא ניתן לקרוא רישום של שליחה מרובה", substring = true).assertExists()
                FlowDriver(compose).screenshot("batch-corrupt-journal-notice-synthetic.png")
                assertEquals(0, server.requestCount)
            } finally {
                ownedFiles.forEach { it.delete() }
            }
        }
    }

    /** Issue 799: an active batch whose journal disappears or is corrupt shows an explicit error page, never blank. */
    @Test fun unreadableActiveJournalShowsExplicitErrorPageNotBlank() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val dir = File(context.noBackupFilesDir, "batches")
        org.junit.Assume.assumeTrue("A real batch journal exists; leave it untouched",
            dir.listFiles().isNullOrEmpty())
        val ownedFiles = mutableListOf<File>()
        try {
            val seeded = BatchJournalStore.create(dir, listOf("lost-r1", "lost-r2"))
            ownedFiles += File(dir, seeded.batchId + ".json")
            compose.setContent {
                AppTheme {
                    AppShell(authenticate = { _, _, action -> action() }, requestCamera = { it() },
                        readSettings = { settings() }, saveSettings = {},
                        streetDirectoryLoader = { syntheticStreetDirectory() },
                        batchAuthorizerFactory = { _ -> BatchWriteAuthorizer { _, _, _, _ -> true } })
                }
            }
            compose.waitUntil(15_000) {
                compose.onAllNodesWithText("המשך דיווח מרובה").fetchSemanticsNodes().isNotEmpty()
            }
            // Corrupt the file after discovery, then open the batch: the refresh fails.
            File(dir, seeded.batchId + ".json").writeText("not json")
            compose.onNodeWithText("המשך דיווח מרובה").performScrollTo().performClick()
            compose.waitUntil(10_000) {
                compose.onAllNodesWithTag("batch-unreadable").fetchSemanticsNodes().isNotEmpty()
            }
            FlowDriver(compose).screenshot("batch-unreadable-page-synthetic.png")
        } finally {
            ownedFiles.forEach { it.delete() }
        }
    }

    /**
     * Layout robustness: a long batch (12 rows, uncertain in the middle) must not push the
     * outcome notice, the disabled-send reason or Back out of reach. The stop notice is shown
     * above the rows; the send note and Back are reached by scrolling and must be displayed.
     */
    @Test fun longUncertainBatchKeepsNoticeNoteAndBackReachable() {
        MockWebServer().apply { start() }.use { server ->
            val context = InstrumentationRegistry.getInstrumentation().targetContext
            val dir = File(context.noBackupFilesDir, "batches")
            org.junit.Assume.assumeTrue("A real batch journal exists; leave it untouched",
                dir.listFiles().isNullOrEmpty())
            val ownedFiles = mutableListOf<File>()
            try {
                val ids = (1..12).map { "long-r$it" }
                val seeded = BatchJournalStore.create(dir, ids)
                ownedFiles += File(dir, seeded.batchId + ".json")
                seeded.reports.take(5).forEach { it.status = BatchReportReceipt.SENT; it.caseNumber = "2000-00000" + it.stableId.takeLast(2) }
                seeded.reports[5].status = BatchReportReceipt.UNCERTAIN
                seeded.status = BatchJournal.STOPPED
                BatchJournalStore.forBatch(dir, seeded.batchId).save(seeded)
                val before = ownedFiles.single().readText()
                compose.setContent {
                    AppTheme {
                        AppShell(authenticate = { _, _, action -> action() }, requestCamera = { it() },
                            readSettings = { settings() }, saveSettings = {},
                            municipalClientFactory = { s ->
                                OkHttpMunicipalClient.forTesting(server.url("/"),
                                    s.municipalSubscriptionKey, s.municipalUsername, s.municipalPassword)
                            },
                            streetDirectoryLoader = { syntheticStreetDirectory() },
                            batchAuthorizerFactory = { _ -> BatchWriteAuthorizer { _, _, _, _ -> true } })
                    }
                }
                compose.waitUntil(15_000) {
                    compose.onAllNodesWithText("המשך דיווח מרובה").fetchSemanticsNodes().isNotEmpty()
                }
                compose.onNodeWithText("המשך דיווח מרובה").performScrollTo().performClick()
                compose.waitUntil(10_000) {
                    compose.onAllNodesWithTag("batch-stop-notice").fetchSemanticsNodes().isNotEmpty()
                }
                compose.onNodeWithTag("batch-stop-notice").assertIsDisplayed()
                FlowDriver(compose).screenshot("batch-long-uncertain-top-synthetic.png")
                compose.onNodeWithTag("batch-send-all").performScrollTo().assertIsNotEnabled()
                compose.onNodeWithTag("batch-send-note").performScrollTo().assertIsDisplayed()
                compose.onNodeWithText("חזרה").performScrollTo().assertIsDisplayed()
                FlowDriver(compose).screenshot("batch-long-uncertain-bottom-synthetic.png")
                Thread.sleep(1_000)
                assertEquals(0, server.requestCount)
                assertEquals(before, ownedFiles.single().readText())
            } finally {
                ownedFiles.forEach { it.delete() }
            }
        }
    }
}
