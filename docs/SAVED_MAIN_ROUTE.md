# Saved main-derived submission route

This saved test branch is derived from main commit `cc03ca2120096e8a1561e7742ea929c2ae5c521a`.
It replaces the older saved route only after technical qualification. It is not merged into main merely to file a case.

Branch: `submission/stable-main-20261126`.
Workflow: existing `approved-case-batch.yml`, using `saved_main_route.py` only on this exact branch. The original main workflow path stays intact.

Only five files differ from the fixed base: admission module, its synthetic tests, this document, workflow routing, and wiring those tests into repository checks. All municipal bridge, identity, input, history, reservation, no-replay, attachment and receipt code is byte-identical to the base. The adapter checks complete recursive trees, ancestry, exact current branch head, and all technical checks for both base and branch at every admission phase. Main may advance independently after the snapshot is saved.

Operational requirements are unchanged: authenticated owner, new manual attempt, exact fixed branch, immutable encrypted input, approved confirmation, expiry within six hours, writer fence, enabled route, VPN before municipal requests, sequential effects, encrypted artifacts and cleanup. This branch does not grant permission to submit anything. Qualification uses synthetic tests and builds only, never a live test complaint.

Do not remove the older saved route or move `Stable` until this replacement has passed its own qualification. Keep historical immutable pins for reconciliation; do not replay accepted cases. Once replacement is qualified, update the saved-route pointer and remove only the superseded execution branch after checking for active runs and outstanding work.

## Successor route submission/stable-main-20261130

The branch `submission/stable-main-20261130` is derived from `submission/stable-main-20261126` at `655fab67949b075d5505bcb760895cb42fbc8a13` (the new pinned BASE). `scripts/saved_main_route.py` there pins that base and branch, and allows exactly the five route files plus the twelve multi-original issue history scanner files ported by PR 955 and the two files of the bounded guard read retry from PR 964 (see the allowed set in that script). Everything else, including the municipal bridge, the worker and the identity code, is byte-identical to the base. The older branch and its pins stay unchanged for reconciliation. Operational requirements and approvals are unchanged; this document grants no permission to submit anything.
