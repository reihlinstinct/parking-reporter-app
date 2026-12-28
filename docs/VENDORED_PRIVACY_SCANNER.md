# Vendored privacy scanner: inactive source

The vendored code lives under `tools/privacy_vendor`. This PR adds source and
synthetic tests only. The existing privacy workflow and filing behavior do not
change. `NOTICE.json` records the MIT license, upstream base, reviewed candidate
revision, and hashes of the vendored files. Those hashes check for drift from the
recorded local copy, not byte equality with either upstream revision. To check
equality, fetch the pinned upstream tree and compare corresponding file digests. The parking-reporter-app code owner (`@reihl`, named
in `.github/CODEOWNERS`) owns sync and removal. Compare against the reviewed
upstream before every update; do not allow an unreviewed copy to drift.

A separate reviewed change may run this scanner only after this source lands.
That change must check out the reviewed scanner at a full immutable commit in a
trusted directory, keep the candidate checkout separate, and use the isolated
`python3 -I` bootstrap. Never run a scanner or composite action from the
candidate checkout. Use read-only permissions and no secrets. Preserve the
existing fail-closed summary contract rather than introducing a second one.

## What the isolated scan reads

- Ordinary tracked files have a 2 MiB per-file limit. UTF-8 text is checked for
  findings. NUL-containing or non-UTF-8 files count as unscanned binary; their
  content is not checked, though their filenames are still checked.
- Every tracked `.json` file, not only files larger than 2 MiB, enters the
  strict JSON lane (up to 4 MiB each, maximum nesting depth 64). The scanner
  checks both raw text and decoded keys and strings. Valid JSON contributes to
  the text-file count. Malformed JSON fails the scan with exit 2.
- Inside that lane a `.json` file is refused, with exit 2, rather than counted
  as unscanned binary or resolved to one value. The refusals worth naming, since
  a reader would otherwise expect a binary-ish file to land in the
  unscanned-binary lane or a duplicate key to win:
  - bytes that are not strict UTF-8;
  - a raw NUL byte or other raw control character inside a string: it is valid
    UTF-8, but the JSON parser refuses it as an invalid control character (an
    escaped `\u0000` is accepted);
  - an object with duplicate keys;
  - `NaN`, `Infinity` and the other non-standard numeric literals;
  - a top-level value that is neither an object nor an array, or nesting deeper
    than 64.
  These apply only to `.json` paths. A non-JSON file with a NUL byte or invalid
  UTF-8 still counts as unscanned binary, as described above.
- The overall limits are 20,000 tracked paths and 32 MiB of input. Exceeding a
  limit fails the scan; it does not silently skip the excess.

The reviewed public accessibility contact is intentionally exempt only by exact
match in `ACCESSIBILITY.md` and `docs/index.html`. The source constructs that
contact from parts rather than containing the full address as a literal. It is
not a whole-line, domain or repository exemption.

The scanner does not inspect the plaintext inside ciphertext. Real encrypted
input is handled by the separately reviewed private binding (Refs #651). Until
that input is retired from the public tree and an exact whole-tree scan runs,
this source does not clear privacy, merge, activation, or submission gates.
