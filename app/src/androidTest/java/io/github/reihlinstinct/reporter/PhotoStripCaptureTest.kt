package io.github.reihlinstinct.reporter

import android.graphics.Bitmap
import android.graphics.Color
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.unit.dp
import androidx.test.platform.app.InstrumentationRegistry
import io.github.reihlinstinct.reporter.core.Evidence
import io.github.reihlinstinct.reporter.core.ExtraPhoto
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.i18n.Language
import io.github.reihlinstinct.reporter.i18n.LanguageResolver
import io.github.reihlinstinct.reporter.i18n.LocalStrings
import io.github.reihlinstinct.reporter.i18n.ProvideStrings
import io.github.reihlinstinct.reporter.i18n.rememberAppCatalog
import io.github.reihlinstinct.reporter.ui.PhotoStrip
import io.github.reihlinstinct.reporter.ui.theme.AppTheme
import org.junit.Rule
import org.junit.Test
import java.io.File

/**
 * Pixel captures of the #754 secondary-photo strip and the review status bar
 * (#763 review evidence), in the catalog's default language (Hebrew, real RTL)
 * and in the fallback language (English, LTR). The display workflow's two
 * profiles (compact 200% font, foldable) run this same class.
 *
 * These are COMPONENT fixtures on synthetic metadata: the strip and the status
 * bar are rendered standalone with the real catalog and theme. The status
 * fixture uses the AppShell status widget styling (Surface/Text/modifiers),
 * without the Scaffold bottomBar placement. Nothing drives AppShell here, so these
 * pixels are NOT proof of the add/remove completion or recipient-race wiring.
 * No real photos, no locations, no city traffic.
 */
class PhotoStripCaptureTest {
    @get:Rule val compose = createComposeRule()

    private fun ev(id: String, c: Char) = Evidence(id, c.toString().repeat(64), null, null, null)
    private fun draft(extra: Int): ReviewDraft {
        val base = ReviewDraft(ev("report", 'a'), "", "addr", "subject", "text", emptySet())
        return if (extra == 0) base
        else base.addPhotos((1..extra).map { ExtraPhoto(ev("p${it + 1}", 'a' + it), "originals/p${it + 1}.jpg") })
    }

    /** Distinct solid-color stand-ins so the strip's tiles are visibly different. */
    private fun preview(index: Int) =
        Bitmap.createBitmap(48, 48, Bitmap.Config.ARGB_8888)
            .apply { eraseColor(Color.rgb(0x30 + index * 0x20, 0x40 + index * 0x20, 0x50 + index * 0x20)) }
            .asImageBitmap()

    private fun previewsFor(d: ReviewDraft, ready: Boolean): Map<String, ImageBitmap?> =
        if (!ready) d.extraPhotos.associate { it.evidence.stableId to null }
        else d.extraPhotos.mapIndexed { i, p -> p.evidence.stableId to preview(i) }.toMap()

    private fun screenshot(name: String) {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        File(context.filesDir, name).outputStream().use {
            compose.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG, 100, it)
        }
    }

    /** The review page's bottom status bar, exactly as AppShell renders it
     *  (Scaffold bottomBar slot: inverseSurface Surface, 16dp Text, polite live
     *  region), with the text resolved through the real catalog. */
    @Composable
    private fun ReviewStatusBarFixture(key: String) {
        val text = LocalStrings.current.t(key)
        Surface(modifier = Modifier.navigationBarsPadding(), color = MaterialTheme.colorScheme.inverseSurface, contentColor = MaterialTheme.colorScheme.inverseOnSurface) {
            Text(text, color = MaterialTheme.colorScheme.inverseOnSurface, modifier = Modifier.fillMaxWidth().padding(16.dp).semantics { liveRegion = LiveRegionMode.Polite })
        }
    }

    private fun showHebrew(content: @Composable () -> Unit) = compose.setContent {
        AppTheme {
            val catalog = rememberAppCatalog()
            ProvideStrings(catalog, LanguageResolver.defaultLanguage(catalog)) { content() }
        }
    }

    private fun showEnglish(content: @Composable () -> Unit) = compose.setContent {
        AppTheme {
            val catalog = rememberAppCatalog()
            val english: Language = catalog.languages.first { it.isFallback }
            ProvideStrings(catalog, english) { content() }
        }
    }

    @Test fun captureStripOnePhotoHebrew() {
        showHebrew { PhotoStrip(draft(0), false, emptyMap(), true, onAdd = {}, onRemove = {}, onCamera = {}) }
        screenshot("photo-strip-1-he.png")
    }

    @Test fun captureStripTwoPhotosHebrew() {
        val d = draft(1)
        showHebrew { PhotoStrip(d, false, previewsFor(d, ready = true), true, onAdd = {}, onRemove = {}, onCamera = {}) }
        screenshot("photo-strip-2-he.png")
    }

    @Test fun captureStripFivePhotosHebrew() {
        val d = draft(4)
        showHebrew { PhotoStrip(d, false, previewsFor(d, ready = true), true, onAdd = {}, onRemove = {}, onCamera = {}) }
        screenshot("photo-strip-5-he.png")
    }

    @Test fun captureStripBusyHebrew() {
        val d = draft(1)
        showHebrew { PhotoStrip(d, true, previewsFor(d, ready = true), true, onAdd = {}, onRemove = {}, onCamera = {}) }
        screenshot("photo-strip-busy-he.png")
    }

    @Test fun captureStripPreviewPendingHebrew() {
        val d = draft(1)
        showHebrew { PhotoStrip(d, false, previewsFor(d, ready = false), false, onAdd = {}, onRemove = {}, onCamera = {}) }
        screenshot("photo-strip-pending-he.png")
    }

    @Test fun captureStatusBusyHebrew() {
        showHebrew { ReviewStatusBarFixture("shell.status.busy") }
        screenshot("photo-status-busy-he.png")
    }

    @Test fun captureStatusNeutralRetryHebrew() {
        showHebrew { ReviewStatusBarFixture("shell.photos.not_added_retry") }
        screenshot("photo-status-retry-he.png")
    }

    @Test fun captureStripTwoPhotosEnglish() {
        val d = draft(1)
        showEnglish { PhotoStrip(d, false, previewsFor(d, ready = true), true, onAdd = {}, onRemove = {}, onCamera = {}) }
        screenshot("photo-strip-2-en.png")
    }

    @Test fun captureStatusBusyEnglish() {
        showEnglish { ReviewStatusBarFixture("shell.status.busy") }
        screenshot("photo-status-busy-en.png")
    }
}
