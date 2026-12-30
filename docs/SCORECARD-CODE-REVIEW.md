# Scorecard Code-Review: how the gate records approvals

Evidence for #785. Scorecard alert #7 reports `Found 0/9 approved changesets` on `main`.

## What the last merged changesets actually carry

Distinct reviewers and review states per PR, not a review count: several of these PRs carry
two reviews from the same account, and the table shows the set.

| PR | merged | author | distinct reviews recorded |
|---|---|---|---|
| #1201 | 2026-12-30 | `reihlinstinct` | bot:COMMENTED, reihl-pally:COMMENTED |
| #1200 | 2026-12-29 | `reihlinstinct` | bot:COMMENTED, reihl-pally:COMMENTED |
| #1198 | 2026-12-29 | `reihlinstinct` | bot:COMMENTED, reihl-pally:COMMENTED |
| #1197 | 2026-12-29 | `reihlinstinct` | bot:COMMENTED, reihl-pally:COMMENTED |
| #1196 | 2026-12-29 | `reihlinstinct` | bot:COMMENTED, reihl-pally:COMMENTED |
| #1194 | 2026-12-29 | `reihlinstinct` | bot:COMMENTED, reihl-pally:COMMENTED |
| #1192 | 2026-12-29 | `reihlinstinct` | bot:COMMENTED, reihl-pally:COMMENTED |
| #1191 | 2026-12-29 | `reihlinstinct` | bot:COMMENTED, reihl-pally:COMMENTED |
| #1190 | 2026-12-29 | `reihlinstinct` | bot:COMMENTED, reihl-pally:COMMENTED |

Every one of them carries a review from `reihl-pally` at the merged head, and every one of
those reviews is `COMMENTED`, never `APPROVE`. That is the gate working as designed rather
than a missing review:

- The merge gate (owner decision 2026-12-01) requires a native review from an allowlisted
  reviewer, and explicitly says the review **need not sit on the current head and need not
  carry a PASS or APPROVE verdict**. The allowlist this repository runs is in
  `scripts/ci/review_gate.py`; the canonical wording is in the collaboration-docs merge gate.
  Pally's convention is a `COMMENTED` review whose body carries a verdict line.
- The author is `reihlinstinct`, the maintainer's own account, so GitHub would not let that
  account approve its own pull request even if it tried. A qualifying approval therefore has
  to come from a different account than the one that opens the PRs.

Scorecard's Code-Review rule looks for an `APPROVE`-state review from a non-author. It cannot
see a `COMMENTED` verdict, so the score is 0 no matter how the work is reviewed.

## Two ways out, and who decides

1. **Record approvals in a state the API reflects.** Pally submits `APPROVE` when her verdict
   is PASS and `CHANGES_REQUESTED` when it is not, keeping the verdict line in the body. Only
   the `APPROVE` reviews would count for Scorecard; a `CHANGES_REQUESTED` would not. Two
   effects make this a policy decision rather than a formatting one: an `APPROVE` counts as a
   GitHub approval, so it carries weight in any required-approval gate and in the merge UI,
   and a `CHANGES_REQUESTED` keeps the pull request from merging in GitHub until the next
   review, which matches the intent of a blocking finding but puts a second mechanism beside
   the gate's own. It changes a working convention, so it needs the owner's decision and a
   matching edit to the Pally guide and her skill.
2. **Document the equivalent gate and dismiss the alert with this evidence.** What this
   repository actually requires before a merge, stated as it is enforced here rather than as it
   is usually described:
   - green required checks at the head, from the branch protection on `main`;
   - a qualifying independent review on the pull request under the relaxed gate in
     [REVIEW_GATE.md](REVIEW_GATE.md) and the allowlist in `scripts/ci/review_gate.py`: a
     nonempty, non-dismissed native review from an allowlisted reviewer that is not the author,
     not a bot, and does not declare itself non-independent. It need not sit on the current head
     and need not carry a PASS verdict,
     though in this lane it does in practice. The gate records its result as three commit
     statuses, `Independent review gate`, `Qualified review completed` and `Review findings
     disposition`; all three are `success` on the merged head of every PR in the table above.
     They are not in the branch protection's required contexts, so the merge is conditioned on
     them by the gate's own workflow and the maintainer's practice rather than by protection;
   - the three non-review gates in [REVIEW_GATE.md](REVIEW_GATE.md), privacy, the
     traffic-complaint-form gate and the live-action gate, none of which depends on the review
     verdict.

   Signed commits are a merge convention here, not a check this repository runs: the working
   guide asks for a verified signed merge commit by default, and the merges above are GitHub
   merge commits, verified by GitHub. No workflow in this repository verifies commit
   signatures; `manual-gpg-signing.yml` exercises the signing path rather than gating merges.

   Dismissing is a repository-settings action on a security alert, so it is the owner's call,
   not mine.

## What I am not doing here

Neither option is applied by this document. The first changes how every reviewer's verdict is
recorded; the second dismisses a security alert. Both are the owner's decision, and this file
exists so that decision has the evidence in front of it.
