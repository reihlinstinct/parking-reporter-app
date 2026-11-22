package io.github.reihlinstinct.reporter.core

import io.github.reihlinstinct.reporter.ledger.DraftCodec
import io.github.reihlinstinct.reporter.ui.ReviewRotationState
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.*
import org.junit.Test

/**
 * Description-language provenance parity with the pending iOS behavior (DescriptionLanguageTests,
 * iOS PR117/129): unknown means unknown, a fully engine-generated bundled-Hebrew text stamps "he",
 * a meaningful manual edit clears the stamp, a no-op edit retains it, mixed/retained text is never
 * engine-owned, and older saved drafts carry no stamp. The UI locale is never consulted; automatic
 * detection/confirmation is separately qualified future work. Synthetic data only.
 */
class DescriptionLanguageTest {
    private val sidewalk = MunicipalSubject("1145", "חנייה אסורה - חנייה על מדרכה", listOf("חנייה"))
    private val curb = MunicipalSubject("1144", "חנייה אסורה- אדום לבן / אין עצירה", listOf("חנייה"))
    private val facts = TemplateFacts(mapOf(TemplateSlot.VEHICLE to "Ioniq", TemplateSlot.PLATE to "1234567",
        TemplateSlot.STREET to "Main", TemplateSlot.HOUSE to "22"))

    private fun draft(text: String, language: String? = null) =
        ReviewDraft(Evidence("t", "a".repeat(64), "2026-11-15T06:27:43+02:00", 31.0, 35.0),
            "1234567", "רחוב הדוגמה 12", "municipal:1145", text, emptySet(), descriptionLanguage = language)

    @After fun tearDown() { ReviewRotationState.clear() }

    @Test fun legacyDraftWithoutLanguageDecodesWithNullStamp() {
        // Payload shape saved before the stamp existed.
        val legacy = """{"id":"t","hash":"${"a".repeat(64)}","originalTime":"2026-11-15T06:27:43+02:00","originalLat":31.0,"originalLon":35.0,"plate":"1234567","address":"רחוב הדוגמה 12","subject":"municipal:1145","text":"חונה על המדרכה","unresolved":[]}"""
        val decoded = DraftCodec.decode(legacy)
        assertEquals("חונה על המדרכה", decoded.exactHebrewText)
        assertNull(decoded.descriptionLanguage)
    }

    @Test fun clearingAnUntouchedDescriptionOnCategoryChangeClearsTheStamp() {
        // ReviewDraft.edit clears template-arrived text when the category changes; the stamp goes with it.
        val d = draft("חונה על המדרכה", "he")
        val changed = d.edit(subject = "municipal:1144")
        assertEquals("", changed.exactHebrewText)
        assertNull(changed.descriptionLanguage)
    }

    @Test fun stampSurvivesCodecRoundTrip() {
        val decoded = DraftCodec.decode(DraftCodec.encode(draft("חונה על המדרכה", "he")))
        assertEquals("he", decoded.descriptionLanguage)
    }

    @Test fun anUnstampedDraftEncodesWithoutTheField() {
        // Encoding compatibility: drafts without a stamp keep their exact legacy shape.
        val encoded = JSONObject(DraftCodec.encode(draft("חונה על המדרכה")))
        assertFalse(encoded.has("descriptionLanguage"))
    }

    /** Cross-locale manual edits: template Hebrew edited to English, and English edited to Hebrew,
     * both clear the stamp to unknown. The UI locale is never consulted. */
    @Test fun meaningfulManualEditsClearTheStampAcrossLocales() {
        val heToEn = draft("חונה על המדרכה", "he").applyUserTextEdit("Parked on the sidewalk")
        assertEquals("Parked on the sidewalk", heToEn.exactHebrewText)
        assertNull(heToEn.descriptionLanguage)
        val enToHe = draft("Parked on the sidewalk", "en").applyUserTextEdit("חונה על המדרכה")
        assertEquals("חונה על המדרכה", enToHe.exactHebrewText)
        assertNull(enToHe.descriptionLanguage)
    }

    @Test fun aNoOpEditRetainsTheStamp() {
        val d = draft("חונה על המדרכה", "he").applyUserTextEdit("חונה על המדרכה")
        assertEquals("he", d.descriptionLanguage)
    }

    /** A template applied to a blank description is wholly engine-owned Hebrew. */
    @Test fun fullyGeneratedTemplateTextIsEngineOwned() {
        val r = TemplateSession.apply(sidewalk, emptyList(), facts, "", TemplateSession.State())
        assertTrue(r.engineOwnedText)
        assertTrue(r.text.contains("חונה על המדרכה"))
    }

    /** Template text the user added words to, then updated for a fact change: the result still
     * carries the user's words, so it must not be stamped as template Hebrew. */
    @Test fun mixedGeneratedAndUserTextIsNotEngineOwned() {
        val first = TemplateSession.apply(sidewalk, emptyList(), facts, "", TemplateSession.State())
        val mixed = "My own note. " + first.text
        val changedFacts = TemplateFacts(facts.values + (TemplateSlot.HOUSE to "23"))
        val second = TemplateSession.apply(sidewalk, emptyList(), changedFacts, mixed, first.state)
        assertTrue(second.text.contains("My own note."))
        assertFalse(second.engineOwnedText)
    }

    /** A category change over user-touched text retains the text and marks it not engine-owned. */
    @Test fun retainedUserTextOnCategoryChangeIsNotEngineOwned() {
        val first = TemplateSession.apply(sidewalk, emptyList(), facts, "", TemplateSession.State())
        val edited = "הכל בדיוק כמו שכתבתי. " + first.text
        val second = TemplateSession.apply(curb, emptyList(), facts, edited, first.state)
        assertEquals(edited, second.text)
        assertFalse(second.engineOwnedText)
    }

    @Test fun stampCoexistsWithThePhotoSetThroughTheCodec() {
        val withPhotos = draft("חונה על המדרכה", "he").addPhotos(listOf(
            ExtraPhoto(Evidence("p2", "b".repeat(64), "2026-11-15T06:28:44+02:00", 31.0, 35.0), "originals/p2.jpg")))
        val decoded = DraftCodec.decode(DraftCodec.encode(withPhotos))
        assertEquals("he", decoded.descriptionLanguage)
        assertEquals(2, decoded.photoCount)
        assertEquals(withPhotos.extraPhotos, decoded.extraPhotos)
    }

    @Test fun rotationHoldAndTakeRetainsTheStamp() {
        val d = draft("חונה על המדרכה", "he")
        ReviewRotationState.hold(ReviewRotationState.Held(initial = d, draft = d,
            latitude = "31.0", longitude = "35.0", manualStreet = "", manualHouse = "",
            savedManualStreet = "", savedManualHouse = "", ocrPrefilledPlate = null))
        val held = ReviewRotationState.take(d)
        assertEquals("he", held?.draft?.descriptionLanguage)
    }
}
