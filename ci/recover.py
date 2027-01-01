"""Select verified outputs from the previous K60E run, newest session first."""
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


def validate(run, system):
    if (run['id'] != prior['id'] or run['head_sha'] != prior['sha']
            or run['head_repository']['full_name'] != prior['repo']
            or run['run_number'] != prior['number'] or run['run_attempt'] != 1
            or run['event'] != 'workflow_dispatch' or run['head_branch'] != 'main'
            or run['path'] != '.github/workflows/' + prior['workflow']
            or (system and run['status'] != 'completed')):
        raise ValueError('Untrusted or unfinished recovery source')


def read_index(index):
    with zipfile.ZipFile(io.BytesIO(api(f'artifacts/{index}/zip'))) as archive:
        return json.loads(archive.read('index.json'))


def select(phase, artifacts):
    expected = '/'.join([prior['repo'], str(prior['id']), prior['sha'],
                         str(Path(os.environ['RUNNER_TEMP']) / 'android')])
    for name in prior['sources'][phase]:
        index = artifacts.get(name + '-index')
        if not index:
            continue
        data = read_index(index)
        # Only a completed system image on the last runner can supply a
        # merge-only archive. A failed compiler saves a full output tree.
        finished = name == 'k60e-stage-system-4-1'
        if data['identity'] != expected or data['partial'] is not finished:
            raise ValueError('Incompatible checkpoint')
        if not data['blocks'] or any(artifacts.get(f'{name}-{i}') != b['id']
                                     for i, b in enumerate(data['blocks'])):
            continue
        print(f"Verified index and {len(data['blocks'])} artifact IDs for {name}")
        return 'prior-' + name, finished
    print(f'::warning::No complete {phase} snapshot. Starting from scratch.')
    return '', False


def main(mode):
    if os.environ['GITHUB_REPOSITORY'] != prior['repo'] or mode not in ('start', 'system'):
        raise ValueError('Wrong repository or mode')
    path = f"runs/{prior['id']}"
    validate(json.loads(api(path)), mode == 'system')
    pages = json.loads(api(path + '/artifacts?per_page=100', '--paginate', '--slurp'))
    artifacts = {a['name']: a['id'] for page in pages for a in page['artifacts']
                 if not a['expired']}
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        print(f"build_id={prior['build_id']}", file=out)
        for phase in (('system',) if mode == 'system' else ('native', 'apps')):
            checkpoint, finished = select(phase, artifacts)
            print(f'{phase}={checkpoint}', file=out)
            if phase == 'system':
                print(f'finished={str(finished).lower()}', file=out)


if __name__ == '__main__':
    main(sys.argv[1])
