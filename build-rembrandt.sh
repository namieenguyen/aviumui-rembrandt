#!/usr/bin/env bash
# Run on a configured Android build host. No flashing or host package installation.
set -e
case "${1:-16}" in
  17.2)
    shift
    if [[ ${1:-} == --manifest ]]; then exec cat "$(dirname "$0")/port/rembrandt.xml"; fi
    exec bash "$(dirname "$0")/port/build.sh" "$@"
    ;;
  16)   release=bp2a; xiaomi=lineage-23.0; policy=AviumUI-Devices/device_mediatek_sepolicy_vndr; policy_branch=avium-16; config=avium_common.mk ;;
  16.2) release=bp4a; xiaomi=avium-16.2; policy=LineageOS/android_device_mediatek_sepolicy_vndr; policy_branch=lineage-23.2; config=lineage_rembrandt.mk ;;
  *) echo "Usage: bash $0 [16|16.2|17.2] [--manifest]" >&2; exit 2 ;;
esac
branch=avium-${1:-16}
manifest() {
  cat <<XML
<?xml version="1.0" encoding="UTF-8"?>
<manifest>
  <remote name="rembrandt-github" fetch="https://github.com/" />
  <project remote="rembrandt-github" path="device/xiaomi/rubens" name="AviumUI-Devices/device_xiaomi_rubens" revision="$branch" />
  <project remote="rembrandt-github" path="device/xiaomi/mt6895-common" name="AviumUI-Devices/device_xiaomi_mt6895-common" revision="$branch" />
  <project remote="rembrandt-github" path="kernel/xiaomi/mt6895" name="AviumUI-Devices/kernel_xiaomi_mt6895" revision="$branch" clone-depth="1" />
  <project remote="rembrandt-github" path="vendor/xiaomi/rubens" name="AviumUI-Rubens/android_vendor_xiaomi_rubens" revision="$branch" clone-depth="1" />
  <project remote="rembrandt-github" path="vendor/xiaomi/mt6895-common" name="AviumUI-Devices/vendor_xiaomi_mt6895-common" revision="$branch" clone-depth="1" />
  <project remote="rembrandt-github" path="vendor/mediatek/ims" name="AviumUI-Rubens/vendor_mediatek_ims" revision="android-16" />
  <project remote="rembrandt-github" path="hardware/mediatek" name="AviumUI-Devices/hardware_mediatek" revision="$branch" />
  <project remote="rembrandt-github" path="hardware/xiaomi" name="AviumUI-Devices/hardware_xiaomi" revision="$xiaomi" />
  <project remote="rembrandt-github" path="device/mediatek/sepolicy_vndr" name="$policy" revision="$policy_branch" />
</manifest>
XML
}
if [[ ${2:-} == --manifest ]]; then manifest; exit 0; fi
if (( $# > 1 )); then echo "Unknown argument: $2" >&2; exit 2; fi
for tool in repo git git-lfs python3; do
  command -v "$tool" >/dev/null || { echo "Install $tool first." >&2; exit 1; }
done
root="${BUILD_ROOT:-$HOME/android}/$branch-rembrandt"
mkdir -p "$root"
cd "$root"
if [[ ! -f .rembrandt-build && -n "$(ls -A)" ]]; then
  echo "Refusing to modify an existing source directory: $root" >&2
  exit 1
fi
touch .rembrandt-build
repo init -u https://github.com/AviumUI/android_manifests -b "$branch" --git-lfs
mkdir -p .repo/local_manifests
manifest > .repo/local_manifests/rembrandt.xml
repo sync -c -j"${SYNC_JOBS:-6}" --no-clone-bundle --no-tags --fail-fast

# Make a personal Vanilla build without the upstream official label or Google IME.
cfg="device/xiaomi/rubens/$config"
sed -i -E '/^(AVIUM_IS_OFFICIAL|WITH_GMS|TARGET_INCLUDE_GOOGLEIME|TARGET_GOOGLEIME_OVERRIDE_IME|AVIUM_FORCE_SET_FAKE_PROP)[[:space:]]*:=/s/:=.*/:= false/; s/^AVIUM_BUILDTYPE[[:space:]]*:=.*/AVIUM_BUILDTYPE := Unofficial/; s/^AVIUM_MAINTAINER[[:space:]]*:=.*/AVIUM_MAINTAINER := Local/' "$cfg"
grep -q '^AVIUM_IS_OFFICIAL := false' "$cfg"
grep -q '^WITH_GMS := false' "$cfg"

# Android's shell functions may run probes that return nonzero.
set +e
source build/envsetup.sh || exit 1
lunch "lineage_rembrandt-$release-userdebug" || exit 1
[[ "$(get_build_var TARGET_DEVICE)" == rembrandt ]] || { echo 'Unexpected device' >&2; exit 1; }
m bacon -j"${BUILD_JOBS:-6}" || exit 1
echo "Build output: $root/out/target/product/rembrandt/"
