# Parking Reporter for Android

[![Android CI](https://github.com/reihlinstinct/parking-reporter-app/actions/workflows/android.yml/badge.svg)](https://github.com/reihlinstinct/parking-reporter-app/actions/workflows/android.yml) [![repository checks](https://github.com/reihlinstinct/parking-reporter-app/actions/workflows/repository-checks.yml/badge.svg)](https://github.com/reihlinstinct/parking-reporter-app/actions/workflows/repository-checks.yml)

Open-source Android development preview for local review of sidewalk-parking evidence. Kotlin and English documentation; Hebrew UI and report text. MIT licensed. Not a production reporting app.

Hebrew user guide: the [wiki](https://github.com/reihlinstinct/parking-reporter-app/wiki) (source: [docs/wiki/](docs/wiki/), PR-reviewed).


## Repository dashboard

[![Source size, measured test coverage and issue statistics](https://raw.githubusercontent.com/reihlinstinct/parking-reporter-app/dashboard-assets/dashboard.svg)](https://github.com/reihlinstinct/parking-reporter-app/tree/dashboard-assets)

Generated from integrated `main`, not open PRs. The image shows its snapshot time,
source revision and coverage scope. Source size uses **cloc 2.08 code lines**,
excluding blank and comment-only lines, not executable coverage lines.

Coverage comes from an existing successful main Android CI report: **debug JVM app classes only**, excluding `api-bridge` and emulator/E2E tests. Its own measurement date and revision remain visible, even when main advances. No report means unmeasured, never 0%.

Production source is tracked Kotlin/Java under `app/src/main`; app tests are Kotlin/Java under `app/src/test` and `app/src/androidTest`. Debug code, bridge/support code, tools, config, data and docs are excluded.

Snapshots refresh after successful main Android CI and once daily for issue-only changes.
GitHub image caching can delay the image. Open/closed issue counts exclude pull
requests. Trend history starts at the first collection, keeps one snapshot per
UTC day (up to 180 days), and does not reconstruct or invent older measurements.

The [collector and tests](scripts/metrics/) use Python's standard library plus
checksum-pinned cloc 2.08 (Perl, already installed on Ubuntu). The
[dashboard workflow](.github/workflows/readme-dashboard.yml) runs lightweight
Ubuntu checks only. It reads existing reports, never dispatches native builds or
municipal calls, and atomically updates SVG/JSON on the data-only
`dashboard-assets` branch, not protected `main`. There are no third-party stats
services, new credentials or paid services. Refresh runs have bounded timeouts;
no runners are started for individual issue events.

## Current capabilities

CameraX original-byte capture, SHA-256, EXIF metadata, manual corrections, optional geocoder suggestions, regional online address files with a verified cache ([address lookup](docs/address-lookup.md)), encrypted reporter settings, local Room ledger and digest-bound manual review. The captured municipal 106 subject catalog ships as a checksummed offline asset with local-category mapping ([taxonomy parity](docs/MUNICIPAL_TAXONOMY.md)). Public tag/vehicle-registry status is shown independently of Save/Send. Production submission code exists behind explicit approval and staging safeguards; manual dispatch workflows can file approved encrypted-package reports under their distinct [submission gates](ARCHITECTURE.md#ci-and-external-effects). Regular CI files no live case. No municipal secrets or cloud photo recognition are bundled. The offline encrypted-package demo uses generated synthetic data and an in-memory sink, never the network.

## Build and tests

Java 17 and Android SDK 37 (compile/target SDK; minSdk 26). The checked-in wrapper properties select Gradle
8.13 and verify its distribution checksum. The preparation script separately
bootstraps a checksum-verified wrapper JAR from Gradle 8.11.1; that does not
select the Gradle runtime version. Accept Android SDK terms before installing
its packages.

```sh
sh scripts/prepare_wrapper.sh
sh gradlew --no-daemon lintDebug testDebugUnitTest assembleDebug
sh gradlew --no-daemon connectedDebugAndroidTest
python3 scripts/check_repository.py
```

CI builds, lints and runs synthetic unit/emulator tests. Check the current run before claiming success. Debug APKs are test artifacts, not signed production releases. Physical camera, device authentication and target-device behavior still need validation.

Every workflow ends with a `Run summary` job that writes a summary to the top of the run page: which jobs ran, their result and duration, what was skipped and why, the commits and files the run changed, and which checks cover those changes (`.github/ci-coverage-map.json` declares the coverage; files matching no mapping are flagged). The script is `scripts/ci/run_summary.py`.

## Milestones

| Stage | Goal |
| --- | --- |
| M0 | Synthetic transport diagnostic, no configured live endpoint |
| M1 | Capture, encrypted settings, ledger and manual review |
| M2 | On-device recognition with uncertainty and manual correction |
| M3 | Vehicle registry checks and mismatch stops |
| M4 | Hebrew text and approval-digest parity |
| M5 | Approved submission, receipt and uncertain-state reconciliation |
| M6 | Optional separate plate-masked social export |

See the [runtime architecture and diagrams](ARCHITECTURE.md), [design](docs/DESIGN.md), [preview status](M1_STATUS.md), [taxonomy parity](docs/MUNICIPAL_TAXONOMY.md), [security](SECURITY.md), [contributing](CONTRIBUTING.md) and [release checklist](docs/RELEASE_CHECKLIST.md).

## Safety

Never commit private evidence, reporter profiles, keys or tokens. Prefer synthetic fixtures. The owner-selected public plate 1912929 is a documented recorded registry fixture without owner fields; it is not a live-check claim. Local review is not a submission or permission to post. Edits invalidate review. Original hash and stable ID guard against duplicates. Uncertain writes must not be retried automatically. Photos remain local for recognition. No municipal credentials belong in public code or APKs. The pinned municipal endpoint is public configuration, not authorization to file.

## Offline recognition preview

Plate recognition offers plate candidates, with manual fallback and required review. The default engine is bundled Google ML Kit (it measured clearly better on real photos, #210); it sends API usage/performance metrics to Google, while photos and plate results stay on-device. On-device-only Tesseract is a Settings-only alternative. See [OCR limits, model provenance and licensing](docs/OFFLINE_OCR.md). This does not complete field validation or grant permission for live reporting.

### Emulator health and display cadence

The separate [API29 retained-heap diagnostic](docs/API29_MEMORY_DIAGNOSIS.md) compares the full suite to isolated classes, with optional synthetic-only heap snapshots. It is diagnostic evidence, not a memory fix or replacement for the normal matrix.
Android/display CI uses a [bounded pinned-plugin preflight](docs/GRADLE_PLUGIN_RESOLUTION.md) before the original build/test commands. Only the exact KSP-resolution failure can retry before tasks start; app tests never retry.

UI CI checks stable boot, focused window and active process ANR/crash state before
starting tests. One bounded reboot is allowed before tests; persistent failure
stops the job and preserves preflight diagnostics. App tests are never retried or
weakened by this gate. A healthy preflight is not proof that the device cannot
fail later in a test run.

The display workflow runs normal-font foldable and compact 200% profiles for
all main source, debug source, root build inputs, resources, strings, instrumentation and workflow changes. Guard tests
pin the current path filter; it is not blanket coverage of every possible UI
change. Weekly/manual runs also exist. Normal font is the demo default;
compact 200% is an accessibility stress check. See the workflow for exact globs.

### Dependency-cache entry lifecycle (#708)
An exact-key cache hit skips publication. A workflow-task edit alone cannot
refresh an existing entry. When dependency graph coverage expands, review an
intentional cache key-version change; never broaden restore prefixes. The cap
remains 768 MiB, modules-2 only, with symlink refusal and strict bridge verification.

Offline HIGH-first security hardening and its remaining acceptance gates are tracked in
[the scoped batch map](docs/plans/HIGH_SECURITY_HARDENING_2026_11_21.md).
These regressions do not activate any filing route or close broader live-proof work.

The [twenty-issue regression hardening scope](docs/plans/TWENTY_REGRESSION_HARDENING.md)
records the next fixes/tests and the device, accessibility and coverage acceptance
that remains unverified. It changes no live filing or activation setting.

For the guarded organization execution mirror and its activation boundaries, see
[Organization submission execution](docs/ORG_SUBMISSION_EXECUTION.md).
