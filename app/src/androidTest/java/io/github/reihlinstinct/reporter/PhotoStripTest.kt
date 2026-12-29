package io.github.reihlinstinct.reporter

import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import io.github.reihlinstinct.reporter.core.Evidence
import io.github.reihlinstinct.reporter.i18n.ProvideStringsIfMissing
import io.github.reihlinstinct.reporter.core.ExtraPhoto
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.ui.PhotoStrip
import io.github.reihlinstinct.reporter.ui.theme.AppTheme
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

/** Synthetic metadata only: no real photos, no locations, no city traffic. Hebrew is the default catalog language. */
class PhotoStripTest {
    @get:Rule val compose = createComposeRule()

    private fun ev(id: String, c: Char) = Evidence(id, c.toString().repeat(64), null, null, null)
    private fun draft(extra: Int): ReviewDraft {
        val base = ReviewDraft(ev("report", 'a'), "", "addr", "subject", "text", emptySet())
        return if (extra == 0) base
        else base.addPhotos((1..extra).map { ExtraPhoto(ev("p${it + 1}", 'a' + it), "originals/p${it + 1}.jpg") })
    }
    private fun show(d: ReviewDraft, busy: Boolean = false, ready: Boolean = false,
                     previews: Map<String, ImageBitmap?> = emptyMap(),
                     onAdd: () -> Unit = {}, onCamera: () -> Unit = {}, onRemove: (String) -> Unit = {}) =
        // PhotoStrip is a component, not a screen: unlike ReviewScreen it does not wrap itself in
        // ProvideStringsIfMissing, so a standalone host must provide the catalog or keys render raw.
        compose.setContent { AppTheme { ProvideStringsIfMissing { PhotoStrip(d, busy, previews, ready, onAdd = onAdd, onRemove = onRemove, onCamera = onCamera) } } }

    @Test fun singlePhotoShowsCountAndBothAddButtonsWithoutRemoveOrSendNote() {
        show(draft(0))
        compose.onNodeWithText("תמונות בפנייה 1/5").assertExists()
        compose.onNodeWithText("הוסף תמונות מהגלריה").assertIsEnabled()
        compose.onNodeWithText("צלם תמונה נוספת").assertIsEnabled()
        compose.onAllNodesWithText("הסר").assertCountEquals(0)
        compose.onAllNodesWithText("שליחת פנייה עם כמה תמונות עדיין לא פעילה, לא נשלח דבר").assertCountEquals(0)
    }

    @Test fun fivePhotosIncludingPrimaryDisableBothAddButtons() {
        show(draft(4))
        compose.onNodeWithText("תמונות בפנייה 5/5").assertExists()
        compose.onNodeWithText("הוסף תמונות מהגלריה").assertIsNotEnabled()
        compose.onNodeWithText("צלם תמונה נוספת").assertIsNotEnabled()
        compose.onAllNodesWithText("הסר").assertCountEquals(4)
    }

    @Test fun busyDisablesAddAndRemove() {
        show(draft(1), busy = true)
        compose.onNodeWithText("הוסף תמונות מהגלריה").assertIsNotEnabled()
        compose.onNodeWithText("צלם תמונה נוספת").assertIsNotEnabled()
        compose.onNodeWithText("הסר").assertIsNotEnabled()
        compose.onNodeWithContentDescription("הסר תמונה \u20662\u2069").assertIsNotEnabled()
    }

    @Test fun addButtonsAndRemoveReportTheRightActionWithTheStableId() {
        var gallery = 0; var camera = 0; val removed = mutableListOf<String>()
        show(draft(2), onAdd = { gallery++ }, onCamera = { camera++ }, onRemove = { removed += it })
        compose.onNodeWithText("הוסף תמונות מהגלריה").performClick()
        compose.onNodeWithText("צלם תמונה נוספת").performClick()
        compose.onAllNodesWithText("הסר")[1].performClick()
        compose.runOnIdle { assertEquals(1, gallery); assertEquals(1, camera); assertEquals(listOf("p3"), removed) }
    }

    @Test fun removeButtonsHaveDistinctAccessibleNamesAndKeepTheirTargets() {
        val removed = mutableListOf<String>()
        show(draft(2), onRemove = { removed += it })
        compose.onAllNodesWithContentDescription("הסר תמונה \u20661\u2069").assertCountEquals(0)
        compose.onAllNodesWithContentDescription("הסר תמונה \u20662\u2069").assertCountEquals(1)
        compose.onAllNodesWithContentDescription("הסר תמונה \u20663\u2069").assertCountEquals(1)
        compose.onNodeWithContentDescription("הסר תמונה \u20663\u2069").performClick()
        compose.onNodeWithContentDescription("הסר תמונה \u20662\u2069").performClick()
        compose.runOnIdle { assertEquals(listOf("p3", "p2"), removed) }
    }

    @Test fun extraPhotoWithoutAnOutgoingPreviewIsListedAsUnavailableAndStaysPending() {
        show(draft(1), ready = false, previews = mapOf("p2" to null))
        compose.onNodeWithText("(התצוגה המקדימה אינה זמינה)", substring = true).assertExists()
        compose.onNodeWithText("תצוגה מקדימה עדיין לא זמינה לכל התמונות").assertExists()
        compose.onAllNodesWithText("תצוגה מקדימה זמינה לכל התמונות").assertCountEquals(0)
    }

    @Test fun readyStateAndTheNoSendNoteAppearWithExtraPhotos() {
        show(draft(1), ready = true)
        compose.onNodeWithText("תצוגה מקדימה זמינה לכל התמונות").assertExists()
        compose.onNodeWithText("שליחת פנייה עם כמה תמונות עדיין לא פעילה, לא נשלח דבר").assertExists()
    }
}
