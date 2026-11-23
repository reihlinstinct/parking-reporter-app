# Native multi-report submission

Status: implemented native flow with a **disabled production send gate**. The
synthetic UI E2E is implemented but has not yet been executed; the production transport is a
separate open coordination item (below). This document authorizes no live
municipal case.

## What the user asked for

Several reports (several municipal cases) filed natively from the app in one
flow: intake of several photos, per-report review, one send action, per-report
durable receipts and history. This is distinct from the CI/API batch lane
(`ApprovedReportBatchBridge`, several approved reports in one process) and from
multi-photo reporting (several photos attached to ONE case, issue #754).

## Flow

1. **Intake.** Home "upload several photos" (system multi-picker) or a
   multi-image share (`ACTION_SEND_MULTIPLE`, content:// only, like the
   single-share rule). Every photo becomes its OWN ledger draft through the
   unchanged `reserveChecked` path; a duplicate or unreadable photo is dropped
   (copy deleted, one note) and never blocks the rest. Photos with GPS raise
   ONE consent dialog for the whole selection, never one per photo. A batch
   journal (`BatchJournalStore.create`) records the ordered report ids.
2. **Review.** The batch screen lists one row per report; a row opens the
   unchanged review screen and returns to the batch. Send-all enables only
   when every remaining report is ledger-ready (`reviewedDigest != null`).
3. **Send.** One user action, ONE device-credential unlock for the whole
   batch (documented choice: the batch is the single confirmation, matching
   the per-submit unlock rule at batch granularity). `BatchSubmitter` sends
   sequentially in journal order through the unchanged
   `SubmissionCoordinator`/`SubmissionStateMachine` path — one case per
   report, per-report durable state files exactly as today. The municipal
   client of each report is wrapped in the existing `GatedMunicipalClient`
   (#548/#558): every create/attach first needs the shared-journal
   authorizer for that report, and an ambiguous failure poisons the gate.
4. **Receipts and history.** `BatchJournal` persists intent BEFORE the first
   network call per report and the outcome right after (atomic tmp+rename,
   fail-closed reads). Sent reports appear in the existing history screen
   unchanged, from the authoritative per-report state files.

## Receipt semantics (fail-closed)

- Journal order only; no skip, reorder or parallel sends.
- `sent` is never replayed, even across runs.
- The first non-success outcome stops the run:
  - `uncertain` (municipal review needed / API failure / local crash): the
    city may have written something. Never auto-retried by the batch and
    never skipped past; the report's own state file is authoritative for
    reconciliation, exactly like the single-report flow.
  - `blocked` (certain pre-network refusal): retryable only by a NEW
    explicit send-all tap, never by the same run.
- An entry found as `sending` at load means a crash mid-attempt; it is
  shown as an unknown outcome and reconciled only through the per-report
  state machine (short-circuit or refusal), never silently re-marked.

`BatchJournal` is the app's LOCAL receipt record ONLY. It is not cross-runner
or cross-device dedupe and not municipal case history; the shared remote
journal stays authoritative for the batch lane, and the city-returned
identifiers stay in the per-report submission state files.

## Production gate and the missing remote-journal transport

`AppShell(batchAuthorizerFactory = null)` in production (MainActivity passes
nothing): the send-all action renders disabled with a visible note, and
`submitBatch` refuses even if invoked. Enabling production sending requires a
reviewed transport implementing the EXISTING interface:

```kotlin
fun interface BatchWriteAuthorizer {
    fun authorize(operation: String, reportId: String, sequence: Int, outgoingSha256: String?): Boolean
}
```

Semantics the transport must keep (already enforced by `GatedMunicipalClient`):
`true` only when the shared remote batch journal (Python controller /
encrypted CAS lane) durably acknowledged THIS exact write intent; one
`create` (sequence 0) plus strictly increasing `attach` sequences per report;
attach always targets the case the gate's own CreateCase returned; any
refusal, transport error or ambiguous write poisons the gate.

Open coordination deltas (publisher owns scripts/workflows/auth contracts):
- Transport shape from the app to the shared journal (local HTTP? stdio
  bridge? bound service?) — undecided; no app code assumes one.
- Whether the shared journal needs per-report app-generated `reportId`
  (ledger stableId) registration before intents.
- The production enable flip itself (who passes the authorizer factory).
- One device unlock per batch is the implemented UX; flag if the owner wants
  per-report unlocks instead.

## Tests

These are test implementations, not execution results. Main and Android-test Kotlin
compilation passed in preparation; new JVM tests and device execution require
independent CI qualification and actual screenshot inspection.

- JVM: `BatchJournalStoreTest` (durable round-trip, fail-closed reads,
  atomicity, id rules), `BatchSubmitterTest` (order, stop-on-failure,
  no-replay, crash reconciliation, concurrent-run refusal),
  `GatedBatchFlowTest` (per-report authorization order, own-case attach,
  poison after ambiguous failure, zero-write short-circuit).
- Device (`MultiReportSubmissionDeviceTest`, real AppShell, loopback
  MockWebServer): two reports sent sequentially with per-report receipts,
  gate intents and authoritative state files; an uncertain second report
  stops the batch and is never retried (request counts prove it); send-all
  disabled without the transport.
