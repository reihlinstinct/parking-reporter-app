# One run for several municipal cases, no filing PR

## Target

One owner-initiated, main-only workflow dispatch receives an immutable private
commit/path and the exact encrypted package digest, with a short expiry. It
builds the standalone JVM bridge once, starts the VPN once, logs in once, and
files the approved reports sequentially as separate municipal cases. Filing
requires neither a source edit nor a PR nor a temporary branch. Normal code
changes still require green CI and independent exact-head review.

A queue event may later invoke the same worker. It must not weaken the actor,
source, approval or immutable-package boundary. A queue upload alone is not
proof of permission to send. Direct dispatch is the first target, not an
unreviewed public queue endpoint.

## First slice, inactive

`approved_case_batch.py` is a dependency-injected controller, with no CLI,
credentials, live trigger or concrete batch bridge. It freezes 1..20 individual
approved trial JSON documents. It deliberately starts with existing sidewalk
vehicle reports, one approved JPEG each. Other topics, shared originals and
multiple attachments remain future work, not silently mapped to sidewalk.

It shares `two_car_ci.execute_reserved`, so the accepted-WebCase receipt and
write-ahead no-replay state machine are identical to the proven single-case
route. The original single-case `execute` still preflights and reserves once.

Ordering is strict:

1. Validate all exact JSON pins, reports, original/outgoing hashes, and duplicate
   original/crop/text/report identities. Reject the whole batch on any error.
2. Reconcile existing private claims and legacy photo/text aliases under the
   same exclusive writer fence used by every other live writer.
3. Prepare every report/photo and check the live category before the first city
   write. The future adapter must retain every approved payload/photo binding
   and use one authenticated client, not silently reuse only the last report.
4. Create all existing-namespace original-photo claims durably. The claim
   factory must return the production create-once/CAS `PrivateTrialClaim`.
   No parallel private history or per-run-only dedup database is permitted.
5. Sequentially write creating intent, create exactly once, persist the actual
   accepted receipt, write attaching intent, attach exactly once and save
   completion. Recheck expiry, source and route before each city operation.

All claim conflicts, uncertain persistence, create errors and attachment errors
stop the whole run immediately. Earlier completed receipts stay complete;
untouched cases stay reserved. A crash never releases any identity. No automatic
resume, rerun, claim deletion, replacement case or attachment backfill is added.
A rerun must fail on its prior reservations, including an unstarted last case.

The controller is not itself authority evidence. The orchestrator must ground
each exact report in the owner's approved scope and validate original/package
bytes and full JPEG decode before passing any data here. None of the synthetic
results are a live municipal filing or a claim that the route is activated.

## Remaining slices before use

- A multi-case JVM bridge that checks each approved payload and photo, verifies
  live subject metadata once and preserves case-to-photo binding for all cases.
- An encrypted outer package staging contract with per-case subdirectories and
  digest checks, using existing original claims and legacy reconciliation.
- A main-only dispatch workflow without temporary submission refs. It needs the
  existing shared concurrency group, narrow execution environment, exact green
  source check, actor/run-attempt checks, approval expiry and VPN write guard.
  Never use pull_request or workflow_run to execute untrusted report artifacts.
- Per-case encrypted receipts and a final encrypted batch summary, including
  accepted-but-photo-uncertain and reserved-but-not-started states. Public logs
  contain constant status only. Private report preservation and confirmation
  email matching remain per case.
- Synthetic transport/workflow tests and normal review before activation. No
  previously accepted photo is reused as a live test. No batch dispatch is
  performed merely to prove infrastructure readiness.

The single-report fallback remains available and rollback PR #683 is untouched.

## Stacked package/transport/dispatch implementation

The next slice adds `ApprovedCaseBatchBridge`, the strict flat ZIP loader,
read-only current archive/ledger reconciliation and the main-only worker and
workflow. These are still default-off: the repository variable
`APPROVED_BATCH_ROUTE_ENABLED` must equal `APPROVED_BATCH_V1`, both before
execution secrets and inside the worker. This PR does not set that variable.

The package contains `manifest.json` with `schemaVersion: 1` and `cases`.
Each case gives `trialSha256`, `originalSha256`, `outgoingSha256`; its three
files are `cases/000/trial.json`, `cases/000/original.jpg`, and
`cases/000/photos/approved.jpg`, followed by001 and so on. Inventory is exact;
no author path, URL, script, directory entry, link or extra file is accepted.
Original bytes and outgoing bytes are checked separately. The JVM fully decodes
every approved JPEG during whole-batch preflight. Files are written only into
validated report-ID subdirectories, never extracted from archive paths.

The worker reads fixed private main/106-ledger refs and complete recursive tree
metadata, then fetches only canonical JSON, encrypted claims and matching image
candidate blobs in one Git request. It never checks out or executes repo files
and inherits no unrelated secrets. It checks every historical canonical JSON
scalar/hash, exact tracked-image candidate and encrypted API claim
for original/transformed/exact-text aliases. These are conservative holds, not
completion inferences. Corrupt/unreadable state and an additional unsupported
live journal stop the run, never become empty history. The refs must remain
unchanged until reservation starts; the shared exclusive writer fence then
protects the reservation/write sequence. Claims stay in `api-trials` under the
existing original hash, using create-once then exact-SHA CAS. Nothing is seeded.

