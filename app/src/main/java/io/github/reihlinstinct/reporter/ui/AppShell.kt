package io.github.reihlinstinct.reporter.ui

import android.graphics.BitmapFactory
import android.net.Uri
import android.util.Log
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.activity.compose.BackHandler
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import io.github.reihlinstinct.reporter.BuildConfig
import io.github.reihlinstinct.reporter.EntrySignal
import io.github.reihlinstinct.reporter.EntryIntents
import io.github.reihlinstinct.reporter.capture.CaptureScreen
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.core.SendGate
import io.github.reihlinstinct.reporter.evidence.EvidenceReader
import io.github.reihlinstinct.reporter.evidence.GalleryImport
import io.github.reihlinstinct.reporter.evidence.MultiPhotoImport
import io.github.reihlinstinct.reporter.i18n.LanguageResolver
import io.github.reihlinstinct.reporter.i18n.ProvideStrings
import io.github.reihlinstinct.reporter.i18n.Strings
import io.github.reihlinstinct.reporter.i18n.rememberAppCatalog
import io.github.reihlinstinct.reporter.i18n.rememberLanguageController
import io.github.reihlinstinct.reporter.i18n.systemLanguageCode
import io.github.reihlinstinct.reporter.ledger.ReportDatabase
import io.github.reihlinstinct.reporter.ledger.ReportRecord
import io.github.reihlinstinct.reporter.municipal.FileSubmissionStateStore
import io.github.reihlinstinct.reporter.municipal.historyIdentifier
import io.github.reihlinstinct.reporter.municipal.MunicipalClient
import io.github.reihlinstinct.reporter.municipal.OkHttpMunicipalClient
import io.github.reihlinstinct.reporter.municipal.MunicipalInputException
import io.github.reihlinstinct.reporter.municipal.StreetDirectory
import io.github.reihlinstinct.reporter.municipal.SubmissionCoordinator
import io.github.reihlinstinct.reporter.security.ReporterSettings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/** Cap on reports in one multi-report batch: a local intake limit, not a city-API claim. */
private const val BATCH_MAX_REPORTS = 10

