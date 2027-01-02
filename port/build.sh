#!/usr/bin/env bash
# Use a separate, persistent Android checkout, outside the Actions workspace.
set -e
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
case "${1:-build}" in
  check) exec python3 "$here/prepare.py" ;;
  graph) goal=nothing ;;
  build) goal=bacon ;;
  *) echo "Usage: bash $0 [check|graph|build]" >&2; exit 2 ;;
esac
[[ "$(uname -sm)" == 'Linux x86_64' ]] || { echo 'Use an x86-64 Linux builder.' >&2; exit 1; }
for tool in repo git git-lfs python3 patchelf readelf unzip sha256sum flock lz4 cpio; do
  command -v "$tool" >/dev/null || { echo "Missing $tool. See README.md" >&2; exit 1; }
done
root="${BUILD_ROOT:-$HOME/android}/avium-17.2-rembrandt"
mkdir -p "$root"
cd "$root"
root=$PWD
exec 9<.
flock -n 9 || { echo 'Another job is using this checkout.' >&2; exit 1; }
if [[ ! -f .rembrandt-17.2 ]]; then
  [[ -z "$(ls -A)" ]] || { echo "Choose a new BUILD_ROOT. $root already has files." >&2; exit 1; }
  touch .rembrandt-17.2
fi
# The checkout persists across self-hosted runs. Count space it already occupies.
free=$(df -B1 --output=avail . | tail -1)
used=$(du -sx -B1 . | cut -f1)
if (( free + used < 400000000000 )); then
  echo "Allow 400 GB for the Android checkout and build. Set BUILD_ROOT to a larger disk." >&2
  exit 1
fi
export GIT_TERMINAL_PROMPT=0
unset OUT_DIR OUT_DIR_COMMON_BASE TARGET_PRODUCT TARGET_RELEASE TARGET_BUILD_VARIANT
repo init -u https://github.com/AviumUI/android_manifests -b avium-17.2 --git-lfs --depth=1 --no-clone-bundle </dev/null
mkdir -p .repo/local_manifests
cp "$here/rembrandt.xml" .repo/local_manifests/rembrandt.xml
repo sync -c -j"${SYNC_JOBS:-6}" --no-clone-bundle --no-tags --fail-fast
python3 "$here/prepare.py" --apply .
bash "$here/patch-connectivity.sh"
python3 "$here/compat.py" apply
# Android's environment uses commands with expected nonzero status during setup.
set +e
source build/envsetup.sh || exit 1
lunch lineage_rembrandt-cp4a-userdebug || exit 1
[[ $TARGET_PRODUCT == lineage_rembrandt && $TARGET_RELEASE == cp4a &&
   $TARGET_BUILD_VARIANT == userdebug && $(_get_build_var_cached TARGET_DEVICE) == rembrandt ]] ||
  { echo 'K60E target selection failed.' >&2; exit 1; }
m "$goal" -j"${BUILD_JOBS:-8}" || exit 1
set -e
if [[ $goal == nothing ]]; then
  echo 'Android build graph passed. No ROM requested.'
  exit 0
fi
out="$PWD/out/target/product/rembrandt"
cd "$out"
python3 "$here/compat.py" vendor
python3 "$here/compat.py" recovery
# Check the OTA's own metadata before exporting any image.
shopt -s nullglob
packages=(AviumUI-17.2.*-rembrandt-*-Unofficial-Vanilla.zip)
(( ${#packages[@]} )) || { echo 'Missing K60E OTA ZIP.' >&2; exit 1; }
rom=${packages[0]}
for candidate in "${packages[@]}"; do
  if [[ $candidate -nt $rom ]]; then rom=$candidate; fi
done
sha256sum -c "$rom.sha256sum"
unzip -p "$rom" META-INF/com/android/metadata | grep -qx 'pre-device=rembrandt' ||
  { echo 'OTA metadata did not match rembrandt.' >&2; exit 1; }
echo "K60E OTA: $out/$rom"
if [[ -n ${ARTIFACT_DIR:-} ]]; then
  mkdir -p "$ARTIFACT_DIR"
  cp "$rom" "$rom.sha256sum" "$ARTIFACT_DIR/"
  for img in boot.img vendor_boot.img dtbo.img vbmeta.img; do
    if [[ -f "$img" ]]; then cp "$img" "$ARTIFACT_DIR/"; fi
  done
  cd "$root"
  repo manifest -r -o "$ARTIFACT_DIR/sources.xml"
  cp -r "$here/patches" "$ARTIFACT_DIR/"
fi
