"""Verify the full OTA checkpoint saved after merging all four builds."""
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


def validate(run, source):
    if (run['id'] != source['id'] or run['head_sha'] != source['sha']
            or run['head_repository']['full_name'] != prior['repo']
            or run['run_number'] != source['number'] or run['run_attempt'] != 1
            or run['event'] != 'workflow_dispatch' or run['head_branch'] != 'main'
            or run['path'] != '.github/workflows/' + source['workflow']
            or run['status'] != 'completed'):
        raise ValueError('Untrusted or unfinished recovery source')


def read_index(index):
    with zipfile.ZipFile(io.BytesIO(api(f'artifacts/{index}/zip'))) as archive:
        return json.loads(archive.read('index.json'))


def verify(name, mode, source, artifacts):
    expected = '/'.join([prior['repo'], str(source['id']), source['sha'],
                         str(Path(os.environ['RUNNER_TEMP']) / 'android')])
    index = artifacts.get(name + '-index')
    if not index:
        raise ValueError(f'Missing or expired {name} index')
    data = read_index(index)
    if data['identity'] != expected or data['partial'] is not (mode == 'merge'):
        raise ValueError(f'Incompatible checkpoint {name}')
    if not data['blocks'] or any(artifacts.get(f'{name}-{i}') != b['id']
                                 for i, b in enumerate(data['blocks'])):
        raise ValueError(f'Incomplete checkpoint {name}')
    print(f"Verified index and {len(data['blocks'])} artifact IDs for {name}")


def main():
    if os.environ['GITHUB_REPOSITORY'] != prior['repo']:
        raise ValueError('Wrong repository')
    checkpoints = {}
    for source in prior['sources']:
        path = f"runs/{source['id']}"
        validate(json.loads(api(path)), source)
        pages = json.loads(api(path + '/artifacts?per_page=100', '--paginate', '--slurp'))
        artifacts = {a['name']: a['id'] for page in pages for a in page['artifacts']
                     if not a['expired']}
        for name, mode in source['checkpoints'].items():
            phase = name.split('-')[2]
            if phase != 'ota' or mode != 'restore' or name.endswith('-unfinished'):
                raise ValueError('Expected a full, paused OTA checkpoint')
            if phase in checkpoints:
                raise ValueError(f'Duplicate phase {phase}')
            verify(name, mode, source, artifacts)
            checkpoints[phase] = 'prior-' + name
    if set(checkpoints) != {'ota'}:
        raise ValueError('Missing OTA checkpoint')
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        print(f"build_id={prior['build_id']}", file=out)
        for phase, checkpoint in checkpoints.items():
            print(f'{phase}={checkpoint}', file=out)


if __name__ == '__main__':
    main()
