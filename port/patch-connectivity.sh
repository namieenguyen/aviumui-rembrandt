#!/usr/bin/env bash
# Apply after the full source sync. The early device-tree sync lacks Connectivity.
set -eu
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd packages/modules/Connectivity
for patch in rembrandt-netbpfload rembrandt-netd; do
  patch_file="$here/patches/$patch.patch"
  if ! git apply --reverse --check "$patch_file" 2>/dev/null; then
    git apply "$patch_file"
  fi
done
grep -Fq 'rembrandt: selecting Android 17.2 BPF programs for GKI 5.10.245' bpf/loader/NetBpfLoad.cpp
grep -Fq 'rembrandt: netd sockops starts at GKI 5.15' bpf/netd/BpfHandler.cpp
