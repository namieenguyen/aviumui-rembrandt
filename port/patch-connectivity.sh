#!/usr/bin/env bash
# Apply after the full source sync. The early device-tree sync lacks Connectivity.
set -eu
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd packages/modules/Connectivity
patch_file="$here/patches/rembrandt-netbpfload.patch"
if ! git apply --reverse --check "$patch_file" 2>/dev/null; then
  git apply "$patch_file"
fi
grep -Fq 'rembrandt: selecting Android 17.2 BPF programs for GKI 5.10.245' bpf/loader/NetBpfLoad.cpp
