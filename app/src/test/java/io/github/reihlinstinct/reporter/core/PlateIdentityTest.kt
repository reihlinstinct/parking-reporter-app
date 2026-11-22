package io.github.reihlinstinct.reporter.core

import io.github.reihlinstinct.reporter.ledger.DraftCodec
import org.junit.Assert.*
import org.junit.Test
import java.time.Clock
import java.time.Instant
import java.time.ZoneOffset

/** Synthetic identities only. Length limits reject input; they must never select a different vehicle. */
class PlateIdentityTest {
    private fun draft(plate: String, cls: PlateClass) = ReviewDraft(
        Evidence("plate-identity", "a".repeat(64), "2026-01-01T12:00:00+02:00", 31.0, 35.0),
        plate, "synthetic street 1", "municipal:1144", PlateClasses.text(plate, cls),
        emptySet(), plateClass = cls)

    @Test fun overlengthDetectionPreservesEveryNormalizedDigitAndGroup() {
        val cases = listOf(
            Triple("CD123456789012345", "123456789012345", PlateClass.DIPLOMATIC_CD),
            Triple("cc 123 456 789 012 345", "123456789012345", PlateClass.CONSULAR_CC),
            Triple("11-22-33-44-55-66-77", "11-22-33-44-55-66-77", PlateClass.POLICE),
            Triple("11--22-33-44-55-66-77- \u05DE", "11-22-33-44-55-66-77", PlateClass.POLICE),
            Triple("123456789012345\u05DE", "123456789012345", PlateClass.POLICE),
            Triple("123456789", "123456789", PlateClass.REGULAR),
            Triple("\u200FCD \u06F1\u06F2\u06F3\u06F4\u06F5\u06F6\u06F7\u06F8\u06F9\u06F0\u06F1\u06F2\u06F3\u200E", "1234567890123", PlateClass.DIPLOMATIC_CD),
        )
        for ((raw, expected, cls) in cases) {
            assertTrue(PlateDetect.allowed(raw))
            assertEquals(PlateDetect.Result(expected, cls), PlateDetect.detect(raw))
            assertFalse(PlateClasses.ready(expected, cls))
        }
    }

    @Test fun readinessBoundariesRejectRatherThanShorten() {
        for (cls in listOf(PlateClass.DIPLOMATIC_CD, PlateClass.CONSULAR_CC, PlateClass.POLICE)) {
            for (length in listOf(1, 11, 12, 13, 15)) {
                val digits = "123456789012345".take(length)
                val found = PlateDetect.detect(PlateClasses.text(digits, cls))
                assertEquals(PlateDetect.Result(digits, cls), found)
                assertEquals(length <= 12, PlateClasses.ready(found.plate, found.plateClass))
            }
        }
        for (length in 6..9) {
            val digits = "123456789".take(length)
            val found = PlateDetect.detect(digits)
            assertEquals(PlateDetect.Result(digits, PlateClass.REGULAR), found)
            assertEquals(length in 7..8, PlateClasses.ready(found.plate, found.plateClass))
        }
        for ((value, ready) in listOf("123-456-7890" to true, "123-456-78901" to false)) {
            val found = PlateDetect.detect(value)
            assertEquals(PlateDetect.Result(value, PlateClass.POLICE), found)
            assertEquals(ready, PlateClasses.ready(found.plate, found.plateClass))
        }
    }

    @Test fun invalidLengthEditReplacesThePreviousReadyIdentityAndBlocksSend() {
        val pairs = listOf(
            Triple("12345678", "123456789", PlateClass.REGULAR),
            Triple("123456789012", "1234567890123", PlateClass.DIPLOMATIC_CD),
            Triple("123456789012", "1234567890123", PlateClass.CONSULAR_CC),
            Triple("123-456-7890", "123-456-78901", PlateClass.POLICE),
        )
        for ((readyPlate, overlength, cls) in pairs) {
            val before = draft(readyPlate, cls)
            assertTrue(SendGate.readyToSend(before))
            val found = PlateDetect.detect(PlateClasses.text(overlength, cls))
            val after = before.edit(plate = found.plate, plateClass = found.plateClass)
            assertEquals(overlength, after.plate)
            assertEquals(cls, after.plateClass)
            assertNotEquals(before.digest(), after.digest())
            assertFalse(after.isReady())
            assertFalse(SendGate.readyToSend(after))
            assertFalse(PlatePolicy.descriptionContainsPlate(after))
        }
    }

    @Test fun draftPersistenceAndSendTimeFoldingKeepTheRejectedIdentity() {
        for (cls in PlateClass.entries) {
            val overlength = if (cls == PlateClass.REGULAR) "123456789" else "123456789012345"
            val found = PlateDetect.detect(PlateClasses.text(overlength, cls))
            val edited = draft("1234567", PlateClass.REGULAR).edit(plate = found.plate, plateClass = found.plateClass)
            val restored = DraftCodec.decode(DraftCodec.encode(edited))
            assertEquals(overlength, restored.plate)
            assertEquals(edited, restored)
            assertEquals(edited.digest(), restored.digest())
            val folded = ReportTime.forSend(restored, Clock.fixed(Instant.parse("2026-01-01T10:00:00Z"), ZoneOffset.UTC))
            assertEquals(overlength, folded.plate)
            assertFalse(SendGate.readyToSend(folded))
        }
    }

    @Test fun distinctOverlengthSuffixesNeverAliasTheSameReportIdentity() {
        for (cls in PlateClass.entries) {
            val prefix = if (cls == PlateClass.REGULAR) "12345678" else "123456789012"
            val first = PlateDetect.detect(PlateClasses.text(prefix + "1", cls))
            val second = PlateDetect.detect(PlateClasses.text(prefix + "2", cls))
            assertNotEquals(first.plate, second.plate)
            assertNotEquals(draft(first.plate, cls).digest(), draft(second.plate, cls).digest())
            assertFalse(PlateClasses.ready(first.plate, cls))
            assertFalse(PlateClasses.ready(second.plate, cls))
        }
    }
}
