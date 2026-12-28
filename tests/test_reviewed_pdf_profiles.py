"""Synthetic tables and acquisition metadata only."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_reviewed_publication_isolation import script


pdf = script('reviewed_pdf_profiles')
review = script('reviewed_successors')


def test_measured_versions_are_pinned_to_the_reviewed_series():
    rows = json.loads(Path('data/source_registry/reviewed_capture_bindings.json').read_bytes())['bindings']
    assert len(pdf.PINS) == 6
    for key, (day, size, sha, pages, shapes) in pdf.PINS.items():
        pin, = [r for r in rows if r['source_key']==key]
        # The reviewed profile is historical evidence. A subsequent acquisition
        # changes the active binding, not the original measured in the trial.
        owner = key.split('-')[0]
        trial = json.loads(Path(f'data/publication/archive_trials/{owner}-{day}.json').read_bytes())
        cfg, = [r for r in trial['config']['sources'] if r['source_key']==key]
        assert cfg['sha256'] == sha and cfg['reference_date'] == day
        assert trial['changes'][key]['sha256'] == sha
        assert pin['replaces_sha256'] != pin['sha256']
        if pin['sha256'] == sha:
            assert pin['byte_size'] == size
        assert sum(pages) == sum(shapes.values())
        with pytest.raises(ValueError,match='Unbound PDF'):
            pdf.require_binding(cfg,b'different file')


@pytest.mark.parametrize('key', ['brindisi-applicants', 'cagliari-listed', 'lucca-listed'])
def test_new_original_cannot_inherit_reviewed_profile_or_fall_back(key, monkeypatch):
    monkeypatch.syspath_prepend('scripts')
    day, _, _, _, _ = pdf.PINS[key]
    owner = key.split('-')[0]
    trial = json.loads(Path(f'data/publication/archive_trials/{owner}-{day}.json').read_bytes())
    cfg, = [r for r in trial['config']['sources'] if r['source_key']==key]
    new_raw = b'%PDF-new synthetic original'
    cfg = dict(cfg, sha256=hashlib.sha256(new_raw).hexdigest())
    with pytest.raises(ValueError, match='Unbound PDF'):
        pdf.require_binding(cfg, new_raw)
    def unexpected(*args):
        pytest.fail('A changed original must not fall back to the old production parser')
    monkeypatch.setattr(review.registry, '_parse_source', unexpected)
    with pytest.raises(ValueError, match='unreviewed PDF version') as exc:
        review.profile(cfg, new_raw)
    assert review.safe_reason(exc.value) == 'unreviewed_pdf_version'


def test_independent_pdf_summary_never_emits_text(monkeypatch):
    import subprocess
    def extract(command, **kwargs):
        assert command[0] == 'pdftotext'
        assert kwargs['stderr'] == subprocess.DEVNULL
        assert kwargs['input'] == b'synthetic'
        return SimpleNamespace(stdout=b'SyntheticName SyntheticCity' + bytes([12, 12]))
    monkeypatch.setattr(subprocess, 'run', extract)
    result = review.independent_pdf_page_summary(b'synthetic', 2)
    assert result == dict(pages=2, page_count_matches=True,
                          words_per_page=[2, 0], textless_pages=1)
    assert not review.independent_pdf_page_summary(b'synthetic', 3)['page_count_matches']
    assert 'SyntheticName' not in json.dumps(result)


class Page:
    def __init__(self, rows, outside=False):
        self.items = rows
        self.outside = outside

    def extract_words(self):
        return [dict(text='00000000000',x0=0,x1=1,top=100,bottom=110)] if self.outside else []

    def find_tables(self):
        return [SimpleNamespace(rows=[None]*len(self.items),extract=lambda:self.items,bbox=(0,0,10,10))]

    def close(self):
        pass


@pytest.mark.parametrize('bad',[None,'date','outside','shape','role','day','status','sha'])
def test_private_lucca_measurement_fails_closed(monkeypatch,tmp_path,bad):
    from contextlib import nullcontext
    cfg = next(s for s in json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
               if s['source_key']=='lucca-listed')
    sample = b'synthetic'
    body = tmp_path/'sample.pdf'
    body.write_bytes(sample)
    day = '2099-12-01'
    sha = hashlib.sha256(sample).hexdigest()
    cfg.update(reference_date=day,sha256=sha)
    rows = [['Ragione sociale','','','','',''],
            ['Sample','City','code','Sector','15/12/2098','15/12/2099']]
    if bad == 'date':
        rows[1][4] = '32/12/2098'
    elif bad == 'status':
        rows[1][5] = 'unknown'
    elif bad == 'shape':
        rows[1].pop()
    elif bad == 'role':
        cfg['population_scope'] = 'applicant'
    elif bad == 'day':
        cfg['reference_date'] = '2099-12-02'
    elif bad == 'sha':
        cfg['sha256'] = '0'*64
    pin = (day,len(sample),sha,[2],{'column_header':1,'matches_prior_shape':1})
    monkeypatch.setitem(pdf.PINS,cfg['source_key'],pin)
    monkeypatch.setattr(pdf.pdfplumber,'open',lambda path:nullcontext(
        SimpleNamespace(pages=[Page(rows,bad=='outside')])))
    if bad:
        with pytest.raises(ValueError):
            pdf.measure(body,cfg,review.cell_shape)
    else:
        batch = pdf.measure(body,cfg,review.cell_shape)
        assert len(batch.records) == 1
        assert batch.diagnostics['public_records'] == 1
        assert batch.diagnostics['physical_rows'] == 2
        assert batch.diagnostics['status_counts'] == {'listed':1}
        assert 'Sample' not in json.dumps(batch.diagnostics)


def test_possible_reversion_keeps_the_signal_and_rechecks_independent_links(monkeypatch):
    monkeypatch.syspath_prepend('scripts')
    import refresh_queue
    pipeline = script('edition_pipeline')
    group = [dict(authority_key='sample', register_key='sample-ordinary',population_scope=role,
                  source_key='sample-'+role,sha256=c*64)
             for role,c in [('listed','1'),('applicant','2')]]
    check = 'inspect_possible_reversion'
    checks = [dict(source=s['source_key'],check=check) for s in group]
    refresh = dict(series_checks=checks)
    catalog = dict(robots=[dict(authority_key='sample')])
    state = dict(robots={'sample':{}})
    census = dict(report_verified=True,selector='s',revision='rev',roster=1,gaps=0,
                  selected_refresh=refresh,replacements=dict(results={}))
    args = ('rev',dict(release_tag='s'),dict(sources=group),state,catalog,[],'')
    before, _ = pipeline.plan(census,*args)
    assert before['work'][0]['action']=='recheck_current_links'
    ids = dict(listed='a'*64,applicant='b'*64)
    hint = dict(state='review_replacement_pair', originals=ids,
                document_checks={k:dict(candidate_date='2099-01-01',comparison='different_tokens',
                                          date_signal='concordant') for k in ids})
    monkeypatch.setattr(refresh_queue,'_linked_pair',lambda *args: ({'verified':True},hint))
    _, result = refresh_queue.replacements(group,refresh,catalog,state,None,None)
    assert result['results']['sample'] == hint
    current = [dict(s,parser='test',sha256=ids[s['population_scope']]) for s in group]
    trials = [('trial',dict(config=dict(sources=current)))]
    after, proposed = pipeline.plan(dict(census,replacements=result),*args,trials)
    item, = after['work']
    assert item['action']=='resume_tracked_review' and not proposed
    assert item['selected_url_signal']==check
    assert not item.get('products')


def test_brindisi_secondary_geometry_keeps_hidden_candidate_and_header_separate():
    # Entirely synthetic. Grid misses the identity band in the first row.
    def word(text, x, y):
        return dict(text=text, x0=x, x1=x+2, top=y, bottom=y+2)
    words = [word('SyntheticName', 40, 10), word('SyntheticCity', 190, 10),
             word('00000000000', 360, 10), word('01/12/2099', 700, 10),
             word('Ragione', 60, 30), word('sociale', 80, 30)]
    page = SimpleNamespace(extract_words=lambda **kwargs: words)
    rows = [(['SyntheticName'], (0, 0, 842, 20)),
            (['ragione sociale'], (0, 20, 842, 40))]
    result = review.brindisi_page_evidence(page, rows, 'applicant')
    assert result['band_candidates'] == 1
    assert result['band_candidates_outside_prior_class'] == 1
    assert result['band_candidates_date_signal'] == 1
    assert result['review_other_rows'] == 2
    assert result['review_other_known_header_signal'] == 1
    assert 'SyntheticName' not in json.dumps(result)
    assert '00000000000' not in json.dumps(result)
    assert '01/12/2099' not in json.dumps(result)


def test_brindisi_tableless_page_is_evidence_not_acceptance():
    page = SimpleNamespace(extract_words=lambda **kwargs: [],
                           extract_text=lambda: 'Prefettura – documento firmato')
    result = review.brindisi_page_evidence(page, [], 'listed')
    assert result['tableless'] == 1
    assert result['institutional_heading'] == 1
    assert result['signature_or_legal_wording'] == 1
    assert result['page_number_only'] == 0
    assert 'qualified' not in result


@pytest.mark.parametrize('text,role,require_date,require_heading,expected', [
    ('Prefettura di Brindisi – Aggiornamento al 18/12/2026', 'listed', True, True, True),
    ('White List – Elenco imprese iscritte – Aggiornato al 18-12-2026', 'listed', True, True, True),
    ('Aggiornamento al 18/12/2026', 'applicant', True, False, True),
    ('Elenco imprese richiedenti iscrizione', 'applicant', False, False, True),
    ('18/12/2026', 'applicant', True, False, False),
    ('Aggiornamento al 17/12/2026', 'applicant', True, False, False),
    ('Aggiornamento al 018/12/2026', 'applicant', True, False, False),
    ('Aggiornamento al 18/12-2026', 'applicant', True, False, False),
    ('Prefettura di Brindisi – Aggiornamento al 18/12/2026 – SyntheticName', 'listed', True, True, False),
    ('Aggiornamento al 18/12/2026 00000000000', 'applicant', True, False, False),
    ('Elenco imprese iscritte', 'applicant', False, False, False),
    ('Prefettura di Brindisi', 'listed', True, True, False),
    ('Aggiornamento al 18/12/2026', 'listed', True, True, False),
    ('SyntheticName 18/12/2026', 'applicant', False, False, False),
])
def test_brindisi_admin_exceptions_are_whole_labels(text, role, require_date, require_heading, expected):
    assert pdf.brindisi_administrative_text(text, role, '2026-12-18',
        require_date=require_date, require_heading=require_heading) is expected


def test_brindisi_reverse_date_and_split_cells():
    check = pdf.brindisi_administrative_text
    label = 'Aggiornamento al 18 / 12 / 2026 – Prefettura di Brindisi'
    for text, expected in [(label, True), (label + ' X', False),
                           (label.replace('18', '17'), False),
                           (label.replace('18', '1 8'), False)]:
        assert check(text, 'listed', '2026-12-18', require_date=True,
                     require_heading=True) is expected


def test_ragusa_multisheet_labels_are_bounded():
    from types import SimpleNamespace
    from white_list_archive.acquisition.ragusa_header_review import labelled_dates

    def region(bounds):
        assert bounds == (0, 0, 500, 90)
        return SimpleNamespace(extract_text=lambda: (
            'Aggiornamento al 18/12/2026\n18/11/2026\n'
            'Edizione del 17/12/2026 X\nEdizione del 31/02/2026'))

    page = SimpleNamespace(width=500, height=800, within_bbox=region)
    tables = [SimpleNamespace(bbox=(0, top, 400, 700)) for top in (300, 90)]
    assert labelled_dates(page, tables) == {'2026-12-18'}
    assert labelled_dates(page, []) is None
    assert labelled_dates(page, [SimpleNamespace(bbox=None)]) is None


def test_brindisi_contexts_do_not_qualify_dates():
    page = SimpleNamespace(extract_words=lambda **kwargs: [],
        extract_text=lambda: 'Aggiornamento – pagina 40 – istanza SyntheticName S.r.l.')
    result = review.brindisi_page_evidence(page, [], 'listed')
    for key in ('edition_wording', 'pagination', 'application_wording', 'legal_form'):
        assert result['tableless_' + key] == 1
    assert 'SyntheticName' not in json.dumps(result)
    assert 'qualified' not in result


def test_brindisi_section_heading_full_label_only():
    check = pdf.brindisi_administrative_text
    text = 'Prefettura di Brindisi – Sezione X – Aggiornamento al 18/12/2026'
    assert check(text, 'listed', '2026-12-18', require_date=True, require_heading=True)
    for bad in (text+' SyntheticName Srl', text.replace('X','XI'),
                text.replace('18/12','17/12'), 'Sezione X Aggiornamento al 18/12/2026'):
        assert not check(bad, 'listed', '2026-12-18', require_date=True, require_heading=True)
    assert not check(text, 'applicant', '2026-12-18', require_date=True, require_heading=True)


def test_brindisi_residual_name_conflict_stays_evidence():
    def word(text,x,y):
        return dict(text=text,x0=x,x1=x+2,top=y,bottom=y+2)
    words = [word('SyntheticName',40,10),word('SyntheticOffice',190,10),
             word('00000000000',360,10),word('Fragment',40,30)]
    page = SimpleNamespace(extract_words=lambda **kwargs: words)
    rows = [(['00000000000'],(0,0,842,20)),(['Fragment'],(0,20,842,40))]
    result = review.brindisi_page_evidence(page, rows, 'applicant')
    assert result['residual_neighbor_count_1'] == 1
    assert result['residual_neighbor_conflict_name'] == 1
    assert result['residual_neighbor_name_fragment_only'] == 1
    assert not result.get('residual_neighbor_compatible_fields')
    assert 'Fragment' not in json.dumps(result)
    assert 'qualified' not in result


def test_ragusa_internal_date_clues_are_whole_labels_only():
    from white_list_archive.acquisition.ragusa_header_review import bounded_internal_dates
    table = SimpleNamespace(extract=lambda: [['Aggiornamento al 18/12/2026', None],
                                             ['Edizione del 17/12/2026']])
    mixed = SimpleNamespace(extract=lambda: [['Edizione del 17/12/2026','SyntheticName']])
    page = SimpleNamespace(extract_text=lambda: 'Prefettura di Ragusa\nWhite List\nSezione I\nAggiornamento al 18/12/2026')
    assert bounded_internal_dates(page, [table,mixed], 'i') == ({'2026-12-18'}, True)
    assert bounded_internal_dates(page, [], 'i') == ({'2026-12-18'}, True)
    page.extract_text = lambda: 'Prefettura di Ragusa\nWhite List\nSezione I\nAggiornamento al 18/12/2026\nSyntheticName'
    assert bounded_internal_dates(page, [], 'i') == (set(), False)


def test_december_footer_is_closed_and_located():
    line = 'Prefettura -Ufficio territoriale del Governo di Brindisi Aggiornamento al 18/12/2026 40'
    assert pdf.december_label('listed', 40, 0, [line])
    for other in (line + ' X', line[:-1], line.replace('18/', '17/')):
        assert not pdf.december_label('listed', 40, 0, [other])
    assert not pdf.december_label('listed', 39, 0, [line])
    assert not pdf.december_label('applicant', 40, 0, [line])


def test_short_application_requires_complete_independent_bands():
    data = dict(name='Example', office='Example', identifier='123456789', activity='Example',
                application='01/01/2026', secondary_office='', outcome='')
    assert pdf.short_application(data)
    for change in (dict(name=''), dict(identifier='12345678X'), dict(identifier='1234567890'),
                   dict(secondary_office='X'), dict(activity=''), dict(application='')):
        assert not pdf.short_application(dict(data, **change))


def test_brindisi_new_pair_requires_its_own_scope_date_and_original():
    packet = json.loads(Path('docs/operations/edition-cohorts/2026-12-28-brindisi.json').read_bytes())
    doc, = packet['editions']
    for key, new in pdf.BRINDISI_23.items():
        role = 'applicant' if key.endswith('applicants') else 'listed'
        assert new[2] == doc['originals'][role]
        assert sum(new[3]) == sum(new[4].values())
        old = pdf.PINS[key]
        source = dict(source_key=key, reference_date=new[0], sha256=new[2], population_scope=role,
                      parser=key.replace('-', '_'), authority_key='brindisi', register_key='brindisi-ordinary')
        assert pdf.known_profile(source) == new
        assert pdf.known_profile(dict(source, reference_date=old[0], sha256=old[2])) == old
        for changes in (dict(reference_date=old[0]), dict(sha256=old[2]), dict(sha256='f'*64)):
            assert pdf.known_profile(dict(source, **changes)) is None
        with pytest.raises(ValueError, match='Unbound PDF'):
            pdf.require_binding(source, b'synthetic')


def test_brindisi_footer_and_short_field_must_match_their_own_version():
    day = '2026-12-23'
    line = 'Prefettura -Ufficio territoriale del Governo di Brindisi Aggiornamento al 23/12/2026 40'
    assert pdf.december_label('listed', 40, 0, [line], day)
    assert not pdf.december_label('listed', 40, 0, [line])
    assert not pdf.december_label('listed', 40, 0, [line.replace('23/', '18/')], day)
    geometry = SimpleNamespace(bbox=(0, 40, 842, 60))
    words = [dict(x0=x, x1=x+1, top=45, text=t) for x,t in (
        (80, 'Demo'), (190, 'City'), (360, '123456789'), (460, 'Activity'), (700, '01/01/2026'))]
    def match(values, date, page=3):
        return pdf.short_candidate('brindisi-applicants', date, page, 14, 'review_other', values, geometry)
    assert match(words, day)
    assert not match(words, '2026-12-18')
    assert not match(words, day, 2)
    assert not match(words[:-1], day)
    assert not match(words + [dict(x0=770, x1=771, top=45, text='Other')], day)
