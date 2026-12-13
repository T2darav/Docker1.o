#!/usr/bin/env bash
# Usage: scripts/smoke.sh <base_url> <expected_version>
# Verifies the new version is the one serving traffic and its dependencies are reachable.
set -euo pipefail

base_url=$1 expected=$2
for attempt in {1..10}; do
  version=$(curl -fsS "$base_url/api/health/live" | jq -r .version || true)
  [[ "$version" == "$expected" ]] && break
  echo "attempt $attempt: live version is '$version', waiting for '$expected'"
  sleep 15
done
[[ "$version" == "$expected" ]] || { echo "::error::$expected is not serving traffic"; exit 1; }
curl -fsS "$base_url/api/health/ready"
curl -fsS -o /dev/null "$base_url/"
echo "Smoke test passed for $expected."
