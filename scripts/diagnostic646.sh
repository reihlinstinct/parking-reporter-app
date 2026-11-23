#!/bin/bash
set -u
root=app/build/reports/androidTests
for n in $(seq 1 30); do
  d=$root/attempt-$n
  mkdir -p "$d"
  adb shell am force-stop il.sidewalks.reporter
  adb shell pm clear il.sidewalks.reporter > "$d/reset.txt" 2>&1
  adb logcat -c
  adb shell screenrecord --time-limit 180 /sdcard/diagnostic646.mp4 >/dev/null 2>&1 &
  video_pid=$!
  adb shell am instrument -w -r -e class io.github.reihlinstinct.reporter.AddressSettingsTest,io.github.reihlinstinct.reporter.AndroidDesignTest,io.github.reihlinstinct.reporter.ApprovedCopySettingsTest,io.github.reihlinstinct.reporter.AssistantCategoryBinderTest,io.github.reihlinstinct.reporter.AssistantEntrySettingsTest,io.github.reihlinstinct.reporter.AssistantEntryTest,io.github.reihlinstinct.reporter.CameraAppendE2eTest il.sidewalks.reporter.test/androidx.test.runner.AndroidJUnitRunner > "$d/instrumentation.txt" 2>&1
  echo $? > "$d/instrumentation.rc"
  adb shell pkill -INT screenrecord || true
  wait "$video_pid" || true
  adb pull /sdcard/diagnostic646.mp4 "$d/test-run.mp4" || true
  adb shell rm /sdcard/diagnostic646.mp4 || true
  adb logcat -d -v threadtime > "$d/logcat.txt"
  python3 scripts/test_summary.py --title "Diagnostic646 attempt$n" --instrumentation "$d/instrumentation.txt" --check > "$d/summary.txt" 2>&1
  echo $? > "$d/summary.rc"
  cat "$d/summary.txt"
  if grep -q 'CalledFromWrongThreadException' "$d/logcat.txt" && grep -q 'TestMonotonicFrameClock' "$d/logcat.txt"; then
    printf '%s\n' "Original-signature candidate in chunk${DIAGNOSTIC_CHUNK:-unknown}/attempt$n" | tee "$root/STOP-original-signature.txt"
    break
  fi
  if [ "$n" != 1 ] && [ "$n" != 30 ]; then rm -f "$d/test-run.mp4"; fi
done
