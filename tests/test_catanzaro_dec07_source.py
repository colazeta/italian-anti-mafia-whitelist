from hashlib import sha256
import json

from white_list_archive.acquisition.catanzaro_dec07_source import audit, heading_attests


def test_heading_requires_role_authority_and_unique_explicit_date():
    heading = "Prefettura di Catanzaro Elenco ditte iscritte aggiornato al 7 dicembre 2026"
    assert heading_attests(heading, "listed")
    assert not heading_attests(heading, "applicant")
    assert not heading_attests(heading + " 01/12/2026", "listed")
    assert not heading_attests(heading.replace("Catanzaro", "Cosenza"), "listed")
    assert not heading_attests(heading.replace("aggiornato al ", " "), "listed")


def test_exact_pair_date_label_and_failure_never_approve():
    listed, applicant = b"%PDF-1", b"%PDF-2"
    landing = b'<a href="/l.pdf">Elenco iscritte aggiornato al 07/12/2026 PRIVATE</a><a href="/a.pdf">richiedenti-07-12-2026.pdf</a>'
    sh = lambda b: sha256(b).hexdigest()
    root = "https://prefettura.interno.gov.it"
    mapping = ((root + "/page", sh(landing), len(landing)), (
        ("listed", root + "/l.pdf", sh(listed), len(listed), "2026-12-07"),
        ("applicant", root + "/a.pdf", sh(applicant), len(applicant), "2026-12-07"),
    ))
    blobs = {sh(b): b for b in (landing, listed, applicant)}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    report = audit(Store(), landing=mapping[0], pins=mapping[1], inspect=lambda *_: False)
    assert [r["explicit_edition_evidence"] for r in report["results"]] == [True, False]
    assert not report["source_edition_approved"] and not report["public_release_eligible"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "PRIVATE" not in json.dumps(report)
    blobs[sh(listed)] = applicant
    report = audit(Store(), landing=mapping[0], pins=mapping[1], inspect=lambda *_: True)
    assert [r["explicit_edition_evidence"] for r in report["results"]] == [False, True]
