package io.github.reihlinstinct.reporter.municipal

import io.github.reihlinstinct.reporter.core.Evidence
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.security.ReporterSettings
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SubmissionCoordinatorTest {

    private val settings = ReporterSettings(
        firstName = "Test", lastName = "User", phone = "0501234567",
        idNumber = "000000018", email = "t@example.com",
        municipalSubscriptionKey = "k", municipalUsername = "u", municipalPassword = "p",
    )

    private val jpegBytes = byteArrayOf(1, 2, 3, 4)

    private fun readyDraft(): ReviewDraft {
        // The evidence hash must match jpegBytes: the coordinator refuses a
        // photo whose bytes do not match the draft evidence (Tab review #266).
        val evidence = Evidence("stable-1", io.github.reihlinstinct.reporter.intake.EncryptedPackage.sha256(jpegBytes), "2026-11-08T10:00:00+02:00", 31.7683, 35.2137)
        return ReviewDraft(evidence, "12345678", "רחוב הנביאים 12", "sidewalk_parking",
            "רכב חנה על המדרכה", emptySet())
    }

    private fun fixture(): StreetDirectory = StreetDirectory.load("""
        {"version": 1,
         "streets": [{"StreetCode": "1001", "StreetName": "רחוב הנביאים"}],
         "addresses": [[31.7683, 35.2137, "12", "רחוב הנביאים"]]}
    """.trimIndent())

    private fun coordinator(client: MunicipalClient): SubmissionCoordinator =
        SubmissionCoordinator({ client }, fixture()) { InMemorySubmissionStateStore() }

    private fun jpegFile(): File {
        val f = File.createTempFile("original", ".jpg")
        f.writeBytes(jpegBytes)
        return f
    }

    @Test fun anyActiveCityTopicCanSubmitButRemovedCodeNeverReachesNetwork() {
        val draft = readyDraft().copy(subject = "municipal:5164", plate = "", exactHebrewText = "synthetic city topic")
        val client = RecordingClient()
        var refreshed = 0
        val coordinator = SubmissionCoordinator({ client }, fixture(), { InMemorySubmissionStateStore() },
            { setOf("5164") }, { seen, token -> assertTrue(seen === client); assertTrue(token.isNotBlank()); refreshed++ })
        val result = coordinator.submitOriginalForWorkflow(draft, settings, jpegFile())
        assertTrue(result is SubmissionCoordinator.Outcome.Submitted)
        assertEquals("5164", client.seenReport?.get("CaseSubjectCode"))
        assertEquals(1, refreshed)
        val blockedClient = RecordingClient()
        val removed = SubmissionCoordinator({ blockedClient }, fixture(), { InMemorySubmissionStateStore() },
            { emptySet() }, null).submitOriginalForWorkflow(draft, settings, jpegFile())
        assertEquals(SubmissionCoordinator.Reason.UNSUPPORTED_CATEGORY, (removed as SubmissionCoordinator.Outcome.Blocked).reason)
        assertEquals(0, blockedClient.logins)
    }

    @Test fun appAttachesOnlyThePreviewedSnapshotAndPersistsItsDigest() {
        val client = RecordingClient()
        val store = InMemorySubmissionStateStore()
        val outgoing = byteArrayOf(5, 6, 7)
        val photo = SubmissionCoordinator.OutgoingPhoto(outgoing, readyDraft().evidence.originalSha256)
        outgoing[0] = 99 // the reviewed snapshot cannot be changed by its caller
        val outcome = SubmissionCoordinator({ client }, fixture()) { store }
            .submit(readyDraft(), settings, jpegFile(), photo)
        assertTrue(outcome is SubmissionCoordinator.Outcome.Submitted)
        org.junit.Assert.assertArrayEquals(byteArrayOf(5, 6, 7), client.attached)
        assertEquals(photo.hash, store.read()?.get("photo_sha256"))
    }

    @Test fun wrongSourceEmptyAndOversizeOutgoingImagesRefuseBeforeStateOrNetwork() {
        for (photo in listOf(
            SubmissionCoordinator.OutgoingPhoto(byteArrayOf(5), "0".repeat(64)),
            SubmissionCoordinator.OutgoingPhoto(byteArrayOf(), readyDraft().evidence.originalSha256),
            SubmissionCoordinator.OutgoingPhoto(ByteArray(1_100_001), readyDraft().evidence.originalSha256))) {
            val client = RecordingClient()
            var stores = 0
            val coordinator = SubmissionCoordinator({ client }, fixture()) { stores++; InMemorySubmissionStateStore() }
            val outcome = coordinator.submit(readyDraft(), settings, jpegFile(), photo)
            assertEquals(SubmissionCoordinator.Reason.INPUT_INVALID, (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
            assertEquals(0, client.logins)
            assertEquals(0, stores)
        }
    }

    @Test fun photoHashMismatchIsRefusedBeforeAnyNetworkCall() {
        // Tab review (#266): a draft paired with another report's photo must
        // never reach the network - blocked before the first client call.
        val client = RecordingClient()
        val wrongPhoto = File.createTempFile("other", ".jpg").apply { writeBytes(byteArrayOf(9, 9, 9, 9)) }
        val outcome = coordinator(client).submitOriginalForWorkflow(readyDraft(), settings, wrongPhoto) as SubmissionCoordinator.Outcome.Blocked
        assertEquals(SubmissionCoordinator.Reason.INPUT_INVALID, outcome.reason)
        assertEquals(0, client.logins)
        assertEquals(null, client.seenContact)
        assertEquals(null, client.seenReport)
    }

    @Test fun passportLocalProfileCannotReachAnyNetworkEvenWithValidIdAndCredentials() {
        val client = RecordingClient()
        val outcome = coordinator(client).submitOriginalForWorkflow(readyDraft(), settings.copy(passportMode = true, passportNumber = "SYNTHETIC-PASSPORT"), jpegFile()) as SubmissionCoordinator.Outcome.Blocked
        assertEquals(SubmissionCoordinator.Reason.PASSPORT_DISCLOSURE_REQUIRED, outcome.reason)
        assertEquals(0, client.logins)
        assertEquals(null, client.seenReport)
    }

    @Test fun passportReviewedDisclosureSubmitsOnlyMaskedPassportAndPlaceholder() {
        val client = RecordingClient()
        val profile = settings.copy(passportMode = true, passportNumber = "SYNTHETIC-PASSPORT")
        val text = readyDraft().exactHebrewText + "\n\n" + PassportSubmission.disclosure(profile)
        val shown = readyDraft().edit(text = text)
        val outcome = coordinator(client).submitOriginalForWorkflow(shown, profile, jpegFile())
        assertTrue(outcome is SubmissionCoordinator.Outcome.Submitted)
        assertEquals(PassportSubmission.COMPATIBILITY_ID, client.seenContact?.get("ContactIdNumber"))
        assertEquals(text, client.seenReport?.get("CaseDescription"))
        assertTrue(text.contains("xxxxxORT"))
        assertTrue(!text.contains(profile.passportNumber))
    }

    @Test fun foreignPhoneRequiresReviewedRealNumberAndUsesOnlyPlaceholderInContact() {
        val client = RecordingClient()
        val profile = settings.copy(phone = "+12025550123")
        val blocked = coordinator(client).submitOriginalForWorkflow(readyDraft(), profile, jpegFile()) as SubmissionCoordinator.Outcome.Blocked
        assertEquals(SubmissionCoordinator.Reason.PASSPORT_DISCLOSURE_REQUIRED, blocked.reason)
        assertEquals(0, client.logins)
        val text = readyDraft().exactHebrewText + "\n\n" + PassportSubmission.disclosure(profile)
        assertTrue(coordinator(client).submitOriginalForWorkflow(readyDraft().edit(text = text), profile, jpegFile()) is SubmissionCoordinator.Outcome.Submitted)
        assertEquals(PassportSubmission.INTERNATIONAL_PHONE_PLACEHOLDER, client.seenContact?.get("MobilePhoneNumber"))
        assertTrue(client.seenReport!!["CaseDescription"].toString().contains("+12025550123"))
        assertEquals("0501234567", PassportSubmission.phoneForPayload(settings.copy(phone = "+972501234567")))
        assertEquals("0501234567", PassportSubmission.phoneForPayload(settings.copy(phone = "972501234567")))
    }

    @Test fun staleDisclosureIsBlockedAndReplacedForPhonePassportAndModeChanges() {
        val old = settings.copy(passportMode = true, passportNumber = "SYNTHETIC-OLD", phone = "+12025550123")
        val oldText = PassportSubmission.reconcileDisclosure(readyDraft().exactHebrewText, old)
        for (current in listOf(old.copy(phone = "+12025550124"), old.copy(passportNumber = "SYNTHETIC-NEW"), settings)) {
            val client = RecordingClient()
            assertTrue(!PassportSubmission.hasReviewedDisclosure(oldText, current))
            val outcome = coordinator(client).submitOriginalForWorkflow(readyDraft().edit(text = oldText), current, jpegFile())
            assertEquals(SubmissionCoordinator.Reason.PASSPORT_DISCLOSURE_REQUIRED, (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
            assertEquals(0, client.logins)
            val fixed = PassportSubmission.reconcileDisclosure(oldText, current)
            assertTrue(PassportSubmission.hasReviewedDisclosure(fixed, current))
            assertEquals(fixed, PassportSubmission.reconcileDisclosure(fixed, current))
            if (current.phone != old.phone) assertTrue(!fixed.contains("+12025550123"))
            if (!current.passportMode || current.passportNumber != old.passportNumber) assertTrue(!fixed.contains("xxxxxOLD"))
            assertTrue(coordinator(client).submitOriginalForWorkflow(readyDraft().edit(text = fixed), current, jpegFile()) is SubmissionCoordinator.Outcome.Submitted)
        }
    }

    @Test fun nationalIdContactsKeepRealIdAndIsraeliMobileWhileForeignPhoneUsesReviewedPlaceholder() {
        for (phone in listOf("0501234567", "+972501234567", "+12025550123", "972501234567")) {
            val profile = settings.copy(phone = phone, passportMode = false)
            val client = RecordingClient()
            val text = PassportSubmission.reconcileDisclosure(readyDraft().exactHebrewText, profile)
            assertTrue(coordinator(client).submitOriginalForWorkflow(readyDraft().edit(text = text), profile, jpegFile()) is SubmissionCoordinator.Outcome.Submitted)
            assertEquals(settings.idNumber, client.seenContact?.get("ContactIdNumber"))
            assertEquals(if (PassportSubmission.isIsraeliPhone(phone)) "0501234567" else PassportSubmission.INTERNATIONAL_PHONE_PLACEHOLDER, client.seenContact?.get("MobilePhoneNumber"))
        }
    }
    @Test fun compatibilityPhonePlaceholderCannotReadAsARealSubscriberNumber() {
        // The value is sent as the reporter's contact number on the compatibility path, so
        // pin the property #1164 asked for: a mobile prefix with an all-zero subscriber.
        assertTrue(
            "placeholder reads as a real number: " + PassportSubmission.INTERNATIONAL_PHONE_PLACEHOLDER,
            PassportSubmission.INTERNATIONAL_PHONE_PLACEHOLDER.matches(Regex("05[0-9]0{7}"))
        )
        assertTrue(PassportSubmission.isIsraeliPhone(PassportSubmission.INTERNATIONAL_PHONE_PLACEHOLDER))
    }
    @Test fun israeliLandlinesRemainBlockedBeforeAnyNetwork() {
        for (passportMode in listOf(false, true)) for (phone in listOf("+97221234567", "97221234567", "021234567", "21234567", "26543210", "541234567", "501234567", "1234567", "14155552671", "+1234567", "+1234567890123456")) {
            val client = RecordingClient()
            val outcome = coordinator(client).submitOriginalForWorkflow(readyDraft(), settings.copy(phone = phone, passportMode = passportMode, passportNumber = "SYNTHETIC-PASSPORT"), jpegFile())
            assertEquals(SubmissionCoordinator.Reason.INPUT_INVALID, (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
            assertEquals(0, client.logins)
        }
    }
    @Test fun shortPassportNeverDisclosesWholeValueAndHiddenStaleLinesAreRejected() {
        val profile = settings.copy(passportMode = true, passportNumber = "ABC")
        assertTrue(PassportSubmission.validPassport("ABC"))
        for (invalid in listOf("", "AB", "A!B", "A".repeat(41))) assertTrue(!PassportSubmission.validPassport(invalid))
        val line = PassportSubmission.disclosure(profile)
        assertTrue(!line.contains("ABC"))
        assertTrue(line.contains("xxxxxBC"))
        for (prefix in listOf(" ", "\u200f", "\u2066 ")) {
            assertTrue(!PassportSubmission.hasReviewedDisclosure(line + "\n" + prefix + line, profile))
            assertEquals(line, PassportSubmission.reconcileDisclosure(prefix + line, profile).trim())
        }
        assertTrue(!PassportSubmission.hasReviewedDisclosure(line + "\n" + line, profile))
    }

    @Test fun reviewedDisclosureAcceptsLeadingInvisiblesWithoutChangingSubmittedText() {
        val profiles = listOf(
            settings.copy(passportMode = true, passportNumber = "SYNTHETIC-PASSPORT"),
            settings.copy(phone = "+12025550123"),
            settings.copy(passportMode = true, passportNumber = "SYNTHETIC-PASSPORT", phone = "+12025550123"),
        )
        for (profile in profiles) for (prefix in listOf("", " ", "\t", "\u200f", "\u200e", "\ufeff", "\u2066 ", " \t\u200f\u2066", "\u00a0")) {
            val lines = PassportSubmission.disclosure(profile).lines().joinToString("\n") { prefix + it }
            val text = readyDraft().exactHebrewText + "\n\n" + lines
            assertTrue(PassportSubmission.hasReviewedDisclosure(text, profile))
            val client = RecordingClient()
            assertTrue(coordinator(client).submitOriginalForWorkflow(readyDraft().edit(text = text), profile, jpegFile()) is SubmissionCoordinator.Outcome.Submitted)
            assertEquals(text, client.seenReport?.get("CaseDescription"))
        }
    }

    @Test fun leadingInvisibleNormalizationStillRejectsStaleExtraAndChangedDisclosureLines() {
        val old = settings.copy(passportMode = true, passportNumber = "SYNTHETIC-OLD", phone = "+12025550123")
        val oldLines = PassportSubmission.disclosure(old).lines().joinToString("\n") { "\u200f " + it }
        for (current in listOf(old.copy(phone = "+12025550124"), old.copy(passportNumber = "SYNTHETIC-NEW"), settings)) {
            val client = RecordingClient()
            val outcome = coordinator(client).submitOriginalForWorkflow(readyDraft().edit(text = oldLines), current, jpegFile())
            assertEquals(SubmissionCoordinator.Reason.PASSPORT_DISCLOSURE_REQUIRED, (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
            assertEquals(0, client.logins)
            val canonical = PassportSubmission.disclosure(current)
            assertTrue(!PassportSubmission.hasReviewedDisclosure(canonical + "\n" + oldLines, current))
        }
        val canonical = PassportSubmission.disclosure(old)
        assertTrue(!PassportSubmission.hasReviewedDisclosure(canonical + " ", old))
        assertTrue(!PassportSubmission.hasReviewedDisclosure(canonical.replace("xxxxx", "xx\u200fxxx"), old))
    }

    private fun bidiPrefixes(): List<String> = ('\u202a'..'\u202e').flatMap {
        listOf(it.toString(), " \t\u200f${it}\u2066 ")
    }

    @Test fun embeddingAndOverrideDisclosurePrefixesAreBlockedBeforeLogin() {
        val profiles = listOf(
            settings.copy(passportMode = true, passportNumber = "SYNTHETIC-PASSPORT"),
            settings.copy(phone = "+12025550123"),
            settings.copy(passportMode = true, passportNumber = "SYNTHETIC-PASSPORT", phone = "+12025550123"),
        )
        for (profile in profiles) for (prefix in bidiPrefixes()) {
            val canonical = PassportSubmission.disclosure(profile).lines()
            for (changed in canonical.indices) {
                val lines = canonical.mapIndexed { index, line -> if (index == changed) prefix + line else line }
                val text = readyDraft().exactHebrewText + "\n\n" + lines.joinToString("\n")
                assertTrue(!PassportSubmission.hasReviewedDisclosure(text, profile))
                val client = RecordingClient()
                val outcome = coordinator(client).submitOriginalForWorkflow(readyDraft().edit(text = text), profile, jpegFile())
                assertEquals(SubmissionCoordinator.Reason.PASSPORT_DISCLOSURE_REQUIRED, (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
                assertEquals(0, client.logins)
                assertEquals(null, client.seenReport)
            }
        }
    }

    @Test fun reconciliationRemovesBidiPrefixedStaleShadowLinesBesideCurrentDisclosure() {
        val profiles = listOf(
            settings.copy(passportMode = true, passportNumber = "SYNTHETIC-NEW"),
            settings.copy(phone = "+12025550124"),
            settings.copy(passportMode = true, passportNumber = "SYNTHETIC-NEW", phone = "+12025550124"),
        )
        for (profile in profiles) for (prefix in bidiPrefixes()) {
            val old = profile.copy(passportNumber = "SYNTHETIC-OLD",
                phone = if (PassportSubmission.isIsraeliPhone(profile.phone)) profile.phone else "+12025550123")
            val current = PassportSubmission.disclosure(profile)
            val shadow = PassportSubmission.disclosure(old).lines().joinToString("\n") { prefix + it }
            val original = readyDraft().edit(text = readyDraft().exactHebrewText + "\n\n" + current + "\n" + shadow)
            val client = RecordingClient()
            val outcome = coordinator(client).submitOriginalForWorkflow(original, profile, jpegFile())
            assertEquals(SubmissionCoordinator.Reason.PASSPORT_DISCLOSURE_REQUIRED, (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
            assertEquals(0, client.logins)
            val fixed = PassportSubmission.reconcileDisclosure(original.exactHebrewText, profile)
            assertEquals(readyDraft().exactHebrewText + "\n\n" + current, fixed)
            assertEquals(fixed, PassportSubmission.reconcileDisclosure(fixed, profile))
            assertTrue(PassportSubmission.hasReviewedDisclosure(fixed, profile))
            // Changed reviewed bytes have a different digest, so an old approval cannot carry over.
            assertTrue(original.digest() != original.edit(text = fixed).digest())
        }
    }

    @Test fun happyPathSubmitsWithPipelinePayloadShape() {
        val client = RecordingClient()
        val outcome = coordinator(client).submitOriginalForWorkflow(readyDraft(), settings, jpegFile())
        assertTrue(outcome is SubmissionCoordinator.Outcome.Submitted)
        assertEquals("2611-0000001", (outcome as SubmissionCoordinator.Outcome.Submitted).caseNumber)
        org.junit.Assert.assertArrayEquals(jpegBytes, client.attached) // JVM workflow stays raw
        assertEquals("1145", client.seenReport?.get("CaseSubjectCode"))
        assertEquals("1001", client.seenReport?.get("CaseStreetCode"))
        assertEquals("רחוב הנביאים 12", client.seenReport?.get("CaseAddressText"))
        assertEquals("רכב חנה על המדרכה", client.seenReport?.get("CaseDescription"))
        assertTrue(client.seenReport?.get("CoordinateX") is Int)
    }

    @Test fun incompleteDraftBlocked() {
        val draft = readyDraft().copy(unresolved = setOf("address_needs_confirmation"))
        val outcome = coordinator(RecordingClient()).submitOriginalForWorkflow(draft, settings, jpegFile())
        assertEquals(SubmissionCoordinator.Reason.NOT_READY,
            (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
    }

    @Test fun missingCredentialsBlocked() {
        val noCreds = settings.copy(municipalPassword = "")
        val outcome = coordinator(RecordingClient()).submitOriginalForWorkflow(readyDraft(), noCreds, jpegFile()) as SubmissionCoordinator.Outcome.Blocked
        assertEquals(SubmissionCoordinator.Reason.MISSING_CREDENTIALS, outcome.reason)
        // The detail names exactly which values are missing (constant IDs, never values).
        assertEquals("municipal credentials absent: api_password", outcome.detail)
        assertEquals(listOf("api_password"), outcome.missingFields)
    }

    @Test fun unresolvableAddressBlockedBeforeAnyNetwork() {
        val client = RecordingClient()
        val draft = readyDraft().copy(address = "רחוב שאינו קיים 1")
        val outcome = coordinator(client).submitOriginalForWorkflow(draft, settings, jpegFile())
        assertEquals(SubmissionCoordinator.Reason.ADDRESS_UNRESOLVED,
            (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
        assertEquals(0, client.logins)
    }

    @Test fun streetOnlyAddressBlockedBeforeAnyNetwork() {
        // A confirmed address with no house number must NOT fall back to the
        // GPS-nearest house: the user never confirmed that house.
        val client = RecordingClient()
        val draft = readyDraft().copy(address = "רחוב הנביאים")
        val outcome = coordinator(client).submitOriginalForWorkflow(draft, settings, jpegFile())
        assertEquals(SubmissionCoordinator.Reason.ADDRESS_UNRESOLVED,
            (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
        assertEquals(0, client.logins)
    }

    @Test fun reviewNeededPassesThroughWithoutRetry() {
        val client = FailingCreateClient()
        val outcome = coordinator(client).submitOriginalForWorkflow(readyDraft(), settings, jpegFile())
        assertEquals(SubmissionCoordinator.Reason.MUNICIPAL_REVIEW_NEEDED,
            (outcome as SubmissionCoordinator.Outcome.Blocked).reason)
        assertEquals(1, client.createCalls)
    }

    @Test fun splitAddressHandlesCommonShapes() {
        assertEquals("רחוב הנביאים" to "12", SubmissionCoordinator.splitAddress("רחוב הנביאים 12"))
        assertEquals("אגריפס" to "12א", SubmissionCoordinator.splitAddress("אגריפס 12א"))
        assertEquals(null, SubmissionCoordinator.splitAddress("רחוב ללא מספר"))
    }

    private open class RecordingClient : MunicipalClient {
        var seenContact: Map<String, Any?>? = null
        var logins = 0
        var seenReport: Map<String, Any?>? = null
        var attached: ByteArray? = null
        override fun login(): String { logins++; return "token" }
        override fun upsertContact(token: String, contact: LinkedHashMap<String, Any?>): Map<String, Any?> {
            seenContact = contact
            return mapOf("ContactIdInCRM" to "contact-1")
        }
        override fun createCase(token: String, contact: LinkedHashMap<String, Any?>, report: LinkedHashMap<String, Any?>): Map<String, Any?> {
            seenReport = report
            return mapOf("CaseIdInCRM" to "c1", "WebCaseIdInCRM" to "w1", "CaseNumberInCRM" to "2611-0000001")
        }
        override fun attachPhoto(token: String, caseIdInCRM: String, webCaseIdInCRM: String, fileName: String, jpeg: ByteArray) { attached = jpeg.copyOf() }
    }

    private class FailingCreateClient : RecordingClient() {
        var createCalls = 0
        override fun createCase(token: String, contact: LinkedHashMap<String, Any?>, report: LinkedHashMap<String, Any?>): Map<String, Any?> {
            createCalls++
            throw MunicipalApiException("CreateCase: municipality did not confirm success.")
        }
    }
}
