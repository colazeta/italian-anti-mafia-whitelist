from collections import Counter
from pathlib import Path
import pytest


@pytest.fixture
def m(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / 'scripts'))
    import lecco_current_pair
    return lecco_current_pair


def test_exact_old_and_new_are_distinct(m):
    pins = [m.LANDING, *m.PAIR.values(), *m.PREVIOUS.values()]
    assert len({p[1] for p in pins}) == len(pins) == 5
    assert all(len(p[2]) == 64 and p[4].startswith('2026-12-28T13:32') for p in pins)
    assert m.BASE == {'listed':230,'applicant':26}
    assert m.LANDING[0].endswith('/white-list-elenco-imprese-iscritte')
    assert m.LANDING[1] == '109715cf-c77a-4105-aa20-37578e8e05e6'
    for r in m.BASE:
        assert m.PAIR[r][2] != m.PREVIOUS[r][2]
        with pytest.raises(ValueError):
            m.checked(b'not original', m.PAIR[r])


@pytest.mark.parametrize('label,expected', [
    ('All.A aggiornato al 24.12.2026',('listed','2026-12-24')),
    ('ALL. B  aggiornato al 24/12/2026',('applicant','2026-12-24')),
    ('All.A aggiornato al 31.12.2026',None),
    ('All.A aggiornato al 31.11.2026',None),
    ('All.A aggiornato al 14.09.2026',None),
    ('All.A 24.12.2026',None),
    ('All.A aggiornato al 24.12.2026.pdf',None),
    ('Allegato B protocollo 24.12.2026',None),
])
def test_strict_annex_dates(m,label,expected):
    assert m.label_clue(label) == expected


def markup(m, a='All.A aggiornato al 24.12.2026', b='All.B aggiornato al 23.12.2026',
           hidden=False, duplicate=False):
    x,y = (m.PAIR[role][0] for role in ('listed','applicant'))
    one = f'<a href="{x}">{a}</a>'
    two = f'<a href="{y}">{b}</a>'
    if hidden: one = f'<div hidden>{one}</div>'
    return f'<html><body>{one}{two}{one if duplicate else ""}</body></html>'.encode()


def test_role_link_agreement_is_role_specific(m):
    r = m.role_links(markup(m))
    assert r['listed']['landing_label_date'] == '2026-12-24'
    assert r['applicant']['landing_label_date'] == '2026-12-23'
    s = m.role_links(markup(m,a='All.B aggiornato al 24.12.2026'))
    assert not s['listed']['annex_date_agrees'] and s['listed']['landing_label_date'] is None
    assert not m.role_links(markup(m,hidden=True))['listed']['annex_date_agrees']
    assert not m.role_links(markup(m,duplicate=True))['listed']['annex_date_agrees']


def box(top,bottom):
    return dict(x0=10,x1=20,width=10,height=bottom-top,top=top,bottom=bottom)


def test_geometry_whole_cell_and_ambiguous_tie(m):
    a,b = box(0,40),box(8,15)
    assert m.geometry([a,b],(9,11,9,11),10) == a
    assert m.geometry([a,box(1,41)],(9,11,9,11),10) is None
    assert m.geometry([a],(15,16,9,11),10) is None


def test_row_comparison_preserves_multiplicity_and_only_counts(m):
    a=Counter({('SYNTHETIC-A',):2,('SYNTHETIC-B',):1})
    b=Counter({('SYNTHETIC-A',):1,('SYNTHETIC-C',):3})
    assert m.compare_rows(a,b)==dict(shared_exact_rows=1,prior_unmatched=2,successor_unmatched=3)


def test_both_current_and_prior_protected_originals_before_screen(m, monkeypatch):
    calls=[]
    monkeypatch.setattr(m,'checked', lambda raw,pin:raw)
    monkeypatch.setattr(m,'role_links',lambda _:{r:dict(primary_exact=1,independent_exact=1,independent_visible=1,annex_date_agrees=False) for r in m.BASE})
    def load(pin):
        calls.append(pin[1]); return b'synthetic','catalogue'
    def profile(raw,role,held=None):
        assert len(calls)==5
        return dict(counts={'date_anchor_candidates':m.BASE[role]}),Counter({('SYNTHETIC-PRIVATE',):1})
    monkeypatch.setattr(m,'profile',profile)
    result=m.run(load,{})
    assert len(set(calls))==5 and result['publications']==0 and not result['edition_approved']
    assert 'SYNTHETIC-PRIVATE' not in str(result)
    assert all(v['previous_anchor_denominator_matches'] for v in result['roles'].values())
    monkeypatch.setattr(m,'role_links',lambda _:{r:dict(primary_exact=1,independent_exact=1,independent_visible=0) for r in m.BASE})
    calls.clear()
    with pytest.raises(ValueError): m.run(load,{})
    assert calls==[m.LANDING[1]]


