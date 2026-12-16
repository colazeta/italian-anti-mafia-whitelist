"""Finite Oristano intake uses synthetic sheets only, never person data."""
from hashlib import sha256
from io import BytesIO
import json
from xml.sax.saxutils import escape
from zipfile import ZipFile

import pytest

from white_list_archive.acquisition import first_edition, oristano_intake as intake


def cell(value, attrs=""):
    return '<table:table-cell '+attrs+'><text:p>'+escape(value)+'</text:p></table:table-cell>'


def row(*values, times=1):
    return f'<table:table-row table:number-rows-repeated="{times}">'+''.join(
        v if v.startswith('<table:') else cell(v) for v in values)+'</table:table-row>'


def merged(text):
    return row(cell(text,'table:number-columns-spanned="3"'),
               '<table:covered-table-cell table:number-columns-repeated="2"/>')


def sheet(*rows, label='PRIVATE-SHEET'):
    return '<table:table table:name="'+label+'">'+''.join(rows)+'</table:table>'


def ods(*sheets):
    out = BytesIO()
    content = (f'<office:document-content xmlns:office="{intake.OFFICE[1:-1]}" '
               f'xmlns:table="{intake.TABLE[1:-1]}" xmlns:text="{intake.TEXT[1:-1]}">'
               '<office:body><office:spreadsheet>'+''.join(sheets)+
               '</office:spreadsheet></office:body></office:document-content>')
    with ZipFile(out,"w") as archive:
        archive.writestr("mimetype",intake.ods.MIME)
        archive.writestr("content.xml",content)
    return out.getvalue()


HEADER = row('Denominazione','Partita IVA','Data iscrizione','Data scadenza','Stato','Note')
NAME = 'PRIVATE-SYNTHETIC'
IDENT = '12345678903'
PAIR = row(NAME,IDENT,'01/09/2026','01/09/2027','Iscritta','PRIVATE-NOTE')
APPLICANT = ods(sheet(merged('Elenco domande di iscrizione'),
                      row('Impresa','C.F.','Data domanda','Esito'),
                      row(NAME,IDENT,'2026-03-10','In istruttoria'),label='Sezione IX'))


def pin(monkeypatch, listed, applicant=APPLICANT):
    originals = dict(listed=listed,applicant=applicant)
    for k,v in originals.items():
        monkeypatch.setitem(intake.ods.SUCCESSOR_PINS,k,
                            (intake.ods.SUCCESSOR_PINS[k][0],sha256(v).hexdigest(),len(v)))
    return originals


def test_private_coordinates_and_public_census(monkeypatch):
    docs = pin(monkeypatch,ods(
        sheet(merged('Elenco delle imprese iscritte aggiornato al 9 dicembre 2026'),
              row('',times=95),merged('Sezione I'),HEADER,PAIR,PAIR),
        sheet(merged('Sezione II'),merged('PRIVATE-UNRESOLVED'),PAIR,
              row(NAME,'CF: 12345678903 P. IVA: 01234567897'),merged('PRIVATE-FOOTER')),
        sheet(merged('Sezione X'),HEADER,row(NAME,'01234567897','09/12/2026','31.11.2026','PRIVATE-STATE'))))
    books = intake.read_private_pair(docs)
    records = books['listed'].records
    assert len(records)==5 and len(books['listed'].held)==2
    assert [r.header_bound for r in records] == [True,True,False,False,True]
    assert records[0].slot.row==99 and records[2].slot.sheet==2
    assert records[0].section=='I' and records[2].section=='II'
    assert records[2].dates=={} and records[2].status=='not_stated'
    assert records[3].raw_identifier=='CF: 12345678903 P. IVA: 01234567897'
    assert records[0].dates=={'listing':'2026-09-01','expiry':'2027-09-01'}
    assert books['applicant'].records[0].dates=={'application':'2026-03-10'}
    assert books['applicant'].records[0].status=='pending'
    assert 'PRIVATE' not in repr(books) + repr(records)
    result = intake.inspect_pair(docs)
    assert 'PRIVATE' not in json.dumps(result) and IDENT not in json.dumps(result)
    listed = result['listed']
    assert listed['candidates']==5 and listed['nonempty_accounted']
    assert listed['section_memberships']=={'I':2,'II':2,'X':1}
    assert listed['literal_pairs_in_multiple_sections']==listed['peer_exact_pair_hits']==1
    assert listed['repeated_pair_occurrences']==2
    assert listed['repeated_display_occurrences']==1
    assert listed['names_with_multiple_identifier_shapes']==1
    counts = listed['counts']
    assert counts['leading_role_matched']==1 and counts['header_rows']==2
    assert counts['multiple_identifier_tokens']==counts['both_tokens_have_distinct_explicit_cf_and_vat_labels']==1
    assert counts['unclassified_merged']==2 and counts['status_unclassified']==1
    assert counts['expiry_unresolved']==1 and counts['nonempty_note']==2
    assert counts['nonempty']==sum(counts[k] for k in (
        'header_rows','leading_context','section_headings','direct_candidates','peer_candidates','unresolved'))
    assert result['cross_population_literal_pairs']==1 and result['applicant']['section_memberships']=={'IX':1}
    assert not any(result[k] for k in ('publication_eligible','privacy_approved','logical_record_census_approved',
                                      'edition_approved','publications','approvals','rows_released'))


