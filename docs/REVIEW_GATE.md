# Review gate source maintenance (#641)

`scripts/ci/review_gate.py` is the canonical source for the trusted reviewer list and gate algorithm. Run `python scripts/ci/render_review_gate.py` after editing it, then commit both the source and generated workflow. `--check` detects drift. The existing byte-for-byte parity regression and negative gate tests remain mandatory.

Generation happens only during development. The privileged workflow still uses checked-in embedded code, never checks out a PR and never imports or fetches a PR script or reviewer list. Do not replace it with a runtime import. A proposed reviewer addition is still a trust-policy change requiring the existing owner/review process; this renderer grants no permission to add one.

The regression mutates the canonical allowlist and checks the generated workflow differs, while preserving author/Bot rejection, exact-head and blocking semantics. No workflow permissions, reviewer identities or protection settings change in this patch.


## Review completion and coordinator decision (decision v2)

The owner-approved route separates qualified review completion from the coordinator's reasoned response. The reviewer need not agree with every decision. CI and privacy checks stay independent blockers.

The checkout-free trusted-base writer publishes `Qualified review completed` and `Review findings disposition`. The existing `Independent review gate` remains their AND for compatibility, so changing code never silently drops an existing required context. Branch protection must be inspected separately before changing required statuses; no settings change is part of this implementation.

A trusted coordinator comment starts `Review decision v2` followed by JSON. It names the current `head`, native `review_id`, `reviewed_sha`, current review/inline `evidence_sha256`, `coverage_complete: true`, a specific `coverage_rationale`, `complete_inventory: true`, and a `reviews` inventory. A nonempty review or arbitrary COMMENT alone never proves coverage. The coordinator must actually read the review and source before attesting. Reviewer allowlist, independence, native record, nonempty body and dismissal checks remain. Approval words and formal review state do not determine materiality.

Each review inventory names its review ID and evidence hash. Every body and inline source needs a finding entry with unique ID, source, material boolean, action and reasoned rationale. Actions are resolved, rejected, deferred, no_finding or blocking. Rejected observations require reasons, not fabricated issues. Deferred improvements require a live same-repository issue containing the proposed fix. Review and issue evidence are read twice; edits or head movement fail closed.

A prior revision can count: the coordinator records the actual reviewed-to-current delta digest plus nonmaterial classification and reason. The writer fetches the real complete GitHub compare result and binds filename/status/blob/patch data. Diverged/behind, truncated file or commit results, absent comparison, changed digest or a material unreviewed delta cannot pass. SHA change alone is not a new-review requirement.

Material findings are sticky across recorded decisions. A later record cannot omit, rename or relabel away a previously material finding. Closing it requires resolved action, actual changed files, recorded test evidence, and a newer qualified independent review on the fixed revision. That fresh review becomes the primary coverage review; unchanged or nonmaterial later deltas can still retain it. Material unreviewed changes require the same affected-change review cycle, not an unrelated full feature restart.

Migration is fail-closed: old v1 disposition/PASS-only records remain inspectable through the legacy verifier but do not assert v2 source coverage or the coordinator's new response contract. Carry their real evidence into v2 records explicitly, without asking reviewers to repeat work or inventing unconditional approval. No automated record migration or branch-protection edit is performed.

## Relaxed mode (any review suffices)

By the owner's decision the three review statuses (Independent review gate, Qualified review completed, Review findings disposition) now pass when at least one qualifying review exists on the pull request. The review need not be on the current head and need not carry a PASS verdict or a coordinator decision record. A qualifying review is a nonempty, non-dismissed native review from an allowlisted reviewer that is not the PR author, not a bot and does not declare itself non-independent. The head and evidence stability checks still apply. `split_evaluate` remains in the source for the stricter exact-head mode. Privacy, traffic-complaint-form and live-action gates are unchanged.
