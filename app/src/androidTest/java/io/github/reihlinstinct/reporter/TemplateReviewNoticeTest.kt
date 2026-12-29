package io.github.reihlinstinct.reporter

import android.graphics.Bitmap
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import io.github.reihlinstinct.reporter.core.*
import io.github.reihlinstinct.reporter.i18n.AppCatalog
import io.github.reihlinstinct.reporter.i18n.ProvideStrings
import io.github.reihlinstinct.reporter.i18n.Strings
import io.github.reihlinstinct.reporter.ui.ReviewScreen
import io.github.reihlinstinct.reporter.ledger.DraftCodec
import io.github.reihlinstinct.reporter.ui.theme.AppTheme
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import java.io.File

/** Synthetic inputs only. A source-name rename must remain visible without bypassing the guard. */
class TemplateReviewNoticeTest {
    private companion object {
        const val SIDEWALK_REQUEST = "אבקש לשלוח פקח לבדיקת החניה האסורה ולאכיפה בהתאם לדין."
    }
    @get:Rule val compose = createComposeRule()
    private lateinit var labels: Strings
    private fun show(content: @Composable () -> Unit) {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val catalog = AppCatalog.get(context)
        val english = catalog.languages.single { it.nativeName == "English" }
        labels = Strings(catalog, english.code)
        compose.setContent { ProvideStrings(catalog, english) { AppTheme { content() } } }
    }
    private fun draft() = ReviewDraft(Evidence("template-synthetic", "a".repeat(64),
        "2026-01-01T12:00:00Z", 31.0, 35.0), "1234567", "רחוב בדיקה 1", "municipal:1145", "", emptySet())
    private fun renamed() = syntheticCityTopics().let { snapshot -> snapshot.copy(
        topics = snapshot.topics.map { if (it.code == "1145") it.copy(name = "שם סינתטי ששונה") else it }) }
    private fun screenshot(name: String) {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        File(context.filesDir, name).outputStream().use {
            compose.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG, 100, it)
        }
    }
    @Test fun renamedCategoryExplainsWithholdingAndDoesNotInventText() {
        var saved: ReviewDraft? = null
        show { ReviewScreen(draft(), null, { saved = it }, {},
            topicSnapshot = renamed(), topicsAvailable = true) }
        compose.onNodeWithTag("template-needs-review").performScrollTo().assertIsDisplayed()
            .assertTextEquals(expectedNotice(labels))
        screenshot("template-review-renamed-synthetic.png")
        compose.onNodeWithText(labels.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle { assertEquals("", saved!!.exactHebrewText); assertEquals("municipal:1145", saved!!.subject) }
    }
    private fun expectedNotice(strings: Strings): String {
        val reason = strings.t("review.template.needs_review")
        val hint = strings.t("review.template.write_manually", mapOf("edit" to strings.t("review.edit.start")))
        return "$reason $hint"
    }

    @Test fun compactHebrewWarningShowsEntireManualHintInRtl() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val catalog = AppCatalog.get(context)
        val hebrew = catalog.languages.single { it.nativeName == "עברית" }
        val strings = Strings(catalog, hebrew.code)
        val edit = strings.t("review.edit.start")
        val initial = draft().let { it.copy(evidence = it.evidence.copy(stableId = "template-compact-synthetic")) }
        val topics = renamed()
        val viewportTag = "template-compact-hebrew-viewport"
        val file = File(context.filesDir, "template-review-hebrew-compact-synthetic.png")
        if (file.exists()) assertTrue(file.delete())
        compose.setContent {
            ProvideStrings(catalog, hebrew) {
                AppTheme {
                    Box(Modifier.size(320.dp, 480.dp).clipToBounds().testTag(viewportTag)) {
                        ReviewScreen(initial, null, {}, {}, onSubmit = null,
                            topicSnapshot = topics, topicsAvailable = true)
                    }
                }
            }
        }
        val viewport = compose.onNodeWithTag(viewportTag)
        viewport.assertWidthIsEqualTo(320.dp).assertHeightIsEqualTo(480.dp)
        val warning = compose.onNodeWithTag("template-needs-review", useUnmergedTree = true)
        val notice = expectedNotice(strings)
        warning.performScrollTo().assertIsDisplayed().assertTextEquals(notice)
        assertTrue("Warning names the localized Edit action", notice.contains(edit))
        val layouts = mutableListOf<TextLayoutResult>()
        warning.performSemanticsAction(SemanticsActions.GetTextLayoutResult) { it(layouts) }
        val layout = layouts.single()
        assertEquals(LayoutDirection.Rtl, layout.layoutInput.layoutDirection)
        assertFalse("Entire warning should fit and wrap", layout.hasVisualOverflow)
        for (i in layout.layoutInput.text.indices) {
            val char = layout.layoutInput.text[i]
            if (char.isWhitespace() || Character.isIdentifierIgnorable(char)) continue
            val bounds = layout.getBoundingBox(i)
            assertTrue("Warning glyph $i crosses the text boundary",
                bounds.left >= -0.5f && bounds.right <= layout.size.width + 0.5f &&
                    bounds.top >= -0.5f && bounds.bottom <= layout.size.height + 0.5f)
        }
        val bounds = warning.fetchSemanticsNode().boundsInRoot
        val frame = viewport.fetchSemanticsNode().boundsInRoot
        assertTrue("The compact viewport must show the entire warning", bounds.width >= layout.size.width - 1f &&
            bounds.height >= layout.size.height - 1f && bounds.left >= frame.left && bounds.right <= frame.right &&
            bounds.top >= frame.top && bounds.bottom <= frame.bottom)
        val bitmap = viewport.captureToImage().asAndroidBitmap()
        file.outputStream().use { assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        assertTrue("Screenshot must not be empty", file.length() > 0)
        compose.onNodeWithText(edit).performScrollTo().assertHasClickAction()
    }

    @Test fun originalMappedCategoryFillsUntouchedDescriptionWithoutWarning() {
        var saved: ReviewDraft? = null
        show { ReviewScreen(draft(), null, { saved = it }, {},
            topicSnapshot = syntheticCityTopics(), topicsAvailable = true) }
        compose.onNodeWithTag("template-needs-review").assertDoesNotExist()
        compose.onNodeWithText(labels.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle { assertTrue(saved!!.exactHebrewText.contains("1234567")); assertTrue(saved!!.exactHebrewText.contains("מדרכה")) }
        screenshot("template-review-mapped-synthetic.png")
    }
    @Test fun pickerSelectionActuallyAppliesTheMappedTemplate() {
        // An empty category intentionally clears a stale plate through PlatePolicy.
        // Start from a different vehicle category so choosing the mapped category
        // tests the picker/template path without pretending a cleared plate returns.
        val other = MunicipalSubject("999999", "Synthetic other vehicle category",
            listOf("Synthetic", "Synthetic other vehicle category"), plateRequired = true)
        val base = syntheticCityTopics()
        val topics = base.copy(topics = base.topics + other)
        var saved: ReviewDraft? = null
        show { ReviewScreen(draft().copy(subject = "municipal:999999"), null, { saved = it }, {},
            topicSnapshot = topics, topicsAvailable = true) }
        compose.onNodeWithText(other.name).performScrollTo().performClick()
        compose.onNodeWithTag("picker-search-input").performTextInput("1145")
        compose.onNodeWithText(topics.topics.first { it.code == "1145" }.name).performClick()
        compose.onNodeWithTag("template-needs-review").assertDoesNotExist()
        compose.onNodeWithText(labels.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle {
            assertEquals("municipal:1145", saved!!.subject)
            assertTrue(saved!!.exactHebrewText.contains("1234567"))
            assertTrue(saved!!.exactHebrewText.contains("מדרכה"))
        }
    }
    @Test fun freshEmptyReportPickerCreatesSidewalkRequestWithoutInventingFacts() {
        val topics = syntheticCityTopics()
        val sidewalk = topics.topics.single { it.code == "1145" }
        var saved: ReviewDraft? = null
        show { ReviewScreen(draft().copy(plate = "", address = "", subject = ""), null,
            { saved = it }, {}, topicSnapshot = topics, topicsAvailable = true) }
        // Follow the visible user path instead of invoking background semantics behind the consent dialog.
        compose.onNodeWithText(labels.t("review.location.lookup_later")).performClick()
        compose.onNodeWithText(labels.t("topics.choose")).performScrollTo().performClick()
        compose.onNodeWithTag("picker-search-input").performTextInput("1145")
        compose.onNodeWithText(sidewalk.name).performClick()
        compose.onNodeWithTag("template-needs-review").assertDoesNotExist()
        // The sidewalk and red-white templates share this exact request sentence; the generic and
        // disabled-bay templates word it differently. The subject assertion below keeps the category identity.
        compose.onNodeWithText(SIDEWALK_REQUEST, substring = true).performScrollTo().assertIsDisplayed()
        screenshot("template-fresh-empty-synthetic.png")
        compose.onNodeWithText(labels.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle {
            assertEquals("municipal:1145", saved!!.subject)
            assertEquals("", saved!!.plate)
            assertEquals("", saved!!.address)
            assertTrue(saved!!.exactHebrewText.contains(SIDEWALK_REQUEST))
            assertFalse(saved!!.exactHebrewText.contains("1234567"))
            assertFalse(saved!!.exactHebrewText.contains("{"))
        }
    }

    @Test fun actualManualEditSurvivesPickerChangeToSidewalk() {
        val topics = syntheticCityTopics()
        val curb = topics.topics.single { it.code == "1144" }
        val sidewalk = topics.topics.single { it.code == "1145" }
        val manual = "תיאור ידני סינתטי שאסור להחליף"
        var saved: ReviewDraft? = null
        show { ReviewScreen(draft().copy(subject = "municipal:1144"), null,
            { saved = it }, {}, topicSnapshot = topics, topicsAvailable = true) }
        compose.onNodeWithText(labels.t("review.edit.start"), useUnmergedTree = true)
            .performScrollTo().performClick()
        compose.onNodeWithText(labels.t("review.edit.text_field")).performScrollTo()
            .performTextReplacement(manual)
        compose.onNodeWithText(curb.name).performScrollTo().performClick()
        compose.onNodeWithTag("picker-search-input").performTextInput("1145")
        compose.onNodeWithText(sidewalk.name).performClick()
        compose.onNodeWithText(manual).performScrollTo().assertIsDisplayed()
        screenshot("template-manual-category-change-synthetic.png")
        compose.onNodeWithText(labels.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle {
            assertEquals("municipal:1145", saved!!.subject)
            assertEquals(manual, saved!!.exactHebrewText)
        }
    }

    @Test fun savedSidewalkDraftReopensAndAnotherPickerSelectionRegeneratesUntouchedText() {
        val topics = syntheticCityTopics()
        val sidewalk = topics.topics.single { it.code == "1145" }
        val curb = topics.topics.single { it.code == "1144" }
        var current by mutableStateOf(draft())
        var visible by mutableStateOf(true)
        var generation by mutableStateOf(0)
        var encoded: String? = null
        show {
            if (visible) key(generation) {
                ReviewScreen(current, null, { encoded = DraftCodec.encode(it); visible = false }, {},
                    topicSnapshot = topics, topicsAvailable = true)
            }
        }
        compose.onNodeWithText(labels.t("review.save_draft")).performScrollTo().performClick()
        var firstText = ""
        compose.runOnIdle {
            val saved = DraftCodec.decode(requireNotNull(encoded))
            assertTrue(saved.exactHebrewText.contains("מדרכה"))
            firstText = saved.exactHebrewText
            current = saved
            generation += 1
            visible = true
        }
        compose.onNodeWithText(firstText).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText(sidewalk.name).performScrollTo().performClick()
        compose.onNodeWithTag("picker-search-input").performTextInput("1144")
        compose.onNodeWithText(curb.name).performClick()
        // Capture the regenerated description, not only the newly chosen category. The licence-number
        // prefix is visibility evidence for the description line; the red-white marker is the
        // category-specific text check.
        compose.onNode(hasText("מספר רישוי", substring = true) and hasText("אדום-לבן", substring = true))
            .performScrollTo().assertIsDisplayed()
        screenshot("template-reopen-category-change-synthetic.png")
        compose.onNodeWithText(labels.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle {
            val saved = DraftCodec.decode(requireNotNull(encoded))
            assertEquals("municipal:1144", saved.subject)
            assertTrue(saved.exactHebrewText.contains("אדום-לבן"))
            assertFalse(saved.exactHebrewText.contains("מדרכה"))
        }
    }

    @Test fun sourceRefreshClearsWarningWithoutOverwritingAnActualUserEdit() {
        var topics by mutableStateOf(renamed())
        var saved: ReviewDraft? = null
        show { ReviewScreen(draft(), null, { saved = it }, {},
            topicSnapshot = topics, topicsAvailable = true) }
        compose.onNodeWithTag("template-needs-review").assertExists()
        compose.onNodeWithText(labels.t("review.edit.start"), useUnmergedTree = true).performScrollTo().performClick()
        compose.onNodeWithText(labels.t("review.edit.text_field")).performScrollTo().performTextReplacement("תיאור ידני סינתטי")
        compose.runOnIdle { topics = syntheticCityTopics() }
        compose.onNodeWithTag("template-needs-review").assertDoesNotExist()
        compose.onNodeWithText(labels.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle { assertEquals("תיאור ידני סינתטי", saved!!.exactHebrewText) }
    }
}
