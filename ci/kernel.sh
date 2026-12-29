#!/usr/bin/env bash
# Standalone kernel compile with the same three inputs as BoardConfigCommon.mk.
set -euo pipefail
sudo apt-get update -qq
sudo apt-get install -y bc bison flex libelf-dev libssl-dev libncurses-dev lz4 dwarves \
    binutils-aarch64-linux-gnu binutils-arm-linux-gnueabi device-tree-compiler
revision=$(python3 -c 'import xml.etree.ElementTree as E; print(E.parse("port/rembrandt.xml").find("project[@path=\"kernel/xiaomi/mt6895\"]").get("revision"))')
cd "$RUNNER_TEMP"
git init -q kernel
git -C kernel fetch --depth=1 --no-tags https://github.com/AviumUI-Devices/kernel_xiaomi_mt6895.git "$revision"
git -C kernel checkout --detach FETCH_HEAD
git clone --depth=1 -b lineage-20.0 https://github.com/LineageOS/android_prebuilts_clang_kernel_linux-x86_clang-r416183b.git clang
export PATH="$PWD/clang/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi-
export KBUILD_BUILD_USER=android KBUILD_BUILD_HOST=rembrandt
clang --version
mkdir -p kbuild
out=$PWD/kbuild
cd kernel
make O="$out" gki_defconfig
for fragment in xiaomi_mt6895 rembrandt; do
  bash scripts/kconfig/merge_config.sh -m -O "$out" "$out/.config" "arch/arm64/configs/vendor/$fragment.config"
  make O="$out" olddefconfig
done
grep -x 'CONFIG_TARGET_PRODUCT_REMBRANDT=y' "$out/.config"
cp "$out/.config" "$out/rembrandt.config"
make -j"$(nproc)" O="$out" Image.gz dtbs modules
test -s "$out/arch/arm64/boot/Image.gz"
find "$out" -name '*.ko' -printf '%f\n' | sort > "$out/modules-built.txt"