@pytest.mark.parametrize('variant',[None, row('Codice fiscale','Ragione sociale')])
def test_unlabelled_sheet_requires_unanimous_peers(variant):
    sheets = [sheet(HEADER,PAIR),sheet(PAIR)]
    if variant:
        sheets.append(sheet(variant))
    book = intake._read_book(ods(*sheets),'listed')
    assert len(book.held)==1 and book.counts['no_layout']==1 and len(book.records)==1


def test_conflicting_dates_formula_unknown_codes_and_no_split():
    typed = cell('09/12/2026','office:date-value="2026-12-10"')
    formula = cell(IDENT,'table:formula="PRIVATE-FORMULA"')
    pack = ods(sheet(merged('SEZ. II'),HEADER,
        row('PRIVATE-A',formula,typed,'01/10/2028'),
        row('PRIVATE-B','123 45 67 8901','10/12/2026','03/04/2025','In istruttoria'),
        row('PRIVATE-C','ABCD','31/11/2026'),label='Sezione I'))
    book = intake._read_book(pack,'listed')
    assert len(book.records)==3 and book.records[0].raw_identifier==''
    counts = book.counts
    assert counts['formula_cells']==counts['listing_conflict']==counts['listing_unresolved']==1
    assert counts['listing_after_candidate_day']==counts['expiry_before_listing']==1
    assert counts['section_conflicts']==3 and not book.sections
    assert counts['identifier_unresolved']==2 and counts['cross_role_status']==1


def test_unexpected_or_swapped_input_refused(monkeypatch):
    docs=pin(monkeypatch,ods(sheet(HEADER,PAIR)))
    for bad in ({}, {'listed':docs['listed']}, dict(docs,extra=b''),
                dict(docs,listed=docs['applicant']),dict(docs,applicant=docs['applicant']+b'x')):
        with pytest.raises(ValueError):
            intake.inspect_pair(bad)


@pytest.mark.parametrize('bad',[row(NAME,IDENT,times=100),row(cell(NAME,'table:number-columns-repeated="80"')),
                                row(cell('a','table:number-columns-repeated="20000"'))])
def test_nonempty_repeat_and_suspicious_width_rejected(bad):
    with pytest.raises(ValueError):
        intake._read_book(ods(sheet(HEADER,bad)),'listed')


@pytest.mark.parametrize('role,label',[('listed','Elenco iscritti white list al 09.12.2026'),
                                      ('applicant','Elenco richiedenti iscrizione alle white list al 9 dicembre 2026')])
def test_landing_requires_the_exact_ods_role_and_explicit_update_label(role,label):
    url = intake.ods.SUCCESSOR_PINS[role][0]
    anchor = '<a href="'+url+'">'+label+'</a>'
    notice = ('Elenco imprese iscritte' if role=='listed' else 'Elenco richiedenti iscrizione')
    text = '<main>'+anchor+'<p>'+notice+' aggiornato alla data del 9 dicembre 2026</p></main>'
    item = intake.inspect_landing(text.encode(),role)
    assert item['dec09_anchor_corroborated'] and item['dec09_notice_and_anchor_agree']
    assert not item['date_approved']
    assert not intake.inspect_landing((text+anchor).encode(),role)['dec09_anchor_corroborated']
    assert not intake.inspect_landing(text.replace('alla data del 9','alla data del 8').encode(),role)['dec09_anchor_corroborated']
    assert not intake.inspect_landing(text.replace(url,url+'?other').encode(),role)['dec09_anchor_corroborated']


