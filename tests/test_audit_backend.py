import json
import pytest

from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
audit = runpy.run_path(str(ROOT/'scripts/audit_backend.py'))
inventory = audit['inventory']
reconcile = audit['reconcile']


def test_inventory(tmp_path):
    scripts = tmp_path / 'scripts'
    scripts.mkdir()
    (scripts/'one.py').write_text('from . import two')
    (scripts/'two.py').write_text('import scripts.one')
    report = inventory(tmp_path)
    assert (report['modules'], report['edges'], report['mutual']) == (2, 2, 1)


def test_paired_receipt():
    key = 'brescia-2026-12-22.json'
    receipt = json.loads((ROOT/'docs/operations/edition-progress'/key).read_text())
    document = json.loads((ROOT/'data/publication/archive_trials'/key).read_text())
    assert reconcile(document, receipt) == 3174
    counts = receipt['products']['aggregates']['aggregate']
    counts['listed'] -= 1
    counts['pending'] += 1
    with pytest.raises(ValueError, match='role balance'):
        reconcile(document, receipt)
    document['changes']['brescia-listed']['count'] += 1
    with pytest.raises(ValueError, match='edition identity'):
        reconcile(document, receipt)


def test_historical_pair():
    document = json.loads((ROOT/'data/publication/archive_trials/brescia-2026-12-15.json').read_text())
    # Historical selection at 9e9e06bc, independent of the current selector.
    aggregate = dict(authority='brescia', day='2026-12-15', listed=2011,
                     renewal_update_in_progress=180, pending=996, total=3187)
    receipt = dict(trial='brescia-2026-12-15',
                   trial_sha256='13be4ef7582a946fce68d1d665853e18c7a42122bd0b41005c0e1e36a6746629',
                   products={'aggregates': {'aggregate': aggregate}})
    assert reconcile(document, receipt) == 3187
    aggregate['total'] -= 13
    with pytest.raises(ValueError, match='aggregate balance'):
        reconcile(document, receipt)
