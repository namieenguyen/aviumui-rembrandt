"""Optionally continue the one pre-staging run of the same locked K60E port."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

PREVIOUS = json.loads(Path(__file__).with_name('predecessor.json').read_text())


def recovery(run, names):
    if (run['id'] != PREVIOUS['id'] or run['head_sha'] != PREVIOUS['sha']
            or run['head_repository']['full_name'] != PREVIOUS['repository']
            or run['event'] != 'workflow_dispatch' or run['head_branch'] != 'main'
            or run['path'] != '.github/workflows/sessions.yml'
            or run['run_number'] != PREVIOUS['number'] or run['status'] != 'completed'):
        raise ValueError('Expected the completed, trusted K60E workflow on main')
    if run['conclusion'] == 'success':
        return False, ''
    # The old action publishes the index last. Ignore partial uploads and test data.
    ready = []
    for name in names:
        match = re.fullmatch(r'(k60e-session-([1-3])-([0-9]+))-index', name)
        if match and match[1] + '-0' in names:
            ready.append((int(match[2]), int(match[3]), match[1]))
    return True, max(ready)[2] if ready else ''


def main(mode):
    start, checkpoint = True, ''
    if mode == 'fallback':
        repo = os.environ['GITHUB_REPOSITORY']
        if repo != PREVIOUS['repository']:
            raise ValueError('The fallback is specific to the original repository')
        path = f"repos/{repo}/actions/runs/{PREVIOUS['id']}"
        run = json.loads(subprocess.check_output(['gh', 'api', path]))
        names = subprocess.check_output([
            'gh', 'api', path + '/artifacts?per_page=100', '--paginate',
            '--jq', '.artifacts[] | select(.expired == false) | .name'
        ], text=True).splitlines()
        start, checkpoint = recovery(run, names)
    elif mode not in ('fresh', 'test'):
        raise ValueError('Unknown build mode')
    epoch = PREVIOUS['epoch'] if checkpoint else subprocess.check_output(
        ['git', 'log', '-1', '--format=%ct'], text=True).strip()
    number = PREVIOUS['number'] if checkpoint else os.environ['GITHUB_RUN_NUMBER']
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        print(f'start={str(start).lower()}\nprevious={checkpoint}\nbuild_id={epoch}-{number}', file=output)
    message = ('Testing phase order on a small Ninja project.' if mode == 'test' else
               'Previous workflow succeeded. No duplicate ROM build.' if not start else
               f'Continuing from {checkpoint}.' if checkpoint else
               'Starting the staged build from clean sources.')
    print(message)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as summary:
        print(message, file=summary)


if __name__ == '__main__':
    main(sys.argv[1])
