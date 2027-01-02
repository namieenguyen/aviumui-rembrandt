#!/usr/bin/env bash
# Each phase asks Android to resolve dependencies normally. Only the final
# phase invokes Avium's full build and packaging target.
k60e_ci_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd) || exit 1
# The merged checkpoint predates the vendor dependency fix. Refresh the
# changed Blueprint inputs after restore so Soong regenerates the install list.
patch_file="$k60e_ci_dir/../port/patches/keymint-variants.patch"
if ! git -C system/keymaster apply --reverse --check "$patch_file" 2>/dev/null; then
  git -C system/keymaster apply "$patch_file" || exit 1
fi
touch -c vendor/xiaomi/mt6895-common/Android.bp system/keymaster/Android.bp || exit 1
bash "$k60e_ci_dir/../port/patch-connectivity.sh" || exit 1
python3 "$k60e_ci_dir/../port/compat.py" apply || exit 1
# A restored Ninja record may be newer than the checkout's pinned timestamps.
touch -c packages/modules/Connectivity/bpf/{loader/NetBpfLoad,netd/BpfHandler}.cpp || exit 1
export CCACHE_DISABLE=1
# Avium defaults to n2. Both checkpoints and merging require Ninja's state.
export SOONG_NINJA=ninja NINJA_HIGHMEM_NUM_JOBS=1 NINJA_MIDMEM_NUM_JOBS=1
source build/envsetup.sh || exit 1
lunch lineage_rembrandt-cp4a-userdebug || exit 1
[[ $TARGET_PRODUCT == lineage_rembrandt && $TARGET_RELEASE == cp4a &&
   $(_get_build_var_cached TARGET_DEVICE) == rembrandt ]] || exit 1
[[ $SOONG_NINJA == ninja ]] || { echo "::error::Ninja override was lost"; exit 1; }
phase=${1:-ota}
jobs=2
case "$phase" in
  boot)   goals=(k60e-host bootimage vendorbootimage); images=(boot vendor_boot) ;;
  native) goals=(vendorimage odmimage vendor_dlkmimage odm_dlkmimage); images=(vendor odm vendor_dlkm odm_dlkm) ;;
  system) goals=(systemimage); images=(system) ;;
  apps)   goals=(systemextimage productimage); images=(system_ext product) ;;
  ota)    goals=(bacon); images=() ;;
  *) echo "Unknown ROM phase $phase" >&2; exit 2 ;;
esac
# k60e-host and the two *_dlkmimage goals are Make targets. Automatic
# analysis passes them to Blueprint as unknown modules, forcing full-tree
# analysis. Use the same product graph Avium selects for systemimage/bacon.
export SOONG_PARTIAL_ANALYSIS=droid
export SOONG_PARTIAL_ANALYSIS_EXTRA_TARGETS=libkeymint
# Report a bounded sample of why restored system tasks need rebuilding.
# Use the existing graph for this read-only probe. The real build regenerates it.
if [[ $phase == system && -s out/.ninja_log ]]; then
  for graph in out/combined-*.ninja; do
    [[ -f $graph ]] || continue
    echo "Checking restored Ninja dependencies in $graph"
    timeout -k 10s 90s prebuilts/build-tools/linux-x86/bin/ninja -n -d explain \
      -o usesphonyoutputs=yes -f "$graph" systemimage 2>&1 |
      awk '/ninja: error/ || (/ninja explain:/ && /older than|command line changed|deps.*(missing|stale)|no command line/){if (++n <= 80) print substr($0,1,500)}' || true
    break
  done
fi
echo "K60E phase $phase — m ${goals[*]} -j$jobs"
m "${goals[@]}" -j"$jobs" || exit 1
set -eo pipefail
cd out/target/product/rembrandt
if [[ $phase == native || $phase == ota ]]; then
  bash "$k60e_ci_dir/check-keymint.sh" vendor
  python3 "$k60e_ci_dir/../port/compat.py" vendor
fi
if [[ $phase == boot || $phase == ota ]]; then
  python3 "$k60e_ci_dir/../port/compat.py" recovery
fi
if [[ $phase == system || $phase == ota ]]; then
  bash "$k60e_ci_dir/check-connectivity.sh" system/apex/com.android.tethering.capex
fi
for image in "${images[@]}"; do
  [[ -s $image.img ]] || { echo "::error::Missing $image.img after $phase"; exit 1; }
  du -h "$image.img"
done
if [[ $phase == ota ]]; then
  for package in AviumUI-17.2.*-rembrandt-*-Unofficial-Vanilla.zip; do
    sha256sum --check "$package.sha256sum"
    unzip -p "$package" META-INF/com/android/metadata | grep -x 'pre-device=rembrandt'
  done
fi