@pytest.mark.parametrize('label',['Iscritte 09.12.2026','Iscritte al 10 dicembre 2026',
    'Iscritte al 9 dicembre 2026 e 30 novembre 2026','Iscritte al 9 dicembre 2026XYZ',
    'Richiedenti iscrizione al 9 dicembre 2026','Iscritte al 9 dicembre 2026 e 10 dicembre 2026',
    'Iscritte e richiedenti al 09/12/2026','iscritti_white_list_al-09.12.2026.ods'])
def test_dates_never_inferred_from_url_or_wrong_label(label):
    url = intake.ods.SUCCESSOR_PINS['listed'][0]
    item = intake.inspect_landing(('<a href="'+url+'">'+label+'</a>').encode(),'listed')
    assert not item['dec09_anchor_corroborated'] and not item['date_approved']


def test_headerless_leftovers_and_disjoint_peer_evidence(monkeypatch):
    header = row('N.', 'Denominazione', 'Codice fiscale', 'Data iscrizione', 'Stato')
    title = merged("Elenco delle imprese iscritte")
    code = "01234567897"
    sample = row('1', NAME, IDENT, '09/12/2026', 'Iscritta')
    docs = pin(monkeypatch, ods(
        sheet(title, header, sample, label='Sezione I'),
        sheet(title, merged('Sezione II'), sample,
              row('2', NAME, code, '2026-03-01'),             # both independently known
              row('3', 'PRIVATE-DIFFERENT', IDENT, '2026-03-01'),
              row('4', NAME, 'PRIVATE-UNKNOWN', '2026-03-01'),
              row('5', NAME.lower(), IDENT, '2026-03-01'),
              row('6', 'PRIVATE-NOVEL', IDENT+' / '+code, '2026-03-01'),
              row('7', 'PRIVATE-BLANK', '', '2026-03-01'),
              merged('Nota: PRIVATE without a date')),
        sheet(header, row('1', 'PRIVATE-OTHER', code), label='Sezione III')))
    result = intake.inspect_pair(docs)
    item = result['listed']
    review = item['worksheet_review']
    assert item['counts']['unresolved'] == review['held_second_sheet'] == 2
    assert review['held_headerless'] == review['held_merged_only'] == 2
    assert review['held_before_candidates'] == review['held_after_candidates'] == 1
    assert review['held_note_label'] == review['held_role_title'] == review['held_matches_context'] == 1
    assert review['held_header_terms'] == review['held_identifier_token'] == 0
    assert item['counts']['peer_candidates'] == 7
    assert item['peer_exact_pair_hits'] == review['peer_exact_same_dates'] == 1
    assert review['peer_unmatched'] == review['peer_has_ordinal'] == review['peer_has_date'] == 6
    assert review['peer_has_section'] == 6 and review['peer_distinct_unmatched_pairs'] == 5
    assert review['peer_single_shape'] == 3 and review['peer_multiple_tokens'] == 1
    for reason in ('absent_identifier', 'same_id_and_name_separately', 'same_id',
                   'same_name', 'format_only', 'new_pair'):
        assert review['peer_' + reason] == 1
    assert review['repeats_across_sections'] == 1
    assert all(type(count) is int for count in review.values())
    assert 'PRIVATE' not in json.dumps(result) and code not in json.dumps(result)
    assert not result['publication_eligible'] and not result['logical_record_census_approved']
    # Neither a matching identity nor matching calendar cells impart legal status.
    assert all(not r.dates and r.status == 'not_stated'
               for r in intake.read_private_pair(docs)['listed'].records if not r.header_bound)


def test_repetition_partition_uses_only_explicit_sections_and_comparable_evidence():
    changed = row(NAME, IDENT, '02/09/2026', '01/09/2027', 'Rinnovo in corso')
    unknown = row('PRIVATE-OTHER', '01234567897')
    groups = [sheet(HEADER, PAIR, PAIR, label='Sezione I'),
              sheet(HEADER, changed, label='Sezione II'),
              sheet(HEADER, PAIR, unknown, unknown)]
    for tables in (groups, groups[::-1]):
        item = intake._inventory(intake._read_book(ods(*tables), 'listed'))
        review = item['worksheet_review']
        assert item['repeated_pair_occurrences'] == 4
        assert review['repeats_same_section'] == review['repeats_across_sections'] == 1
        assert review['repeats_section_unknown'] == 2
        assert review['repeated_pairs_with_differing_dates'] == 1
        assert review['repeated_pairs_with_differing_status'] == 1


