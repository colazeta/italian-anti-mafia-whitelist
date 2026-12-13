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
