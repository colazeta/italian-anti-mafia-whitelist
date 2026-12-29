import json
import logging
from pathlib import Path
import subprocess
import sys

import pytest

from test_archive_commit import pair
from test_company_projection import example
from test_reviewed_publication_isolation import script


def git(*args):
    # A background maintenance.lock can appear after the fixture's commits
    # and invalidate the whole-tree comparison. Keep the assertion inclusive
    # of .git and scope this setting to the synthetic repository commands.
    return subprocess.check_output(['git', '-c', 'maintenance.auto=false',
                                    '-c', 'user.name=Test', '-c', 'user.email=test@example.test',
                                    *args], text=True, stderr=subprocess.DEVNULL).strip()


@pytest.fixture
def ready(pair, tmp_path, monkeypatch):
    worker = script('replay_companies')
    delivery = worker.delivery
    registry, changes = example(pair)
    trial, manifest, _, store = pair
    trial.update(trial={'review_document': 'docs/sources/sample.md'}, robot_revision='d' * 40)
    source = worker.FILTER.read_bytes()
    monkeypatch.chdir(tmp_path)
    path = Path('data/publication/archive_trials/sample.json')
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(trial))
    worker.FILTER.parent.mkdir(parents=True)
    worker.FILTER.write_bytes(source)
    git('init', '-q')
    git('add', str(path), str(worker.FILTER))
    git('commit', '-qm', 'Private check')
    revision = git('rev-parse', 'HEAD')
    expected = worker.companies.project(registry, changes)
    pin = dict(trial_revision=revision, trial_sha256=worker.configuration_sha256(trial),
               filter_sha256=worker.companies.digest(source),
               corporate_projection=worker.companies.summary(expected))
    monkeypatch.setattr(worker.StoreConfig, 'from_env', lambda: store.config)
    monkeypatch.setattr(worker, 'client_for', lambda _: store.client)
    monkeypatch.setattr(delivery, 'frozen_state', lambda revision: {})
    bindings = [{k: s[k] for k in ('source_key', 'resources', 'parser_revision', 'projector_revision')}
                for s in manifest['sources']]
    monkeypatch.setattr(delivery, 'select_archive_inputs', lambda *args: bindings)

    def build(config, work, selected, *, runtime_code_revision, require_archived_changes):
        assert require_archived_changes and config == trial['config']
        assert json.loads(selected.read_bytes())['code_revision'] == runtime_code_revision
        return registry

    monkeypatch.setattr(delivery, '_build_registry_from_selected_inputs', build)
    monkeypatch.setattr(worker, '_build_registry_from_selected_inputs', build)
    first = tmp_path / 'initial'
    first.mkdir()
    receipt = delivery.recover_archive(path, first, store, trial_only=True)
    delivery.complete_trial(store, receipt['completion'])
    git('commit', '--allow-empty', '-qm', 'Separate approval')
    return worker, path, pin, store, worker.companies.encode(expected)


def test_private_replay_reproduces_only_exact_approved_bytes(ready, capsys):
    worker, path, pin, _, expected = ready
    files = set(Path('.').rglob('*'))
    for _ in range(2):
        assert worker.replay(path, pin) == expected
    assert set(Path('.').rglob('*')) == files
    output = capsys.readouterr()
    assert not output.out + output.err


@pytest.mark.parametrize('defect', ['trial_revision', 'trial_sha256', 'filter_sha256', 'filter',
                                    'trial', 'receipt', 'boolean', 'digest', 'extra', 'unrelated'])
def test_private_replay_rejects_drift(ready, defect):
    worker, path, pin, store, _ = ready
    if defect in ('trial_revision', 'trial_sha256', 'filter_sha256'):
        pin[defect] = '0' * len(pin[defect])
    elif defect == 'filter':
        worker.FILTER.write_bytes(b'changed')
    elif defect == 'trial':
        path.write_bytes(path.read_bytes() + b' ')
    elif defect == 'receipt':
        del store.client.objects[next(k for k in store.client.objects if '/trials/' in k)]
    elif defect == 'unrelated':
        pin['trial_revision'] = git('commit-tree', 'HEAD^{tree}', '-m', 'Unrelated revision')
    else:
        field, value = {'boolean': ('schema_version', True), 'digest': ('sha256', '1' * 64),
                        'extra': ('extra', 1)}[defect]
        pin['corporate_projection'][field] = value
    with pytest.raises(ValueError, match='Protected corporate replay failed'):
        worker.replay(path, pin)


def test_private_replay_contains_errors_and_cleans_up(ready, monkeypatch, capsys, caplog):
    worker, path, pin, _, _ = ready
    scratch = []

    def fail(config, work, *args, **kwargs):
        scratch.append(work)
        print('PRIVATE SAMPLE')
        print('PRIVATE SAMPLE', file=sys.stderr)
        logging.error('PRIVATE SAMPLE')
        raise ValueError('PRIVATE SAMPLE')

    monkeypatch.setattr(worker, '_build_registry_from_selected_inputs', fail)
    with pytest.raises(ValueError) as error:
        worker.replay(path, pin)
    assert scratch and not scratch[0].exists()
    assert error.value.__context__ is None
    output = capsys.readouterr()
    assert 'PRIVATE SAMPLE' not in output.out + output.err + str(error.value) + caplog.text


def test_national_research_uses_same_selector_and_never_falls_back(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(Path('scripts').resolve()))
    import national_research as study
    selection = json.loads(study.presences.exports(study.SELECTOR.parent)['presenze.json'])
    entry = next(s for s in selection['series'] if s['source_key'] == 'lucca-listed')
    sample = dict(entry, name='RESTRICTED TEST')
    def fake(path, pin):
        assert path.stem == 'lucca-2026-12-15'
        assert pin['trial_sha256'] == study.presences.SELECTION[path.stem]
        print('RESTRICTED TEST')
        return {'records': [sample] * entry['presences']}, {}
    monkeypatch.setattr(study, '_verified_pair', fake)
    assert len(study.research_series(entry['source_key'])) == entry['presences']
    sample['reference_date'] = '1999-01-01'
    with pytest.raises(ValueError, match='unavailable'):
        study.research_series(entry['source_key'])
    captured = capsys.readouterr()
    assert 'RESTRICTED TEST' not in captured.out + captured.err


def test_partial_research_never_reads_quarantines(monkeypatch):
    monkeypatch.syspath_prepend(str(Path('scripts').resolve()))
    import national_research as study
    def forbidden(*args):
        pytest.fail('must not replay quarantined trials')
    monkeypatch.setattr(study, '_verified_pair', forbidden)
    monkeypatch.setattr(study.snapshot, 'download', lambda *args: b'{}')
    with pytest.raises(ValueError, match='unavailable'):
        study.research_series('oristano-listed')
    monkeypatch.setattr(study, '_partial_rows', lambda series: series['presences'])
    assert study.research_series('oristano-listed') == 117
    for key in ('savona-applicants', 'savona-listed'):
        with pytest.raises(ValueError, match='unavailable'):
            study.research_series(key)
    assert study.research_series('venezia-listed') == 496