The default-off workflow performs only the standalone JVM build, locked tooling,
one VPN setup, one main-only batch worker and encrypted evidence cleanup. It
uses the existing `live-emulator-e2e` concurrency group. Public dispatch inputs
are opaque package pointers/digests and expiry/fence confirmation, never report
text, plates, contact details or credentials. Failed/ambiguous runs cannot be
re-run as a new attempt. Per-case encrypted durable claims remain the source of
truth even if the final summary or artifact step fails.

Remaining before activation: exact-head independent review/green CI of all
slices, read-only readiness check against current private history, and a fresh
owner-authorized batch with genuinely new reports. No code review, synthetic
test, queue event or enabled variable supplies that report authority.

Read-only readiness found over2GiB of old images. The worker now computes Git
blob IDs directly from each validated original/outgoing byte sequence and checks
all historical tree entries for candidate matches. Identical bytes cannot have a
different Git blob ID. Any candidate is still verified with SHA256 before being
held, so Git SHA1 is a download filter, never the submission identity. It does
not download unrelated historical photos. A fresh selective fetch of the live
archive+ledger read899 objects/3,694,391bytes and completed reconciliation in4.2s
locally using synthetic nonmatching identities, with no claims or city requests.
This is a read-only plumbing check, not proof of a live batch submission.

Identity hardening: the reporter ID is required by the municipal contact flow,
so it still enters the filing step as an Actions secret and reaches only the
narrow JVM child environment. The worker removes all reporter/municipal identity
keys from its parent environment before OpenSSL or Git starts. None enter
command arguments or Git's explicit environment. Batch transport diagnostics
omit response bodies entirely, so city echo fields cannot copy reporter PII.
Public status remains constant; evidence upload accepts only encrypted archives.
Synthetic regression canaries verify the handoff, no output, ordering before
other subprocesses, excluded private-state tokens and encrypted-only upload.
This reduces inheritance/logging exposure; it is not a claim of memory erasure
or that environment variables are a secure enclave.

## Environment boundary, verified 21 November 2026

Live read-only inspection found `submission-no-review` has exactly one custom
branch policy, `submission/*`, and no required reviewer. This batch workflow is
main-only and therefore CANNOT run under the current environment policy, even
if its repository variable is enabled. This is an activation blocker, not a
reason to widen the existing single-report environment. No setting was changed.
The variable's live value could not be read with the available account scope;
default-off describes the source gate, not a verified live variable value.

Before activation, the owner must decide between a dedicated batch environment
scoped to main (preferred isolation from the existing submission lane) and a
reviewed widening of the shared environment. Either requires inspecting which
main workflows can name that environment, its reporter/private-token scope and
reviewer policy. A code merge or a successful synthetic test makes no such
account-policy decision. Do not provision secrets, widen branch policies or set
the route variable merely to make a readiness check green. Re-read live settings
after the owner's decision and before any execution. Until then preserve the
working single-report route and the separately archived old recovery source.

## Operational limits and evidence minimization follow-up

The recursive private-history scan stops on a truncated tree, more than 50000
entries or an 8 MiB metadata response. These are safe refusals but an archive-growth
cliff; inspect coverage/counts during readiness rather than treating all future
archive sizes as supported. The selective history Git store may reach 100 MiB.
Encrypted evidence excludes the root history.git store and input.zip* packages.
Per-case staged photos, encrypted history-check/receipt evidence and private
bridge diagnostics remain available for reconciliation. A shell exit trap removes
plaintext archives on tar, encryption and size-check failures, and partial
ciphertext is not published. Encryption is not a reason to retain unrelated
historical objects for 14 days. Successful tree metadata reads log only byte and
entry counts with the fixed limits, never paths or record identifiers. Refused
truncated/oversize trees still stop before history is treated as complete.

Batch scope remains sidewalk topic 1145 only, one outgoing JPEG per case. The
single-case lane's 1144/1068 support does not widen this worker or justify mapping
a non-sidewalk report to 1145. All cases still require exact approved inputs,
current history reconciliation and explicit execution authority.

History metadata refusals emit only fixed reason tokens (`BYTE_LIMIT`,
`ENTRY_LIMIT`, `TRUNCATED`, `INVALID_SHAPE`, `EMPTY_TREE`, `INVALID_JSON`)
before the generic no-replay stop. No path, identifier or raw exception is
printed. Archive inventory and cleanup regressions run in repository CI.


### 23 November continuity update (#818)

The environment finding above is historical, not current activation state. A read-only inspection on 23 November found both `main` and `submission/*` policies. The qualified-source extension uses `submission/batch-<outer digest prefix>` within that existing scope, never widens policy, and requires the exact annotated tag object, trusted exact-head independent review and complete green technical checks. See [the operational contract](../SUBMISSION_BRANCH.md#qualified-batch-source-continuity). No code publication alone creates the qualified operational source pair.
