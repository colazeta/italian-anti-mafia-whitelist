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
        report = audit(Store(),pins,inspect=lambda *_: {
            "bounded_heading_counts":{"explicit_candidate_date":1,"other_or_conflicting_date":1},
            "bounded_heading_line_date_context":{"candidate_edition_cue":1,"other_legal_cue":1},
        })
        assert not report["results"][0]["pair_explicit_evidence"]


def test_wrong_bytes_fail_closed():
    class Mismatch:
        def read_digest_verified(self, key): return b"PRIVATE"
    report = audit(Mismatch())
    assert all(not x["landing_readback_verified"] and not x["pair_explicit_evidence"] for x in report["results"])
    assert "PRIVATE" not in json.dumps(report)
    assert report["public_promotions"] == report["postgresql_writes"] == 0


def test_date_context_distinguishes_candidate_overview_and_other_dates():
    from white_list_archive.acquisition.december_successor_pair_preflight import date_context
    extract = date_context("Prefettura di Catanzaro elenco iscritte aggiornato al 23/12/2026",
                           "catanzaro", "listed", "2026-12-23")
    assert extract["candidate_date_occurrences"] == 1
    assert extract["candidate_labelled_as_edition"] == 1
    assert extract["mentions_authority"] == 1
    different = date_context("Prefettura di Catanzaro elenco iscritte 22/12/2026 e 04/12/2026",
                             "catanzaro", "listed", "2026-12-23")
    assert different["candidate_date_occurrences"] == 0
    assert different["overview_dec22_occurrences"] == 1
    assert different["other_date_occurrences"] == 1
    assert different["candidate_labelled_as_edition"] == 0
    bare = date_context("23 dicembre 2026", "catanzaro", "listed", "2026-12-23")
    assert bare["candidate_date_occurrences"] == 1
    assert bare["candidate_labelled_as_edition"] == 0


def test_sparse_title_not_body_and_no_text_returned():
    from white_list_archive.acquisition.december_successor_pair_preflight import title_row_context
    args = ("cagliari", "applicant", "2026-12-20")
    assert title_row_context(["1", "PRIVATE NAME", "20/12/2026"], *args) is None
    assert title_row_context(["PRIVATE NAME", "20/12/2026"], *args) is None
    result = title_row_context(["Elenco ditte richiedenti WHITE LIST aggiornato al 20 dicembre 2026", None], *args)
    assert result["candidate_labelled_as_edition"] == 1
    assert result["mentions_expected_role"] == 1
    assert "Elenco" not in json.dumps(result)
    assert title_row_context(["Elenco ditte iscritte WHITE LIST", "20/12/2026"], *args) is None


def test_local_heading_context_distinguishes_edition_and_legal_reference():
    from white_list_archive.acquisition.december_successor_pair_preflight import line_date_context
    day = "2026-12-23"
    text = "Prefettura di Catanzaro\nLegge del 06/11/2012\nAggiornamento al 23/12/2026\nPRIVATE 22/12/2026"
    assert line_date_context(text, day) == {"other_legal_cue": 1, "candidate_edition_cue": 1, "other_unattributed": 1}
    assert line_date_context("Aggiornamento al\n23 dicembre 2026", day) == {"candidate_edition_cue": 1}
    assert line_date_context("Aggiornamento al\nPRIVATE 23 dicembre 2026", day) == {"candidate_unattributed": 1}
    assert line_date_context("Legge del 23/12/2026", day) == {"candidate_legal_cue": 1}
    assert line_date_context("Documento del 23/12/2026", day) == {"candidate_unattributed": 1}
    assert line_date_context("Legge del 06/11/2012 aggiornato al 23/12/2026", day) == {"other_legal_cue": 1, "candidate_unattributed": 1}
    assert line_date_context("Edizione del 22/12/2026", day) == {"other_edition_cue": 1}
    assert line_date_context(None, day) == {}
    assert "PRIVATE" not in json.dumps(line_date_context(text, day))


def test_local_heading_context_does_not_change_approval_gate():
    report = audit(type("Missing", (), {"read_digest_verified":lambda *_: b"PRIVATE"})())
    assert not report["source_edition_approved"] and not report["public_release_eligible"]
    assert report["public_promotions"] == 0
