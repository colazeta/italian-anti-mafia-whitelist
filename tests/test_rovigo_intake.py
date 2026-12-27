from hashlib import sha256
import json
from struct import pack_into

import pytest

from white_list_archive.acquisition import rovigo_intake as ri


def test_native_real_paragraph_runs_distinguish_blank_cells_from_terminators():
    # Minimal synthetic MS-DOC streams. One compressed and one Unicode piece.
    text = 'AB\x07\x07\x07CD\x07EF\x07\x07'
    word = bytearray(2048)
    pack_into('<HH',word,0,0xa5ec,0xc1)
    pack_into('<H',word,32,14)
    pack_into('<H',word,62,22)
    pack_into('<I',word,76,len(text))
    pack_into('<H',word,152,93)
    pack_into('<II',word,154+13*8,0,12)
    pack_into('<II',word,154+33*8,12,33)
    table = bytearray(45)
    pack_into('<III',table,0,512,531,2)
    pack_into('<BIIII',table,12,2,28,0,5,len(text))
    pack_into('<I',table,31,0x40000000+512*2)
    pack_into('<I',table,39,517)
    word[512:517]=text[:5].encode()
    word[517:531]=text[5:].encode('utf-16le')
    # PAPX is present only for the two final 0x07 marks.
    pack_into('<IIIII',word,1024,512,516,517,529,531)
    word[1024+20+13]=word[1024+20+39]=150
    word[1324:1330]=bytes.fromhex('030000172401')
    word[1535]=4
    rows,_=ri._read_streams(word,table)
    assert rows == [('AB',''),('CD','EF')]
    word[1024+20+39]=0
    with pytest.raises(ValueError):
        ri._read_streams(word,table)


def test_variable_instruction_operands_and_external_properties():
    assert not ri._row_flag(bytes.fromhex('000008d60400172401'))
    assert ri._row_flag(bytes.fromhex('0000466600000000'),bytes.fromhex('0300172401'))
    with pytest.raises(ValueError):
        ri._row_flag(bytes.fromhex('0000466600000000'),bytes.fromhex('0600466600000000'))


def test_roles_and_exact_rows_with_unresolved_material_never_merge():
    header = ('n.','denominazione','sede','codice fiscale','data iscrizione','note')
    row = ('1','PRIVATE','ADDRESS','12345678901','29/02/2025','UNKNOWN')
    rows = [header,row,row,('','','','','','continued'),('',)*6,('orphan','record')]
    result, records, residual = ri._reconcile(rows, ['Prefettura di Rovigo · ditte iscritte',
        'Elenco aggiornato al 7 dicembre 2026','Rovigo, 10/12/2026'],'listed')
    assert result['physical_rows']==6 and result['physical_cells']==32
    assert len(records)==2 and len(residual)==2 and records[0][1]==row
    assert result['anomalies']['repeated_identifier']==1
    assert result['anomalies']['review_listing_date']==2
    assert result['labelled_document_dates']==['2026-12-07']
    assert result['role_cue'] and result['authority_cue']
    assert not any(token in json.dumps(result) for token in ('PRIVATE','ADDRESS','UNKNOWN','12345678901','29/02/2025'))


def test_unknown_single_cell_never_certifies_an_empty_register():
    result, records, residual = ri._reconcile([('','','unknown','')],['Ditte richiedenti'],'applicant')
    assert not records and len(residual)==1 and result['unresolved_rows']==1
    assert not result['explicit_empty_cue'] and result['role_cue']
    assert not result['labelled_document_dates']


def test_converter_preserves_non_table_content_and_rejects_external_xml():
    rows, outside = ri._docbook_rows(b'<book><para>Outside</para><table><row><entry>A</entry>'
                                    b'<entry><para>B</para></entry></row></table></book>')
    assert rows == [('A','B')] and outside == ['Outside']
    with pytest.raises(ValueError):
        ri._docbook_rows(b'<!DOCTYPE x [<!ENTITY x "sensitive">]><book/>')


