#!/usr/bin/env bash
# Btrfs keeps separate inodes and verifies equal data before sharing extents.
# Never hard-link intermediates that separate Ninja commands can overwrite.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted && ${ImageOS:-} == ubuntu24 ]]
[[ ${PHASE:-} == ota ]]
cd "$RUNNER_TEMP/android"
[[ -s out/.ninja_log && $(findmnt -n -o FSTYPE -M "$PWD") == btrfs ]]
sync -f .
df -h . "$RUNNER_TEMP"
if command -v jdupes >/dev/null; then
  # Limit the scan to large files and preserve time for compilation.
  timeout -k 30s 12m jdupes -q -r -B -X 'size+:1048575' out prebuilts vendor \
    > "$RUNNER_TEMP/dedupe.log" 2>&1 || {
    echo "::warning::Deduplication incomplete, proceeding with available space"
    tail -5 "$RUNNER_TEMP/dedupe.log" | cut -c1-180
  }
  sync -f .
fi
df -h .
if (( $(df -BM --output=avail . | tail -1 | tr -dc '0-9') < 12288 )); then
  echo "::warning::Less than 12 GiB available for OTA packaging."
  du -sh .repo out/soong out/target out/host prebuilts || true
fi
