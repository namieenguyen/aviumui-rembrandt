#!/usr/bin/env bash
# Restricted to a new, disposable GitHub-hosted Linux VM.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted && ${ImageOS:-} == ubuntu24 ]]
df -h /
# Retire unused VM SDKs only on this job. Android supplies its own toolchains.
sudo rm -rf -- /usr/local/lib/android/sdk /usr/share/dotnet /opt/ghc /usr/local/.ghcup /opt/hostedtoolcache/CodeQL
sudo rm -rf -- /usr/share/swift /usr/local/lib/android/ndk /usr/local/share/boost \
  /opt/microsoft/powershell /opt/hostedtoolcache/{Ruby,Python,go,Java_Temurin-Hotspot_jdk} \
  /usr/local/share/chromium /usr/local/share/powershell /opt/google/chrome /opt/microsoft/msedge
sudo apt-get install -y btrfs-progs
mkdir "$RUNNER_TEMP/android"
# Keep headroom for the host OS, logs, and low-memory compilation.
avail=$(df -BM --output=avail "$RUNNER_TEMP" | tail -1 | tr -dc '0-9')
(( avail >= 16000 )) || { echo 'Insufficient space even for the host toolchain'; exit 1; }
if (( avail > 50000 )); then
  sudo fallocate -l 8G "$RUNNER_TEMP/extra.swap"
  sudo chmod 600 "$RUNNER_TEMP/extra.swap"
  sudo mkswap "$RUNNER_TEMP/extra.swap"
  sudo swapon "$RUNNER_TEMP/extra.swap"
  (( avail -= 8192 ))
fi
truncate -s "$(( avail - 4096 ))M" "$RUNNER_TEMP/android.img"
mkfs.btrfs -q -m single "$RUNNER_TEMP/android.img"
sudo mount -o loop,compress-force=zstd:3,noatime "$RUNNER_TEMP/android.img" "$RUNNER_TEMP/android"
sudo chown "$(id -u):$(id -g)" "$RUNNER_TEMP/android"
df -h "$RUNNER_TEMP/android"
free -h
