"""Public proof reuse stops at the browser/link boundary."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.publishing import public_national_build as build

qa = script('public_check_receipt')
NOW = datetime(2026, 12, 13, 14, tzinfo=timezone.utc)


def test_preserved_directory_time_requires_identical_verified_bytes():
    old = {'meta': {'generated_at': 'old'}, 'prefectures': [{'mapped': True}]}
    raw = json.dumps(old, separators=(',', ':')).encode()
    fresh = {**old, 'meta': {'generated_at': 'new'}}
    assert build._retain_directory_timestamp(fresh, raw) == old
    assert fresh['meta']['generated_at'] == 'new'
    for changed in (raw.replace(b'true', b'false'), raw + b' '):
        assert build._retain_directory_timestamp(fresh, changed) == fresh


def test_fingerprint_binds_runtime_validators_portal_and_every_selected_byte(tmp_path):
    for name in qa.INPUTS:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('v1')
    site = tmp_path / 'public-site'
    (site / 'data').mkdir(parents=True)
    (site / 'app.js').write_text('v1')
    files = {}
    for name in qa.public_snapshot.FILES:
        (site / 'data' / name).write_bytes(b'v1')
        files[name] = dict(bytes=2, sha256=sha256(b'v1').hexdigest())
    (tmp_path / 'data/publication/public_snapshot.json').write_text(json.dumps(dict(
        schema_version=1, release_tag='public-data-example', repository=qa.REPO, files=files)))
    key = qa.fingerprint(tmp_path, 'v1')
    assert key and qa.fingerprint(tmp_path, 'v2') != key
    for name in ('public-site/app.js', qa.WORKFLOW, 'tests/public_portal_browser.cjs',
                 'src/white_list_archive/publishing/public_links.py'):
        (tmp_path / name).write_text('v2')
        assert qa.fingerprint(tmp_path, 'v1') != key
        (tmp_path / name).write_text('v1')
    for name in files:
        (site / 'data' / name).write_bytes(b'v2')
        assert qa.fingerprint(tmp_path, 'v1') is None
        (site / 'data' / name).write_bytes(b'v1')


def evidence(monkeypatch, *, checked=NOW, **changes):
    run = dict(path=qa.WORKFLOW, head_branch='main', event='push', id=12, run_attempt=1,
               head_repository={'full_name': qa.REPO}, conclusion='success', status='completed',
               head_sha='a'*40, created_at=(NOW - timedelta(minutes=45)).isoformat())
    run.update(changes)
    links = json.dumps([dict(attempted_at=checked.isoformat(), url='https://example.test', status=200)]).encode()
    proof = json.dumps(dict(fingerprint='expected', run_id=12, sha='a'*40,
                            links_sha256=sha256(links).hexdigest())).encode()
    artifacts, outputs = [], {}
    for i, (name, member, content) in enumerate((
        ('public-rendered-evidence', qa.RECEIPT.name, proof),
        ('public-link-audit', qa.REPORT.name, links))):
        stream = BytesIO()
        with ZipFile(stream, 'w') as archive:
            archive.writestr(member, content)
        blob = stream.getvalue()
        artifacts.append(dict(id=i, name=f'{name}-attempt-1', size_in_bytes=len(blob),
                              digest='sha256:' + sha256(blob).hexdigest(), expired=False))
        outputs[f'artifacts/{i}/zip'] = blob

    def api(path):
        if path.startswith('workflows/'):
            return json.dumps({'workflow_runs': [run]})
        if path == 'runs/12/artifacts?per_page=100':
            return json.dumps({'artifacts': artifacts})
        return outputs[path]

    monkeypatch.setattr(qa, 'api', api)
    return links, artifacts


def test_original_trusted_attempt_and_digest_required(monkeypatch):
    links, artifacts = evidence(monkeypatch)
    assert qa.lookup('expected', NOW) == (12, links)
    assert qa.lookup('changed', NOW) is None
    artifacts[1]['digest'] = 'sha256:' + '0'*64
    with pytest.raises(ValueError):
        qa.lookup('expected', NOW)


@pytest.mark.parametrize('bad', [
    {'event': 'pull_request'}, {'head_branch': 'topic'}, {'head_repository': {'full_name': 'fork/repo'}},
    {'path': 'other.yml'}, {'run_attempt': 2}, {'conclusion': 'failure'}, {'head_sha': 'b'*40},
    {'created_at': (NOW - qa.TTL).isoformat()}, {'checked': NOW - qa.TTL},
    {'checked': NOW + timedelta(seconds=1)},
])
def test_untrusted_or_stale_proof_never_reused(monkeypatch, bad):
    evidence(monkeypatch, **bad)
    assert qa.lookup('expected', NOW) is None


def test_recheck_only_unavailable_and_preserve_success_timestamp(monkeypatch):
    check = Mock(return_value={'status': 503})
    monkeypatch.setattr(qa.public_links, 'check', check)
    ok = {'status': 200, 'attempted_at': 'original'}
    assert qa.refresh([ok, {'status': None, 'url': 'retry'}]) == [ok, {'status': 503}]
    check.assert_called_once_with('retry')


def test_full_checks_for_new_release_and_for_manual_reruns(monkeypatch):
    mock = Mock(side_effect=AssertionError)
    monkeypatch.setattr(qa, 'fingerprint', mock)
    monkeypatch.setenv('GITHUB_REPOSITORY', qa.REPO)
    for event, attempt, decision in [('push', '1', 'selector_proposal_ready'),
                                     ('push', '2', 'no_release_delta'),
                                     ('workflow_dispatch', '1', 'no_release_delta')]:
        monkeypatch.setenv('GITHUB_EVENT_NAME', event)
        monkeypatch.setenv('GITHUB_RUN_ATTEMPT', attempt)
        monkeypatch.setenv('DECISION', decision)
        qa.prepare()
    mock.assert_not_called()
    workflow = Path(qa.WORKFLOW).read_text()
    assert "if: steps.intent.outputs.decision == 'no_release_delta'" in workflow
    assert workflow.index('--review-only') < workflow.index('public_check_receipt.py prepare')
    assert workflow.index('public_check_receipt.py record') < workflow.index('Save reviewable public build')
