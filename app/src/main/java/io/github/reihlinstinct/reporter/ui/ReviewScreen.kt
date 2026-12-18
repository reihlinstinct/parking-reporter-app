package io.github.reihlinstinct.reporter.ui

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.util.Log
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.VisualTransformation
import io.github.reihlinstinct.reporter.core.PlateClass
import io.github.reihlinstinct.reporter.core.PlateClasses
import io.github.reihlinstinct.reporter.core.PlateDetect
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.platform.LocalContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.unit.dp
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.core.ReportTime
import io.github.reihlinstinct.reporter.i18n.LocalStrings
import io.github.reihlinstinct.reporter.i18n.ProvideStringsIfMissing

@Composable
fun ReviewScreen(initial: ReviewDraft, image: ImageBitmap?, onSave: (ReviewDraft) -> Unit, onBack: () -> Unit, onSubmit: ((ReviewDraft) -> Unit)? = null, submitting: Boolean = false, submissionNote: String = "", missingCredentialKeys: List<String> = emptyList(), noDeviceCredential: Boolean = false, addressLookup: (suspend (Double, Double) -> List<io.github.reihlinstinct.reporter.evidence.AddressSuggestion>)? = null, plateRecognizer: (suspend () -> List<String>)? = null, manualAddressLookup: (suspend (String, String) -> io.github.reihlinstinct.reporter.municipal.StreetDirectory.ConfirmableAddress)? = null, crossingLookup: (suspend (String, String) -> io.github.reihlinstinct.reporter.municipal.StreetDirectory.IntersectionAddress)? = null,
    streetSuggestions: ((String) -> List<String>)? = null,
    recoveryActions: ReviewRecoveryActions? = null,
    // Disabled-by-default integration ports. Caller must authenticate/validate before supplying recovery.
    // A rotation's newer live state wins. These ports alone do not enable persistence or show a prompt.
    recoverySnapshot: io.github.reihlinstinct.reporter.security.ReviewRecoveryCodec.Snapshot? = null,
    onRecoveryEdit: ((io.github.reihlinstinct.reporter.security.ReviewRecoveryCodec.Snapshot) -> Unit)? = null,
    addressDataAvailable: Boolean = manualAddressLookup != null,
    topicSnapshot: io.github.reihlinstinct.reporter.core.CityTopicCache.Snapshot? = null,
    topicsAvailable: Boolean = false, topicsLoading: Boolean = false,
    openTopics: (() -> Unit)? = null, topicSelected: ((String) -> Unit)? = null,
    recentTopics: List<String> = emptyList(), topicAliases: Map<String, List<String>> = emptyMap(),
    plateEnables: Set<String> = emptySet(), registryLookup: RegistryLookup? = null,
    sidewalkScorer: (suspend (android.graphics.Bitmap) -> Float?)? = null,
    photoStrip: (@Composable () -> Unit)? = null) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    // Issue #358 part 2: state held across a rotation only (process memory, see ReviewRotationState).
    val restored = remember(initial.evidence.stableId) { ReviewRotationState.take(initial) ?: recoverySnapshot?.let { ReviewRecoveryMapping.held(initial, it) } }
    fun restoredNow() = restored?.takeIf { it.initial == initial }
    var plates by remember(initial.evidence.stableId) { mutableStateOf<List<String>>(restored?.plates.orEmpty()) }
    var sidewalkScore by remember(initial.evidence.stableId) { mutableStateOf<Float?>(null) }
    LaunchedEffect(initial.evidence.stableId, image) {
        withContext(Dispatchers.Main) {
            val scorer = sidewalkScorer
            if (scorer != null && image != null) {
                sidewalkScore = try { scorer(image.asAndroidBitmap()) }
                catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
                catch (_: Exception) { null }
            }
        }
    }
    // Issue #210: the engine is a Settings-only preference (default Google ML Kit); the review screen has no selector.
    val useGoogle = remember(initial.evidence.stableId) { io.github.reihlinstinct.reporter.recognition.UiPrefsOcrEngineStore.of(context).get() == io.github.reihlinstinct.reporter.recognition.OcrEngine.MLKIT }
    var recognizing by remember { mutableStateOf(false) }
    var plateEdits by remember(initial.evidence.stableId) { mutableIntStateOf(restored?.plateEdits ?: 0) }
    // Status lines hold catalog keys and are translated when shown, so they follow a language switch.
    var ocrStatus by remember { mutableStateOf<String?>(null) }
    var suggestions by remember { mutableStateOf<List<io.github.reihlinstinct.reporter.evidence.AddressSuggestion>>(emptyList()) }
    var geocoding by remember { mutableStateOf(false) }
    var geocodeStatus by remember { mutableStateOf<String?>(null) }
    fun policy(value: ReviewDraft) = topicSnapshot?.let { io.github.reihlinstinct.reporter.core.PlatePolicy.apply(value, it.topics, plateEnables) } ?: value
    var draft by remember(initial.evidence.stableId) { mutableStateOf(restored?.draft ?: policy(ReportTime.forSave(initial))) }
    LaunchedEffect(initial) { if (restoredNow() == null) draft = policy(ReportTime.forSave(initial)) }
    LaunchedEffect(topicSnapshot, plateEnables) { draft = policy(draft) }
    // The plate field shows what the user typed; the type (regular, police, CD, CC) is read from it by PlateDetect.
    fun plateShown(d: ReviewDraft) = if (d.plate.isBlank()) "" else PlateClasses.text(d.plate, d.plateClass)
    var plateRaw by remember(initial.evidence.stableId) { mutableStateOf(restored?.plateRaw ?: plateShown(draft)) }
    // Invariant: detect(plateRaw) equals what onValueChange stored, so this converges without a loop.
    // An outside change (OCR suggestion, restore) moves the field. Typing that already matches the draft leaves it alone.
    PlateDetect.detect(plateRaw).let { if ((it.plate != draft.plate || it.plateClass != draft.plateClass) && !(draft.plate.isBlank() && !PlateClasses.ready(it.plate, it.plateClass))) plateRaw = plateShown(draft) }
    val registryPlate = if (draft.plateClass == PlateClass.REGULAR) draft.plate else ""
    // Issue #424 slice 2b: the registry result the description template reads (live results only, see ReviewTemplateFacts).
    var registrySnapshot by remember(registryPlate) { mutableStateOf<RegistrySnapshot?>(null) }
    var templateState by remember(initial.evidence.stableId) { mutableStateOf(restored?.templateState ?: io.github.reihlinstinct.reporter.core.TemplateSession.State()) }
    var templateNeedsReview by remember(initial.evidence.stableId) { mutableStateOf(false) }
    var latitude by remember(initial.evidence.stableId) { mutableStateOf(restored?.latitude ?: initial.confirmedLatitude?.toString().orEmpty()) }
    var longitude by remember(initial.evidence.stableId) { mutableStateOf(restored?.longitude ?: initial.confirmedLongitude?.toString().orEmpty()) }
    // True only after the user typed in the description field here; text that arrived with the draft is not theirs to protect.
    var textTyped by remember(initial.evidence.stableId) { mutableStateOf(restored?.textTyped ?: false) }
    var editing by remember(initial.evidence.stableId) { mutableStateOf(restored?.editing ?: false) }
    var manualStreet by remember(initial.evidence.stableId) { mutableStateOf(restored?.manualStreet ?: initial.pendingStreet) }
    var manualHouse by remember(initial.evidence.stableId) { mutableStateOf(restored?.manualHouse ?: initial.pendingHouse) }
    // Each observed availability transition gets different state cells. A coroutine
    // captured before a transition may finish, but cannot update the active lookup UI.
    val lookupEpoch = remember(initial.evidence.stableId, addressDataAvailable) { Any() }
    var manualResult by remember(lookupEpoch) {
        mutableStateOf<io.github.reihlinstinct.reporter.municipal.StreetDirectory.ConfirmableAddress?>(null)
    }
    // The rotation-held suggestion already completed for these unchanged inputs.
    // Keep it while data is temporarily unavailable, but do not expose its confirm action.
    var restoredManualResult by remember(initial.evidence.stableId) { mutableStateOf(restored?.manualResult) }
    val pendingManualResult = manualResult ?: restoredManualResult
    fun clearManualResult() { manualResult = null; restoredManualResult = null }
    // Readiness can retire results, but must not release a running lookup for this draft.
    var manualBusy by remember(initial.evidence.stableId) { mutableStateOf(false) }
    // Optional crossing street: with a street and no house number the lookup finds the nearest numbered address.
    var manualCross by remember(initial.evidence.stableId) { mutableStateOf(restored?.manualCross ?: initial.pendingCross) }
    var crossingResult by remember(lookupEpoch) { mutableStateOf<io.github.reihlinstinct.reporter.municipal.StreetDirectory.IntersectionAddress?>(null) }
    var manualError by remember(lookupEpoch) { mutableStateOf(false) }
    // Distinct from manualError: the lookup ran and the data answered, but no unique address matched.
    var manualNoMatch by remember(lookupEpoch) { mutableStateOf(false) }
    // Tab review (#266): address warnings clear only when the field value
    // actually CHANGES from the value that carried the warning - a keystroke
    // that returns to the reviewed/suggested baseline is not a confirmation.
    var addressBaseline by remember(initial.evidence.stableId) { mutableStateOf(restored?.addressBaseline ?: initial.address) }
    var pendingAddressWarnings by remember(initial.evidence.stableId) {
        mutableStateOf(restored?.pendingAddressWarnings ?: initial.unresolved.intersect(setOf(
            ReviewWarning.ADDRESS_NEEDS_CONFIRMATION.code,
            ReviewWarning.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION.code)))
    }
    var manualGeneration by remember(lookupEpoch) { mutableIntStateOf(0) }
    var categoryMenu by remember { mutableStateOf(false) }
    var confirmExit by remember(initial.evidence.stableId) { mutableStateOf(restored?.confirmExit ?: false) }
    val savedManualStreet = remember(initial) { restoredNow()?.savedManualStreet ?: manualStreet }
    val savedManualHouse = remember(initial) { restoredNow()?.savedManualHouse ?: manualHouse }
    // Issue #358: an automatic OCR plate prefill is not a user edit. It only moves the clean baseline for the
    // plate, and only while the user has not touched the plate (recognize() guards that with plateEdits).
    var ocrPrefilledPlate by remember(initial.evidence.stableId) { mutableStateOf<String?>(restored?.ocrPrefilledPlate) }
    // Issue #186: coordinates that came from the phone survive a rotation together with the rest of the state.
    var gpsFilled by remember(initial.evidence.stableId) { mutableStateOf(restored?.gpsFilled ?: false) }
    // The screen's draft always has the topic plate policy applied, so the clean baseline must too, or a screen
    // with a topic snapshot would count as edited before the user touched anything.
    val savedDraft = policy(ReportTime.forSave(initial))
    val cleanDraft = ocrPrefilledPlate?.takeIf { savedDraft.plate.isBlank() }?.let { savedDraft.copy(plate = it) }
    // Text the template wrote on a report that had none is not a user edit.
    val templateOnly = savedDraft.exactHebrewText.isBlank() && templateState.rendered.isNotEmpty() &&
        draft.exactHebrewText == io.github.reihlinstinct.reporter.core.DescriptionTemplates.join(templateState.rendered)
    val draftForEdits = if (templateOnly) draft.copy(exactHebrewText = "") else draft
    val hasUnsavedEdits = (draftForEdits != savedDraft && draftForEdits != cleanDraft) ||
        latitude != initial.confirmedLatitude?.toString().orEmpty() ||
        longitude != initial.confirmedLongitude?.toString().orEmpty() ||
        manualStreet != savedManualStreet || manualHouse != savedManualHouse || manualCross != initial.pendingCross
    // Kept only when the screen leaves composition because of a configuration change. Every other exit
    // (save, discard, back, process death) leaves nothing held.
    val holdOnRotation by rememberUpdatedState {
        ReviewRotationState.Held(initial, draft, latitude, longitude, manualStreet, manualHouse,
            savedManualStreet, savedManualHouse, ocrPrefilledPlate, gpsFilled, templateState, textTyped,
            editing, plates, pendingManualResult, confirmExit, plateEdits, plateRaw, manualCross, addressBaseline, pendingAddressWarnings)
    }
    // Capture raw fields and provenance together on Main, never foldedDraft() (which confirms input).
    // No callback means no codec work, disk I/O, credential request or background recovery activity.
    if (onRecoveryEdit != null) {
        LaunchedEffect(draft, plateRaw, plateEdits, latitude, longitude, manualStreet, manualHouse,
            manualCross, savedManualStreet, savedManualHouse, ocrPrefilledPlate, gpsFilled, textTyped,
            editing, confirmExit, templateState, addressBaseline, pendingAddressWarnings) {
            onRecoveryEdit(io.github.reihlinstinct.reporter.security.ReviewRecoveryCodec.Snapshot(
                draft.plate, draft.plateClass.code, draft.plateRequired, draft.address, draft.subject,
                draft.exactHebrewText, draft.unresolved, draft.confirmedTime, draft.confirmedLatitude,
                draft.confirmedLongitude, plateRaw, plateEdits, latitude, longitude, manualStreet,
                manualHouse, manualCross, savedManualStreet, savedManualHouse, ocrPrefilledPlate,
                gpsFilled, textTyped, editing, confirmExit, templateState.tag,
                templateState.rendered.map { io.github.reihlinstinct.reporter.security.ReviewRecoveryCodec.Sentence(it.id, it.text) },
                templateState.frozen, addressBaseline, pendingAddressWarnings))
        }
    }
    val rotationActivity = context.findActivity()
    DisposableEffect(initial.evidence.stableId) {
        onDispose {
            if (rotationActivity?.isChangingConfigurations == true) ReviewRotationState.hold(holdOnRotation())
            else ReviewRotationState.clear()
        }
    }
    fun requestExit() {
        if (hasUnsavedEdits) confirmExit = true else onBack()
    }

    // Owner instruction 2026-11-10 (phonemsg 01M73E6E2S6AZP46K75QS2S1WY):
    // the separate "confirm time/location/address" and approval buttons are
    // gone - send is the single confirmation. Saving or sending folds the
    // coordinates into the draft exactly like the removed
    // confirm button did.
    fun foldedDraft(): ReviewDraft {
        val lat = latitude.toDoubleOrNull()
        val lon = longitude.toDoubleOrNull()
        val folded = ReportTime.forSave(draft).copy(confirmedLatitude = lat, confirmedLongitude = lon, unresolved = emptySet())
        // Tab review (#266): the fold confirms location only, never
        // the address - address warnings need their own explicit act: editing
        // the address field (its label says "שאישרת") or the lookup's אשר כתובת.
        // And without coordinates the location warnings stay too, so the user
        // keeps the explanation while send is disabled.
        val unsettled = draft.unresolved.intersect(setOf(
            ReviewWarning.ADDRESS_NEEDS_CONFIRMATION.code,
            ReviewWarning.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION.code)) +
            if (lat == null || lon == null) draft.unresolved.intersect(setOf(
                ReviewWarning.MISSING_GPS.code, ReviewWarning.LOCATION_NEEDS_CONFIRMATION.code)) else emptySet()
        return folded.copy(unresolved = unsettled, pendingStreet = manualStreet, pendingHouse = manualHouse, pendingCross = manualCross)
    }
    fun confirmPendingEvidence() {
        draft = foldedDraft()
    }
    suspend fun findAddress() = withContext(Dispatchers.Main) {
        val lat = latitude.toDoubleOrNull() ?: return@withContext
        val lon = longitude.toDoubleOrNull() ?: return@withContext
        geocoding = true
        try {
            suggestions = withContext(Dispatchers.IO) {
                try { addressLookup?.invoke(lat, lon) ?: io.github.reihlinstinct.reporter.evidence.AddressResolver(context).suggest(lat, lon) }
                catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
                catch (_: Exception) { emptyList() }
            }
            geocodeStatus = if (suggestions.isEmpty()) "review.geocode.no_suggestions" else "review.geocode.check_house_number"
        } finally { geocoding = false }
    }
    // The production regional host receives only static region IDs, not GPS.
    // Keep the address lookup explicit, including its first network request.
    var askAddressConsent by rememberSaveable(initial.evidence.stableId) {
        mutableStateOf(initial.address.isBlank() && initial.confirmedLatitude != null && initial.confirmedLongitude != null)
    }
    // Issue #186: optional, user-triggered one-shot location read. The permission is asked only at the tap.
    // The button fills the phone's position, so it is offered only for a photo taken a moment ago.
    val freshCapture = remember(initial.evidence.stableId) {
        io.github.reihlinstinct.reporter.evidence.CurrentLocation.freshCapture(initial.evidence.capturedAtIso, java.time.Instant.now(), java.time.ZoneId.systemDefault())
    }
    var gpsBusy by remember { mutableStateOf(false) }
    var showLocationRationale by remember { mutableStateOf(false) }
    var gpsStatus by remember { mutableStateOf<String?>(null) }
    fun applyDeviceFix(fix: io.github.reihlinstinct.reporter.evidence.DeviceFix) {
        latitude = fix.latitude.toString(); longitude = fix.longitude.toString()
        gpsFilled = true; editing = true; suggestions = emptyList(); geocodeStatus = null
        draft = draft.copy(confirmedLatitude = fix.latitude, confirmedLongitude = fix.longitude,
            unresolved = draft.unresolved - ReviewWarning.MISSING_GPS.code + ReviewWarning.LOCATION_NEEDS_CONFIRMATION.code)
        gpsStatus = "review.location.gps_done"
    }
    fun readDeviceFix() {
        gpsBusy = true; gpsStatus = null
        scope.launch {
            val fix = try { io.github.reihlinstinct.reporter.evidence.CurrentLocation.read(context) }
            catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
            catch (_: Exception) { null }
            gpsBusy = false
            // A slow fix must not replace coordinates the user confirmed (for example through the manual address) meanwhile.
            if (io.github.reihlinstinct.reporter.evidence.CurrentLocation.alreadyLocated(latitude, longitude)) return@launch
            if (fix != null) applyDeviceFix(fix) else gpsStatus = "review.location.gps_failed"
        }
    }
    // Android lint requires FINE to be requested together with COARSE; the user may grant only approximate
    // location, which still allows the network provider.
    val locationPermission = androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions()) { granted ->
        if (granted.values.any { it }) readDeviceFix() else gpsStatus = "review.location.gps_denied"
    }
    suspend fun recognize() = withContext(Dispatchers.Main.immediate) {
        // Keep every Compose state read/write on Android's UI thread, including
        // completion after a worker dispatch. A test frame-clock interceptor may
        // otherwise apply a snapshot notification on the completing worker.
        recognizing = true
        val plateBefore = draft.plate
        val editsBefore = plateEdits
        val bitmap = image?.asAndroidBitmap()
        try {
            val found = withContext(Dispatchers.Default) {
                try { plateRecognizer?.invoke() ?: if (bitmap == null) emptyList() else if (useGoogle) io.github.reihlinstinct.reporter.recognition.MlKitPlateOcr.recognize(bitmap) else io.github.reihlinstinct.reporter.recognition.OfflinePlateOcr(context).recognize(bitmap) }
                catch (_: LinkageError) { emptyList() }
                catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
                catch (_: Exception) { emptyList() }
            }
            withContext(Dispatchers.Main.immediate) {
                plates = if (draft.needsPlate()) found else emptyList()
                if (plateEdits == editsBefore) {
                    val prefilled = PlateEntry.prefill(draft, plates, plateBefore)
                    if (prefilled.plate != draft.plate) ocrPrefilledPlate = prefilled.plate
                    draft = prefilled
                }
                ocrStatus = if (plates.isEmpty()) "review.ocr.no_plate" else "review.ocr.suggestions_found"
            }
        } finally { withContext(kotlinx.coroutines.NonCancellable + Dispatchers.Main.immediate) { recognizing = false } }
    }
    LaunchedEffect(initial.evidence.stableId, image) {
        if (image != null && draft.plate.isEmpty() && draft.needsPlate() && plateEdits == 0) recognize()
    }
    // Issue #424 slice 2b: the suggested description follows the category and the facts. The user's own words are
    // never overwritten (see TemplateSession); the text stays editable and the form still needs the plate in it.
    val templateFacts = ReviewTemplateFacts.build(draft, registrySnapshot)
    val templateTopic = topicSnapshot?.topics?.firstOrNull { it.code == io.github.reihlinstinct.reporter.core.TopicIdentity.code(draft.subject) }
    LaunchedEffect(templateFacts, templateTopic, draft.subject) {
        val applied = io.github.reihlinstinct.reporter.core.TemplateSession.apply(templateTopic, emptyList(), templateFacts, draft.exactHebrewText, templateState)
        templateState = applied.state
        templateNeedsReview = applied.needsReview != null
        if (applied.text != draft.exactHebrewText) draft = draft.edit(text = applied.text)
    }
    ProvideStringsIfMissing {
    val s = LocalStrings.current
    BackHandler(enabled = !categoryMenu && !askAddressConsent) { requestExit() }
    if (confirmExit) AlertDialog(
        onDismissRequest = { confirmExit = false },
        title = { Text(s.t("review.unsaved.title")) },
        text = { Text(s.t("review.unsaved.note")) },
        confirmButton = { TextButton(onClick = { confirmExit = false; onBack() }) { Text(s.t("review.unsaved.discard")) } },
        dismissButton = { TextButton(onClick = { confirmExit = false }) { Text(s.t("review.unsaved.keep")) } },
    )
    if (askAddressConsent) {
        AlertDialog(onDismissRequest = { askAddressConsent = false },
            title = { Text(s.t("review.location.lookup_title")) },
            text = {
                val consentScroll = rememberScrollState()
                val consentParagraphs = listOf("review.edit.geocode_note.p1", "review.edit.geocode_note.p2", "review.edit.geocode_note.p3")
                    .map { s.t(it) }
                Column {
                    if (consentScroll.canScrollForward) {
                        Text("↓", modifier = Modifier.testTag("address-consent-more"))
                    }
                    Column(Modifier.weight(1f, fill = false).verticalScroll(consentScroll)) {
                        consentParagraphs.forEach { Text(it) }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { askAddressConsent = false; scope.launch { findAddress() } }) { Text(s.t("review.location.lookup_yes")) } },
            dismissButton = { TextButton(onClick = { askAddressConsent = false }) { Text(s.t("review.location.lookup_later")) } })
    }
    // Issue #256: the IME must never stay open over the send control.
    val keyboard = LocalSoftwareKeyboardController.current
    val focusManager = LocalFocusManager.current
    val dismissKeyboard = { focusManager.clearFocus(); keyboard?.hide() }
    Column(Modifier.fillMaxSize().systemBarsPadding().imePaddingCompat().padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        recoveryActions?.let { ReviewRecoveryControls(it) }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(s.t("review.title"), style = MaterialTheme.typography.titleLarge)
            TextButton(onClick = { if (editing) dismissKeyboard(); editing = !editing }) { Text(s.t(if (editing) "review.edit.done" else "review.edit.start")) }
        }
        image?.let { Image(it, s.t("review.image_description"), modifier = Modifier.fillMaxWidth().height(220.dp)) }
        photoStrip?.invoke()
        val selectedCode = io.github.reihlinstinct.reporter.core.TopicIdentity.code(draft.subject)
        val selectedRows = topicSnapshot?.topics.orEmpty().filter { it.code == selectedCode }
        val selectedTopic = selectedRows.firstOrNull()
        val selectedLabel = selectedRows.map { it.path.joinToString(" / ") }.distinct().let { paths ->
            if (paths.size > 1) paths.joinToString("; ") else selectedTopic?.name
        }
        val removed = topicSnapshot != null && selectedCode != null && selectedTopic == null
        val canBrowseTopics = topicSnapshot != null || topicsAvailable
        val topicNote = when {
            topicSnapshot == null && noDeviceCredential -> s.t("review.submit.no_device_lock")
            topicsLoading -> s.t("topics.loading")
            removed -> s.t("topics.removed")
            !canBrowseTopics -> s.t("topics.connection_needed")
            topicSnapshot == null -> s.t("topics.unavailable")
            else -> ""
        }
        TextButton(enabled = canBrowseTopics && !topicsLoading && (topicSnapshot != null || !noDeviceCredential), onClick = {
            openTopics?.invoke(); categoryMenu = true
        }, modifier = Modifier.semantics { stateDescription = topicNote }) {
            Text(selectedLabel ?: s.t("topics.choose"), Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
        }
        if (topicNote.isNotBlank()) Text(topicNote, Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
        topicSnapshot?.let { snapshot ->
            Text(snapshot.knownCheckDate()?.let { date -> s.t("topics.updated", mapOf("date" to date.toString())) } ?: s.t("topics.updated_unknown"))
            if (snapshot.stale(java.time.Instant.now())) Text(s.t("topics.stale"), Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
        }
        if (categoryMenu && topicSnapshot != null && canBrowseTopics) CityTopicPicker(
            topicSnapshot.topics, selectedCode, recentTopics, topicAliases,
            dismiss = { categoryMenu = false }, choose = { topic ->
                draft = policy(io.github.reihlinstinct.reporter.core.TemplateSession.withSubject(draft, "municipal:" + topic.code, textTyped))
                if (!draft.needsPlate()) plates = emptyList()
                topicSelected?.invoke(topic.code); categoryMenu = false
            })
        Text(s.t("review.category_note"), style = MaterialTheme.typography.bodySmall)
        // Issue #158: experimental, advisory only. Silent unless the private model is on the phone and scores high.
        val sidewalkCode = io.github.reihlinstinct.reporter.recognition.SidewalkSuggestion.SIDEWALK_SUBJECT_CODE
        val sidewalkTopicAvailable = topicSnapshot?.topics.orEmpty().any { it.code == sidewalkCode }
        if (templateNeedsReview) {
            val reason = s.t("review.template.needs_review")
            val notice = if (!editing && draft.exactHebrewText.isBlank()) {
                "$reason ${s.t("review.template.write_manually", mapOf("edit" to s.t("review.edit.start")))}"
            } else reason
            Text(notice, style = MaterialTheme.typography.bodySmall,
                modifier = Modifier.testTag("template-needs-review").semantics {
                    liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite
                })
        }
        val showSidewalkSuggestion = sidewalkTopicAvailable && io.github.reihlinstinct.reporter.recognition.SidewalkSuggestion.shouldSuggest(sidewalkScore, selectedCode)
        // Issues #105/#109: a hint, never a decision. Tapping it is the user's explicit choice; nothing is selected or sent for them.
        // When the private sidewalk suggestion shows, the stub hint stays hidden so two hints never compete.
        val suggester = remember { io.github.reihlinstinct.reporter.core.StubCategorySuggester() }
        val suggestionHint = topicSnapshot?.takeIf { !showSidewalkSuggestion }?.let { snapshot ->
            io.github.reihlinstinct.reporter.core.CategorySuggestions.visible(
                io.github.reihlinstinct.reporter.core.CategorySuggestions.safely(
                    suggester,
                    io.github.reihlinstinct.reporter.core.SuggestionInput(snapshot.topics, recentTopics)),
                snapshot.topics, selectedCode).firstOrNull()
        }
        val suggestionTopic = suggestionHint?.let { hint -> topicSnapshot?.topics?.firstOrNull { it.code == hint.code } }
        val suggestionPercent = suggestionHint?.let { io.github.reihlinstinct.reporter.core.CategorySuggestions.percent(it) }
        if (suggestionTopic != null && suggestionPercent != null && selectedCode == null && canBrowseTopics) {
            TextButton(onClick = {
                draft = policy(io.github.reihlinstinct.reporter.core.TemplateSession.withSubject(draft, "municipal:" + suggestionTopic.code, textTyped))
                if (!draft.needsPlate()) plates = emptyList()
                topicSelected?.invoke(suggestionTopic.code)
            }) {
                // The stub's confidence is a constant, not an estimate for this photo, so the percent stays hidden until a real model computes one.
                if (SHOW_SUGGESTION_PERCENT) Text(s.t("review.suggestion_hint", mapOf("category" to suggestionTopic.name, "percent" to suggestionPercent)))
                else Text(s.t("review.suggestion_hint_plain", mapOf("category" to suggestionTopic.name)))
            }
            TextButton(enabled = !topicsLoading, onClick = { openTopics?.invoke(); categoryMenu = true }) { Text(s.t("review.suggestion_change")) }
            if (suggestionPercent < 50) Text(s.t("review.suggestion_low"), style = MaterialTheme.typography.bodySmall)
        }
        if (showSidewalkSuggestion) {
            TextButton(onClick = {
                draft = policy(io.github.reihlinstinct.reporter.core.TemplateSession.withSubject(draft, "municipal:" + sidewalkCode, textTyped))
                if (!draft.needsPlate()) plates = emptyList()
                topicSelected?.invoke(sidewalkCode)
            }, modifier = Modifier.fillMaxWidth().testTag("sidewalk_suggestion")) { Text(s.t("review.suggest.sidewalk")) }
        }
        if (!editing) {
            if (draft.needsPlate()) {
                if (draft.plateClass != PlateClass.REGULAR && draft.plate.isNotBlank()) SpecialPlate(PlateClasses.text(draft.plate, draft.plateClass), draft.plateClass, reviewPlateClassText(s, draft), Modifier.testTag("review-plate"))
                else if (IsraeliPlateStyle.isRegular(draft.plate)) IsraeliPlate(draft.plate, reviewPlateText(s, draft.plate), Modifier.testTag("review-plate"))
                else Text(reviewPlateText(s, draft.plate), style = MaterialTheme.typography.titleMedium)
                RegistryStatus(registryPlate, registryLookup) { registrySnapshot = it }
                if (recognizing) { LinearProgressIndicator(Modifier.fillMaxWidth()); Text(s.t("review.ocr.analyzing")) }
                Text(ocrStatus?.let { s.t(it) }.orEmpty(), style = MaterialTheme.typography.bodySmall)
                plates.forEach { plate -> TextButton(onClick = { draft = draft.edit(plate = plate, plateClass = PlateClass.REGULAR) }) { Text(reviewPlateSuggestionText(s, plate)) } }
            }
            Text(reviewAddressText(s, draft.address))
            if (draft.address.isBlank() && (draft.evidence.latitude != null && draft.evidence.longitude != null || gpsFilled)) {
                Text(s.t("review.edit.geocode_note"), style = MaterialTheme.typography.bodySmall)
                if (geocoding) Text(s.t("review.geocode.loading"))
                Text(geocodeStatus?.let { s.t(it) }.orEmpty())
                suggestions.forEach { suggestion ->
                    TextButton(onClick = { draft = draft.edit(address = suggestion.streetAndHouse).copy(unresolved = draft.unresolved + ReviewWarning.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION.code); addressBaseline = suggestion.streetAndHouse; pendingAddressWarnings = pendingAddressWarnings + ReviewWarning.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION.code; editing = true }) {
                        Text(reviewAddressSuggestionText(s, suggestion.streetAndHouse))
                    }
                }
            }
            Text(draft.exactHebrewText.ifBlank { s.t("review.text_missing") })
            if (draft.unresolved.isNotEmpty()) Text(unresolvedText(s, draft.unresolved), style = MaterialTheme.typography.bodySmall)
        }
        if (editing) {

        if (draft.needsPlate()) {
        if (useGoogle) Text(s.t("review.edit.privacy_note"))
        Button(enabled = image != null && !recognizing, onClick = { scope.launch { recognize() } }, modifier = Modifier.fillMaxWidth()) { Text(s.t(if (recognizing) "review.edit.recognizing" else "review.edit.suggest_plate")) }
        Text(ocrStatus?.let { s.t(it) }.orEmpty())
        plates.forEach { plate -> TextButton(onClick = { draft = draft.edit(plate = plate, plateClass = PlateClass.REGULAR) }) { Text(reviewPlateSuggestionText(s, plate)) } }
        // One plate field, no type picker: the type is read from the typed text (digits = regular, hyphen or trailing mem = police, CD or CC prefix).
        if (draft.needsPlate()) OutlinedTextField(plateRaw, { input ->
                if (PlateDetect.allowed(input)) {
                    plateEdits++
                    val found = PlateDetect.detect(input)
                    plateRaw = input
                    // A description the template wrote follows the plate through the template; stripping lines would drop it whole.
                    val templateOwned = templateState.rendered.isNotEmpty() &&
                        io.github.reihlinstinct.reporter.core.DescriptionTemplates.isUntouched(draft.exactHebrewText, templateState.rendered)
                    val text = if (templateOwned) draft.exactHebrewText else PlateDetect.textAfterChange(draft.exactHebrewText, draft.plate, draft.plateClass, found.plateClass)
                    draft = draft.edit(plate = found.plate, plateClass = found.plateClass, text = text)
                }
            }, singleLine = true,
            isError = plateRaw.isNotBlank() && !PlateClasses.ready(draft.plate, draft.plateClass),
            visualTransformation = if (draft.plateClass == PlateClass.REGULAR && plateRaw.all { it.isDigit() }) PlateEntry else VisualTransformation.None,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Text, autoCorrectEnabled = false, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { dismissKeyboard() }),
            textStyle = MaterialTheme.typography.titleLarge.copy(textDirection = TextDirection.Ltr),
            label = { Text(s.t("review.edit.plate_field")) }, modifier = Modifier.width(216.dp))
        RegistryStatus(registryPlate, registryLookup) { registrySnapshot = it }
        }
        OutlinedTextField(draft.address, {
            // Editing the field labeled "רחוב ומספר בית שאישרת" IS the explicit
            // address confirmation (Tab #266); the save/send fold does not
            // clear address warnings. But only a CHANGED value confirms:
            // typing and deleting back to the baseline re-flags the warning.
            val edited = draft.edit(address = it)
            draft = edited.copy(unresolved = edited.unresolved -
                ReviewWarning.ADDRESS_NEEDS_CONFIRMATION.code - ReviewWarning.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION.code +
                if (it != addressBaseline) emptySet() else pendingAddressWarnings)
            if (!gpsFilled && (draft.evidence.latitude == null || draft.evidence.longitude == null)) {
                latitude = ""; longitude = ""; clearManualResult(); manualGeneration++
                draft = draft.copy(confirmedLatitude = null, confirmedLongitude = null,
                    unresolved = draft.unresolved + ReviewWarning.LOCATION_NEEDS_CONFIRMATION.code)
            }
        }, label = { Text(s.t("review.edit.address_field")) }, modifier = Modifier.fillMaxWidth())
        if (draft.evidence.latitude != null && draft.evidence.longitude != null || gpsFilled) {
        Text(s.t("review.edit.geocode_note"))
        Button(enabled = !geocoding && latitude.toDoubleOrNull() != null && longitude.toDoubleOrNull() != null, onClick = {
            scope.launch { findAddress() }
        }, modifier = Modifier.fillMaxWidth()) { Text(s.t("review.edit.geocode_button")) }
        if (geocoding) Text(s.t("review.geocode.loading"))
        Text(geocodeStatus?.let { s.t(it) }.orEmpty())
        suggestions.forEach { suggestion ->
            TextButton(onClick = { draft = draft.edit(address = suggestion.streetAndHouse).copy(unresolved = draft.unresolved + ReviewWarning.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION.code); addressBaseline = suggestion.streetAndHouse; pendingAddressWarnings = pendingAddressWarnings + ReviewWarning.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION.code }) {
                Text(reviewAddressSuggestionText(s, suggestion.streetAndHouse))
            }
        }
        }
        OutlinedTextField(draft.exactHebrewText, { textTyped = true; draft = draft.edit(text = it) }, label = { Text(s.t("review.edit.text_field")) }, modifier = Modifier.fillMaxWidth(), minLines = 3)
        Text(reviewAddressText(s, draft.address))
        if (draft.unresolved.isNotEmpty()) Text(unresolvedText(s, draft.unresolved))
        }
        if (showLocationRationale) AlertDialog(
            onDismissRequest = { showLocationRationale = false },
            title = { Text(s.t("review.location.permission_title")) },
            text = { Text(s.t("review.location.permission_explain")) },
            confirmButton = { TextButton(onClick = {
                showLocationRationale = false
                locationPermission.launch(arrayOf(android.Manifest.permission.ACCESS_FINE_LOCATION, android.Manifest.permission.ACCESS_COARSE_LOCATION))
            }) { Text(s.t("review.location.permission_continue")) } },
            dismissButton = { TextButton(onClick = { showLocationRationale = false }) {
                Text(s.t("review.location.permission_manual"))
            } })
        gpsStatus?.let { Text(s.t(it), style = MaterialTheme.typography.bodySmall) }
        if (latitude.toDoubleOrNull() == null || longitude.toDoubleOrNull() == null) {
            Text(s.t("review.location.missing_plain"))
            if (freshCapture) Button(enabled = !gpsBusy, onClick = {
                val granted = listOf(android.Manifest.permission.ACCESS_FINE_LOCATION, android.Manifest.permission.ACCESS_COARSE_LOCATION).any {
                    androidx.core.content.ContextCompat.checkSelfPermission(context, it) == android.content.pm.PackageManager.PERMISSION_GRANTED
                }
                if (granted) readDeviceFix()
                else showLocationRationale = true
            }, modifier = Modifier.fillMaxWidth().testTag("use_current_location")) { Text(s.t("review.location.gps_button")) }
            if (freshCapture && gpsBusy) Text(s.t("review.location.gps_loading"))
            OutlinedTextField(manualStreet, { manualStreet = it; clearManualResult(); crossingResult = null; manualGeneration++; manualError = false; manualNoMatch = false }, label = { Text(s.t("review.location.street")) }, modifier = Modifier.fillMaxWidth())
            val localStreetSuggestions = remember(manualStreet, streetSuggestions) {
                streetSuggestions?.invoke(manualStreet).orEmpty()
            }
            localStreetSuggestions.filter { it != manualStreet }.forEach { candidate ->
                TextButton(onClick = {
                    manualStreet = candidate
                    clearManualResult(); crossingResult = null
                    manualGeneration++; manualError = false; manualNoMatch = false
                }, modifier = Modifier.fillMaxWidth().testTag("street-suggestion")) { Text(candidate) }
            }
            OutlinedTextField(manualHouse, { manualHouse = it; clearManualResult(); crossingResult = null; manualGeneration++; manualError = false; manualNoMatch = false }, label = { Text(s.t("review.location.house")) }, modifier = Modifier.fillMaxWidth(),
                singleLine = true, keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done), keyboardActions = KeyboardActions(onDone = { dismissKeyboard() }))
            if (crossingLookup != null) {
                OutlinedTextField(manualCross, { manualCross = it; crossingResult = null; manualGeneration++; manualError = false; manualNoMatch = false }, label = { Text(s.t("review.location.cross_street")) }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                if (manualCross.isNotBlank() && manualHouse.isBlank()) {
                    Button(enabled = addressDataAvailable && !manualError && !manualNoMatch && !manualBusy && manualStreet.isNotBlank(), onClick = {
                        if (manualBusy) return@Button
                        val generation = manualGeneration
                        val a = manualStreet
                        val b = manualCross
                        manualBusy = true; manualError = false; manualNoMatch = false; clearManualResult(); crossingResult = null
                        scope.launch {
                            try {
                                val result = withContext(Dispatchers.IO) { crossingLookup.invoke(a, b) }
                                if (generation == manualGeneration) crossingResult = result
                            } catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
                            // Crossing failures must not show street/house-specific no-match guidance.
                            catch (_: Exception) { if (generation == manualGeneration) manualError = true }
                            finally { manualBusy = false }
                        }
                    }, modifier = Modifier.fillMaxWidth()) { Text(s.t("review.location.find_crossing")) }
                }
                crossingResult?.let { result ->
                    Text(s.t("review.location.crossing_result", mapOf("address" to result.address)))
                    Text(s.t("review.location.crossing_note"), style = MaterialTheme.typography.bodySmall)
                    Text(s.t("review.location.confirm_note"))
                    Button(onClick = {
                        latitude = result.latitude.toString(); longitude = result.longitude.toString()
                        addressBaseline = result.address; pendingAddressWarnings = emptySet()
                        val line = intersectionDescriptionLine(s, result.streetNameA, result.streetNameB)
                        // The line is now part of the text the user reviews: keep it across a later category change, and replace an older crossing line.
                        textTyped = true
                        draft = draft.edit(address = result.address, text = withIntersectionLine(withoutIntersectionLine(s, draft.exactHebrewText), line)).copy(confirmedLatitude = result.latitude,
                            confirmedLongitude = result.longitude,
                            unresolved = draft.unresolved - ReviewWarning.MISSING_GPS.code - ReviewWarning.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION.code - ReviewWarning.ADDRESS_NEEDS_CONFIRMATION.code - ReviewWarning.LOCATION_NEEDS_CONFIRMATION.code)
                        crossingResult = null
                    }, modifier = Modifier.fillMaxWidth()) { Text(s.t("review.location.confirm_address")) }
                }
            }
            Text(s.t("review.location.offline_note"), style = MaterialTheme.typography.bodySmall)
            Button(enabled = addressDataAvailable && !manualError && !manualNoMatch && !manualBusy && manualAddressLookup != null && manualStreet.isNotBlank() && manualHouse.isNotBlank(), onClick = {
                val lookup = manualAddressLookup ?: return@Button
                if (manualBusy) return@Button
                val generation = manualGeneration
                val street = manualStreet
                val house = manualHouse
                manualBusy = true; manualError = false; manualNoMatch = false; clearManualResult()
                scope.launch {
                    try {
                        val result = withContext(Dispatchers.IO) { lookup(street, house) }
                        if (generation == manualGeneration) manualResult = result
                    } catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
                    catch (_: io.github.reihlinstinct.reporter.municipal.AddressLookupNoMatch) { if (generation == manualGeneration) manualNoMatch = true }
                    catch (_: Exception) { if (generation == manualGeneration) manualError = true }
                    finally { manualBusy = false }
                }
            }, modifier = Modifier.fillMaxWidth()) { Text(s.t("review.location.find_address")) }
            if (!addressDataAvailable) Text(s.t("review.location.lookup_unavailable"))
            else if (manualNoMatch) Text(s.t("review.location.lookup_no_match"))
            else if (manualError || (manualAddressLookup == null && crossingLookup == null)) Text(s.t("review.location.lookup_failed"))
            else if (manualAddressLookup == null && crossingLookup != null) {
                Text(s.t("review.location.exact_lookup_unavailable"))
            }
            pendingManualResult?.takeIf { addressDataAvailable }?.let { result ->
                Text(reviewAddressSuggestionText(s, result.address))
                Text(s.t("review.location.confirm_note"))
                Button(onClick = {
                    latitude = result.latitude.toString(); longitude = result.longitude.toString()
                    addressBaseline = result.address; pendingAddressWarnings = emptySet()
                    // An exact address replaces an earlier crossing line: that line no longer describes the spot.
                    val withoutLine = withoutIntersectionLine(s, draft.exactHebrewText)
                    if (withoutLine != draft.exactHebrewText) textTyped = true
                    draft = draft.edit(address = result.address, text = withoutLine).copy(confirmedLatitude = result.latitude,
                        confirmedLongitude = result.longitude,
                        unresolved = draft.unresolved - ReviewWarning.MISSING_GPS.code - ReviewWarning.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION.code - ReviewWarning.ADDRESS_NEEDS_CONFIRMATION.code - ReviewWarning.LOCATION_NEEDS_CONFIRMATION.code)
                    clearManualResult()
                }, modifier = Modifier.fillMaxWidth()) { Text(s.t("review.location.confirm_address")) }
            }
        }
        Button(onClick = { confirmPendingEvidence(); onSave(draft) }, modifier = Modifier.fillMaxWidth()) { Text(s.t("review.save_draft")) }
        if (onSubmit != null && missingCredentialKeys.isNotEmpty()) {
            // Owner 2026-11-09: when required municipal values are unset, say which
            // ones and grey out send (UI only; the unlock gate before submit is unchanged).
            // Only where a live submit exists - a trial/disabled build shows the
            // generic disabled button instead.
            Text(s.t("review.submit.missing_credentials") + " " + missingCredentialKeys.joinToString(", ") { s.t(it) }, style = MaterialTheme.typography.bodySmall)
        }
        if (onSubmit != null && noDeviceCredential) {
            // Issue #260: with no device lockscreen the unlock gate cannot run.
            // Blocking note and a greyed send - no bypass, no silent no-op.
            Text(s.t("review.submit.no_device_lock"), style = MaterialTheme.typography.bodySmall)
        }
        val plateInDescription = io.github.reihlinstinct.reporter.core.PlatePolicy.descriptionContainsPlate(draft)
        if (draft.needsPlate() && !plateInDescription) {
            Text(s.t("registry.plate_text_required"), Modifier.semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
            TextButton(enabled = PlateClasses.ready(draft.plate, draft.plateClass), onClick = {
                // User explicitly inserts it here, before seeing/confirming the outgoing text.
                draft = draft.edit(text = s.t("registry.plate_text", mapOf("plate" to PlateClasses.text(draft.plate, draft.plateClass))) + "\n" + draft.exactHebrewText)
            }) { Text(s.t("registry.insert_plate")) }
        }
        if (!draft.needsPlate()) Text(s.t("plate_categories.enable_hint"), style = MaterialTheme.typography.bodySmall)
        if (onSubmit != null) {
            // Send the draft this screen actually shows, not some other copy.
            // N4: when the lock state disables send, TalkBack announces why.
            val sendModifier = if (noDeviceCredential) Modifier.fillMaxWidth().semantics { stateDescription = s.t("review.submit.no_device_lock") } else Modifier.fillMaxWidth()
            Button(enabled = selectedTopic != null && topicsAvailable && plateInDescription && foldedDraft().isReady() && !submitting && missingCredentialKeys.isEmpty() && !noDeviceCredential, onClick = {
                confirmPendingEvidence()
                dismissKeyboard()
                // Runs 42853563754 / 42880867432: an ENABLED send button's
                // semantics click no-opped silently. First proof point:
                // does the click reach this lambda at all?
                Log.i("SUBMIT_FLOW", "send onClick reached: ready=${draft.isReady()} submitting=$submitting")
                onSubmit(ReportTime.forSend(ReportTime.forSave(draft)))
            }, modifier = sendModifier) { Text(s.t(if (submitting) "review.submit.sending" else "review.submit.button")) }
            if (submissionNote.isNotEmpty()) Text(submissionNote, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("submission-note"))
        } else {
            Button(onClick = {}, enabled = false, modifier = Modifier.fillMaxWidth()) { Text(s.t("review.submit.disabled_button")) }
            Text(s.t("review.submit.unavailable"), style = MaterialTheme.typography.bodySmall)
        }
        TextButton(onClick = ::requestExit, modifier = Modifier.fillMaxWidth()) { Text(s.t("review.back")) }
    }
    }
}

internal tailrec fun Context.findActivity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}

/** Flip to true only when the suggester computes a real confidence (owner: hide the stub percent, 2026-11-16). */
private const val SHOW_SUGGESTION_PERCENT = false
