#!/bin/bash
set -euo pipefail
umask 077
mkdir -p /tmp/approved-photo-append-evidence
trap 'rm -rf /tmp/approved-photo-append-evidence; shred -u /tmp/approved-photo-append-evidence.tgz 2>/dev/null || true' EXIT
for name in diagnostic.json.enc result.json.enc response-private.jsonl bridge-private.stderr; do
  if test -f "/tmp/approved-photo-append/$name"; then cp "/tmp/approved-photo-append/$name" /tmp/approved-photo-append-evidence/; fi
done
tar -czf /tmp/approved-photo-append-evidence.tgz -C /tmp/approved-photo-append-evidence .
test -n "$TRIAL_DATA_KEY"
openssl enc -aes-256-cbc -pbkdf2 -md sha256 -iter 200000 -salt -in /tmp/approved-photo-append-evidence.tgz -out /tmp/approved-photo-append-evidence.tgz.enc -pass env:TRIAL_DATA_KEY