def test_held_header_or_identifier_clues_do_not_discard_observations():
    doc = ods(sheet(HEADER, PAIR),
              sheet(PAIR, merged('Codice fiscale'), merged('Sezione XI 09/12/2026 '+IDENT), PAIR),
              sheet(HEADER, PAIR), sheet(merged('PRIVATE-UNASSIGNED')))
    item = intake._inventory(intake._read_book(doc, 'listed'))
    review = item['worksheet_review']
    assert review['held_between_candidates'] == 2 and review['held_no_candidates'] == 1
    assert review['held_section_label'] == review['held_identifier_token'] == 1
    assert review['held_header_terms'] == review['held_date'] == 1
    assert item['counts']['unresolved'] == 3
    assert review['peer_exact_same_dates'] == 2 and review['peer_unmatched'] == 0


@pytest.mark.parametrize("heading_dates, peer_date, bucket, legacy_match", [
    (("09/12/2026", "09/12/2026"), "09/12/2026", "agreed_calendar", 1),
    (("09/12/2026", "10/12/2026"), "09/12/2026", "calendar_conflict", 1),
    (("09/12/2026", ""), "09/12/2026", "calendar_unconfirmed", 1),
    (("09/12/2026", "09/12/2026"), "10/12/2026", "calendar_conflict", 0),
    (("09/12/2026", "09/12/2026"), "", "calendar_unconfirmed", 0),
])
def test_calendar_corroboration_requires_all_headed_peers(heading_dates, peer_date, bucket, legacy_match):
    header = row('Denominazione', 'Codice fiscale', 'Data iscrizione')
    doc = ods(sheet(header, row(NAME, IDENT, heading_dates[0]), label='Sezione I'),
              sheet(row(NAME, IDENT, peer_date), label='Sezione II'),
              sheet(header, row(NAME, IDENT, heading_dates[1]), label='Sezione III'))
    book = intake._read_book(doc, 'listed')
    inspection = intake._inventory(book)
    review = inspection['worksheet_review']
    assert review['peer_exact_same_dates'] == legacy_match
    assert {key.removeprefix('peer_for_review_'): value for key, value in review.items()
            if key.startswith('peer_for_review_') and value} == {bucket: 1}
    assert first_edition._population(inspection)['worksheet_review']['peer_for_review_' + bucket] == 1
    peer, = [rec for rec in book.records if not rec.header_bound]
    assert not peer.dates and peer.status == 'not_stated'
    assert NAME not in json.dumps(inspection) and IDENT not in json.dumps(inspection)


def _trial(monkeypatch, context="Confezionamento, fornitura e trasporto di calcestruzzo e di bitume"):
    from white_list_archive.parsers import oristano_ods as parser

    header = row('Denominazione', 'Partita IVA', 'Data iscrizione', 'Data scadenza')
    sample = row('PRIVATE SRL', IDENT, '01/09/2026', '01/09/2027')
    matching = merged('Prefettura di Oristano')
    listed = ods(
        sheet(matching, merged('Sezione I'), header, sample),
        sheet(matching, merged('Sezione II'), merged(context), sample),
        sheet(matching, merged('Sezione III'), header, sample))
    applicant = ods(sheet(merged('Sezione I'), row('Impresa', 'C.F.', 'Data domanda'),
                          row('SYNTHETIC SRL', '01234567897', '09/12/2026')))
    monkeypatch.setitem(parser._EXPECTED, 'listed', dict(
        nonempty=12, direct_candidates=2, peer_candidates=1, header_rows=2, section_headings=3,
        leading_context=2, unresolved=2, headers_with_listing=2, headers_with_expiry=2))
    monkeypatch.setitem(parser._EXPECTED, 'applicant', dict(
        nonempty=3, direct_candidates=1, peer_candidates=0, header_rows=1, section_headings=1,
        leading_context=0, unresolved=0, headers_with_application=1))
    return pin(monkeypatch, listed, applicant)


