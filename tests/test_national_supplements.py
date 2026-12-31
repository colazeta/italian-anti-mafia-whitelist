import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from white_list_archive.semantic import paired_editions, brescia_replay

ROOT = Path(__file__).resolve().parents[1]


def test_national_order(monkeypatch, capsys):
    import white_list_archive.semantic as semantic
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    from national_supplements import collect

    store = object()
    seen = []

    def adapter(name):
        def replay(actual):
            assert actual is store
            seen.append(name)
            print('protected')
            print('protected', file=sys.stderr)
            return [name], {'total': 1}
        return SimpleNamespace(replay=replay, __file__=__file__)

    for name in ('venezia', 'potenza'):
        monkeypatch.setattr(semantic, name + '_replay', adapter(name), raising=False)
    for name in ('salerno', 'reggio_emilia', 'reggio_calabria', 'savona', 'brindisi'):
        monkeypatch.setitem(sys.modules, name + '_fiscal', adapter(name))

    result = collect(store, cagliari_pair=adapter('cagliari').replay,
                     taranto_pair=adapter('taranto').replay,
                     lucca_pair=adapter('lucca').replay, source_file=__file__)
    assert result.records == seen == ['venezia', 'potenza', 'salerno', 'reggio_emilia',
                                      'cagliari', 'reggio_calabria', 'taranto',
                                      'savona', 'lucca', 'brindisi']
    assert result.cagliari == ['cagliari']
    out, err = capsys.readouterr()
    assert not err and 'protected' not in out and out.count(' verified ') == 10
    assert 'brindisi_fiscal' not in Path(brescia_replay.__file__).read_text()


def test_failure_redacts(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    from national_supplements import _verified

    def broken(store):
        print('protected', file=sys.stderr)
        raise ValueError('protected')

    with pytest.raises(SystemExit, match='Brindisi verification failed') as exc:
        _verified('Brindisi', broken, None, __file__)
    assert 'protected' not in str(exc.value)
    assert capsys.readouterr() == ('', '')


def trial(area, day):
    return json.loads((ROOT / 'data/publication/archive_trials' / f'{area}-{day}.json').read_text())


@pytest.mark.parametrize('area,day,expected', [
    ('brindisi', '2026-12-18', (333, 85, 30)),
    ('lucca', '2026-12-15', (218, 138, 107)),
    ('cagliari', '2026-12-13', (750, 56, 31)),
])
def test_other_pairs(area, day, expected):
    document = trial(area, day)
    counts = paired_editions.paired_counts(document, area, day)
    assert (counts['listed'], counts['renewal_update_in_progress'], counts['pending']) == expected
    source = document['config']['sources'][0]
    source['reference_date'] = '2026-12-01'
    with pytest.raises(ValueError, match='source identity'):
        paired_editions.paired_counts(document, area, day)
    source['reference_date'] = day
    row = document['changes'][area + '-applicants']
    row['statuses'] = {'listed': row['count']}
    with pytest.raises(ValueError, match='role balance'):
        paired_editions.paired_counts(document, area, day)


def test_combined_source_is_out_of_scope():
    with pytest.raises(ValueError, match='source pair'):
        paired_editions.paired_counts(trial('potenza', '2026-12-20'), 'potenza', '2026-12-20')
