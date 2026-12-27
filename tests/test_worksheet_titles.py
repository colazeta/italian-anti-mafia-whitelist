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


def test_sparse_diagnostics_do_not_approve_rejected_grid_or_disclose_values():
    import json
    from zipfile import ZipFile
    w = Workbook()
    w.active.append(["Denominazione", "Codice fiscale"])
    w.active.append(["PRIVATE_CONTENT", "00000000001"])
    w.create_sheet("PRIVATE_TAB")
    raw, changed = BytesIO(), BytesIO()
    w.save(raw)
    with ZipFile(raw) as z, ZipFile(changed, "w") as out:
        for name in z.namelist():
            content = z.read(name)
            if name == "xl/worksheets/sheet1.xml":
                content = content.replace(b'A1:B2', b'A1:XFD1048576')
            out.writestr(name, content)
    result = titles(changed.getvalue(), profile=True)
    assert result["grid_unverified"] and result["grid_error"] == "declared_dimensions_out_of_bounds"
    assert result["coordinate_counts"][0]["greatest_encoded_row"] == 2
    assert result["sparse_grids"][0]["physical_columns"] == 2
    assert result["sparse_grids"][1]["empty_encoded_part"]
    assert "grid" not in result
    assert all(v not in json.dumps(result) for v in ("PRIVATE", "00000000001", "Denominazione"))


def test_rejected_unbounded_coordinates_cannot_supply_a_sparse_grid():
    w = Workbook()
    w.active.append(["Denominazione", "Codice fiscale"])
    w.active.cell(1048576, 2).value = "PRIVATE_CONTENT"
    raw = BytesIO()
    w.save(raw)
    result = titles(raw.getvalue(), profile=True)
    assert result["grid_unverified"] and result["diagnostic_error"] == "sparse_review_bounds_exceeded"
    assert result["coordinate_counts"][0]["out_of_policy_cell_elements"] == 1
    assert "grid" not in result and "sparse_grids" not in result
    assert "PRIVATE" not in repr(result)
