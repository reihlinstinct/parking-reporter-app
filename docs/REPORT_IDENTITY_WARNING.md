# Revised report identity and evidence-reuse contract

Status: implementation contract based on the owner's latest design correction. This PR adds inactive pure Python/Kotlin identity and Warning policy, not persistence or UI activation. Existing
822/823 code is preserved for reference, not the chosen final product contract. No activation.

## Owner intent

One original photo can support several different complaints. For parking, duplicate identity
is original photo plus real normalized plate: same pair must not create another case; distinct
real plates can each create a case. For non-parking complaints there is no plate. An internal
synthetic issue identifier fills that identity role but is never sent as a municipal plate.
Reusing evidence for non-parking gives a Warning and permits conscious submission, not a hard
failure merely because the photo was used before.

## Identities, kept separate

- Evidence identity: SHA256 of untouched original bytes. Identical bytes keep the same identity.
- Vehicle issue identity: domain-separated keyed digest of evidence SHA plus normalized real
  plate and plate class. Real-plate verification remains independent from digest calculation.
- Nonvehicle issue identity: domain-separated keyed digest of evidence SHA plus an opaque
  persistent issue identifier. Category labels are not plates. One photo can contain multiple
  issues of one category, so category alone cannot be the entire issue identifier.
- Submission identity: stable logical issue identity plus immutable approved effect manifest.
  A rerun, crash, changed text, changed address or new package does not silently create a new
  logical issue. Explicit creation of another issue is a deliberate workflow action.
- Receipt identity: the municipality's returned case identifiers, preserved under the logical
  issue. Evidence shared by issues does not merge their receipts or progress.

## Warning and conscious reuse

A reused original is not itself a duplicate nonvehicle complaint. Admission produces a
structured Warning showing that evidence already belongs to prior issues. In this Python lane
the acknowledgment is optional: without one the request warns, reserves and files, and the
warning is recorded on the claim journal (it is not written into the receipt). An
acknowledgment, when supplied, must be bound to the reused original, new stable issue identity,
new manifest digest and current historical evidence snapshot; a mismatched one is refused, and
one without verified transport lineage is refused before preflight. A plain string claiming
approval is not proof of owner permission; the operator must ground permission in the owner's
request.

For this API-operated workflow, the owner has explicitly requested the separate infrastructure
complaint and has now specified conscious reuse with Warning. That permits preparing the
acknowledgment for this request, subject to the final reviewed schema and all normal gates.
A later request can create another issue under the same photo without pretending it is a
vehicle or requiring a new image. No persistent blanket waiver or invented plate is necessary.

For a human UI, show the Warning and require acknowledgment before submission. Do not label
this as a failure or require the user to alter the original. Do not downgrade unrelated errors.

## Durable holds, concurrency and uncertainty

Each stable issue gets a create-only durable reservation, followed by exact-revision CAS
progress. Concurrent attempts for the SAME issue contend for the same slot; only one can
proceed. Source/route/history admission precedes reservation. Creating and attaching intent
must acknowledge before the corresponding effect. An uncertain save, uncertain municipal
result or existing same-issue claim still holds and requires reconciliation. The Warning does
not mean automatically resending a case whose outcome is unknown.

Distinct issues on one original do not overwrite or reopen the original accepted claim.
An append-only parent evidence index can map original bytes to issue references, while each
issue owns its exact manifest/progress/receipt. Prefer deterministic issue slots and immutable
migration records over converting an accepted claim into a mutable aggregate.

## Backwards compatibility

Current raw-original claims remain immutable evidence and effect records. A reviewed read-only
resolver recognizes legacy single claims and shared aggregates, extracts their logical issues
and registers corresponding vehicle/nonvehicle aliases without changing old receipts. Legacy
records with insufficient identity stay unresolved, never silently declared absent. An explicit
nonparking Warning may acknowledge reused evidence, but cannot erase a known conflicting
same-issue receipt or pretend a corrupted source is valid. Unknown effect outcomes are reported
separately from harmless evidence reuse.

The old helper's seeded photo-plus-plate identity already exists. Do not introduce a second
incompatible interpretation or claim it was never implemented. Decide keyed-digest domain,
key provisioning and migration explicitly before activating the app equivalent. No new secret
is invented opportunistically on a submission path and no existing index is silently re-keyed.

## Required tests before review and activation

- Same original plus same real plate refuses twice; formatting normalization preserves identity.
- Same original with two verified distinct plates creates independent cases without raw-image hold.
- Same original supports two different nonvehicle issues, including two of the same category;
  the Warning is produced for the reuse, an acknowledgment is optional in this lane, and a
  supplied one is scoped to the exact issue/manifest/evidence snapshot.
- Parking then bollards, then broken sign using the same untouched photo preserves all receipts.
- Synthetic issue identity never populates municipal plate fields. No vehicle report can select
  nonvehicle admission to evade a same-plate hold. Category changes cannot silently relabel a car.
- Rerun/new package/text edit cannot manufacture a new issue identity implicitly.
- Existing, failed-save, accepted-but-lost-ack and uncertain-create same-issue states never replay.
- Concurrent same-issue reservations admit one effect; distinct acknowledged issues can proceed
  under the workflow's existing writer fence without overwriting evidence or each other's claims.
- Legacy parent and aggregate byte identities remain unchanged; all known same-issue aliases hold.
- Malformed/contradictory history and missing permission remain blockers, not evidence Warnings.
- Full production caller tests, independent exact-head review and required CI/native qualification.

## Delivery sequence

1. Reconcile contract against current app draft/journal identity and old helper index, select
   stable issue creation/ack schema and migration without expanding into unrelated features.
2. Publish a replacement issue/PR scope; explicitly supersede 822/823's one-bollard restriction,
   keeping reusable safety tests and avoiding redundant native runs where the workflow permits.
3. Qualify exact integrated source under existing independent review and CI rules.
4. Prepare the already-requested bollard case with existing original and scoped reuse Warning,
   obtain a brief writer fence, submit once through the approved public CI/VPN lane and reconcile.


## Current slice

Regular vehicle HMAC preserves the existing helper domain and canonical bytes, covered by a shared synthetic vector. Nonvehicle identity uses a separate keyed issue domain. Explicit key provisioning, special police/diplomatic plate identity, current category authenticity, legacy resolver, stable issue creation, persistence and Warning UI remain integration work. Unsupported identity inputs refuse in this core instead of guessing. No production caller imports the policy yet.
