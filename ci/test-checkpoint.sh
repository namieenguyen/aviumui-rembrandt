#!/usr/bin/env bash
set -euo pipefail
cd "$RUNNER_TEMP/android"
cat >build.ninja <<'NINJA'
builddir = out
rule copy
  command = cp input out/result
build out/result: copy input
NINJA
echo 'rembrandt' > input
touch -d @1700000000 input
case $1 in
  save)
    ninja
    head -c 2500000 /dev/urandom > out/payload
    chmod +x out/payload
    ln -s payload out/link
    touch -d @1700000000.123456789 out/payload
    sha256sum out/payload > out/checksum
    ;;
  restore)
    sha256sum -c out/checksum
    test -x out/payload
    test "$(readlink out/link)" = payload
    test "$(date -r out/payload +%s.%N)" = 1700000000.123456789
    cmp input out/result
    ninja | grep -Fx 'ninja: no work to do.'
    ;;
  *) exit 2 ;;
esac
