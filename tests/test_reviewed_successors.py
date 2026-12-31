"""Tests never read a real workbook or access the evidence archive."""
import json
from pathlib import Path
import pytest
from test_reviewed_publication_isolation import script
from white_list_archive.parsers import brescia_openxml as reader

work = script('reviewed_successors')


def pair():
    config = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_text())
    old = [s for s in config['sources'] if s['authority_key'] == 'brescia']
    current = [dict(s, reference_date='2099-12-01', sha256=str(i)*64) for i, s in enumerate(old)]
    changes = {s['source_key']:dict(count=s['expected_source_rows'], statuses={'listed':s['expected_source_rows']},
               reference_date=s['reference_date'], sha256=s['sha256'], parser=s['parser'],
               records_sha256='e'*64) for s in current}
    return config, {}, 'd'*40, current, changes, dict.fromkeys(changes, '2')


def test_draft_reproducible_without_distribution():
    args = pair()
    request = work.draft(*args)
    assert 'publication' not in request and request['config']['sources'] == args[3]
    assert request == work.draft(*args)
    assert request['trial']['baseline_manifest_sha256'] == work.digest({})
    assert request['trial']['source_config_sha256'] != work.digest(args[0])


@pytest.mark.parametrize('bad', ['partial', 'count', 'status', 'role', 'date', 'key'])
def test_unfit_pair_cannot_yield_draft(bad):
    args = pair()
    a, b = args[3]
    change = args[4][a['source_key']]
    if bad == 'partial':
        args[3].pop()
    if bad == 'count':
        change['count'] += 1
    if bad == 'status':
        change['statuses'] = {}
    if bad == 'role':
        a['population_scope'] = b['population_scope']
    if bad == 'date':
        a['reference_date'] = change['reference_date'] = '2000-01-01'
    if bad == 'key':
        args[5].clear()
    with pytest.raises(ValueError):
        work.draft(*args)


def test_diagnostics_cannot_replace_the_production_contract(tmp_path):
    for cfg in pair()[3]:
        with pytest.raises(RuntimeError, match='reference date drift'):
            reader.PARSERS[cfg['parser']](tmp_path/'absent.xlsx', cfg)
        path = tmp_path / 'fixture.xlsx'
        path.write_bytes(b'wrong-version')
        with pytest.raises(ValueError, match='Unbound workbook'):
            reader.measure(path, cfg)
    assert work.safe_reason(RuntimeError('layout private-cell')) == 'layout'
    assert work.safe_reason(RuntimeError('private-cell')) == 'review_required'



def test_layout_measurement_is_structural_only():
    sample = ['example'] * 6
    assert work.cell_shape('lucca','listed',sample) == 'matches_prior_shape'
    assert work.cell_shape('lucca','applicant',sample) == 'review_other'
    assert work.cell_shape('lucca','listed',['']*6) == 'empty'
    assert work.cell_shape('unknown','listed',sample) == 'review_other'
    assert work.cell_shape('cagliari','applicant',['1','a','b','c','d','','in istruttoria']) == 'review_dates'
    assert work.layout({},b'not a PDF') is None


def test_new_typographical_date_errors_stay_raw_and_cannot_change_september():
    audit = {}
    raw = '99/02/2099'
    assert reader._listed_date(raw,audit) == ('',raw,True)
    assert audit == {'additional_date_shapes': {'dd/dd/dddd': 1}}
    assert reader._listed_date('01/01/2099',audit)[0] == '2099-01-01'
    with pytest.raises(RuntimeError):
        reader._listed_date(raw,None)
    for value in ('','unknown','01234567890','abc/05/2099'):
        with pytest.raises(RuntimeError):
            reader._listed_date(value,audit)


def test_opaque_date_stays_private_and_never_uses_peer_inference():
    audit = {}
    raw = 'test cell'
    assert reader._listed_date(raw,audit,keep_unparsed=True) == ('',raw,True)
    assert audit == {'opaque_date_cells': {'without_digits':1}}
    with pytest.raises(RuntimeError):
        reader._listed_date('',audit,keep_unparsed=True)
    with pytest.raises(RuntimeError):
        reader._listed_date(raw,None,keep_unparsed=True)
    row = dict(name='example',identifier_raw='id',listing_malformed=True,expiry_malformed=False,
               expiry_date='2099-12-01',listing_date='',opaque=True)
    peer = dict(row,opaque=False,listing_date='2098-12-01',listing_malformed=False)
    assert reader._resolve_peer_dates([row,peer],audit=audit) == 0
    assert row['listing_date'] == ''


