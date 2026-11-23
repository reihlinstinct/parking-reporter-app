package io.github.reihlinstinct.reporter

import android.graphics.Bitmap
import androidx.compose.runtime.*
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import io.github.reihlinstinct.reporter.core.*
import io.github.reihlinstinct.reporter.i18n.AppCatalog
import io.github.reihlinstinct.reporter.i18n.ProvideStrings
import io.github.reihlinstinct.reporter.i18n.Strings
import io.github.reihlinstinct.reporter.ledger.DraftCodec
import io.github.reihlinstinct.reporter.ui.ReviewScreen
import io.github.reihlinstinct.reporter.ui.theme.AppTheme
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import java.io.File

/** Real ReviewScreen UI paths, synthetic only. No registry, OCR, city or submission callback. */
class TemplateFlowContinuityTest {
    @get:Rule val compose = createComposeRule()
    private val context get() = InstrumentationRegistry.getInstrumentation().targetContext
    private val catalog get() = AppCatalog.get(context)
    private val english get() = catalog.languages.single { it.nativeName == "English" }
    private val french get() = catalog.languages.single { it.nativeName == "Français" }
    private fun labels(code: String) = Strings(catalog, code)
    private fun fresh() = ReviewDraft(Evidence("template-flow-synthetic", "b".repeat(64),
        "2026-01-01T12:00:00Z", 31.0, 35.0), "", "", "", "", emptySet())
    private fun screenshot(name: String) {
        File(context.filesDir, name).outputStream().use {
            compose.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG, 100, it)
        }
    }
    private fun choose(currentLabel: String, code: String) {
        compose.onNodeWithText(currentLabel).performScrollTo().performClick()
        compose.onNodeWithTag("picker-search-input").performTextReplacement(code)
        compose.onNodeWithText(syntheticCityTopics().topics.single { it.code == code }.name).performClick()
    }
    private fun edit(s: Strings) {
        compose.onNodeWithText(s.t("review.edit.start"), useUnmergedTree = true).performScrollTo().performClick()
    }
    private fun editor(s: Strings) = compose.onNode(hasSetTextAction() and hasText(s.t("review.edit.text_field")))
    private fun expectedRequest(tag: String): String = DescriptionTemplates.join(
        DescriptionTemplates.render(requireNotNull(BuiltInTemplates.byTag(tag)), TemplateFacts()))

    @Test fun freshSelectionClearSurvivesLanguageSwitchAndNextCategoryRegenerates() {
        val topics = syntheticCityTopics()
        val sidewalk = topics.topics.single { it.code == "1145" }
        var active by mutableStateOf(english.code)
        var saved: ReviewDraft? = null
        compose.setContent {
            ProvideStrings(catalog, catalog.languages.single { it.code == active }) {
                AppTheme { ReviewScreen(fresh(), null, { saved = it }, {}, topicSnapshot = topics, topicsAvailable = true) }
            }
        }
        val initialLabels = labels(english.code)
        compose.onNodeWithText(initialLabels.t("review.location.lookup_later")).performClick()
        choose(initialLabels.t("topics.choose"), sidewalk.code)
        val sidewalkRequest = expectedRequest(BuiltInTemplates.SIDEWALK_PARKING)
        compose.onNodeWithText(sidewalkRequest).performScrollTo().assertIsDisplayed()
        compose.onNodeWithTag("template-needs-review").assertDoesNotExist()
        screenshot("template-flow-01-fresh-selected-description.png")
        edit(initialLabels)
        editor(initialLabels).performScrollTo().performTextReplacement("")
        editor(initialLabels).assert(SemanticsMatcher.expectValue(
            androidx.compose.ui.semantics.SemanticsProperties.EditableText, androidx.compose.ui.text.AnnotatedString("")))
        compose.runOnIdle { active = french.code }
        val nextLabels = labels(french.code)
        editor(nextLabels).performScrollTo().assert(SemanticsMatcher.expectValue(
            androidx.compose.ui.semantics.SemanticsProperties.EditableText, androidx.compose.ui.text.AnnotatedString("")))
        screenshot("template-flow-02-clear-language-remains-empty.png")
        // Only the UI-language switch above is covered, not fact changes within the same category.
        // Selecting another category is a distinct trigger. Existing blank-text behavior regenerates
        // that category's request. This pins current behavior, not a new same-category auto-refill rule.
        choose(sidewalk.name, "1144")
        val curbRequest = expectedRequest(BuiltInTemplates.RED_WHITE_CURB)
        editor(nextLabels).performScrollTo().assertTextContains(curbRequest)
        screenshot("template-flow-03-next-category-request.png")
        compose.onNodeWithText(nextLabels.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle {
            assertEquals("municipal:1144", saved!!.subject)
            assertEquals(curbRequest, saved!!.exactHebrewText)
            assertEquals("", saved!!.plate)
            assertEquals("", saved!!.address)
        }
    }

    @Test fun actualEditedTextSurvivesLanguageSwitchSaveCodecAndReopenWithoutTemplateReplacement() {
        val topics = syntheticCityTopics()
        val sidewalk = topics.topics.single { it.code == "1145" }
        val manual = "SYNTHETIC USER DESCRIPTION, keep exactly."
        var active by mutableStateOf(english.code)
        var current by mutableStateOf(fresh())
        var visible by mutableStateOf(true)
        var generation by mutableStateOf(0)
        var encoded: String? = null
        compose.setContent {
            ProvideStrings(catalog, catalog.languages.single { it.code == active }) {
                AppTheme { if (visible) key(generation) {
                    ReviewScreen(current, null, { encoded = DraftCodec.encode(it); visible = false }, {},
                        topicSnapshot = topics, topicsAvailable = true)
                } }
            }
        }
        val first = labels(english.code)
        compose.onNodeWithText(first.t("review.location.lookup_later")).performClick()
        choose(first.t("topics.choose"), sidewalk.code)
        compose.onNodeWithText(expectedRequest(BuiltInTemplates.SIDEWALK_PARKING)).performScrollTo().assertIsDisplayed()
        edit(first)
        editor(first).performScrollTo().performTextReplacement(manual)
        compose.runOnIdle { active = french.code }
        val second = labels(french.code)
        editor(second).performScrollTo().assertTextContains(manual)
        screenshot("template-flow-04-manual-language-retained.png")
        compose.onNodeWithText(second.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle {
            val restored = DraftCodec.decode(requireNotNull(encoded))
            assertEquals(manual, restored.exactHebrewText)
            assertEquals("municipal:1145", restored.subject)
            current = restored
            generation += 1
            visible = true
        }
        // A saved empty address still needs explicit lookup consent when the screen reopens.
        compose.onNodeWithText(second.t("review.location.lookup_later")).performClick()
        compose.onNodeWithText(manual).performScrollTo().assertIsDisplayed()
        screenshot("template-flow-05-reopened-manual-retained.png")
        compose.runOnIdle { active = english.code }
        compose.onNodeWithText(manual).performScrollTo().assertIsDisplayed()
        screenshot("template-flow-06-reopened-language-retained.png")
        compose.onNodeWithText(first.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle { assertEquals(manual, DraftCodec.decode(requireNotNull(encoded)).exactHebrewText) }
    }
}
