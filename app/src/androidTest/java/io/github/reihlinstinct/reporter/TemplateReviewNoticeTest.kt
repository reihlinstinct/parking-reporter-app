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
import io.github.reihlinstinct.reporter.ui.ReviewScreen
import io.github.reihlinstinct.reporter.ui.theme.AppTheme
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import java.io.File

/** Synthetic inputs only. A source-name rename must remain visible without bypassing the guard. */
class TemplateReviewNoticeTest {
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
            .assertTextEquals(labels.t("review.template.needs_review"))
        screenshot("template-review-renamed-synthetic.png")
        compose.onNodeWithText(labels.t("review.save_draft")).performScrollTo().performClick()
        compose.runOnIdle { assertEquals("", saved!!.exactHebrewText); assertEquals("municipal:1145", saved!!.subject) }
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
        compose.onNodeWithText(labels.t("topics.choose")).performScrollTo().performClick()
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
