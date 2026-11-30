# CI issue filing integration candidate

This adds an explicit version-3 encrypted package mode to the existing main-only, source-guarded, VPN batch worker. It does not activate a branch, change repository variables or perform a filing. The legacy package modes and original claim paths remain unchanged.

## Boundaries

- Package byte, signature, image, EXIF and immutable outer-pin checks reuse the existing reader. Version 3 requires explicit nonvehicle issue approvals. A case carries one original, or two to five originals in the multi-original shape described below. Parking cannot enter this route.
- The controller recomputes the keyed identity from the actual normalized report, original and stable issue ID. Caller-supplied admission must match, and unexpected admission keys refuse.
- Every case is checked for a bound Warning before any case effects. An acknowledgment is exact data bound to original, issue, manifest and immutable history snapshot. The trusted operator still owns approval and must obtain conscious intent, not manufacture it from file contents.
- The existing CI encryption secret derives a separate identity key through a fixed HMAC domain. No new secret is generated or persisted. Losing or rotating that existing secret requires an independently reviewed migration. Historical records with another key ID refuse. This custody reuse is a review boundary, not an assertion of approval.
- Both complete immutable private trees are inspected. Existing encrypted single/aggregate parking claims are authenticated and classified slot by slot. Old nonparking records without a resolvable issue ID, unknown matching aliases, unsupported live journals, corrupt objects and mismatches refuse.
- Exact archived complete report/receipt pairs must match an authenticated claim. Known summary-email aliases must bind the original and WebCase. Matching tracked photo objects require the same canonical pair. Relevant legacy ledger entries remain unresolved and refuse, rather than silently mapping by a photo alone.
- New issue claims use a separate `api-issues/` namespace with the existing encrypted create-only/exact-CAS transport. Existing original claims are never overwritten, removed, extended or resumed.
- Full private path/object trees are fenced. Only an exact ciphertext Git blob acknowledgment from this run advances its expected issue path. Changes to any other object or the ledger stop execution. Unknown persistence poisons the claim instance and preserves its hold.
- Existing main SHA, source checks, actor, expiry, shared writer lane, VPN guards, bridge-only reporter identity and encrypted evidence cleanup remain in force. The version-3 confirmation is explicit and cannot be inferred from an older package.

## Evidence and remaining qualification

Test counts from an earlier full local discovery are not carried here; the exact-head CI run is the evidence. History scanning now authenticates single and multi-original accepted archive records (`accepted-claim.json`), so a stored multi-original nonvehicle issue no longer stops later single-original issue runs. Targeted offline integration uses a real temporary Git snapshot, authenticated encrypted old claim, recomputed identity, Warning, exact acknowledgment, synthetic municipality, encrypted CAS backend, write fence and a refused second attempt. No live service is used by these tests.

A separate read-only private-history check classified the two intended evidence sets without changing their refs or making a claim or municipal request. Those private identifiers are not included here.

This candidate still requires independent review of complete adapter coverage, key derivation/custody, worker wiring and fault behavior, followed by required exact-head checks and qualified main integration. Parent core changes have their own review and qualification. No local test, acknowledgment file or successful read-only scan is permission to activate or replay an accepted/uncertain case.

## Multi-original nonvehicle issues

Issue packages may contain multiple exact original/approved-photo pairs for a nonvehicle
request. Vehicle bindings remain single-original. Each pair is classified independently
against the same two immutable complete history snapshots. A fresh pair is admitted only
when no relevant alias exists; unknown or mismatched historical aliases refuse. Reuse of
any member requires the exact warning bound to the entire ordered manifest and combined
history digest. The primary original is only the warning locator, never the whole evidence.

Multi-original nonvehicle identity uses a separate HMAC domain and the explicit stable issue
ID. Reordering or extending evidence changes the manifest binding, not that logical issue
slot. Existing single-original journals with that same stable ID also hold multi-original
execution, and a later single-original request checks the same historical stable ID. The
caller must preserve that stable ID and independently establish owner authority. No field in
the package creates consent.

One create-only encrypted issue journal owns every original/photo and all progress. The
adapter deliberately does not reserve the same logical journal repeatedly as if each image
were a separate issue. Every approved image is attached once, in approved order. Unknown
claim acknowledgment, create or attachment outcomes stop with no automatic resume/retry.
All unchanged source/private-tree CAS, VPN and receipt/archive checks remain mandatory.
Legacy single-original paths and schema1/2 vehicle rules are not upgraded implicitly.

Synthetic package/byte-staging/history/actual-worker tests cover a previously used photo
plus a fresh second original, changed evidence binding, unknown aliases, same stable issue
with changed evidence, one logical claim, complete attachments and second-attachment
uncertainty preserving the first receipt. This is not live service or saved-source proof.

Review fixback: batch admission also rejects repeated nonvehicle stable IDs even across
single/multi identity domains, before preflight. Outgoing-only references without the matching
original are intentionally unresolved aliases, not automatically harmless reuse. History
classification is cached for immutable snapshots, not freshly rescanned per effect; the full
live private-tree WriterFence is the actual movement guard. Synthetic tests cover both
single/multi historical directions, reordered evidence hold, both mixed-batch orderings and
real-worker second-attachment uncertainty with durable accepted-case/first-photo progress.

Nested accepted archives support complete nonvehicle multi-original manifests only when
all ordered originals/photos and every attached-progress entry match the authenticated
complete issue record. Legacy scalar photo/hash fields remain anchors for the first pair;
each history scan validates the exact current original's nested bytes. Flat legacy archive
and vehicle shapes remain single-original. Missing/reordered progress, unknown aliases,
extra evidence or conflicting hashes remain held, never treated as harmless reuse.
