import json
from pathlib import Path

import pytest

from white_list_archive.publishing import edition_manifest, presences
from white_list_archive.semantic import brescia_transition as transition


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/publication'


def test_two_control_populations():
    receipt = ROOT / 'docs/operations/edition-progress/brescia-2026-12-22.json'
    before = presences.exports(DATA)
    result = transition.compare(DATA, json.loads(receipt.read_bytes()))
    assert result['historical_controls'] == 140
    assert result['extended_controls'] == result['unchanged_series'] == 186
    assert result['simulated_total'] == 85075
    assert result['publication_approved'] is False
    assert set(result['simulated_sha256']) == set(before)
    assert result['simulated_sha256']['presenze.json'] != edition_manifest.V1.json_sha256
    assert presences.exports(DATA) == before


@pytest.mark.parametrize('fault', ['metadata', 'duplicate', 'missing', 'unchanged'])
def test_control_drift_even_with_constant_totals(fault):
    rows = [dict(source_key=key, reference_date='2026-12-15') for key in ('a', 'b', 'c')]
    changed = [dict(row, reference_date='2026-12-22') for row in rows]
    if fault == 'duplicate':
        changed.append(changed[-1])
    elif fault == 'missing':
        changed.pop()
    elif fault == 'unchanged':
        changed[0] = rows[0]
        changed[2] = rows[2]
    with pytest.raises(ValueError, match='Control series drift'):
        transition._controls(rows, changed, {'a', 'b'}, 1)
