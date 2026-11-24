# Explicit held-issue pre-create controller

This slice is an inactive pure controller. It has no CLI, workflow, credential reads, network adapters or production caller. It cannot file a request by itself. It depends on the read repair and reviewed boundary proof in PR 869.

The caller must independently verify and supply the exact historical evidence set, current encrypted issue blob and ciphertext digest, original approved manifest and photo, current history, conscious reuse binding and one global writer fence. A package's own assertions are not an independent verifier.

Only the exact single nonvehicle `creating` envelope with pending photo and no case receipt is accepted. A changed claim, extra effect fields, old continuation marker, uncertain create or changed evidence is refused. The encrypted attempt journal must be new and create-only; the existing issue adapter must already carry the exact prior Git blob revision for compare-and-swap. The original issue identity and binding stay unchanged. No deletion, release, reset or fabricated new issue is supported.

The new journal reserves before the first issue update. The existing `perform` controller persists creating, runs the final full guard immediately before municipal create, then records the actual case and photo receipts. Each effect happens at most once. Any persistence or transport uncertainty stops. A failed continuation cannot be replayed, because the current issue then includes its continuation marker and no longer matches the admitted old envelope.

Production wiring remains required: authenticated evidence verifier, encrypted attempt-journal adapter, exact existing issue CAS adapter with acknowledged writer-fence updates, full current history handling of the already-held issue, source qualification, fresh conscious reuse binding, artifact capture, and an explicit owner/manual first-attempt entrypoint. No run is authorized by merging this inactive slice. Existing approved municipal words and photo must stay byte-identical through that later wiring.
