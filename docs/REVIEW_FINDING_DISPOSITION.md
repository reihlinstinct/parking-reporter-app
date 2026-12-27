# Independent review finding disposition

The ordinary exact-head independent PASS path remains available. An actual independent `COMMENTED` or `CHANGES_REQUESTED` review can also qualify through an issue-linked disposition. Issues alone never supply independent review. Material findings must be fixed and reviewed, not deferred through this path.

## Responsibility

The coordinator reads the whole review, every inline comment and the affected source. It decides whether every finding is nonmaterial and builds a complete inventory. The gate verifies the evidence binding and issue records. It does **not** claim to detect every finding in arbitrary prose or independently determine materiality. An omitted finding inside a paragraph is a false coordinator attestation, even if the schema passes. A maintainer must check that inventory before normal merge. Do not enable auto-merge on this status alone. GitHub Actions status writers are not separate trust identities, see #518.

Only the repository coordinator `reihlinstinct` may post a disposition, using this exact first line followed immediately by one JSON object:

```
Review finding disposition v1
{"head":"<40-character current SHA>","review_id":123,"evidence_sha256":"<fingerprint>","complete_inventory":true,"all_nonmaterial":true,"findings":[{"id":"F1","source":"body","summary":"Specific finding, not a generic all-clear","material":false,"issue":456,"proposed_fix":"Concrete correction proposal copied exactly into the issue body."}]}
```

Use a separate entry for every finding. `source` is `body` or the string ID of the inline review comment. Cover the body and every inline comment. If a source contains no actionable finding, record the explicit no-action disposition and rationale in the linked issue rather than silently dropping the source. A single issue may track several findings if each proposed fix is present. This is a proposed correction, not a requirement to merge that correction first. The issue must be a real open issue in this repository, not a PR or a foreign URL. Issue numbers are resolved against the fixed repository API; external destinations are not fetched.

The fingerprint is `evidence_hash(review, inline_comments)` in `scripts/ci/review_gate.py`: SHA256 over stable canonical JSON of review ID/head/state/body and the sorted inline IDs/bodies/paths/lines/commit IDs belonging to that review. Do not invent or hand-edit it. A changed review, inline comment or head requires a new attestation after rereading it. For the same review/head, the latest coordinator record wins, including an invalid record that revokes an earlier valid one. Dismissed or self-authored reviews never qualify.

The live verifier reads evidence twice. A review dismissal, edited issue/fix, or changed head during evaluation fails the sweep. Edits/deletions to disposition or issue records and inline review comments trigger reevaluation. There is no atomic multi-resource GitHub snapshot, so normal merge still requires a final current-state check. A status is not permission to ignore a known new material finding.

## Coordinator review record

For each finding, record a public source reference (review body or exact
inline location), a concrete explanation of why the issue is nonmaterial,
or a link to the correction and its review. Record the verified head and
when the coordinator last rechecked the review and linked issue. Keep this
explanation in the issue or review record; it is not a new machine schema or
an independent endorsement of severity. Before any merge, inspect current
review and issue state again and stop for a new material finding. Do not turn
this record into an auto-merge trigger.

## Development

Edit `scripts/ci/review_gate.py`, then run:

```
python3 scripts/ci/render_review_gate.py
python3 scripts/ci/render_review_gate.py --check
python3 -m unittest discover -s tests -p test_review_gate.py -v
```

The renderer runs only during development. The privileged workflow contains the checked-in canonical source inline and never checks out, imports or executes PR code. Workflow event payloads are wake signals only; current API evidence decides the status. Issue access is read-only. Only the existing commit-status write capability is used. No branch protection or required-check setting changes belong to this change.
