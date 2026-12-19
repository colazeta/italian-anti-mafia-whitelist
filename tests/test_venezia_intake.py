"""Small synthetic PDFs; no archive access, mocks of real people or optional renderers."""
from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition import venezia_intake as vi

LISTED = ("Attivita", "Impresa", "Indirizzo", "Codice fiscale", "Protocollo", "Data", "Scadenza", "Stato")
APPLICANT = LISTED[:5] + ("Data domanda",)
ROW = ("Settore", "PROVA RISERVATA", "LUOGO", "00000000000", "123/WL/2024", "01-dic-26", "01-dic-27", "")
REQUEST = ROW[:3] + ("XXXXXX00X00X000X", "123/WL/2024", "30/11/2026")


def _pdf(role="listed", rows=None, dates=("03/12/2026",), grid=True, page_number=None, title=None, header=None,
         repeat_header=True, page_offsets=None, per_page=None, pagination=True):
    """Emit a vector grid and extractable text using only the PDF core font."""
    if rows is None:
        rows = [ROW] if role == "listed" else [REQUEST]
    header = header or (LISTED if role == "listed" else APPLICANT)
    title = title or ("imprese iscritte" if role == "listed" else "imprese richiedenti iscrizione")
    kids = " ".join(f"{4 + n * 2} 0 R" for n in range(len(dates)))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Kids [{kids}] /Count {len(dates)} >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for n, stamp in enumerate(dates, 1):
        content = []
        def write(x, y, value):
            content.append(f"BT /F1 8 Tf {x} {y} Td ({value}) Tj ET")
        write(12, 554, "WHITE LIST - Elenco " + title)
        write(470, 554, "Data: " + stamp if stamp else "")
        if pagination:
            write(700, 554, f"Pagina: {page_number or n} di {len(dates)}")
        head = [header] if n == 1 or repeat_header else []
        offset = (page_offsets or {}).get(n, 0)
        for r, row in enumerate(head + (per_page or {}).get(n, rows)):
            for col, value in enumerate(row):
                write(offset + 12 + col * 100, 513 - r * 25, value)
                if grid:
                    content.append(f"{offset + 10 + col*100} {505 - r*25} 100 25 re S")
        stream = "\n".join(content) + "\n"
        objects += [
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 840 580] /Contents {3+n*2} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>",
            f"<< /Length {len(stream)} >>\nstream\n{stream}endstream",
        ]
    pdf = "%PDF-1.4\n"
    xref = ["0000000000 65535 f "]
    for i, obj in enumerate(objects, 1):
        xref.append(f"{len(pdf):010d} 00000 n ")
        pdf += f"{i} 0 obj\n{obj}\nendobj\n"
    offset = len(pdf)
    pdf += f"xref\n0 {len(xref)}\n" + "\n".join(xref)
    pdf += f"\ntrailer\n<< /Size {len(xref)} /Root 1 0 R >>\nstartxref\n{offset}\n%%EOF\n"
    return pdf.encode("ascii")


def _run(monkeypatch, listed, applicant=None):
    raw = {"listed": listed, "applicant": applicant or _pdf("applicant")}
    pins = tuple((k, "", sha256(v).hexdigest(), len(v), "2026-12-04") for k, v in raw.items())
    monkeypatch.setattr(vi, "PAIRS", {"december": pins})
    return vi.inspect_pair(raw)


def test_separate_headers_from_row_dates_and_retain_single_rows(monkeypatch):
    result = _run(monkeypatch, _pdf())
    assert result["same_header_date"]
    for role in ("listed", "applicant"):
        item = result[role]
        assert item["header_date"] == "2026-12-03"
        assert item["header_within_capture"] and item["pagination_matches"]
        assert item["grid_reconciled"] and item["counts"]["reconciled_rows"] == 1
    assert result["listed"]["counts"]["dates_after_header"] == 1
    assert result["listed"]["counts"]["numeric_check_failures"] == 1
    assert result["applicant"]["counts"]["personal_identifier_rows"] == 1
    for private in (*ROW, *REQUEST, "approved"):
        if private:
            assert private not in json.dumps(result)


