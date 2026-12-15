# Vendored privacy scanner: inactive source

The vendored code lives under `tools/privacy_vendor`. This PR adds source and
synthetic tests only. The existing privacy workflow and filing behavior do not
change. `NOTICE.json` records the MIT license, upstream base, exact source
revision, and file hashes. The parking-reporter-app code owner (`@reihl`, named
in `.github/CODEOWNERS`) owns sync and removal. Compare against the reviewed
upstream before every update; do not allow an unreviewed copy to drift.

A separate reviewed change may run this scanner only after this source lands.
That change must check out the reviewed scanner at a full immutable commit in a
trusted directory, keep the candidate checkout separate, and use the isolated
`python3 -I` bootstrap. Never run a scanner or composite action from the
candidate checkout. Use read-only permissions and no secrets. Preserve the
existing fail-closed summary contract rather than introducing a second one.

The scanner does not inspect the plaintext inside ciphertext. Real encrypted
input is handled by the separately reviewed private binding (Refs #651). Until
that input is retired from the public tree and an exact whole-tree scan runs,
this source does not clear privacy, merge, activation, or submission gates.
