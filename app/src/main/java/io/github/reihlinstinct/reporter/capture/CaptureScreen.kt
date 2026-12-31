package io.github.reihlinstinct.reporter.capture

import android.content.Context
import android.os.Handler
import android.os.Looper
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import io.github.reihlinstinct.reporter.i18n.LocalStrings
import io.github.reihlinstinct.reporter.i18n.ProvideStringsIfMissing
import java.io.File
import java.util.UUID

// How long the capture screen waits for CameraX before showing "camera unavailable". Well under the
// e2e test's 30 s wait, so a hung emulator camera becomes a clear skip instead of a timeout.
private const val CAMERA_READY_TIMEOUT_MS = 12_000L

/** Permission must be granted by the caller. Original JPEG is written once, never re-encoded. */
@Composable
fun CaptureScreen(onCaptured: (File) -> Unit, onCancel: () -> Unit) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current
    val capture = remember { ImageCapture.Builder().build() }
    val readiness = remember { CameraReadinessPolicy() }
    var ready by remember { mutableStateOf(false) }
    var pending by remember { mutableStateOf(false) }
    // A catalog key, translated when shown so it follows a language switch.
    var error by remember { mutableStateOf<String?>(null) }
    val providerFuture = remember { ProcessCameraProvider.getInstance(context) }
    val mainHandler = remember { Handler(Looper.getMainLooper()) }
    // CameraX can hang instead of failing: on an emulator without a usable virtual camera the
    // provider future never completes, and bindToLifecycle can block, so neither `ready` nor
    // `error` is ever set and the shutter stays disabled with no explanation. A user would sit
    // in front of a dead screen. Bound the wait here and fall back to the same "camera
    // unavailable" state the exception path already uses, so the screen always resolves.
    //
    // The guard exists only while readiness is unresolved. Once the camera binds or the bind
    // throws, it is cancelled: publishing from a stale timeout would write `error = null` and
    // clear a `capture.failed` message that a capture error set in the meantime.
    val readinessGuard = remember(readiness) {
        Runnable {
            // Fail-safe: if readiness settled while this was queued (a bind, a bind failure or
            // an earlier timeout), publishing now would write a stale `error` over the screen.
            if (!readiness.shouldPublishTimeout()) return@Runnable
            readiness.timedOut()
            readiness.publish({ ready = it }, { error = it })
        }
    }
    DisposableEffect(lifecycle) {
        // The effect re-runs when its lifecycle key changes. Once readiness is settled the guard
        // must not be armed again, or the same stale publish could reappear on a restart.
        if (readiness.shouldPublishTimeout()) {
            mainHandler.postDelayed(readinessGuard, CAMERA_READY_TIMEOUT_MS)
        }
        onDispose {
            mainHandler.removeCallbacks(readinessGuard)
            if (providerFuture.isDone) providerFuture.get().unbindAll()
        }
    }
    ProvideStringsIfMissing {
    val s = LocalStrings.current
    Column(Modifier.fillMaxSize().systemBarsPadding().padding(16.dp)) {
        Text(s.t("capture.title"), style = MaterialTheme.typography.titleLarge)
        AndroidView(factory = { ctx ->
            PreviewView(ctx).also { view ->
                providerFuture.addListener({
                    try {
                        val provider = providerFuture.get()
                        val preview = Preview.Builder().build().also { it.surfaceProvider = view.surfaceProvider }
                        provider.unbindAll()
                        provider.bindToLifecycle(lifecycle, CameraSelector.DEFAULT_BACK_CAMERA, preview, capture)
                        readiness.bound()
                        mainHandler.removeCallbacks(readinessGuard)
                        readiness.publish({ ready = it }, { error = it })
                    } catch (_: Exception) {
                        readiness.bindFailed()
                        mainHandler.removeCallbacks(readinessGuard)
                        readiness.publish({ ready = it }, { error = it })
                    }
                }, ContextCompat.getMainExecutor(ctx))
            }
        }, modifier = Modifier.weight(1f).fillMaxWidth())
        error?.let { Text(s.t(it)) }
        Button(enabled = ready && !pending, onClick = {
            pending = true
            val file = originalFile(context)
            capture.takePicture(ImageCapture.OutputFileOptions.Builder(file).build(),
                ContextCompat.getMainExecutor(context), object : ImageCapture.OnImageSavedCallback {
                    override fun onImageSaved(output: ImageCapture.OutputFileResults) { pending = false; onCaptured(file) }
                    override fun onError(exception: ImageCaptureException) {
                        pending = false; file.delete(); error = "capture.failed"
                    }
                })
        }) { Text(s.t(if (pending) "capture.saving" else "capture.shutter")) }
        TextButton(onClick = onCancel) { Text(s.t("capture.back")) }
    }
    }
}
private fun originalFile(context: Context): File {
    val directory = File(context.noBackupFilesDir, "originals").apply { check(mkdirs() || isDirectory) }
    return File(directory, "${UUID.randomUUID()}.jpg")
}
