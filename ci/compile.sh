#!/usr/bin/env bash
# Each phase asks Android to resolve dependencies normally. Only the final
# phase invokes Avium's full build and packaging target.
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
echo "K60E phase $phase — m ${goals[*]} -j$jobs"
m "${goals[@]}" -j"$jobs" || exit 1
set -eo pipefail
cd out/target/product/rembrandt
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
