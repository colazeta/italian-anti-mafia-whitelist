from hashlib import sha256
from types import SimpleNamespace

import pytest

from white_list_archive.acquisition import ragusa_header_review as rh


_TITLE = "Prefettura di Ragusa\nWhite List\nSezione I\n"


@pytest.mark.parametrize(("suffix", "expect"), [
    ("Aggiornamento al 4 dicembre 2026", ("explicit_header_edition_date_observed", "2026-12-04")),
    ("aggiornato al 04/12/2026", ("explicit_header_edition_date_observed", "2026-12-04")),
    ("decreto del 04/12/2026", ("no_explicit_header_edition_date", None)),
    ("04/12/2026", ("no_explicit_header_edition_date", None)),
    ("aggiornato al 04/12/2026.pdf", ("no_explicit_header_edition_date", None)),
    ("aggiornato al 32/12/2026", ("no_explicit_header_edition_date", None)),
    ("aggiornato al 04/12/2026\nEdizione del 3 dicembre 2026", ("conflicting_explicit_header_dates", None)),
])
def test_specific_explicit_dates_only(suffix, expect):
    assert rh.inspect_header(_TITLE + suffix, "i") == expect


def test_document_context_cannot_be_substituted():
    x = "aggiornato al 04/12/2026"
    assert rh.inspect_header(_TITLE+x, "ii") == ("section_or_role_not_attested", None)
    assert rh.inspect_header(_TITLE+x, "applicant") == ("section_or_role_not_attested", None)
    assert rh.inspect_header(_TITLE.replace("Ragusa", "Elsewhere")+x, "i") == ("missing_authority_or_title", None)
    assert rh.inspect_header("Prefettura di Ragusa\nWhite List\nElenco imprese richiedenti\n"+x, "applicant") == (
        "explicit_header_edition_date_observed", "2026-12-04"
    )


def test_crops_above_the_earliest_table_and_refuses_unbounded_text():
    calls = []
    def crop(box):
        calls.append(box)
        return SimpleNamespace(extract_text=lambda: _TITLE)
    page = SimpleNamespace(width=500, height=800, crop=crop, find_tables=lambda: [
        SimpleNamespace(bbox=(0, 300, 500, 700)), SimpleNamespace(bbox=(0, 90, 500, 150))
    ])
    assert rh.scan_first_page(page, "i") == ("no_explicit_header_edition_date", None)
    assert calls == [(0, 0, 500, 90)]
    page.find_tables = lambda: []
    assert rh.scan_first_page(page, "i") == ("no_verified_header_geometry", None)
    assert len(calls) == 1


def test_digest_and_error_privacy_fail_closed():
    raw = b"%PDF- synthetic"
    digest = sha256(raw).hexdigest()
    pins = (("i", "uninformative.pdf", digest, len(raw)),)
    def unsafe_error(*_):
        raise RuntimeError("PRIVATE")
    good = SimpleNamespace(read_digest_verified=lambda _: raw)
    bad = SimpleNamespace(read_digest_verified=lambda _: b"wrong")
    out = rh.audit(good, pins=pins, scanner=unsafe_error)
    assert out["results"][0]["finding"] == "bounded_pdf_heading_scan_failed"
    assert "PRIVATE" not in repr(out) and not out["public_release_eligible"]
    assert rh.audit(bad, pins=pins, scanner=unsafe_error)["results"][0]["finding"] == "source_readback_failed"


def test_real_pdf_geometry_ignores_a_conflicting_table_row_date():
    body = (
        b"BT /F1 12 Tf 25 350 Td (Prefettura di Ragusa) Tj "
        b"0 -15 Td (White List - Sezione I) Tj "
        b"0 -15 Td (Aggiornamento al 04/12/2026) Tj ET\n"
        b"25 280 m 380 280 l 25 250 m 380 250 l 25 220 m 380 220 l "
        b"25 220 m 25 280 l 250 220 m 250 280 l 380 220 m 380 280 l S\n"
        b"BT /F1 10 Tf 30 260 Td (Aggiornamento al 03/12/2026) Tj ET\n"
    )
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 400] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(body)} >>\nstream\n".encode() + body + b"endstream",
    )
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 6\n0000000000 65535 f \n"
    for off in offsets:
        pdf += f"{off:010d} 00000 n \n".encode()
    pdf += f"trailer << /Root 1 0 R /Size 6 >>\nstartxref\n{xref}\n%%EOF\n".encode()
    assert rh.scan_pdf(bytes(pdf), "i") == ("explicit_header_edition_date_observed", "2026-12-04")


def test_geometry_counts_slots_not_companies(monkeypatch):
    class PDF:
        pages = [SimpleNamespace(width=500, height=800,
                                 find_tables=lambda: [SimpleNamespace(rows=[1, 2, 3])],
                                 close=lambda: None),
                 SimpleNamespace(width=500, height=800, find_tables=lambda: [],
                                 close=lambda: None)]
        def __enter__(self):
            return self
        def __exit__(self, *_):
            pass
    monkeypatch.setattr(rh.pdfplumber, "open", lambda *_: PDF())
    assert rh.geometry_profile(b"%PDF-synthetic") == {
        "state": "geometry_only", "pages": 2, "pages_with_tables": 1,
        "tables": 1, "physical_table_row_slots": 3,
        "header_pages_checked": 0, "header_pages_unverified": 2,
        "pages_with_labelled_dates": 0, "distinct_labelled_dates": 0,
    }