def test_conflicting_pages_and_duplicate_rows_are_never_collapsed(monkeypatch):
    result = _run(monkeypatch, _pdf(dates=("03/12/2026", "04/12/2026"), page_number=1))
    listed = result["listed"]
    assert listed["header_date"] is None and not result["same_header_date"]
    assert not listed["pagination_matches"]
    assert listed["counts"]["distinct_header_dates"] == 2
    assert listed["counts"]["observed_rows"] == 2
    assert listed["counts"]["exact_repetitions"] == 1


@pytest.mark.parametrize("stamp", ["", "31/11/2026"])
def test_missing_or_invalid_header_cannot_fall_back_to_cells(monkeypatch, stamp):
    result = _run(monkeypatch, _pdf(dates=(stamp,)))
    assert result["listed"]["header_date"] is None
    assert not result["same_header_date"]


def test_private_anomalies_kept_in_accounting(monkeypatch):
    bad = [ROW, ROW[:3] + ("WRONG",) + ROW[4:], ROW[:5] + ("04/12/2027", "01/12/2027", "")]
    item = _run(monkeypatch, _pdf(rows=bad))["listed"]
    c = item["counts"]
    assert not item["grid_reconciled"]
    assert c["observed_rows"] == c["reconciled_rows"] + c["unresolved_rows"] == 3
    assert c["missing_or_malformed_identifier_rows"] == c["inverted_dates"] == 1
    assert c["unresolved_rows"] == 2
    assert "WRONG" not in json.dumps(item)


def test_bands_without_a_grid_are_only_provisional(monkeypatch):
    item = _run(monkeypatch, _pdf(grid=False))["listed"]
    assert item["counts"]["provisional_rows"] == 1
    assert item["counts"]["cell_dates"] == 2
    assert not item["grid_reconciled"]


def test_cross_role_and_future_headers(monkeypatch):
    item = _run(monkeypatch, _pdf(title="imprese richiedenti iscrizione"), _pdf("applicant", dates=("05/12/2026",)))
    assert item["listed"]["header_date"] is None
    assert item["listed"]["counts"]["opposite_title_pages"] == 1
    assert not item["applicant"]["header_within_capture"]


def test_fail_closed_on_unpinned_bytes_and_extra_files():
    with pytest.raises(ValueError, match="source"):
        vi.inspect_pair({"listed": _pdf(), "applicant": _pdf("applicant")})
    with pytest.raises(ValueError, match="roles"):
        vi.inspect_pair({"listed": _pdf()})


def test_unanimous_titles_keep_only_document_date(monkeypatch):
    item = _run(monkeypatch, _pdf(dates=("03/12/2026", "03-dic-26")))["listed"]
    assert item["header_date"] == "2026-12-03"
    assert item["pagination_matches"] and item["counts"]["matching_page_numbers"] == 2
    assert item["counts"]["labelled_date_rows"] == 0


def test_labelled_expiry_is_not_a_source_edition(monkeypatch):
    raw = _pdf(header=LISTED[:5] + ("Data iscrizione",) + LISTED[6:])
    item = _run(monkeypatch, raw)["listed"]
    assert item["header_date"] == "2026-12-03"
    assert item["counts"]["labelled_date_rows"] == 1
    assert item["counts"]["expiry_after_header"] == 1
    assert item["counts"]["start_after_header"] == 0


def test_no_automatic_deduplication_across_roles(monkeypatch):
    applicant = REQUEST[:3] + (ROW[3],) + REQUEST[4:]
    result = _run(monkeypatch, _pdf(), _pdf("applicant", [applicant]))
    assert all(result[key]["counts"]["observed_rows"] == 1 for key in ("applicant", "listed"))


def _continuation(role="listed", **kw):
    return _pdf(role, dates=("04/12/2026",) * 3, repeat_header=False, pagination=False, **kw)


def test_one_header_across_unnumbered_pages_requires_matching_columns(monkeypatch):
    result = _run(monkeypatch, _continuation(), _continuation("applicant"))
    for role in ("listed", "applicant"):
        item = result[role]
        assert item["grid_reconciled"] and not item["pagination_matches"]
        c = item["counts"]
        assert c["column_headers"] == 1 and c["grid_tables"] == 3
        assert c["inherited_header_rows"] == c["headerless_grid_rows"] == 2
        assert c["inherited_reconciled_rows"] == 2 and c["reconciled_rows"] == 3
        assert c["repeated_identifier_rows"] == 2 and c["unresolved_rows"] == 0


