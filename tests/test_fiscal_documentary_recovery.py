from pathlib import Path
import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path('scripts').resolve()))
    import fiscal_documentary_recovery
    return fiscal_documentary_recovery


def test_separate_by_occurrence(audit):
    a = dict(name='Alpha', identifier_field_raw='01234567897')
    b = dict(name='Beta', identifiers=['01234567897'])
    card = dict(name='Beta', identifier='01234567897')
    assert audit.separate([a, b], [card], [], 1) == ['residual', 'visible']
    assert audit.separate([a, a], [], ['Alpha'], 1) == ['ambiguous', 'ambiguous']
    assert audit.separate([a, a], [], ['Alpha', 'Alpha'], 0) == ['visible', 'visible']
    assert audit.separate([a, b], [], ['Missing'], 1) == ['unresolved', 'unresolved']
    assert audit.separate([a], [card | {'identifier': '12345678903', 'name': 'Alpha'}],
                          [], 0) == ['unresolved']
    with pytest.raises(ValueError):
        audit.separate([a, b], [card], ['Alpha'], 0)
    with pytest.raises(ValueError):
        audit.separate([a, b], [], [], 1)


def test_preserve_holds_and_scope(audit):
    source = dict(authority_key='x', register_key='ordinary', source_key='x-listed',
                  population_scope='listed', reference_date='2026-12-01', presences=2)
    rows = [dict(source, fiscal_hold='formula'), dict(source, name='Synthetic')]
    result = audit.recover(source, rows, [], ['Synthetic'], 1)
    assert result['isolated'] == 1 and not result['pending']
    assert result['rows'][0]['evidence'] == {'fiscal_hold': 'formula'}
    assert not result['rows'][0]['single']
    rows[0]['reference_date'] = '2026-12-02'
    with pytest.raises(ValueError):
        audit.recover(source, rows, [], ['Synthetic'], 1)


@pytest.mark.parametrize('status', ['listed', 'pending', 'renewal_update_in_progress'])
def test_held_duplicate_is_never_an_index_observation(audit, status):
    card = dict(name='Alpha', identifier='01234567897', status=status)
    selected = dict(name='Alpha', identifier_field_raw=card['identifier'], source_status=status)
    held = dict(selected, source_status='other_or_unknown')
    assert audit.separate([held, selected], [card], [], 1) == ['residual', 'visible']
    assert audit.separate([selected, held], [card], [], 1) == ['visible', 'residual']
    assert audit.separate([selected, selected], [card], [], 1) == ['ambiguous', 'ambiguous']
    assert audit.separate([held], [card], [], 0) == ['unresolved']
    assert audit.separate([held], [], ['Alpha'], 0) == ['visible']
