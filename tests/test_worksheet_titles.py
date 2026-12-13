from io import BytesIO
from openpyxl import Workbook
import pytest
from white_list_archive.acquisition.worksheet_titles import titles


@pytest.mark.parametrize('lead,expected', [
    ('Imprese richiedenti', ['applicant']), ('Elenco imprese iscritte', ['listed']),
    ('Richieste da evadere', ['applicant']), ('Imprese richiedenti.xlsx', []),
    ('=Imprese richiedenti', []), ('Riservato', []), ('Imprese iscritte e richiedenti', ['ambiguous_combined'])])
def test_closed_vocabulary_only_before_a_header(lead, expected):
    w = Workbook()
    sheet = w.active
    sheet.title = 'Elenco richiedenti'
    sheet.append([lead])
    sheet.append(['Denominazione','Codice fiscale'])
    sheet.append(['Imprese iscritte'])
    data = BytesIO()
    w.save(data)
    assert titles(data.getvalue()) == dict(sheet_hints=['applicant'], caption_hints=expected, headers=1, excluded_printer_settings=0)


def test_no_caption_from_an_unrecognised_table():
    w = Workbook()
    w.active.append(['x','private'])
    w.active.append(['Elenco richiedenti'])
    w.active.append(['Denominazione','Codice fiscale'])
    data = BytesIO()
    w.save(data)
    assert titles(data.getvalue()) == dict(sheet_hints=[], caption_hints=[], headers=0, excluded_printer_settings=0)


def _with_member(member):
    from zipfile import ZipFile
    w = Workbook()
    w.active.append(['Imprese richiedenti'])
    w.active.append(['Denominazione','Codice fiscale'])
    data = BytesIO()
    w.save(data)
    with ZipFile(data, 'a') as z:
        z.writestr(member, b'not title evidence')
    return data.getvalue()


def test_exclude_standard_print_settings_from_diagnostic_reader():
    data = _with_member('xl/printerSettings/printerSettings1.bin')
    assert titles(data) == dict(sheet_hints=[], caption_hints=['applicant'], headers=1,
                                excluded_printer_settings=1)


@pytest.mark.parametrize('name', ['xl/vbaProject.bin', 'xl/embeddings/export.bin',
                                  'xl/printerSettings/printerSettings1.bin.BIN'])
def test_other_binary_members_still_rejected(name):
    with pytest.raises(ValueError):
        titles(_with_member(name))


def test_isolated_failures_do_not_expose_exception_information(monkeypatch):
    from white_list_archive.acquisition import worksheet_titles as t
    one, two = t.ORIGINALS['rieti']
    at = '2026-12-13T10:00:00+00:00'
    robot = dict(authority_key='rieti', allowed_hosts=['agency.it'])
    resources = {}
    for digest in (one, two):
        url = 'https://agency.it/'+digest
        resources[url] = dict(sha256=digest, resolved_url=url, last_checked_at=at,
                              byte_size=t.ORIGINALS['rieti'][digest])
    report = dict(authority_key='rieti', status='changed', checked_at=at,
                  last_successful_check_at=at, resources=resources)
    monkeypatch.setattr(t.rotation, '_entry', lambda report,url,*args: dict(url=url))
    def retrieve(store, entry):
        if entry['url'].endswith(one):
            raise ValueError('private value')
        return _with_member('xl/printerSettings/printerSettings2.bin'), {}
    monkeypatch.setattr(t.rotation, '_verify', retrieve)
    result = t.inspect_titles(robot, report, None, {})
    assert result['status'] == 'unverified' and 'private' not in str(result)
    assert result['originals'][one] == {'unverified': 'receipt'}
    assert result['originals'][two]['caption_hints'] == ['applicant']
