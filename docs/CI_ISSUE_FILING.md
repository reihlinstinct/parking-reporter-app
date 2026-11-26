# CI issue filing integration candidate

This adds an explicit version-3 encrypted package mode to the existing main-only, source-guarded, VPN batch worker. It does not activate a branch, change repository variables or perform a filing. The legacy package modes and original claim paths remain unchanged.

## Boundaries

- Package byte, signature, image, EXIF and immutable outer-pin checks reuse the existing reader. Version 3 requires one original per case and explicit nonvehicle issue approvals. Parking cannot enter this route.
- The controller recomputes the keyed identity from the actual normalized report, original and stable issue ID. Caller-supplied admission must match, and unexpected admission keys refuse.
- Every case is checked for a bound Warning before any case effects. An acknowledgment is exact data bound to original, issue, manifest and immutable history snapshot. The trusted operator still owns approval and must obtain conscious intent, not manufacture it from file contents.
- The existing CI encryption secret derives a separate identity key through a fixed HMAC domain. No new secret is generated or persisted. Losing or rotating that existing secret requires an independently reviewed migration. Historical records with another key ID refuse. This custody reuse is a review boundary, not an assertion of approval.
- Both complete immutable private trees are inspected. Existing encrypted single/aggregate parking claims are authenticated and classified slot by slot. Old nonparking records without a resolvable issue ID, unknown matching aliases, unsupported live journals, corrupt objects and mismatches refuse.
- Exact archived complete report/receipt pairs must match an authenticated claim. Known summary-email aliases must bind the original and WebCase. Matching tracked photo objects require the same canonical pair. Relevant legacy ledger entries remain unresolved and refuse, rather than silently mapping by a photo alone.
- New issue claims use a separate `api-issues/` namespace with the existing encrypted create-only/exact-CAS transport. Existing original claims are never overwritten, removed, extended or resumed.
- Full private path/object trees are fenced. Only an exact ciphertext Git blob acknowledgment from this run advances its expected issue path. Changes to any other object or the ledger stop execution. Unknown persistence poisons the claim instance and preserves its hold.
- Existing main SHA, source checks, actor, expiry, shared writer lane, VPN guards, bridge-only reporter identity and encrypted evidence cleanup remain in force. The version-3 confirmation is explicit and cannot be inferred from an older package.

## Evidence and remaining qualification

Local full Python discovery: 530 tests, zero failures, one existing skip, using a real JDK. An initial local discovery lacked javac on PATH and failed that explicit prerequisite; the corrected run passed. Targeted offline integration uses a real temporary Git snapshot, authenticated encrypted old claim, recomputed identity, Warning, exact acknowledgment, synthetic municipality, encrypted CAS backend, write fence and a refused second attempt. No live service is used by these tests.

A separate read-only private-history check classified the two intended evidence sets without changing their refs or making a claim or municipal request. Those private identifiers are not included here.

This candidate still requires independent review of complete adapter coverage, key derivation/custody, worker wiring and fault behavior, followed by required exact-head checks and qualified main integration. Parent core changes have their own review and qualification. No local test, acknowledgment file or successful read-only scan is permission to activate or replay an accepted/uncertain case.