def test_pair_is_exact_and_failure_isolated(monkeypatch):
    docs = {'listed':b'left','applicant':b'right'}
    monkeypatch.setattr(ri,'PINS',[(key,None,sha256(raw).hexdigest(),len(raw),None) for key,raw in docs.items()])
    def native(raw):
        if raw==b'right':
            raise ValueError('A secret')
        return [('company','source')],[]
    monkeypatch.setattr(ri,'_native',native)
    monkeypatch.setattr(ri,'_docbook',lambda raw:([('company','source')],[]))
    result=ri.inspect_pair(docs)
    assert result['listed']['exact_rows_same_position']==1
    assert result['applicant']['native_unresolved'] and 'docbook' in result['applicant']
    assert all(x not in json.dumps(result) for x in ('secret','company','source'))
    with pytest.raises(ValueError):
        ri.inspect_pair(dict(listed=b'right',applicant=b'left'))
    with pytest.raises(ValueError):
        ri.inspect_pair(dict(listed=b'left'))


def test_applications_without_identifier_column_need_three_explicit_labels_and_a_date():
    header = ('n.','denominazione','sede legale','data presentazione istanza')
    row = ('1','PRIVATE','ADDRESS','12/12/2026')
    rows = [header,row,('2','name','unknown',''),('','','','Nessuna domanda')]
    report,records,rest=ri._reconcile(rows,[],'applicant')
    assert len(records)==1 and records[0][1]==row and len(rest)==2
    assert report['anomalies']['no_identifier_column']==1
    assert report['single_cell_shapes']=={'negative_statement_review':1}
    assert not report['labelled_document_dates']
    assert ri._reconcile(rows,[],'listed')[1]==[]


def test_diagnostics_partition_the_residual_without_relabelling_the_rows():
    header = ('n.','denominazione','sede','codice fiscale','data iscrizione','note','?')
    record = ('1','PRIVATE','ADDRESS','12345678901','07/12/2026','','')
    rows = [('sezione IV',),header,record,('2','','','','','',''),('','UNKNOWN','','','','',''),
            record,('','', '', '', '09/12/2026', 'continued', ''),('other',)]
    report,candidates,residual = ri._reconcile(rows, ['Rovigo, lì 11/12/2026',
        'Aggiornamento','07/12/26','31/02/2026','\x13 SAVEDATE \x14 Aggiornato al 07/12/2026\x15'], 'listed')
    assert len(candidates)==2 and len(residual)==report['unresolved_rows']==5
    assert [report['residual_'+k] for k in ('before','inside','after')]==[1,2,2]
    assert [report['residual_'+k] for k in ('section','number_only','filled_identity','missing_identity','other')]==[1]*5
    assert report['header_rows']==1 and report['header_cells']==7 and report['header_unmapped']==1
    assert report['header_name']==report['header_identifier']==report['header_status']==report['header_listing_date']==1
    assert report['outside_dec07']==1 and report['outside_dec11']==1 and report['outside_dates']==2
    assert report['outside_date_short']==report['outside_invalid_dates']==report['outside_place_date']==1
    assert report['outside_date_fields']==1 and report['outside_update_labels']==2
    assert report['labelled_document_dates']==[]
    assert all(x not in json.dumps(report) for x in ('PRIVATE','UNKNOWN','12345678901','continued'))


def test_header_story_uses_logical_offsets_excludes_footnotes_and_trailing_text():
    word,table=bytearray(1024),bytearray(21)
    body='body'
    footnotes='07/12/2026'
    footer='Aggiornato al 11 dicembre 2026\r'
    text=body+footnotes+footer+'07/12/2026'
    pack_into('<H',word,32,14)
    pack_into('<H',word,62,22)
    pack_into('<III',word,76,len(body),len(footnotes),len(footer))
    pack_into('<II',word,154+33*8,0,len(table))
    pack_into('<BIII',table,0,2,16,0,len(text))
    pack_into('<I',table,15,0x40000000+512*2)
    word[512:512+len(text)]=text.encode()
    paragraphs=ri._header_footer(word,table)
    assert paragraphs==[footer.strip()]
    signals=ri._date_signals(paragraphs,'header_footer')
    assert signals['header_footer_dec11']==signals['header_footer_update_labels']==1
    assert signals['header_footer_dec07']==0 and 'labelled_document_dates' not in signals