def test_pinned_trial_fingerprints_match_dispatch_and_protect_peer(monkeypatch, tmp_path):
    from white_list_archive.parsers.oristano_ods import config
    from white_list_archive.publishing.public_national_registry import _parse_source, _validate_batch
    from white_list_archive.publishing.publication_handoff import records_digest

    docs = _trial(monkeypatch)
    summaries = intake.inspect_pair(docs)
    for role, body in docs.items():
        path = tmp_path / (role + '.ods')
        path.write_bytes(body)
        cfg = config(role)
        batch = _parse_source(path, cfg)
        _validate_batch(cfg, batch)
        item = summaries[role]
        assert item['trial_reconciled'] is True
        assert item['trial_records_sha256'] == records_digest(batch.records)
        assert item['trial_corporate_rows'] == (2 if role == 'listed' else 1)
        if role == 'listed':
            assert item['trial_records'] == 3 and item['trial_context_confirmed'] == 2
            assert item['trial_unknown_status'] == item['trial_peer_holds'] == 1
            first, peer, last = batch.records
            assert first['source_status'] == last['source_status'] == 'listed'
            assert first['record_locator'] != last['record_locator']
            assert peer['source_status'] == 'other_or_unknown'
            assert not any(peer[k] for k in ('identifiers','identifier_field_raw','name',
                                              'observed_listing_date','observed_expiry_date'))
        else:
            assert batch.records[0]['source_status'] == 'pending'
        for change in (dict(source_key='other'),dict(reference_date='2026-12-10'),
                       dict(sha256='a'*64),dict(resource_url=cfg['resource_url']+'?again')):
            with pytest.raises(ValueError):
                _parse_source(path, dict(cfg, **change))
        path.write_bytes(body[:-1] + bytes([body[-1] ^ 1]))
        with pytest.raises(ValueError):
            _parse_source(path, cfg)
    assert 'PRIVATE' not in json.dumps(summaries) and IDENT not in json.dumps(summaries)
    assert not summaries['publication_eligible']


@pytest.mark.parametrize('context', ['PRIVATE AUTOTRASPORTO SRL', 'Nota 01/01/2026', 'Elenco '+IDENT])
def test_unconfirmed_merged_slot_prevents_trial(monkeypatch, context, tmp_path):
    from white_list_archive.parsers.oristano_ods import config, parse

    docs = _trial(monkeypatch, context)
    summary = intake.inspect_pair(docs)['listed']
    assert summary['trial_context_unresolved'] == 1
    assert summary['trial_reconciled'] is False
    assert 'trial_records_sha256' not in summary and 'trial_corporate_rows' not in summary
    path = tmp_path / 'listed.ods'
    path.write_bytes(docs['listed'])
    with pytest.raises(ValueError, match='census'):
        parse(path, config('listed'))


def test_private_replay_holds_conflicts_expired_and_unusable_ids():
    from white_list_archive.parsers.oristano_ods import _project

    header = row('Denominazione', 'Partita IVA', 'Data iscrizione', 'Data scadenza')
    def item(name, identifier=IDENT, d='01/09/2026', expiry='01/09/2027'):
        return row(name, identifier, d, expiry)
    docs = ods(sheet(header, item(NAME), item('PRIVATE-A', '01234567897'),
                     item('PRIVATE-B', '01234567897'), item('PRIVATE-C', '01234567890'),
                     item('PRIVATE-D', IDENT+' / 01234567897'), label='Sezione I'),
               sheet(header, item(NAME, d='02/09/2026'), item('PRIVATE-E', '', expiry='08/12/2026'),
                     item('PRIVATE-F', '', d='31/11/2026'), label='Sezione II'))
    rows, counts = _project(intake._read_book(docs, 'listed'), 'listed')
    assert counts['trial_unknown_status'] == 4 and counts['trial_identity_holds'] == 6
    for i in (0, 5, 6, 7):
        assert rows[i]['source_status'] == 'other_or_unknown' and not rows[i]['observed_listing_date']
    for i in (1, 2, 3, 4, 6, 7):
        assert not rows[i]['identifiers'] and not rows[i]['identifier_field_raw']


