"""Validate the two full Ninja snapshots from the same pinned Android build."""
import io
import json
import os
from pathlib import Path
import subprocess
import zipfile

prior = json.loads(Path(__file__).with_name('recovery.json').read_text())
base = f"repos/{prior['repo']}/actions"


def api(path, *args):
    return subprocess.check_output(['gh', 'api', f'{base}/{path}', *args])


def select(name, source):
    path = f"runs/{source['id']}"
    run = json.loads(api(path))
    if (run['id'] != source['id'] or run['head_sha'] != source['sha']
            or run['head_repository']['full_name'] != prior['repo']
            or run['run_number'] != source['number'] or run['run_attempt'] != 1
            or run['event'] != 'workflow_dispatch' or run['head_branch'] != 'main'
            or run['path'] != '.github/workflows/' + source['workflow']
            or run['status'] != 'completed'):
        raise ValueError('Untrusted recovery source')

    pages = json.loads(api(path + '/artifacts?per_page=100', '--paginate', '--slurp'))
    artifacts = {a['name']: a['id'] for page in pages for a in page['artifacts']
                 if not a['expired']}
    index = artifacts.get(name + '-index')
    if not index:
        return ''
    with zipfile.ZipFile(io.BytesIO(api(f'artifacts/{index}/zip'))) as archive:
        data = json.loads(archive.read('index.json'))
    expected = '/'.join([prior['repo'], str(source['id']), source['sha'],
                         str(Path(os.environ['RUNNER_TEMP']) / 'android')])
    if data['identity'] != expected or data['partial'] is not False:
        raise ValueError('Incompatible checkpoint')
    if not data['blocks'] or any(artifacts.get(f'{name}-{i}') != b['id']
                                 for i, b in enumerate(data['blocks'])):
        return ''
    print(f"Verified index and {len(data['blocks'])} artifact IDs for {name}")
    return 'prior-' + name


def main():
    if os.environ['GITHUB_REPOSITORY'] != prior['repo']:
        raise ValueError('Wrong repository')
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        print(f"build_id={prior['build_id']}", file=out)
        for name, source in prior['sources'].items():
            phase = name.split('-')[2]
            checkpoint = select(name, source)
            if not checkpoint:
                print(f"::warning::{name} unavailable. Starting its jobs from scratch.")
            print(f'{phase}={checkpoint}', file=out)


if __name__ == '__main__':
    main()
