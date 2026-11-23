#!/usr/bin/env bash
# Archive reconciliation evidence, never the fetched history store/input package.
set -euo pipefail
plain=/tmp/approved-case-batch-evidence.tgz
cipher=/tmp/approved-case-batch-evidence.tgz.enc
root=/tmp/approved-case-batch
complete=false
cleanup() {
  shred -u "$plain" 2>/dev/null || true
  if [ "$complete" != true ]; then rm -f "$cipher"; fi
}
trap cleanup EXIT
rm -f "$cipher"
if [ -d "$root" ]; then
  # Do not merely encrypt an accidental credential/config inclusion. Refuse it.
  python3 scripts/guard_evidence_credentials.py "$root"
  tar czf "$plain" --exclude='./history.git' --exclude='./input.zip*' -C "$root" .
  openssl enc -aes-256-cbc -pbkdf2 -md sha256 -iter 200000 -salt -in "$plain" -out "$cipher" -pass env:TRIAL_DATA_KEY
  test -s "$cipher"
  complete=true
fi
