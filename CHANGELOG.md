# Changelog

All notable changes to this project are documented here. The format follows Keep a Changelog and the project uses Semantic Versioning: bug fixes bump PATCH, backward-compatible features bump MINOR, and breaking changes bump MAJOR.

Every release gets a `v<version>` git tag, a matching entry here, and release notes in Hebrew and English. Every bug fix ships with a regression test.

## [Unreleased]

## [0.64.0] - 2026-12-27

### Features

- feat(core): description-language provenance and whole-text ownership (7532a5f)

### Fixes

- fix(batch): distinguish read-only bridge failure phases (0d7738b)
- fix(ci): distinguish rendering test limits from reviewer independence (3dcaede)
- fix: separate approved submission execution from development source (28913ef)
- fix(privacy): vendor inactive scanner with separate source digests (#1072) (aa07e24)
- fix: preserve fixed diagnostic for invalid preflight encoding (dff4fcf)
- fix(a11y): name photo removal buttons by displayed position (5dd3d9a)
- fix(review): distinguish address data unavailable from no unique match (refs #661) (121539e)
- fix(readonly): classify response-read interruptions as transport (refs #597) (4add2cd)
- fix(privacy): vendor inactive scanner and independent source pins (0e95bb5)
- fix(ci): preserve digest retries on diagnostic stream errors (84084b5)
- fix(ci): paginate check runs in the batch source guard (49d941e)
- fix(batch): strict plate forms and per-path attribution in history guard (e4d460a)
- fix(batch): align photo dedup with the photo+plate guard identity (afa35ee)
- fix(photo): apply EXIF orientation before the bridge compression (72e893a)
- fix: never call fact-blanked frozen text engine-owned (#779 re-review) (c8093ab)
- fix: catalog-sourced codes, safe edit/recovery stamping, blank guard (#779 review) (bc017a0)

### Other changes

- Merge main into release/v0.63.1 (3b96c0d)
- Merge pull request #1073 from reihlinstinct/fix/v2-explicit-photo-optional-policy (a41ac17)
- Merge pull request #1088 from reihlinstinct/fix/launcher-vector-separators (9ffb401)
- Merge pull request #1147 from reihlinstinct/fix/android-issue-1127 (b37f350)
- Merge pull request #1154 from reihlinstinct/fix/review-rendering-scope-note (eafa051)
- Merge pull request #1155 from reihlinstinct/fix/1121-class-only-orphan-sweep (a76131f)
- Merge pull request #1157 from reihlinstinct/fix/case-readonly-ref-permitted-ancestor-guard (0eedb5b)
- Case-readonly: derive protected paths from the reader imports (f7aefb6)
- Case-readonly: run on the refs the environment permits, bind an unchanged reader (0d9961f)
- Merge pull request #1158 from reihlinstinct/docs/source-guard-wait-cap-180 (b41f283)
- Merge pull request #1041 from reihlinstinct/fix/batch-bridge-phase-987 (9fe6de6)
- docs: align source-guard wait cap and scope with implementation (refs #724) (20329b4)
- Log startup orphan sweep failures without exception details (3523989)
- Merge pull request #1070 from reihlinstinct/fix/review-gate-provenance-revocation (12fca6d)
- Merge pull request #1152 from reihlinstinct/fix/city-read-filing-pin-20261226 (4a7f4ef)
- Check the reviewed filing-head city probe under the main gate (c14769c)
- Merge pull request #1144 from reihlinstinct/feat/shortcut-private-candidate-intake (4988098)
- Sync main and retain both offline CI suites (ad669b7)
- Merge pull request #1149 from reihlinstinct/fix/android-issue-1124 (d15bed1)
- Merge pull request #1148 from reihlinstinct/fix/android-issue-1126 (6141159)
- Merge pull request #1150 from reihlinstinct/fix/android-issue-1122 (41548b2)
- Merge pull request #1146 from reihlinstinct/fix/android-issue-1132 (7391483)
- Keep wrapper pin enforcement and test download cleanup in CI (1e78753)
-  (4f803b8)
-  (a1f5ede)
-  (f2a5a22)
- Document vendored privacy scanner provenance and limits (0fab920)
- Pin isolation test inventory and source ref clauses (5bb1291)
- Merge pull request #1143 from reihlinstinct/fix/batch-case-number-list (6d34c2b)
- Conform intake layout and enforce supported originals (86ea98b)
- Add inactive private queue for Shortcut photo candidates (74df36a)
- Preserve ordered private case lists for approved photo batches (91ac922)
- Merge pull request #1142 from reihlinstinct/fix/1139-direct-writer-claims (0421c0f)
- Reserve fallback originals on the fenced private ledger (7b67757)
- Merge pull request #1140 from reihlinstinct/fix/1139-shared-report-holds (37df039)
- Merge pull request #1141 from reihlinstinct/fix/refresh-city-catalog-20261225 (3a02da9)
- Refresh municipal subject baseline from verified December catalog (689c01f)
- Merge pull request #1138 from reihlinstinct/fix/1137-city-catalog-diagnostic (c45dbc4)
- Merge pull request #1136 from reihlinstinct/fix/1134-workflow-quota (f613ff4)
- Keep the unique-object byte budget for shared holds (a5d0911)
- Validate every shared hold path without double-counting blobs (8dbe709)
- Merge pull request #1135 from reihlinstinct/fix/1133-safe-git-push (2978ca2)
- Honor shared original holds across report admission paths (7966b4e)
- Keep dashboard isolation guard in the canonical form (4b4a62f)
- Classify city catalog failures without logging responses (06a3697)
- Coalesce dashboard refreshes and bound release label reads (2f146cf)
- Block credential-bearing branch pushes and keep Git diagnostics private (8066ad2)
- Merge pull request #1131 from reihlinstinct/fix/org-execution-isolation-recut (18f616c)
- docs: state that submission execution stays original-only (33eecf0)
- Qualify one-case CI recovery after confirmed non-intake (#1061) (fe0ca99)
- ci: run VPN login admission boundary tests in repository checks (#1081) (5c40337)
- Qualify defensive held-issue recovery offline (063cf93)
- test(ci): drop VPN admission from the unwired baseline now that it runs (cf8f60a)
- test(vpn-admission): cover valid-SHA mismatch refusal (refs #1052) (deec1aa)
- ci: run VPN login admission boundary tests in repository checks (refs #1052) (5ffe6f7)
- Add inactive issue successor storage verification and tests (#1087) (d7e50ff)
- Retry the pinned OCR model and wrapper downloads (#1125) (eec2959)
- Retry the pinned OCR model and wrapper downloads (4188232)
- Merge pull request #779 from reihlinstinct/feat/android-description-language-prep (c5eaf09)
- Merge pull request #1090 from dani1291/test/ci-script-coverage-1084 (5d54a51)
- Merge pull request #1120 from reihlinstinct/fix/1119-ledger-session-lifetime (8168627)
- Make the removal-boundary test a top-level case (#1120) (21d8b89)
- Keep the released original's delete inside the admitted region (#1119, #1120) (a92bc6f)
- Fix the ledger session review findings (#1119, #1120) (5466d28)
- Own the ledger database lifetime explicitly (#1119) (463005b)
- Merge pull request #1118: Close outgoing photo compressor resources explicitly (04d6ec7)
- Close outgoing photo compressor resources explicitly (6e1d67f)
- Merge pull request #1117: Run compressor orientation tests in hosted Python CI (56e2da8)
- Run compressor orientation tests in hosted Python CI (1aefeec)
- Merge pull request #1042: Apply EXIF orientation before photo compression (2e803a6)
- Merge pull request #1114: Diagnose invalid municipal response JSON (5782c4f)
- Merge pull request #1115: Document the Stable writer coordination proposal (7dc3e08)
- Document proposed Stable writer coordination (aa0964d)
- Diagnose malformed GitHub source reads during batch admission (5030964)
- Merge pull request #1112: Retry transient README dashboard API reads (24e73df)
- Retry transient dashboard reads and label API failures (6d6037c)
- Merge pull request #1110 from reihlinstinct/stable-staging-regression (0234609)
- test: guard evidence-reuse staging across worker versions (ca4e1d3)
- Merge pull request #1107 from reihlinstinct/test/topic-picker-bootstrap-1022 (4d024bb)
- Merge pull request #1108 from reihlinstinct/fix/offline-preflight-encoding-899 (6b5dd53)
- Merge pull request #1106 from reihlinstinct/test/mock-municipal-redirect-931 (6fc908c)
- Merge pull request #1105 from reihlinstinct/fix/he-language-guide-1103 (6c07d68)
- test: check visible phases of Android topic picker bootstrap (7da7572)
- test: verify mock redirect refusal and strict attachment lifetime (fa70a64)
- docs: clarify Android display-language choices (2a3d00e)
- Merge pull request #1104 from reihlinstinct/fix/history-refusal-diagnostics (fe7d3aa)
- Distinguish safe parking history refusal reasons (6ba8811)
- Merge pull request #1094: document Android display languages (f924584)
- Merge pull request #1076: use fictional case references in local municipal fixtures (9a451fa)
- Merge pull request #1062: document coordinator review finding records (34a3400)
- Merge pull request #1063: assert exact language refusal reasons (c3cdf45)
- Merge pull request #1082: settle draft-save test before retrying (549354f)
- Guard the synthetic draft-save retry at the timeout boundary (fbca6b8)
- Merge pull request #1102: approved issue create diagnostics (8ae0f1c)
- Diagnose approved issue create outcomes without exposing report data (8c2c8e8)
- Merge pull request #1075 from reihlinstinct/fix/retire-legacy-manual-trial-lanes (6a4b6c4)
- Merge branch 'main' into fix/retire-legacy-manual-trial-lanes (7a3d996)
- Merge pull request #1101 from reihlinstinct/test/full-flow-compose-v2-api30 (ee260f8)
- test(android): use the Compose v2 rule for synthetic full-flow tests (b9fc649)
- Merge pull request #1100 from reihlinstinct/docs/1099-approved-batch-route-wording (b8f082e)
- Merge branch 'main' into fix/retire-legacy-manual-trial-lanes (a3002f7)
- docs: clarify approved batch route names (0680cbe)
- Merge pull request #1098 from reihlinstinct/docs/architecture-current-2026-12-21 (bef2646)
- docs: retain weekly emulator caveats and clarify stale workflow wording (39fbdb8)
- docs: update Android architecture and preview status (15279a4)
- Merge pull request #1095 from reihlinstinct/fix/780-photo-remove-accessible-ordinal (2da0611)
- Merge pull request #1079 from reihlinstinct/fix/661-lookup-states (7f23faf)
- Merge pull request #1078 from reihlinstinct/fix/597-read-diagnostics (d636756)
- Preserve restored addresses across lookup availability changes (14499e2)
- Keep fixed-day TLS errors distinct from staging I/O (b870ebd)
- Merge pull request #1096 from reihlinstinct/ci/1089-test-only-qualification (1d6324d)
- ci: qualify the exact offline #1089 test ref (7450ead)
- docs(android): explain display languages in the Hebrew guides (9e4bbfe)
- ci: run the Python script wiring guard (9e896b8)
- test: detect unwired Python script suites (68642cc)
- Merge pull request #1089 from reihlinstinct/fix/issue-vehicle-categories (edc6562)
- Admit plated 1068/4418 reports on the approved issue route (74a9bc0)
- Merge pull request #1077: release waits for a bumped version tag (af6b250)
- Let a merged version bump wait for its tag without failing the release check (2434157)
- Normalize launcher vector coordinate separators (928ac9e)
- Add inactive successor storage verification and composed tests (7a36c60)
- Remove unused boolean wrapper from fixed-day reader (7740fad)
- Keep review address lookup single-flight across readiness changes (89d2b3c)
- Isolate address lookup state across data availability changes (6d012d6)
- Preserve a useful test failure when the draft record is missing (473b9fb)
- Keep crossing failure guidance specific to the active lookup (e71043e)
- Verify the persisted revision after the status wait (f842c08)
- Separate missing lookup and typed address no-match feedback (971d98b)
- Keep local staging I/O distinct from transport faults (5384930)
- test(review): poll the saved confirmation instead of runBlocking in waitUntil (refs #1034) (0d3e6eb)
- Prepare Android release candidates without writing main (44f4612)
- Use explicit fictional mock case references (e3dfda5)
- Remove retired submit controls from login-only trial (5b91d63)
- Retire the legacy manual trial filing lanes (b10a4c7)
- Harden vendored privacy coverage and checkout isolation (380528d)
- Require explicit topic policy for photo-free V2 preparation (ab4826e)
- Merge pull request #1069: Harden pre-intake issue recovery (e890e83)
- Reject invalid or dismissed native review evidence (a918e87)
- Exercise the exact transport pin in synthetic worker entrypoint tests (bb84fbc)
- Verify owner staging readback before emitting acknowledgment transport pins (67a8bc3)
- Prepare acknowledged reuse package with a preselected transport path (19a5ea5)
- Require exact archive transport lineage and ledger revision for reuse (abe38e9)
- Keep evidence reuse acknowledgments bound across package transport (d5879fc)
- Merge pull request #1067 from reihlinstinct/docs/nonvehicle-claims-preflight (db12faa)
- Document nonvehicle fields and live claims preflight (14fa133)
- Assert language refusal reasons in translation vectors (1a7e038)
- Record the coordinator review disposition boundary (fc4786d)
- Merge PR #1059: Record coarse metadata for approved batch digest failures (e7e3ddd)
- test(ci): keep digest and transient retry tests separate (70f22ef)
- chore(ci): report coarse metadata for batch digest failures (dfeff66)
- Merge pull request #1058 from reihlinstinct/fix/batch-source-check-pagination (9df1c25)
- Give offline source diagnostics realistic check-run IDs (a7a06bc)
- Validate check-run IDs on single-page responses too (28f0592)
- Merge pull request #1055 from reihlinstinct/fix/photo-plate-guard-history (3afbbbf)
- Require canonical archive evidence for completed streetlight claims (9abd6cb)
- Use the keyed issue reservation for verified legacy streetlight evidence (a9d2e70)
- Require positive history attribution before shared-photo admission (567ff40)
- Merge pull request #1053 from reihlinstinct/fix/compact-template-warning (12ab765)
- Explain how to edit a template description manually (bf076bd)
- test(photo): synthetic EXIF-orientation regression tests for the compressor (317ff5f)
- Merge current main into description-language provenance preparation (4b00f73)

### Fixes

- Identify the GitHub read that refused a malformed source response without printing its body or weakening batch admission (#1113).

## [0.63.0] - 2026-12-11

### Features

- feat(photos): stage reviewed multi-photo bytes for offline recovery (f36cd73)
- feat(history): search sent identifiers and copy exact city case number (bec8721)

### Fixes

- fix(submission): respect Unicode boundaries around displayed plates (eb07e8a)
- fix(submission): normalize regular plate text before required preflight (9226c57)
- fix(security): finish owned cleanup after malformed inventory (a6a2042)

### Other changes

- Merge pull request #937 from reihlinstinct/fix/808-cleanup-followup (12c6ea6)
- Merge pull request #788 from reihlinstinct/security/config-storage-784 (4f73037)
- Merge pull request #1051 from reihlinstinct/ci/review-disclaimer-context (6a95553)
- ci: handle colon-separated test execution explanations (fdbe45c)
- Merge pull request #1049 from reihlinstinct/ci/stable-city-probe-parity (33330ff)
- ci: distinguish test execution limits from review disclaimers (00555b7)
- ci: verify Stable city probe parity on the approved carrier (c1ba412)
- Merge pull request #1046 from reihlinstinct/feat/offline-reviewed-attachment-recovery (b12bb0b)
- test: initialize fresh-install directory for synthetic attachment restart (24b7b6a)
- Merge pull request #1044 from reihlinstinct/fix/approved-batch-plate-preflight (52fb373)
- Merge pull request #1045 from reihlinstinct/feat/local-history-search-copy (81a36b8)
- test(photos): keep synthetic restart out of instrumentation arguments (17c2d23)
- Merge pull request #1040 from reihlinstinct/deps/filelock-4.3.3 (f7b59de)
- build(deps): bump filelock to 4.3.3 (symlink security fix) (635e92a)
- Merge current qualified main into credential-safe preparation and cleanup (af794ce)
- Merge current qualified main into credential-safe preparation and cleanup (d82f0b6)
- Avoid plaintext prepared JSON and use keyed VPN cleanup tags (38613b1)

## [0.62.0] - 2026-12-09

### Features

- feat(issue): reviewed builder for the bound REUSED_PHOTO acknowledgment from the run's exact snapshot (#954) (f911f11)

### Fixes

- fix(issue): refuse a manifest without usable originals in the acknowledgment builder (9d32d82)
- fix(issue): deep-copy approvals in the acknowledgment builder; test that inputs are not mutated (32acfce)

### Other changes

- Merge pull request #1039 from reihlinstinct/submission/stable-main-20261209 (4a46bda)
- docs: note stable submission refresh (37cbea1)
- Merge pull request #993 from reihlinstinct/docs/stabilization-20261203 (b96dbba)
- docs: use repository-relative script paths; mark the saved-route gate owner/path as unconfirmed (review 6258939317) (5109ab2)
- Merge pull request #984 from reihlinstinct/feat/954-reused-photo-ack-builder (50813dc)
- docs: stabilization plan from the 2026-12-03 filing incident (c0024c4)

## [0.61.1] - 2026-12-08

### Fixes

- fix(ci): the task-graph dry run also goes through the retry helper (6cf4071)
- fix(ci): api-bridge compile uses the offline-first retry helper (45f3d4e)
- fix(batch): compile offline from the restored cache first, then online with retries (62fed3e)
- fix(batch): submit job restores the exact dependency cache instead of a cold resolve (4a378f5)
- fix(batch): release route uses its own source guard in the submit path (ef29f1d)

### Other changes

- Merge pull request #1038 from reihlinstinct/ci/weekly-37-nonblocking (e92066d)
- ci: make the experimental API 37.0 weekly probe non-blocking (48f9413)
- Merge pull request #1036 from reihlinstinct/test/932-screenshot-inventory (264c399)
- Merge pull request #1035 from reihlinstinct/ci/helper-remaining-gradle (9f0f019)
- test(docs): inventory all ten synthetic review screenshots (5539932)
- ci: route the remaining online bridge gradle calls through the retry helper (9c042db)
- Merge pull request #1031 from reihlinstinct/fix/api-bridge-compile-retry (173dab1)
- Merge pull request #1033 from reihlinstinct/fix/review-recreation-flake (bca6f0e)
- test: use waitUntil for the save retry instead of a sleep loop (96e81ae)
- test: wait for idle before reading the busy/failed status (61db145)
- test: ReviewRecreationTest retries save only on the busy refusal and names the visible status on failure (feb327a)
- test(ci): bridge integrity tripwire accepts the strict flag inside the retry helper (a7ef65a)
- test(ci): kotlin plugin marker test follows the strict flag into the retry helper (c507cdb)
- Merge pull request #1030 from reihlinstinct/ci/codeql-on-push-main (cb13fcf)
- ci(codeql): also run on every push to main (589ef3a)
- Merge pull request #1029 from reihlinstinct/fix/batch-bridge-dependency-cache (0820cbf)
- Merge pull request #1028 from reihlinstinct/fix/release-route-source-guard (22f3cac)
- Merge pull request #1025 from reihl-tab/warm-budget-996 (1206e36)
- Enforce explicit warm-step budget in warm_gradle_plugins (76abf61)
- test(ci): assert the warm step worst-case time budget (#1018) (4cb0c3c)
- docs(gradle): describe the Central mirror as GCS-hosted, not official (#1017) (3a078a6)
- ci: pin wrapper-validation to the peeled v4.4.3 commit (#1016) (190ef08)
- test(batch): rename the admission diagnostics test class for all-phase coverage (#1019) (792e6ec)
- test(batch): pin abort-signal propagation and temp cleanup in the ad hoc builder (#1015) (f1b2427)
- test(android): tighten fresh-empty request-text oracle and clarify visibility checks (#1020) (0b29539)

## [0.61.0] - 2026-12-04

### Features

- feat(readonly): optional bounded history window for own-case read (GET only), refs #1009 (32436ec)
- feat(parking): ad-hoc batch builder for mixed category submissions (#998) (36405a1)
- feat(fetch): bounded retry on transient fetch failures (#993 item 4) (e2a3245)
- feat(fetch): distinct fetch-reason tokens (#993 item 3) (76bff19)
- feat(batch): canonical ad-hoc batch builder (#993 item 2) (06b3627)
- feat(submission): frozen green submission branch as filing lane (32f4de8)
- feat(submission): owner-approved claim release route (RELEASE_HELD_CLAIM) (ad098be)

### Fixes

- fix(batch): refuse outgoing photos over the bridge size, side and pixel limits at build time; add compress helper (acb45a0)
- fix(ci): route the review gate through GraphQL check runs (#1001) (f8f6a68)
- fix(review-gate): import time for the rate-limit backoff, with retry tests (5423e9d)
- fix(review-gate): guard backward pagination with hasPreviousPage (0c54efb)
- fix(adhoc-batch): stage output and atomically rename so hard links cannot truncate inputs (028b3e3)
- fix(review-gate): sweep via GraphQL to stop exhausting the REST rate limit (7377065)
- fix: pin builder inputs to regular files under base (e479106)
- fix(saved-route): paginate check-run reads (#993 item 1) (b969298)
- fix(submission): late-bind the guard pin so the frozen-clock tests patch it (6be9181)
- fix: compile Compose 1.13 against Android API 37.1 (fafa12f)

### Other changes

- Merge pull request #1012 from reihlinstinct/fix/test-summary-cleanup (0f0f39a)
- test_summary: drop vestigial class= branch (Gemini low note on #1012) (b9d8289)
- test_summary: close log handles explicitly and drop unused started binding (fixes #775) (ee31d58)
- Merge pull request #1010 from reihlinstinct/feat/case-history-read (9444797)
- docs+test(readonly): no upper-bound contract; future records dropped locally; result adds only 'from' (review 6175546093) (07fd6d5)
- Merge pull request #1006 from reihlinstinct/fix/ksp-central-mirror (f7f1194)
- Merge pull request #1007 from reihlinstinct/fix/outgoing-photo-bridge-limits (cbdd41c)
- Merge pull request #1005 from reihlinstinct/feat/claims-release-tests (9039a25)
- test(batch): synthetic preflight fixtures use the photo_check hook (581039e)
- build: mirror KSP in both scopes, jitpack-exclusive tesseract, probe mirror (673d076)
- Merge pull request #1000 from reihlinstinct/feat/fetch-bounded-retry (a00f933)
- build: route general plugin resolution through the Central mirror too (7f9c61f)
- build: resolve Central artifacts through Google-hosted mirror first (a6a5168)
- Merge pull request #999 from reihlinstinct/feat/fetch-reason-tokens (2fbcaf9)
- Merge pull request #884 from reihlinstinct/dependabot/gradle/androidx.compose-compose-bom-2026.11.01 (96de322)
- test(claims): owner-approved claim release path coverage (plan 993 item 5) (8316230)
- test(review-gate): adapt decision-writer tests to the snapshot flow; head check before lazy reads (fd27ab9)
- test(review-gate): move GraphQL sweep into canonical source and adapt update tests (a82e46c)
- Merge pull request #997 from reihlinstinct/fix/saved-route-check-run-pagination (c6c4e40)
- Merge remote-tracking branch 'origin/main' into bump-884 (80e1842)
- Merge pull request #983 from reihlinstinct/test/issue-979-entrypoint-sys-path (f96ae1a)
- Merge pull request #972 from reihlinstinct/ci/ksp-warm-backoff (0486a6a)
- Merge pull request #985 from reihlinstinct/review-gate-log-403-endpoint (f4014b0)
- Merge current main into compose-bom 2026.11.01 update; keep both changelog sections (62463e2)
- Merge pull request #994 from reihlinstinct/feat/claim-release-path (f2b70d0)
- Merge pull request #995 from reihlinstinct/fix/review-gate-trigger (e2db6f3)
- ci(review-gate): migrate off pull_request_target to unprivileged ping + workflow_run (92ad35f)
- ci(review-gate): log the failing API endpoint and message on HTTP errors (a5cb333)
- ci: rerun emulator (29) after a single EntryPointsTest Compose timeout (f7ee85b)
- test(issue): put the repository root on the path so the entrypoint tests can patch trial.l2tp (#979) (6d7558b)
- Merge main into compose-bom 2026.11.01 update; pin test follows the BOM bump (c323de3)
- ci: back off longer on pinned KSP resolution failures (Maven Central 429) (3c1bc81)
- Merge current main into Compose BOM update (697d12b)
- build(deps): bump androidx.compose:compose-bom (997cfe0)

### Build
- Compile against Android API 37.1 for Compose BOM 2026.11.01. Runtime target/minimum remain API 37/26; device acceptance is checked separately.
## [0.60.1] - 2026-12-03

### Fixes

- fix: preserve safe batch failure phase and fetch status (#890) (5b3026a)

### Other changes

- Merge pull request #891 from reihlinstinct/preserve-batch-failure-phase (8850989)
- Merge pull request #986 from reihlinstinct/revert957 (d9885e1)
- Revert "Merge pull request #957 from reihlinstinct/feat/passport-derived-id-20261130" (6f87ccb)
- Merge main into closed batch failure phase: keep both the phase-based failure token and main's stage tokens (9ab4da7)
- Merge pull request #973 from reihlinstinct/bump-caller-pin-a8f80859 (6b95dda)
- ci: bump gemini-review caller pin to a8f808593101 (1eb4a71)
- Merge qualified main into closed batch diagnostics (2c67f13)
## [0.60.0] - 2026-12-01

### Features

- feat: passport ID v5, ASCII-only normalization, shared vectors, offline safeguard text (#958 #959 #960 #961) (229fad3)
- feat: passport ID review follow-ups (6418ab9)
- feat: passport ID scheme v4, first digit always 5 to 9 (15221c8)
- feat: passport ID scheme v3, first digit never 2 or 3 (81ed706)
- feat: passport ID scheme v2, 8 hash digits plus Israeli check digit (438a0d2)
- feat: derive passport-holder city ID from a hash of the passport number (d3ddc02)
- feat(review): prepare authenticated email evidence verifier without activation (7a1b16c)
- feat(issue): bind and submit complete multi-original nonvehicle evidence (d569b22)
- feat: add inactive native batch intent contract (#922) (de7ea01)
- feat: add inactive once-only bollard evidence followup core (78a2637)

### Fixes

- fix: move shared passport vectors to test resources (layout contract) (f153d0b)
- fix(ci): warm pinned plugins before snapshot APK build (fb295ed)
- fix(review): bind stable facts author identities and source base (766b5ef)
- fix(issue): authenticate every nested accepted archive evidence pair (2e1fef2)
- fix(issue): refuse cross-shape stable identity duplicates before effects (c7daa0b)
- fix(native): accept canonical CRM-only municipal receipts (053ea0b)
- fix(ci): stable release-independent dependency cache and bounded fallback (#816) (eea5fd9)

### Other changes

- Merge pull request #935 from reihlinstinct/feat/authenticated-review-import (d3a47f9)
- Merge pull request #934 from reihlinstinct/feat/multi-original-nonvehicle-issues (146c654)
- ci: retrigger after Maven Central 429 on pinned KSP resolution (7887e4d)
- Merge pull request #822 from reihlinstinct/infrastructure-evidence-core (4ef0a8d)
- Merge main into multi-original issues: fit multi-original execution to reserve-all-before-create batch flow (10c6f08)
- Merge main into branch; keep both test lists (a2705a5)
- Merge main into branch; keep both test lists (b8738bf)
- Merge pull request #918 from reihlinstinct/feat/mixed-issue-batch-20261126 (59a282c)
- Merge pull request #817 from reihlinstinct/fix/android-dependency-cache-identity (5503c04)
- Merge pull request #871 from reihlinstinct/feat/bounded-photo-append (7f83abf)
- Merge pull request #746 from reihlinstinct/test/shared-municipal-http (7c1f108)
- Merge pull request #923 from reihlinstinct/feat/native-batch-intent-contract (0d98d74)
- Merge pull request #938 from reihlinstinct/fix/snapshot-plugin-warm-preflight (13fbf56)
- Merge pull request #878 from reihlinstinct/dependabot/gradle/androidx.camera-camera-view-1.7.0 (f9f7088)
- Merge pull request #876 from reihlinstinct/dependabot/gradle/androidx.camera-camera-camera2-1.7.0 (e99f069)
- Merge pull request #967: relax review gate to any qualifying review (7ec2d12)
- ci: retrigger after transient KSP dependency resolution failure in display job (c21c013)
- ci(review-gate): pass the review statuses when any qualifying review exists (f985387)
- Merge pull request #957 from reihlinstinct/feat/passport-derived-id-20261130 (952a37e)
- docs: drop ID-shaped literal from passport note (privacy scan) (5c7de45)
- test(review): run import and decision adversarial suites in CI (0b0849d)
- test: compare request counters with Android-compatible JSON APIs (ec91422)
- Merge current main and adapt shared synthetic HTTP tests (4e1f2b3)
- Merge current main into release-stable dependency cache identity (4c1a0e0)
- PR918 follow-up: reservation residue test, vehicle Warning-boundary doc, unrelated-journal alias negative test (da5f38e)
- Support explicit same-original mixed issue batches with all-case reservation (cecd052)
- chore(deps): integrate current qualified main into CameraX PR878 (f01a26d)
- chore(deps): integrate current qualified main into CameraX PR876 (9194337)
- Merge qualified main preserving bounded append and private boundary checks (aac24cd)
- build(deps): bump androidx.camera:camera-view from 1.4.2 to 1.7.0 (4c55f1a)
- build(deps): bump androidx.camera:camera-camera2 from 1.4.2 to 1.7.0 (b47fcb1)
- Anchor actual-worker test imports to repository root (23207d2)
- Cover full bounded worker and real CAS provenance boundaries (0dc485e)
- Run bounded image tests in pinned dependency environment (f05512d)
- Add explicit bounded twenty-photo append continuation (1d79664)
- docs: separate simulator provenance from unverified case-read admission (96bedbe)
- test: cover documented queued-case receipt and exact attachment identifier pair (5671d81)
- test: isolate invalid success flags from unrelated missing-field failures (b770ca2)
- docs: describe shared HTTP contract coverage and native verification limits (0cb7c93)
- test: run bounded reader against shared HTTP success and failure cases in CI (a1679d1)
- test: exercise real Android transport and submission state over shared HTTP (7d85908)
- test: extend shared municipal server for bounded case reads and client faults (fb92fff)

## [0.59.0] - 2026-11-30

### Features

- feat(native): prepare inactive versioned wire intent journal (29b0ef8)

### Other changes

- Merge pull request #926 from reihlinstinct/feat/native-wire-durable-inactive (c798a29)
- Merge main into feat/native-wire-durable-inactive (d336300)
- Merge pull request #930 from reihlinstinct/review/qualified-review-and-reasoned-decision (5229124)
- ci: run the v2 decision-gate suite in hosted repository checks (92a9507)
- Merge pull request #946 from reihlinstinct/fix/batch-worker-stage-log (608561d)
- Merge pull request #945 from reihlinstinct/fix/diagnose-report-batch-reader (69daf86)
- test: locate the general-route call, not its definition, in the stage order check (97a091c)
- approved batch worker: label bridge and execute stages after the guard (48206f9)
- diagnose-batch-input: refuse unsupported package kinds, offer only issue and report kinds (2390a33)
- approved batch worker: log stage token and exception class on refusal (217c678)
- diagnose-batch-input: read general report batches with the report reader (466ac76)
- ci: separate qualified review from reasoned finding disposition (3e7e777)
- Merge pull request #928: recognize approved N9 native reviewer (cd8deaa)
- ci: recognize approved N9 native reviewer without weakening gate (70c1f82)
- Merge pull request #879 from reihlinstinct/dependabot/github_actions/actions/setup-java-6.3.0 (9bb160b)
- Merge pull request #874 from reihlinstinct/dependabot/pip/certifi-2026.11.20 (d1173d3)
- Merge qualified current main into dependency PR874 (1a5fec9)
- Merge current main into dependency PR874 qualification (36d0bbe)
- Merge current main into setup-java dependency update (459f3a4)
- build(deps): bump actions/setup-java from 6.2.0 to 6.3.0 (091b92f)
- build(deps): bump certifi from 2026.10.23 to 2026.11.20 (5bc3af7)

## [0.58.2] - 2026-11-26

### Fixes

- fix(metrics): diagnose API refusal without leaking response data (#912) (a15bc48)
- fix(ci): qualify exact historical public Git inventory fingerprint (a1ab5c4)
- fix(ci): revoke earlier disposition after malformed trusted record (3119708)

### Other changes

- Merge pull request #909: bind accepted archive and nested photo evidence (6dd973e)
- Merge pull request #881 from reihlinstinct/dependabot/gradle/com.android.application-9.5.2 (cc03ca2)
- Merge current main into dependency PR881 qualification (735bd0f)
- Merge pull request #880 from reihlinstinct/dependabot/github_actions/ossf/scorecard-action-2.6.0 (70faee2)
- Merge pull request #877 from reihlinstinct/dependabot/github_actions/github/codeql-action/upload-sarif-4.39.4 (8584e92)
- Merge pull request #790 from reihlinstinct/security/official-wrapper-validation (db6f9e9)
- Merge remote-tracking branch 'origin/main' into fix/main-reuse-archive-compat-20261126 (4f686ec)
- Merge pull request #905 from reihlinstinct/fix/main-exact-public-inventory-fingerprint (37cde32)
- Merge pull request #843 from reihlinstinct/fix-review-disposition-revocation (ab90028)
- Merge pull request #886 from reihlinstinct/prep/vpn-login-proof-boundary (649c217)
- Merge pull request #875 from reihlinstinct/dependabot/github_actions/github/codeql-action/init-4.39.4 (18ee28e)
- Merge pull request #882 from reihlinstinct/dependabot/github_actions/github/codeql-action/analyze-4.39.4 (c7e92f7)
- Bind accepted archive aliases and nested photo evidence on main (#908) (cd6b475)
- prep: isolate inactive VPN login diagnostic admission boundary (d106d47)
- build(deps): bump github/codeql-action/analyze from 4.39.3 to 4.39.4 (ca03e0f)
- build(deps): bump com.android.application from 9.5.1 to 9.5.2 (67fa7da)
- build(deps): bump ossf/scorecard-action from 2.5.0 to 2.6.0 (b6ef726)
- build(deps): bump github/codeql-action/upload-sarif (8eace32)
- build(deps): bump github/codeql-action/init from 4.39.3 to 4.39.4 (c7e38cd)
- Validate the tracked wrapper using official Gradle checksums (4f76c16)

## [0.58.1] - 2026-11-25

### Fixes

- fix(ci): run checksum-pinned Gitleaks CLI without licensed wrapper (#900) (6c9aa88)
- fix: contain preflight classpath errors and prove real builder admission (a023c79)
- fix(preflight): call shared production plate validation before packaging (1ff41a6)
- fix: bound read-only private-tree JSON recovery without replaying held issues (8b47e38)

### Other changes

- build(deps): bump androidx.appfunctions:appfunctions (#883) (e0a9202)
- build(deps): bump filelock from 4.2.10 to 4.2.12 (#873) (58b9f24)
- Merge pull request #888 from reihlinstinct/fix/shared-production-preflight (8fa0f6c)
- Merge pull request #887 from reihlinstinct/fix/reusable-own-case-read (eb6440f)
- refactor(readonly): reuse bounded own-day case reader (2f4d824)
- Merge pull request #869: bounded private-tree read recovery (6a94cbb)
- test: distinguish pre-create history refusal from later held effects (9948576)

## [0.58.0] - 2026-11-24

### Features

- feat: explicit journaled attachment-only continuation for accepted case (dc2666c)
- feat: add main-only read-only encrypted input diagnosis (651f890)
- feat: classify authenticated old claim slots without releasing logical holds (1d93d4c)
- feat: bind inactive CI issue admission to actual normalized report inputs (b3986d0)
- feat: additive durable logical issue reservations for native and CI (675eab3)
- feat: define plate-aware issue identity and nonparking reuse Warning policy (6631bd2)

### Fixes

- fix: retain encrypted attachment preparation phase diagnostics (0abbfe2)
- fix: load VPN module and retain acknowledged partial append evidence (6c5b601)
- fix: recheck expiry and route after durable append intent (d465b89)
- fix: bind read-only diagnosis to existing credential environment (37aaddc)
- fix: admit authenticated issue reuse and fetch complete relevant photo folders (8c2e4e6)
- fix: stage explicit shared nonparking issue evidence without vehicle-only grouping (19926b1)
- fix: preflight actual batch bridge once before per-issue reservations (fb22a38)
- fix: complete held reservation persistence barrier on retry (3436b18)
- fix: sync reservation root parent and expand identity regressions (31db4fe)
- fix: reject noncanonical municipal category identity aliases (698b280)
- fix(submission): fail closed on journal and contact uncertainty (#751) (8cd5cab)

### Other changes

- Merge pull request #867 from reihlinstinct/fix/append-preparation-diagnostics (1ab1bc9)
- Merge pull request #863 from reihlinstinct/feat/approved-late-photo-append (bf97056)
- Merge pull request #859 from reihlinstinct/fix/diagnostic-environment-scope (d4c7fbc)
- Merge pull request #845 from reihlinstinct/diagnose-bound-batch-input (1bf6050)
- Merge pull request #837 from reihlinstinct/report-ci-bound-issue-input (4c7acc9)
- merge: qualify guarded issue correction on reviewed current main (9db0610)
- Merge pull request #834 from reihlinstinct/integrate-reviewed-identity-core (5ecd4b3)
- Merge pull request #836 from reihlinstinct/review-finding-issue-gate (4c6e39f)
- test: restore process umask after actual worker entrypoint regression (f85a256)
- test: qualify actual worker entrypoint through shared staging batch protocol and receipts (3d521e6)
- docs: bound CI issue route custody history and activation requirements (32af3fb)
- ci: verify nonmaterial review findings against proposed-fix issues (01a32a8)
- Merge commit '3436b187be75c1cd86453e3798b4fa9369b9ca84' into report-ci-bound-issue-input (caa185a)
- test: authenticate uncertain issue holds and refuse changed stable identities (4c69aae)
- test: require all batch warnings settled before effects and run CI issue regressions (6ac7009)
- wip: persist and recompute historical issue key and stable-id bindings (610634d)
- wip: wire explicit CI issue package through existing guarded VPN batch worker (0bea1e8)
- merge: qualify reviewed identity core with durable journal main (ec635dc)
- wip: exercise real snapshot to fenced issue CAS controller end to end offline (1fe460a)
- wip: fence complete private tree identities around exact acknowledged issue writes (eb576ac)
- test: additive issue journal exact CAS and uncertainty poison (a19d789)
- wip: validate explicit versioned CI issue packages using exact photo checks (282a614)
- Merge pull request #815 from reihlinstinct/fix/journal-schema-751 (ece60d3)
- wip: bind CI controller and fail closed on incomplete history states (0719c13)
- wip: domain-separate existing CI custody and additive issue journal transport (5e6a4c7)
- wip: require photo object correlation and validate legacy ledger shape (2ce3b57)
- wip: correlate exact authenticated archive pairs and refuse unknown aliases (ee1cdc0)
- wip: correlate exact archive receipts with authenticated canonical claim slots (dbf97a5)
- wip: fail closed over immutable snapshot aliases pending exact correlation (52ab4d0)
- test: distinguish normalize rejection from canonical guard refusal (37825a4)

## [0.57.0] - 2026-11-23

### Features

- feat(batch): bind shared originals to distinct approved vehicle cases (e787d07)
- feat(capture): strip shows whether every photo has an outgoing preview (display state only, #754) (0d7885c)
- feat(capture): per-photo outgoing previews; reviewed set composes the existing draft binding (#754) (7818afc)
- feat(capture): ordered reviewed outgoing photo set bound to the draft photos (#754) (99d0cc7)
- feat(capture): add a camera shot to the same draft through the all-or-nothing photo claim (#754) (1a7422a)
- feat(docs): add automatically refreshed README dashboard (bce60fa)
- feat(capture): review-screen add and remove photos with multi-select, send refused for several photos (#754) (d3174a3)
- feat(capture): all-or-nothing multi-photo import planner with capacity and cleanup (#754) (dfdfa56)
- feat(capture): local limit of five photos per report including the primary (#754) (d5ebf1b)
- feat(capture): atomic cross-report secondary photo ownership table, schema 2 migration (#754) (ccc99c5)
- feat(capture): ordered secondary photo ownership in the draft model and codec (#754) (b2b1fd0)
- feat(submission): offline general batch package builder and end-to-end synthetic history check (1e1108e)
- feat(submission): general approved-report batch, category as data, multi-photo cases, one run (f8b4d0e)
- feat(submission): accept raw PNG originals in approved-report package, outgoing stays JPEG (5e6bb49)

### Fixes

- fix(batch): name repeated admission diagnostics without implying no effects (ad83129)
- fix(diagnostics): validate structured source refusal attributes at output (5cd6287)
- fix(batch): identify prebridge source and route refusals safely (5f8052e)
- fix(readonly): scope encrypted own-case lookup to Nov23 (90dcc73)
- fix(capture): make busy refusals visible and scope photo statuses (b92e380)
- fix(capture): bind photo operations to their launch draft (9e66a9d)
- fix(disclosure): refuse leading bidi controls without hiding stale lines (f7e1221)
- fix(i18n): correct French regional-address guidance (5796f5f)
- fix(ci): reject incomplete instrumentation runs (#774) (e6ab973)
- fix(ci): reject incomplete instrumentation runs (9699245)
- fix(capture): store whole-set photo positions in the claim ledger (#754) (312fef1)
- fix(metrics): enforce explicit publisher event allowlists (e24063c)
- fix(metrics): document and test exact data-publisher write boundary (49dbebe)
- fix(metrics): consume existing scheduled main coverage reports (bc5d710)
- fix(metrics): preserve cloc production scope and label baseline (57f7274)
- fix(address): qualify canonical regional lookup for verified alias (155aa34)
- fix(capture): literal shell.photos keys for the i18n use gate; correct the 5-photo cap test arithmetic (#754) (aee4e3d)
- fix(review): normalize leading invisible disclosure prefixes (b969d8e)
- fix(address): bind a documented street alias (8ae7b18)
- fix(submission): precise early source-guard refusal reasons and bounded pending-check wait (9cde421)

### Other changes

- Merge pull request #813 from reihlinstinct/docs/encrypted-submission-routes (632a3c2)
- docs: integrate qualified security main without wording changes (2cb7536)
- Merge pull request #787 from reihlinstinct/security/runtime-errors-783 (64be26c)
- docs: distinguish source review and staged byte verification (06b77c5)
- docs: correct local multi-photo scope and sender refusal boundary (63c6e8b)
- docs: distinguish encrypted submission routes and dispatch gates (944b00f)
- Integrate secret boundaries with qualified template-flow main (34a8b79)
- Merge pull request #802 from reihlinstinct/test/template-flow-continuity (68ec0c0)
- Integrate runtime secret boundaries with confinement main (82710ac)
- Integrate template flow test with qualified confinement main (c91d4a9)
- Merge pull request #806 from reihlinstinct/fix/646-main-confinement (05c986e)
- Integrate current main for confined review publications (75d9177)
- Merge pull request #803 from reihlinstinct/test/appshell-multiphoto (689c65e)
- Scroll the actual review Back control into view before tapping (8e8a20b)
- Use bidi-aware exact reopen labels and provider-owned fixture cleanup (c0a514b)
- Follow actual review exit confirmation before saved-record reopen (3a99469)
- Navigate to reports and reopen the exact owned saved row (ec581ac)
- Keep produceState receiver explicit inside Main context (cd6ce95)
- Confine review IO-return state publication to Main (#646) (6d7a630)
- Remove lifecycle-owned provider cache files and state picker coverage limit (9233d03)
- Give synthetic camera captures per-lifecycle bytes too (3141cd2)
- Remove nonexistent Compose assertion import from AppShell device driver (712f711)
- Merge branch 'main' of https://github.com/reihlinstinct/parking-reporter-app into test/template-flow-continuity (c34220a)
- Limit template continuity test claim to the actual language-switch flow (2ec67c3)
- Merge branch 'main' of https://github.com/reihlinstinct/parking-reporter-app into security/runtime-errors-783 (b53aced)
- Remove checkout release annotation rejected by repository guard (c141d61)
- Exercise actual AppShell same-case photo append through isolated device seams (c800205)
- Merge pull request #800 from reihlinstinct/feat/runtime-translation-core (7db049e)
- Test actual category template clear and language reopen continuity (a99875b)
- Add isolated runtime translation freshness and outgoing eligibility core (370f0c9)
- Merge reviewed batch diagnostics main into scanner hardening (114a4e4)
- Merge pull request #792 from reihlinstinct/fix/batch-prebridge-diagnostics (86c0e7c)
- Integrate reviewed shared-original main while retaining diagnostic tests (da9d0ed)
- Permit exact secret scanner policy files in repository layout (ed774cd)
- Assemble scanner regression fixtures at runtime and pin historical findings (9dcc460)
- Pin scanner and narrowly allow verified synthetic fixtures (ca86734)
- Merge pull request #793 from reihlinstinct/feat/shared-original-group (689987c)
- Merge pull request #782 from reihlinstinct/submission/readonly-nov23 (0c80286)
- Isolate authenticated remote reads from local repository configuration (f22d9be)
- Add blocking secret scan and synthetic runtime failure guards (6a69e60)
- Merge pull request #763 from reihlinstinct/feat/native-multi-photo (5b93b38)
- test(capture): record photo strip and status widget pixels on existing display profiles (ec1bba7)
- test(i18n): include real photo status policy consumer in catalog gate (8cf5454)
- Merge pull request #767 from reihlinstinct/fix/disclosure-leading-invisibles-20261122 (0c3d660)
- Merge pull request #762 from reihlinstinct/fix/submission-source-diagnostics (f7009cd)
- Merge pull request #772 from reihlinstinct/test/template750-entry-matrix-20261122 (386639d)
- test(e2e): answer primary-photo import consent before camera append (94407c8)
- Merge pull request #777 from reihlinstinct/fix/french-regional-address-copy-20261122 (47b394b)
- test: wait for regenerated description before reopened capture (8f9f281)
- test: capture visible template outcomes after consent (504be4b)
- Test fresh sidewalk template entry and draft reopen (196e622)
- test(e2e): only a successfully queried empty camera list may skip (e17cf2b)
- test(e2e): skip camera append when the emulator has no camera device (593d9e0)
- Merge pull request #761 from reihlinstinct:feat/approved-report-batch (f533b64)
- test(ci): finish successful diagnostic fixture output (e2889c3)
- test(e2e): pass completed-onboarding settings to AppShell in CameraAppendE2e (3cb5ef1)
- merge: main into approved-report-batch (7352699)
- test(e2e): grant CAMERA via UiAutomation shell instead of androidx.test:rules (1059da1)
- Merge pull request #765 from reihlinstinct/fix/verified-berlin-alias-20261122 (a966aaf)
- test(capture): CameraX camera-append e2e on the emulator camera, skipped when none (#754) (a0b7b79)
- Merge pull request #769 from reihlinstinct/feat/readme-dashboard (bb7a2c1)
- test(capture): host PhotoStripTest under ProvideStringsIfMissing (#754) (b6e5a26)
- test(capture): androidTest for the photo strip (cap, busy, add, camera, remove, preview state) (#754) (72ae137)
- Keep verified street aliases in bundled municipal data (45f5f30)
- test(scaffolding): match saveDraft by name, not by parameter rename (93d419c)
- test(ledger): fix androidTest return types and open the v1 upgrade test through the migration (#754) (e98e801)
- Close review 6011926972 follow-ups: receipt-preservation proof, builder atomicity (f35b24a)
- Wire source-diagnostics tests into CI and close review 6011917223 follow-ups (5ac0d79)
- Validate: local five-photos-per-report cap (user 2026-11-22) on every admission route (87664f5)
- merge: main 688518f9 into approved-report-batch (PNG-era conflict, refactored form kept) (b06d43c)
- ci(api-bridge): compile DraftPhotoSet and run the photo-set tests (a5e0583)
- test(submission): PNG outgoing refusal with consistent manifest, pin and archive (9f57fd3)

## [0.56.0] - 2026-11-22

### Features

- feat(capture): add inactive native multi-photo draft foundation (#759) (688518f)
- feat(submission): preserve PNG original identity in approved reports (#760) (df46b2a)
- feat(submission): general approved-report route, category as data, multiple photos (5d4ff43)
- feat: free read-only day reconciliation with encrypted evidence (8305f2a)
- feat(batch): add default-off main dispatch with immutable encrypted intake and legacy holds (f20a553)
- feat(batch): bind sequential cases to one authenticated production JVM session (a418be2)
- feat(batch): reserve all approved cases before one-run sequential writes (b364b53)

### Fixes

- fix(review): explain withheld automatic category descriptions (#752) (bb9386f)
- fix(submission): linear persistence via primary claim, mirror cheap validators, document orphan reservations (315dcc1)
- fix(plates): reject overlength input without changing vehicle identity (#748) (8945930)
- fix(read): make private cleanup independent of VPN teardown (3985f04)
- fix(read): enforce payload day and verified history response shape (3adf4f7)
- fix: close fixed-day read expiry gaps and clarify private evidence (e64c1ae)
- fix: expire fixed-day case read before any network on another day (66322dd)
- fix: cover bounded decoder failures and tighten offline source contracts (93b38c8)
- fix(batch): wire archive regressions and emit bounded refusal reasons (9ebd369)
- fix(review): decimal geometry tolerance CI wiring and snapshot race proof (57d5dac)
- fix(submission): minimize batch evidence and bound source status pages (d3eb23b)
- fix(proof): retain signer stderr and reject degenerate public geometry (#734) (3fea56d)
- fix(address): consume one bounded verified cache snapshot (#700 #734) (5aec5ca)
- fix(api): freeze plan and copy all journal adapter objects (#632) (2a83377)
- fix(spec): validate nested report in PRPKG2 header schema (#10) (5c357c5)
- fix(upgrade): reject failed or unrecognized signer evidence (#327) (403a014)
- fix(data): refuse malformed public rebuild coordinates (#674) (df82061)
- fix(address): validate public geometry and bound digest reads (#700) (c65bf80)
- fix(review): freeze hybrid effects and run stable signing regressions in CI (2dcea57)
- fix(signing-prep): reject linked ancestry before private material staging (#673) (1dfe1be)
- fix(upgrade-proof): reject additional runner results after successful footer (#334) (c1352b5)
- fix(history): validate each object size before aggregate or download (#725) (88038c9)
- fix(activation-check): refuse timezone-less clock before expiry evaluation (#629) (8e84cbf)
- fix(hybrid): isolate preflight input before any durable reservation (#598) (7b61ee1)
- fix(intake): validate complete staging inventory before writing any photo (#548) (7129dfb)
- fix(trial): freeze approved report across every adapter boundary (#630) (ecf2d0c)
- fix(trial): refuse huge GPS-only coordinates without conversion errors (#618) (a2bf3b5)
- fix(claim): refuse malformed CAS without degrading to create-only (#649) (c401b65)
- fix(journal): require exact immutable CAS revision before remote save (#558) (71eeb2d)
- fix(coverage): reject non-finite and out-of-range coverage floors (#44) (e57a7dc)
- fix(release-check): refuse invalid ELF versions before alignment claims (#84) (7c6c181)
- fix(picker): ignore blank normalized aliases in topic ranking (#105) (7a599f6)
- fix(review): expire private rotation state on clock regression (#358) (810b351)
- fix(diagnostics): scope short string redaction to exact echoes (#233) (98c3b09)
- fix(ci): restore exact Android dependencies for separate preview (51de340)
- fix(submission): address fallback pin by immutable annotated object SHA (ede0efe)
- fix(submission): retain an explicit reviewed known-good fallback pin (a0ba99c)
- fix(review): commit OCR completion on Android main dispatcher (ec6d79f)
- fix(history): retain receipt details when category lookup is unavailable (#503) (0a517ca)
- fix(ci): include Kotlin source root in display-risk triggers (#381) (8337006)
- fix(trial): require approved photo digest before submit path (#249) (11fdb2f)
- fix(diagnostics): distinguish contact upsert from case creation (#243) (7c44ecd)
- fix(address): explicit consent paragraphs and more-content cue (#716) (bea99de)
- fix(controller): preserve validated manifest across adapter preflight (#632) (b15f0a2)
- fix(snapshot): retain safe guest reasons and resolve SDK adb (#719) (74603c8)
- fix(intake): reject extra vehicle fields and state catalog limit (#715) (a0ebb0d)
- fix(batch): bind held reports to frozen trials and prove claim conflict (#722) (d3c15de)
- fix(intake): type huge manifest coordinate refusals (#714) (4157749)
- fix(source): integrate current main and require ancestor plus independent PASS for explicit source (92a744b)
- fix(batch): limit reporter identity inheritance and omit echoed diagnostic bodies (96a896c)
- fix(preview): warm pinned KSP plugins before the single APK build (refs #628) (b1febbf)
- fix(preview): keep launcher shortcuts in the preview app (refs #673) (02a130d)
- fix: target main preview builds and preserve debug manifest contract (a7d0e20)
- fix(submission): allow explicitly pinned fully green source commit (b63033e)
- fix(submission): preserve established red-white vehicle topic (#680) (7ae913e)

### Other changes

- Merge pull request #753 from reihlinstinct/feat/approved-report-route (b6de09b)
- Merge pull request #745 from reihlinstinct/fix/nov22-read-diagnostics (6cd7b9f)
- Distinguish absent response flags from refused results (57c3835)
- Classify read-only failures without exposing private error text (bcbc8ff)
- Merge pull request #743 from reihlinstinct/read/nov22-case-reconcile (5190699)
- Merge pull request #742 from reihlinstinct/test/controller-intake-contract (2bb9aa9)
- Merge pull request #741 from reihlinstinct/fix/history-archive-small-followups (6dac405)
- test: separate decoder recursion fault from Python depth differences (1eda561)
- test(api): prove intake and durable journal controller boundaries (30467d1)
- Merge pull request #737 from reihlinstinct/fix/source-evidence-followups (2aa4f7a)
- Merge pull request #736 from reihlinstinct/batch/four-offline-boundaries (6dfa2d1)
- Merge pull request #735 from reihlinstinct/docs/historical-bundle-boundary (e32722a)
- docs: scope four offline boundary slices and proof limits (c347ef0)
- test(hybrid): pin two-photo case isolation and clarify fixtures (#730) (16662dc)
- docs: subordinate historical bundle publication to private binding boundary (5f53209)
- Merge pull request #732 from reihlinstinct/docs/private-input-staging (0990e56)
- Merge pull request #731 from reihlinstinct/docs/trial-identifier-disclosure (ee056a8)
- Merge pull request #733 from reihlinstinct/batch/third-backlog-followups (905a3f1)
- docs: require private-binding implementation before real input staging (e26c5f3)
- docs: resolve historical pin-publication guidance conflict (#651) (e629a3d)
- Merge pull request #728 from reihlinstinct/batch/high-security-hardening (0dc3811)
- docs: record four genuine backlog slices and remaining acceptance (26cb326)
- docs: record staging approach approval, keep exact object unresolved (ab50f00)
- docs: record selected future-identifier privacy boundary (28cb997)
- docs: prepare offline private-input handoff acceptance (#560) (801e37d)
- docs: propose pending private-identifier disclosure boundary (#651) (f247f6a)
- merge main: retain both regression and HIGH security scope links (6b1e116)
- Merge pull request #727 from reihlinstinct/batch/twenty-regression-hardening (850b63d)
- test(privacy): replace mobile fixtures with reserved fictional numbers (60f7543)
- test(review): cover offline OCR decoys and pin diagnostic policy (108760d)
- test(passport): assert private input and masked display separately (3919e70)
- docs(security): record HIGH-first scope, tests and unfinished acceptance (36e2ec4)
- test(history): allow unrelated valid ledger reads in size refusal regression (9e6b54a)
- test(transport): forbid redirect replay of create and attachment writes (#153) (25de5eb)
- test(crypto): reject claim-journal substitution and specify key migration limits (#608) (d7a48d4)
- test(fencing): stop at every lost-guard boundary without later effects (#616) (9467048)
- Merge pull request #726 from reihlinstinct/fix/pinned-known-good-filing (d35fb05)
- test(safety): keep uncertain accepted create held without automatic release (#615) (a37529c)
- test(persistence): poison accepted-but-unacknowledged claim without replay (#609) (b607c4a)
- test(journal): keep CAS regression outside child-process fixture (10569ce)
- test(credentials): exclude every repository and data-key alias from bridge (#607) (8f63345)
- docs: map twenty regression slices to remaining acceptance (2bc878f)
- test(time): pin both Jerusalem overlap offsets and legacy-helper limits (#241) (e96b7cd)
- test(history): preserve receipt metadata across missing and corrupt drafts (#503) (fb2f0df)
- test(history): hide all accepted revisions without prefix matching (#498) (63996d9)
- test(settings): retain pre-scroll input and viewport evidence for API36 (#409) (be7d6d7)
- test(settings): settle IME before required-reason and save assertions (#400) (0997d38)
- test(settings): await actual edited phone before the second save (#363) (115d987)
- test(insets): extend keyboard-open review actions to double-font profile (#359) (86b92cd)
- test(plate): include eight-digit plates in both font and theme profiles (#391) (5cf820f)
- test(registry): prevent duplicate pending-line semantics on repeated snapshots (#397) (f125028)
- test(a11y): sample both vertical corner contours of tag vectors (#355) (8764550)
- test(a11y): prove picker selected state moves with one choice (#362) (aac7799)
- test(settings): hold passport deletion until confirmed authentication (#244) (d214205)
- test(settings): prove legacy identity cannot be repaired by blanking (#234) (9ba0704)
- perf(search): bound fuzzy distance memory and prove rank equivalence (#522) (d47916a)
- test(privacy): reject spaced OCR logging and decoy bounds (#240) (a52c884)
- Merge pull request #723 from reihlinstinct/batch/twenty-safety-address-followups (bc0dbc7)
- Merge pull request #721 from reihlinstinct/feat/one-run-batch-bridge (820e72b)
- merge main and document verified batch environment activation blocker (af4c3d8)
- merge main: retain1144 and OCR main-thread fix with strict vehicle schema (0f95d83)
- Merge pull request #682 from reihlinstinct/fix/green-submission-source (a9f65ee)
- test(registry): select explicit English through catalog metadata (5d5fa08)
- test(scale): exercise maximum API batch and 500 exact attachments (#522) (325552c)
- test(ci): exercise actual recovery path through runtime defaults (#388) (7d3a6c1)
- test(registry): require English inactive-record UI proof explicitly (#403) (480c73c)
- docs(process): require tracked and labelled rotation-class changes (#250) (1991cc6)
- test(evidence): prove layered cleanup across archive failures (#631) (60c4266)
- test(intake): exercise author boundary without final validation (#610) (bff4546)
- chore(ci): remove conflicting release annotations from exact checkout pin (#628) (6495320)
- test(adapter): enforce fixed read-only preflight operation sequence (#633) (1790828)
- test(snapshot): independently prove diagnostic read cap (#712) (3efa5ee)
- test(ci): pin cache cap and writer coverage (#708) (11a764f)
- Merge pull request #675 from reihlinstinct/build/side-by-side-preview (0f8ddbc)
- Merge pull request #720 from reihlinstinct/feat/one-run-approved-batch (ad276ad)
- merge main into preview: retain regional assets and persistent signing contracts (4043c4b)
- perf(batch): filter legacy media by approved byte object IDs before selective fetch (4329c4e)
- test(preview): run APK parser regression and require warm-up marker (f368bd9)
- test(preview): assert shortcut package and class in built APK (refs #673) (45919b0)
- build: add isolated arm64 preview installation fallback (89d0470)
- ci: validate approved green-source candidate against main (3ce42bb)

### Prepared regression hardening batch

- Scope short diagnostic scalar redaction without weakening explicit credential removal.
- Ignore empty normalized topic aliases and bound fuzzy-match memory.
- Expire private rotation state on a regressing clock; expand privacy, settings,
  history and accessibility regression cases.
- Reject malformed ELF versions and invalid coverage threshold values.
- Device/pixel/TalkBack and broad issue acceptance are not implied by these test
  additions. See [batch scope](docs/plans/TWENTY_REGRESSION_HARDENING.md).

## [0.55.0] - 2026-11-21

### Features

- feat: wire local polygon lookup and optional advanced address import (refs #700) (f67678d)
- feat: fetch only needed regional address data and retain offline verified cache (refs #700) (c5c9b68)
- feat: publish pinned CBS2022 regional files with complete outside-coverage accounting (refs #700) (ef4f694)
- feat: generate geographic address shards without hiding alias ambiguity (refs #700) (5ab4a15)
- feat: add verified regional address cache and local polygon routing (refs #700) (c37872d)

### Fixes

- fix(ci): recheck warm restore state after globally bounded ADB probes (f93392c)
- fix(ci): validate exact observed QEMU snapshot version marker (50dcb59)
- fix(address): keep all consent paragraphs reachable at large font scales (973c0b9)
- fix(address): pin published v1 and disclose regional lookup limits (8786e07)
- fix(intake): refuse huge integers and validate public address helpers (82a6ae8)
- fix(address): preserve coverage-edge ambiguity and local street suggestions (898fa10)
- fix(i18n): complete new address controls for French machine-draft locale (12e47d1)
- fix(address): retain existing home live-region imports after control extraction (5795b78)
- fix(address): satisfy dispatcher catalog and attribution integration gates (670cd2d)
- fix(address): align review privacy and failure text with regional lookup (363b5b3)
- fix(address): scope regional directories and render honest advanced controls (2d55ce5)
- fix(address): stage filtered assets through supported Gradle sources (e2ab460)
- fix(intake): validate consumed directory shape before derivation (#610) (cbc6400)

### Other changes

- Merge pull request #718 from reihlinstinct/feat/snapshot-restore-proof (850b838)
- ci: add one-job warm snapshot restore proof without cold fallback (ea1a230)
- Merge pull request #717 from reihlinstinct/fix/snapshot-qemu-version (f91a39e)
- Merge pull request #702 from reihlinstinct/batch/address-usability (a2e764d)
- merge: integrate reviewed main while preserving regional assets and golden vectors (f59db2b)
- Merge pull request #701 from reihlinstinct/batch/privacy-data-contracts (6af8d07)
- test(address): update approved consent snapshot and use catalog default (dfdec7d)
- test(address): scope duplicated consent copy assertion to the dialog (034874e)
- test(address): capture consent pixels and warm local suggestions off main thread (c7d70f3)
- test(address): compare production suggestion cache against prior state (b3eb67c)
- test: retain both address and approved-copy display coverage independent of order (d637838)
- Merge current main into regional address batch retaining privacy and signing gates (b07e366)
- Merge current main into privacy contract batch preserving vector resources (47b873d)
- test(address): require advanced-settings pixels on both display profiles (refs #700) (d3bf830)
- test(address): pin reviewed regional privacy and availability wording (fc74385)
- test(address): assert regional production and full-file test APK boundary (e1f76f8)
- test(address): capture readable advanced settings top and bottom (7aa73c3)
- test(address): pin CBS input and reproduce every regional shard (b25bd3a)
- test: keep optional address import behind advanced settings (refs #700) (df57b5d)
- test(prpkg2): bind published golden vectors to production codec (#10) (fc4f52c)

## [0.54.0] - 2026-11-20

### Features

- feat: isolate approved abandoned bicycle submissions with live category guard (56dec55)
- feat: add isolated cable hazard mode with exact live category path (bfb96f6)
- feat(review): apply approved copy batch and explicit passport deletion (45ec2b2)
- feat(recovery): add reviewed inert controls and bind auth to navigation generation (refs #358) (9b75b5c)
- feat(recovery): fail closed on ledger evidence and retire terminal sessions (refs #358) (3339f85)
- feat(recovery): add inert process owner and explicit raw review mapping (refs #358) (d3463cd)
- feat(recovery): inactive encrypted store, Keystore wrapper and disabled-by-default controller (#358) (26efaf1)
- feat(address): offer bounded local street autocomplete without confirming location (refs #186) (14a6ace)
- feat(preview): add main-only persistent signing and certificate pin (refs #673) (38314f9)
- feat: inactive CI VPN API login-only proof scaffold (1942c19)

### Fixes

- fix: require unique live bicycle identity and pin review boundary cases (ebac1ad)
- fix: map bicycle confirmation without weakening cable token validation (207f824)
- fix(submission): preserve approved abandoned-vehicle category1068 with live identity check (070cdae)
- fix: classify current rejected file rather than prior scan entry (cd0fd2c)
- fix: document code-only cable routing and tighten exact mode regressions (0424c00)
- fix: preserve approved hyphenated cable vehicle identifier (9fef809)
- fix(ci): allow official alternate Central host for pinned KSP artifacts (c695586)
- fix(review): bound search label and verify native editable text separation (52e98df)
- fix(a11y): align RTL above-label layout width with its paragraph (357a303)
- fix(a11y): let above-field label measure its complete font-padded height (9e18d13)
- fix(a11y): use supported above-field label for full large-text search hint (1569f43)
- fix(a11y): avoid duplicate overlapping picker search label at 200 percent (aff37d5)
- fix(review): strengthen street and French tests and picker accessibility (70da4d7)
- fix(security): fail-close signing provisioning and document recovery activation gates (00d3e98)
- fix(i18n): retain Google APIs terms name and capture settled notice frame (18bd65d)
- fix(i18n): escape French assistant Android resource apostrophes (1a38fd0)
- fix(recovery): distinguish initial home from leaving a review (refs #358) (ce93c04)
- fix(ci): place verified POM fixtures under existing test-resource layout (refs #628) (783ff80)
- fix(ci): verify both official Kotlin JVM marker POM encodings (refs #628) (8893944)
- fix(recovery): preserve checkpoint on restore and fence lifecycle writes (refs #358) (4cc3a21)

### Other changes

- Merge pull request #711 from reihlinstinct/fix/abandoned1068-current (c4004c9)
- Merge cable and bicycle main into1068 port preserving all live category guards (350ce8a)
- Merge pull request #710 from reihlinstinct/feat/abandoned-bicycle-current (f32c2f6)
- Merge pull request #707 from reihlinstinct/fix/cable-sidewalk-hazard (66c1db6)
- Merge pull request #709 from reihlinstinct/fix/snapshot-qemu-version-diagnostic (fb3350b)
- test: make current-main category tests self-contained and document narrow port (a748a6d)
- test(submission): refuse mixed duplicate abandoned-category identities (6f27981)
- test(settings): settle IME before validation scroll and credential save (d173572)
- test: keep bicycle dispatch behind source owner fence and no retry guards (33b69f0)
- Merge reviewed offline completion main into cable hazard route (83a6c6c)
- Merge pull request #703 from reihlinstinct/batch/review-offline-completion (04d0ad6)
- Merge seeded main dependency caches into cable hazard route (e0de906)
- diagnostic: classify exact rejected QEMU version metadata without allowing it (c9ebe6b)
- Merge seeded dependency caches into offline completion batch (2d99f5d)
- Merge pull request #705 from reihlinstinct/ci/verified-dependency-caches (5524c0c)
- ci: seed androidTest graph before bounded cache save (f44c634)
- ci: share bounded main-only Android and strict bridge dependency caches (614386d)
- Merge main CI recovery into offline completion batch (362ae40)
- Merge pull request #699 from reihlinstinct/batch/ci-build-reliability (06d6261)
- test(ci): reject configuration trust bypasses and pin repository scopes (4a92816)
- docs(signing): order offline verification before gated activation (8492065)
- ci: allow official Kotlin Central alternate in verified bridge build (d291c78)
- ci: correct verification claim and assert exact exclusive scopes (be19a3d)
- ci: expose terminal KSP URL errors and probe both official hosts (897e30a)
- docs(signing): pin owner-approved replacement preview identity (37f662f)
- test(display): remove invalid native character-origin assertion and record limit (a4c1996)
- test(display): compare label and editor in native screen coordinates (28d0b99)
- test(a11y): request native window geometry before comparing editor characters (d15e091)
- test(a11y): measure above label within its enclosing field container (d801ccd)
- test(a11y): inspect floating label in unmerged semantics tree (16e9115)
- test(a11y): retain full floating label ink and assert its field geometry (faa2c51)
- test(android): assert composite radio state and scope IME root to action (2b5ed90)
- test(a11y): inspect Android radio target instead of synthetic label child (7a8b2bb)
- test(i18n): derive tag-label languages from shipped catalog (9cb3972)
- test(settings): cover explicit passport auth and shared catalog keys (508b6a4)
- build(review): generate embedded gate from one canonical source (refs #641) (d6fd52c)
- test(insets): keep extended font proof opt-in and expose real send action (24f36da)
- test(editor): capture second-save evidence and assert pre-Back edit state (730c187)
- test(a11y): assert picker selection through Android accessibility bridge (c4bfd97)
- test(registry): cover pending tag inside consuming review screen (5ec2e19)
- test(insets): cover real shell and review actions with visible IME (ce5573f)
- docs(test): bound retention of all nine synthetic review screenshots (refs #679) (92b2782)
- test(diagnostics): use independently checked synthetic identity fixture (refs #678) (e8b6488)
- Merge pull request #602 from reihlinstinct/feat/api-vpn-readonly-proof (7084d4b)
- docs(ci): correct stale checkout pin annotations (#628) (79e2322)
- ci: redact HTTP protocol failures and close diagnostic responses (refs #697) (1140e8e)
- docs: distinguish manual diagnostics from memory root-cause claims (refs #696) (57e71bc)
- test: verify radio isolation after diagnostic boots (refs #696) (928f5d4)
- test: stop API29 experiment on unknown process budgets (refs #696) (3f9be98)
- test: contain optional heap snapshot directory failure (refs #696) (799b83e)
- Route pinned KSP directly to Central and diagnose terminal resolution without extra retries (ff77e70)
- Enable clean producer basename flag only on main; preserve branch benchmark (6303e5f)
- Preserve workflow order regression anchor with diagnostic option (4249581)
- Name rejected basename only in clean main producer diagnostics; preserve cache refusal (3a8ba16)
- Merge branch 'main' into feat/api-vpn-readonly-proof (8d77539)
- Document credential and DNS route proof limits before login-probe activation (2a2bbab)

## [0.53.1] - 2026-11-19

### Fixes

- fix: clean disposable emulator read marker before cache validation (6b4f004)
- fix: honor ELF declared load alignment (refs #84) (2560702)
- fix(intake): refuse normalized malformed EXIF offsets (#556) (0e1e0c9)
- fix(hybrid): reject malformed identities before preflight (#558) (69ed01b)
- fix(cache): reject invalid and repeated benchmark evidence (#548) (92eb5b6)
- fix: keep regular plate band padding and theme-visible border (refs #391) (16f6138)
- fix: stream pinned address assets within the API29 heap (6c553be)
- fix: require shipping address asset and correct data licence notice (6570b05)
- fix: bundle owner-confirmed OSM address default and licence entry (ab205e6)
- fix: gate unavailable address search and support verified private import (98ac736)
- fix(review): preserve diagnostic status and run complete snapshot test inventory (f4a2fe9)
- fix: preserve Hebrew reporter names across private Java bridge environment (52778ca)
- fix(drafts): inset save feedback above system navigation (b7aeb85)
- fix(drafts): make persistent save feedback visibly contrasted (68fbb72)
- fix(vpn): delete only unchanged run-generated host config (#623) (0db2813)
- fix(secrets): shorten parent identity environment lifetime (#648) (8d6ab27)
- fix(intake): validate derivation dependencies at entry (#610) (9e734dc)
- fix(diagnostics): avoid global replacement of short numeric flags (#233) (c82d9d5)
- fix(drafts): retain unfinished offline address entry (#660) (d7aa5e5)
- fix(proof): reject success footers before final test status (#338) (28ee9f0)
- fix(cache): classify rejected directories without leaking names (#635) (c6f8b31)
- fix(input): refuse symlinked staging ancestors (#625) (00bdf99)

### Other changes

- Merge pull request #573 from reihlinstinct/dependabot/github_actions/reihlinstinct/repo-checks/actions/privacy-1.1.1 (9b6c819)
- Merge pull request #685 from reihlinstinct/diag/api29-retained-heap-684 (b3eb973)
- Merge pull request #691 from reihlinstinct/test/api29-recovery-proof (52c14e2)
- Merge main and make unmitigated heap experiments manual while keeping normal CI gates (a2f4299)
- Merge remote-tracking branch 'origin/main' into test/api29-recovery-proof (715d76e)
- Merge pull request #693 from reihlinstinct/fix/snapshot-producer-read-marker (8188518)
- Merge pull request #687 from reihlinstinct/ci/bounded-ksp-resolution (3877f54)
- Merge pull request #676 from reihlinstinct/feat/overnight-third-batch (df83dc8)
- Merge pull request #670 from reihlinstinct/feat/next-twenty-offline (dec5e1b)
- Merge main into next-twenty work; retain both hybrid boundary regressions (c5fdf90)
- Merge pull request #689 from reihlinstinct/ci/pally-reviewer (e822961)
- ci: run API29 diagnostic regressions on every code PR (refs #684) (339e0aa)
- ci: run pinned KSP retry regressions in repository checks (refs #686) (f3d622b)
- test: bound natural API29 recovery proof to eight boots (refs #684) (2a19034)
- Merge remote-tracking branch 'origin/main' into ci/pally-reviewer (364c884)
- Merge pull request #690 from reihlinstinct/ci/api29-heap-preflight (d5b73cb)
- ci: validate actual API29 heap before the full suite (refs #684) (2303afe)
- test: align synthetic UI coordinates with municipal envelope (a218673)
- ci: recognize Pally independent exact-head reviews (503cc08)
- Merge pull request #575 from reihlinstinct/dependabot/github_actions/actions/setup-java-6.3.0 (487baad)
- Keep emulator action dispatch on one standalone shell line (f0615f1)
- Make optional init evidence collection permission-safe (37dc1db)
- Probe API29 zygote startup budget with bounded synthetic controls (fe0c6cc)
- Refresh negative resolution metadata on bounded KSP retries (27eaec0)
- Make heap diagnostics reject invalid dumps and compare one device (422025e)
- ci: bound retries to pinned KSP configuration failures (6ad7fff)
- test: control reset effects and preserve exact diagnostic argument guard (31c2bff)
- test: measure API29 retained heap and isolate suite history (2f16912)
- Merge pull request #677 from reihlinstinct/feat/overnight-fourth-batch (92a7259)
- test(fetch): reach symlink guard with encrypted fixture after main integration (1c06936)
- Merge main after #669, preserving redirect and symlink regressions (74258aa)
- Merge current main with reviewed loader fix into PR 670 (46c41fe)
- Merge pull request #669 from reihlinstinct/feat/twenty-issue-safety-batch (e9fbcf1)
- test(prpkg2): reject nonfinite numeric schema inputs (#10) (a4231eb)
- docs: define preview signing and non-destructive update acceptance (refs #673) (fe2a215)
- test: derive tag side contour probes from rendered alpha (refs #355) (23f95f2)
- test: add bounded ELF 16KiB alignment precheck (refs #84) (e3b1a4d)
- docs: define private held-intent reconciliation decision record (refs #615) (e81c5e5)
- docs: assess input-read and claim-write credential separation (refs #607) (faca736)
- test: refuse every redirect class for encrypted batch input (refs #612) (222de32)
- docs: assess cache filename privacy and bounded purge design (refs #375) (d63478a)
- docs: specify fail-closed VPN persistence recovery design (refs #609) (608665a)
- docs: assess separate claim and evidence key domains (refs #608) (7417591)
- test: pin one selected picker identity across duplicate paths (refs #362) (37499ba)
- test: cover vehicle-first pending tag accessibility state (refs #397) (672b01f)
- Merge branch 'main' into feat/twenty-issue-safety-batch (166160f)
- Merge pull request #672 from reihlinstinct/fix/private-address-install (1c11a29)
- chore(deps): bump actions/setup-java from 6.1.0 to 6.3.0 (8b8843f)
- Merge pull request #671 from reihlinstinct/fix/bridge-unicode-environment (9b6ca2f)
- test: clear copied location and provide licence catalog in fixtures (62eb04a)
- test: enter address through UI on main-based fixture (01f7d54)
- test: retain disabled lookup screenshot with emulator artifacts (2a61aab)
- test: prove default asset resolves without import on device (e0953a4)
- test: pin bundled data notices and capture unavailable search state (6050ddb)
- test: run new HTTP and coverage-scope regressions in offline CI (c3bfb2c)
- #649: pin single-attempt initial-claim refusal; live create-only proof remains separate (7931bcd)
- #241: tidy time presentation regression annotations without changing DST refusal (a4cc48d)
- #44: measure only report-level JaCoCo counters, never nested class totals (b818496)
- #630: reject ambiguous duplicate keys and nonfinite private bridge responses (08a8afe)
- #626: prove absent UI adapter cannot reserve or fall back to direct writes (442ad7a)
- #632: reject malformed and reused port identities before API preflight (c7e7563)
- #376: retain native crash and memory diagnostics without weakening gates (ce9e077)
- #503: pin exact returned identifier and municipality-local detail date (fec4c2e)
- #498: regress history-only filtering with ten thousand synthetic rows (7b66292)
- #234: pin invalid legacy identity and blank-means-keep behavior (7554c43)
- #522: cover no retry for create and attach under HTTP 429 and 500 (57092a2)
- #650: document compiled versus mocked proof and complete staging test contract (c22330c)
- #243: raise upload throughput floor and identify refusal host (8bb7e1c)
- #381: include root build and debug source in display gate (6564999)
- #359: save and restore real keyboard setting around inset tests (c1e13f5)
- #409: retain full-device IME evidence on settings viewport failure (d3fa11e)
- #400: wait for visible settings reason after IME viewport settles (846a58a)
- #444: wait for refresh result UI rather than callback start (92add37)
- #452: restore lock timeout after deterministic device dry check (a438539)
- #638: default shared staging to encrypted input; explicit offline exception (101e60e)
- test(evidence): preserve ciphertext through upload and reconciliation (#621) (6d9dcb4)
- test(vpn): pin kill-switch enforcement distinct from DNS check (#622) (f3d189b)
- test(vpn): cover interrupted teardown and idempotent absence (#624) (fcd7867)
- test(schema): isolate legacy mandatory plate validation (#627) (7a7af89)
- test(dependencies): guard strict standalone verification metadata (#662) (7f78512)
- test(activation): reject each workflow/config pin drift (#652) (3ac94d9)
- test(expiry): pin microsecond cutoff at each effect boundary (#647) (7feb67a)
- test(bridge): pin integer ITM payload contract (#637) (bd8028f)
- test(trial): reject approved-hash PNG bytes at JPEG boundary (#617) (71ee4e0)
- test(trial): prove inclusive coordinate envelope parity (#611) (723969b)
- test(ocr): cover alternate roots references and spaced logging (#240) (742d5c3)
- test(input): pin encrypted ZIP and malformed directory rejection (#339) (33ef857)
- Merge pull request #668 from reihlinstinct/feat/per-submission-branch-lane (82af435)
- Add one-case ephemeral exact-main submission branch lane (5f00ba5)
- Merge pull request #666 from reihlinstinct/fix/663-photo-attachment-only (39bc2b5)
- Fix zero CRM receipt photo attachment using exact returned web reference (#663) (6bebca9)
- Two fixed CI car cases, once each with durable accepted web receipts (#664) (#665) (708f836)
- Isolate supervised API bridge from Android app compilation (#658) (#659) (c986dfb)
- chore(deps): bump reihlinstinct/repo-checks/actions/privacy (888b9fb)

## [0.53.0] - 2026-11-18

### Features

- feat: bounded compressed journal capacity (inactive) (#580) (0527818)
- feat: bounded API outgoing-photo preparation (inactive) (#601) (c88037d)
- feat: API-only sequential batch controller (inactive) (#599) (56fc559)
- feat: immutable read-only history and ledger audit (#582) (e511671)
- feat: hold legacy identity aliases with provenance (offline only) (#572) (3912b08)
- feat(batch): inactive UI boundary adapter and gated municipal client (#558) (#564) (9a8e3da)
- feat: inactive hybrid CAS journal, controller and production API bridge (#559) (6fdf360)
- feat: minimal optional batch JSON and safe runtime derivation (inactive) (#557) (4b260af)

### Fixes

- fix: prove pre-case failure before permitting a same-photo retry (#595) (4db7182)

### Other changes

- chore(deps): bump filelock from 4.2.9 to 4.2.10 (#576) (7913e03)
- Activate one pinned expiring supervised API trial, no replay (#645) (28c44bc)
- chore(deps): bump com.google.ai.edge.litert:litert from 1.4.2 to 2.3.2 (#574) (992f157)
- chore(deps): bump com.google.devtools.ksp from 2.3.13 to 2.3.14 (#578) (97ec1e0)
- chore(deps): bump gradle-wrapper from 9.9.0 to 9.9.1 (#577) (2e49861)
- Use in-envelope synthetic success fixture and record activation prerequisites (#640) (42f7406)
- Recognize Tab in trusted exact-head independent review allowlist (#614) (3cde8e5)
- Add fixed-vocabulary snapshot rejection diagnostics without relaxing validation (#606) (e8c1dce)
- Add inactive one-incident GPS-only API trial with durable private claim (#604) (9c22e44)
- data: stage encrypted single-request input without dispatch (#594) (bb08c2c)
- data: stage encrypted single-case input without dispatch (#593) (bc1aba6)
- data: stage encrypted single-case input without dispatch (#592) (d7ee3b8)
- data: stage encrypted single-case input without dispatch (#591) (08f16f2)
- data: stage owner-approved encrypted single-case input (#590) (78ba853)
- data: stage owner-approved encrypted single-case input (#589) (6675c2b)
- data: encrypted single-case input 18-2 (no dispatch) (#588) (e9dbec2)
- data: encrypted single-case input 18-1 (no dispatch) (#587) (0afc93c)
- test: exercise generated category AppFunction through real system binder (#570) (b7907bd)

## [0.52.0] - 2026-11-17

### Features

- feat(municipal): multi-photo submission path, one CreateCase plus N AddFileToCase (#548) (#552) (bc6db9a)
- feat: inactive serialized recovery writer fence (#358) (#542) (aaa22d6)
- feat: inactive one-use recovery auth request identity (#358) (#541) (9ffe741)
- feat: inactive strict recovery snapshot codec (#358) (#540) (2186ada)
- feat: inactive recovery envelope and retention policy (#358) (#539) (c59f3ac)
- feat(reports): details screen for a sent report (#503) (#504) (a651b66)

### Fixes

- fix: preserve fail-closed pre-start proof before diagnostics shred (#555) (038351e)
- fix(review): retain plate-edit provenance after rotation (#358) (#537) (c91fa30)
- fix(mock): reject non-object JSON under optimized Python (#532) (#533) (2c00cc3)
- fix(ci): validate commit status by returned URL context and state (#534) (#535) (c912e5a)
- fix(intake): preserve typed rejection for malformed UTF-8 (#527) (#528) (fa0d1cb)
- fix(intake): OfflineReceiver.open rejects JSON arrays with the typed IllegalArgumentException (#514) (#515) (4ee2d3b)

### Other changes

- docs: trial a read-only repo-specific Copilot reviewer (#568) (940ec82)
- Convert resolved trial topics to canonical draft identity before readiness gate (#566) (030eb3b)
- Stage one owner-approved encrypted report photo for CI direct route (#561) (79ff148)
- Allow captured numeric catalog topics in direct CI engine boundary (#563) (fcc11e9)
- Inactive batch intake contract, ZIP validator and clean cache design (#549) (e0e253a)
- Stage final encrypted approved live input (#554) (57cad07)
- Clean emulator snapshot cache producer, consumer and mock benchmark (inactive) (#550) (64d09ff)
- Stage next encrypted approved live input (#551) (dad08ce)
- Stage next encrypted approved live input (#547) (b630cba)
- Keep encrypted live diagnostics when instrumentation output is empty (#544) (9bb0416)
- Stage next encrypted approved live input (#546) (229300a)
- Stage next encrypted approved live input (#545) (e9dedc0)
- Stage encrypted one-report live input bundle (#543) (f55fc0e)
- docs: encrypted expiring process-death review recovery design (#358) (#538) (657e9ab)
- test: exercise review recreation through real activity and ledger (#419) (#536) (18684d5)
- ci: Independent review gate check for auto-merge (#518) (#519) (9b40a9a)
- ci: ClusterFuzzLite JVM receiver fuzzing with valid synthetic corpus (#513) (#526) (1f1b2b5)
- test: mock municipal 106 API server with failure scenarios and request counters (#523) (#524) (32ce753)
- test(settings): bounded visibility wait and failure screenshot (#409) (#529) (03fbaab)
- test: migrate to mockwebserver3 with matching socket effects (#83) (#531) (61ce0ff)
- test(device): wait for visible SystemUI PIN entry before one unlock attempt (#452) (#530) (767975b)
- docs(wiki): Hebrew user guide with synthetic screenshots; PR template Wiki checkbox (#520) (#521) (a641d0f)
- ci: add five PR-only concurrency cancellation groups (#525) (523c376)
- ci(coverage): production-only JaCoCo denominator and a 50% line-coverage ratchet floor (#44) (#512) (3131294)
- docs(security): 14-day acknowledgement commitment and explicit report channels (#516) (#517) (c5fae2a)
- test(live): seed synthetic earlier submissions in the history tab (#501) (#502) (a90105c)
- docs(prpkg2): JSON Schema, golden values, spec test and version policy (#10) (#507) (c99bc44)
- docs: runtime architecture, design and registry docs aligned with the code (#508) (#509) (bdccc46)
- ci(security): scope contents: write in manual-gpg-signing to its single job (#73) (#505) (6f801b7)
- ci(coverage): fix the empty JaCoCo report and fail the unit summary when no percentage can be measured (#44) (#506) (62922a1)
- test(registry): UI test for the inactive-record line in he and en (#403) (#500) (687412d)

## [0.51.0] - 2026-11-16

### Features

- feat(ui): crossing street entry, nearest-address result and description line (#492) (21d63b6)
- feat(municipal): nearest numbered address for a street crossing (#487) (#488) (56a49a2)
- feat(ui): server-returned case number on the success screen in every build (#490) (3b52286)
- feat(ui): report history lists sent reports by case number, else WebCaseIdInCRM (#493) (#494) (1991229)
- feat(ui): full-screen report-submitted confirmation; debug-only server receipt line (#478) (#480) (3a9b033)
- feat(review): show the category suggestion hint with confidence and a change-category button (#109, #105) (#466) (c291e2d)
- feat(core): CategorySuggester interface, low-confidence stub and visible-hint rules (#109, #105) (#463) (99192e5)
- feat(assistant): OPEN_APP_FEATURE voice shortcut to the new-report deep link (#149 step 1) (#458) (4b8380b)
- feat(ocr): benchmark ML Kit window variants for plate localisation (#442) (#443) (485d590)

### Fixes

- fix(reports): a sent report appears only in the history (#498) (#499) (976b9e3)
- fix(review): category hint follow-ups from #466 (#486) (9fe4b19)
- fix(municipal): address lookup matches points named by the tail of the street name (#484) (ee64b8a)
- fix(ui): adjustResize for API 29 keyboard insets; run API 29 in PR checks (#472) (2014ec8)
- fix(review): hide the stub's constant confidence percent in the category hint (#109, #105) (#468) (164ef70)
- fix(review): restore edit panel, plate suggestions, manual address and discard dialog after rotation (#358, #419) (#461) (35ea1b6)
- fix(security): recover SecureSettings from a permanently invalidated Keystore key (#132) (#459) (dbd1fe7)
- fix(assistant): roll back a partial enable, test categoryEntryAction, document deep link trust (#390) (#460) (f62d4d8)
- fix(plate): include minus sign, maqaf and narrow spaces in the CD/CC dash run (#451) (#453) (5df4cdf)
- fix(plate): tighten the CD/CC and police boundaries in mentions (#445) (#450) (c99c6ec)

### Other changes

- test(live): show the report-history tab after the submission in the live recording (#496) (1452117)
- ci(live): stage the encrypted input bundle for the owner-approved pavement-island request of 16 Nov (#467 pattern) (#481) (#482) (547bbe7)
- test(live): confirm the location by street and house when the photo has no GPS (#477) (#479) (e4944fa)
- ci: rotating emulator slices over a month (#475) (a8ac524)
- ci(live): stage the encrypted input bundle for the owner-approved bollard request of 16 Nov (#467 pattern) (#476) (de39eea)
- test: wait for window focus before pressBack in the design back test (#444) (#473) (55471c3)
- ci(live): key the duplicate guard on text and photo; skip the burn only with device-side proof (#470) (78f8759)
- ci(live): stage the encrypted input bundle for the owner-approved live app submission of 16 Nov (#467) (3db6d12)
- test(ci): exercise the real recovery failure path and make the preflight summary best-effort (#388) (#465) (08de4c4)
- test(ocr): count bounds and raw text sources per engine file (#448) (#464) (2d799f7)
- test(settings): pin phone display mapping and international fallback (#235) (#462) (48f8bcc)
- docs: voice entry phase 2 proposal (#149) (#457) (b56e426)
- Pin remaining AppShell state-writing launches to the main dispatcher (#386) (#456) (a5a48fc)
- Normalize OfflineReceiver malformed JSON to the typed rejection (#353) (#455) (68e1e05)
- test(ci): log the dry-check cleanup result and fix the doc order (#452) (#454) (88799de)
- test(ci): leave the emulator awake and unlocked after the device-ready dry check (#444) (#449) (3ce0e35)
- docs(ocr): record the window localisation benchmark result (#442) (#447) (1038dcd)

## [0.50.0] - 2026-11-15

### Features

- feat(ocr): optional Tesseract digit whitelist, off by default, plus benchmark variant (#435) (#440) (1b3ad72)
- feat(ocr): Google ML Kit is the default engine, Tesseract is a Settings-only choice (#210) (#437) (6b93177)
- feat(review): suggest the description from the approved templates in the review screen (#424, slice 2b) (#434) (aa9e677)
- feat(core): approved Hebrew templates, shipped mapping and template session (#424, slice 2a) (#430) (45a5db2)
- feat(review): experimental on-device sidewalk-parking suggestion, pri… (#421) (d7e15c5)
- feat(review): read the plate type from the typed text, remove the type picker (#428 rebased onto main after #427) (#428) (79a4ff4)
- feat(core): description template engine - parts, per-sentence untouch… (#425) (69dc486)
- feat(review): plate type picker hidden by default in edit mode, shown… (#427) (f23c61a)

### Fixes

- fix(plate): match the plate as a whole token in the report text (#417) (#438) (b329542)
- fix(review): the rotation holder and the shell each keep their own timestamp (#419) (#439) (8d44574)
- fix(ocr): accept the separators and flag letter ML Kit really returns in plate candidates (#436) (fac8a5d)
- fix(review): test the late-fix guard and document when freshCapture is evaluated (#423) (#429) (55a6ae2)
- fix(live-e2e): wake, unlock and clear system dialogs before the flow; dry check in normal emulator CI (#426) (93a353d)

### Other changes

- chore(ocr): remove the Tesseract digit whitelist option, it did not help (#435) (#441) (360c7a1)
- ci(live): stage the encrypted input bundle for the next owner-requested live app submission (#433) (20481de)
- docs(github): PR template asks for a docs check (README, design, accessibility, wiki source) or a linked docs issue (#431) (23766fc)

## [0.49.0] - 2026-11-13

### Features

- feat(review): optional use-my-current-location button with a runtime … (#418) (3349679)

### Fixes

- fix(review): keep the in-progress review across rotation only, in pro… (#411) (88be945)

### Other changes

- docs(release): say perf and revert commits also trigger the daily release (#416 review follow-up) (#420) (9f96b1d)
- ci(live): stage the encrypted input bundle for the next owner-chosen live app test (#422) (f8b0a36)
- ci(release): release on the release label, once a day when a feat/fix… (#416) (f8740c8)

## [0.48.7] - 2026-11-12

### Other changes

- docs(github): PR template gets an Acceptance criteria section next to the pre-merge checklist; bug template uses checkboxes (#415) (3ec78a1)

## [0.48.6] - 2026-11-12

### Other changes

- Feat/plate class picker (#414) (c6a9959)

## [0.48.5] - 2026-11-12

### Fixes

- fix(catalog): withCheckTime recomputes the date-known flag, copy keeps the old one (#357) (#413) (8a867c6)

## [0.48.4] - 2026-11-12

### Other changes

- test+docs: compare the plate-flag fingerprint against parsed rows, point the KDoc at the app/helper differences (#385) (#412) (de4fec9)

## [0.48.3] - 2026-11-12

### Fixes

- fix(plate): manual field rejects letters, OCR skips runs next to mem/… (#410) (fdf2aee)

## [0.48.2] - 2026-11-12

### Fixes

- fix(review): automatic OCR plate prefill is not an unsaved edit (refs #358, part 1) (#407) (b6825a1)

## [0.48.1] - 2026-11-12

### Other changes

- ci: CodeQL advanced setup with explicit Gradle compile, weekly and manual only (refs #395, #60) (#408) (62dc346)

## [0.48.0] - 2026-11-12

### Features

- feat(ui): distinct limiter wording instead of generic unavailable (#369) (#393) (53e9448)

## [0.47.3] - 2026-11-12

### Fixes

- fix(review): hide the soft keyboard on finish-editing, send and Done (closes #256) (#406) (e11b3d1)

## [0.47.2] - 2026-11-12

### Fixes

- fix(registry): persist the inactive flag in the fallback cache, fail closed on entries without it (#404) (#405) (4666596)

## [0.47.1] - 2026-11-12

### Other changes

- docs+test: name #399 in Known gap, move the unverified regular-plate source out of Verified, use synthetic plate strings (#354) (#402) (dcd6f7e)

## [0.47.0] - 2026-11-12

### Features

- feat(ui): say when the vehicle record comes from the inactive registry (#366) (#394) (bf60130)

## [0.46.2] - 2026-11-12

### Other changes

- docs+test: verified plate-class sources, special-looking plates stay unstyled and unqueried (#354, not closing) (#396) (fdf766d)

## [0.46.1] - 2026-11-12

### Other changes

- test: wait for the live relabel and the missing-fields reason in two Settings UI tests (#400) (#401) (1c84018)

## [0.46.0] - 2026-11-12

### Features

- feat(ui): neutral pending tag state while the vehicle half is resolved (#365) (#392) (aca1e23)

## [0.45.0] - 2026-11-12

### Features

- feat(ui): regular Israeli plate styling, first slice of #354 (#384) (2e118ed)

## [0.44.0] - 2026-11-12

### Features

- feat(assistant): typed startNewReportInCategory AppFunction, default off (#190 first slice) (#389) (bc3c71c)

## [0.43.6] - 2026-11-12

### Fixes

- fix(ui): reviewed light/dark near-expiry warning tokens with pinned contrast (#367) (#387) (8f0c5ac)

## [0.43.5] - 2026-11-12

### Fixes

- fix(ci): disclose bounded emulator recovery in job summary (#379) (5a241a0)

## [0.43.4] - 2026-11-12

### Other changes

- test: pin helper fingerprint parity and document plate-flag difference (#368) (#383) (70f845c)

## [0.43.3] - 2026-11-12

### Fixes

- fix(topics): confine catalog bootstrap state writes to the main dispatcher (#382) (2f5ea36)

## [0.43.2] - 2026-11-12

### Fixes

- fix(home): show capture actions before long explanatory copy (#377) (ebe8904)

## [0.43.1] - 2026-11-12

### Fixes

- fix(ci): run display gate for UI outside ui and app configuration (#378) (e1e0c73)

## [0.43.0] - 2026-11-12

### Features

- feat(assistant): opt-in AppFunctions entry into visible reporting flow (#320) (efe3d4a)

## [0.42.0] - 2026-11-12

### Features

- feat(registry): private expiry-bounded cache as always-live lookup fallback (#361) (4f31692)

## [0.41.2] - 2026-11-12

### Other changes

- docs: refresh current preview status and README claims (#374) (fcafe15)

## [0.41.1] - 2026-11-12

### Other changes

- ci(display): targeted compact200% coverage for risky UI changes (#324) (0ff3ed2)

## [0.41.0] - 2026-11-12

### Features

- feat(review): registry status below relevant vehicle plate (#333) (9b5dc39)

## [0.40.3] - 2026-11-12

### Fixes

- fix(picker): readable duplicate paths and unclipped Hebrew search (#326) (c059fc9)

## [0.40.2] - 2026-11-12

### Fixes

- fix(review): protect unsaved edits on explicit and system back (#323) (062bf3e)

## [0.40.1] - 2026-11-12

### Fixes

- fix(insets): keep scroll actions above the real keyboard (#325) (da05990)

## [0.40.0] - 2026-11-12

### Features

- feat(home): side-by-side camera and gallery photo actions (#321) (9fc35bf)

## [0.39.2] - 2026-11-12

### Fixes

- fix(catalog): unknown check date without an invented age (#322) (d3c8b7d)

## [0.39.1] - 2026-11-12

### Fixes

- fix(a11y): tag boundaries on dark and light surfaces (#350) (9cab9e0)

## [0.39.0] - 2026-11-12

### Features

- feat(registry): bounded public disability tag adapter (#351) (8c0af2c)

## [0.38.3] - 2026-11-12

### Fixes

- fix(intake): validate and bind one outgoing report time (#349) (c902dff)

## [0.38.2] - 2026-11-12

### Other changes

- ci(live): next approved filing uses API36 emulator (#346) (6c14c31)

## [0.38.1] - 2026-11-12

### Fixes

- fix(review): remove time controls and derive local report time (#343) (e70e595)

## [0.38.0] - 2026-11-12

### Features

- feat(assets): original accessible disability-tag vectors (#342) (13cc40c)

## [0.37.0] - 2026-11-12

### Features

- feat(ci): use digest-pinned encrypted live input bundle (#337) (b21fefb)

## [0.36.6] - 2026-11-12

### Fixes

- fix(ci): require successful final upgrade proof runner footer (#335) (bff7102)

## [0.36.5] - 2026-11-12

### Other changes

- ci(upgrade): keep real old-to-new namespace install proof (#328) (fb04c14)

## [0.36.4] - 2026-11-12

### Fixes

- fix(e2e): allow exact numeric municipal topic for live app trial (#330) (c289a08)

## [0.36.3] - 2026-11-12

### Other changes

- refactor(android): use project-owned source namespace, keep installed identity (#319) (58fee92)

## [0.36.2] - 2026-11-11

### Other changes

- ci: bounded emulator health gate and periodic 200% checks (#314) (#316) (f0cf7a8)

## [0.36.1] - 2026-11-11

### Fixes

- fix: show every municipal path for duplicate picker codes (#313) (f11c883)

## [0.36.0] - 2026-11-11

### Features

- feat: stable Android design updates and opt-in dynamic palette (#303) (#309) (81e68b7)

## [0.35.0] - 2026-11-11

### Features

- feat: searchable city-sourced topic catalog with last-cache offline mode (#301) (#307) (ac6a228)

## [0.34.9] - 2026-11-11

### Other changes

- ci: weekly compact 200% and foldable API36 screenshot checks (#304) (#305) (b3a1a94)

## [0.34.8] - 2026-11-11

### Other changes

- ci(emulator): per-PR API 26 + 37, weekly mid-version matrix (#297) (#302) (df0b489)

## [0.34.7] - 2026-11-11

### Fixes

- fix(settings): grey the save button with visible, announced reasons instead of silent no-ops (#295) (#296) (68bbfab)

## [0.34.6] - 2026-11-11

### Fixes

- fix(ui): reframe the app as reporting to Jerusalem 106, not "free sidewalks" (#299) (#300) (c4847e6)

## [0.34.5] - 2026-11-11

### Other changes

- docs(accessibility): add the maintainer email as a feedback contact (#298) (ca29db7)

## [0.34.4] - 2026-11-11

### Other changes

- build(deps): bump com.android.application from 9.5.0 to 9.5.1 (#269) (030105c)

## [0.34.3] - 2026-11-11

### Other changes

- build(deps): bump actions/setup-java from 6.1.0 to 6.2.0 (#268) (23b8e88)

## [0.34.2] - 2026-11-11

### Other changes

- build(deps): bump github/codeql-action/upload-sarif (#267) (5d39611)

## [0.34.1] - 2026-11-11

### Other changes

- build(deps): bump gradle-wrapper from 9.8.2 to 9.9.0 (#270) (4020310)

## [0.34.0] - 2026-11-11

### Features

- feat: #88 inactive journal commit protocol and fault tests (#289) (ebaeac2)

## [0.33.1] - 2026-11-11

### Fixes

- fix: selected Ai06 launcher proportions and equal strokes (#291) (6f3ec6c)

## [0.33.0] - 2026-11-11

### Features

- feat: #88 inactive authenticated migration-journal codec (#288) (2c6ab3e)

## [0.32.0] - 2026-11-11

### Features

- feat: #88 inactive encrypted DAO and session repository (#284) (1694b79)

## [0.31.2] - 2026-11-11

### Other changes

- test: pin private-photo staging redirect and size boundaries (#293) (8e45487)

## [0.31.1] - 2026-11-11

### Other changes

- test: await reloaded outgoing preview before disclosure send (#294) (af457e3)

## [0.31.0] - 2026-11-11

### Features

- feat: inactive default-off per-photo donation consent model (#287) (8f2cc11)

## [0.30.4] - 2026-11-11

### Other changes

- docs: built-in opt-in training donation, no collection activation (#286) (d942341)

## [0.30.3] - 2026-11-11

### Other changes

- docs: stage ledger encryption storage wiring behind activation gates (#282) (caa72bf)

## [0.30.2] - 2026-11-11

### Other changes

- test: first-send disclosure revision and reload before explicit resend (#244) (#279) (553166c)

## [0.30.1] - 2026-11-11

### Other changes

- ci: stage digest-bound live photos from immutable private inputs (#281) (5c8037a)

## [0.30.0] - 2026-11-11

### Features

- feat: #88 inactive typed encrypted storage codec (#283) (6833775)

## [0.29.1] - 2026-11-11

### Other changes

- test: pin release/wiki write grants and refresh evidence (#71) (#290) (0437bb0)

## [0.29.0] - 2026-11-11

### Features

- feat: #88 pure restart-state planner, no storage activation (#285) (6b782ef)

## [0.28.0] - 2026-11-11

### Features

- feat: add isolated authenticated ledger record envelope (#88) (#280) (b49d045)

## [0.27.6] - 2026-11-11

### Other changes

- test: verify outgoing pixels for all eight EXIF orientations (#278) (6693c20)

## [0.27.5] - 2026-11-10

### Fixes

- fix: exclude private diagnostic append from network duration (#238) (#277) (17eb271)

## [0.27.4] - 2026-11-10

### Other changes

- test: fail clearly on Gradle wrapper pin drift (#237) (#276) (ce585f5)

## [0.27.3] - 2026-11-10

### Fixes

- fix: submit the exact EXIF-free review image in app (#201) (#273) (890cc5c)

### Other changes

- ci: run offline OCR network-isolation suite (#245) (#275) (af878b9)
- test: execute actual private OCR input-integrity gate (#247) (#274) (a394fa6)

## [0.27.2] - 2026-11-10

### Fixes

- fix: install pinned directory before live emulator filing (#272) (56b6e09)

## [0.27.1] - 2026-11-10

### Fixes

- fix: surface fast local submit refusals in the E2E driver (#271) (4973431)

## [0.27.0] - 2026-11-10

### Features

- feat(review): send is the single confirmation; drawer icon proof in e2e (#266) (c817e34)

## [0.26.13] - 2026-11-10

### Other changes

- diagnostics: trace the send tap from semantics click to submit gate (#265) (1aa29fc)

## [0.26.12] - 2026-11-10

### Fixes

- fix(live-driver): re-tap a no-op send click only while pre-network (#264) (ea40127)

## [0.26.11] - 2026-11-10

### Other changes

- Add event-driven advisory Gemini review caller (#254) (6711d49)

## [0.26.10] - 2026-11-10

### Other changes

- docs: ledger encryption design (#88) (#255) (06f8350)

## [0.26.9] - 2026-11-10

### Fixes

- fix: block send with a note when the device has no lockscreen (#262) (44e4f0a)

## [0.26.8] - 2026-11-10

### Fixes

- fix(driver): set throwaway PIN and complete device credential confirmation (#261) (6e9c4cb)

## [0.26.7] - 2026-11-10

### Other changes

- test(driver): wait for OCR idle + enabled send, dismiss IME before send tap (#259) (3ee0625)

## [0.26.6] - 2026-11-10

### Fixes

- fix: remove redundant review time and address notes (#258) (da61cc8)

## [0.26.5] - 2026-11-10

### Other changes

- Capture encrypted live process and crash diagnostics (#252) (c1ed930)

## [0.26.4] - 2026-11-10

### Other changes

- Make the catalog the single language source (#221) (ea07e5f)

## [0.26.3] - 2026-11-10

### Other changes

- Wait for synthetic import before negative-send cleanup (#253) (463b4f3)

## [0.26.2] - 2026-11-10

### Other changes

- Use first-person ID-card mode label (#251) (2059198)

## [0.26.1] - 2026-11-10

### Fixes

- fix: prove network isolation before private OCR staging (#242) (ecd436f)

## [0.26.0] - 2026-11-10

### Features

- feat: reviewed passport and international phone compatibility (#225) (cc019ec)

## [0.25.1] - 2026-11-10

### Other changes

- chore: re-encrypt trial photo under rotated TRIAL_DATA_KEY (#246) (920f642)

## [0.25.0] - 2026-11-10

### Features

- feat: confirm exact addresses for photos without GPS (#236) (add8724)

## [0.24.2] - 2026-11-10

### Fixes

- fix: preserve offsetless EXIF seconds and fractions on unchanged confirmation (51781cb)
- fix: preserve human time catalog changes and all current contact translations (7b2215d)
- fix: retain main plate labels in all languages and remove retired review keys (c5f85f9)
- fix: keep the same plate input label in catalog, wording pins and UI flow tests (63a0a2c)
- fix: preserve human Jerusalem time, plate formatting and both integration tests (a787bce)
- fix: use Jerusalem display and edits consistently for UTC and foreign-offset evidence (46b587c)
- fix: remove raw metadata controls from normal review and use plain Jerusalem time confirmation (4e38417)
- fix: explicit advanced timezone correction for missing EXIF offset (5e09e8c)
- fix: readable local review time and remove approval note (0309563)

### Other changes

- Merge pull request #213 from reihlinstinct/fix/review-readable-local-time (30fbb2b)
- Merge main contact validation before human time UI verification (d4e5899)
- chore: stage current main catalog for signed integration (ec7cdd4)
- test: navigation does not assume shared instrumented ledger is empty (3eb8b8a)
- test: import text-click helpers used by synthetic GPS consent path (08c9f68)
- test: align plate field wording pins with the merged formatted plate catalog (4eb1410)
- test: use translated warning code in synthetic address review pixels (a58475b)
- test: acknowledge synthetic EXIF GPS prompt before unapproved-send guard check (dfe4bf2)
- test: reconcile plate label and replace retired raw-location correction tests (a5a14fa)
- test: mark removed approval note as retired catalog key (2264306)
- test: dismiss address consent once per synthetic review fixture (4f6f814)
- Merge main with plate formatting and basic setup before final time UI verification (94e0bdc)
- chore: stage merged plate/setup files for signed main integration (25bb10f)
- test: use platform-compatible synthetic EXIF tags and remove raw-field warning tripwires (8fdc4cd)
- test: scope synthetic EXIF to stub flow without changing shared-entry fixture (41a5d4b)
- test: retire removed approval-note catalog entry (cdeef0b)

## [0.24.1] - 2026-11-10

### Other changes

- test: capture bounded OCR text only in encrypted private benchmark (#228) (65819cf)

## [0.24.0] - 2026-11-10

### Features

- feat: encrypted private municipal response diagnostics (#220) (57d3fe1)

## [0.23.1] - 2026-11-10

### Other changes

- build: track verified Gradle wrapper for automatic discovery (#232) (720ac48)

## [0.23.0] - 2026-11-10

### Features

- feat: validate reporter contact fields and hide advanced municipal settings (#223) (f037c4d)

## [0.22.2] - 2026-11-10

### Other changes

- live e2e: recognize failure notes, classify by state, one-line collect shells (#226) (fdb5041)

## [0.22.1] - 2026-11-10

### Other changes

- test: verify private OCR network isolation (#217) (80fd25a)

## [0.22.0] - 2026-11-10

### Features

- feat: formatted plate entry and OCR prefill (#215) (a35317a)

## [0.21.0] - 2026-11-10

### Features

- feat: basic settings after first-run welcome (#209) (#211) (5215817)

## [0.20.1] - 2026-11-10

### Other changes

- test: isolated private real-photo OCR benchmark (#210) (#216) (f8bb8fd)

## [0.20.0] - 2026-11-10

### Features

- feat: owner-selected Ai06 adaptive launcher icon (#206) (7bc4e17)

## [0.19.2] - 2026-11-10

### Fixes

- fix: street and house number in report review (#204) (#207) (40e7d00)

## [0.19.1] - 2026-11-10

### Fixes

- fix: live E2E driver - semantics clicks immune to soft keyboard, SEND_NOT_FIRED outcome, wait screenshots (#208) (5c25681)

## [0.19.0] - 2026-11-10

### Features

- feat: one-time first-run welcome screen (#187) (#188) (f9245a4)

### Added

- One-time first-run welcome screen (#187). Upgrading installs have no flag yet, so they see the welcome once after the update.

## [0.18.5] - 2026-11-10

### Other changes

- settings: clear-and-save municipal credentials + greyed-out send naming missing values (#180) (7546fdd)

## [0.18.4] - 2026-11-10

### Fixes

- fix: use shipped theme in live emulator recording (#205) (76c2bd0)

## [0.18.3] - 2026-11-10

### Other changes

- live-e2e: fix outcome-unknown hang + keep heavy downloads off the owner tunnel (#203) (174074a)

## [0.18.2] - 2026-11-10

### Other changes

- live-e2e: fix device staging (mkdir files dir) + fail-fast preflight (#202) (da62573)

## [0.18.1] - 2026-11-10

### Other changes

- trial: restage photo for the next owner-approved live filing + photo-digest gate (#200) (ca41db3)

## [0.18.0] - 2026-11-09

### Features

- feat: municipal navy/gold Material 3 theme (#161 item 1) (#199) (77f86f9)

### Other changes

- test: opt-in live emulator submission E2E with encrypted recording (#194) (db5f2c2)

## [0.18.0] - 2026-11-09

### Features

- feat: municipal navy/gold Material 3 theme (#161 item 1) (#199) (77f86f9)

## [0.17.2] - 2026-11-09

### Fixes

- fix: establish isolated owner VPN before one approved submit (#198) (1fccf5e)

## [0.17.1] - 2026-11-09

### Fixes

- fix: fail closed on missing mandatory trial inputs before decrypt/network (#196) (babcb5e)

### Fixed
- Fail closed with constant input-stage markers when a mandatory live-trial secret is missing, before decryption or municipal calls; add test-only constant stage and error-kind markers without logging values.

## [0.17.0] - 2026-11-09

### Features

- feat: plate-free bollard category and explicit trial subject (#189) (f73f86d)

### Added

- Add a plate-free bollard request category using the established municipal subject 1280, with labels in all five languages.

## [0.16.6] - 2026-11-09

### Other changes

- test: full report-flow E2E (stub default, opt-in live mode) (#185) (e63a112)

## [0.16.5] - 2026-11-09

### Other changes

- security: pin sha256 of the on-device address lookup (closes #165) (#184) (210d01c)

## [0.16.4] - 2026-11-09

### Other changes

- ci: manual TRIAL_DATA_KEY rotation workflow (closes #181) (#182) (e3e8ce0)

## [0.16.3] - 2026-11-09

### Other changes

- ci: keep the release PAT out of the checkout credential store (#177) (7427da2)

## [0.16.2] - 2026-11-09

### Other changes

- test: split ShellSettingsExtractionTest key-set check into two readable assertions (#178) (224c83c)

## [0.16.1] - 2026-11-09

### Other changes

- trial: M0 engine-level live trial (login-only diagnostic + digest-gated single submit) (#168) (daaf9b3)

## [0.16.0] - 2026-11-09

### Features

- feat(i18n): category, evidence-time and main-activity extraction (PR-2c of #115) (#176) (3f0d067)

## [0.15.0] - 2026-11-09

### Features

- feat(i18n): review, capture and reports screen extraction (PR-2b of #115) (#172) (2e91581)

### Fixes

- fix(ci): push semantic releases with the owner PAT (#174) (bee5f69)

### Other changes

- i18n(licenses): state the boundary condition on the OSM reproducibility claim (#173) (963c0d2)
- docs/tools: address-lookup follow-ups from the #163/#167 reviews (#170) (9810b0c)
- test(municipal, import): pin no-retry, the 16 MB cap and the import size boundary (#171) (b7d3bf6)

## [0.14.5] - 2026-11-09

### Other changes

- M0 diagnostic screen: proper RTL, trimmed copy, bidi isolates (#162) (cacea76)

## [0.14.4] - 2026-11-09

### Other changes

- docs: name the manual city read-only check in CONTRIBUTING (#143) (c651383)

## [0.14.3] - 2026-11-09

### Other changes

- docs/builder: ODbL s4.6 = generator route only (owner 2026-11-09) (#167) (9008bb5)

## [0.14.2] - 2026-11-08

### Other changes

- docs/licenses: match the \u00a74.6 wording to reality, fix ML Kit terms link (#166) (6c41e7b)

## [0.14.1] - 2026-11-08

### Other changes

- ODbL address-lookup builder + Settings Licenses screen (#163) (60c7fa5)

## [0.14.0] - 2026-11-08

### Features

- feat(i18n): language picker and shell/settings string extraction (PR-2a of #115) (#154) (ca4e64a)

## [0.13.2] - 2026-11-08

### Other changes

- M-B: gated municipal submit on the review screen (#153) (#160) (4c1c18a)

## [0.13.1] - 2026-11-08

### Other changes

- M-A: municipal 106 submission client port + contract tests (#155) (a05c50f)

## [0.13.0] - 2026-11-08

### Features

- feat: deep link, share-sheet target and Quick Settings tile (#149 phase 1) (#151) (fb02b17)

## [0.12.2] - 2026-11-08

### Other changes

- data: refresh expected catalog fingerprint after live check 2026-11-08 (subject 1291 whitespace) (#156) (f876ef9)

## [0.12.1] - 2026-11-08

### Other changes

- docs: platform roadmap note (Android first, iOS port later) (#150) (8f6a98b)

## [0.12.0] - 2026-11-08

### Features

- feat: two-button capture, gallery EXIF import, my-reports screen (#138) (d329673)

## [0.11.0] - 2026-11-08

### Features

- feat(i18n): string catalog, plural rules and bidi isolates (infrastructure) (#148) (6af42b9)

## [0.10.0] - 2026-11-08

### Features

- feat: manually entered municipal API credentials in encrypted settings (#128) (54661e5)

## [0.9.7] - 2026-11-08

### Other changes

- ci: add bounded privacy guard (advisory mode) (#146) (c31da31)

## [0.9.6] - 2026-11-08

### Other changes

- test: stubbed offline test for scripts/city_readonly_check.py (#142) (4d691de)

## [0.9.5] - 2026-11-08

### Other changes

- ci: baseline issue/reason fields, wiki-sync persist-credentials false (#137) (#145) (8494d62)

## [0.9.4] - 2026-11-08

### Other changes

- chore: re-pin vulnerability scan to v1.0.9 (#139) (c186839)

## [0.9.3] - 2026-11-08

### Other changes

- build(deps): bump certifi from 2025.11.12 to 2026.10.18 (#123) (6d11b5f)

## [0.9.2] - 2026-11-08

### Other changes

- ci: pipefail + --check on the python smoke gate; checklist pipe/GITHUB_TOKEN/atomicity clarifications (Tab #131 finding) (#135) (fa25fd3)

## [0.9.1] - 2026-11-08

### Other changes

- build(deps): bump filelock from 3.20.0 to 4.2.1 (#122) (5df3bc4)

## [0.9.0] - 2026-11-08

### Features

- feat: municipal taxonomy parity - captured catalog asset, fingerprint loader, category mapping (#101) (d7ec942)

## [0.8.4] - 2026-11-08

### Other changes

- chore: add weekly OSV vulnerability scan via dependency-inventory (#120) (1402f44)

## [0.8.3] - 2026-11-08

### Other changes

- ci: test-evidence artifacts (JUnit+JaCoCo, emulator screen recording, per-test screenshots) (#118) (8d8a39b)

## [0.8.2] - 2026-11-08

### Other changes

- docs: review-lessons checklist in CONTRIBUTING (#131) (602096e)

## [0.8.1] - 2026-11-08

### Other changes

- build: hash-locked Python tooling requirements (#130) (9945c8d)

### Security

- Python tooling requirements are hash-locked: `requirements-lock.txt` pins every package, transitive ones included, with sha256 hashes, generated from the unchanged `requirements.txt` pins. The Scorecard guard now checks the lock (exact pins, hashes, generating command, input pins) and install commands in Markdown code and Python scripts; regeneration in docs/DEPENDENCY-LOCKS.md. The workflow install moves to the lock in a separate maintainer change. (#70)

## [0.8.0] - 2026-11-08

### Features

- feat(ui): bottom navigation with Settings, debug-only demo gate, consistent RTL alignment (#112) (ee8384a)

## [0.7.2] - 2026-11-08

### Other changes

- ci: maintainer-approved read-only city checks (#119) (0468368)

## [0.7.1] - 2026-11-08

### Other changes

- registry: require https baseUrl when an API key is set (#117) (692f433)

### Security

- `VehicleRegistryConfig` now requires an https `baseUrl` when an `apiKey` is set, so the key header is never sent in plaintext; the rejection message carries neither the key nor the URL. A config without a key is unchanged. (#114)

## [0.7.0] - 2026-11-08

### Features

- feat(registry): read-only data.gov.il vehicle lookup client (#113) (6ad6ad5)

### Added

- Read-only data.gov.il vehicle registry lookup client (`registry/VehicleRegistryClient.kt`): plate validation, typed found / not-found / error result, rate limit and in-memory TTL cache, optional API key header. Not wired into the UI yet. Dataset and fields in docs/VEHICLE_REGISTRY.md. (#102)

## [0.6.4] - 2026-11-07

### Other changes

- Sync layout kit: NUL-safe ls-files, tracked-set required checks, no persisted credentials (#95) (3709e2a)

## [0.6.3] - 2026-11-07

### Other changes

- Add repo layout contract and CI enforcement (#93) (9eff2f4)

## [0.6.2] - 2026-11-06

### Other changes

- build(deps): bump com.google.devtools.ksp from 2.3.12 to 2.3.13 (#85) (831afd5)

## [0.6.1] - 2026-11-04

### Other changes

- docs: refine ledger migration proof and crash recovery phases (#91) (c9cfb90)

## [0.6.0] - 2026-11-04

### Features

- feat: add ledger key envelope and Keystore custody (not wired yet) (#90) (9dc0563)

## [0.5.1] - 2026-11-04

### Other changes

- docs: design encrypted report ledger and safe migration (#89) (d5365e8)

## [0.5.0] - 2026-11-04

### Features

- feat: add approved public PayPal Sponsor button (#87) (849ef89)

## [0.4.27] - 2026-11-01

### Other changes

- Toolchain migration: AGP 9.5.0 + Gradle 9.8.2 + compileSdk 37 + okhttp/mockwebserver 5.5.1 (#81) (#82) (49d2e66)

## [0.4.26] - 2026-10-30

### Other changes

- ci: skip heavy jobs on docs-only PRs, add concurrency, caching and weekly full run (#80) (9f15747)

## [0.4.25] - 2026-10-30

### Other changes

- Add regression guard to existing OpenSSF Scorecard workflow (#74) (a6ecef0)

## [0.4.24] - 2026-10-29

### Other changes

- docs: add CI status badge(s) to README (#78) (b6833b7)

## [0.4.23] - 2026-10-29

### Other changes

- Add CODEOWNERS (#76) (d496db9)

## [0.4.22] - 2026-10-29

### Other changes

- Add code of conduct and accessibility statement (#69) (f1afdaf)

## [0.4.21] - 2026-10-29

### Other changes

- Merge pull request #67 from reihlinstinct/ci/run-summary-v12 (4191a32)
- ci: step summary v19 - coverage map checks filtered to nonempty strings (96d61c8)
- ci: step summary v18 - docstring states the self-test stop condition (8ea4bee)
- ci: step summary v17 - edge-case audit: deletion verdict needs after, empty log row, payload shape guards (6af8c6e)
- ci: step summary v16 - accurate no-range reason for deletion pushes (946b92c)
- ci: step summary v15 - push range uses payload after SHA, ignore deletions (6470ed7)
- ci: step summary v14 - recognize quoted job ids (08860cd)
- ci: step summary v13 - job headers with trailing comments, clear current on unknown job keys (d12d639)
- ci: step summary v12 - log-row helper, jobs-block parser fix (0a2dffa)

## [0.4.20] - 2026-10-29

### Other changes

- Merge pull request #65 from reihlinstinct/ci/64-run-summaries (99cb783)
- ci: parse git output as bytes and order name-scalar checks (#64) (c9f59ce)
- ci: keep the forged-row self-test free of literal hosts (#64) (bd9cecf)
- ci: parse plain-scalar YAML comments out of job display names (#64) (1ba47aa)
- ci: close U+2028/U+2029 log-split injection in summaries (#64) (e3c6c05)
- ci: escape HTML in summary text and diff PR base...head (#64) (412fb42)
- ci: harden summary rendering, pin job permissions, fix maps (#64) (f8c0d27)
- ci: align run_summary.py and coverage maps with review findings (#64) (d8212fc)
- chore: update run_summary.py to canonical v3 (60d62a6)
- ci: add a run-summary job to every workflow (#64) (9d0c036)

## [0.4.19] - 2026-10-29

### Other changes

- Pin actions/checkout to full SHA in wiki-sync, fix design doc reference (#62 follow-up) (#63) (25ce9ae)

## [0.4.18] - 2026-10-29

### Other changes

- Wiki pilot: Hebrew user guide in docs/wiki/ + sync workflow (#61) (#62) (95e2404)

## [0.4.17] - 2026-10-28

### Other changes

- ci: pin runs-on to ubuntu-24.04 (#59) (58401d2)

## [0.4.16] - 2026-10-28

### Other changes

- ci: rebase release commit onto latest main before tagging and pushing (#55) (9261068)

## [0.4.15] - 2026-10-28

### Other changes

- docs: distinguish Gradle runtime and wrapper bootstrap versions (#52) (#53) (2bc15e3)

## [0.4.14] - 2026-10-28

### Other changes

- build(deps): bump com.google.crypto.tink:tink-android (#48) (c79b131)

## [0.4.13] - 2026-10-28

### Other changes

- build(deps): bump org.jetbrains.kotlinx:kotlinx-coroutines-android (#47) (4041114)

## [0.4.12] - 2026-10-28

### Other changes

- build(deps): bump org.json:json from 20240303 to 20260814 (#50) (987f1ca)
- build(deps): bump github/codeql-action/upload-sarif (#49) (f47a3db)

## [0.4.11] - 2026-10-22

### Other changes

- docs: label, milestone and issue-order scheme (#43) (d0a67c0)

## [0.4.10] - 2026-10-22

### Other changes

- ci: fix unit-test coverage report (deviceless JacocoReport task) (#42) (6dd2f94)

## [0.4.9] - 2026-10-22

### Other changes

- ci: test-run summaries with per-test detail in every CI job (#41) (f07e5fc)

## [0.4.8] - 2026-10-22

### Other changes

- test: regression check - release.yml must push the tag explicitly (#39) (83b35ed)

## [0.4.7] - 2026-10-22

### Other changes

- build(deps): bump pillow from 12.3.0 to 13.0.0 (#30) (1564de0)

## [0.4.6] - 2026-10-22

### Other changes

- ci: add python tooling smoke test (venv + synthetic intake suite) (#37) (69faeff)

## [0.4.5] - 2026-10-22

### Other changes

- build(deps): bump ossf/scorecard-action from 2.4.4 to 2.5.0 (#31) (21d44c9)

## [0.4.4] - 2026-10-22

### Other changes

- build(deps): bump kotlin to 2.4.21, ksp to 2.3.12, room to 2.8.5 (curated compatible set) (#35) (772e831)

## [0.4.3] - 2026-10-22

### Other changes

- build(deps): bump androidx.fragment:fragment-ktx from 1.8.6 to 1.9.1 (#24) (837a875)

## [0.4.2] - 2026-10-22

### Other changes

- Update release.yml (#34) (9d60ffe)

## [0.4.1] - 2026-10-22

### Other changes

- build(deps): bump github/codeql-action/upload-sarif (#16) (cf45bae)

## [0.4.0] - 2026-10-22

### Added

- Offline OCR development preview: on-device plate recognition candidates with manual review; no cloud photo analysis.
- PRPKG2 encrypted intake prototype (Tink ECDSA/ECIES), synthetic transport demo and offline receiver reference.
- Keystore AES-GCM encrypted reporter settings (first name, last name, phone, ID, email), no plaintext fallback or backup.
- Room ledger with stable report IDs, original hashes and review binding.
- Documentation set: DESIGN, ENCRYPTED_INTAKE_PROTOCOL, OFFLINE_OCR, OFFLINE_RECEIVER, RELAY_OPTIONS, RELEASE_CHECKLIST, ARCHITECTURE with Mermaid diagrams.
- Repository security baseline: Dependabot (gradle, github-actions, pip), CodeQL default setup, OpenSSF Scorecard, secret scanning with push protection, private vulnerability reporting, SHA-pinned workflows.

### Notes

- Development preview only: no live transport, no municipal endpoint or credentials in the client, no production keys.

<!-- stable submission refresh 2026-12-09 -->
