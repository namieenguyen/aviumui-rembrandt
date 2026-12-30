"""Select usable system and app checkpoints from the pinned parallel build."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

prior = json.loads(Path(__file__).with_name('recovery.json').read_text())
base = f"repos/{prior['repo']}/actions"


def api(path, *args):
    return subprocess.check_output(['gh', 'api', f'{base}/{path}', *args])


def validate(run):
    if (run['id'] != prior['id'] or run['head_sha'] != prior['sha']
            or run['head_repository']['full_name'] != prior['repo']
            or run['run_number'] != prior['number'] or run['run_attempt'] != 1
            or run['event'] != 'workflow_dispatch' or run['head_branch'] != 'main'
            or run['path'] != '.github/workflows/sessions.yml'):
        raise ValueError('Untrusted recovery source')


def select(phase, artifacts, read_index):
    # A complete set of blocks is required even if the index was uploaded.
    for session in range(4, 0, -1):
        name = f'k60e-stage-{phase}-{session}-1'
        index = artifacts.get(name + '-index')
        if not index:
            continue
        data = read_index(index)
        expected = '/'.join([prior['repo'], str(prior['id']), prior['sha'],
                             str(Path(os.environ['RUNNER_TEMP']) / 'android')])
        if data['identity'] != expected or not isinstance(data['partial'], bool):
            raise ValueError('Incompatible checkpoint')
        if not data['blocks'] or any(artifacts.get(f'{name}-{i}') != b['id']
                                     for i, b in enumerate(data['blocks'])):
            continue
        # The prior workflow publishes a partial archive only after all
        # phase images passed validation. A full archive means it paused.
        return ('done' if data['partial'] else 'resume'), 'prior-' + name
    return 'build', ''


def read_index(index):
    with zipfile.ZipFile(io.BytesIO(api(f'artifacts/{index}/zip'))) as archive:
        return json.loads(archive.read('index.json'))


def main(mode):
    if os.environ['GITHUB_REPOSITORY'] != prior['repo']:
        raise ValueError('Wrong repository')
    path = f"runs/{prior['id']}"
    run = json.loads(api(path))
    validate(run)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        if mode == 'start':
            print(f"build_id={prior['epoch']}-{prior['number']}", file=out)
            return
        if mode != 'collect' or run['status'] != 'completed':
            raise ValueError('Expected the pinned workflow to have finished')
        pages = json.loads(api(path + '/artifacts?per_page=100', '--paginate', '--slurp'))
        artifacts = {a['name']: a['id'] for page in pages for a in page['artifacts']
                     if not a['expired']}
        for phase in ('system', 'apps'):
            state, name = select(phase, artifacts, read_index)
            print(phase, state, name)
            print(f'{phase}={name}\n{phase}_state={state}', file=out)


if __name__ == '__main__':
    main(sys.argv[1])
