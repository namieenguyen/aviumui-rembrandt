"""Share only Ninja-tracked Soong intermediates between builds of the same tree."""
from decimal import Decimal
from pathlib import Path
import os
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile

LOG = Path('out/.ninja_log')
DEPS = Path('out/.ninja_deps')
PREFIX = 'out/soong/.intermediates/'
HEADER = b'# ninjadeps\n' + struct.pack('<I', 4)
FLAG = 1 << 31
MASK = (1 << 32) - 1


def records(path):
    with path.open('rb') as f:
        header = f.readline()
        if header not in (b'# ninja log v5\n', b'# ninja log v6\n', b'# ninja log v7\n'):
            raise ValueError(f'Unsupported Ninja log {header!r}')
        for line in f:
            fields = line.rstrip(b'\n').split(b'\t')
            if len(fields) >= 5:
                yield fields[3], line


def eligible(name):
    return name.startswith(PREFIX) and not {'', '.', '..'}.intersection(name.split('/'))


def pack():
    # No installed partitions, images, untracked files or build configuration.
    # Keep the log and dependencies for the receiving Ninja instance.
    with tempfile.TemporaryFile() as listing:
        listing.write(b'out/.ninja_log\0')
        if DEPS.is_file():
            listing.write(b'out/.ninja_deps\0')
        for raw in dict(records(LOG)):
            name = os.fsdecode(raw)
            if not eligible(name):
                continue
            try:
                mode = os.lstat(name).st_mode
            except FileNotFoundError:
                continue
            if stat.S_ISREG(mode):
                listing.write(raw + b'\0')
        listing.seek(0)
        subprocess.run(['tar', '--format=posix', '--pax-option=delete=atime,delete=ctime',
                        '--hard-dereference', '--no-recursion', '-I', 'zstd -T2 -3',
                        '-cf', '-', '--null', '-T', '-'], stdin=listing, check=True)


def deps_records(path, paths):
    # Ninja deps v4 uses a local path table. Every dependency record stores
    # an output ID, two timestamp words and a list of input IDs.
    with path.open('rb') as f:
        if f.read(len(HEADER)) != HEADER:
            raise ValueError('Unsupported Ninja dependencies')
        while size := f.read(4):
            tag, = struct.unpack('<I', size)
            length = tag & ~FLAG
            if length % 4 or not 4 <= length <= 1024 * 1024:
                raise ValueError('Invalid Ninja dependency record')
            data = f.read(length)
            if len(data) != length:
                raise ValueError('Truncated Ninja dependencies')
            if tag & FLAG:
                yield struct.unpack(f'<{length // 4}I', data)
            else:
                check, = struct.unpack('<I', data[-4:])
                if check != (len(paths) ^ MASK):
                    raise ValueError('Invalid Ninja path index')
                paths.append(data[:-4].rstrip(b'\0'))


def add_deps(other, added):
    if not other.exists():
        return
    paths = []
    if DEPS.exists():
        for _ in deps_records(DEPS, paths):
            pass
    else:
        DEPS.write_bytes(HEADER)
    ids = {path: i for i, path in enumerate(paths)}
    if len(ids) != len(paths):
        raise ValueError('Duplicate paths in base dependency table')
    with DEPS.open('ab') as f:
        def intern(path):
            if path not in ids:
                ids[path] = len(ids)
                padded = path + b'\0' * (-len(path) % 4)
                f.write(struct.pack('<I', len(padded) + 4) + padded +
                        struct.pack('<I', ids[path] ^ MASK))
            return ids[path]

        source = []
        for record in deps_records(other, source):
            output, low, high, *inputs = record
            if source[output] not in added:
                continue
            values = [intern(source[output]), low, high]
            values.extend(intern(source[i]) for i in inputs)
            f.write(struct.pack(f'<{len(values)+1}I', FLAG | (len(values)*4), *values))


def merge():
    added = set()
    with tempfile.TemporaryDirectory() as folder:
        log, deps = (Path(folder) / path.name for path in (LOG, DEPS))
        parents = {Path('.')}
        with subprocess.Popen(['zstd', '-dc'], stdout=subprocess.PIPE) as decoder:
            with tarfile.open(fileobj=decoder.stdout, mode='r|', bufsize=65536) as archive:
                for item in archive:
                    if not item.isreg():
                        raise ValueError('Expected only regular files')
                    if item.name in (str(LOG), str(DEPS)):
                        dest = Path(folder) / Path(item.name).name
                    else:
                        if not eligible(item.name):
                            raise ValueError('Unexpected output path')
                        dest = Path(item.name)
                        if dest.parent not in parents:
                            for directory in reversed(dest.parents):
                                if directory not in parents:
                                    if directory.is_symlink():
                                        raise ValueError('Cannot import through a symlink')
                                    directory.mkdir(exist_ok=True)
                                    parents.add(directory)
                    try:
                        stream = dest.open('xb')
                    except FileExistsError:
                        continue  # The canonical build always wins.
                    with stream:
                        shutil.copyfileobj(archive.extractfile(item), stream, 1024 * 1024)
                    if dest not in (log, deps):
                        os.chmod(dest, item.mode & 0o777)
                        stamp = int(Decimal(item.pax_headers.get('mtime', str(item.mtime))) * 10**9)
                        os.utime(dest, ns=(stamp, stamp))
                        added.add(os.fsencode(item.name))
            # Drain optional tar padding before waiting for the decoder.
            while decoder.stdout.read(65536):
                pass
            if decoder.wait():
                raise ValueError('Checkpoint decompression failed')
        with LOG.open('rb') as base, log.open('rb') as incoming:
            if base.readline() != incoming.readline():
                raise ValueError('Incompatible Ninja versions')
        rows = dict(records(log))
        if not added.issubset(rows):
            raise ValueError('Missing Ninja command records')
        add_deps(deps, added)
        with LOG.open('ab') as f:
            for name in sorted(added):
                f.write(rows[name])
        print(f'Imported {len(added)} new Soong outputs with their Ninja records')


if __name__ == '__main__':
    {'pack': pack, 'merge': merge}[sys.argv[1]]()
