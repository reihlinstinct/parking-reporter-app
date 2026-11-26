# Review gate source maintenance (#641)

`scripts/ci/review_gate.py` is the canonical source for the trusted reviewer list and gate algorithm. Run `python scripts/ci/render_review_gate.py` after editing it, then commit both the source and generated workflow. `--check` detects drift. The existing byte-for-byte parity regression and negative gate tests remain mandatory.

Generation happens only during development. The privileged workflow still uses checked-in embedded code, never checks out a PR and never imports or fetches a PR script or reviewer list. Do not replace it with a runtime import. A proposed reviewer addition is still a trust-policy change requiring the existing owner/review process; this renderer grants no permission to add one.

The regression mutates the canonical allowlist and checks the generated workflow differs, while preserving author/Bot rejection, exact-head and blocking semantics. No workflow permissions, reviewer identities or protection settings change in this patch.

## Mapping-read budget (#913)

Both snapshots still read the complete review list. Mapping comments and linked
issues are fetched only if a current-head, trusted, non-bot, non-author review
can need a finding disposition. Old-head, untrusted, bot and self-authored
reviews remain ignored by `evaluate()` and do not trigger mapping reads alone.
A current trusted blocking review still loads both complete mappings in both
snapshots and still refuses without an accepted disposition. The same final
head/base and review-snapshot race checks remain in force.

`MappingReadBudgetTest` covers zero mapping reads for each ignored-review class
and four mapping-list reads for current trusted blocking findings. This changes
API cost only, not reviewer identities, verdict grammar or admission policy.
