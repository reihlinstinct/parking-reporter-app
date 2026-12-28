# Legacy issue resolution and send boundary

Stacked on the identity and durable-reservation proposals. This slice is inactive.
It does not replace import guards, migrate the Room database or enable live reuse.

`LegacyIssueResolver` consumes every primary/secondary legacy alias with its draft
manifest digest and optional municipal journal digest. A different real plate is
separate from the old logical issue, even with identical evidence. An old record
for the same identity holds, with or without a complete receipt. A current draft
without a journal is not a prior effect. Unknown relevant/unscoped records refuse.
A legacy nonparking record with no persistent issue ID refuses; the resolver never
invents a new ID to erase the old hold. Snapshot digests bind all supplied records.
Completeness/authenticity of the supplied history remains the adapter's job.

`IssueSubmissionBoundary` returns a structured Warning before any reservation or
transport, requires an acknowledgment bound to exact photo, issue, manifest and
history snapshot, then checks review/history immediately before and after a durable
create-only hold. Any failure keeps the hold. A second call never reaches transport.

A mismatch found after the durable hold is permanent in this slice. The reservation
store is create-only, there is no reset, retry or expiry path, and the only recovery
is manual reconciliation of the stored reservation against the real history. The
check sits in the short window after the hold on purpose: failing there blocks the
report instead of risking a second send, and the alternative, clearing the hold
automatically, would reopen exactly the double-send the hold exists to prevent.

Vehicle evidence reuse is admitted with no person-facing Warning at all. `admit`
returns no Warning for `Kind.VEHICLE` when the photo already belongs to another
report, so one photo can back two different plates, while
`ReuseWarningReview.acknowledge` refuses anything parking. The Warning in this slice
belongs to the non-vehicle path only: `Kind.NONVEHICLE` with reused evidence returns
it and admits only once it is acknowledged, and the vehicle path never shows one.

That asymmetry is the owner's rule, not an omission. On 24.11 he set it out: reuse of
one photo for several complaints is allowed knowingly and should warn instead of
failing, but only for the non-vehicle cases such as a broken sign or a page, because
a complaint about a vehicle can be submitted once, and the same photo may still be
used for several vehicles. The once-per-issue hold is what guards the vehicle path;
the Warning is what guards the rest.

Actual local JVM tests: 16 pass, including the five existing identity tests, seven
legacy resolver tests and four boundary tests. Tests use synthetic data only.

Remaining activation work: authenticated complete native/CI history adapters,
key provisioning with legacy custody and no reset, generated and device-qualified
Room migration, persisted nonparking issue IDs, translated Warning UI, exact final
send wiring and independent review plus required CI/native qualification. This is
not a claim that the user's end-to-end feature is delivered.
