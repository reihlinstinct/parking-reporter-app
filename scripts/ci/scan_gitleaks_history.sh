#!/usr/bin/env bash
# Scan all fetched history, not only the current tree or a PR change range.
set -euo pipefail
scanner=${GITLEAKS_BIN:?verified GITLEAKS_BIN required}
test "$("$scanner" version)" = 8.30.1
test "$(git rev-parse --is-shallow-repository)" = false
exec "$scanner" git . --config .gitleaks.toml \
  --gitleaks-ignore-path .gitleaksignore --log-opts='--all --full-history' \
  --redact --no-banner --exit-code=2
