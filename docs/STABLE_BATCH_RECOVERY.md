# Stable-derived parking recovery

This isolated branch is based on the owner-selected successful source
`2b4814a6f640266dc84e0032744ab778e52aebcc`, designated by immutable annotated
Stable tag object `3f06abc47e6d4e90090911a3ce2fe6a2c3e50118`.
It is not a new version of Main and must not be merged over unrelated Main work.

Only the batch workflow, a new admission adapter, its synthetic tests and this
note differ from Stable. Every other tracked file must have the same Git mode,
type and blob identity as Stable. The original batch worker, production bridge,
VPN, dependency locks, report/history validation, reservations and receipt logic
are unchanged. No new municipal path is introduced.

The execution commit is a NEW reviewed controller commit, not the Stable tag.
Both identities are bound: its exact SHA must equal the fixed recovery branch,
and the full recursive source-tree inventory must differ from the immutable
Stable source only in the four allowlisted files. Truncated inventories fail.

The original Main path remains unchanged. Recovery is a separate explicit
`stable-recovery-v1` choice for general reports only, owner/manual/first-attempt
only, with the same expiry, encrypted-input pins and writer fence. The adapter
runs the original worker with only its admission function replaced. Source,
VPN and history guards still precede reservations and effects and are rechecked
by the original worker at its existing checkpoints. Accepted or uncertain
claims are never reopened.

The owner explicitly exempted this isolated non-merging deployment from
independent review on 2026-11-24. No review status is claimed or fabricated.
All required technical checks on the NEW recovery commit remain mandatory.
Only this workflow's own batch-source and submit-batch rows are excluded, as in
the existing worker. A previous filing outcome is not used as technical proof.
No historical-failure exclusion is added.

No run may be dispatched merely because this branch or Stable exists. CI provenance, fresh private history, authority, writer fence and final pins
must first be qualified. This change itself performs no submission.
