# Stable-only municipal writes: proposed intake and cutover

Design for review. No production workflow, Shortcut, account, or credential changes in this slice. Addresses the external-writer condition tracked in [#616](https://github.com/reihlinstinct/parking-reporter-app/issues/616), under the existing activation gates in [#598](https://github.com/reihlinstinct/parking-reporter-app/issues/598).

## Decision to review

Use one durable queue and one authorized municipal writer. Every other producer supplies an immutable candidate through its approved intake; it cannot create a city case. Keep the pinned Stable executor, admission checks, approvals bound to exact inputs, private history reconciliation, original/photo reservations, and no-replay journal. A ready item and a writer claim are separate records. A producer acknowledging intake may say “queued,” not “filed.”

Do not infer that all writers are coordinated from a send instruction, an idle queue, a repository concurrency group, or the absence of a receipt. Do not weaken the current attestation in preparation for the cutover. A configuration record is evidence only when it is tied to a verified, current writer inventory and to controls that enforce that inventory.

```mermaid
flowchart LR
    P[Approved photo intake] --> Q[Private immutable queue]
    S[Approved Shortcut intake] --> Q
    Q --> A[Exact payload admission and current writer-mode check]
    A --> C[Stable: atomic writer claim and exact issue reservation]
    C --> M[Municipal create and attachment]
    M --> J[Durable private journal]
    J --> R[Status and receipt reconciliation]
    J -->|Outcome uncertain| H[Hold for reconciliation, no replay]
```

## Producer contract

- Admit only a narrowly authorized producer. It receives enqueue and own-item status access, never dispatch access, the execution credential, or broad queue-read access. Preserve the existing approval policy: enrollment grants intake, not approval to file arbitrary data. Revalidate approval against the exact payload immediately before execution.
- Make acceptance durable before confirming queueing. Use an immutable request identity for duplicate delivery and keep it distinct from the existing issue/photo identities. An identical redelivery returns the original queue status. A reused request identity with different bytes is rejected, not overwritten. Reconcile different intake sources through the existing effective issue/photo policy, not source arrival order.
- Keep photos, identifiers, locations, and customer data in the authorized private store. Opaque queue keys and bounded redacted states are sufficient outside it. No input or raw response content in public workflow output. A readable case number is distinct from the initial WebCase receipt, and completed attachments are reported separately from create acceptance.

## Consumer contract

- Treat the store's atomic claim as authoritative; repository workflow concurrency is only defense in depth. Pin the private queue revision and verify writer mode and exact source as part of admission. One worker may claim a pending record; simultaneous workers, duplicate deliveries and competing claims must not cause a second write.
- A claim that entered the external-write boundary must not be released by a clock, by a deployment, or by a restarted process. Record the durable write-intent state before the external effect. Timeout, ambiguous acknowledgment, or failure to persist a receipt retains the hold. Reconciliation can record proved acceptance or proved non-intake under the existing recovery policy. No ambiguous create is automatically sent again. A photo follow-up can only target the already known exact case and follows its own existing approval and journal rules.
- A read or coordination error leaves the queue unchanged or the item held, as appropriate. It must not fall through to a legacy writer. Keep the existing protected source, egress and execution checks. This plan does not change the municipal API contract or transport.

## Rollout, proof, rollback

1. Inventory every capable writer and actual deployed revision, not only routes that recently ran. Confirm the app's live build and any independent/manual writer scope. Record proof and identifiers privately. If the inventory cannot be proved, retain the current route and explicit fence. Review this design before implementing an inactive queue/claim slice.
2. Build and independently review offline with mock transport. Require tests for two producers enqueueing the same case, two consumers racing, malformed or stale configuration, pre-effect failure, crash on either side of create acceptance, restarted and stale workers, accepted create with missing number, attachment failure, and private-data redaction on error paths. Make lost-response tests assert one municipal create call and an unreleased uncertain state.
3. Authorize the migration separately. Verify the actual installed producer is enqueue-only, with direct-write capability removed or operationally disabled through an approved control. Prove older direct writers cannot submit and no previous operation is in flight. Reconcile the existing journal and queued items before cutover. An exported Shortcut snapshot alone is not proof of installed runtime behavior. A prospective live smoke test is a separate, explicitly approved operation; normal PR CI stays offline.
4. Only after independent exact-head review and green CI, record an approved writer inventory and activation revision. In that mode the automatic coordination proof replaces the ad hoc question, without accepting a caller-supplied assertion as proof. An unverified or drifting inventory fails closed. Roll back by stopping dequeues, keeping already-started requests held, and reconciling the queue and journal before re-enabling anything. Never reactivate a direct writer alongside Stable as a rollback shortcut.

## Open before implementation

- Verify the deployed Shortcut revision, update authority and whether its existing interface can accept a private enqueue receipt without losing per-photo and per-case status.
- Select a private authenticated queue/store path with atomic claims and an independently verified way to enforce single-writer mode. Do not ask producers to carry the present production write credentials into the queue.
- Agree on who owns enrollment, rollback and blocked-item reconciliation; no unattended cutover until those duties are assigned.
