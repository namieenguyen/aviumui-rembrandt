#!/usr/bin/env bash
# The caller runs this process group under a deadline in checkpointed builds.
export CCACHE_DISABLE=1
source build/envsetup.sh || exit 1
lunch lineage_rembrandt-cp4a-userdebug || exit 1
[[ $TARGET_PRODUCT == lineage_rembrandt && $TARGET_RELEASE == cp4a &&
   $(_get_build_var_cached TARGET_DEVICE) == rembrandt ]] || exit 1
m bacon -j3 || exit 1
set -e
cd out/target/product/rembrandt
for package in AviumUI-17.2.*-rembrandt-*-Unofficial-Vanilla.zip; do
  sha256sum --check "$package.sha256sum"
  unzip -p "$package" META-INF/com/android/metadata | grep -x 'pre-device=rembrandt'
done
