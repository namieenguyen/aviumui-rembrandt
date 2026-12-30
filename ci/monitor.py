"""Report resource pressure and preserve the build's exit status."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

MIB = 1024 ** 2


def snapshot(group, root):
    def mib(name):
        path = group / name
        return int(path.read_text()) // MIB if path.exists() else '?'

    mem = {line.split(':')[0]: int(line.split()[1]) // 1024
           for line in Path('/proc/meminfo').read_text().splitlines()
           if line.startswith(('MemAvailable:', 'SwapFree:'))}
    events = (group / 'memory.events').read_text().strip().replace('\n', ', ')
    print(f"[{time.strftime('%H:%M:%S')}] MiB: build={mib('memory.current')} "
          f"peak={mib('memory.peak')} swapped={mib('memory.swap.current')} "
          f"host_available={mem['MemAvailable']} swap_free={mem['SwapFree']} "
          f"disk_free={shutil.disk_usage(root).free // MIB} | {events}")


def main():
    if os.geteuid() == 0:
        raise SystemExit('Refusing to compile as root')
    group = Path('/sys/fs/cgroup') / next(
        line[3:].lstrip('/') for line in Path('/proc/self/cgroup').read_text().splitlines()
        if line.startswith('0::'))
    if (group / 'memory.max').read_text().strip() != str(int(os.environ['BUILD_LIMIT_MIB']) * MIB):
        raise SystemExit('Build memory limit was not applied')
    root = Path(os.environ['RUNNER_TEMP']) / 'android'
    test = os.environ['CHECKPOINT_TEST'] == 'true'
    args = ['bash', 'ci/test-stages.sh', sys.argv[1]] if test else ['bash', 'ci/rom.sh', 'compile']
    print(f'Build uid={os.geteuid()} CPUs={sorted(os.sched_getaffinity(0))}')
    snapshot(group, root)
    checked = False
    with subprocess.Popen(args) as job:
        while True:
            try:
                status = job.wait(timeout=60)
            except subprocess.TimeoutExpired:
                status = None
            snapshot(group, root)
            # Soong starts with an empty environment. Verify the two knobs
            # reached its allowlisted input without printing other variables.
            config = root / 'out/soong/soong.environment.available'
            if not checked and config.is_file():
                try:
                    entries = json.loads(config.read_text())['entries']
                except (KeyError, OSError, ValueError):
                    pass  # Soong may still be writing the file.
                else:
                    keys = ('SOONG_GOGC', 'SOONG_GOMEMLIMIT_MIB')
                    checked = all(entries.get(k) == os.environ[k] for k in keys)
                    if checked:
                        print('Soong received the GC and heap settings.')
                    elif status is not None:
                        print('::warning::Soong did not receive the expected memory settings.')
            if status is not None:
                return status if status >= 0 else 128 - status


if __name__ == '__main__':
    sys.exit(main())
