from hashlib import sha256
from types import SimpleNamespace

from white_list_archive.acquisition.caserta_current_preflight import (
    LANDING, MAX_CASERTA_PDF, PINS, audit, header_evidence, table_profile,
)

DAY = "2026-12-07"


def test_title_checks_authority_role_and_labelled_reference_not_bare_date():
    header = "Prefettura di Caserta – elenco ditte iscritte aggiornato al 07/12/2026"
    assert header_evidence(header, "listed", DAY)["explicit_candidate_date"]
    assert not header_evidence(header, "applicant", DAY)["explicit_candidate_date"]
    assert not header_evidence("Elenco iscritte 07/12/2026", "listed", DAY)["explicit_candidate_date"]
    assert header_evidence(header + " 05/12/2026", "listed", DAY)["other_or_conflicting_date"]


def test_ordinals_keep_unknown_rows_distinct_from_confirmed_headers():
    rows = [["n", "Denominazione", "Sede", "", "", "", "", ""],
            ["1", "Fixture", "", "", "", "", "", ""],
            ["1", "Fixture", "", "", "", "", "", ""],
            ["test", "unclassified", "", "", "", "", "", ""]]
    table = SimpleNamespace(bbox=(10, 50, 150, 100), extract=lambda: rows)
    page = SimpleNamespace(width=200, height=200, find_tables=lambda: [table],
                           crop=lambda _: SimpleNamespace(extract_text=lambda: ""))
    r = table_profile([page], "applicant", DAY)
    assert r["counts"]["recognized_headers"] == 1
    assert r["counts"]["unclassified_rows"] == 1
    assert r["counts"]["duplicate_ordinals"] == 1
    assert not r["ordinal_sequence_contiguous"]
    assert not r["logical_population_approved"]


def test_exact_link_mandatory_even_with_pdf_header_and_no_row_text_output():
    a, b = b"first", b"second"
    urls = ("https://example.test/a.pdf", "https://example.test/b.pdf")
    html = b'<a href="/a.pdf">a.pdf</a>'
    docs = {sha256(raw).hexdigest(): raw for raw in (a, b, html)}
    store = SimpleNamespace(read_digest_verified=lambda digest: docs[digest])
    results = audit(store, landing=("https://example.test/", sha256(html).hexdigest(), len(html)),
                    pins=tuple((p, u, sha256(f).hexdigest(), len(f), DAY)
                               for p, u, f in zip(("listed", "applicant"), urls, (a, b))),
                    scan=lambda *_: {"counts": {"bounded_heading_explicit_candidate_date": 1}})
    assert results["results"][0]["candidate_edition_source_evidence"] == DAY
    assert "candidate_edition_source_evidence" not in results["results"][1]
    assert not results["public_release_eligible"] and results["postgresql_writes"] == 0


def test_exact_production_pins_reach_the_archive_reader():
    calls = []

    def spy(digest):
        calls.append(digest)
        return b"not the pinned file"

    r = audit(SimpleNamespace(read_digest_verified=spy))
    assert calls == [LANDING[1], *(p[2] for p in PINS)]
    assert MAX_CASERTA_PDF == 2_600_000
    assert not any(x["attachment_readback_verified"] for x in r["results"])
