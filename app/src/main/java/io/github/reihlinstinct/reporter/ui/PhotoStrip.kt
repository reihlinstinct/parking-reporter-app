package io.github.reihlinstinct.reporter.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.foundation.Image
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import io.github.reihlinstinct.reporter.core.DraftPhotoSet
import io.github.reihlinstinct.reporter.core.ReviewDraft
import io.github.reihlinstinct.reporter.i18n.LocalStrings

/**
 * Photo list of the CURRENT report: the primary photo (shown above) plus the added ones, with add and remove.
 * The 5-photo limit is a local one. The primary photo cannot be removed here.
 */
@Composable
fun PhotoStrip(draft: ReviewDraft, busy: Boolean, previews: Map<String, ImageBitmap?>, allPreviewsReady: Boolean, onAdd: () -> Unit, onRemove: (String) -> Unit, onCamera: () -> Unit) {
    val s = LocalStrings.current
    Column(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(s.t("photos.count_label") + " " + draft.photoCount + "/" + DraftPhotoSet.MAX_PHOTOS, style = MaterialTheme.typography.titleMedium)
        draft.extraPhotos.forEachIndexed { index, photo ->
            val position = index + 2
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                val preview = previews[photo.evidence.stableId]
                if (preview != null) Image(bitmap = preview, contentDescription = s.t("photos.extra_label") + " " + position, modifier = Modifier.size(72.dp))
                Text(s.t("photos.extra_label") + " " + position + if (preview == null) " (" + s.t("photos.preview_unavailable") + ")" else "", modifier = Modifier.weight(1f))
                val removeLabel = s.t("photos.remove_with_position", mapOf("position" to position.toString()))
                TextButton(
                    enabled = !busy,
                    onClick = { onRemove(photo.evidence.stableId) },
                    modifier = Modifier.semantics { contentDescription = removeLabel },
                ) { Text(s.t("photos.remove")) }
            }
        }
        OutlinedButton(enabled = !busy && draft.photoCount < DraftPhotoSet.MAX_PHOTOS, onClick = onAdd, modifier = Modifier.fillMaxWidth()) {
            Text(s.t("photos.add_gallery"))
        }
        OutlinedButton(enabled = !busy && draft.photoCount < DraftPhotoSet.MAX_PHOTOS, onClick = onCamera, modifier = Modifier.fillMaxWidth()) {
            Text(s.t("photos.add_camera"))
        }
        if (draft.extraPhotos.isNotEmpty()) Text(s.t(if (allPreviewsReady) "photos.previews_ready" else "photos.previews_pending"), style = MaterialTheme.typography.bodySmall)
        if (draft.extraPhotos.isNotEmpty()) Text(s.t("photos.send_note"), style = MaterialTheme.typography.bodySmall)
    }
}
