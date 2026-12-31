package io.github.reihlinstinct.reporter.i18n

import io.github.reihlinstinct.reporter.core.Evidence
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.ledger.DraftCodec
import io.github.reihlinstinct.reporter.ui.ReviewWarning
import io.github.reihlinstinct.reporter.ui.initialReviewWarnings
import io.github.reihlinstinct.reporter.ui.reportsOpenReadyText
import io.github.reihlinstinct.reporter.ui.reportsOpenDraftText
import io.github.reihlinstinct.reporter.ui.reviewAddressSuggestionText
import io.github.reihlinstinct.reporter.ui.reviewAddressText
import io.github.reihlinstinct.reporter.ui.reviewGpsText
import io.github.reihlinstinct.reporter.ui.reviewPlateSuggestionText
import io.github.reihlinstinct.reporter.ui.reviewPlateText
import io.github.reihlinstinct.reporter.ui.reviewTimeText
import io.github.reihlinstinct.reporter.ui.reviewWarningLabels
import io.github.reihlinstinct.reporter.ui.unresolvedText
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Issue #115 PR-2b: ReviewScreen.kt, CaptureScreen.kt and ReportsScreen.kt read every
 * user-visible text from the catalog, and a draft's review questions (`unresolved`) are
 * stored as stable codes that are translated when shown. The Hebrew values are pinned
 * to the literals those files had before the extraction (main at v0.14.3), byte for byte.
 */
class ReviewCaptureReportsExtractionTest {

    private val catalog = I18nTestFiles.realCatalog()
    private val raw = JSONObject(I18nTestFiles.realCatalogText()).getJSONObject("strings")
    /** The catalog default (the source language, Hebrew) and English, named by its own name (td423). */
    private val source = I18nTestFiles.defaultCode()
    private val he = Strings(catalog, source)
    private val en = Strings(catalog, I18nTestFiles.codeNamed("English"))
    private val lri = I18nTestFiles.LRI
    private val fsi = I18nTestFiles.FSI
    private val pdi = I18nTestFiles.PDI
    private val rli = "\u2067"

