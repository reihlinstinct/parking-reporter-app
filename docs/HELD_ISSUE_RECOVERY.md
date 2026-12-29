# One-case CI recovery after confirmed non-intake

Normal filing and the legacy release path do not retry a held issue. This separate path is off unless the repository owner enables exactly one encrypted package digest. The dispatch, package, old claim revision, original failed run, exact report and photos must all match. No city lookup is part of this path, and the absence of a receipt is not non-intake evidence.

## Operator step

Recovery stays off until the repository variable `APPROVED_HELD_ISSUE_RECOVERY_PIN` exists and equals the run's `BATCH_APPROVED_OUTER_SHA256`. Setting it is a repository setting change, not part of the code: without the variable the worker refuses before any read, and the value must be removed after the dispatch resolves. Nothing else in the repository settings has to change, and normal filing is not switched off.

## What the evidence must contain

Before enabling a package, an operator must record the authenticated owner's case-specific reconciliation: what the municipality confirmed, which incident and filing window it checked, and when the owner reported the confirmation. Keep that record private. The encrypted package contains the SHA-256 of those bytes and the owner's attestation code; CI binds the owner's attestation to the report but cannot independently verify the conversation or the municipal answer. Use no substitute evidence such as missing email, a failed job or a `creating` label alone.

Use a newly reviewed exact filing branch with the normal green checks and a single writer. Confirm the old run is terminal failed and the one original/outgoing photo pair is byte-identical to the earlier approved package. Authorize only the digest of the resulting encrypted package, not a standing recovery switch. Do not put case content, account data or the owner's conversation into the code or workflow inputs. Remove the exact package pin after the dispatch resolves; do not switch normal filing off or lift its duplicate guard.

The attestation code in the package is case-neutral (`OWNER_ATTESTS_CONFIRMED_NON_INTAKE`), so the same reviewed code serves any case; the binding that identifies the case is the evidence SHA-256, the package pin and the held blob, not the literal. A package built against the older case-specific literal must be rebuilt.

The worker rejects a normal filing that contains recovery data. Recovery rejects anything except one nonvehicle report with one original, the exact authenticated pending pre-receipt journal and no other matching history. Unclaimed history is tolerated only for the one authenticated held record: the scan runs with `allow_unclaimed=True` and skips exactly that record by its recovered revision, while any other unclaimed or claimed record for the same original still refuses through the same-issue and reuse checks. A test pins the extra-unclaimed-record case, so the tolerance cannot widen into "ignore the rest of the history".

It changes the journal only through the existing exact compare-and-swap path. The recovery metadata is written before the municipal create call. An uncertain acknowledgement, any other writer movement or any retry after a consumed recovery stops without another create. The old ciphertext remains in Git history. An uncertain result after the recovery is a new reconciliation task, not permission to run this or another route again.
