"""Keep the cloud benchmark moving while GitHub's cron scheduler is delayed."""
from datetime import datetime, timezone
import json
import os
import subprocess
import time
import urllib.request

from benchmark import TOTAL, selected_entries, slot_start


ACTIVE = {'queued', 'in_progress', 'waiting', 'requested', 'pending'}
POLL_SECONDS = 90
HANDOFF_AFTER = 2 * 60 * 60 + 20 * 60
EXIT_AFTER = 3 * 60 * 60


def api(path, body=None):
    repository = os.environ['GITHUB_REPOSITORY']
    request = urllib.request.Request(
        f'https://api.github.com/repos/{repository}/actions/workflows/{path}',
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
            'Accept': 'application/vnd.github+json',
            'Content-Type': 'application/json',
            'X-GitHub-Api-Version': '2022-11-28',
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read()
        return json.loads(content) if content else None


def latest_history():
    subprocess.run(['git', 'fetch', '--quiet', '--depth=1', 'origin', 'main'], check=True, timeout=45)
    return json.loads(subprocess.check_output(['git', 'show', 'FETCH_HEAD:data/history.json'], timeout=30))


def collection_running():
    runs = api('research.yml/runs?branch=main&per_page=20')['workflow_runs']
    return any(run['status'] in ACTIVE for run in runs)


def dispatch_collection():
    api('research.yml/dispatches', {'ref': 'main', 'inputs': {'benchmark_driver': 'true'}})
    print('Requested a collection for the current UTC slot.', flush=True)


def dispatch_successor():
    api('benchmark-driver.yml/dispatches', {'ref': 'main'})
    print('Successor controller queued for the next cloud runner.', flush=True)


def main():
    started = time.monotonic()
    handed_off = False
    while True:
        try:
            selected = selected_entries(latest_history())
            if len(selected) >= TOTAL:
                print(f'Benchmark complete: {len(selected)}/{TOTAL}.', flush=True)
                return

            now = datetime.now(timezone.utc)
            if slot_start(now) not in selected and not collection_running():
                dispatch_collection()

            elapsed = time.monotonic() - started
            if elapsed >= HANDOFF_AFTER and not handed_off:
                dispatch_successor()
                handed_off = True
            if handed_off and elapsed >= EXIT_AFTER:
                return
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(f'Controller operation failed ({type(error).__name__}); retrying.', flush=True)
        time.sleep(POLL_SECONDS)


if __name__ == '__main__':
    main()
