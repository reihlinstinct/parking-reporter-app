# Native batch intent contract, inactive first slice

`NativeBatchIntentSession` is a pure protocol model, not a transport or a production authorizer. Nothing calls it from AppShell, MainActivity or BatchWriteGate. It has no network, credentials, municipal effects, automatic resume or production switch.

## Binding and ordering

A session snapshots an ordered set of registrations: batch/report identity, reviewed digest, logical issue identity, original SHA-256 and ordered approved outgoing SHA-256 values. A length-prefixed UTF-8 encoding with a version domain gives each registration a digest. The protocol is not an approval source. A future caller must derive these fields from locally reviewed bytes and independently established owner authority, including conscious same-original reuse where required.

All registrations must be acknowledged before the first create intent. Every persistence request names the full registration, its digest, operation, photo sequence/hash, returned case IDs when known, and previous revision. The adapter must atomically compare the expected previous revision and durably save the exact request. It must acknowledge that exact request with a fresh revision. The model validates acknowledgment identity and ordering; it cannot prove that an arbitrary adapter actually persisted anything.

The shared encrypted journal remains the authority. A future adapter must reuse its create-only reservation, encrypted CAS, history checks and writer-fence rules. This model does not implement or replace them. Revision strings are currently restricted to Git blob SHA-1 tokens because that is the existing journal's acknowledgment format, not because SHA-1 authenticates a peer.

The create boundary includes the existing contact upsert and CreateCase sequence. Only a real returned receipt is passed to `created`. A lost result acknowledgment retains the receipt in memory and holds the whole session. Attachment requires the exact receipt pair, approved photo order/hash and acknowledged create result. A failed or uncertain municipal operation must call `uncertain` before anything else. A session never retries, resumes or skips a held operation. Recovery after process death requires a separate reviewed journal reader, not constructing a new session to replay writes.

## Integration still required

- A real encrypted-CAS adapter, with independently tested atomic acknowledgment and history reconciliation.
- Full batch registration from the real reviewed app records, including issue identity and all byte pins.
- A result channel carrying actual case IDs, replacing the present boolean-only gate callback for this purpose.
- Authority, expiry, source and route checks at each actual write boundary.
- Durable recovery with no replay after contact/create/attachment uncertainty.
- Native integration tests and normal independent review/CI before any production activation.

This slice does not choose local HTTP, a bound service or a hosted backend. It does not put repository credentials in the app. Existing production Send remains disabled.

## Local evidence

The two Kotlin files compile with the cached Kotlin 2.4.21 compiler and JDK17. All 14 focused JUnit4 tests pass. They cover all-reservations-first, later reservation conflict, mutation of approved data, wrong/stale/cross-report acknowledgments, lost intent/result acknowledgments, receipt retention, wrong case/hash/order, multi-photo result ordering, poisoned sessions and reentrant callbacks.

The Android Gradle unit-test task was attempted offline but could not resolve the uncached Android9.5.2 plugin. That is not an app build or full-suite pass. No device, pixel, live transport or municipal test was run. There are no UI changes in this slice.

## Receipt validity and cross-report uniqueness

This inactive contract deliberately accepts only canonical lowercase hyphenated UUIDs in both receipt fields. This is our fail-closed input policy, not a proven vendor-wide formatting requirement. CRM may be the all-zero UUID, the municipal placeholder observed in supported accepted receipts. WebCase must be a nonzero UUID. Reject malformed, whitespace-padded, uppercase and zero-WebCase values rather than silently normalize. A future adapter may explicitly normalize a trusted API result before invoking the contract, with its own tests.

No usable UUID may recur on a different report, whether in the same or the other slot. The zero CRM placeholder is excluded from uniqueness checks. Duplicate receipt refusal happens before persisting the second result or exposing it as accepted. The happy-path fixture uses distinct WebCase UUIDs for the two reports. New regression tests fail on v1 and pass on v2 (14 total tests).

## Portable focused test setup

Use any existing JDK17 or later, from your platform package manager or the official Eclipse Temurin/OpenJDK distribution. Set JAVA_HOME to that installation, not a path from the author's machine. The runner invokes JAVA_HOME/bin/java, or an explicit --java path, or java on PATH. It does not install anything or download artifacts.

Resolve these exact normal Maven coordinates into a Gradle files-2.1 cache using your approved build environment: org.jetbrains.kotlin:kotlin-compiler-embeddable:2.4.21; kotlin-stdlib:2.4.21; kotlin-script-runtime:2.4.21; kotlin-reflect:1.6.10 (the latter three use the same org.jetbrains.kotlin group); org.jetbrains.kotlinx:kotlinx-coroutines-core-jvm:1.8.0; org.jetbrains:annotations:13.0; junit:junit:4.13.2; org.hamcrest:hamcrest-core:1.3. No Android SDK or Android plugin is needed for this focused test.

From the repository root run `python3 scripts/test_native_intent_contract.py`. For a nondefault cache use `--cache /path/to/gradle/caches/modules-2/files-2.1`; use `--java /path/to/jdk/bin/java` if preferred. The runner uses a fresh temporary class directory and removes it afterward. Its success means only these exact two Kotlin files compiled and their focused tests passed, not that the app built. Ordinary Android CI remains required.

The portable runner is import-safe under unittest discovery. `python3 -m unittest discover -s scripts -p "test_native_intent*.py" -v` passes the import regression without JDK/compiler resolution or subprocess calls. The receipt reuse test explicitly covers both swapped-slot directions in addition to same-pair and same-slot reuse.