    /** Key -> the Hebrew literal it replaced; a `${...}` value is the `{placeholder}` here. */
    private val review = linkedMapOf(
        "review.title" to "בדיקת הדיווח",
        "review.edit.start" to "ערוך",
        "review.edit.done" to "סיום עריכה",
        "review.image_description" to "צילום ראיה",
        "review.category_note" to "בחר קטגוריה לבדיקה",
        // Owner-approved wording, 2026-11-16 (#105/#109 slice 2). The other languages are machine drafts.
        "review.suggestion_hint" to "הצעה: {category} ({percent}% ביטחון)",
        // Derived from the approved hint by dropping the percent, per the owner's "תסתיר" (2026-11-16).
        "review.suggestion_hint_plain" to "הצעה: {category}",
        "review.suggestion_change" to "שנה קטגוריה",
        "review.suggestion_low" to "הצעה ראשונית בלבד, בדוק ובחר",
        "review.plate_not_confirmed" to "לא אושרה",
        "review.ocr.analyzing" to "מנתח את הצילום במכשיר...",
        "review.ocr.no_plate" to "לא זוהתה לוחית; ניתן לערוך",
        "review.ocr.suggestions_found" to "נמצאו הצעות. בדוק כל ספרה בצילום",
        "review.address" to "כתובת: {address}",
        "review.address_missing" to "נדרשת השלמה בעריכה",
        "review.text_missing" to "תיאור הדיווח נדרש בעריכה",
        "review.unresolved" to "דרוש בירור: {items}",
        "review.edit.original_time_title" to "זמן הראיה המקורי",
        "review.edit.gps" to "GPS: {status}",
        "review.edit.gps_missing" to "חסר",
        "review.edit.gps_read" to "נקרא מהראיה",
        "review.edit.privacy_note" to "התמונות והלוחיות מעובדות במכשיר ואינן נשלחות ל-Google. ML Kit שולח ל-Google נתוני שימוש וביצועים ועשוי לפנות לשרתיה לעדכונים. תוצאה היא הצעה בלבד.",
        "review.edit.recognizing" to "מזהה במכשיר...",
        "review.edit.suggest_plate" to "הצע לוחית מתוך הצילום",
        "review.edit.plate_field" to "מספר לוחית (ספרות בלבד)",
        "review.edit.address_field" to "רחוב ומספר בית שאישרת",
        // Approved regional/IP disclosure replaces the historical geocoder wording (PR702).
        "review.edit.geocode_note" to "קובצי הכתובות יורדו מ-GitHub. מזהי האזורים מעידים על האזור המשוער של התמונה, ו-GitHub רואה גם את כתובת ה-IP שלך. לא נשלחים קואורדינטות מדויקות, כתובת שהקלדת או פרטי מדווח.",
        "review.edit.geocode_button" to "חפש הצעות כתובת לפי המיקום",
        "review.geocode.no_suggestions" to "אין הצעות, הזן כתובת שבדקת",
        "review.geocode.check_house_number" to "בדוק ואשר את מספר הבית בעצמך",
        "review.address_suggestion" to "הצעה בלבד: {address}",
        "review.edit.text_field" to "הטקסט המדויק לבדיקה",
        "review.location.missing_plain" to "לא נמצא מיקום בתמונה. אפשר לבחור כתובת מדויקת בירושלים ולאשר אותה בנפרד.",
        "review.location.street" to "רחוב בירושלים",
        "review.location.house" to "מספר בית",
        "review.location.offline_note" to "החיפוש משתמש בנתוני כתובות לפי אזור, מהאינטרנט או מהמטמון. אין שימוש במיקום המכשיר ואין שינוי בתמונה.",
        "review.location.find_address" to "חפש כתובת מדויקת",
        "review.location.lookup_failed" to "לא נמצאה כתובת יחידה, או שנתוני האזור אינם זמינים. בדוק את החיבור, הרחוב ומספר הבית. אין לנחש מיקום.",
        "review.location.confirm_note" to "אשר רק אם זו כתובת האירוע שבדקת. המיקום יישמר כאישור שלך, בנפרד מנתוני התמונה המקוריים.",
        "review.location.confirm_address" to "אשר את כתובת האירוע",
        "review.edit.time_field" to "זמן הצילום (24 שעות)",
        "review.edit.latitude_field" to "קו רוחב",
        "review.edit.longitude_field" to "קו אורך",
        "review.save_draft" to "שמור טיוטה",
        "review.submit.button" to "שלח לעירייה",
        "review.submit.sending" to "שולח לעירייה...",
        "review.submit.missing_credentials" to "לא ניתן לשלוח - יש להגדיר בהגדרות את הערכים:",
        "review.submit.disabled_button" to "שלח",
        "review.submit.unavailable" to "שליחה אינה זמינה בגרסת הבדיקה",
        "review.submit.no_device_lock" to "הגדר נעילת מסך", // twin of shell.submit.no_device_lock; shell and review keys are prefix-checked separately
        "review.back" to "חזור",
        "review.geocode.loading" to "מחפש רחוב ומספר בית לפי מיקום התמונה…",
        "review.location.hide_advanced" to "הסתר תיקון מיקום מתקדם",
        "review.location.advanced_note" to "רק אם המיקום חסר או שגוי: הזן קואורדינטות שבדקת. מיקום התמונה המקורי נשמר בנפרד.",
        "review.location.lookup_title" to "למצוא רחוב ומספר בית?",
        "review.location.lookup_yes" to "כן, חפש כתובת",
        "review.location.lookup_later" to "לא עכשיו",
        "review.location.missing" to "חסר מיקום מאושר; יש להשלים מיקום לפני אישור הדיווח.",
    )

    /**
     * The old literals had an explicit LRI..PDI around these values
     * (`"לוחית: \u2066${...}\u2069"`); the catalog now supplies the isolate, so the value is
     * the literal without them. The rendered Hebrew stays byte-identical (pinned below).
     */
    private val isolatedByTheCatalog = linkedMapOf(
        "review.plate" to "לוחית: {plate}",
        "review.plate_suggestion" to "הצעה בלבד: {plate}",
        "review.time" to "זמן: {time}",
    )

