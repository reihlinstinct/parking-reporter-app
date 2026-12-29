# Native wire v5 local inactive protocol preparation

Supersedes runtime-only v4a. No publication, UI, activation, credentials, remote write or municipal effect. Existing published PR923 NativeBatchIntentSession source is untouched. The new NativeWireIntentSession is an isolated explicitly incompatible follow-up model, derived from923053ea0b6, with its own required wire fields. It does not replace or reinterpret existing reviewedDigest.

## Implementation

- Required Registration.wireVersion=1 and 64-lowercase-hex wireDigest. No defaults; unknown/legacy versions and absent/invalid digest refuse.
- Registration digest domain native-wire-registration-v2 includes both new wire fields plus unchanged old reviewed digest, identity, original and ordered outgoing hashes.
- Runner validates all report bindings equal those durable registration commitments before port validation, journal reservations, login or municipal fake effects.
- Journal independently recomputes registration digest before any store access. Plaintext schema2 serializes wireVersion and wireDigest, ciphertext envelope byte2, AAD domain native-wire-intent-v2 authenticates issue identity plus new complete registration digest. A copied old digest with changed wire registration refuses before CAS.
- New path api-native-wire-intents-v2/<issue>.aesgcm isolates the incompatible version. No reader/migration/resume or legacy fallback exists. This is not safe activation by itself: old namespace/history reconciliation remains an explicit integration blocker.
- v4a corrected per-phase wire projection retained: original upsert ContactIdInCRM is bound including absence/presence and insertion order; returned-ID sentinel only for CreateCase nested contact. Token dynamic both stages. Existing PythonJson encoder used. Full byte-order contact/upsert/CreateCase compatibility had independent owner source qualification, not HTTP capture.

## Actual execution

Local Kotlin2.0.21/JVM11 compile, JUnit46/46PASS:17 ported exact923 session regressions,15 adapter/journal,10 wire mapping/seam tests,4 durable version/binding tests. Runtime boundary compiles against unchanged real MunicipalClient interface excerpt, not full OkHttp implementation. Owner previously independently compiled v4a against actual MunicipalClient/OkHttp+923 source42/42PASS; v5 requires its own fresh full-source qualification.

Durable tests decrypt actual AES-GCM plaintext and assert schema/version/wireDigest, require wrong wire-bound registration AAD to fail authentication, reject copied stale request digest before any store write, reject unknown version, and reject later-report wire mismatch before any first-report reservation or port validation.

Mutation control: remove wireDigest from registration digest input and3 durable tests fail, including actual GCM wrong-AAD acceptance and stale-request acceptance. Restored46PASS. Earlier v4a mapping mutation and initial unbound seam logs are historical, not current full v5 qualification.

## Boundaries remaining

The expected commitment must originate from a future UI review of the exact frozen wire snapshot. Programmatic digest construction is not human approval. Existing draft/photo acceptance unchanged. No actual UI reviewed snapshot or production caller exists.

No decoder, restart recovery, production history integration or legacy namespace reconciliation. No authenticated remote CAS, race proof, external-writer transaction, device/Android build, network or municipal test. Preserve exclusive writer ownership. Do not activate the new namespace without old-state reconciliation and exact-head independent review.

## Owner handoff

Independently inspect the new isolated session fork versus923, validate full MunicipalClient compile and run all tests, assess required namespace/history refusal before any later activation. Publish only through ordinary signed PR/review route when qualified. No claim that local green tests clear whole923 or authorize effects.

## Repository integration evidence

This independent inactive follow-up is derived from PR923 head053ea0b6 but does not edit or require the old NativeBatchIntentSession. Normal PR target is main. The fork is explicitly incompatible and remains unreferenced by production callers.

Independent full MunicipalClient, OkHttp, PythonJson and core source compile under Kotlin2.4.21/JDK17 passed46 tests. Added independent ciphertext-bitflip authentication regression raises the total to47 passed. Source projection is reviewed, not an HTTP capture or canonical cross-language parity claim. Existing JSONObject.toMap shadow warning remains.

Portable focused runner: `python3 scripts/test_native_wire_contract.py` with JAVA_HOME pointing to JDK17+ and exact artifacts already resolved in the normal Gradle cache. It downloads nothing and is import-safe. Ordinary Android CI compiles these test sources in the app and remains required before merge. README change is not needed for an inactive internal protocol; this document records scope and limits. No activation, legacy replay protection, recovery or human approval is implied.
