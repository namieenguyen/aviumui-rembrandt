#!/usr/bin/env bash
# Use real depfiles, a shared object, and a distinct target for each runner.
set -euo pipefail
cd "$RUNNER_TEMP/android"
cat >build.ninja <<'NINJA'
builddir = out
rule compile
  command = cc -MMD -MF $out.d -c $in -o $out
  depfile = $out.d
  deps = gcc
NINJA
dir=out/soong/.intermediates
for part in shared boot native system apps; do
  echo "#define RESULT 42" > "$part.h"
  printf '#include "%s.h"\nint %s(void) {return RESULT;}\n' "$part" "$part" > "$part.c"
  touch -d @1700000000 "$part.h" "$part.c"
  echo "build $dir/$part.o: compile $part.c" >> build.ninja
done
if [[ $PHASE != ota ]]; then
  ninja "$dir/shared.o" "$dir/$PHASE.o"
  if [[ $PHASE == boot ]]; then
    stat -c '%y' "$dir/shared.o" > out/shared-time
  elif [[ $PHASE == system && $1 == 1 ]]; then
    echo paused=true >> "$GITHUB_OUTPUT"
  elif [[ $PHASE == system ]]; then
    ninja -n "$dir/system.o" 2>&1 | grep -F 'no work to do'
  fi
  exit 0
fi
test "$(stat -c '%y' "$dir/shared.o")" = "$(cat out/shared-time)"
ninja -n 2>&1 | grep -F 'no work to do'
# The merged dependency database must still notice a changed implicit input.
touch -d '+1 minute' apps.h
ninja -n -v 2>&1 | tee plan
grep -F 'apps.c' plan
if grep -Eq '(shared|boot|native|system)\.c' plan; then exit 1; fi