    /** The review questions: key -> the Hebrew text that drafts stored before PR-2b. */
    private val warnings = linkedMapOf(
        "review.warning.missing_gps" to "GPS חסר",
        "review.warning.missing_time" to "זמן חסר",
        "review.warning.timezone_needs_confirmation" to "אזור זמן דורש אישור",
        "review.warning.address_needs_confirmation" to "כתובת ומספר בית דורשים אישור",
        "review.warning.suggested_address_needs_confirmation" to "כתובת דורשת אישור",
        "review.warning.time_needs_confirmation" to "זמן דורש אישור",
        "review.warning.location_needs_confirmation" to "מיקום דורש אישור",
    )

    private val capture = linkedMapOf(
        "capture.title" to "צילום ראיה מקורית",
        "capture.camera_unavailable" to "המצלמה אינה זמינה",
        "capture.failed" to "הצילום נכשל, לא נשמרה ראיה",
        "capture.saving" to "שומר...",
        "capture.shutter" to "צלם",
        "capture.back" to "חזור",
    )

    private val reports = linkedMapOf(
        "reports.title" to "הדיווחים שלי",
        "reports.drafts.title" to "טיוטות",
        "reports.drafts.empty" to "אין טיוטות",
        "reports.drafts.open" to "פתח טיוטה {id}",
        "reports.ready.title" to "מוכנים לשליחה",
        "reports.ready.empty" to "אין דיווחים מוכנים לשליחה",
        "reports.ready.open" to "פתח דיווח {id}",
        "reports.history.title" to "היסטוריית דיווחים",
        "reports.history.empty" to "אין דיווחים שנשלחו עדיין. שליחה חיה תופעל רק באישור נפרד, וסטטוס יגיע מדואר העירייה בלבד.",
    )

    private val all get() = review + isolatedByTheCatalog + warnings + capture + reports

    private val languages = I18nTestFiles.languageCodes()

    private val sources = mapOf(
        "ReviewRecoveryControls.kt" to "src/main/java/io/github/reihlinstinct/reporter/ui/ReviewRecoveryControls.kt",
        "ReviewScreen.kt" to "src/main/java/io/github/reihlinstinct/reporter/ui/ReviewScreen.kt",
        "ReviewTexts.kt" to "src/main/java/io/github/reihlinstinct/reporter/ui/ReviewTexts.kt",
        "ReportsScreen.kt" to "src/main/java/io/github/reihlinstinct/reporter/ui/ReportsScreen.kt",
        "CaptureScreen.kt" to "src/main/java/io/github/reihlinstinct/reporter/capture/CaptureScreen.kt",
        "CameraReadinessPolicy.kt" to "src/main/java/io/github/reihlinstinct/reporter/capture/CameraReadinessPolicy.kt",
        "AppShell.kt" to "src/main/java/io/github/reihlinstinct/reporter/ui/AppShell.kt",
    )

    private fun source(name: String): String = I18nTestFiles.moduleFile(sources.getValue(name)).readText(Charsets.UTF_8)

