from hashlib import sha256
import json
from white_list_archive.acquisition.december_successor_pair_preflight import audit, heading, PINS


def test_heading_requires_exact_owner_role_date_and_no_conflict():
    text = "Prefettura di Catanzaro Elenco ditte iscritte aggiornato al 23 dicembre 2026"
    assert heading(text,"catanzaro","listed","2026-12-23")["explicit_candidate_date"]
    assert not heading(text,"catanzaro","applicant","2026-12-23")["explicit_candidate_date"]
    assert heading(text + " 22/12/2026","catanzaro","listed","2026-12-23")["other_or_conflicting_date"]
    assert not heading(text.replace("Catanzaro","Cagliari"),"catanzaro","listed","2026-12-23")["explicit_candidate_date"]


def test_exact_pair_must_not_approve_or_infer_catanzaro_date_from_anchor():
    for authority in PINS:
        day = "2026-12-23" if authority == "catanzaro" else "2026-12-20"
        root = "https://prefettura.interno.gov.it"
        a,b = b"%PDF-1",b"%PDF-2"
        html = (f'<a href="/listed.pdf">Elenco ditte iscritte aggiornato al {day[8:]}/12/2026 PRIVATE</a>'
                f'<a href="/applicant.pdf">Elenco ditte richiedenti aggiornato al {day[8:]}/12/2026</a>').encode()
        sh = lambda x: sha256(x).hexdigest()
        pins = {authority: ((root+"/page",sh(html),len(html)),(
            ("listed",root+"/listed.pdf",sh(a),len(a),day),
            ("applicant",root+"/applicant.pdf",sh(b),len(b),day)))}
        class Store:
            def read_digest_verified(self, key): return {sh(a):a,sh(b):b,sh(html):html}[key]
        report = audit(Store(),pins,inspect=lambda *_: {"bounded_heading_counts":{}})
        assert report["results"][0]["pair_explicit_evidence"] == (authority=="cagliari")
        assert not report["source_edition_approved"] and not report["public_release_eligible"]
        assert "PRIVATE" not in json.dumps(report)
        report = audit(Store(),pins,inspect=lambda *_: {"bounded_heading_counts":{"explicit_candidate_date":1}})
        assert report["results"][0]["pair_explicit_evidence"]
        report = audit(Store(),pins,inspect=lambda *_: {"bounded_heading_counts":{"explicit_candidate_date":1,"other_or_conflicting_date":1}})
        assert not report["results"][0]["pair_explicit_evidence"]


def test_wrong_bytes_fail_closed():
    class Mismatch:
        def read_digest_verified(self, key): return b"PRIVATE"
    report = audit(Mismatch())
    assert all(not x["landing_readback_verified"] and not x["pair_explicit_evidence"] for x in report["results"])
    assert "PRIVATE" not in json.dumps(report)
    assert report["public_promotions"] == report["postgresql_writes"] == 0
