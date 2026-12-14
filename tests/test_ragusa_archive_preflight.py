from hashlib import sha256
from types import SimpleNamespace

import pytest

from white_list_archive.acquisition import ragusa_archive_preflight as rg


def test_frozen_sources_cover_each_section_once_and_are_not_assumed_same_edition():
    assert {p[0] for p in rg.PINS} == {
        "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "applicant",
    }
    assert len({p[1] for p in rg.PINS}) == len(rg.PINS) == 11
    assert {p[1].split("/")[0] for p in rg.PINS} == {
        "2026-09", "2026-11", "2026-12",
    }
    assert len({p[2] for p in rg.PINS}) == 11


@pytest.mark.parametrize("opposite,wrong_title,original_ok,expected", [
    (False, False, True, 2), (True, False, True, 1),
    (False, True, True, 1), (False, False, False, 0),
])
def test_exact_attachments_headings_and_no_cross_population(opposite, wrong_title, original_ok, expected):
    listed = "2026-12/one.pdf"
    applicant = "2026-12/two.pdf"
    pdf = b"%PDF-1.2\nprivate-fixture"
    html = (
        f"<h1>{'Other heading' if wrong_title else 'White List - Elenco imprese iscritte'}</h1>"
        f"<a href='{rg._FILES + listed}'>Sezione I aggiornata al 4 dicembre 2026</a>"
        + (f"<a href='{rg._FILES + applicant}'>Unexpected cross link</a>" if opposite else "")
    ).encode()
    html2 = (
        "<h1>Elenco imprese che hanno chiesto l'iscrizione in White List</h1>"
        f"<a href='{rg._FILES + applicant}'>Elenco imprese richiedenti</a>"
    ).encode()
    def pin(raw):
        return sha256(raw).hexdigest(), len(raw)
    objects = {pin(html)[0]: html, pin(html2)[0]: html2, pin(pdf)[0]: pdf if original_ok else b"wrong"}
    out = rg.audit(SimpleNamespace(read_digest_verified=objects.__getitem__), {
        "listed": ("https://example.invalid/listed", *pin(html)),
        "applicant": ("https://example.invalid/applicant", *pin(html2)),
    }, (("i", listed, *pin(pdf)), ("applicant", applicant, *pin(pdf))))
    assert out["partition_links_verified"] == expected
    assert not out["public_release_eligible"] and not out["completeness_approved"]
    assert out["results"][0]["unambiguous_explicit_anchor_edition_date"] == (
        "2026-12-04" if original_ok and not wrong_title else None
    )
    assert out["results"][1]["unambiguous_explicit_anchor_edition_date"] is None
    assert "private-fixture" not in repr(out)


@pytest.mark.parametrize("label", [
    "sezione x 04/12/2026", "aggiornamento al 04-12-2026.pdf",
    "sezione x aggiornata al 31 novembre 2026", "decreto del 4 dicembre 2026",
])
def test_never_reads_bare_dates_filenames_or_invalid_dates(label):
    assert not rg._explicit_dates(label)


def test_missing_opposite_page_cannot_certify_an_otherwise_exact_partition():
    pdf = b"%PDF-1.2\nfixture"
    path = "2026-12/one.pdf"
    html = (
        "<h1>White List - Elenco imprese iscritte</h1>"
        f"<a href='{rg._FILES + path}'>Sezione I aggiornata al 4 dicembre 2026</a>"
    ).encode()
    hd, pd = sha256(html).hexdigest(), sha256(pdf).hexdigest()
    originals = {hd: html, pd: pdf}
    out = rg.audit(SimpleNamespace(read_digest_verified=originals.__getitem__), {
        "listed": ("https://example.invalid/listed", hd, len(html)),
        "applicant": ("https://example.invalid/applicant", "absent", 1),
    }, (("i", path, pd, len(pdf)),))
    evidence = out["results"][0]
    assert evidence["original_pdf_verified"] and evidence["exact_anchor_count"] == 1
    assert not evidence["exact_role_and_section_verified"]
    assert evidence["unambiguous_explicit_anchor_edition_date"] is None