def test_docbook_nested_in_paragraph_is_not_counted_as_margin():
    xml=b'<book><para><informaltable><row><entry>07/12/2026</entry></row></informaltable></para></book>'
    assert ri._docbook_rows(xml)==([('07/12/2026',)],[])


@pytest.mark.parametrize('xml,phase',[(b'', 'bounds'),(b'<book>PRIVATE', 'xml'),
    (b'<!DOCTYPE x><book/>','declaration'), (b'<book><row/></book>', 'shape')])
def test_docbook_failure_stages_are_closed(monkeypatch,xml,phase):
    monkeypatch.setattr(ri,'_native',lambda raw: ([],[]))
    monkeypatch.setattr(ri,'_docbook',lambda raw: ri._docbook_rows(xml))
    result=ri._inspect(b'unavailable','listed')
    assert result['docbook_unresolved'] and result['docbook_'+phase]
    assert 'PRIVATE' not in json.dumps(result) and 'docbook' not in result
    assert result['native']['header_footer_unresolved']


def test_converter_failures_never_contain_paths_stderr_or_diagnostics(monkeypatch):
    monkeypatch.setattr(ri.shutil,'which',lambda _:None)
    assert ri._inspect(b'','listed')['docbook_missing']
    monkeypatch.setattr(ri.shutil,'which',lambda _:'/PRIVATE')
    def timeout(*args,**kwargs):
        raise ri.subprocess.TimeoutExpired('/PRIVATE',30)
    monkeypatch.setattr(ri.subprocess,'run',timeout)
    report=ri._inspect(b'','listed')
    assert report['docbook_timeout'] and 'PRIVATE' not in json.dumps(report)
    monkeypatch.setattr(ri.subprocess,'run',lambda *a,**k:ri.subprocess.CompletedProcess(['/PRIVATE'],1))
    report=ri._inspect(b'','listed')
    assert report['docbook_conversion'] and 'PRIVATE' not in json.dumps(report)


def test_trailing_unused_ordinals_are_only_counted_in_the_bound_column():
    header = ('n.','denominazione','codice fiscale','note')
    rows = [header,('4','PRIVATE','12345678901',''),('5','','',''),('6','','',''),
            ('8','','',''),('9','','',''),('','','','07/12/2026')]
    report,candidates,residual = ri._reconcile(rows,[],'listed')
    assert report['residual_number_only']==4 and report['residual_trailing_next_number']==2
    assert report['residual_dec07']==1 and report['labelled_document_dates']==[]
    assert len(candidates)==1 and len(residual)==report['unresolved_rows']==5
    rows[2]=('','','','5')
    assert not ri._reconcile(rows,[],'listed')[0].get('residual_trailing_next_number',0)


def test_successor_pair_and_previous_pair_cannot_be_mixed(monkeypatch):
    previous = {"listed": b"old listed", "applicant": b"old applicant"}
    successor = {"listed": b"new listed", "applicant": b"new applicant"}
    monkeypatch.setattr(ri, "PINS", [(k, None, sha256(v).hexdigest(), len(v), None)
                                      for k, v in previous.items()])
    monkeypatch.setattr(ri, "_SUCCESSOR_PINS", {k: (sha256(v).hexdigest(), len(v))
                                               for k, v in successor.items()})
    latest = {"listed": b"latest listed", "applicant": b"latest applicant"}
    monkeypatch.setattr(ri, "_DEC21_PINS", {k: (sha256(v).hexdigest(), len(v))
                                            for k, v in latest.items()})
    monkeypatch.setattr(ri, "_inspect", lambda raw, role: {"read": True})
    for docs in (previous, successor, latest):
        assert all(r["read"] for r in ri.inspect_pair(docs).values())
    for listed in (previous, successor, latest):
        for applicant in (previous, successor, latest):
            if listed is not applicant:
                with pytest.raises(ValueError):
                    ri.inspect_pair({"listed": listed["listed"], "applicant": applicant["applicant"]})
    with pytest.raises(ValueError):
        ri.inspect_pair({"listed": latest["listed"] + b"!", "applicant": latest["applicant"]})



