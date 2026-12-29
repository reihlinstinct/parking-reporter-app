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

## Multi-original nonvehicle issues

Issue packages may contain multiple exact original/approved-photo pairs for a nonvehicle
request. Vehicle bindings remain single-original. Each pair is classified independently
against the same two immutable complete history snapshots. A fresh pair is admitted only
when no relevant alias exists; unknown or mismatched historical aliases refuse. Reuse of
any member produces the warning bound to the entire ordered manifest and combined history
digest. In this Python lane an acknowledgment is optional: with none, the reuse is admitted
as a warning, reserves its journal, files, and records that warning on the claim record; a
matching acknowledgment yields the acknowledged-warning decision, and a mismatched one is
refused. An acknowledgment without verified transport lineage is refused before preflight.
The primary original is only the warning locator, never the whole evidence.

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

## Mixed same-original batch

The explicit version-3 package can contain a vehicle approval (`kind: vehicle`,
`stableIssueId: null`, verified real plate) and a plate-free infrastructure
approval (`kind: nonvehicle`, explicit stable issue ID). It does not use the
legacy distinct-vehicle sharedOriginals exception or change schema 1/2 rules.

Both new and previously authenticated originals can enter this controller.
Unknown legacy aliases still refuse. A nonvehicle member sharing the original
with another member takes the same Warning path as any other reuse, even if no
earlier historical claim exists: without an acknowledgment it warns, reserves
and files with the warning recorded on its claim record, and a supplied
acknowledgment must match exactly. An acknowledgment in a package is not owner
authority, which the caller must separately establish. Vehicle members never take
the Warning path: reused vehicle evidence with its own verified real plate is
admitted without a REUSED_PHOTO choice, and an acknowledgment attached to a
vehicle member refuses.

All bindings, histories and Warning decisions are checked before preflight.
One bridge preflight prepares the entire batch, then every issue reserves with
create-only encrypted CAS before the first CreateCase. A later reservation
conflict therefore prevents all creates. The reservations already made then
remain as reserved no-replay journal entries, so a same-package retry refuses
as same-issue-held until they are reconciled; nothing is silently replayed or
rolled back. Every effect checks the unchanged
source/write fence; an uncertain create or attachment stops without replay and
preserves earlier completed receipts. Original bytes and each approved outgoing
image remain exactly pinned. No fake plate is added to infrastructure payloads.

Synthetic worker entrypoint tests cover mixed previously used/fresh evidence,
missing acknowledgment, later reservation conflict and its no-replay residue,
and second-create uncertainty. Snapshot tests cover the refusal of a fresh
original whose hash matches only an unrelated issue journal.
They patch external source/transport ports, not the package reader, byte staging,
history decoder, identity binding, reservation controller or encrypted claim store.
This is not proof of a live municipal mixed submission, physical-device UI flow
or qualification of a saved operational source branch. No real report is needed
to test this change. Existing saved routes and their immutable source pins are
not updated by this PR. No screen or translation changed; native user-guide
updates are not applicable to this controller-only change.

## Multi-original issues in the reserve-all-before-create batch

A multi-original nonvehicle issue now takes part in the same batch flow as single-original issues. History classification uses the fresh-evidence mode for every member, same-package reuse is detected across any shared original, and a multi-original issue reserves its one logical journal (no municipal effect) in the same reservation pass. Only after every issue in the batch has reserved does the first CreateCase run, so a later reservation conflict still prevents all creates.

## Vehicle evidence from a completed legacy streetlight report

In explicit version-3 vehicle mode, historical streetlight category 1330 can
supply shared evidence only when an authenticated legacy claim binds the
original to a plate-free manifest, a complete municipal result, and an
acknowledgment for every approved attachment. A multi-photo sibling claim is
recognized only if its identity names another original in that manifest and
its decoded record matches the completed claim exactly. Archive cases still
need the existing exact report/receipt/photo correlation; unknown aliases and
uncertain legacy effects still hold. Absence of a plate alone never qualifies
an old report. No replay or change to a prior infrastructure reservation is
permitted.

The new vehicle reserves only through the existing create-only keyed issue
journal. Another attempt with the same original and normalized plate remains
held; the legacy batch routes and their original-based reservation keys do not
change. Worker tests use synthetic history, packages, and transport, not city
data or a live filing.

