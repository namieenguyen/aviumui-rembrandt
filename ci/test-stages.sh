#!/usr/bin/env bash
# Exercise the real workflow dependencies with a tiny Ninja checkout, including
# an interrupted system phase. This mode never builds or uploads a ROM.
set -euo pipefail
state="$RUNNER_TEMP/android/out/phase"
case "$PHASE-$1" in
  boot-1)   bash ci/test-checkpoint.sh save; echo boot > "$state"; exit 0 ;;
  native-1) expected=boot ;;
  system-1) expected=native ;;
  system-2) expected=paused ;;
  apps-1)   expected=system ;;
  ota-1)    expected=apps ;;
  *) exit 2 ;;
esac
bash ci/test-checkpoint.sh restore
grep -Fx "$expected" "$state"
if [[ $PHASE-$1 == system-1 ]]; then
  echo paused > "$state"
  echo paused=true >> "$GITHUB_OUTPUT"
else
  echo "$PHASE" > "$state"
fi
