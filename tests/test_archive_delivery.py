"""Private trials have no public output and need an independent readback."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from test_archive_commit import pair
from test_reviewed_publication_isolation import script
from white_list_archive.acquisition import archive_delivery as delivery
from white_list_archive.publishing.frozen_release import configuration_sha256


def test_private_rehearsal_commit_then_full_completion(pair, monkeypatch, tmp_path):
    request, manifest, registry, store = pair
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv('EVIDENCE_DATABASE_URL', raising=False)
    request.update(trial={'review_document': 'docs/sources/sample.md'}, robot_revision='d'*40)
    path = Path('data/publication/archive_trials/sample.json')
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(request))
    monkeypatch.setattr(delivery, '_head_revision', lambda: 'a'*40)
    monkeypatch.setattr(delivery, 'frozen_state', lambda revision: {})
    bindings = [{k: s[k] for k in ('source_key', 'resources', 'parser_revision', 'projector_revision')}
                for s in manifest['sources']]
    monkeypatch.setattr(delivery, 'select_archive_inputs', lambda *args: bindings)
    build = Mock(return_value=registry)
    monkeypatch.setattr(delivery, '_build_registry_from_selected_inputs', build)
    with pytest.raises(ValueError, match='independent review'):
        delivery.recover_archive(path, tmp_path, store)
    result = delivery.recover_archive(path, tmp_path, store, trial_only=True)
    assert build.call_args.kwargs['require_archived_changes'] is True
    assert result['records_verified'] == 2 and result['sources_verified'] == 2
    completion = result['completion']
    assert not completion['publication_approved'] and not completion['hosted_database_used']
    marker = {'archive_delivery': dict(trial_file=str(path), trial_revision='a'*40)}
    with pytest.raises(KeyError):
        delivery._check_trial_receipt(marker, request, manifest, store)
    delivery.complete_trial(store, completion)
    delivery.complete_trial(store, completion)
    proof = delivery._check_trial_receipt(marker, request, manifest, store)
    assert configuration_sha256(proof) == completion['commit_sha256']
    store.client.objects[delivery._key(completion)] = b'{}'
    with pytest.raises(ValueError, match='readback'):
        delivery._check_trial_receipt(marker, request, manifest, store)


def test_private_trials_cannot_export_or_echo_errors(monkeypatch, capsys):
    stage = script('stage_reviewed_national_candidate')
    path = next(Path('data/publication/archive_trials').glob('taranto-2026-12-11.json'))
    with pytest.raises(ValueError, match='cannot authorise'):
        stage.stage(path, Path('public'), trial_only=True)
    def fail(path, output, *, trial_only):
        assert trial_only and output is None
        print('EXAMPLE PRIVATE')
        raise ValueError('EXAMPLE PRIVATE')
    monkeypatch.setattr(stage, 'stage', fail)
    assert stage.run_private_trials([path]) == [path.name]
    out = capsys.readouterr()
    assert 'Private trial blocked' in out.out and 'EXAMPLE PRIVATE' not in out.out + out.err


def test_private_trials_only_on_new_or_changed_paths(monkeypatch):
    stage = script('stage_reviewed_national_candidate')
    path = 'data/publication/archive_trials/one.json'
    diff = Mock(return_value=path.encode()+b'\x00')
    monkeypatch.setattr(stage.subprocess, 'check_output', diff)
    assert stage.changed_trials('a'*40, 'b'*40) == [Path(path)]
    assert '--diff-filter=AM' in diff.call_args.args[0]
    diff.return_value = b'data/publication/archive_trials/../invalid.json\x00'
    with pytest.raises(ValueError, match='filename'):
        stage.changed_trials('a'*40, 'b'*40)
    with pytest.raises(ValueError, match='revision'):
        stage.changed_trials('--other', 'b'*40)


def test_no_sql_in_private_staging():
    job = Path('.github/workflows/public-registry-review.yml').read_text().split(
        '\n  stage-reviewed:')[1].split('\n  report-blocked:')[0]
    assert 'DATABASE' not in job and 'database' not in job
    assert 'evidence-archive' in job and 'fetch-depth: 0' in job


def test_explicit_trial_retry_is_finite():
    stage = script('stage_reviewed_national_candidate')
    assert stage.requested_trial('taranto-2026-12-11').name == 'taranto-2026-12-11.json'
    for name in ('', '../taranto-2026-12-11', 'unknown', '*', 'one,two'):
        with pytest.raises(ValueError):
            stage.requested_trial(name)
