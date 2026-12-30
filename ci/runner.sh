#!/usr/bin/env bash
# Put only compilation in a bounded scope. The Actions agent and artifact
# uploader remain outside it, even when the compiler runs out of memory.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted && ${ImageOS:-} == ubuntu24 ]]
(( EUID != 0 ))
ram=$(awk '/^MemTotal:/ {print int($2/1024)}' /proc/meminfo)
limit=$((ram - 2560))
(( limit >= 8192 )) || { echo "::error::Insufficient runner RAM ($ram MiB)"; exit 1; }
heap=$((limit - 2560))
if (( heap > 10240 )); then heap=10240; fi
cpus=$(python3 -c 'import os; ids=sorted(os.sched_getaffinity(0)); print(",".join(map(str,ids[:max(1,len(ids)-1)])))')
echo "Runner RAM ${ram} MiB, build limit ${limit} MiB, Soong soft limit ${heap} MiB, CPUs $cpus"

# Only systemd needs privilege. Drop it before running repository code and
# pass just the variables required by the build, including step outputs.
exec sudo -n /usr/bin/systemd-run --scope --quiet -p "MemoryMax=${limit}M" \
  /usr/bin/setpriv --reuid="$(id -u)" --regid="$(id -g)" --init-groups -- \
  /usr/bin/env -i HOME="$HOME" USER="$(id -un)" LOGNAME="$(id -un)" \
  PATH="$PATH" LANG=C.UTF-8 SHELL=/bin/bash GIT_TERMINAL_PROMPT=0 \
  RUNNER_TEMP="$RUNNER_TEMP" GITHUB_OUTPUT="$GITHUB_OUTPUT" PHASE="$PHASE" \
  BUILD_EPOCH="$BUILD_EPOCH" DEADLINE="$DEADLINE" ROM_NUMBER="$ROM_NUMBER" \
  GITHUB_RUN_NUMBER="$GITHUB_RUN_NUMBER" CHECKPOINT_TEST="$CHECKPOINT_TEST" \
  SOONG_GOGC=30 SOONG_GOMEMLIMIT_MIB="$heap" BUILD_LIMIT_MIB="$limit" \
  /usr/bin/taskset -c "$cpus" /usr/bin/python3 -u ci/monitor.py "$1"