def test_large_doc_exception_is_exact_not_a_general_limit_increase(monkeypatch):
    assert ri._LATINA_LISTED_DOC == (
        "b89d5d226ae0587d3ef3fb4ad63a5abd291ab7fe1564776265b44865f4ab33b4", 1144320)
    synthetic = bytes.fromhex("d0cf11e0a1b11ae1") + b"A" * (1144320 - 8)
    assert not ri._doc_size_allowed(synthetic)
    monkeypatch.setattr(ri, "_LATINA_LISTED_DOC", (sha256(synthetic).hexdigest(), len(synthetic)))
    assert ri._doc_size_allowed(synthetic)
    assert not ri._doc_size_allowed(synthetic[:-1] + b"B")
    assert not ri._doc_size_allowed(synthetic + b"A")
    assert ri._doc_size_allowed(b"A" * 1000000)
    assert not ri._doc_size_allowed(b"A" * 1000001)


def test_listed_distinct_preambles_use_one_header_and_never_approve_the_grid(monkeypatch):
    from white_list_archive.acquisition import first_edition

    docs = {"listed": b"synthetic A", "applicant": b"synthetic B"}
    pins = {k: (sha256(b).hexdigest(), len(b)) for k, b in docs.items()}
    monkeypatch.setattr(ri, "_DEC21_PINS", pins)
    header = ("Denominazione", "Sede legale", "Codice fiscale", "Data iscrizione",
              "Settore", "", "", "")
    data = [(f"PRIVATE {i}", "Example", f"{i:011}", "21/12/2026", "Test", "", "", "")
            for i in range(16)]
    left, right = [("start",)] * 5 + [header, *data], [("start",), header, *data]
    # One repeated identifier, a date after observation, an invalid day,
    # an independent change to a non-key field, and a missing final record.
    left[16] = right[12] = data[10][:2] + (data[11][2],) + data[10][3:]
    left[18] = right[14] = data[12][:3] + ("22/12/2026",) + data[12][4:]
    left[19] = right[15] = data[13][:3] + ("31/02/2026",) + data[13][4:]
    right[16] = data[14][:-1] + ("variation",)
    right.pop()
    monkeypatch.setattr(ri, "_native", lambda raw: (left, ["Ditte iscritte"]))
    monkeypatch.setattr(ri, "_docbook", lambda raw: (right, ["Ditte iscritte"]))
    key = "rovigo_listing_review"
    report = first_edition.inspect({"authority_key": "rovigo"}, {}, None, {}, docs)
    assert report["state"] == "partial"
    assert not report["listed"]["same_geometry"] and key not in report["applicant"]
    assert report["listed"][key] == dict(header_verified=True, aligned_rows=14,
        threshold_met=True, candidate_keys=10, held_native=6, held_docbook=5)
    assert not any(token in json.dumps(report) for token in ("PRIVATE", "00000000001", "21/12/2026"))
    right[2], right[3] = right[3], right[2]
    assert ri.inspect_pair(docs)["listed"][key] == dict(
        header_verified=True, aligned_rows=12, threshold_met=False)
    right[1] = header[:-1] + ("changed",)
    assert ri.inspect_pair(docs)["listed"][key] == {"header_verified": False}
    right.append(header)
    assert ri.inspect_pair(docs)["listed"][key] == {"header_verified": False}
    monkeypatch.setattr(ri, "_docbook", lambda raw: (left, ["Ditte richiedenti"]))
    assert ri.inspect_pair(docs)["listed"][key] == {"header_verified": False}
    assert key not in ri._inspect(b"another pair", "listed")