@Composable
fun AppShell(
    authenticate: (title: String, subtitle: String, action: () -> Unit) -> Unit,
    // Issue #260: true when the device has a lockscreen credential, so the
    // unlock gate can actually run. Default true keeps test shells unchanged;
    // production (MainActivity) passes the real KeyguardManager check.
    hasDeviceCredential: () -> Boolean = { true },
    requestCamera: (() -> Unit) -> Unit,
    readSettings: () -> ReporterSettings?,
    saveSettings: (ReporterSettings) -> Unit,
    entry: State<EntrySignal?> = mutableStateOf(null),
    // Issue #187: one-time first-run welcome. Defaults keep existing call
    // sites (tests included) on the plain shell.
    showFirstRun: Boolean = false,
    onFirstRunDone: () -> Unit = {},
    // Test-only seam (FullFlowE2eTest): instrumented tests point the
    // submission client at an on-device loopback stub. App code passes
    // nothing; the production client keeps its pinned municipal base URL.
    municipalClientFactory: ((ReporterSettings) -> MunicipalClient)? = null,
    // Test-only in-memory lookup. Production always uses the normal loader,
    // including its file pin; a stub test never overwrites installed data.
    streetDirectoryLoader: (() -> StreetDirectory)? = null,
    registryLookup: RegistryLookup? = null,
    // Test-only seams (AppShellMultiPhotoDeviceTest): production launches the
    // system photo picker and the real CameraX screen. A device test delivers
    // the picker result through the same recipient-bound result path and drives
    // a synthetic capture surface; null keeps the real implementations.
    pickAdditionalPhotos: (((List<Uri>) -> Unit) -> Unit)? = null,
    captureScreen: (@Composable ((File) -> Unit, () -> Unit) -> Unit)? = null,
    // Multi-report batch send gate (native batch flow): the authorizer of the
    // shared remote batch journal. Production passes NOTHING: the remote
    // transport is not wired or reviewed yet, so the batch send-all action
    // stays disabled with a visible note. The synthetic device E2E passes an
    // in-memory journal; see docs/NATIVE_MULTI_REPORT.md.
    batchAuthorizerFactory: ((reportId: String) -> io.github.reihlinstinct.reporter.municipal.BatchWriteAuthorizer)? = null,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val database = remember { ReportDatabase.open(context) }
    DisposableEffect(Unit) { onDispose { database.close() } }
    // Issue #115: the UI language comes from "ui-prefs" (no authentication) and switches
    // text and layout direction live through ProvideStrings below.
    val networkOnline = rememberNetworkOnline()
    val topicRepository = remember(context) { io.github.reihlinstinct.reporter.municipal.CityTopicRepository(context) }
    var topicSnapshot by remember { mutableStateOf(topicRepository.snapshot()) }
    var topicsLoading by remember { mutableStateOf(false) }
    var topicsConnection by remember { mutableStateOf(false) }
    val topicAliases = remember(context) {
        val root = org.json.JSONObject(context.assets.open("taxonomy/topic_aliases.json").bufferedReader().use { it.readText() })
        root.keys().asSequence().associateWith { code -> root.getJSONArray(code).let { a -> (0 until a.length()).map { a.getString(it) } } }
    }
    val catalog = rememberAppCatalog()
    val languageController = rememberLanguageController()
    val selectedLanguage by languageController.selected.collectAsState()
    val language = LanguageResolver.activeLanguage(catalog, selectedLanguage, systemLanguageCode())
    val strings = remember(catalog, language.code) { Strings(catalog, language.code) }
    var setupStarted by rememberSaveable { mutableStateOf(false) }
    var setupError by remember { mutableStateOf("") }
    // #358 part 2: after a rotation the open report comes back from the process-memory holder (never from a Bundle).
    val rotated = remember { ReviewRotationState.takeShell() }
    var page by remember { mutableStateOf(if (rotated != null) "review" else "home") }
    var profile by remember { mutableStateOf<ReporterSettings?>(null) }
    // Server receipt line for the success screen (case number in every build, extra references in debug).
    var submittedReceipt by remember { mutableStateOf<String?>(null) }
    var sentDetail by remember { mutableStateOf<SentReportDetail?>(null) }
    // Multi-report batch state: the journal file under noBackupFilesDir/batches/
    // is the source of truth; batchUi is its loaded copy for the batch screen.
    var activeBatchId by rememberSaveable { mutableStateOf<String?>(null) }
    var batchUi by remember { mutableStateOf<io.github.reihlinstinct.reporter.municipal.BatchJournal?>(null) }
    var batchRunning by remember { mutableStateOf(false) }
    var pendingBatchImport by remember { mutableStateOf<List<Pair<File, io.github.reihlinstinct.reporter.core.Evidence>>?>(null) }
    // Where Review's back arrow returns: a record opened from the batch screen
    // returns to it; every other opener keeps the existing home default.
    var reviewReturn by remember { mutableStateOf("home") }
    val batchesDir = remember { File(context.noBackupFilesDir, "batches") }
    // True when the active batch's journal could not be read (missing, corrupt or I/O
    // failure). The batch page then says so instead of rendering blank (issue 799).
    var batchLoadFailed by remember { mutableStateOf(false) }
    fun refreshBatch() {
        val id = activeBatchId ?: return
        scope.launch(Dispatchers.Main) {
            val loaded = withContext(Dispatchers.IO) {
                runCatching { io.github.reihlinstinct.reporter.municipal.BatchJournalStore.forBatch(batchesDir, id).load() }.getOrNull()
            }
            batchLoadFailed = loaded == null
            // A failed read keeps the last copy in memory but the batch page shows the error
            // instead of that possibly stale copy.
            if (loaded != null) batchUi = loaded
        }
    }
    LaunchedEffect(activeBatchId) { refreshBatch() }
    var draft by remember { mutableStateOf<ReviewDraft?>(rotated?.draft) }
    var original by remember { mutableStateOf<File?>(rotated?.original) }
    var revision by remember { mutableLongStateOf(rotated?.revision ?: 0L) }
    val shellActivity = context.findActivity()
    val holdShell by rememberUpdatedState { if (page == "review") draft?.let { ReviewRotationState.holdShell(ReviewRotationState.Shell(it, original, revision)) } }
    DisposableEffect(Unit) { onDispose { if (shellActivity?.isChangingConfigurations == true) holdShell() } }
    // Any page other than Review ends the hold, so a rotation never leaves personal fields parked.
    var previousRecoveryPage by remember { mutableStateOf(page) }
    LaunchedEffect(page) {
        if (page != "review") ReviewRotationState.clear()
        // Initial home after process death is not an exit from Review: retain the checkpoint for
        // explicit authenticated reopen. Only an observed Review -> another page transition retires it.
        if (previousRecoveryPage == "review" && page != "review") {
            io.github.reihlinstinct.reporter.security.ReviewRecoveryOwner.controller?.terminal()
        }
        previousRecoveryPage = page
    }
    var records by remember { mutableStateOf<List<ReportRecord>>(emptyList()) }
    var saving by remember { mutableStateOf(false) }
    suspend fun reload() = withContext(Dispatchers.Main) {
        records = withContext(Dispatchers.IO) { database.reports().all() }
    }
    LaunchedEffect(Unit) {
        reload()
        // A copy whose import never finished (rotation or process kill while
        // the location dialog was open, a failed reserve) has no ledger row:
        // sweep any original the ledger does not reference.
        withContext(Dispatchers.IO) {
            try {
                // Ledger rows' relative paths; GalleryImport compares only the file names.
                val referenced = (database.reports().all().map { it.originalRelativePath } +
                    database.reports().allClaims().map { it.originalRelativePath }).toSet()
                GalleryImport.sweepUnreferenced(File(context.noBackupFilesDir, "originals"), referenced)
            } catch (_: Exception) {}
        }
    }
    var status by remember { mutableStateOf("") }
    // Cold start (issue 799): activeBatchId is only saved instance state and
    // does not survive process death, so an interrupted or uncertain batch
    // would vanish from the UI. Rediscover the newest unfinished one from the
    // durable journal files. Declared after `status` so it can report corruption.
    LaunchedEffect(Unit) {
        // Runs even when a batch id was restored, so corruption elsewhere in the
        // journal directory is reported in that state too.
        val found = withContext(Dispatchers.IO) {
            runCatching { io.github.reihlinstinct.reporter.municipal.BatchJournalStore.discoverIncomplete(batchesDir) }.getOrNull()
        }
        if (found == null) { status = strings.t("shell.batch.unreadable_journal"); return@LaunchedEffect }
        val journal = found.journal
        // Only the newest unfinished batch is rediscovered; older unfinished ones are
        // a known limit (not listed in the UI).
        if (journal != null && activeBatchId == null) activeBatchId = journal.batchId
        // Corruption is never hidden, with or without a usable journal.
        if (found.unreadable > 0) status = strings.t("shell.batch.unreadable_journal")
    }
    var pendingImport by remember { mutableStateOf<File?>(null) }
    // M-B submission state (issue #153): one attempt per user action, device
    // unlock at every submit (owner 19:49; no master toggle), durable
    // per-report municipal state under noBackupFilesDir/submissions/.
    var streetsDirectory by remember { mutableStateOf<StreetDirectory?>(null) }
    var submitting by remember { mutableStateOf(false) }
    var submissionNote by remember(draft?.evidence?.stableId) { mutableStateOf("") }
    val onlineAddresses = remember(context) { io.github.reihlinstinct.reporter.municipal.OnlineStreetDirectory(context) }
    fun loadStreetDirectory(street: String): StreetDirectory = onlineAddresses.loadForStreets(listOf(street))
    var addressToolsStatus by remember { mutableStateOf("") }
    var addressToolsBusy by remember { mutableStateOf(false) }
    fun addressAction(successKey: String = "settings.address.updated", action: () -> Unit) {
        if (addressToolsBusy) return
        addressToolsBusy = true
        scope.launch(Dispatchers.Main) {
            val ok = withContext(Dispatchers.IO) { runCatching { action() }.isSuccess }
            streetsDirectory = null
            addressToolsStatus = if (ok) when (successKey) {
                "settings.address.cleared" -> strings.t("settings.address.cleared")
                else -> strings.t("settings.address.updated")
            } else strings.t("settings.address.failed")
            addressToolsBusy = false
        }
    }
    val importAddressFile = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) addressAction {
            context.contentResolver.openInputStream(uri).use { input ->
                requireNotNull(input) { "Address input unavailable" }
                onlineAddresses.importLocal(input)
            }
        }
    }
    fun submitReport(shown: ReviewDraft, outgoing: io.github.reihlinstinct.reporter.evidence.OutgoingImage?) {
        // Runs 42853563754 / 42880867432: the send tap never reached the
        // submit path. Log every gate so the next live run shows exactly
        // where a tap stops (or that it never arrived - see the ReviewScreen
        // onClick log).
        Log.i("SUBMIT_FLOW", "submitReport entered: submitting=$submitting")
        // Several photos are reviewed and stored, but the multi-photo send is not wired (issue 751). Never send only
        // the first photo of a report the person reviewed as a set.
        if (shown.extraPhotos.isNotEmpty() || draft?.extraPhotos?.isNotEmpty() == true) {
            status = strings.t("shell.photos.send_blocked"); return
        }
        if (submitting) {
            Log.i("SUBMIT_FLOW", "submitReport ignored: submitting already true")
            return
        }
        // Send is the single confirmation (owner instruction 2026-11-10,
        // phonemsg 01M73E6E2S6AZP46K75QS2S1WY): no approval latch. The gate
        // is that the shown draft is complete; the exact shown draft is
        // persisted below before the first network call, so a failed or
        // dropped save never sends stale text (issue #153's M-B property).
        if (!SendGate.readyToSend(shown) || !io.github.reihlinstinct.reporter.core.PlatePolicy.descriptionContainsPlate(shown)) {
            Log.i("SUBMIT_FLOW", "submitReport blocked: draft not ready")
            submissionNote = strings.t("shell.submit.blocked.not_ready")
            return
        }
        // #201: never fall back to the original when preview preparation failed
        // or is still running. Send uses this exact displayed derivative.
        if (outgoing == null || outgoing.originalHash != shown.evidence.originalSha256) {
            submissionNote = municipalOutcomeText(strings, SubmissionCoordinator.Outcome.Blocked(
                SubmissionCoordinator.Reason.INPUT_INVALID, "outgoing image not ready"))
            return
        }
        // Issue #260: without a device credential the unlock intent is null
        // and the gate would swallow the tap silently; block with a note.
        if (!hasDeviceCredential()) {
            Log.i("SUBMIT_FLOW", "submitReport blocked: no device credential")
            submissionNote = strings.t("shell.submit.no_device_lock")
            return
        }
        Log.i("SUBMIT_FLOW", "submitReport requesting device-credential authenticate")
        // Device unlock gates every submit (owner 19:49), reusing the same
        // device-credential flow that protects the settings screen. The
        // prompt states what the unlock authorises: sending this report.
        authenticate(strings.t("shell.unlock.submit_title"),
            strings.t("shell.unlock.submit_subtitle")) {
            Log.i("SUBMIT_FLOW", "submitReport authenticate callback: setting submitting=true")
            // Recovery never survives the authenticated start of a submission attempt.
            io.github.reihlinstinct.reporter.security.ReviewRecoveryOwner.controller?.terminal()
            submitting = true
            submissionNote = strings.t("shell.submit.sending")
            scope.launch(Dispatchers.Main) {
                // Persist the exact shown draft before anything network-bound
                // unless it is already the last saved copy; a failed save
                // blocks the send instead of sending stale text.
                if (shown != draft) {
                    val stored = withContext(Dispatchers.IO) {
                        try {
                            database.reports().store(shown.evidence.stableId, revision,
                                io.github.reihlinstinct.reporter.ledger.DraftCodec.encode(shown), shown.digest()) == 1
                        } catch (_: Exception) { false }
                    }
                    if (!stored) {
                        Log.i("SUBMIT_FLOW", "submitReport blocked: DRAFT_NOT_SAVED")
                        submissionNote = strings.t("shell.submit.draft_not_saved")
                        submitting = false
                        return@launch
                    }
                    revision += 1
                    draft = shown
                    reload()
                }
                Log.i("SUBMIT_FLOW", "submitReport shown draft persisted")
                var passportReviewDraft: ReviewDraft? = null
                val outcome = withContext(Dispatchers.IO) {
                    try {
                        val settings = readSettings()
                            ?: return@withContext SubmissionCoordinator.Outcome.Blocked(
                                SubmissionCoordinator.Reason.MISSING_CREDENTIALS, "settings unreadable")
                        if (!io.github.reihlinstinct.reporter.municipal.PassportSubmission.hasReviewedDisclosure(shown.exactHebrewText, settings)) {
                            if (io.github.reihlinstinct.reporter.municipal.PassportSubmission.validProfile(settings)) {
                                val updated = shown.edit(text = io.github.reihlinstinct.reporter.municipal.PassportSubmission.reconcileDisclosure(shown.exactHebrewText, settings))
                                check(database.reports().store(updated.evidence.stableId, revision,
                                    io.github.reihlinstinct.reporter.ledger.DraftCodec.encode(updated),
                                    updated.digest().takeIf { updated.isReady() }) == 1)
                                passportReviewDraft = updated
                            }
                            return@withContext SubmissionCoordinator.Outcome.Blocked(
                                SubmissionCoordinator.Reason.PASSPORT_DISCLOSURE_REQUIRED, "passport disclosure must be saved before sending")
                        }
                        // Regional directories are scoped to this address. Never reuse one for a later report.
                        val directory = streetDirectoryLoader?.invoke()
                            ?: loadStreetDirectory(SubmissionCoordinator.splitAddress(shown.address)?.first
                                ?: error("Address requires street and house"))
                        val file = original
                            ?: return@withContext SubmissionCoordinator.Outcome.Blocked(
                                SubmissionCoordinator.Reason.INPUT_INVALID, "missing original")
                        SubmissionCoordinator(
                            municipalClientFactory ?: { s ->
                                OkHttpMunicipalClient(
                                    subscriptionKey = s.municipalSubscriptionKey,
                                    username = s.municipalUsername,
                                    password = s.municipalPassword,
                                    diagnostic = { diagnostic -> io.github.reihlinstinct.reporter.security.EncryptedResponseLog(context)
                                        .append(shown.evidence.stableId, diagnostic) }) },
                            directory,
                            { id -> FileSubmissionStateStore.forReport(
                                File(context.noBackupFilesDir, "submissions"), id) },
                            activeTopicCodes = { topicRepository.topics().map { it.code }.toSet() },
                            afterSuccessfulSubmission = { client, token ->
                                scope.launch(Dispatchers.IO) {
                                    topicRepository.afterSuccess(client, token)
                                    val refreshed = topicRepository.snapshot()
                                    withContext(Dispatchers.Main) { topicSnapshot = refreshed }
                                }
                            },
                        ).submit(shown, settings, file,
                            SubmissionCoordinator.OutgoingPhoto(outgoing.jpeg, outgoing.originalHash))
                    } catch (e: io.github.reihlinstinct.reporter.municipal.AddressLookupMismatchException) {
                        SubmissionCoordinator.Outcome.Blocked(
                            SubmissionCoordinator.Reason.LOOKUP_MISMATCH,
                            "lookup is outdated or modified")
                    } catch (e: MunicipalInputException) {
                        SubmissionCoordinator.Outcome.Blocked(
                            SubmissionCoordinator.Reason.LOOKUP_NOT_INSTALLED,
                            e.message ?: "lookup not installed")
                    } catch (e: Exception) {
                        // A local crash is NOT a municipal answer: log the
                        // class name only and label the failure as local.
                        Log.w("AppShell", "submission crashed: " + e.javaClass.simpleName)
                        SubmissionCoordinator.Outcome.Blocked(
                            SubmissionCoordinator.Reason.LOCAL_FAILURE,
                            e.javaClass.simpleName)
                    }
                }
                passportReviewDraft?.let { updated -> revision += 1; draft = updated; reload() }
                // Fixed reason codes only, never reporter values or municipal details.
                Log.i("SUBMIT_FLOW", "submitReport outcome=" + when (outcome) {
                    is SubmissionCoordinator.Outcome.Blocked -> outcome.reason.name
                    is SubmissionCoordinator.Outcome.Submitted -> "SUBMITTED"
                    is SubmissionCoordinator.Outcome.AlreadySubmitted -> "ALREADY_SUBMITTED"
                })
                submissionNote = municipalOutcomeText(strings, outcome)
                if (outcome is SubmissionCoordinator.Outcome.Submitted ||
                    outcome is SubmissionCoordinator.Outcome.AlreadySubmitted) {
                    status = submissionNote
                    topicSnapshot = topicRepository.snapshot()
                    if (outcome is SubmissionCoordinator.Outcome.Submitted) {
                        submittedReceipt = submittedReceiptText(strings, outcome, BuildConfig.DEBUG)
                        page = "submitted"
                    }
                }
                submitting = false
            }
        }
    }
    fun saveDraft(shown: ReviewDraft) {
        // A busy refusal must be VISIBLE: while another ledger operation is in flight the
        // edit is not stored, and the person has to know that instead of trusting a silent no-op.
        if (saving) { status = strings.t("shell.status.busy"); return }
        // The photo list is owned by the ledger claims and the last stored draft, never by the edit screen's
        // older copy: an edit made before photos were added must not drop or resurrect any photo.
        val value = draft?.takeIf { it.evidence == shown.evidence }?.let { shown.copy(extraPhotos = it.extraPhotos) } ?: shown
        saving = true
        scope.launch(Dispatchers.Main) {
            try {
                val updated = withContext(Dispatchers.IO) {
                    database.reports().store(value.evidence.stableId, revision,
                        io.github.reihlinstinct.reporter.ledger.DraftCodec.encode(value),
                        value.digest().takeIf { value.isReady() })
                }
                check(updated == 1)
                io.github.reihlinstinct.reporter.security.ReviewRecoveryOwner.controller?.terminal()
                revision += 1
                draft = value; status = strings.t("shell.status.draft_saved")
                reload()
            } catch (_: Exception) { status = strings.t("shell.status.draft_save_failed") }
            finally { saving = false }
        }
    }
    fun openSettings() {
        // Issue #295: same silent swallow as the save path - on a lock-less
        // device the הגדרות tap opened nothing and said nothing.
        if (!hasDeviceCredential()) { status = strings.t("shell.submit.no_device_lock"); return }
        authenticate(strings.t("shell.unlock.settings_title"), strings.t("shell.unlock.settings_subtitle")) {
            try { profile = readSettings(); page = "settings" }
            catch (_: Exception) { status = strings.t("shell.status.settings_read_failed") }
        }
    }
    var pendingCategory by remember { mutableStateOf<String?>(null) }
    // True only while the camera is open to ADD a shot to the current draft (not to start a new report).
    var appendCamera by remember { mutableStateOf(false) }
    // The picker/camera result belongs to the draft it was LAUNCHED for: while the system
    // picker or camera is up the person can back out or open another record, so the
    // recipient draft's id is captured at launch and checked when the result arrives.
    var pendingPhotoRecipient by remember { mutableStateOf<String?>(null) }
    // The hint lives only for one camera session: it is cleared on any page other than the
    // camera (system Back, bottom nav, another entry) and is read only by a camera capture.
    LaunchedEffect(page) { if (page != "camera") { pendingCategory = null; appendCamera = false } }
    fun startReview(file: File, usePhotoLocation: Boolean = true, categoryHint: String? = null) {
        io.github.reihlinstinct.reporter.security.ReviewRecoveryOwner.controller?.terminal()
        // One-shot starting choice from the assistant entry; the person can change it in review.
        val startSubject = categoryHint?.let { code ->
            io.github.reihlinstinct.reporter.core.ReportCategory.from(code)?.let { "municipal:" + it.municipalSubjectCode }
        }.orEmpty()
        scope.launch(Dispatchers.Main) {
            try {
                var evidence = withContext(Dispatchers.IO) { EvidenceReader().read(file) }
                if (!usePhotoLocation && (evidence.latitude != null || evidence.longitude != null)) {
                    evidence = evidence.copy(latitude = null, longitude = null)
                }
                // Stable codes, translated when the review screen shows them (issue #115 PR-2b).
                val missing = initialReviewWarnings(evidence)
                try {
                    withContext(Dispatchers.IO) {
                        database.reports().reserveChecked(ReportRecord(evidence.stableId, evidence.originalSha256,
                            "originals/${file.name}", 0,
                            io.github.reihlinstinct.reporter.ledger.DraftCodec.encode(ReviewDraft(evidence, "", "", startSubject, "", missing)), null))
                    }
                } catch (e: Exception) {
                    // The reserve failed (for example a duplicate original), so
                    // the copied file has no ledger row: delete it rather than
                    // leave an EXIF-carrying original orphaned on disk.
                    withContext(Dispatchers.IO) { GalleryImport.deleteOrphaned(file) }
                    throw e
                }
                original = file; revision = 0
                draft = ReviewDraft(evidence, "", "", startSubject, "", missing)
                reload(); page = "review"
            } catch (e: Exception) {
                Log.w("AppShell", "review start failed", e)
                status = strings.t("shell.status.evidence_duplicate_or_unsaved"); page = "home"
            }
        }
    }
    fun openRecord(record: ReportRecord, from: String = "home") {
        try {
            val decoded = io.github.reihlinstinct.reporter.ledger.DraftCodec.decode(record.draftJson)
            val file = File(context.noBackupFilesDir, record.originalRelativePath)
            check(decoded.evidence.stableId == record.stableId && decoded.evidence.originalSha256 == record.originalSha256)
            check(file.canonicalPath.startsWith(context.noBackupFilesDir.canonicalPath + "/") && file.isFile)
            check(EvidenceReader().read(file, record.stableId).originalSha256 == record.originalSha256)
            // Tab review (#266): assign draft/original/revision only after every
            // check passes. The old order set draft first, so a failed check
            // paired the tapped record's draft with the PREVIOUS record's
            // original photo and revision - and Continue could send that mix.
            draft = decoded; original = file; revision = record.revision; reviewReturn = from; page = "review"
        } catch (_: Exception) { status = strings.t("shell.status.evidence_restore_failed") }
    }
    // The system photo picker needs no permissions (no camera, no location).
    // EXIF time and GPS, when present, come from the picked original bytes.
    // One import pipeline for the system picker and the share-sheet target
    // (issue #149): copy bytes, read EXIF from the copy, confirm location use.
    fun importShared(uri: Uri) {
        scope.launch(Dispatchers.Main) {
            var copied: File? = null
            try {
                val file = withContext(Dispatchers.IO) {
                    GalleryImport.copyToOriginals({ context.contentResolver.openInputStream(uri) },
                        File(context.noBackupFilesDir, "originals"))
                }
                copied = file
                val hasGps = withContext(Dispatchers.IO) { EvidenceReader().read(file).latitude != null }
                if (hasGps) pendingImport = file else startReview(file)
            } catch (e: Exception) {
                Log.w("AppShell", "shared/gallery image import failed", e)
                copied?.let { orphan -> withContext(Dispatchers.IO) { GalleryImport.deleteOrphaned(orphan) } }
                status = strings.t("shell.status.image_read_failed")
            }
        }
    }
    // Additional photos for the CURRENT draft: the whole selection is copied, read and claimed in one SQLite
    // transaction against the revision it started from, or nothing is kept (every copied file is deleted).
    fun addPhotos(uris: List<Uri>, capturedTemp: File? = null, recipientId: String?) {
        val open = draft
        if (open == null || !DraftPhotoCompletion.recipientMatches(open.evidence.stableId, recipientId)) {
            // The bound recipient is gone (closed, recreated, or the person switched records).
            // ALWAYS announced, with a neutral retry message that misattributes nothing to the
            // record on screen; only the uncommitted camera copy is dropped, never a claimed original.
            status = strings.t(DraftPhotoCompletion.immediateRefusalMessageKey(open?.evidence?.stableId, recipientId))
            capturedTemp?.let { GalleryImport.deleteOrphaned(it) }
            return
        }
        val current = open
        val startRevision = revision
        // Visible busy refusal for the MATCHING open draft: a dropped picker selection (or a
        // deleted camera copy) is announced, never swallowed.
        if (saving) { status = strings.t("shell.status.busy"); capturedTemp?.let { GalleryImport.deleteOrphaned(it) }; return }
        saving = true
        scope.launch(Dispatchers.Main) {
            try {
                val prepared = withContext(Dispatchers.IO) {
                    val dir = File(context.noBackupFilesDir, "originals")
                    val owned = (database.reports().all().map { it.originalSha256 } +
                        database.reports().allClaims().map { it.originalSha256 }).toSet()
                    MultiPhotoImport.prepare(uris, current.photoSet().photos.map { it.originalSha256 }.toSet(), { it in owned },
                        copy = { uri -> GalleryImport.copyToOriginals({ context.contentResolver.openInputStream(uri) }, dir) },
                        // Extra photos never contribute a location: the report's place is the primary photo's, confirmed in review.
                        read = { EvidenceReader().read(it).let { e -> e.copy(latitude = null, longitude = null) } },
                        delete = { GalleryImport.deleteOrphaned(it) })
                }
                when (prepared) {
                    is MultiPhotoImport.Prepared.Refused -> {
                        // The refusal belongs to the record+revision this import started on: over a
                        // switched or advanced draft it would misattribute A's refusal, so none shows.
                        if (DraftPhotoCompletion.announcesFailure(draft?.evidence?.stableId, revision, current.evidence.stableId, startRevision)) {
                            status = when (prepared.reason) {
                                MultiPhotoImport.Reason.NO_CAPACITY -> strings.t("shell.photos.limit_reached")
                                MultiPhotoImport.Reason.ALREADY_IN_REPORT, MultiPhotoImport.Reason.DUPLICATE_IN_SELECTION,
                                MultiPhotoImport.Reason.OWNED_BY_OTHER_REPORT -> strings.t("shell.photos.duplicate")
                                else -> strings.t("shell.photos.import_failed")
                            }
                        }
                    }
                    is MultiPhotoImport.Prepared.Ready -> {
                        // Commit + narrow discard live in commitPreparedPhotos: the copies are
                        // deleted only while the ledger has NOT claimed them. Anything failing
                        // after the commit (UI state, reload, cancellation) never deletes the
                        // now-claimed originals.
                        val updated = commitPreparedPhotos(database, current, startRevision, prepared) { GalleryImport.deleteOrphaned(it) }
                        // Apply the in-memory update only while the open draft is still the exact
                        // record AND revision this add started on; otherwise the ledger already
                        // holds the truth and the open record belongs to a newer state.
                        val applyTo = DraftPhotoCompletion.applicationFor(draft?.evidence?.stableId, revision, current.evidence.stableId, startRevision)
                        if (applyTo != null) { revision = applyTo; draft = updated }
                        // Announce only on the draft the result was applied to: over a switched
                        // record a "photos added" banner would describe A while showing B.
                        if (DraftPhotoCompletion.announcesCompletion(applyTo)) {
                            status = if (prepared.trimmedBy > 0) strings.t("shell.photos.limit_reached") else strings.t("shell.photos.added")
                        }
                        reload()
                    }
                }
            } catch (e: Exception) {
                Log.w("AppShell", "adding photos failed", e)
                if (DraftPhotoCompletion.announcesFailure(draft?.evidence?.stableId, revision, current.evidence.stableId, startRevision)) {
                    status = strings.t("shell.photos.import_failed")
                }
            } finally {
                // The camera file is only the source: the claimed copy is the one kept, on success and on refusal.
                capturedTemp?.let { withContext(Dispatchers.IO) { GalleryImport.deleteOrphaned(it) } }
                saving = false
            }
        }
    }
    fun removePhoto(photoId: String) {
        val current = draft ?: return
        val startRevision = revision
        val target = current.extraPhotos.firstOrNull { it.evidence.stableId == photoId } ?: return
        // The tap came from THIS draft's strip, so a busy refusal here is attributable and visible.
        if (saving) { status = strings.t("shell.status.busy"); return }
        saving = true
        scope.launch(Dispatchers.Main) {
            try {
                val updated = commitRemovedPhoto(database, current, startRevision, target, context.noBackupFilesDir) { GalleryImport.deleteOrphaned(it) }
                // Same binding as addPhotos: apply the result only to the exact record+revision
                // this removal started on, never to a draft the person switched to meanwhile.
                val applyTo = DraftPhotoCompletion.applicationFor(draft?.evidence?.stableId, revision, current.evidence.stableId, startRevision)
                if (applyTo != null) { revision = applyTo; draft = updated }
                if (DraftPhotoCompletion.announcesCompletion(applyTo)) status = strings.t("shell.photos.removed")
                reload()
            } catch (e: Exception) {
                Log.w("AppShell", "removing photo failed", e)
                if (DraftPhotoCompletion.announcesFailure(draft?.evidence?.stableId, revision, current.evidence.stableId, startRevision)) {
                    status = strings.t("shell.photos.import_failed")
                }
            } finally { saving = false }
        }
    }
    // One result path for the system picker and the test seam: the recipient
    // bound at the tap is consumed here, never inside the picker launch.
    val onPickedPhotos: (List<Uri>) -> Unit = { uris ->
        val recipient = pendingPhotoRecipient; pendingPhotoRecipient = null
        if (uris.isNotEmpty()) addPhotos(uris, recipientId = recipient)
    }
    val pickMore = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(
        io.github.reihlinstinct.reporter.core.DraftPhotoSet.MAX_PHOTOS), onPickedPhotos)
    val pickImage = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) importShared(uri)
    }
    fun commitBatchImport(staged: List<Pair<File, io.github.reihlinstinct.reporter.core.Evidence>>, usePhotoLocation: Boolean) {
        scope.launch(Dispatchers.Main) {
            var failed = 0
            val ids = mutableListOf<String>()
            withContext(Dispatchers.IO) {
                for ((file, read) in staged) {
                    val evidence = if (!usePhotoLocation && (read.latitude != null || read.longitude != null)) {
                        read.copy(latitude = null, longitude = null)
                    } else read
                    try {
                        val missing = initialReviewWarnings(evidence)
                        database.reports().reserveChecked(ReportRecord(evidence.stableId, evidence.originalSha256,
                            "originals/${file.name}", 0,
                            io.github.reihlinstinct.reporter.ledger.DraftCodec.encode(ReviewDraft(evidence, "", "", "", "", missing)), null))
                        ids += evidence.stableId
                    } catch (e: Exception) {
                        // Reserve failed (for example a duplicate original): delete the
                        // unreferenced copy rather than leave an EXIF-carrying orphan.
                        Log.w("AppShell", "batch reserve failed", e)
                        GalleryImport.deleteOrphaned(file)
                        failed += 1
                    }
                }
            }
            if (ids.isEmpty()) {
                status = strings.t("shell.status.evidence_duplicate_or_unsaved")
                return@launch
            }
            val journal = withContext(Dispatchers.IO) {
                io.github.reihlinstinct.reporter.municipal.BatchJournalStore.create(batchesDir, ids)
            }
            activeBatchId = journal.batchId
            batchUi = journal
            reload()
            if (failed > 0) status = strings.t("shell.status.import_partial")
            page = "batch"
        }
    }
    /**
     * Batch intake: every selected photo becomes its own report (its own
     * municipal case later), copied and read exactly like the single-share
     * path. Photos carrying GPS raise ONE consent dialog for the whole
     * selection, never one per photo. A photo that fails to copy or reserve
     * is dropped with its copy deleted and reported once at the end; it never
     * blocks the rest of the selection.
     */
    fun importBatchShared(uris: List<Uri>) {
        scope.launch(Dispatchers.Main) {
            val staged = withContext(Dispatchers.IO) {
                uris.mapNotNull { uri ->
                    try {
                        val file = GalleryImport.copyToOriginals({ context.contentResolver.openInputStream(uri) },
                            File(context.noBackupFilesDir, "originals"))
                        file to EvidenceReader().read(file)
                    } catch (e: Exception) {
                        Log.w("AppShell", "batch image import failed", e)
                        null
                    }
                }
            }
            when {
                staged.isEmpty() -> status = strings.t("shell.status.image_read_failed")
                staged.any { it.second.latitude != null } -> pendingBatchImport = staged
                else -> commitBatchImport(staged, usePhotoLocation = false)
            }
        }
    }
    // Multi-report intake: one selection becomes one batch, one draft per photo.
    val pickBatch = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(BATCH_MAX_REPORTS)) { uris ->
        if (uris.isNotEmpty()) importBatchShared(uris)
    }
    /**
     * Sends one ledger report through the unchanged single-report path, with
     * the municipal client wrapped in the batch write gate: every create and
     * attach first needs the shared-journal authorizer for THIS report. All
     * outcomes map to the coordinator's typed Outcome; nothing throws past
     * the same catch-all the single send uses.
     */
    fun submitOneFromLedger(stableId: String,
                            authorizerFactory: (String) -> io.github.reihlinstinct.reporter.municipal.BatchWriteAuthorizer):
            SubmissionCoordinator.Outcome {
        try {
            val record = runCatching { kotlinx.coroutines.runBlocking { database.reports().find(stableId) } }.getOrNull()
                ?: return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.INPUT_INVALID, "report missing")
            val shown = io.github.reihlinstinct.reporter.ledger.DraftCodec.decode(record.draftJson)
            // The batch page's "ready" mark only looked at reviewedDigest != null.
            // At the real send boundary the stored digest must equal the digest of
            // the draft actually about to be sent: a draft changed after review is
            // refused before any network effect (issue 799).
            if (record.reviewedDigest == null || record.reviewedDigest != shown.digest()) {
                return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.NOT_READY, "reviewed draft changed")
            }
            // Never batch-send a report whose reviewed photo set has secondary
            // photos: the multi-photo send is not wired (issue 751), exactly
            // like the single send path.
            if (shown.extraPhotos.isNotEmpty()) {
                return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.INPUT_INVALID, "multi-photo report")
            }
            if (!SendGate.readyToSend(shown) || !io.github.reihlinstinct.reporter.core.PlatePolicy.descriptionContainsPlate(shown)) {
                return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.NOT_READY, "draft not ready")
            }
            val file = File(context.noBackupFilesDir, record.originalRelativePath)
            if (!file.isFile) {
                return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.INPUT_INVALID, "missing original")
            }
            val outgoing = io.github.reihlinstinct.reporter.evidence.OutgoingEvidence.prepare(file)
            if (outgoing.originalHash != shown.evidence.originalSha256) {
                return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.INPUT_INVALID, "outgoing image not ready")
            }
            val settings = readSettings()
                ?: return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.MISSING_CREDENTIALS, "settings unreadable")
            val directory = streetDirectoryLoader?.invoke()
                ?: loadStreetDirectory(SubmissionCoordinator.splitAddress(shown.address)?.first
                    ?: return SubmissionCoordinator.Outcome.Blocked(
                        SubmissionCoordinator.Reason.ADDRESS_UNRESOLVED, "the confirmed address has no house number"))
            return SubmissionCoordinator(
                { s ->
                    val real = municipalClientFactory?.invoke(s) ?: OkHttpMunicipalClient(
                        subscriptionKey = s.municipalSubscriptionKey,
                        username = s.municipalUsername,
                        password = s.municipalPassword,
                        diagnostic = { diagnostic -> io.github.reihlinstinct.reporter.security.EncryptedResponseLog(context)
                            .append(stableId, diagnostic) })
                    io.github.reihlinstinct.reporter.municipal.GatedMunicipalClient(real, stableId, authorizerFactory(stableId))
                },
                directory,
                { id -> FileSubmissionStateStore.forReport(File(context.noBackupFilesDir, "submissions"), id) },
                activeTopicCodes = { topicRepository.topics().map { it.code }.toSet() },
                afterSuccessfulSubmission = { client, token -> topicRepository.afterSuccess(client, token) },
            ).submit(shown, settings, file, SubmissionCoordinator.OutgoingPhoto(outgoing.jpeg, outgoing.originalHash))
        } catch (e: io.github.reihlinstinct.reporter.municipal.AddressLookupMismatchException) {
            return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.LOOKUP_MISMATCH, "lookup is outdated or modified")
        } catch (e: MunicipalInputException) {
            return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.LOOKUP_NOT_INSTALLED, e.message ?: "lookup not installed")
        } catch (e: Exception) {
            Log.w("AppShell", "batch submission crashed: " + e.javaClass.simpleName)
            return SubmissionCoordinator.Outcome.Blocked(SubmissionCoordinator.Reason.LOCAL_FAILURE, e.javaClass.simpleName)
        }
    }
    /**
     * Send-all: one user action, one device unlock for the whole batch, then
     * the sequential fail-closed runner. Disabled without the shared-journal
     * authorizer (production) - the note says why instead of silently
     * swallowing the tap.
     */
    fun submitBatch() {
        val journal = batchUi ?: return
        if (batchRunning) return
        val authorizerFactory = batchAuthorizerFactory
        if (authorizerFactory == null) { status = strings.t("shell.batch.send_unavailable"); return }
        if (journal.hasUnresolvedOutcome()) { status = strings.t("shell.batch.uncertain_stop"); return }
        if (!hasDeviceCredential()) { status = strings.t("shell.submit.no_device_lock"); return }
        authenticate(strings.t("shell.unlock.batch_title"), strings.t("shell.unlock.batch_subtitle")) {
            io.github.reihlinstinct.reporter.security.ReviewRecoveryOwner.controller?.terminal()
            batchRunning = true
            scope.launch(Dispatchers.Main) {
                try {
                    val result = withContext(Dispatchers.IO) {
                        io.github.reihlinstinct.reporter.municipal.BatchSubmitter(
                            io.github.reihlinstinct.reporter.municipal.BatchJournalStore.forBatch(batchesDir, journal.batchId),
                            submitOne = { stableId -> submitOneFromLedger(stableId, authorizerFactory) },
                        ).run(onUpdate = {
                            // Composition-state writes go through the main
                            // dispatcher (issue #380); refreshBatch schedules
                            // its own Main launch, safe to call from IO here.
                            refreshBatch()
                        })
                    }
                    batchUi = result.journal
                    topicSnapshot = topicRepository.snapshot()
                    status = strings.t("shell.batch.summary", mapOf("sent" to result.sent, "total" to result.total))
                } catch (e: Exception) {
                    Log.w("AppShell", "batch run failed", e)
                    status = strings.t("shell.status.error_generic")
                } finally {
                    batchRunning = false
                    refreshBatch()
                    reload()
                }
            }
        }
    }
    // Deep link / Quick Settings tile / share-sheet entry (issue #149 phase 1).
    // A first launch that lands on the welcome screen (#187) defers the entry
    // until Start is tapped: the import/camera flow then begins from home,
    // not underneath the welcome.
    LaunchedEffect(entry.value, showFirstRun) {
        if (showFirstRun) return@LaunchedEffect
        when (val request = entry.value?.request) {
            // An entry arriving over the settings screen drops the decrypted
            // profile from memory before any navigation.
            is EntryIntents.Request.SharedPhoto -> { profile = null; pendingCategory = null; importShared(Uri.parse(request.uriString)) }
            is EntryIntents.Request.SharedPhotos -> { profile = null; pendingCategory = null; importBatchShared(request.uriStrings.map(Uri::parse)) }
            EntryIntents.Request.NewReport -> { profile = null; pendingCategory = null; requestCamera { page = "camera" } }
            is EntryIntents.Request.NewReportInCategory -> {
                profile = null
                // Consent switch gates the hint for every sender; off means the plain capture flow.
                pendingCategory = if (io.github.reihlinstinct.reporter.assistant.AssistantEntryStore(context).enabled()) request.categoryCode else null
                requestCamera { page = "camera" }
            }
            null -> {}
        }
    }
    // Shared authenticated, fresh-read merge for onboarding and normal Settings. Neither
    // onboarding nor its language picker decrypts any existing profile on entry.
    fun persistSettings(value: ReporterSettings, touchedMunicipal: Set<String>, cleared: () -> Unit, failed: () -> Unit = {}) {
            // Issue #295: on a lock-less device the unlock intent is null and
            // authenticate swallows the save silently; block with a note instead.
            if (!hasDeviceCredential()) { status = strings.t("shell.submit.no_device_lock"); failed(); return }
            authenticate(strings.t("shell.unlock.settings_title"), strings.t("shell.unlock.settings_subtitle")) {
                try {
                    // The screen clears itself and profile is dropped after a save: blank
                    // personal fields keep the stored values; a municipal credential field
                    // saves as typed only when the user touched it (blank = cleared), an
                    // untouched one keeps its stored value. Merge against a fresh read.
                    // The plaintext missing-fields record (IDs only, atomic write) goes
                    // FIRST: if it fails, nothing was saved and no stale record can
                    // grey out a later send.
                    val merged = mergeReporterSettings(value, readSettings(), touchedMunicipal)
                    val profileStore = io.github.reihlinstinct.reporter.security.SettingsProfileStore(context)
                    profileStore.save(merged.missingMunicipalFields())
                    try {
                        saveSettings(merged)
                    } catch (failure: Exception) {
                        // The record already says the new answer: restore it to the
                        // previous stored one, else delete it to fall back to
                        // "unknown" - neither failure direction may grey out Send wrongly.
                        try {
                            val previous = readSettings()
                            if (previous != null) profileStore.save(previous.missingMunicipalFields()) else profileStore.clear()
                        } catch (_: Exception) { profileStore.clear() }
                        throw failure
                    }
                    // Issue #295: keep the freshly stored profile as the screen's
                    // baseline (fields themselves stay cleared) so the
                    // required-fields gate still sees complete effective values
                    // when the user edits again right after a save. `merged` is
                    // derived from the fresh read above and is exactly what was
                    // just persisted, so no second read (and no extra decryption
                    // failure mode) is needed here.
                    profile = merged; cleared(); status = strings.t("shell.status.settings_saved")
                }
                catch (_: Exception) { status = strings.t("shell.status.settings_save_failed"); failed() }
            }
    }
    ProvideStrings(catalog, language) {
    if (showFirstRun) {
        if (!setupStarted) {
            FirstRunScreen(strings, onStart = { setupStarted = true })
        } else {
            // Personal fields use remember, never rememberSaveable or plaintext prefs.
            // Skip and successful save dispose the form; unfinished setup never consumes entry.
            BackHandler { onFirstRunDone() }
            SettingsScreen(null, basicSetup = true, setupError = setupError,
                selectedLanguage = selectedLanguage,
                onLanguageSelected = languageController::select,
                noDeviceCredential = !hasDeviceCredential(),
                save = { value, touched, cleared ->
                    setupError = ""
                    persistSettings(value, touched, { cleared(); onFirstRunDone() },
                        // #295: a no-credential block must not surface as a generic save failure.
                        { setupError = strings.t(if (!hasDeviceCredential()) "shell.submit.no_device_lock" else "shell.status.settings_save_failed") })
                }, back = onFirstRunDone)
        }
        return@ProvideStrings
    }
    BackHandler(enabled = !showFirstRun && page != "home") {
        if (page == "licenses" || page == "plate-categories") page = "settings"
        else if (page == "sentDetail") page = "reports"
        else { profile = null; page = "home" }
    }
    Scaffold(
        bottomBar = {
            // Review is scrollable. Reserve a separate scaffold slot for save feedback
            // so it cannot land below the form or overlap its contents.
            if (page == "review" && status.isNotEmpty()) {
                Surface(modifier = Modifier.navigationBarsPadding(), color = MaterialTheme.colorScheme.inverseSurface, contentColor = MaterialTheme.colorScheme.inverseOnSurface) {
                    Text(status, color = MaterialTheme.colorScheme.inverseOnSurface, modifier = Modifier.fillMaxWidth().padding(16.dp).semantics { liveRegion = LiveRegionMode.Polite })
                }
            }
            if (page == "home" || page == "settings" || page == "reports") {
                Column {
                // Issue #295: one shared status slot above the bar on every page
                // that has it, so a note (e.g. "set a screen lock" when the
                // Settings tap is blocked) is visible from Reports too, not
                // only from Home. The polite live region makes TalkBack
                // announce it when it appears.
                if (status.isNotEmpty()) {
                    Text(status, modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp).semantics { liveRegion = LiveRegionMode.Polite })
                }
                val navigationColors = NavigationBarItemDefaults.colors(
                    selectedIconColor = MaterialTheme.colorScheme.onSecondaryContainer,
                    selectedTextColor = MaterialTheme.colorScheme.primary,
                    indicatorColor = MaterialTheme.colorScheme.secondaryContainer,
                    unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant)
                NavigationBar {
                    NavigationBarItem(
                        colors = navigationColors,
                        selected = page == "home",
                        onClick = { profile = null; page = "home" },
                        icon = { Icon(Icons.Default.Home, contentDescription = null) },
                        label = { Text(strings.t("shell.nav.home")) },
                    )
                    NavigationBarItem(
                        colors = navigationColors,
                        selected = page == "reports",
                        onClick = { profile = null; page = "reports" },
                        icon = { Icon(Icons.Default.List, contentDescription = null) },
                        label = { Text(strings.t("shell.nav.reports")) },
                    )
                    NavigationBarItem(
                        colors = navigationColors,
                        selected = page == "settings",
                        onClick = { openSettings() },
                        icon = { Icon(Icons.Default.Settings, contentDescription = null) },
                        label = { Text(strings.t("shell.nav.settings")) },
                    )
                }
                }
            }
        },
    ) { innerPadding ->
    Box(Modifier.padding(innerPadding)) {
    when (page) {
        "camera" -> {
            // The append/permission wiring stays in this shell either way; only the
            // capture surface is replaceable (the real CameraX screen by default).
            val onCaptured: (File) -> Unit = { file ->
                if (appendCamera) {
                    appendCamera = false; page = "review"
                    val recipient = pendingPhotoRecipient; pendingPhotoRecipient = null
                    addPhotos(listOf(Uri.fromFile(file)), capturedTemp = file, recipientId = recipient)
                }
                else { val hint = pendingCategory; pendingCategory = null; startReview(file, categoryHint = hint) }
            }
            val onCancel = { pendingCategory = null; pendingPhotoRecipient = null; page = if (appendCamera && draft != null) "review" else "home"; appendCamera = false }
            if (captureScreen == null) CaptureScreen(onCaptured, onCancel)
            else captureScreen(onCaptured, onCancel)
        }
        "reports" -> {
            // Sent reports show the identifier saved with the submission (case number, else WebCaseIdInCRM).
            var sent by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
            LaunchedEffect(records) {
                withContext(Dispatchers.Main) {
                    sent = withContext(Dispatchers.IO) {
                        records.mapNotNull { record ->
                            try {
                                FileSubmissionStateStore.forReport(File(context.noBackupFilesDir, "submissions"), record.stableId).read()
                                    ?.let { historyIdentifier(it) }?.let { record.stableId to it }
                            } catch (_: Exception) { null }
                        }
                    }
                }
            }
            ReportsScreen(records, open = { openRecord(it) }, sentIdentifiers = sent.map { it.second }, sentStableIds = sent.map { it.first }.toSet(),
                onOpenSent = { index ->
                    val (stableId, identifier) = sent[index]
                    val record = records.firstOrNull { it.stableId == stableId }
                    if (record != null) {
                        val written = File(context.noBackupFilesDir, "submissions/$stableId.json").lastModified()
                        sentDetail = sentReportDetail(record, identifier, written) { subject ->
                            io.github.reihlinstinct.reporter.core.ReportCategory.from(subject)?.let { strings.t(it.labelKey) }
                                ?: io.github.reihlinstinct.reporter.core.TopicIdentity.code(subject)?.let { code -> topicSnapshot?.topics?.firstOrNull { it.code == code }?.name }
                        }
                        page = "sentDetail"
                    }
                })
        }
        "sentDetail" -> sentDetail?.let { SentReportDetailScreen(it, onBack = { page = "reports" }) }
        "batch" -> (if (batchLoadFailed) null else batchUi)?.let { journal ->
            val allReady = journal.reports.all { receipt ->
                receipt.status == io.github.reihlinstinct.reporter.municipal.BatchReportReceipt.SENT ||
                    records.firstOrNull { it.stableId == receipt.stableId }?.reviewedDigest != null
            }
            BatchScreen(
                journal = journal,
                records = records,
                running = batchRunning,
                sendDisabledNote = when {
                    batchAuthorizerFactory == null -> strings.t("shell.batch.send_unavailable")
                    journal.hasUnresolvedOutcome() -> strings.t("shell.batch.uncertain_stop")
                    !allReady -> strings.t("shell.batch.not_all_ready")
                    else -> null
                },
                summary = when (journal.status) {
                    io.github.reihlinstinct.reporter.municipal.BatchJournal.COMPLETE,
                    io.github.reihlinstinct.reporter.municipal.BatchJournal.STOPPED ->
                        strings.t("shell.batch.summary", mapOf(
                            "sent" to journal.reports.count { it.status == io.github.reihlinstinct.reporter.municipal.BatchReportReceipt.SENT },
                            "total" to journal.reports.size))
                    else -> null
                },
                onOpen = { stableId -> records.firstOrNull { it.stableId == stableId }?.let { openRecord(it, from = "batch") } },
                onSendAll = ::submitBatch,
                onBack = { page = "home" },
            )
        } ?: Column(Modifier.fillMaxSize().systemBarsPadding().padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(strings.t("shell.batch.unreadable_journal"), modifier = Modifier.testTag("batch-unreadable"))
            OutlinedButton(onClick = { page = "home" }, modifier = Modifier.fillMaxWidth()) {
                Text(strings.t("reports.detail.back"))
            }
        }
        "submitted" -> SubmittedScreen(submittedReceipt, onDone = { submittedReceipt = null; page = "reports" })
        "review" -> draft?.let { value ->
            // Issue #646: pin the producer across IO return, as in #382. A Main-only
            // setter after an unpinned return is too late for test-clock notifications.
            val preview by produceState<Pair<io.github.reihlinstinct.reporter.evidence.OutgoingImage, androidx.compose.ui.graphics.ImageBitmap>?>(null, original) {
                val producer = this
                withContext(Dispatchers.Main) {
                    producer.value = withContext(Dispatchers.IO) {
                        try {
                            original?.let { file ->
                                val outgoing = io.github.reihlinstinct.reporter.evidence.OutgoingEvidence.prepare(file)
                                BitmapFactory.decodeByteArray(outgoing.jpeg, 0, outgoing.jpeg.size)
                                    ?.asImageBitmap()?.let { outgoing to it }
                            }
                        } catch (_: Exception) { null }
                    }
                }
            }
            // The outgoing derivative of EVERY added photo, made by the same OutgoingEvidence as the primary preview.
            // A photo whose derivative fails stays listed as unavailable (null); it is never dropped.
            val shownExtras = value.extraPhotos
            val extraPreviews by produceState<Map<String, Pair<androidx.compose.ui.graphics.ImageBitmap, String>?>>(emptyMap(), shownExtras.map { it.evidence.stableId }) {
                val producer = this
                withContext(Dispatchers.Main) {
                    producer.value = withContext(Dispatchers.IO) {
                        shownExtras.associate { photo ->
                            photo.evidence.stableId to try {
                                val out = io.github.reihlinstinct.reporter.evidence.OutgoingEvidence.prepare(File(context.noBackupFilesDir, photo.relativePath))
                                if (out.originalHash != photo.evidence.originalSha256) null
                                else BitmapFactory.decodeByteArray(out.jpeg, 0, out.jpeg.size)?.asImageBitmap()?.let { it to out.hash }
                            } catch (_: Exception) { null }
                        }
                    }
                }
            }
            val outgoing = preview?.first
            // The reviewed outgoing set exists only when the primary and EVERY added photo have an outgoing image;
            // otherwise the strip says so. This is a display state: it does not enable or authorize Send.
            val reviewedSet = outgoing?.let { primary ->
                if (shownExtras.any { extraPreviews[it.evidence.stableId] == null }) null
                else io.github.reihlinstinct.reporter.core.ReviewedPhotoSet.of(value,
                    listOf(io.github.reihlinstinct.reporter.core.ReviewedPhoto(primary.originalHash, primary.hash)) +
                        shownExtras.map { io.github.reihlinstinct.reporter.core.ReviewedPhoto(it.evidence.originalSha256, extraPreviews.getValue(it.evidence.stableId)!!.second) })
            }
            val image = preview?.second
            // Live submit is always visible (owner 19:49: no master toggle
            // and no settings pre-read; the per-submit device unlock is the
            // gate, and missing credentials answer after it).
            // Plaintext field-IDs record: which municipal credentials are unset, no
            // values, readable without the unlock that a settings read would need.
            // null (never saved) keeps the old answer-after-unlock behavior.
            val missingCredentials = remember(value.evidence.stableId) {
                io.github.reihlinstinct.reporter.security.SettingsProfileStore(context).read()
                    ?.mapNotNull(::municipalFieldLabelKey).orEmpty()
            }
            // Issue #260 review: one read per composition; a stale backstop
            // lock note is obsolete once a lockscreen exists.
            val noDeviceCredential = !hasDeviceCredential()
            LaunchedEffect(noDeviceCredential) {
                if (!noDeviceCredential && submissionNote == strings.t("shell.submit.no_device_lock")) submissionNote = ""
            }
            LaunchedEffect(value.evidence.stableId) {
                topicsConnection = io.github.reihlinstinct.reporter.security.SettingsProfileStore(context).read()?.isEmpty() != false
            }
            // A missing profile is an older install, not proof that credentials are absent.
            // Let its first authenticated catalog read establish that state.
            fun openCityTopics() {
                if (topicSnapshot != null || topicsLoading || !hasDeviceCredential()) return
                authenticate(strings.t("topics.connect_title"), strings.t("topics.connection_needed")) {
                    // Main-confined on purpose: only the network/cache read leaves the main
                    // thread. Composition-state writes (topicsLoading, topicSnapshot) must be
                    // scheduled from the main looper; a worker-thread write can race a frame
                    // apply and tear the slot table (issue #380). In production the
                    // composition scope is already main, so this changes nothing there.
                    scope.launch(Dispatchers.Main) {
                        topicsLoading = true
                        try {
                            val fetched = withContext(Dispatchers.IO) {
                                val settings = readSettings() ?: error("Settings unavailable")
                                topicRepository.initial(settings, municipalClientFactory ?: { stored ->
                                    OkHttpMunicipalClient(stored.municipalSubscriptionKey, stored.municipalUsername, stored.municipalPassword)
                                })
                            }
                            topicSnapshot = fetched
                        } catch (_: Exception) { /* visible no-cache state; never overwrite last good cache */ }
                        finally { topicsLoading = false }
                    }
                }
            }
            var addressLoading by remember { mutableStateOf(true) }
            var addressIndexReady by remember { mutableStateOf(false) }
            LaunchedEffect(value.evidence.stableId) {
                withContext(Dispatchers.Main) {
                    addressLoading = true
                    // The loader returns data only; even injected-directory publication stays on Main.
                    val loaded = withContext(Dispatchers.IO) {
                        runCatching {
                            if (streetDirectoryLoader != null) streetDirectoryLoader.invoke()
                            else { onlineAddresses.prepare(); null }
                        }
                    }
                    loaded.getOrNull()?.let { streetsDirectory = it }
                    addressIndexReady = loaded.isSuccess
                    addressLoading = false
                }
            }
            val readyDirectory = streetsDirectory.takeUnless { addressLoading }
            val addressReady = !addressLoading && addressIndexReady
            val stableStreetSuggestions: ((String) -> List<String>)? = remember(readyDirectory, addressReady) {
                if (!addressReady) null else { query ->
                    readyDirectory?.suggestStreets(query) ?: onlineAddresses.suggestStreets(query)
                }
            }
            ReviewScreen(value, image, ::saveDraft,
                streetSuggestions = stableStreetSuggestions,
                addressDataAvailable = addressReady,
                addressLookup = { lat, lon ->
                    val directory = streetDirectoryLoader?.invoke() ?: onlineAddresses.loadForLocation(lat, lon)
                    val resolved = directory.resolve(null, null, lat to lon)
                    listOf(io.github.reihlinstinct.reporter.evidence.AddressSuggestion(
                        resolved.streetName, resolved.house, "${resolved.streetName} ${resolved.house}"))
                },
                manualAddressLookup = if (addressReady) { street, house ->
                    (readyDirectory ?: onlineAddresses.loadForStreets(listOf(street))).findConfirmedAddress(street, house)
                } else null,
                crossingLookup = if (addressReady) { a, b ->
                    (readyDirectory ?: onlineAddresses.loadForStreets(listOf(a, b))).findIntersectionAddress(a, b)
                } else null,
                onBack = { val target = reviewReturn; reviewReturn = "home"; page = target },
                onSubmit = { shown -> submitReport(shown, outgoing.takeIf { image != null }) },
                submitting = submitting, submissionNote = submissionNote, missingCredentialKeys = missingCredentials, noDeviceCredential = noDeviceCredential,
                topicSnapshot = topicSnapshot, topicsAvailable = topicsConnection,
                topicsLoading = topicsLoading, openTopics = ::openCityTopics,
                topicSelected = { topicRepository.selected(it) }, recentTopics = topicRepository.recentCodes(), topicAliases = topicAliases, plateEnables = topicRepository.plateEnables(), registryLookup = registryLookup,
                sidewalkScorer = { bitmap -> withContext(Dispatchers.Default) { io.github.reihlinstinct.reporter.recognition.SidewalkSuggestion.score(context, bitmap) } },
                photoStrip = draft?.let { shownDraft -> {
                    PhotoStrip(shownDraft, saving, extraPreviews.mapValues { it.value?.first }, reviewedSet != null, onAdd = {
                        pendingPhotoRecipient = draft?.evidence?.stableId
                        if (pickAdditionalPhotos != null) pickAdditionalPhotos(onPickedPhotos)
                        else pickMore.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                    }, onRemove = ::removePhoto, onCamera = {
                        // Bind at the person's tap, BEFORE requestCamera's asynchronous
                        // permission continuation: the open record can change while the
                        // permission round trip is in flight.
                        pendingPhotoRecipient = draft?.evidence?.stableId
                        requestCamera { appendCamera = true; page = "camera" }
                    })
                } })
        }
        "settings" -> SettingsScreen(profile, deleteSavedPassport = { cleared ->
            if (!hasDeviceCredential()) status = strings.t("shell.submit.no_device_lock")
            else authenticate(strings.t("settings.passport.delete_title"), strings.t("settings.passport.delete_body")) {
                try {
                    // Explicit isolated delete, never the blank-preserving save merge. Fresh read after auth.
                    val current = readSettings()
                    if (current != null) {
                        val updated = current.copy(passportNumber = "")
                        saveSettings(updated)
                        profile = updated
                    }
                    cleared()
                    status = strings.t("settings.passport.deleted")
                } catch (_: Exception) { status = strings.t("shell.status.settings_save_failed") }
            }
        }, save = { value, touchedMunicipal, cleared ->
            persistSettings(value, touchedMunicipal, cleared)
        }, back = { profile = null; page = "home" }, noDeviceCredential = !hasDeviceCredential(), debugTools = if (BuildConfig.DEBUG) {
            {
                Text(strings.t("shell.debug.title"), style = MaterialTheme.typography.titleMedium)
                Text(strings.t("shell.debug.description"))
                Button(onClick = {
                    scope.launch(Dispatchers.Main) {
                        status = strings.t("shell.debug.running")
                        status = withContext(Dispatchers.Default) {
                            try { io.github.reihlinstinct.reporter.intake.SyntheticIntakeDemo.run() }
                            catch (_: Exception) { strings.t("shell.debug.failed") }
                        }
                    }
                }, modifier = Modifier.fillMaxWidth()) { Text(strings.t("shell.debug.run_button")) }
            }
        } else null, selectedLanguage = selectedLanguage, onLanguageSelected = languageController::select,
            onLicenses = { page = "licenses" }, plateCategoriesOnline = networkOnline,
            addressTools = {
                AddressDataTools(addressToolsBusy, networkOnline, addressToolsStatus,
                    onRefresh = { addressAction("settings.address.cleared") { onlineAddresses.refresh() } },
                    onImport = { importAddressFile.launch(arrayOf("application/json", "text/plain", "application/octet-stream")) },
                    onClear = { addressAction("settings.address.cleared") { onlineAddresses.clear() } })
            },
            onPlateCategories = { if (networkOnline) page = "plate-categories" })
        "plate-categories" -> PlateCategoriesScreen(networkOnline, topicRepository.plateEnables(), refresh = {
            val settings = readSettings() ?: error("Settings unavailable")
            topicRepository.forcePlateRefresh(networkOnline) {
                (municipalClientFactory ?: { stored: ReporterSettings -> OkHttpMunicipalClient(stored.municipalSubscriptionKey, stored.municipalUsername, stored.municipalPassword) })(settings)
            }.also { refreshed -> topicSnapshot = refreshed }
        }, enable = topicRepository::enablePlate, back = { page = "settings" })
        // Third-party licences and data attributions (owner decision 2026-11-08).
        // AppShell's ProvideStrings already supplies the catalog and active language
        // (#115 PR-2a), so the screen just reads LocalStrings.
        "licenses" -> LicensesScreen(onBack = { page = "settings" })
        else -> Column(Modifier.fillMaxSize().systemBarsPadding().verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(strings.t("shell.home.title"), style = MaterialTheme.typography.headlineMedium)
            Text(strings.t("shell.home.subtitle"), style = MaterialTheme.typography.titleLarge)
            Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Button(onClick = { pendingCategory = null; requestCamera { page = "camera" } },
                    modifier = Modifier.weight(1f).fillMaxHeight().heightIn(min = 56.dp)) {
                    Icon(PhotoCameraIcon, contentDescription = null)
                    Spacer(Modifier.width(8.dp))
                    Text(strings.t("shell.home.take_photo"), modifier = Modifier.weight(1f))
                }
                OutlinedButton(onClick = {
                    pickImage.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                }, modifier = Modifier.weight(1f).fillMaxHeight().heightIn(min = 56.dp)) {
                    Icon(PhotoFolderIcon, contentDescription = null)
                    Spacer(Modifier.width(8.dp))
                    Text(strings.t("shell.home.upload_photo"), modifier = Modifier.weight(1f))
                }
            }
            // Multi-report intake: several photos at once, one report each.
            OutlinedButton(onClick = {
                pickBatch.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
            }, modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp)) {
                Icon(PhotoFolderIcon, contentDescription = null)
                Spacer(Modifier.width(8.dp))
                Text(strings.t("shell.home.upload_photos"), modifier = Modifier.weight(1f))
            }
            if (activeBatchId != null) {
                OutlinedButton(onClick = { refreshBatch(); page = "batch" }, modifier = Modifier.fillMaxWidth()) {
                    Text(strings.t("shell.batch.continue"))
                }
            }
            // Keep the two primary actions discoverable before long explanatory copy at 200%.
            Text(strings.t("shell.home.on_device_note"))
            Text(strings.t("shell.home.test_build_note"), style = MaterialTheme.typography.bodySmall)
            Text(strings.t("shell.home.drafts_title"), style = MaterialTheme.typography.titleMedium)
            if (records.isEmpty() && draft == null) Text(strings.t("shell.home.no_drafts"), style = MaterialTheme.typography.bodySmall)
            records.forEach { record ->
                OutlinedButton(onClick = { openRecord(record) }, modifier = Modifier.fillMaxWidth()) { Text(strings.t("shell.home.open_draft", mapOf("id" to record.stableId.take(8)))) }
            }
            if (draft != null) OutlinedButton(onClick = { page = "review" }, modifier = Modifier.fillMaxWidth()) { Text(strings.t("shell.home.continue_review")) }
            Text(strings.t("shell.home.login_unavailable"), style = MaterialTheme.typography.bodySmall)
        }
    }
    }
    }
    pendingBatchImport?.let { staged ->
        AlertDialog(
            onDismissRequest = {
                pendingBatchImport = null
                scope.launch(Dispatchers.Main) { withContext(Dispatchers.IO) { staged.forEach { (file, _) -> GalleryImport.deleteOrphaned(file) } } }
                status = strings.t("shell.status.import_cancelled")
            },
            title = { Text(strings.t("shell.batch_import_location.title")) },
            text = { Text(strings.t("shell.batch_import_location.message")) },
            confirmButton = {
                TextButton(onClick = { pendingBatchImport = null; commitBatchImport(staged, usePhotoLocation = true) }) { Text(strings.t("shell.import_location.use")) }
            },
            dismissButton = {
                TextButton(onClick = { pendingBatchImport = null; commitBatchImport(staged, usePhotoLocation = false) }) { Text(strings.t("shell.import_location.skip")) }
            },
        )
    }
    pendingImport?.let { file ->
        AlertDialog(
            onDismissRequest = {
                pendingImport = null
                scope.launch(Dispatchers.IO) { GalleryImport.deleteOrphaned(file) }
                status = strings.t("shell.status.import_cancelled")
            },
            title = { Text(strings.t("shell.import_location.title")) },
            text = { Text(strings.t("shell.import_location.message")) },
            confirmButton = {
                TextButton(onClick = { pendingImport = null; startReview(file, usePhotoLocation = true) }) { Text(strings.t("shell.import_location.use")) }
            },
            dismissButton = {
                TextButton(onClick = { pendingImport = null; startReview(file, usePhotoLocation = false) }) { Text(strings.t("shell.import_location.skip")) }
            },
        )
    }
    }
}

