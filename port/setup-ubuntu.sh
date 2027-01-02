#!/usr/bin/env bash
# For a dedicated Ubuntu 24.04 x86-64 builder, run as the runner account.
set -e
sudo apt-get update
sudo apt-get install -y bc bison build-essential ccache cpio curl flex g++-multilib \
  gcc-multilib git git-lfs gnupg gperf imagemagick lib32z1-dev libc6-dev-i386 \
  libelf-dev libgl1-mesa-dev liblz4-tool libncurses-dev libssl-dev libxml2-utils \
  lzop patchelf pngcrush python3 python-is-python3 repo rsync schedtool squashfs-tools \
  unzip x11proto-core-dev xsltproc zip zlib1g-dev
git lfs install --skip-repo
git config --global --get user.name >/dev/null || git config --global user.name 'Android Builder'
git config --global --get user.email >/dev/null || git config --global user.email 'builder@localhost.invalid'
