"""Offline contract checks: no fetch, selector, original bytes or row output."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from white_list_archive.semantic.paired_editions import (
    ReplayPin,
    paired_counts,
    paired_counts_for_replay,
    paired_counts_for_scope,
    paired_counts_for_version,
    source_role_counts,
    source_role_counts_for_replay,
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


# Frozen metadata pins for the regression fixtures, not a new verification
# of the original bytes or a source of production binding decisions.
VERSION_PINS = {
    ('brescia', '2026-12-15'): (
        'f2eb5b454dbd6d761fff1a44153c2c75fe9cabdc8f7ab7fe19f9fc6913ff0730',
        'eb08f4d579cae4416d7015d7b4f53250764e505fbf942555ba2c70b72537d8c6',
    ),
    ('brescia', '2026-12-22'): (
        '77e3f9df6c455caf06aee43555124efc2ddb8c75ebfabdf282446c2f2c73f8ad',
        '5fd71c724e4714e417a8901d3af8c5f3b70f73b16bfbfb7baadba3b2c52c3663',
    ),
    ('como', '2026-12-24'): (
        'd3794c9118084e1ce57d86aaf1514b87e6857f34e4ceb970c386daa83fa9f652',
        '92143d3140ec5760b3a351bd0685e22a27acd5cc8674440048817a0f8db6836a',
    ),
}


def pinned(document, authority, day, **overrides):
    listed_sha, applicant_sha = VERSION_PINS[(authority, day)]
    params = dict(register_key=authority + '-ordinary',
                  listed_key=authority + '-listed',
                  applicant_key=authority + '-applicants',
                  listed_sha256=listed_sha, applicant_sha256=applicant_sha)
    params.update(overrides)
    return paired_counts_for_version(document, authority, day, **params)


@pytest.mark.parametrize('authority,day,expected', [
    ('brescia', '2026-12-15', (2011, 180, 996)),
    ('brescia', '2026-12-22', (2048, 156, 970)),
    ('como', '2026-12-24', (358, 41, 19)),
])
def test_version_pins_preserve_archived_role_counts(authority, day, expected):
    document = trial(authority, day)
    original = deepcopy(document)
    counts = pinned(document, authority, day)
    assert counts == scoped(document, authority, day)
    assert tuple(counts[k] for k in
                 ('listed', 'renewal_update_in_progress', 'pending')) == expected
    assert document == original


@pytest.mark.parametrize('role', ['listed', 'applicants'])
def test_consistent_same_day_replacement_is_not_the_pinned_version(role):
    authority, day = 'brescia', '2026-12-22'
    document = trial(authority, day)
    key = authority + '-' + role
    prior_hashes = VERSION_PINS[(authority, '2026-12-15')]
    replacement = prior_hashes[0 if role == 'listed' else 1]
    # Simulate both metadata locations describing a different capture while
    # retaining the date, role, count and register of the current pair.
    for source in document['config']['sources']:
        if source['source_key'] == key:
            source['sha256'] = replacement
    document['changes'][key]['sha256'] = replacement
    assert scoped(document, authority, day) == scoped(trial(authority, day), authority, day)
    with pytest.raises(ValueError, match='source version mismatch'):
        pinned(document, authority, day)


def test_pins_cannot_be_swapped_between_roles():
    authority, day = 'como', '2026-12-24'
    listed_sha, applicant_sha = VERSION_PINS[(authority, day)]
    with pytest.raises(ValueError, match='source version mismatch'):
        pinned(trial(authority, day), authority, day,
               listed_sha256=applicant_sha, applicant_sha256=listed_sha)


@pytest.mark.parametrize('bad_pin', [None, '', '0' * 63, 'g' * 64])
def test_invalid_expected_pin_is_rejected(bad_pin):
    with pytest.raises(ValueError, match='invalid version pin'):
        pinned(trial('brescia', '2026-12-15'), 'brescia', '2026-12-15',
               applicant_sha256=bad_pin)


# Frozen historical fixture metadata, separate from the candidate under test.
# These pins do not certify a fresh extraction or authorize production reuse.
REPLAY_PINS = {
    ('brescia', '2026-12-15'): (
        ReplayPin('brescia_listed', '2',
                  '00534eae4ae4f2bba1bafc238830a02ac3d8e31f609f6cb176042e84508506d3'),
        ReplayPin('brescia_applicants', '2',
                  '8286a6a4da71b8a5c0cefd0cbbb6243f9035e0c77ac8b52b8909a51fa971f474'),
    ),
    ('brescia', '2026-12-22'): (
        ReplayPin('brescia_listed', '2',
                  '56fc24fd0e5bf95a679ed46bd92fb170b55cc68143ccd9759d9cadefd751c42e'),
        ReplayPin('brescia_applicants', '2',
                  '5920639a5ec5ad99bbdb55ee51fe80ee78807ab19d4d9d28c65c942428d71731'),
    ),
    ('como', '2026-12-24'): (
        ReplayPin('como_html_listed', '2',
                  '76c31c85470e7ad5f2b30e8229d79eb426a93ff147e521a91e1aa5032c1dc1b0'),
        ReplayPin('como_html_applicants', '2',
                  '5e34feba7570a9e2d2ce359da018a84cfc3e21bcf627d70ca69e667dca15a98f'),
    ),
}


def pinned_replay(document, authority, day, **overrides):
    listed_sha, applicant_sha = VERSION_PINS[(authority, day)]
    listed_replay, applicant_replay = REPLAY_PINS[(authority, day)]
    params = dict(register_key=authority + '-ordinary',
                  listed_key=authority + '-listed',
                  applicant_key=authority + '-applicants',
                  listed_sha256=listed_sha, applicant_sha256=applicant_sha,
                  listed_replay=listed_replay, applicant_replay=applicant_replay)
    params.update(overrides)
    return paired_counts_for_replay(document, authority, day, **params)


@pytest.mark.parametrize('authority,day,expected', [
    ('brescia', '2026-12-15', (2011, 180, 996)),
    ('brescia', '2026-12-22', (2048, 156, 970)),
    ('como', '2026-12-24', (358, 41, 19)),
])
def test_replay_pins_preserve_role_counts(authority, day, expected):
    document = trial(authority, day)
    original = deepcopy(document)
    counts = pinned_replay(document, authority, day)
    assert counts == pinned(document, authority, day)
    assert tuple(counts[k] for k in
                 ('listed', 'renewal_update_in_progress', 'pending')) == expected
    assert document == original


@pytest.mark.parametrize('role', ['listed', 'applicants'])
@pytest.mark.parametrize('mutation', ['records', 'parser', 'version'])
def test_equal_source_bytes_and_counts_do_not_identify_replay(role, mutation):
    authority, day = 'brescia', '2026-12-22'
    document = trial(authority, day)
    key = authority + '-' + role
    if mutation == 'records':
        previous = REPLAY_PINS[(authority, '2026-12-15')]
        document['changes'][key]['records_sha256'] = previous[
            0 if role == 'listed' else 1].records_sha256
    elif mutation == 'parser':
        for source in document['config']['sources']:
            if source['source_key'] == key:
                source['parser'] = 'synthetic-other-family'
        document['changes'][key]['parser'] = 'synthetic-other-family'
    else:
        document['parser_versions'][key] = 'synthetic-other-version'
    assert pinned(document, authority, day) == pinned(trial(authority, day), authority, day)
    with pytest.raises(ValueError, match='replay identity mismatch'):
        pinned_replay(document, authority, day)


@pytest.mark.parametrize('field', ['records_sha256', 'parser'])
def test_missing_record_metadata_is_rejected(field):
    authority, day = 'como', '2026-12-24'
    document = trial(authority, day)
    del document['changes']['como-applicants'][field]
    with pytest.raises(ValueError, match='replay identity mismatch'):
        pinned_replay(document, authority, day)


def test_missing_parser_version_is_rejected():
    authority, day = 'como', '2026-12-24'
    document = trial(authority, day)
    del document['parser_versions']['como-listed']
    with pytest.raises(ValueError, match='replay identity mismatch'):
        pinned_replay(document, authority, day)


def test_replay_pins_cannot_be_swapped():
    authority, day = 'como', '2026-12-24'
    listed, applicant = REPLAY_PINS[(authority, day)]
    with pytest.raises(ValueError, match='replay identity mismatch'):
        pinned_replay(trial(authority, day), authority, day,
                      listed_replay=applicant, applicant_replay=listed)


@pytest.mark.parametrize('invalid_pin', [
    None, ReplayPin('', '2', 'a' * 64),
    ReplayPin('brescia_listed', '', 'a' * 64),
    ReplayPin('brescia_listed', '2', 'g' * 64),
])
def test_invalid_replay_pin_is_rejected(invalid_pin):
    authority, day = 'brescia', '2026-12-15'
    with pytest.raises(ValueError, match='invalid replay pin'):
        pinned_replay(trial(authority, day), authority, day,
                      listed_replay=invalid_pin)


def test_replay_check_still_requires_pinned_source_identity():
    authority, day = 'brescia', '2026-12-22'
    document = trial(authority, day)
    key = 'brescia-listed'
    replacement = VERSION_PINS[(authority, '2026-12-15')][0]
    for source in document['config']['sources']:
        if source['source_key'] == key:
            source['sha256'] = replacement
    document['changes'][key]['sha256'] = replacement
    with pytest.raises(ValueError, match='source version mismatch'):
        pinned_replay(document, authority, day)


# Frozen state balances for the same historical fixtures. They are separate
# from the candidate and replay pins, not new source or release evidence.
BALANCE_PINS = {
    ('brescia', '2026-12-15'): {
        'listed': 2011, 'renewal_update_in_progress': 180, 'pending': 996,
    },
    ('brescia', '2026-12-22'): {
        'listed': 2048, 'renewal_update_in_progress': 156, 'pending': 970,
    },
    ('como', '2026-12-24'): {
        'listed': 358, 'renewal_update_in_progress': 41, 'pending': 19,
    },
}


@pytest.mark.parametrize('authority,day', BALANCE_PINS)
def test_independent_balance_preserves_frozen_projection(authority, day):
    document = trial(authority, day)
    original = deepcopy(document)
    expected = deepcopy(BALANCE_PINS[(authority, day)])
    assert pinned_replay(document, authority, day, expected_counts=expected) == expected
    assert pinned_replay(document, authority, day) == expected
    assert document == original
    assert expected == BALANCE_PINS[(authority, day)]


@pytest.mark.parametrize('authority,day', BALANCE_PINS)
def test_same_replay_and_total_do_not_identify_state_balance(authority, day):
    document = trial(authority, day)
    expected = BALANCE_PINS[(authority, day)]
    statuses = document['changes'][authority + '-listed']['statuses']
    statuses['listed'] -= 1
    statuses['renewal_update_in_progress'] += 1
    # The legacy lineage-only contract deliberately does not prove a
    # state distribution. Source/replay pins and role totals still match.
    counts = pinned_replay(document, authority, day)
    assert sum(counts.values()) == sum(expected.values())
    assert counts != expected
    with pytest.raises(ValueError, match='role balance mismatch'):
        pinned_replay(document, authority, day, expected_counts=expected)


@pytest.mark.parametrize('authority,day', BALANCE_PINS)
def test_consistent_count_change_does_not_match_independent_balance(authority, day):
    document = trial(authority, day)
    expected = BALANCE_PINS[(authority, day)]
    row = document['changes'][authority + '-applicants']
    row['count'] += 1
    row['statuses']['pending'] += 1
    assert pinned_replay(document, authority, day)['pending'] == expected['pending'] + 1
    with pytest.raises(ValueError, match='role balance mismatch'):
        pinned_replay(document, authority, day, expected_counts=expected)


@pytest.mark.parametrize('bad_pin', [
    [],
    {},
    {'listed': 2011, 'pending': 996},
    {'listed': 2011, 'renewal_update_in_progress': 180, 'pending': 996, 'unknown': 0},
    {'listed': True, 'renewal_update_in_progress': 180, 'pending': 996},
    {'listed': -1, 'renewal_update_in_progress': 180, 'pending': 996},
    {'listed': 2011.0, 'renewal_update_in_progress': 180, 'pending': 996},
])
def test_malformed_balance_pins_are_not_coerced(bad_pin):
    authority, day = 'brescia', '2026-12-15'
    with pytest.raises(ValueError, match='invalid role balance pin'):
        pinned_replay(trial(authority, day), authority, day,
                      expected_counts=bad_pin)


def role_input(document, authority, role):
    key = authority + ('-listed' if role == 'listed' else '-applicants')
    source = next(s for s in document['config']['sources']
                  if s['source_key'] == key)
    return source, document['changes'][key], key


@pytest.mark.parametrize('authority,day', BALANCE_PINS)
@pytest.mark.parametrize('role', ['listed', 'applicant'])
def test_single_role_diagnostic_matches_frozen_balance(authority, day, role):
    document = trial(authority, day)
    original = deepcopy(document)
    source, change, key = role_input(document, authority, role)
    expected = BALANCE_PINS[(authority, day)]
    states = ('listed', 'renewal_update_in_progress') if role == 'listed' else ('pending',)
    actual = source_role_counts(
        source, change, authority, day, register_key=authority + '-ordinary',
        source_key=key, population_scope=role,
    )
    assert actual == {state: expected[state] for state in states}
    assert document == original


@pytest.mark.parametrize('authority,day', BALANCE_PINS)
def test_one_role_does_not_establish_a_complete_pair(authority, day):
    document = trial(authority, day)
    source, change, key = role_input(document, authority, 'listed')
    document['config']['sources'] = [source]
    document['changes'] = {key: change}
    result = source_role_counts(
        source, change, authority, day, register_key=authority + '-ordinary',
        source_key=key, population_scope='listed',
    )
    assert 'pending' not in result
    assert sum(result.values()) == sum(BALANCE_PINS[(authority, day)][s]
                                      for s in ('listed', 'renewal_update_in_progress'))
    with pytest.raises(ValueError, match='source pair'):
        scoped(document, authority, day)


@pytest.mark.parametrize('overrides,error', [
    ({'register_key': 'other-register'}, 'source identity'),
    ({'source_key': 'como-listed'}, 'source identity'),
    ({'population_scope': 'listed'}, 'source identity'),
    ({'population_scope': 'listed_and_applicant'}, 'source role'),
    ({'population_scope': None}, 'source role'),
    ({'source_key': ''}, 'source role'),
])
def test_single_role_requires_explicit_compatible_binding(overrides, error):
    authority, day = 'como', '2026-12-24'
    source, change, key = role_input(trial(authority, day), authority, 'applicant')
    params = dict(register_key=authority + '-ordinary', source_key=key,
                  population_scope='applicant')
    params.update(overrides)
    with pytest.raises(ValueError, match=error):
        source_role_counts(source, change, authority, day, **params)


def test_single_role_rejects_mixed_version_and_incompatible_state():
    authority, day = 'brescia', '2026-12-22'
    source, change, key = role_input(trial(authority, day), authority, 'applicant')
    _, previous, _ = role_input(trial(authority, '2026-12-15'), authority, 'applicant')
    params = dict(register_key=authority + '-ordinary', source_key=key,
                  population_scope='applicant')
    with pytest.raises(ValueError, match='source identity'):
        source_role_counts(source, previous, authority, day, **params)
    invalid = deepcopy(change)
    invalid['statuses'] = {'listed': invalid['count']}
    with pytest.raises(ValueError, match='role balance'):
        source_role_counts(source, invalid, authority, day, **params)


def pinned_single_role(document, authority, day, role, **overrides):
    source, change, key = role_input(document, authority, role)
    index = 0 if role == 'listed' else 1
    expected = BALANCE_PINS[(authority, day)]
    states = ('listed', 'renewal_update_in_progress') if index == 0 else ('pending',)
    params = dict(register_key=authority + '-ordinary', source_key=key,
                  population_scope=role,
                  source_sha256=VERSION_PINS[(authority, day)][index],
                  parser_version=document['parser_versions'].get(key),
                  replay=REPLAY_PINS[(authority, day)][index],
                  expected_counts={state: expected[state] for state in states})
    params.update(overrides)
    return source_role_counts_for_replay(source, change, authority, day, **params)


@pytest.mark.parametrize('authority,day', BALANCE_PINS)
@pytest.mark.parametrize('role', ['listed', 'applicant'])
def test_single_role_replay_pins_without_complement(authority, day, role):
    document = trial(authority, day)
    source, change, key = role_input(document, authority, role)
    document['config']['sources'] = [source]
    document['changes'] = {key: change}
    document['parser_versions'] = {key: document['parser_versions'][key]}
    original = deepcopy(document)
    counts = pinned_single_role(document, authority, day, role)
    expected = BALANCE_PINS[(authority, day)]
    states = ('listed', 'renewal_update_in_progress') if role == 'listed' else ('pending',)
    assert counts == {state: expected[state] for state in states}
    assert document == original
    with pytest.raises(ValueError, match='source pair'):
        pinned_replay(document, authority, day)


@pytest.mark.parametrize('mutation,error', [
    ('source_hash', 'source version mismatch'),
    ('records_hash', 'replay identity mismatch'),
    ('parser', 'replay identity mismatch'),
    ('version', 'replay identity mismatch'),
    ('balance', 'role balance mismatch'),
])
@pytest.mark.parametrize('role', ['listed', 'applicant'])
def test_single_role_rejects_consistent_wrong_metadata(mutation, error, role):
    authority, day = 'brescia', '2026-12-22'
    document = trial(authority, day)
    source, change, key = role_input(document, authority, role)
    index = 0 if role == 'listed' else 1
    if mutation == 'source_hash':
        source['sha256'] = change['sha256'] = VERSION_PINS[(authority, '2026-12-15')][index]
    elif mutation == 'records_hash':
        change['records_sha256'] = REPLAY_PINS[(authority, '2026-12-15')][index].records_sha256
    elif mutation == 'parser':
        source['parser'] = change['parser'] = 'synthetic-other-family'
    elif mutation == 'version':
        document['parser_versions'][key] = 'synthetic-other-version'
    else:
        state = 'listed' if role == 'listed' else 'pending'
        change['statuses'][state] += 1
        change['count'] += 1
    with pytest.raises(ValueError, match=error):
        pinned_single_role(document, authority, day, role)


@pytest.mark.parametrize('overrides,error', [
    ({'source_sha256': None}, 'invalid version pin'),
    ({'replay': None}, 'invalid replay pin'),
    ({'parser_version': None}, 'replay identity mismatch'),
    ({'expected_counts': {'pending': 19, 'listed': 0}}, 'invalid role balance pin'),
])
def test_single_role_rejects_invalid_pins_and_other_role_balance(overrides, error):
    with pytest.raises(ValueError, match=error):
        pinned_single_role(trial('como', '2026-12-24'), 'como', '2026-12-24',
                           'applicant', **overrides)
