#!/bin/sh
# Run only on a disposable emulator with the matching debug and test APKs installed.
set -eu
adb=${ADB:-adb}
app=il.sidewalks.reporter
runner=$app.test/androidx.test.runner.AndroidJUnitRunner
class=io.github.reihlinstinct.reporter.ReviewedAttachmentKeystoreTest
case "$($adb get-serialno)" in emulator-*) ;; *) echo 'Disposable emulator required' >&2; exit 1;; esac
phase() {
    output=$($adb shell am instrument -w -r -e class "$class" -e attachmentRestartPhase "$1" "$runner")
    printf '%s\n' "$output"
    printf '%s\n' "$output" | tr -d '\r' | grep -q '^OK (1 test)$'
}
phase prepare
$adb shell am force-stop "$app"
phase restore