def test_displaced_columns_block_continuation_even_after_recovery(monkeypatch):
    item = _run(monkeypatch, _continuation(page_offsets={2: 2}))["listed"]
    c = item["counts"]
    assert c["geometry_mismatch_rows"] == 1
    assert c["continuation_blocked_rows"] == c["failed_header"] == 2
    assert c["inherited_header_rows"] == 0 and not item["grid_reconciled"]


def test_identical_dimensions_cannot_override_reordered_fields(monkeypatch):
    reordered = ROW[:2] + (ROW[3], ROW[2]) + ROW[4:]
    c = _run(monkeypatch, _continuation(per_page={2: [reordered]}))["listed"]["counts"]
    assert c["geometry_mismatch_rows"] == 0
    assert c["continuation_blocked_rows"] == c["failed_header"] == 2


def test_bad_row_cannot_borrow_validity_from_neighbours(monkeypatch):
    malformed = ROW[:3] + ("INVALID",) + ROW[4:]
    blank = ROW[:1] + ("",) + ROW[2:]
    bad_day = ROW[:5] + ("31-feb-26",) + ROW[6:]
    extra = ROW[:-1] + ("dal 01/01/2026",)
    c = _run(monkeypatch, _continuation(per_page={2: [ROW, malformed, blank, bad_day, extra]}))["listed"]["counts"]
    assert c["invalid_date_field_rows"] == c["incidental_date_rows"] == 1
    assert c["failed_identifier"] == c["failed_name"] == 1
    assert c["failed_dates"] == 2 and c["unresolved_rows"] == 4
    assert sum(v for k, v in c.items() if k.startswith("failed_")) == c["unresolved_rows"]
    assert c["inherited_reconciled_rows"] == 2 and c["observed_rows"] == 7


@pytest.mark.parametrize("second, number", [("04/12/2026", 1), ("03/12/2026", None)])
def test_bad_number_or_date_prevents_inheritance(monkeypatch, second, number):
    raw = _pdf(dates=("04/12/2026", second), repeat_header=False, page_number=number)
    c = _run(monkeypatch, raw)["listed"]["counts"]
    assert c["failed_header"] == c["continuation_blocked_rows"] == 1
    assert c["inherited_reconciled_rows"] == 0


def test_repeated_values_are_not_reclassified_or_removed(monkeypatch):
    another_sector = ("Settore B",) + ROW[1:]
    another_name = ROW[:1] + ("CAMBIATO",) + ROW[2:]
    item = _run(monkeypatch, _pdf(rows=[ROW, another_sector, another_name, ROW]))["listed"]
    c = item["counts"]
    assert c["reconciled_rows"] == 4 and c["repeated_identifier_rows"] == 3
    assert c["exact_repetitions"] == c["repeated_changed_name_rows"] == c["repeated_other_activity_rows"] == 1
    assert "CAMBIATO" not in json.dumps(item)


def test_date_like_reference_remains_held(monkeypatch):
    ambiguous = ROW[:4] + ("12/ABC/2026",) + ROW[5:]
    c = _run(monkeypatch, _pdf(rows=[ROW, ambiguous]))["listed"]["counts"]
    assert c["protocol_like_date_rows"] == c["invalid_date_field_rows"] == 1
    assert c["failed_dates"] == 1 and c["reconciled_rows"] == 1


def test_latest_pair_has_its_own_capture_bound_and_cannot_mix(monkeypatch):
    def papers(day):
        return {r: _pdf(r, dates=(day,)) for r in ("listed", "applicant")}
    def pins(pair, day):
        return tuple((r, "", sha256(b).hexdigest(), len(b), day) for r, b in pair.items())
    earlier, later = papers("04/12/2026"), papers("17/12/2026")
    monkeypatch.setattr(vi, "PAIRS", {"december": pins(earlier, "2026-12-04")})
    monkeypatch.setattr(vi, "_DEC18", pins(later, "2026-12-18"))
    for pair in earlier, later:
        result = vi.inspect_pair(pair)
        assert result["same_header_date"] and result["listed"]["header_within_capture"]
    with pytest.raises(ValueError, match="Unexpected Venezia source"):
        vi.inspect_pair({**earlier, "listed": later["listed"]})
