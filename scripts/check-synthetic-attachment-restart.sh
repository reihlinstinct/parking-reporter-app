#!/bin/sh
# Run only on a disposable emulator with the matching debug and test APKs installed.
set -eu
adb=${ADB:-adb}
app=il.sidewalks.reporter
runner=$app.test/androidx.test.runner.AndroidJUnitRunner
class=io.github.reihlinstinct.reporter.ReviewedAttachmentKeystoreTest
case "$("$adb" get-serialno)" in emulator-*) ;; *) echo 'Disposable emulator required' >&2; exit 1;; esac
marker=no_backup/synthetic-attachment-restart-mode
cleanup() { "$adb" shell run-as "$app" rm -f "$marker" >/dev/null 2>&1 || :; }
trap cleanup EXIT
# On a fresh install Android may not have created this until the app first opens it.
"$adb" shell run-as "$app" mkdir -p no_backup
phase() {
    printf %s "$1" | "$adb" shell "run-as $app sh -c 'cat > $marker'"
    output=$("$adb" shell am instrument -w -r -e class "$class" "$runner")
    printf '%s\n' "$output"
    printf '%s\n' "$output" | tr -d '\r' | grep -q '^OK (1 test)$'
}
phase prepare
"$adb" shell am force-stop "$app"
phase restore
