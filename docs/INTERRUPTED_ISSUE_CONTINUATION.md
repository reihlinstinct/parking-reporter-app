# Interrupted issue continuation (inactive candidate)

An interrupted multi-case run can leave three materially different outcomes. A local timeout or missing email doesn't tell them apart. Read back each held issue from the private archive and retain the exact source revision, approved manifest, execution evidence and known municipal receipt.

| Canonical issue state | Allowed continuation with verified proof | Must not happen |
| --- | --- | --- |
| `reserved`, no municipal receipt, all photos pending | A fresh owner-authorized attempt on the **same issue**, or a recorded abort | Change issue identity, overwrite the original claim, or reopen without preserving the old hold and its evidence |
| `creating`, response absent or uncertain | None in this candidate | Retry the create based on silence or absence of a case number |
| `created` or `attaching`, exact municipal receipt | Attach only the approved images that an authoritative, complete inventory establishes are absent | Create a case, substitute a photo, trust a notification as an inventory, or retry an unknown attachment |
| `complete` | None | Create or attach again |

## What this candidate does

- Builds a reviewable continuation plan bound to the existing issue identity, exact claim revision/content, previously approved manifest, prior run, proof bundle and (where applicable) exact municipal receipt and attachment inventory.
- Issues a second, separate journal with a create-only first write and exact CAS for each subsequent acknowledged transition. The original claim is never modified. A timeout after an effect starts stays held. An attachment-only adapter must not even expose a create operation.
- Allows only a proved `reserved` state through the create continuation. The archive must be checked immediately before municipal effects, not just when planning. The caller's verification must include positive proof that the previous reservation never advanced to a write intent, that its writers are stopped, and that no other transport has acted for the issue.
- `abort_reserved` writes a durable abort decision without opening an API client. It does **not** unlock current production filing. An independently reviewed history reader must recognize and authenticate this sidecar before a new authorized attempt can use the same issue identity. There is no reset, bypass, or replacement by a fresh ID in this patch.

## Integration blockers and review checklist

1. Choose the integration point alongside the existing successor journal candidates. Make the recovery namespace a fixed mapping from the issue identity. Bind every write to exact object, prior revision and new content acknowledgment; read the entire relevant history and fence every competing writer. Demonstrate that a normal filing is refused while a continuation owns or might own an issue, even when a process dies before writing its local receipt.
2. Implement an independent proof verifier. Pin the original immutable source, order of batch members, exact package, old worker lifetime, checkpoint trail, complete municipal-effect evidence, current receipts and archive/ledger snapshots. The test callback that returns `True` is not a production substitute. Never interpret a user-facing receipt or missing file as proof of no effect. A recovered journal must link the old and new attempt without destroying the old record.
3. Qualify attachment inventory from a supported municipal interface that identifies the exact case and every accepted attachment by approved byte digest or equivalently strong identity. The ordinary intake email, photo counter, empty response, unavailable endpoint and a search page are not sufficient. If identity cannot be confirmed, the attach-only route remains unavailable. An acknowledged inventory with no missing approved photos reconciles without any municipal write.
4. Add end-to-end synthetic tests covering a completed first case, one interrupted attachment, and multiple untouched reservations in the same batch. Verify that one held member does not block unrelated ready work, while all recovery attempts remain bound to their own original issue. Budget the live work so a pending item is not reserved when the worker cannot finish its bounded first-effect step before its deadline; stop new effects before the runtime hard cap. Preserve a separately reviewable recovery journal for any interrupted continuation.
5. Require fresh explicit scope, one writer, exact protected-source qualification, independent review, green hosted CI, and the normal privacy checks before any deployment. This patch supplies no live adapter, workflow, credentials, or permission; it changes no production path.
