"""Offline contract checks: no fetch, selector, original bytes or row output."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from white_list_archive.semantic.paired_editions import (
    paired_counts,
    paired_counts_for_scope,
)

ROOT = Path(__file__).resolve().parents[1]


def trial(authority, day):
    path = ROOT / 'data/publication/archive_trials' / f'{authority}-{day}.json'
    return json.loads(path.read_text(encoding='utf-8'))


def scoped(document, authority, day, **overrides):
    scope = dict(register_key=authority + '-ordinary',
                 listed_key=authority + '-listed',
                 applicant_key=authority + '-applicants')
    scope.update(overrides)
    return paired_counts_for_scope(document, authority, day, **scope)


@pytest.mark.parametrize('authority,day,expected', [
    ('brescia', '2026-12-15', (2011, 180, 996)),
    ('brescia', '2026-12-22', (2048, 156, 970)),
    ('como', '2026-12-24', (358, 41, 19)),
    ('brindisi', '2026-12-18', (333, 85, 30)),
])
def test_archived_scope_matches_existing_contract(authority, day, expected):
    document = trial(authority, day)
    original = deepcopy(document)
    counts = scoped(document, authority, day)
    assert counts == paired_counts(document, authority, day)
    assert tuple(counts[k] for k in
                 ('listed', 'renewal_update_in_progress', 'pending')) == expected
    assert document == original


def test_explicit_keys_are_opaque_but_legacy_wrapper_stays_strict():
    # Synthetic identifier aliases only; no production binding or trial edit.
    document = trial('como', '2026-12-24')
    aliases = {'como-listed': 'synthetic-A', 'como-applicants': 'synthetic-B'}
    for source in document['config']['sources']:
        source['source_key'] = aliases[source['source_key']]
    document['changes'] = {aliases[key]: value
                           for key, value in document['changes'].items()}
    assert scoped(document, 'como', '2026-12-24',
                  listed_key='synthetic-A', applicant_key='synthetic-B') == {
        'listed': 358, 'renewal_update_in_progress': 41, 'pending': 19,
    }
    with pytest.raises(ValueError, match='source pair'):
        paired_counts(document, 'como', '2026-12-24')


@pytest.mark.parametrize('overrides,error', [
    ({'register_key': 'brescia-other-regime'}, 'source pair'),
    ({'register_key': ''}, 'source pair'),
    ({'listed_key': 'brescia-applicants'}, 'source pair'),
    ({'listed_key': 'brescia-applicants',
      'applicant_key': 'brescia-listed'}, 'source identity'),
])
def test_wrong_explicit_binding_is_rejected(overrides, error):
    with pytest.raises(ValueError, match=error):
        scoped(trial('brescia', '2026-12-22'), 'brescia', '2026-12-22',
               **overrides)


def test_same_wrong_register_is_not_accepted_under_independent_scope():
    document = trial('brescia', '2026-12-22')
    for source in document['config']['sources']:
        source['register_key'] = 'brescia-other-regime'
    with pytest.raises(ValueError, match='source pair'):
        scoped(document, 'brescia', '2026-12-22')


def test_mixed_editions_are_rejected():
    current = trial('brescia', '2026-12-22')
    previous = trial('brescia', '2026-12-15')
    current['changes']['brescia-applicants'] = previous['changes']['brescia-applicants']
    with pytest.raises(ValueError, match='source identity'):
        scoped(current, 'brescia', '2026-12-22')


def test_changed_hash_is_rejected():
    document = trial('brescia', '2026-12-22')
    document['changes']['brescia-applicants']['sha256'] = '0' * 64
    with pytest.raises(ValueError, match='source identity'):
        scoped(document, 'brescia', '2026-12-22')


def test_incompatible_applicant_statuses_are_not_coerced():
    with pytest.raises(ValueError, match='role balance'):
        scoped(trial('biella', '2026-12-21'), 'biella', '2026-12-21')