## Filing preflight

For a nonvehicle issue, use the schema's explicit stable issue ID and leave
out the vehicle plate field. Do not invent a plate for an infrastructure report.

Before dispatch, check the evidence against the current claims archive; do
not rely on memory or a prior run's result. Where reuse is detected, follow
the existing bound warning and acknowledgment contract in
[REPORT_IDENTITY_WARNING.md](REPORT_IDENTITY_WARNING.md). If history is
uncertain, stop for reconciliation; a reuse the contract permits as a warning
files with that warning recorded, and a mismatched acknowledgment stops.

### Staging a reused-photo package on a pinned source

Check the approved source revision before choosing a staging procedure. The
older Stable worker binds the acknowledgment to both history heads. Advancing
a history head to upload the carrier invalidates that approval, even if the
upload is the only change. On an approved older source whose downloader accepts
an immutable carrier commit off the history refs, stage there, read back the
exact encrypted bytes by commit, and confirm both history heads still match the
acknowledgment immediately before dispatch. Stop and rebuild from current
history if either head moved. Do not retry the stale package.

The scoped-transport worker has a different contract. Use the reviewed owner
staging helper, `scripts/stage_issue_ack_owner.py` (`stage_owner_upload(...)`,
exercised by `scripts/test_stage_issue_ack_owner.py`): the preselected carrier
path and its exact encrypted bytes must be the sole change in the verified
direct child of the approved archive head, and the approved ledger head must
still match. A readable detached carrier is
not a substitute on this worker. The synthetic worker tests cover the exact
carrier-only transition, refusal of a detached carrier or a moved ledger before
preflight and reservations, and refusal of a legacy acknowledgment with no
preselected path. Those refusals are pinned to their cause, not just their stage: the tests
assert the exact failure, stage and stop lines (`stage=execute`,
`reason=VALIDATION`, `STOPPED_RECONCILE_NO_REPLAY`) and then record where the
transport proof was entered and what it raised. A detached carrier raises
`additional archive changes after transport`, a wrong digest `pinned ciphertext
changed`, and an extra archive change `archive changed beyond the pinned upload`;
a moved ledger or a legacy acknowledgment passes the proof and is refused later,
on the rescan digest mismatch against the approved acknowledgment. The staging
call happens on every run that reaches the fetch, so it is only a sanity check. See #1109 for the regression and #1068/#1069 for the staged
transport contract.

Neither procedure changes the exclusive-writer, same-issue or no-replay checks.
Keep source, route, package readback and approval checks in place. A refusal or
uncertain result is not authority to rerun a case; reconcile its exact journal
first. No saved source pin or live route is changed by these tests and docs.

## Create diagnostics

For the explicit issue-batch controller, `APPROVED_ISSUE_EFFECT` lines carry only
fixed codes, in processing order. They do not contain case or report identifiers.

| Code | What it means |
| --- | --- |
| `CLAIM_UNVERIFIED` | A reservation or the pre-create journal write did not verify. A write may already have landed. |
| `PRE_SEND_GUARD_REFUSED` | The guard immediately before the bridge call refused. This case did not reach the create bridge. |
| `CREATE_BRIDGE_INVOKED` | The worker reached the create bridge call. It does not prove an HTTP request was sent. |
| `CREATE_ACK_UNVERIFIED` | The call failed or returned no attachable receipt. This does not establish non-intake. |
| `CREATE_ACK_VERIFIED` | The worker validated an attachable create receipt. It has not yet verified its durable copy or the photo attachments. |
| `CREATE_ACK_PERSIST_UNVERIFIED` | The receipt was validated, but its journal write did not verify. Reconcile the existing claim and receipt. |

The encrypted journal and exact receipt are still the source of truth. These
lines are best-effort diagnostics only; none is authority to retry or replay.

Before create diagnostics, the batch worker can also report fixed history reasons:
`HISTORY_HELD` for a matching prior identity, `HISTORY_INVALID_EVIDENCE` for a
refused history record or input, `HISTORY_MOVED` for a changed snapshot, and
`HISTORY_CAPACITY` for an inventory over the byte budget. Other failures retain
the existing reason. These codes describe future stops only; they do not resolve
older `VALIDATION` logs, prove submission, or authorize replay or claim release.
