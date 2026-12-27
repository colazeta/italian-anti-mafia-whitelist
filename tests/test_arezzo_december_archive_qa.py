from datetime import date
from hashlib import sha256
from io import BytesIO
import json

import openpyxl
from docx import Document

from white_list_archive.acquisition import arezzo_december_archive_qa as qa


class FakeStore:
    def __init__(self, objects):
        self.objects = {sha256(value).hexdigest(): value for value in objects}

    def read_digest_verified(self, key):
        return self.objects[key]


def _pinned(role, url, data, candidate_date):
    return role, url, sha256(data).hexdigest(), len(data), candidate_date


def test_exact_link_and_role_but_no_implied_common_edition_or_raw_values():
    base = "https://example.invalid/"
    first, second, third = b"first", b"second", b"third"
    html = (
        '<a href="first.xlsx">Elenco imprese iscritte aggiornato al 1 dicembre 2026</a>'
        '<a href="second.docx">Elenco imprese richiedenti iscrizione</a>'
        '<a href="third.xlsx">Elenco imprese iscritte</a>'
        '<a href="third.xlsx">Elenco imprese iscritte</a>'
    ).encode()
    pins = (_pinned("listed", base + "first.xlsx", first, "2026-12-01"),
            _pinned("applicant", base + "second.docx", second, "2026-12-01"),
            _pinned("listed", base + "third.xlsx", third, "2026-12-02"))
    called = []

    def scanner(raw, _pin):
        called.append(raw)
        return {"physical_nonempty_data_rows": 1}

    r = qa.audit(FakeStore((html, first, second, third)),
                 landing=(base, sha256(html).hexdigest(), len(html)), pins=pins, scanner=scanner)
    assert called == [first, second]
    assert [a["exact_anchor_candidate_date_matches"] for a in r["observations"]] == [1, 0, 0]
    assert r["observations"][2]["source_bytes_verified"] is True
    assert "aggregate_profile" not in r["observations"][2]
    assert r["common_edition_approved"] is False
    assert r["public_promotions"] == 0


def test_docx_physical_count_checks_drops_and_keeps_source_content_private():
    d = Document()
    t = d.add_table(rows=1, cols=6)
    for cell, value in zip(t.rows[0].cells, ("Ragione sociale", "Sede legale", "Sede secondaria",
                                            "Codice fiscale", "Attività", "Data di presentazione"), strict=True):
        cell.text = value
    for name, when in (("TEST PRIVATE APPLICANT", "21/11/2026"), ("TEST MALFORMED APPLICANT", "")):
        for cell, text in zip(t.add_row().cells, (name, "Arezzo", "", "01234567890",
                                                "Autotrasporti per conto di terzi", when), strict=True):
            cell.text = text
    f = BytesIO()
    d.save(f)
    b = f.getvalue()
    report = qa.profile(b, _pinned("applicant", qa.BASE + "sample.docx", b, "2026-12-01"))
    assert report["physical_nonempty_data_rows"] == 2
    assert report["parser_dropped_rows"] == 1
    assert not report["no_detected_row_gap"]
    assert "TEST PRIVATE APPLICANT" not in json.dumps(report)
    assert "01234567890" not in json.dumps(report)


def test_xlsx_physically_populated_extra_cell_is_not_silently_discarded():
    book = openpyxl.Workbook()
    book.remove(book.active)
    for i in range(10):
        sheet = book.create_sheet(f"test{i}")
        sheet.append(["Prefettura di Arezzo"])
        sheet.append([])
        sheet.append([])
        sheet.append(["Sezione I – Estrazione, fornitura e trasporto di terra e materiali inerti"])
        sheet.append(["Denominazione", "Sede legale", "Sede secondaria", "Codice fiscale",
                      "Data iscrizione", "Data scadenza", "Aggiornamento"])
        sheet.append(["TEST PRIVATE ENTITY", "Arezzo", "", "00000000001", date(2026, 1, 1),
                      date(2027, 1, 1), "", "extra" if i == 0 else None])
    f = BytesIO()
    book.save(f)
    b = f.getvalue()
    report = qa.profile(b, _pinned("listed", qa.BASE + "sample.xlsx", b, "2026-12-01"))
    assert report["physical_nonempty_data_rows"] == 10
    assert report["rows_with_extra_populated_columns"] == 1
    assert report["parser_candidate_rows_before_grouping"] == 10
    assert report["parser_candidate_observations"] == 1
    assert not report["no_detected_row_gap"]
    assert "TEST PRIVATE ENTITY" not in json.dumps(report)


def test_docx_unknown_activity_stops_parser_but_exposes_only_aggregate_reason():
    d = Document()
    t = d.add_table(rows=1, cols=6)
    for cell, value in zip(t.rows[0].cells, ("Ragione sociale", "Sede legale", "Sede secondaria",
                                            "Codice fiscale", "Attività", "Data di presentazione"), strict=True):
        cell.text = value
    for cell, value in zip(t.add_row().cells, ("ONLY FIXTURE ENTITY", "Arezzo", "", "01234567890",
                                                "FIXTURE UNKNOWN ACTIVITY", "30/11/2026"), strict=True):
        cell.text = value
    f = BytesIO()
    d.save(f)
    b = f.getvalue()
    report = qa.profile(b, _pinned("applicant", qa.BASE + "sample.docx", b, "2026-12-01"))
    assert report["row_gate_counts"] == {"unmapped_activity_wording": 1}
    assert not report["parser_completed"]
    assert not report["no_detected_row_gap"]
    assert "FIXTURE UNKNOWN ACTIVITY" not in json.dumps(report)
    assert "ONLY FIXTURE ENTITY" not in json.dumps(report)


def test_listed_missing_fields_and_unparseable_expiry_are_distinct():
    assert qa._listed_row_gate(["Company", "Office", "", "", "1/1/2025", "1/1/2027"]) == "blank_identifier"
    assert qa._listed_row_gate(["Company", "Office", "", "01234567890", "1/1/2025", "broken"]) == "unparsed_expiry_date"
    assert qa._listed_row_gate(["Company", "Office", "", "01234567890", "broken", "1/1/2027"]) == "candidate_shape"
