# Emulator flake register

Register for #444. One entry per test that has failed on an emulator leg without a
code change in its area, with the cause where it is known, what was done about it,
and whether it has come back. Nothing here loosens an assertion: a timeout is only
extended where the phase itself is known to be slow, and every entry says which
run proves the current state.

Emulator legs are the matrix in `android.yml` (`29`, `30`, `36`). They are not
`continue-on-error`, so a green run means every leg passed.

## Fixed and not seen since

| Test | Symptom | Cause | Disposition |
| --- | --- | --- | --- |
| `FullFlowE2eTest` (several tests) | `ArrayIndexOutOfBoundsException: length=5120; index=-1` in `SlotWriter.moveSlotGapTo` via `CompositionImpl.dispose` on Activity destroy, "Process crashed" | Compose runtime fault on teardown, seen on API 30 (main run 43711337986, v0.50.0) and API 36 (PR #449, run 43721398249) | Compose BOM raised to `2026.11.01` (bumps 24.11 and 02-03.12). No occurrence since. |
| `debugOnlyDemoHiddenFromHomeAndRunsFromSettings` (API 30) | "performMeasureAndLayout called during measure layout" | Compose measure/layout re-entrancy in the test host, not app code | Compose BOM raised to `2026.11.01` in `app/build.gradle.kts`, and `FullFlowE2eTest` moved to the Compose v2 rule (b9fc6496, 21.12). The entry tests were not moved: `M1ShellTest` and `EntryPointsTest` still import the deprecated junit4 `createComposeRule`, and the head build warns about both. No occurrence since. |
| API 30 leg, "Detected multithreaded access to SnapshotStateObserver" | Compose layout/draw observed on a worker thread | Same family as above | Same changes as the row above: BOM `2026.11.01`, `FullFlowE2eTest` on the v2 rule, the entry tests still on the old rule. No occurrence since. |
| `DeviceReadyTest` (API 36) | keyguard blocked the flow, then "No compose hierarchies found" and `NoActivityResumedException` in later tests | Device left locked between tests | Wake, unlock and clear system dialogs before the flow (93a353db), leave the emulator awake and unlocked after the dry check (3ce0e35c), lock timeout restored after the dry check (a4385390). No occurrence since 18.11. |
| `FullFlowE2e` Looper race, `failedFreshEntryDoesNotExposeStaleRowsAndRetryMakesThemEditable` (API 36) | expected text not displayed | Same Compose teardown/measure family | Same changes as the two rows above: BOM `2026.11.01`, `FullFlowE2eTest` on the v2 rule, the entry tests still on the old rule. No occurrence since. |

## Open

### API 30, run 52147720802 attempt 1, 27.12 18:12 - system crash during instrumentation

The leg failed with `INSTRUMENTATION_ABORTED: System has crashed.` after the
preflight had passed ("PREFLIGHT PASS: stable boot and window focus; no active
ANR/crash"). The abort comes from the instrumented run itself: `am instrument`
started at 18:11:42Z and the run's output ends at 18:12:12Z at test 8 of 236,
`AppShellMultiPhotoDeviceTest.pickerResultForASwitchedAwayDraftIsRefusedNeutrallyAndClaimsNothing`
(`INSTRUMENTATION_STATUS_CODE: 1`), immediately followed by the abort.
`test_summary.py` then reports an incomplete run: 7 of 236 tests finished.

The voice-link recording is the next script line and starts at 18:12:12.43Z,
after the abort; its `adb pull /sdcard/voice-link.mp4` fails at 18:12:20Z with
the I/O error quoted above. adb itself was still answering: the screencap ran,
`adb pull /sdcard/test-run.mp4` pulled 4,438,520 bytes at 18:12:23Z, and the
logcat, tombstone, meminfo and getprop dumps ran at 18:12:23-25Z.

So a system crash took the emulator down while a Compose test was running, seven
tests into a 236-test run. The cause is not established by this log: the job's
`native-tombstones.txt` and `logcat.txt` artifacts are where it would show, and
they have to be read before any fix is written. Attempt 2 of the same run was
green. A retry of the recording step or a storage preflight would not touch it,
because that step runs after the abort and is not what failed. Not done yet.

### API 29, run 52197234107 attempt 1, 28.12 01:05 - cached-catalog reopen timed out

`EntryPointsTest.firstPickerOpenBootstrapsThroughAppShellThenReusesCachedCityList`
failed with `AssertionError: Timed out during synthetic topic picker: reopen from
the cached catalog`, from a `ComposeTimeoutException` after 25 000 ms
(`EntryPointsTest.kt:125-153`). The first open passed in the same test, so the
bootstrap and login were fine; the second open, which should read the catalog the
first one cached, did not reach the picker title in 25 s. Attempt 2 was green.
Two possibilities are open and need a diagnostic run, not a longer timeout on its
own: the cached read is slower than the budget on API 29, or the reopen path
occasionally fails to read the cached file. Decide with evidence from the phase
that did not appear.

## Current evidence

Android CI on `main`, 40 runs between 25.12 00:08Z and 28.12 09:21Z: 37 first
attempts, of which 34 green and 3 cancelled by a newer push; 3 runs needed a
second attempt (25.12, 27.12, 28.12), all green on the rerun. The two entries
above are the 27.12 and 28.12 reruns.

#444 asks for ten consecutive green emulator legs or a note of what still flakes.
The legs have been green on every completed first attempt in that window except
the two open entries, so the criterion is not met yet; the register above is the
note it asks for.