def test_edition_rechecks_both_page_pins_and_role_notices(monkeypatch):
    from white_list_archive.parsers.oristano_ods import config

    robot = dict(authority_key='oristano', checked_at='2026-12-13T04:30:00+00:00',
                 population_mapping_reviewed=True, status='unchanged')
    robot['last_successful_check_at'] = robot['checked_at']
    sources = [config(role) for role in intake.ROLES]
    entries = {}
    for cfg in sources:
        role = cfg['population_scope']
        title = 'Elenco imprese iscritte' if role == 'listed' else 'Elenco richiedenti iscrizione'
        label = title + ' aggiornato al 9 dicembre 2026'
        body = ('<main><a href="'+cfg['resource_url']+'">'+label+'</a><p>'+label+'</p></main>').encode()
        digest = sha256(body).hexdigest()
        monkeypatch.setitem(first_edition.ORISTANO_PAGES, role, ('', digest, len(body)))
        entries[cfg['source_page_url']] = dict(body=body, state=dict(sha256=digest, byte_size=len(body)))
    monkeypatch.setattr(first_edition.rotation, '_entry', lambda report,url,*args: entries[url])
    monkeypatch.setattr(first_edition.rotation, '_verify',
                        lambda store,e: (e['body'],dict(capture_id=e['state']['sha256'])))
    intake.verify_edition(sources[::-1], robot, None)
    for bad in (sources[:1], sources * 2, [sources[0],sources[0]]):
        with pytest.raises(ValueError):
            intake.verify_edition(bad, robot, None)
    entries[sources[1]['source_page_url']]['body'] = b'changed'
    with pytest.raises(ValueError, match='evidence'):
        intake.verify_edition(sources, robot, None)


def test_wrapped_caption_is_not_a_name_and_single_peer_is_insufficient():
    xml = "Confezionamento, fornitura e trasporto di calcestruzzo e di bitume"
    wrapped = cell(xml, 'table:number-columns-spanned="3"').replace(
        "trasporto di", "trasporto<text:line-break/>di")
    pack = ods(sheet(HEADER, PAIR), sheet(merged('Sezione II'), row(wrapped), PAIR), sheet(HEADER, PAIR))
    from white_list_archive.parsers.oristano_ods import _leading_context

    book = intake._read_book(pack, 'listed')
    assert _leading_context(book, book.held[0])
    title = merged("PRIVATE TEXT")
    pack = ods(sheet(title, HEADER, PAIR), sheet(title, PAIR), sheet(HEADER, PAIR))
    book = intake._read_book(pack, 'listed')
    assert not _leading_context(book, book.held[0])
    # Appending a free-text status cue to a column never implies list membership.
    pack = ods(sheet(HEADER, row(NAME, IDENT, '01/09/2026', '01/09/2027', '', 'In aggiornamento')))
    from white_list_archive.parsers.oristano_ods import _project

    rows, _ = _project(intake._read_book(pack, 'listed'), 'listed')
    assert rows[0]['source_status'] == 'other_or_unknown'


def test_institution_heading_is_exact_and_never_licenses_a_suffix(monkeypatch):
    from white_list_archive.parsers.oristano_ods import _project
    title = 'Prefettura di Oristano – Ufficio territoriale del Governo'
    for suffix in ('', ' PRIVATE SRL'):
        docs = _trial(monkeypatch, title + suffix)
        book = intake.read_private_pair(docs)['listed']
        _, result = _project(book, 'listed')
        assert result['trial_reconciled'] == (not suffix)
        if suffix:
            assert result['trial_context_institution'] == 1
            assert 'PRIVATE' not in str(result)


def test_repeated_wrapped_institutional_headings_only():
    from white_list_archive.parsers.oristano_ods import _leading_context
    title = 'Elenco delle imprese iscritte alla White List di Oristano'
    def check(value):
        source = ods(sheet(merged(value), HEADER, PAIR),
                     sheet(merged(value.replace(' alla ', ' - alla ')), PAIR),
                     sheet(merged(value), HEADER, PAIR))
        book = intake._read_book(source, 'listed')
        return _leading_context(book, book.held[0])
    assert check(title)
    assert not check(title + ' PRIVATE SRL')


def test_split_caption_needs_exact_fragments_and_adjacency():
    from white_list_archive.parsers.oristano_ods import _leading_context
    def check(*rows):
        book = intake._read_book(ods(sheet(HEADER, PAIR), sheet(*rows, PAIR),
                                     sheet(HEADER, PAIR)), 'listed')
        assert len(book.held) == 2
        return [_leading_context(book, s) for s in book.held]
    start = merged('Prefettura di')
    assert check(start, merged('Oristano')) == [True, True]
    assert check(start, row(''), merged('Oristano')) == [False, False]
    assert check(start, merged('Oristano SRL')) == [False, False]
    assert check(merged('Oristano'), start) == [False, False]
