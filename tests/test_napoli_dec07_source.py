from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition.napoli_dec07_source import audit


@pytest.mark.parametrize("listed_label,listed_date", [
    ("Elenco ditte iscritte White List Napoli del 7 dicembre 2026", True),
    ("whitelistprefnapoli_iscritte_07-12-26.pdf", False),
    ("Elenco ditte iscritte White List Napoli 7 dicembre 2026", True),
    ("Elenco ditte iscritte White List 7 dicembre 2026", False),
    ("Elenco ditte iscritte White List Napoli 7 dicembre 2026 9 dicembre 2026", False),
    ("Elenco ditte richiedenti aggiornato al 07/12/2026", False),
])
def test_exact_role_landing_and_attachment_do_not_approve(listed_label, listed_date):
    h = lambda b: sha256(b).hexdigest()
    a_pdf, b_pdf = b"%PDF-1", b"%PDF-2"
    a = ('<a href="/a.pdf">' + listed_label + '</a>').encode()
    b = b'<a href="/b.pdf">Elenco richiedenti aggiornato al 07/12/2026 PRIVATE</a>'
    origin = "https://prefettura.interno.gov.it"
    sources = (
        ((origin + "/listed", h(a), len(a)), ("listed", origin + "/a.pdf", h(a_pdf), len(a_pdf), "2026-12-07")),
        ((origin + "/applicant", h(b), len(b)), ("applicant", origin + "/b.pdf", h(b_pdf), len(b_pdf), "2026-12-07")),
    )
    private = {h(data): data for data in (a, b, a_pdf, b_pdf)}

    class Store:
        def read_digest_verified(self, key):
            return private[key]

    report = audit(Store(), sources)
    assert [r["explicit_edition_evidence"] for r in report["results"]] == [listed_date, True]
    assert not report["source_edition_approved"] and not report["public_release_eligible"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "PRIVATE" not in json.dumps(report)
    private[h(b_pdf)] = b"wrong bytes"
    assert not audit(Store(), sources)["results"][1]["explicit_edition_evidence"]