/**
 * Issue #153 outcome -> the note shown under the review screen, in the active language
 * (issue #115). The mapping is #160's, one key per outcome; [SubmissionCoordinator]
 * never produces user-facing text itself.
 */
internal fun municipalFieldLabelKey(id: String): String? = when (id) {
    "subscription_key" -> "settings.field.subscription_key"
    "api_username" -> "settings.field.api_username"
    "api_password" -> "settings.field.api_password"
    else -> null
}

/** Name the unset municipal fields from the typed ID list (owner
 *  2026-11-09: an error must say exactly which values are missing). Unknown
 *  IDs are dropped rather than mislabeled. */
internal fun missingCredentialsSuffix(strings: Strings, missingFields: List<String>): String {
    val labels = missingFields.mapNotNull { municipalFieldLabelKey(it) }
    if (labels.isEmpty()) return ""
    return ": " + labels.joinToString(", ") { strings.t(it) }
}

/**
 * The line under the success screen: the case number exactly as the city's CreateCase response returned it
 * (CaseNumberInCRM), in every build. When the response carries none, an honest "not assigned yet" line:
 * a number is never invented. Debug builds add the other returned references verbatim.
 */
internal fun submittedReceiptText(strings: Strings, outcome: SubmissionCoordinator.Outcome.Submitted, debug: Boolean): String {
    val line = municipalOutcomeText(strings, outcome)
    if (!debug) return line
    return line + "\nCaseIdInCRM: " + (outcome.caseId ?: "-") + "\nWebCaseIdInCRM: " + (outcome.webCaseId ?: "-")
}

