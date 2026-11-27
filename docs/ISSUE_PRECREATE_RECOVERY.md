# Private-tree refusal and held issue recovery

## Read repair

A private Git tree read can return bytes that are not JSON. Re-read that same immutable GET once, then apply all existing size, shape, truncation and inventory checks. No network exception, valid refusal, source check, claim write or municipal request is retried. Both initial history snapshot and later write-fence tree reads use the same helper.

This does not establish why the historical response was malformed. No response body or private URL is logged.

## Existing held issue

The historical worker writes `creating`, then calls the full guard, then calls municipal create. An observed private-tree JSON refusal during that guard can therefore occur with a `creating` claim even when municipal create never ran. A `creating` claim alone never establishes this distinction.

The existing issue must stay held. This patch does not release, delete, resume, rename or overwrite it. The read repair alone cannot make the original package replayable.

A separate explicit continuation needs independently verified proof binding:

- Exact prior run, attempt, workflow, source and immutable package.
- Exact failed source bytes showing that this fixed refusal can only arise from the pre-create guard at the observed state.
- Completed failed run and complete job log, with fixed private-tree refusal token.
- Digest-verified encrypted evidence, complete response trace and no completed case receipt.
- Exact current encrypted issue claim blob revision, original, approved manifest, photo and prior run identity.
- No changed claim state, no new receipt and no later municipal attempt for this issue.
- Fresh complete private history and source qualification, explicit conscious reuse binding, one global writer and a new bounded expiry.

Missing logs, missing artifacts, response absence by itself, a missing receipt email, a mutable branch or a self-asserted approval must never constitute this proof.

After that proof is accepted through normal independent review, a continuation should preserve the same issue identity and claim, append an encrypted recovery-attempt record with exact old revision and evidence digests, and use compare-and-swap. It must not clear the old history or invent a new issue. The final full guard must still run immediately before municipal create. If that guard or its persistence is uncertain, keep the issue held. No automatic continuation or retry is introduced here.

## State-machine proof, not response-absence inference

In the exact failed single-case source, `perform` persists `creating` and then runs a guard before `api.create`. After create returns an attachable receipt it persists `created`, then `attaching`, before the next guard. Either persistence failure terminates with the claim failure, not a private-tree refusal; it cannot proceed to a later guard. The API create adapter itself does not invoke the private-tree reader. Consequently an unchanged durable `creating` claim together with this terminal fixed private-tree refusal selects the pre-create guard, provided the complete source/log/artifact/claim provenance is independently established. This reasoning does not cover a timeout from municipal create or claim persistence, and must not be generalized to other failures or multi-case runs.

`test_issue_precreate_boundary.py` exercises the pre-create refusal, the later attaching guard, both intervening persistence failures, an uncertain municipal create, and successful completion. These synthetic tests support source review; they do not authenticate any historical evidence or authorize a continuation.
