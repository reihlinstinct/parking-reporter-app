#!/bin/sh
# Compile the production bridge with strict dependency verification.
# Try the restored cache with no network first; if that cannot resolve, retry online
# (Maven Central can answer HTTP 429 to shared runners).
# Optional arguments replace the default task list (for example: --info test writeBatchBridgeClasspath).
set -u
tasks="${*:-writeBatchBridgeClasspath}"
g="sh gradlew -p api-bridge --no-daemon --dependency-verification strict"
if $g --offline $tasks; then exit 0; fi
echo "offline compile failed; retrying online"
n=1
while [ "$n" -le 5 ]; do
  if $g $tasks; then exit 0; fi
  echo "online attempt $n failed"
  n=$((n+1))
  sleep 30
done
exit 1