def test_two_actual_pdf_engines_match_synthetic_whole_cells(m):
    # Construct one synthetic PDF with ordinary rectangle operators; no
    # optional drawing library is required by the standard repository CI.
    values = ('TEST-A', 'OFFICE', 'SECOND', '00333170132', 'Sez. I', '12.12.2026', '12.12.2027', 'OK')
    stream = ''
    for spec,value in zip(m.legacy._LISTED_SPECS,values,strict=True):
        lo,hi,wlo,whi = spec
        x=(lo+hi)/2; w=(wlo+whi)/2
        stream += f'q 1 1 1 rg {x} 465 {w} 35 re f Q\nBT /F1 5 Tf {x+3} 485 Td ({value}) Tj ET\n'
    data=stream.encode('ascii')
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Count 1 /Kids [3 0 R] >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length '+str(len(data)).encode()+b' >>\nstream\n'+data+b'endstream']
    raw=b'%PDF-1.4\n'; offsets=[0]
    for n,obj in enumerate(objects,1):
        offsets.append(len(raw)); raw+=f'{n} 0 obj\n'.encode()+obj+b'\nendobj\n'
    cross=len(raw)
    raw+=f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode()
    raw+=b''.join(f'{v:010d} 00000 n \n'.encode() for v in offsets[1:])
    raw+=f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{cross}\n%%EOF\n'.encode()
    result, private=m.profile(raw,'listed')
    assert result['counts']['date_anchor_candidates']==1
    assert result['counts']['full_cell_agreement']==1
    assert sum(private.values())==1
    if result['third_engine_available']:
        assert result['counts']['third_anchor_candidates']==1
        assert result['counts']['third_anchor_geometry_matches']==1
    assert 'TEST-A' not in str(result)


def test_unseen_outcome_and_invalid_calendar_are_only_shape_holds(m):
    row=('TEST','OFFICE','','00333170132','Sez. I','31.02.2026','12.12.2027','UNKNOWN')
    f=m.row_shape_flags(row,'listed')
    assert f['outcome_shape']=='other' and not f['primary_valid_calendar']
    assert f['expiry_valid_calendar'] and f['activity_shape']


def test_fragment_or_query_cannot_confirm_exact_link(m):
    url=m.PAIR['listed'][0].encode()
    r=m.role_links(markup(m).replace(url,url+b'#page=1'))['listed']
    assert r['independent_exact']==0 and r['independent_fragment_only']==1
    assert not r['annex_date_agrees']
    r=m.role_links(markup(m).replace(url,url+b'?different=1'))['listed']
    assert r['independent_exact']==0 and r['independent_fragment_only']==0
    assert not r['annex_date_agrees']


def test_residual_breakdown_never_returns_values_or_changes_agreement(m):
    x=('TEST-A','Città','SYNTHETIC','12345678901','Sez. I','12.12.2026','12.12.2027','')
    y=('TEST-A','Citta\u0300','SYN THETIC','12345678901','Sez. I','12.12.2026','12.12.2027','')
    r=m.residual_diagnostics(x,y,x,'12.12.2026')
    assert r['cell_2_difference']==r['cell_3_difference']==1
    assert r['unicode_canonical_only']==r['whitespace_placement_only']==1
    assert r['third_matches_primary']==1 and 'SYNTHETIC' not in str(r)
    assert m.residual_diagnostics(x,y,None,'12.12.2026')['third_reader_unavailable']==1


def test_third_anchor_matches_require_unique_bijection(m):
    a=(0.0,0.0,20.0,40.0);b=(0.1,0.1,20.1,40.1);c=(0.2,0.2,20.2,40.2)
    assert m.matched_anchors({a},{b})==1
    assert m.matched_anchors({a},{b,c})==0
    assert m.matched_anchors({a,b},{c})==0


def test_two_reader_name_residual_not_a_general_majority_rule(m):
    x=('SYNTHETIC A','OFFICE','','00333170132','Sez. I','12.12.2026','12.12.2027','')
    y=('SYNTHETIC B',*x[1:]); z=x
    r=m.name_residual(x,y,z,x[5]); assert r==(x,y)
    assert m.name_residual(x,y,None,x[5]) is None
    assert m.name_residual(x,(*y[:3],'00000000000',*y[4:]),z,x[5]) is None
    assert m.name_residual(x,y,z,'01.01.2026') is None
    out=m.held_comparison([r],[r]); assert out['same_literal_primary_name_and_identifier']
    assert out['current_difference_class']=='alphanumeric_content_difference' and 'SYNTHETIC' not in str(out)


def test_semantic_review_separates_strict_and_held(m):
    x=('SYNTHETIC A','OFFICE','','00333170132','Sez. I','12.12.2026','12.12.2027','')
    y=('SYNTHETIC B',*x[1:]); r=m.semantic_shape_review(Counter({x:1}),[(x,y)],'listed')
    assert r['strict_rows']==r['corroborated_held_rows']==1
    assert r['strict_malformed_identifier_shape']==0 and 'SYNTHETIC' not in str(r)
    a=('SYNTHETIC A','OFFICE','','00333170132','Sez. I','12.12.2026','Diniego di iscrizione del 31.02.2026')
    assert m.semantic_flags(a,'applicant')['denial_date_shape_unresolved']==1