internal fun municipalOutcomeText(strings: Strings, outcome: SubmissionCoordinator.Outcome): String = when (outcome) {
    is SubmissionCoordinator.Outcome.Submitted ->
        if (outcome.caseNumber == null) strings.t("shell.submit.sent_unassigned")
        else strings.t("shell.submit.sent", mapOf("case_number" to outcome.caseNumber))
    is SubmissionCoordinator.Outcome.AlreadySubmitted ->
        strings.t("shell.submit.already_sent", mapOf("case_number" to (outcome.caseNumber ?: "")))
    is SubmissionCoordinator.Outcome.Blocked -> when (outcome.reason) {
        SubmissionCoordinator.Reason.PASSPORT_DISCLOSURE_REQUIRED -> strings.t("shell.passport.review_required")
        SubmissionCoordinator.Reason.NOT_READY -> strings.t("shell.submit.blocked.not_ready")
        SubmissionCoordinator.Reason.MISSING_CREDENTIALS ->
            strings.t("shell.submit.blocked.missing_credentials") + missingCredentialsSuffix(strings, outcome.missingFields)
        SubmissionCoordinator.Reason.UNSUPPORTED_CATEGORY -> strings.t("shell.submit.blocked.unsupported_category")
        SubmissionCoordinator.Reason.ADDRESS_UNRESOLVED ->
            strings.t("shell.submit.blocked.address_unresolved", mapOf("detail" to outcome.detail))
        SubmissionCoordinator.Reason.INPUT_INVALID ->
            strings.t("shell.submit.blocked.input_invalid", mapOf("detail" to outcome.detail))
        SubmissionCoordinator.Reason.MUNICIPAL_REVIEW_NEEDED ->
            strings.t("shell.submit.blocked.municipal_review_needed", mapOf("detail" to outcome.detail))
        SubmissionCoordinator.Reason.MUNICIPAL_API_FAILURE ->
            strings.t("shell.submit.blocked.municipal_api_failure", mapOf("detail" to outcome.detail))
        SubmissionCoordinator.Reason.LOCAL_FAILURE ->
            strings.t("shell.submit.blocked.local_failure", mapOf("detail" to outcome.detail))
        SubmissionCoordinator.Reason.LOOKUP_NOT_INSTALLED -> strings.t("shell.submit.blocked.lookup_not_installed")
        SubmissionCoordinator.Reason.LOOKUP_MISMATCH -> strings.t("shell.submit.blocked.lookup_mismatch")
    }
}
