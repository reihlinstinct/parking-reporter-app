package io.github.reihlinstinct.reporter

import android.graphics.Bitmap
import androidx.compose.runtime.*
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import io.github.reihlinstinct.reporter.core.*
import io.github.reihlinstinct.reporter.i18n.UiPrefsLanguageStore
import io.github.reihlinstinct.reporter.ui.ReviewScreen
import io.github.reihlinstinct.reporter.ui.theme.AppTheme
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import java.io.File

/** Synthetic inputs only. A source-name rename must remain visible without bypassing the guard. */
class TemplateReviewNoticeTest {
    @get:Rule val compose = createComposeRule()
    @Before fun language() {
        UiPrefsLanguageStore.of(InstrumentationRegistry.getInstrumentation().targetContext).set("en")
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
        compose.setContent { AppTheme { ReviewScreen(draft(), null, { saved = it }, {},
            topicSnapshot = renamed(), topicsAvailable = true) } }
        compose.onNodeWithTag("template-needs-review").performScrollTo().assertIsDisplayed()
            .assertTextContains("No suggestion was applied.", substring = true)
        screenshot("template-review-renamed-synthetic.png")
        compose.onNodeWithText("Save draft").performScrollTo().performClick()
        compose.runOnIdle { assertEquals("", saved!!.exactHebrewText); assertEquals("municipal:1145", saved!!.subject) }
    }
    @Test fun originalMappedCategoryFillsUntouchedDescriptionWithoutWarning() {
        var saved: ReviewDraft? = null
        compose.setContent { AppTheme { ReviewScreen(draft(), null, { saved = it }, {},
            topicSnapshot = syntheticCityTopics(), topicsAvailable = true) } }
        compose.onNodeWithTag("template-needs-review").assertDoesNotExist()
        compose.onNodeWithText("Save draft").performScrollTo().performClick()
        compose.runOnIdle { assertTrue(saved!!.exactHebrewText.contains("1234567")); assertTrue(saved!!.exactHebrewText.contains("מדרכה")) }
        screenshot("template-review-mapped-synthetic.png")
    }
    @Test fun pickerSelectionActuallyAppliesTheMappedTemplate() {
        val topics = syntheticCityTopics()
        var saved: ReviewDraft? = null
        compose.setContent { AppTheme { ReviewScreen(draft().copy(subject = ""), null, { saved = it }, {},
            topicSnapshot = topics, topicsAvailable = true) } }
        compose.onNodeWithText("Choose a city topic").performScrollTo().performClick()
        compose.onNodeWithTag("picker-search-input").performTextInput("1145")
        compose.onNodeWithText(topics.topics.first { it.code == "1145" }.name).performClick()
        compose.onNodeWithTag("template-needs-review").assertDoesNotExist()
        compose.onNodeWithText("Save draft").performScrollTo().performClick()
        compose.runOnIdle {
            assertEquals("municipal:1145", saved!!.subject)
            assertTrue(saved!!.exactHebrewText.contains("1234567"))
            assertTrue(saved!!.exactHebrewText.contains("מדרכה"))
        }
    }
    @Test fun sourceRefreshClearsWarningWithoutOverwritingAnActualUserEdit() {
        var topics by mutableStateOf(renamed())
        var saved: ReviewDraft? = null
        compose.setContent { AppTheme { ReviewScreen(draft(), null, { saved = it }, {},
            topicSnapshot = topics, topicsAvailable = true) } }
        compose.onNodeWithTag("template-needs-review").assertExists()
        compose.onNodeWithText("Edit", useUnmergedTree = true).performScrollTo().performClick()
        compose.onNodeWithText("The exact text to review").performScrollTo().performTextReplacement("תיאור ידני סינתטי")
        compose.runOnIdle { topics = syntheticCityTopics() }
        compose.onNodeWithTag("template-needs-review").assertDoesNotExist()
        compose.onNodeWithText("Save draft").performScrollTo().performClick()
        compose.runOnIdle { assertEquals("תיאור ידני סינתטי", saved!!.exactHebrewText) }
    }
}
