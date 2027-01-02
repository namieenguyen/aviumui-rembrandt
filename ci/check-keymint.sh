#!/usr/bin/env bash
# Check the service's direct dependencies inside the vendor linker namespace.
set -euo pipefail
vendor=${1:?expected vendor directory}
service="$vendor/bin/hw/android.hardware.security.keymint@1.0-service.beanpod"
deps=$(LC_ALL=C readelf -d "$service")
grep -q 'Shared library: \[android.hardware.security.rkp-V3-ndk.so\]' <<< "$deps"
missing=0
while read -r lib; do
  case "$lib" in
    libc.so|libdl.so|libm.so|liblog.so|libbinder_ndk.so) continue ;; # LL-NDK
  esac
  if [[ ! -s "$vendor/lib64/$lib" ]]; then
    echo "::error::Beanpod KeyMint needs vendor/lib64/$lib"
    missing=1
  fi
done < <(sed -n 's/.*Shared library: \[\(.*\)\]/\1/p' <<< "$deps")
exit "$missing"
