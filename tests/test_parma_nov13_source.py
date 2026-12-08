from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition.parma_nov13_source import audit, heading


@pytest.mark.parametrize("text,expected", [
    ("Prefettura di Parma Ufficio antimafia Elenco iscritte aggiornato al 13 novembre 2026", True),
    ("Prefettura di Parma Ufficio antimafia Elenco iscritte prot. del 13 novembre 2026", False),
    ("Prefettura di Parma Elenco richiedenti aggiornato al 13 novembre 2026", False),
    ("Prefettura di Parma Elenco iscritte aggiornato al 13 novembre 2026 25/09/2026", False),
    ("Prefettura di Piacenza Elenco iscritte aggiornato al 13 novembre 2026", False),
])
def test_heading_requires_unique_explicit_edition_and_authority(text, expected):
    assert heading(text, "listed")["explicit_edition_heading"] == expected


def test_anchor_and_pdf_attest_separately_and_never_approve():
    sh = lambda b: sha256(b).hexdigest()
    a_pdf, b_pdf = b"%PDF-1", b"%PDF-2"
    source = b'<a href="/a.pdf">White list elenco imprese iscritte al 13 novembre 2026</a><a href="/b.pdf">Elenco imprese richiedenti PRIVATE</a>'
    origin = "https://prefettura.interno.gov.it"
    pins = (("listed", origin + "/a.pdf", sh(a_pdf), len(a_pdf), "2026-11-13"),
            ("applicant", origin + "/b.pdf", sh(b_pdf), len(b_pdf), "2026-11-13"))
    blobs = {sh(s): s for s in (source, a_pdf, b_pdf)}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    def inspect(raw, role):
        assert (raw, role) == (b_pdf, "applicant")
        return {"explicit_edition_heading": True}

    report = audit(Store(), landing=(origin + "/landing", sh(source), len(source)), pins=pins, inspect=inspect)
    assert [r["explicit_edition_evidence"] for r in report["results"]] == [True, True]
    assert not report["source_edition_approved"] and not report["public_release_eligible"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "PRIVATE" not in json.dumps(report)
