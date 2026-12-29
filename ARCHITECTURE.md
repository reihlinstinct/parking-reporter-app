# Architecture

Development preview, not a production-readiness claim. This is the current Android runtime map, checked against source on 2026-11-16; the CI route list and the active Room schema were rechecked on 2026-12-28. Implementation status must be rechecked when code changes. The [design notes](docs/DESIGN.md), [preview status](M1_STATUS.md) and [live-test gates](trial/README.md) add detail.

Solid arrows below describe active paths. Dashed arrows describe inactive or proposed work, not hidden runtime transport. No diagram authorizes a live municipal case.

## Active Android runtime

```mermaid
flowchart TB
    person["Reporter"]
    entry["MainActivity and entry intents<br/>launcher, share, tile, assistant"]
    shell["AppShell<br/>navigation and flow wiring"]
    capture["CameraX capture or gallery import<br/>preserve original bytes and SHA-256"]
    review["ReviewScreen and ReviewDraft<br/>editable fields, validation, digest-bound review"]
    ocr["On-device OCR<br/>ML Kit default; Tesseract optional"]
    facts["RegistryStatus and RegistryLookup<br/>independent bounded read-only lookups"]
    templates["TemplateSession<br/>editable description from verified facts"]
    topics["CityTopicRepository<br/>bundled catalog and last-good cache"]
    address["StreetDirectory and address suggestions<br/>confirmed street and house or intersection"]
    photo["OutgoingEvidence<br/>previewed JPEG derivative without EXIF"]
    room[("Active Room ledger<br/>report-ledger.db<br/>no application-layer encryption")]
    settings[("SecureSettings<br/>Keystore-encrypted reporter and API settings")]
    coordinator["SubmissionCoordinator<br/>validates exact draft and evidence"]
    state["SubmissionStateMachine<br/>durable checkpoints and uncertain outcomes"]
    journal[("FileSubmissionStateStore<br/>submission journal")]
    client["OkHttpMunicipalClient<br/>pinned endpoint; no automatic retry"]
    city{{"Municipal 106 API"}}
    registry{{"Public vehicle and disability registries"}}
    geocoder{{"Device geocoder provider<br/>optional disclosed lookup"}}
    person --> entry --> shell
    shell --> capture --> review
    shell --> room
    shell --> settings
    review --> ocr
    review --> facts --> registry
    facts --> templates --> review
    shell --> topics
    review --> address
    address --> geocoder
    review --> photo
    review -->|"Send callback through AppShell"| coordinator
    settings --> coordinator
    address --> coordinator
    photo --> coordinator
    coordinator --> state
    state --> journal
    state --> client --> city
```

The drawing groups responsibilities, not every function call. `AppShell` owns capture/review navigation, Room reads/writes and the callback that constructs `SubmissionCoordinator`. `ReviewDraft` is a data model, not a persistence service. Additional camera/gallery photos are bound to the current draft, previewed in review and stored with revision-checked ownership in Room. `submitReport` refuses any nonempty secondary-photo set before network activity; this local multi-photo path does not establish multi-photo municipal delivery. See [native multi-photo scope](docs/NATIVE_MULTI_PHOTO.md). Street-directory resolution is local; only the separate optional geocoder suggestion path contacts its provider.

- **Evidence and review:** originals stay separate from the previewed outgoing derivative. Corrections do not overwrite original metadata. Sending requires valid fields and a matching original hash and outgoing preview. Editing invalidates the reviewed content digest.
- **Storage:** `AppShell` opens `ReportDatabase` directly. Report content in this active Room ledger is not application-layer encrypted. Android sandbox/device encryption still apply. `SecureSettings` encryption does not encrypt the ledger. Original photos and submission-state files are separate stores; do not infer whole-app encryption from settings encryption.
- **Submission:** Send routes through the app's device-credential flow and current validation, then the coordinator and state machine. Municipal credentials are entered into encrypted settings, never bundled. The endpoint is public configuration, not authorization. Case creation and photo attachment are separate steps; a partial or uncertain write is not a safe automatic retry.
- **Registry and templates:** lookups do not gate Save/Send. Verified live results may supply editable description sentences through `TemplateSession`; failed, partial or cached results must not be turned into fresh negative findings. The private fallback cache is described in [registry cache](docs/REGISTRY_FALLBACK_CACHE.md).
- **Categories:** the city catalog and plate requirements are separate from suggestions. The current generic `StubCategorySuggester` is not a trained classifier. The separately documented experimental sidewalk model is optional and locally loaded.

### Source map

| Responsibility | Source |
| --- | --- |
| Entry and navigation | `MainActivity.kt`, `EntryIntents.kt`, `ReportTileService.kt`, `ui/AppShell.kt`, `assistant/` |
| Capture, import, metadata and outgoing preview | `capture/`, `evidence/GalleryImport.kt`, `evidence/EvidenceReader.kt`, `evidence/OutgoingEvidence.kt` |
| Review, template facts and category hints | `ui/ReviewScreen.kt`, `core/ReviewDraft.kt`, `core/TemplateSession.kt`, `core/CategorySuggester.kt` |
| Active local ledger and settings | `ledger/ReportDatabase.kt`, `security/SecureSettings.kt` |
| Topic/address services | `municipal/CityTopicRepository.kt`, `municipal/StreetDirectory.kt` |
| Public lookups | `ui/RegistryStatus.kt`, `registry/` |
| Submission and recovery state | `municipal/SubmissionCoordinator.kt`, `municipal/SubmissionStateMachine.kt`, `municipal/FileSubmissionStateStore.kt`, `municipal/MunicipalClient.kt` |

