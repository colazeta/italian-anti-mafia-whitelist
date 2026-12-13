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