    /** Every literal that names a review./capture./reports. key (t() calls and keys held in state). */
    private val keyLiteral = Regex(""""((?:review|capture|reports)\.[a-z0-9_]+(?:\.[a-z0-9_]+)*)"""")

    private fun keysNamedIn(name: String): Set<String> = keyLiteral.findAll(source(name)).map { it.groupValues[1] }.toSet()

    private fun draft(unresolved: Set<String>) =
        ReviewDraft(Evidence("stable-x", "a".repeat(64), "2026-01-01T12:00:00Z", 31.0, 35.0), "", "", "", "", unresolved)

    @Test
    fun extractedHebrewValuesEqualTheOldLiteralsByteForByte() {
        for ((key, literal) in all) {
            assertEquals("he value of $key", literal, raw.getJSONObject(key).getString(source))
        }
    }

    @Test
    fun plainHebrewValuesRenderExactlyAsBefore() {
        for ((key, literal) in all) {
            if (literal.contains('{')) continue
            assertEquals(key, literal, catalog.t(source, key))
        }
    }

    @Test
    fun everyUsedKeyExistsInAllFiveLanguagesAndEveryScreenKeyIsUsed() {
        val used = keysNamedIn("ReviewRecoveryControls.kt") + keysNamedIn("ReviewScreen.kt") + keysNamedIn("ReviewTexts.kt") +
            keysNamedIn("ReportsScreen.kt") + keysNamedIn("CaptureScreen.kt") + keysNamedIn("CameraReadinessPolicy.kt")
        for (key in used) {
            val entry = catalog.rawEntry(key)
            assertTrue("$key is used but missing from strings.json", entry != null)
            for (code in languages) assertTrue("$key/$code", entry!!.optString(code).isNotBlank())
        }
        // The 2026-11-10 single-confirmation change (owner instruction, phonemsg
        // 01M73E6E2S6AZP46K75QS2S1WY) retired the approval/confirm/preview keys and
        // renamed the reports buckets from pending/approved to drafts/ready.
        val retired = setOf("review.edit.original_time_title", "review.edit.time_field", "review.approval_note", "review.edit.latitude_field", "review.edit.longitude_field", "review.edit.timezone_toggle", "review.edit.timezone_field", "review.edit.timezone_note", "review.location.show_advanced", "review.location.hide_advanced", "review.location.advanced_note", "review.location.missing", "review.location.enter_missing",
            "review.approve_button", "review.approved", "review.not_approved", "review.edit.confirm_button", "review.outgoing_preview",
            "review.plate_class.title", "review.plate_class.regular", "review.plate_class.police", "review.plate_class.cd", "review.plate_class.cc", // retired 2026-11-13: type is read from the typed text (#428)
            "reports.pending.title", "reports.pending.empty", "reports.pending.open", "reports.approved.title", "reports.approved.empty", "reports.approved.open")
        val screenKeys = catalog.keys.filter { it.startsWith("review.") || it.startsWith("capture.") || it.startsWith("reports.") }.toSet() - retired + used.filter { it.startsWith("registry.") || it.startsWith("plate_categories.") }
        // The expected key set is derived - catalog keys versus keys the screens
        // use - so adding a catalog key and using it needs no test edit. The `all`
        // map is now a golden-wording spot check for keys that predate the
        // catalog, not the key list. Both directions are checked with the mismatch
        // named, sorted, one per line (the one long set diff hid #175's six keys).
        val notUsed = (screenKeys - used).sorted()
        assertTrue(
            "catalog review./capture./reports. keys not used by the screens:\n" + notUsed.joinToString("\n"),
            notUsed.isEmpty(),
        )
        val notInCatalog = (used - screenKeys).sorted()
        assertTrue(
            "keys used by the review/capture/reports screens but not in the catalog (or retired):\n" + notInCatalog.joinToString("\n"),
            notInCatalog.isEmpty(),
        )
        assertTrue(keysNamedIn("CaptureScreen.kt").all { it.startsWith("capture.") })
        assertTrue(keysNamedIn("ReportsScreen.kt").all { it.startsWith("reports.") })
        assertTrue((keysNamedIn("ReviewScreen.kt") + keysNamedIn("ReviewTexts.kt")).all { (it.startsWith("review.") || it.startsWith("registry.") || it.startsWith("plate_categories.")) })
    }

    @Test
    fun interpolatedReviewTextsKeepTheOldHebrewBytes() {
        // Byte-identical to the old literals: digits and Latin get LRI..PDI, as the old code did by hand.
        assertEquals("לוחית: ${lri}12-345-67$pdi", reviewPlateText(he, "1234567"))
        assertEquals("הצעה בלבד: ${lri}123-45-678$pdi", reviewPlateSuggestionText(he, "12345678"))
        assertEquals("זמן: ${lri}01/01/2026 14:00$pdi", reviewTimeText(he, "2026-01-01T12:00:00Z"))
        assertEquals("זמן: ${lri}01/01/2026 12:00$pdi", reviewTimeText(he, "2026-01-01T12:00:00+02:00"))
        assertEquals("פתח טיוטה ${lri}aaaabbbb$pdi", reportsOpenDraftText(he, "aaaabbbb"))
        assertEquals("פתח דיווח ${lri}ccccdddd$pdi", reportsOpenReadyText(he, "ccccdddd"))
        // Hebrew values get the catalog's FSI..PDI where the old line had LRI..PDI or nothing.
        assertEquals("לוחית: ${fsi}לא אושרה$pdi", reviewPlateText(he, ""))
        assertEquals("כתובת: ${fsi}הנביאים 12$pdi", reviewAddressText(he, "הנביאים 12"))
        assertEquals("כתובת: ${fsi}נדרשת השלמה בעריכה$pdi", reviewAddressText(he, " "))
        assertEquals("הצעה בלבד: ${fsi}הנביאים 12, ירושלים$pdi", reviewAddressSuggestionText(he, "הנביאים 12, ירושלים"))
        assertEquals("GPS: ${fsi}חסר$pdi", reviewGpsText(he, hasGps = false))
        assertEquals("GPS: ${fsi}נקרא מהראיה$pdi", reviewGpsText(he, hasGps = true))
        // A time with Hebrew in it stays left to right as before: the line keeps an LRI inside the catalog's FSI.
        assertEquals("זמן: $fsi${lri}01/01/2026 12:00 (אזור זמן לא ידוע)$pdi$pdi", reviewTimeText(he, "2026-01-01T12:00:00"))
        assertEquals("זמן: $fsi${lri}חסר$pdi$pdi", reviewTimeText(he, null))
        // LTR languages are not isolated by the catalog.
        assertEquals("Plate: 12-345-67", reviewPlateText(en, "1234567"))
        assertEquals("Plate: not confirmed", reviewPlateText(en, ""))
        assertEquals("Time: 01/01/2026 14:00", reviewTimeText(en, "2026-01-01T12:00:00Z"))
        assertEquals("Open draft aaaabbbb", reportsOpenDraftText(en, "aaaabbbb"))
        assertEquals("GPS: missing", reviewGpsText(en, hasGps = false))
    }

    /** Stable storage codes: changing one orphans every saved draft that carries it. */
    @Test
    fun warningCodesAreStableAndEveryWarningHasItsKey() {
        assertEquals(
            listOf(
                "missing_gps", "missing_time", "timezone_needs_confirmation", "address_needs_confirmation",
                "suggested_address_needs_confirmation", "time_needs_confirmation", "location_needs_confirmation",
            ),
            ReviewWarning.entries.map { it.code },
        )
        assertEquals(warnings.keys.toList(), ReviewWarning.entries.map { it.key })
        for (w in ReviewWarning.entries) assertEquals(w, ReviewWarning.fromCode(w.code))
        assertNull(ReviewWarning.fromCode("GPS חסר"))
    }

    @Test
    fun newDraftsStoreCodesNotText() {
        val full = Evidence("s1", "a".repeat(64), "2026-01-01T12:00:00+02:00", 31.0, 35.0)
        assertEquals(setOf("address_needs_confirmation"), initialReviewWarnings(full))
        val bare = Evidence("s2", "b".repeat(64), null, null, null)
        assertEquals(listOf("missing_gps", "address_needs_confirmation"), initialReviewWarnings(bare).toList())
        val noGps = Evidence("s3", "c".repeat(64), "2026-01-01T12:00:00Z", null, 35.0)
        assertEquals(listOf("missing_gps", "address_needs_confirmation"), initialReviewWarnings(noGps).toList())
        val script = Regex("[\u0590-\u05FF\u0600-\u06FF\u0400-\u04FF\u1200-\u139F]")
        for (code in initialReviewWarnings(bare) + initialReviewWarnings(full)) {
            assertFalse("stored value must be a code: $code", script.containsMatchIn(code))
            assertTrue("stored value must be a known code: $code", ReviewWarning.fromCode(code) != null)
        }
        // The ledger keeps the codes as they are.
        val stored = DraftCodec.decode(DraftCodec.encode(draft(initialReviewWarnings(bare))))
        assertEquals(initialReviewWarnings(bare), stored.unresolved)
    }

    @Test
    fun codesAreTranslatedWhenShownAndFollowALanguageSwitch() {
        val codes = initialReviewWarnings(Evidence("s2", "b".repeat(64), null, null, null))
        assertEquals(listOf("GPS חסר", "כתובת ומספר בית דורשים אישור"), reviewWarningLabels(he, codes))
        assertEquals(listOf("GPS missing", "Address and house number need confirmation"), reviewWarningLabels(en, codes))
        assertEquals(
            "דרוש בירור: $fsi${rli}GPS חסר, כתובת ומספר בית דורשים אישור$pdi$pdi",
            unresolvedText(he, codes),
        )
        assertEquals("Needs checking: GPS missing, Address and house number need confirmation", unresolvedText(en, codes))
        for (w in ReviewWarning.entries) {
            for (code in languages) {
                assertEquals("${w.code}/$code", raw.getJSONObject(w.key).getString(code), reviewWarningLabels(Strings(catalog, code), setOf(w.code)).single())
            }
        }
    }

    /** Drafts saved before PR-2b hold the text: the old Hebrew, or (since PR-2a) another language. */
    @Test
    fun legacyDraftsWithStoredTextStillShowAndAreTranslated() {
        for ((key, oldHebrew) in warnings) {
            val warning = ReviewWarning.entries.single { it.key == key }
            assertEquals(warning, ReviewWarning.fromStored(oldHebrew, catalog))
            assertEquals(oldHebrew, reviewWarningLabels(he, setOf(oldHebrew)).single())
            assertEquals(en.t(key), reviewWarningLabels(en, setOf(oldHebrew)).single())
        }
        // A PR-2a draft made while English or Arabic was active.
        assertEquals(ReviewWarning.MISSING_GPS, ReviewWarning.fromStored("GPS missing", catalog))
        assertEquals(listOf("GPS חסר"), reviewWarningLabels(he, setOf("GPS missing")))
        assertEquals(ReviewWarning.ADDRESS_NEEDS_CONFIRMATION, ReviewWarning.fromStored(raw.getJSONObject("review.warning.address_needs_confirmation").getString(I18nTestFiles.codeNamed("العربية")), catalog))
        // A legacy draft as the ledger holds it: the codec sorts the set.
        val legacy = DraftCodec.decode(DraftCodec.encode(draft(setOf("GPS חסר", "זמן חסר", "כתובת ומספר בית דורשים אישור"))))
        assertEquals(listOf("GPS missing", "Time missing", "Address and house number need confirmation"), reviewWarningLabels(en, legacy.unresolved))
        assertEquals(listOf("GPS חסר", "זמן חסר", "כתובת ומספר בית דורשים אישור"), reviewWarningLabels(he, legacy.unresolved))
    }

    @Test
    fun unknownStoredTextIsShownAsIsAfterTheKnownOnes() {
        assertNull(ReviewWarning.fromStored("plate", catalog))
        assertEquals(listOf("GPS missing", "plate", "שאלה ידנית"), reviewWarningLabels(en, linkedSetOf("plate", "missing_gps", "שאלה ידנית")))
        assertEquals("Needs checking: something else", unresolvedText(en, setOf("something else")))
    }

    @Test
    fun confirmationFoldLivesInSaveAndSendAfterApprovalControlsWereRemoved() {
        val screen = source("ReviewScreen.kt")
        for (key in listOf("review.edit.confirm_note", "review.edit.jerusalem_time_note")) {
            assertFalse("removed note must not render: $key", screen.contains(key))
            assertFalse("removed note must not remain in the catalog: $key", raw.has(key))
        }
        // Owner instruction 2026-11-10: the confirm/approve/preview buttons are
        // gone; send is the single confirmation. The labels stay in the
        // catalog as retired (the derived key check skips them).
        for (key in listOf("review.edit.confirm_button", "review.approve_button", "review.approved", "review.not_approved", "review.outgoing_preview")) {
            assertFalse("removed control must not render: $key", screen.contains(key))
            assertTrue("removed label stays in the catalog as retired: $key", raw.has(key))
        }
        assertFalse("time field is retired", screen.contains("review.edit.time_field"))
        // The removed confirm button's fold now runs from save and from send.
        assertTrue(screen.contains("ReportTime.forSave(draft)"))
        assertTrue(screen.contains("onSubmit(ReportTime.forSend(ReportTime.forSave(draft)))"))
        assertEquals(1, screen.split("fun confirmPendingEvidence()").size - 1)
        assertTrue("save folds the confirmation", screen.contains("onClick = { confirmPendingEvidence(); onSave(draft) }"))
        assertTrue("send folds the confirmation", screen.contains("onClick = {\n                confirmPendingEvidence()"))
        assertTrue("send enables on the folded draft's readiness", screen.contains("enabled = selectedTopic != null && topicsAvailable && plateInDescription && foldedDraft().isReady() && !submitting && missingCredentialKeys.isEmpty() && !noDeviceCredential"))
    }

    /** Source tripwire: each two-way text keeps its branches (a swap shows the wrong state). */
    @Test
    fun conditionalTextsKeepTheirBranches() {
        val screen = source("ReviewScreen.kt")
        for (snippet in listOf(
            """s.t(if (editing) "review.edit.done" else "review.edit.start")""",
            """s.t(if (recognizing) "review.edit.recognizing" else "review.edit.suggest_plate")""",
            """s.t(if (submitting) "review.submit.sending" else "review.submit.button")""",
            """if (plates.isEmpty()) "review.ocr.no_plate" else "review.ocr.suggestions_found"""",
            """if (suggestions.isEmpty()) "review.geocode.no_suggestions" else "review.geocode.check_house_number"""",
        )) assertEquals(snippet, 1, screen.split(snippet).size - 1)
        assertEquals(1, source("CaptureScreen.kt").split("""s.t(if (pending) "capture.saving" else "capture.shutter")""").size - 1)
    }

    /**
     * Source tripwires for the Compose code the JVM cannot run (the screens are covered
     * by the androidTests): every review question the screens store is a code, and the
     * screens take their direction from the active language.
     */
    @Test
    fun screensStoreCodesAndFollowTheActiveLanguage() {
        val screen = source("ReviewScreen.kt")
        val stores = Regex("""unresolved = setOf\(([^)]*)\)""").findAll(screen).map { it.groupValues[1] }.toList()
        assertEquals(0, stores.size)
        assertEquals("suggestions add, never erase, existing warnings", 2, Regex("""unresolved = draft\.unresolved \+ ReviewWarning\.SUGGESTED_ADDRESS_NEEDS_CONFIRMATION\.code""").findAll(screen).count())
        assertTrue("ReviewScreen must store codes: $stores", stores.all { Regex("""ReviewWarning\.[A-Z_]+\.code""").matches(it) })
        val shell = source("AppShell.kt")
        assertEquals(1, Regex("""val missing = initialReviewWarnings\(evidence\)\n""").findAll(shell).count())
        assertEquals("AppShell hands the codes to the draft unchanged; the only subject is the one-shot assistant category hint (#190)", 2, Regex("""ReviewDraft\(evidence, "", "", startSubject, "", missing\)""").findAll(shell).count())
        assertFalse("AppShell never stores a translated warning", shell.contains("shell.review.") || shell.contains("review.warning.") || Regex("""\bReviewWarning\b""").containsMatchIn(shell))
        assertEquals("both unresolved lines go through unresolvedText()", 2, Regex("""unresolvedText\(s, draft\.unresolved\)""").findAll(screen).count())
        assertFalse("ReviewScreen shows unresolved through unresolvedText()", screen.contains("unresolved.joinToString"))
        for (name in listOf("ReviewScreen.kt", "ReportsScreen.kt", "CaptureScreen.kt")) {
            val text = source(name)
            assertFalse("$name must not force a layout direction", text.contains("LayoutDirection.Rtl"))
            assertTrue("$name reads the catalog", text.contains("ProvideStringsIfMissing {") && text.contains("LocalStrings.current"))
        }
    }
}
