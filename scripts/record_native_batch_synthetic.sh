#!/usr/bin/env bash
# One synthetic AppShell flow only. No production account or municipal endpoint.
set -u
root=app/build/reports/androidTests/native-batch-recording
mkdir -p "$root"
adb shell rm -f /sdcard/native-batch-synthetic.mp4
adb shell screenrecord --time-limit 180 /sdcard/native-batch-synthetic.mp4 > "$root/recorder.txt" 2>&1 &
recorder=$!
sleep 2
adb shell am instrument -w -r -e class io.github.reihlinstinct.reporter.MultiReportSubmissionDeviceTest#twoReportsSendSequentiallyWithPerReportReceiptsAndHistory il.sidewalks.reporter.test/androidx.test.runner.AndroidJUnitRunner > "$root/focused-instrumentation.txt" 2>&1
instrumentation_rc=$?
printf '%s\n' "$instrumentation_rc" > "$root/instrumentation.rc"
adb shell pkill -INT screenrecord || true
wait "$recorder" || true
adb pull /sdcard/native-batch-synthetic.mp4 "$root/native-batch-synthetic.mp4"
video_rc=$?
adb shell rm -f /sdcard/native-batch-synthetic.mp4 || true
python3 scripts/test_summary.py --title 'Native multi-report synthetic recording' --instrumentation "$root/focused-instrumentation.txt" --check
summary_rc=$?
printf '%s\n' "$summary_rc" > "$root/summary.rc"
test "$instrumentation_rc" = 0 && test "$summary_rc" = 0 && test "$video_rc" = 0 && test -s "$root/native-batch-synthetic.mp4"
