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


def test_checkout(capsys):
    report = inventory(ROOT)
    with capsys.disabled():
        print('BACKEND_AUDIT ' + json.dumps(report), flush=True)
    assert report['modules'] and report['edges']
