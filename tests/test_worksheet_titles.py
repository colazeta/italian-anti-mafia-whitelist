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
    assert titles(data.getvalue()) == dict(sheet_hints=['applicant'], caption_hints=expected, headers=1)


def test_no_caption_from_an_unrecognised_table():
    w = Workbook()
    w.active.append(['x','private'])
    w.active.append(['Elenco richiedenti'])
    w.active.append(['Denominazione','Codice fiscale'])
    data = BytesIO()
    w.save(data)
    assert titles(data.getvalue()) == dict(sheet_hints=[], caption_hints=[], headers=0)
