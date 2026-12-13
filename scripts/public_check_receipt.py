"""Reuse public browser and URL evidence for an unchanged candidate only.

The current candidate has already passed the independent full review. Only an
original successful main push may supply evidence. A cache miss, a new release,
a manual run or an invalid response takes the existing full path. Never download
a private artefact, extract a zip to disk or use a restored file as executable code.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import file_digest, sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile

from white_list_archive.publishing import public_links, public_snapshot

WORKFLOW = '.github/workflows/public-registry-review.yml'
REPO = public_snapshot.REPOSITORY
TTL = timedelta(hours=3)
PRIOR = Path('/tmp/previous-public-links.json')
REPORT = Path('/tmp/public-link-audit.json')
RECEIPT = Path('test-results/public-checks.json')
INPUTS = (WORKFLOW, 'scripts/public_check_receipt.py', 'pyproject.toml',
          'data/publication/public_snapshot.json', 'data/publication/multi_prefecture_pilot.json',
          'tests/public_portal_browser.cjs', 'src/white_list_archive/publishing/public_links.py',
          'src/white_list_archive/publishing/public_artifact.py',
          'src/white_list_archive/publishing/public_candidate_gate.py')


def fingerprint(root, runtime):
    selected = json.loads((root / 'data/publication/public_snapshot.json').read_bytes())
    public_snapshot.validate_manifest(selected)
    paths = sorted((root / 'public-site').rglob('*')) + [root / name for name in INPUTS]
    files = {}
    for path in paths:
        if path.is_symlink():
            raise ValueError('Unverifiable input')
        if path.is_file():
            with path.open('rb') as stream:
                digest = file_digest(stream, 'sha256').hexdigest()
            files[path.relative_to(root).as_posix()] = dict(sha256=digest, bytes=path.stat().st_size)
        elif not path.is_dir() or path.relative_to(root).as_posix() in INPUTS:
            raise ValueError('Missing input')
    # A no-row-change decision alone does not guarantee directory or history equality.
    if any(files['public-site/data/' + name] != spec for name, spec in selected['files'].items()):
        return None
    return sha256(json.dumps([runtime, files], sort_keys=True).encode()).hexdigest()


def api(path):
    return subprocess.check_output(['gh', 'api', f'repos/{REPO}/actions/{path}'], timeout=6)


def member(artifact, name, limit):
    if artifact['expired'] or not 0 < artifact['size_in_bytes'] <= 16_000_000:
        raise ValueError('Missing or oversized evidence')
    blob = api(f"artifacts/{int(artifact['id'])}/zip")
    if 'sha256:' + sha256(blob).hexdigest() != artifact['digest']:
        raise ValueError('Public evidence integrity mismatch')
    with ZipFile(BytesIO(blob)) as archive:
        if archive.namelist().count(name) != 1 or archive.getinfo(name).file_size > limit:
            raise ValueError('Unexpected public evidence')
        return archive.read(name)


def lookup(key, now):
    # No PR output or mutable branch cache can satisfy this check.
    deadline = time.monotonic() + 8
    runs = json.loads(api('workflows/public-registry-review.yml/runs?event=push&branch=main'
                          '&status=success&per_page=8'))['workflow_runs']
    for run in runs:
        if time.monotonic() >= deadline:
            return None
        if (run['path'] != WORKFLOW or run['head_branch'] != 'main' or run['event'] != 'push'
                or run['head_repository']['full_name'] != REPO or run['conclusion'] != 'success'
                or run['status'] != 'completed' or run['run_attempt'] != 1
                or not timedelta(0) <= now - datetime.fromisoformat(run['created_at']) < TTL):
            continue
        run_id = int(run['id'])
        items = json.loads(api(f'runs/{run_id}/artifacts?per_page=100'))['artifacts']
        by_name = {a['name']: a for a in items}
        rendered = by_name.get('public-rendered-evidence-attempt-1')
        if not rendered:
            continue  # Reuse never extends the original expiry time.
        proof = json.loads(member(rendered, RECEIPT.name, 1024))
        if (proof['fingerprint'] != key or proof['run_id'] != run_id
                or proof['sha'] != run['head_sha']):
            return None
        raw = member(by_name['public-link-audit-attempt-1'], REPORT.name, 2_000_000)
        rows = json.loads(raw)
        if (proof['links_sha256'] != sha256(raw).hexdigest() or not rows
                or any('status' not in r or not r.get('url')
                       or not timedelta(0) <= now - datetime.fromisoformat(r['attempted_at']) < TTL
                       for r in rows)):
            return None
        return run_id, raw
    return None


def prepare():
    if (os.environ['GITHUB_REPOSITORY'] != REPO or os.environ['GITHUB_RUN_ATTEMPT'] != '1'
            or os.environ['GITHUB_EVENT_NAME'] not in {'push', 'pull_request'}
            or os.environ['DECISION'] != 'no_release_delta'):
        return
    runtime = [sys.version, os.environ.get('ImageVersion'), os.environ['RUNNER_ARCH'],
               subprocess.check_output(['node', '--version'], text=True).strip()]
    key = fingerprint(Path('.'), runtime)
    if not key:
        return
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        print(f'fingerprint={key}', file=out)
    found = lookup(key, datetime.now(timezone.utc))
    if found:
        run_id, raw = found
        PRIOR.write_bytes(raw)
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as summary:
            print(f'Identical selected files and portal. Desktop/mobile evidence and successful '
                  f'URL checks from [main run {run_id}](https://github.com/{REPO}/actions/runs/{run_id}) '
                  f'under three hours old. Retry unavailable URLs. No new publication.', file=summary)
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            print('reuse=true', file=out)


def refresh(rows):
    # Keep real attempt times. Never turn a failed check into a success by reuse.
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(lambda row: row if row['status'] == 200
                             else public_links.check(row['url']), rows))


if __name__ == '__main__':
    if sys.argv[1:] == ['prepare']:
        try:
            prepare()
        except Exception as error:
            print(f'::notice::Public evidence unavailable ({type(error).__name__}). Run full checks.')
    elif sys.argv[1:] == ['refresh']:
        previous = json.loads(PRIOR.read_bytes())
        updated = refresh(previous)
        REPORT.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(dict(reused=sum(row['status'] == 200 for row in previous),
                              retried=sum(row['status'] != 200 for row in previous),
                              unavailable=sum(row['status'] != 200 for row in updated))))
    elif sys.argv[1:] == ['record']:
        RECEIPT.write_text(json.dumps(dict(fingerprint=os.environ['FINGERPRINT'],
                                           run_id=int(os.environ['GITHUB_RUN_ID']),
                                           sha=os.environ['GITHUB_SHA'],
                                           links_sha256=sha256(REPORT.read_bytes()).hexdigest())))
    else:
        raise SystemExit('Specify prepare, refresh or record')
