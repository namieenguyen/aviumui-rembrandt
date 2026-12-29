#!/usr/bin/env bash
# Experimental, ephemeral build with the standard host disk check replaced by
# a compressed working tree. Never used for the normal self-hosted build.
set -eo pipefail
work=$PWD
cd "$RUNNER_TEMP/android"
repo init -u https://github.com/AviumUI/android_manifests -b avium-17.2 --git-lfs --depth=1 --no-clone-bundle </dev/null
mkdir -p .repo/local_manifests
cp "$work/port/rembrandt.xml" .repo/local_manifests/
python3 "$work/ci/parallel.py" combine .repo/manifests "$work/workers" .repo/local_manifests/revisions.xml
repo manifest -o "$RUNNER_TEMP/inputs.xml"
# Start with the target-specific sources so patch problems surface early.
mapfile -t device < <(python3 -c 'import xml.etree.ElementTree as E;print(*(p.get("path") for p in E.parse(".repo/local_manifests/rembrandt.xml").findall("project")),sep="\n")')
sync_part() {
  repo sync -c --no-tags --no-clone-bundle --fail-fast -j4 "$@" || {
    df -h .
    repo sync -c --no-tags --no-clone-bundle --fail-fast -j2 "$@"
  }
}
sync_part "${device[@]}" vendor/avium build/make hardware/lineage/compat packages/resources/devicesettings
python3 "$work/port/prepare.py" --apply .
df -h .
sync_part
python3 "$work/port/prepare.py" --apply .
bash "$work/ci/snapshot.sh"
# Match the standalone kernel's lower-memory link strategy on this runner.
sed -i 's/^CONFIG_LTO_CLANG_FULL=y$/CONFIG_LTO_CLANG_THIN=y/' kernel/xiaomi/mt6895/arch/arm64/configs/gki_defconfig
grep -x 'CONFIG_LTO_CLANG_THIN=y' kernel/xiaomi/mt6895/arch/arm64/configs/gki_defconfig
export CCACHE_DISABLE=1
set +e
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