@pytest.fixture
def ordered_pair(monkeypatch):
    docs = {"listed": b"synthetic A", "applicant": b"synthetic B"}
    monkeypatch.setattr(ri, "_DEC21_PINS", {k: (sha256(b).hexdigest(), len(b))
                                            for k, b in docs.items()})
    header = ("Denominazione", "Sede legale", "Codice fiscale", "Data iscrizione",
              "Settore", "", "", "")
    data = [(f"PRIVATE {i}", "Example", f"{i:011}", "21/12/2026", "Test", "", "", "")
            for i in range(16)]
    left, right = [("start",)] * 5 + [header, *data], [("start",), header, *data]
    monkeypatch.setattr(ri, "_native", lambda raw: (left, ["Ditte iscritte"]))
    monkeypatch.setattr(ri, "_docbook", lambda raw: (right, ["Ditte iscritte"]))
    return docs, left, right


@pytest.mark.parametrize("gap", [0, 7, 15])
def test_one_missing_row_can_explain_a_shift_but_not_approve_the_grid(ordered_pair, gap):
    from white_list_archive.acquisition import first_edition

    docs, left, right = ordered_pair
    right.pop(2 + gap)
    # A duplicate in the preamble and a second one on the omitted row
    # both exclude the affected keys. Neither changes the ordered comparison.
    left[0] = (left[8][2],)
    omitted = left[6 + gap]
    left[6 + gap] = omitted[:2] + (left[9][2],) + omitted[3:]
    result = first_edition.inspect({"authority_key": "rovigo"}, {}, None, {}, docs)
    key = "rovigo_ordered_review"
    assert result["state"] == "partial" and key not in result["applicant"]
    assert result["listed"]["rovigo_listing_review"]["aligned_rows"] == gap
    assert result["listed"][key] == dict(
        contiguous=True, shared_candidates=15, prefix_matches=gap, suffix_matches=15 - gap,
        ambiguous_gap=False, order_verified=True, aligned_rows=15, threshold_met=True,
        candidate_keys=13, held_native=3, held_docbook=2)
    assert not any(token in json.dumps(result) for token in ("PRIVATE", "00000000001", "21/12/2026"))
    assert key not in ri._inspect(b"another pair", "listed")


@pytest.mark.parametrize("change", ["different", "reordered", "ambiguous", "residual", "two_gaps", "header"])
def test_one_gap_review_refuses_conflicts_and_non_unique_matches(ordered_pair, change):
    docs, left, right = ordered_pair
    right.pop(2)
    if change == "different":
        right[5] = right[5][:-1] + ("changed",)
    elif change == "reordered":
        right[5], right[6] = right[6], right[5]
    elif change == "ambiguous":
        left[6] = left[7]
    elif change == "residual":
        right.insert(7, ("suspended",))
    elif change == "two_gaps":
        right.pop()
    elif change == "header":
        right[1] = right[1][:-1] + ("changed",)
    report = ri.inspect_pair(docs)["listed"]
    if change == "header":
        assert "rovigo_ordered_review" not in report
        return
    review = report["rovigo_ordered_review"]
    assert review["order_verified"] is False
    assert not {"candidate_keys", "threshold_met", "held_native", "held_docbook"} & review.keys()
    assert review["contiguous"] == (change != "residual")
    assert review.get("ambiguous_gap", False) == (change == "ambiguous")
    assert review["shared_candidates"] == (14 if change in {"different", "two_gaps"} else 15)


def test_ordered_review_requires_unique_dated_keys_above_threshold(ordered_pair):
    docs, left, right = ordered_pair
    for i, day in enumerate(["", "31/02/2026", "21/12/26", "31/12/2011", "22/12/2026", "1/1/2027"]):
        row = left[i + 6]
        left[i + 6] = right[i + 2] = row[:3] + (day,) + row[4:]
    right.pop()
    result = ri.inspect_pair(docs)["listed"]["rovigo_ordered_review"]
    assert result["order_verified"] and result["threshold_met"] is False
    assert "candidate_keys" not in result and "held_docbook" not in result
