#!/usr/bin/env bash
# Completed projects on this VM are never synced again. Preserve commit/tree
# objects for revision reporting, including across the two sync batches.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ $PWD == "$RUNNER_TEMP/android" && -d .repo/project-objects ]]
mountpoint -q "$PWD"
if [[ ${1:-} != interim ]]; then
  repo manifest -r -o "$RUNNER_TEMP/resolved.xml"
fi
df -h .
# Git stores a second compressed copy of all source and prebuilt binaries.
# On this disposable checkout retain just the trees and commits of large packs.
# Exclude kernel sources, device trees, and build tools which may inspect diffs.
python3 - <<'PY'
from pathlib import Path
import subprocess
import os

base = Path(".repo/project-objects").resolve()
total = 0
threshold_mib = 2 if os.environ.get("PHASE") == "ota" else 32
for folder in sorted(base.glob("**/objects/pack")):
    if not folder.resolve().is_relative_to(base):
        continue
    project = str(folder.relative_to(base))
    if any(k in project for k in ("kernel", "device_", "android_build", "platform/build", "vendor_avium")):
        continue
    packs = sorted(folder.glob("*.pack"))
    size = sum(p.stat().st_size for p in packs)
    if size < threshold_mib * 1024**2:
        continue
    # Point Git explicitly at this object store. Repo keeps its actual refs
    # in a separate directory. Enumerate objects independently of those refs.
    env = dict(os.environ, GIT_OBJECT_DIRECTORY=str(folder.parent))
    git = ["git", "--git-dir=.repo/manifests.git"]
    result = subprocess.check_output(git + ["cat-file", "--batch-all-objects",
        "--unordered", "--batch-check=%(objecttype) %(objectname)"], env=env)
    ids = b"".join(line.split()[1] + b"\n" for line in result.splitlines()
                   if line.startswith((b"commit ", b"tree ", b"tag ")))
    if not ids:
        continue
    new = subprocess.check_output(git + ["pack-objects", str(folder / "pack")],
                                  env=env, input=ids).decode().strip()
    idx = folder / ("pack-" + new + ".idx")
    subprocess.run(git + ["verify-pack", str(idx)], env=env, check=True)
    for pack in packs:
        if pack.stem != idx.stem:
            for ext in (".idx", ".rev", ".bitmap", ".pack"):
                pack.with_suffix(ext).unlink(missing_ok=True)
    total += size
print(f"Processed {total / 1024**3:.1f} GiB of Git object packs.")
PY
if [[ ${PHASE:-} == ota && ${1:-} != interim ]]; then
  # The checked-out LFS files stay in place. No more Git fetches on this VM.
  find .repo/projects .repo/project-objects -type f -path '*/lfs/objects/*' -delete
  sync -f .
fi
df -h .
