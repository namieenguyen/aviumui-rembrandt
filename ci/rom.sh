#!/usr/bin/env bash
# Experimental, ephemeral build with the standard host disk check replaced by
# a compressed working tree. Never used for the normal self-hosted build.
set -eo pipefail
work=$PWD
mode=${1:-full}
if [[ $mode == compile ]]; then
  cd "$RUNNER_TEMP/android"
  remaining=$(( DEADLINE - $(date +%s) ))
  (( remaining > 300 )) || { echo "Insufficient time to start compilation"; exit 1; }
  export BUILD_DATETIME="$BUILD_EPOCH" BUILD_NUMBER="${ROM_NUMBER:-$GITHUB_RUN_NUMBER}"
  export BUILD_USERNAME=android BUILD_HOSTNAME=rembrandt
  if [[ -s out/.ninja_log ]]; then
    echo "Restored Ninja records: $(wc -l < out/.ninja_log)"
  fi
  rc=0
  nice -n 8 timeout --signal=INT --kill-after=150s "${remaining}s" bash "$work/ci/compile.sh" "${PHASE:?}" || rc=$?
  if (( rc == 124 && $(date +%s) >= DEADLINE )); then
    if [[ ! -s out/.ninja_log ]]; then
      echo "::error::No Ninja state at the checkpoint deadline"
      ls -la out | head -100 || true
      exit 1
    fi
    echo "Reached the session deadline with $(wc -l < out/.ninja_log) Ninja records."
    echo "paused=true" >> "$GITHUB_OUTPUT"
    exit 0
  fi
  exit "$rc"
fi
[[ $mode == full || $mode == prepare ]] || exit 2
cd "$RUNNER_TEMP/android"
ref=avium-17.2
if [[ $mode == prepare ]]; then
  ref=$(awk '$2 == "android" {print $1}' "$work/ci/sources.lock")
fi
repo init -u https://github.com/AviumUI/android_manifests -b "$ref" --git-lfs --depth=1 --no-clone-bundle </dev/null
mkdir -p .repo/local_manifests
cp "$work/port/rembrandt.xml" .repo/local_manifests/
if [[ $mode == prepare ]]; then
  repo manifest -o "$RUNNER_TEMP/unpinned.xml"
  python3 "$work/ci/lock.py" "$RUNNER_TEMP/unpinned.xml" .repo/local_manifests/revisions.xml
else
  python3 "$work/ci/parallel.py" combine .repo/manifests "$work/workers" .repo/local_manifests/revisions.xml
fi
repo manifest -o "$RUNNER_TEMP/inputs.xml"
# Start with the target-specific sources so patch problems surface early.
mapfile -t device < <(python3 -c 'import xml.etree.ElementTree as E;print(*(p.get("path") for p in E.parse(".repo/local_manifests/rembrandt.xml").findall("project")),sep="\n")')
sync_part() {
  # Give repo time to back off on HTTP 429. Let active checkouts finish
  # before retrying so a failed fetch cannot interrupt Git initialization.
  local opts=(-c --no-tags --no-clone-bundle --optimized-fetch --retry-fetches=6)
  repo sync "${opts[@]}" -j3 "$@" || {
    df -h .
    echo "Sync failed. Waiting 90 seconds before retrying with one worker."
    sleep 90
    repo sync "${opts[@]}" -j1 "$@"
  }
}
early=("${device[@]}" vendor/avium build/make hardware/lineage/compat packages/resources/devicesettings
       external/zstd external/rsync external/gson packages/apps/GameSpace packages/apps/MoonWidget)
sync_part "${early[@]}"
python3 "$work/port/prepare.py" --apply .
df -h .
if [[ $mode == prepare ]]; then
  # Finish the large toolchain and external checkouts first. Discard their
  # duplicate Git blobs before downloading the rest, never resync a trimmed tree.
  declare -A done_paths=()
  for path in "${early[@]}"; do done_paths[$path]=1; done
  bulk=()
  rest=()
  while read -r revision path; do
    [[ -z ${done_paths[$path]:-} ]] || continue
    case "$path" in
      prebuilts/*|external/*) bulk+=("$path") ;;
      *) rest+=("$path") ;;
    esac
  done < "$work/ci/sources.lock"
  (( ${#bulk[@]} && ${#rest[@]} ))
  sync_part "${bulk[@]}"
  bash "$work/ci/snapshot.sh" interim
  sync_part "${rest[@]}"
else
  sync_part
fi
python3 "$work/port/prepare.py" --apply .
bash "$work/ci/snapshot.sh"
# Match the standalone kernel's lower-memory link strategy on this runner.
sed -i 's/^CONFIG_LTO_CLANG_FULL=y$/CONFIG_LTO_CLANG_THIN=y/' kernel/xiaomi/mt6895/arch/arm64/configs/gki_defconfig
grep -x 'CONFIG_LTO_CLANG_THIN=y' kernel/xiaomi/mt6895/arch/arm64/configs/gki_defconfig
if [[ $mode == prepare ]]; then
  python3 "$work/ci/lock.py" "$RUNNER_TEMP/resolved.xml"
  # Kernel Make otherwise uses all CPUs in addition to Ninja's own jobs.
  sed -i 's/^KERNEL_MAKE_FLAGS += -j$(shell getconf _NPROCESSORS_ONLN)$/KERNEL_MAKE_FLAGS += -j2/' vendor/avium/config/BoardConfigKernel.mk
  grep -Fx 'KERNEL_MAKE_FLAGS += -j2' vendor/avium/config/BoardConfigKernel.mk
  # Add product-specific groups after Make has resolved the install list.
  cat "$work/ci/phase-targets.mk" >> build/make/core/main.mk
  # Pin Avium's wall-clock version string across midnight on long builds.
  sed -i "s/date -u +/date -u -d @$BUILD_EPOCH +/g" vendor/avium/config/version.mk
  grep -qF "date -u -d @$BUILD_EPOCH" vendor/avium/config/version.mk
  # Ninja compares dependency timestamps. A new checkout would otherwise
  # appear newer than every restored object on each successive machine.
  find . \( -name .repo -o -name .git -o -path ./out \) -prune -o \
    \( -type f -o -type l -o -type d \) -exec touch -h -d "@$BUILD_EPOCH" {} +
else
  bash "$work/ci/compile.sh"
fi
