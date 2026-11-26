# Durable logical-issue reservations

This slice is additive and inactive until the native and CI callers integrate it. It adds no
municipal route or retry and does not remove any current raw-photo hold by itself.

`IssueReservationStore` creates one durable native hold per prevalidated issue identity.
A process-wide monitor plus OS file lock serializes instances; CREATE_NEW and content/directory
fsync precede acknowledgment. Existing, partial and corrupt holds never become fresh reservations.
There is no delete/reset/resume API. A caller may continue only through its own already-bound
municipal state machine, never by treating a held identity as a new complaint.

The Python controller binds the immutable manifest and logical identity, asks its legacy-history
port to separate harmless reused evidence from a held same issue, returns a structured Warning
before any reservation or municipal preflight, and proceeds only after scoped acknowledgment.
The durable claim port receives the logical identity, not the evidence hash. No production
history adapter or private namespace is selected yet; those need separate review.

Next native integration must resolve old primary/secondary photo owners and submission states
before using this index, preserve old receipts/unknown outcomes, allow distinct issues to share
evidence through a reviewed schema migration, and show a reusable-photo Warning for nonparking
before authenticated send. A copied file, changed text or new report ID cannot hide a vehicle
with the same real plate. All prior source/route/authority gates remain.
