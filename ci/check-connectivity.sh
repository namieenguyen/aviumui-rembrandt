#!/usr/bin/env bash
# Check the packaged loader so a stale APEX cannot silently pass a resumed build.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
unzip -p "${1:?expected tethering capex}" original_apex > "$tmp/tethering.apex"
unzip -p "$tmp/tethering.apex" apex_payload.img > "$tmp/payload.img"
debugfs -R "dump bin/netbpfload $tmp/loader" "$tmp/payload.img"
if ! grep -aFq 'rembrandt: selecting Android 17.2 BPF programs for GKI 5.10.245' "$tmp/loader"; then
  echo "::error::Packaged netbpfload lacks the rembrandt 5.10.245 compatibility change"
  exit 1
fi
debugfs -R "dump lib64/libnetd_updatable.so $tmp/netd" "$tmp/payload.img"
if ! grep -aFq 'rembrandt: netd sockops starts at GKI 5.15' "$tmp/netd"; then
  echo "::error::Packaged libnetd_updatable lacks the rembrandt sockops change"
  exit 1
fi
