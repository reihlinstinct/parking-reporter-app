package io.github.reihlinstinct.reporter.core

import androidx.compose.ui.text.AnnotatedString
import io.github.reihlinstinct.reporter.ui.PlateEntry
import org.junit.Assert.*
import org.junit.Test

class PlateEntryTest {
    @Test fun digitsOnlyAndBothLengths() {
        assertEquals("123456789", PlateEntry.digits("12-345-678x9"))
        assertEquals("12123", PlateEntry.digits("abc١٢123"))
        assertEquals("12345678", PlateEntry.digits("۱۲۳۴۵۶۷۸"))
        assertEquals("12-345-67", PlateEntry.format("1234567"))
        assertEquals("123-45-678", PlateEntry.format("12345678"))
        assertEquals("12-3", PlateEntry.format("123"))
    }
    @Test fun manualFieldRejectsLettersInsteadOfStrippingThem() {
        assertEquals("1234567", PlateEntry.accept("", "12-345-67"))
        assertEquals("1234567", PlateEntry.accept("", " 12 345 67 "))
        assertEquals("12345678", PlateEntry.accept("1234567", "\u06F1\u06F2\u06F3\u06F4\u06F5\u06F6\u06F7\u06F8"))
        assertEquals("", PlateEntry.accept("", "CD 11 222 33"))
        assertEquals("1234", PlateEntry.accept("1234", "11-22-33 \u05DE"))
        assertEquals("1234", PlateEntry.accept("1234", "12345x"))
        assertEquals("", PlateEntry.accept("1234", ""))
    }
    @Test fun classSpecificEntryNeverShortensOrRetainsAPreviousReadyValue() {
        for (cls in PlateClass.entries) {
            val previous = if (cls == PlateClass.REGULAR) "12345678" else "123456789012"
            val overlength = previous + "3"
            val accepted = PlateEntry.acceptFor(cls, previous, overlength)
            assertEquals(overlength, accepted)
            assertFalse(PlateClasses.ready(accepted, cls))
        }
        val police = PlateEntry.acceptFor(PlateClass.POLICE, "12-34", "11 - 22 - 33 - 44 - 55 - 66 - 77")
        assertEquals("11-22-33-44-55-66-77", police)
        assertFalse(PlateClasses.ready(police, PlateClass.POLICE))
        val unicode = PlateEntry.acceptFor(PlateClass.POLICE, "12-34", "۱۲۳۴۵۶۷۸۹۰۱۲۳")
        assertEquals("1234567890123", unicode)
        assertFalse(PlateClasses.ready(unicode, PlateClass.POLICE))
    }

    @Test fun cursorMappingsRoundTripAtEveryLength() {
        for (length in 0..8) {
            val text = "12345678".take(length)
            val transformed = PlateEntry.filter(AnnotatedString(text))
            for (offset in 0..length) {
                val visual = transformed.offsetMapping.originalToTransformed(offset)
                assertTrue(visual in 0..transformed.text.length)
                assertEquals(offset, transformed.offsetMapping.transformedToOriginal(visual))
            }
            for (offset in 0..transformed.text.length)
                assertTrue(transformed.offsetMapping.transformedToOriginal(offset) in 0..length)
        }
    }
    private fun draft(plate: String = "") = ReviewDraft(
        Evidence("plate-test", "a".repeat(64), "2026-01-01T12:00:00+02:00", 31.0, 35.0),
        plate, "test 1", "sidewalk_parking", "synthetic", emptySet())
    @Test fun overlongInputNeverBecomesDifferentValidPlate() {
        val value = PlateEntry.digits("123456789")
        assertEquals("123456789", value)
        assertFalse(draft(value).isReady())
    }
    @Test fun nonPlateCategoryNeverPrefills() {
        val d = draft().copy(subject = "red_white_parking")
        // Explicit plate-less category below, independent of parking category names.
        val noPlate = d.copy(subject = ReportCategory.entries.first { !it.needsPlate }.code)
        assertEquals(noPlate, PlateEntry.prefill(noPlate, listOf("1234567"), ""))
    }
    @Test fun redWhitePlateSurvivesReviewAndIsRequiredBeforeSave() {
        val redWhite = draft().copy(subject = "municipal:1144")
        assertFalse(redWhite.isReady())
        val entered = redWhite.edit(plate = "12345678")
        assertEquals("12345678", entered.plate)
        assertTrue(entered.isReady())
        assertEquals("12345678", entered.edit(text = "reviewed red-white report").plate)
        assertEquals("1234567", PlateEntry.prefill(redWhite, listOf("1234567"), "").plate)
        assertEquals("", entered.edit(subject = "municipal:5164").plate)
    }
    @Test fun oneOcrCandidatePrefillsDigitsButNeverOverwritesTyping() {
        val d = draft()
        val prefilled = PlateEntry.prefill(d, listOf("1234567"), "")
        assertEquals("1234567", prefilled.plate)
        assertTrue(prefilled.isReady())
        assertEquals(d, PlateEntry.prefill(d, listOf("1234567", "12345678"), ""))
        assertEquals(d, PlateEntry.prefill(d, listOf("bad"), ""))
        val typed = draft("7654321")
        assertEquals(typed, PlateEntry.prefill(typed, listOf("1234567"), ""))
        assertEquals(typed, PlateEntry.prefill(typed, listOf("1234567"), "7654321"))
    }
}