Paths in this table are relative to `app/src/main/java/io/github/reihlinstinct/reporter/`.

## Inactive and proposed paths

```mermaid
flowchart LR
    active[("Active Room schema 3 ledger")]
    encryption["Inactive field-encryption components<br/>key custody, codec, encrypted repository"]
    activation["Planned factory/lifecycle activation<br/>migration proof and review gates"]
    demo["Synthetic PRPKG2 diagnostic<br/>signed/encrypted packages"]
    receiver["Offline receiver reference<br/>in-process validation, no network"]
    future["Proposed deployed intake/receiver<br/>not the app's current Send path"]
    active -.-> activation
    encryption -.-> activation
    demo --> receiver
    receiver -.-> future
```

`EncryptedLedgerRepository` is explicitly inactive: production database activation and factory/lifecycle wiring are absent. It must not be drawn between today's UI and `ReportDatabase`. See [encryption design](docs/LEDGER_ENCRYPTION.md), [repository stage](docs/LEDGER_REPOSITORY_STAGE.md) and [rollout gates](docs/LEDGER_ENCRYPTION_ROLLOUT.md). The old [migration diagram](docs/LEDGER_MIGRATION_PHASES.md) is marked superseded and retained for history, not implementation guidance.

PRPKG2 packaging and the [offline receiver](docs/OFFLINE_RECEIVER.md) are separate synthetic/reference capabilities, not a deployed relay in front of the direct municipal client. The [intake protocol](docs/ENCRYPTED_INTAKE_PROTOCOL.md) remains a proposal. Nothing in this map activates either proposed path.

## CI and external effects

```mermaid
flowchart TB
    pr["Pull request or ordinary CI trigger"] --> normal["Repository checks, build/lint/unit tests<br/>synthetic emulator and display checks"]
    normal --> stub["Synthetic fixtures and mock transport<br/>no municipal case"]
    manual["Manual read-only workflow dispatch<br/>protected environment approval"] --> readonly["City login and catalog checks<br/>no case creation"]
    optin["Manual live E2E dispatch<br/>case-specific approval, staged secrets,<br/>digest and cross-run duplicate guards"] --> live["Real app UI in emulator<br/>one real municipal case"]
    live --> records["Encrypted evidence/run records<br/>uncertain outcomes require reconciliation"]
```

Ordinary CI does not stage a live case. Manual `workflow_dispatch` workflows differ in effect and gates and are not interchangeable. `city-readonly-checks.yml` reads catalog data. `case-readonly.yml` reads the owner's own current-day case records once through the city API, with no contact or filing call, behind an independent review of the executing source, the owner and first-attempt gate, the owner-operated VPN and a six-hour expiry, and uploads only encrypted evidence. The legacy `live-emulator-e2e` UI lane, the m0 submit phase and the trial-data rotation workflow were retired 2026-12-15 (owner decision); the m0 `login-only` diagnostic remains. Encrypted-package submission routes are separate:

- `submission-branch.yml` accepts one approved case from a `submission/` branch. Its source guard checks the owner account, first run attempt, exact current-main (or explicitly approved, review-gated) source, green source checks, an unexpired approval of at most six hours, and well-formed input hash pins before execution secrets. The pins are matched against package bytes after staging in the secret-bearing job.
- `approved-case-batch.yml` accepts one or more approved cases in one run from `main` or a dated `submission/stable-main-YYYYMMDD` filing branch. It is skipped unless `APPROVED_BATCH_ROUTE_ENABLED` equals `APPROVED_BATCH_V1`; its dispatch guard checks the owner account, first attempt, exact current head of the selected filing branch, required green checks, expiry and a well-formed encrypted input hash pin. The secret-bearing job matches that pin against the staged bytes and requires the reporting VPN before any municipal request. This does not assert the variable's current value or live VPN availability. The workflow display name and the worker docstring still say "main-only"; the ref guards define the supported branches.
- `ios-bridge-broker.yml` validates an iOS-produced approved package against the same pinned contract the Android lane enforces and files nothing. It is validate-only by design and stays off unless the repository variable `IOS_BRIDGE_BROKER_ENABLED` equals `VALIDATE_ONLY`; it requires the owner account, first run attempt, current `main` or a dated `submission/stable-main-YYYYMMDD` branch, an expiry of at most six hours and exact hash pins, and makes no municipal request, uses no municipal credential and connects no VPN.
- `supervised-api-trial.yml` and `two-car-ci.yml` are older fixed-incident routes, not general submission entry points. They use pinned activation data and expiry checks. Their dispatch boundaries differ from the two general routes and should not be treated as equivalent owner/source guards.

These submission workflows share the `live-emulator-e2e` concurrency group. `live-batch-hybrid.yml` is hard-disabled (`if: false`) and files nothing. See [submission branch](docs/SUBMISSION_BRANCH.md) and [live batch input](docs/LIVE_BATCH_INPUT.md). This description does not dispatch a workflow, grant filing authority, claim a recent passing run, or establish physical-device validation.

## Platform roadmap

Android first, then port the design and screens to iOS. There is no simultaneous shared-UI implementation implied here; the iOS bridge route above is a validate-only package check, not a shared UI and not an iOS filing path. Keep feature names, locale strings and entry contracts portable while separating report-flow logic from Compose UI.
