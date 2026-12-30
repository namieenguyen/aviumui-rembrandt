"""Apply the last successful sync's revisions without changing project paths."""
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

def pin(manifest, output=None):
    locked = dict(line.split()[::-1] for line in Path(__file__).with_name('sources.lock').read_text().splitlines())
    tree = ET.parse(manifest)
    default = tree.find('default')
    remotes = {r.get('name'): r.get('revision') for r in tree.findall('remote')}
    entries = {p.get('path', p.get('name')): p for p in tree.findall('project')}
    if locked.keys() != entries.keys():
        raise SystemExit(f'Project set changed: {locked.keys() ^ entries.keys()}')
    local = ET.Element('manifest')
    for path, sha in locked.items():
        p = entries[path]
        if not re.fullmatch('[0-9a-f]{40}', sha):
            raise SystemExit(f'Invalid revision for {path}')
        ref = p.get('revision') or remotes[p.get('remote', default.get('remote'))] or default.get('revision')
        if ref == sha:
            continue
        if output is None or re.fullmatch('[0-9a-f]{40}', ref):
            raise SystemExit(f'Unexpected source revision for {path}: {ref} vs {sha}')
        if not ref.startswith('refs/'):
            ref = 'refs/heads/' + ref
        ET.SubElement(local, 'extend-project', name=p.get('name'), path=path, revision=sha, upstream=ref)
    if output:
        ET.indent(local)
        ET.ElementTree(local).write(output, encoding='utf-8', xml_declaration=True)
    print(f'Checked {len(entries)} locked source revisions')

if __name__ == '__main__':
    pin(*sys.argv[1:])
