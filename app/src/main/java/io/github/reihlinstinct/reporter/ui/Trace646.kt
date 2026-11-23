package io.github.reihlinstinct.reporter.ui

/** Diagnostic branch only. Fixed identifiers, no report or image data. */
internal fun trace646(site: String) {
    android.util.Log.i("Trace646", "site=$site mono=${android.os.SystemClock.elapsedRealtimeNanos()} thread=${Thread.currentThread().id}:${Thread.currentThread().name} main=${android.os.Looper.myLooper() == android.os.Looper.getMainLooper()}")
}
