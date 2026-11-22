# Native multi-photo reporting, issue754

## Status

The first slice is an inactive, pure `DraftPhotoSet` model with synthetic tests.
It is not connected to capture, gallery, Room, review or municipal submission.
It does not make the installed app support multiple photos or gallery multi-selection.
The existing single-photo route is unchanged.

## Intended behavior

- Add another camera photo or select several gallery photos at once for the current draft.
- Keep the current wording, category, location and report identity. Never group different reports by time, capture order or nearby location.
- Review every exact outgoing image before final Send. Keep the existing two review actions, Save draft and Send, rather than adding another approval button.
- Adding images changes the reviewed photo-set binding. It does not authorize sending a changed set or replacing reviewed bytes with an original.
- Do not create a second city case to add another image. Do not silently append to an already accepted or uncertain city case.
- Keep actual local resource limits separate from any backend attachment limit. This model does not claim an unlimited city API.

## Model slice

`DraftPhotoSet` keeps an explicit report ID separate from the photo IDs. Removing
its first image does not rename the report. It copies input/output lists, refuses
duplicate original hashes or photo IDs, and accepts a gallery batch as one model
change. An invalid batch leaves the previous snapshot unchanged; cancellation is
a no-op.

The binding digest includes the report, the existing review digest, every image's
original identity and metadata, and its outgoing digest in displayed order. Map
iteration order is irrelevant. Missing, extra, duplicate or malformed outgoing
identities refuse. This is a commitment, not evidence of actual bytes or human
approval. The eventual sender must independently recompute the bytes and match
the final reviewed binding.

## Remaining integration, do not skip

1. Persist photo ownership atomically, including duplicate protection across drafts
   and legacy single-photo rows. The current production `ReportDatabase` is schema1
   with one original per report. The separate encrypted-ledger candidate is inactive
   and must not be activated as a side effect of this feature.
2. Make group identity explicit in restore, edit and receipt paths. Current
   `ReviewDraft.evidence.stableId` and `ReportRecord.stableId` are tied together.
   Removing the first photo cannot be wired safely by merely replacing that evidence.
3. Extend file ownership/orphan cleanup to every persisted original and derivative
   before allowing secondary photos. A failed/cancelled import must not delete an
   owned file or leave an EXIF-bearing orphan.
4. Wire the actual multi-select picker and camera result to an explicit current-draft
   ID/revision, never whichever draft happens to be open when an async result arrives.
   Preserve existing fields and make import failures visible rather than silently
   dropping selected photos.
5. Prepare and show every outgoing privacy preview. Save and reopen the whole set.
   Before Send, verify every original and outgoing file against the reviewed identity.
6. Integrate the real multi-photo coordinator only after the schema, recovery-byte
   identity and contact-intent gaps in issue751 are resolved. Freeze the set when
   external writes begin. Keep durable per-photo intent/outcomes, strict receipts,
   and no automatic replay after uncertainty.
7. Add native camera/gallery/cancellation/restore and fault tests, plus inspected
   Hebrew/English, large-text and foldable screenshots. Pure model tests are not
   proof that gallery multi-selection, persistence or real attachment upload works.

The CI general sender in PR753 and batch intake umbrella548 are separate work.
No live city calls, activation, rollout or changes to submission authority are
part of this model slice.