def test_missing_listed_date_is_counted_and_not_reconstructed():
    audit = {}
    for key in ('expiry','listing'):
        assert reader._optional_date(None,audit,key,True) == ('','',False)
        with pytest.raises(RuntimeError):
            reader._optional_date('',{},key,False)
        with pytest.raises(RuntimeError):
            reader._optional_date('',None,key,True)
    assert audit == {'blank_expiry_dates':1,'blank_listing_dates':1}


@pytest.mark.parametrize("day, expected", [
    ("15", "13be4ef7582a946fce68d1d665853e18c7a42122bd0b41005c0e1e36a6746629"),
    ("22", "7e02bfd05eac67d0e1edbdc6c64e0d4db55cffb74869578dd3c76ce439dbb4ec"),
])
def test_december_profiles_do_not_allow_unreviewed_bytes_or_diagnostics(tmp_path, monkeypatch, day, expected):
    cfg = json.loads(Path(f'data/publication/archive_trials/brescia-2026-12-{day}.json').read_bytes())
    assert work.digest(cfg) == expected
    for src in cfg['config']['sources']:
        key = src['source_key']
        assert cfg['parser_versions'][key] == '2'
        assert (key, src['reference_date'], src['sha256']) in reader._REVIEWED_EDITIONS
        parse = reader.PARSERS[src['parser']]
        path = tmp_path / 'fixture.xlsx'
        path.write_bytes(b'wrong-version')
        with pytest.raises(RuntimeError, match='reference date drift'):
            parse(path, dict(src,sha256='f'*64))
        with pytest.raises(ValueError, match='Unbound workbook'):
            parse(path, src)
        with monkeypatch.context() as patches:
            patches.setattr(reader, 'measure', lambda *args: type('Batch',(),{'diagnostics': {}})())
            with pytest.raises(RuntimeError, match='workbook review drift'):
                parse(path,src)


def test_lucca_breaks_need_exact_all_cell_witness():
    from collections import Counter
    reader = script('paired_pdf_review')
    _lucca_opening, LUCCA = reader._lucca_opening, reader.LUCCA
    assert [sum(p[-1]) for p in LUCCA.values()] == [339, 103]
    row = ('Example', 'Town', 'Code', 'Works', '01/01/2025', 'Note')
    extra = ('', '', '', '', '', 'more')
    full = (*row[:-1], 'Note more')
    rows = [row]
    for prior in (Counter(), Counter([full, full]), Counter([row, full])):
        assert _lucca_opening(rows, extra, prior) == 'held_fragment'
        assert rows == [row]
    assert _lucca_opening(rows, extra, Counter([full])) == 'corroborated_fragment'
    assert rows == [full]
    assert _lucca_opening(rows, ('',)*6, Counter()) == 'blank'
    assert _lucca_opening(rows, row, Counter()) == 'complete'
    assert rows == [full, row]
    assert _lucca_opening(rows, ('', '', '', '', 'date', ''), Counter()) == 'held_fragment'


def test_lucca_delta_separates_literal_marker_and_dates():
    from collections import Counter
    delta = script('paired_pdf_review')._lucca_delta
    base = ('Example', 'Town', 'Code', 'Works', '01/01/2025')
    old = (*base, '01/01/2026 IN AGG.')
    new = (*base, '01/01/2027')
    assert delta(Counter([old]), [new], True) == dict(
        paired=1, prior_unpaired=0, current_unpaired=0, primary_cell_changed=0,
        expiry_cell_changed=1, first_expiry_date_changed=1, update_marker_changed=1)
    result = delta(Counter([old]), [(*base, 'IN AGG.')], True)
    assert result['expiry_date_incomparable'] == 1 and result['update_marker_changed'] == 0
    assert 'Example' not in json.dumps(result)
    with pytest.raises(ValueError, match='width'):
        delta(Counter([old]), [base], True)


def test_lucca_delta_never_pairs_ambiguous_or_incomplete_keys():
    from collections import Counter
    delta = script('paired_pdf_review')._lucca_delta
    row = ('Example', 'Town', 'Code', 'Works', 'verbatim')
    changed = (*row[:4], 'other')
    assert delta(Counter([row]), [changed], False)['primary_cell_changed'] == 1
    for prior, current in (([row, row], [row, changed]), ([row], [changed, changed]),
                           ([row], [('Example', 'Town', 'Other', 'Works', 'verbatim')]),
                           ([(*row[:3], '', 'x')], [(*row[:3], '', 'y')])):
        result = delta(Counter(prior), current, False)
        same = (Counter(prior) & Counter(current)).total()
        assert result == dict(paired=0, prior_unpaired=len(prior)-same,
                              current_unpaired=len(current)-same)
