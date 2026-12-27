from hashlib import sha256
import json

from white_list_archive.acquisition import dec04_chieti_oristano_review as qa


class Store:
    def __init__(self, blobs):
        self.blobs = blobs

    def read_digest_verified(self, digest):
        return self.blobs[digest]


def test_chieti_current_pair_keeps_dates_and_landing_independent():
    pins = []
    blobs = {}
    for pop, label, clue in (("listed", "Elenco imprese iscritte al 2 dicembre 2026", "2026-12-02"),
                             ("applicant", "Elenco imprese richiedenti iscrizione al 30 novembre 2026", "2026-11-30")):
        url = qa.HOST + "/" + pop + ".doc"
        raw = ("SYNTHETIC PRIVATE " + pop).encode()
        digest = sha256(raw).hexdigest()
        page = ('<html><a href="' + url + '">' + label + '</a></html>').encode()
        page_digest = sha256(page).hexdigest()
        blobs.update({digest: raw, page_digest: page})
        pins.append(((pop, url, digest, len(raw), clue), (qa.HOST + "/page", page_digest, len(page))))
    report = qa.audit_chieti(Store(blobs), pins=pins, scanner=lambda raw, pop: {"count": 1})
    assert report["originals_sha_verified"] == report["physical_profiles_completed"] == 2
    assert all(r["anchor_review"]["explicit_candidate_date_label_matches"] == 1 for r in report["results"])
    assert not report["official_edition_date_approved"] and not report["public_release_eligible"]
    del blobs[pins[0][1][1]]
    report = qa.audit_chieti(Store(blobs), pins=pins, scanner=lambda raw, pop: {"count": 1})
    assert report["physical_profiles_completed"] == 2
    assert not report["results"][0]["landing_readback_verified"]
    assert "PRIVATE" not in json.dumps(report)


def test_oristano_no_tables_is_not_zero_population_and_wrong_pin_fails_closed():
    listed = b"<html><h1>Imprese iscritte</h1><table><tr><td>PRIVATE</td><td>12345678901</td></tr></table></html>"
    applicant = b"<html><h1>Imprese richiedenti iscrizione</h1></html>"
    pins = tuple((p, sha256(raw).hexdigest(), len(raw)) for p, raw in
                 (("listed", listed), ("applicant", applicant)))
    store = Store({sha256(raw).hexdigest(): raw for raw in (listed, applicant)})
    report = qa.audit_oristano(store, pins=pins)
    assert report["originals_sha_verified"] == 2
    assert report["physical_profiles_completed"] == 1
    assert report["results"][1]["review_code"] == "no_physical_table_rows_requires_review"
    assert not report["privacy_approved"] and not report["public_release_eligible"]
    assert "PRIVATE" not in json.dumps(report) and "12345678901" not in json.dumps(report)
    bad = (pins[0], (pins[1][0], pins[1][1], pins[1][2] + 1))
    result = qa.audit_oristano(store, pins=bad)
    assert result["originals_sha_verified"] == 1
    assert result["results"][1]["review_code"] == "source_review_incomplete"


def test_oristano_attachment_routes_are_not_population_rows_or_approved_inputs():
    raw = b"""<html><table><tr><th>Allegato</th></tr>
    <tr><td><a href="/sites/default/files/1/listed.ods">Elenco imprese iscritte alle white list</a></td></tr>
    <tr><td><a href="/sites/default/files/1/listed.ods">Elenco imprese iscritte alle white list</a></td></tr>
    <tr><td><a href="/sites/default/files/1/other.pdf">Elenco imprese richiedenti iscrizione</a></td></tr>
    <tr><td><a href="/sites/default/files/1/hidden.pdf?secret=PRIVATE">Elenco imprese iscritte</a></td></tr>
    <tr><td><a href="https://example.org/PRIVATE.pdf">Elenco imprese iscritte</a></td></tr>
    <tr><td><a href="/sites/default/files/1/%2e%2e/PRIVATE.pdf">Elenco imprese iscritte</a></td></tr>
    </table></html>"""
    result = qa.profile_oristano_attachment_anchors(raw, "listed")
    assert result["population_labelled_candidates"] == 1
    assert result["candidate_public_attachment_routes"] == [{
        "url": qa.HOST + "/sites/default/files/1/listed.ods",
        "extension": "ods", "matches_robot_document_pattern": False}]
    assert not result["attachment_bytes_verified"] and not result["logical_record_census"]
    assert "PRIVATE" not in json.dumps(result) and "other.pdf" not in json.dumps(result)
    assert result["rejected_population_labelled_anchors"] == 3


def test_oristano_attachment_route_detects_supported_document_without_table_census():
    raw = b'<a href="/sites/default/files/1/applicants.pdf">Elenco imprese richiedenti iscrizione</a>'
    report = qa.profile_oristano_attachment_anchors(raw, "applicant")
    assert report["population_labelled_candidates"] == 1
    assert report["candidate_public_attachment_routes"][0]["matches_robot_document_pattern"]
    assert not report["date_authenticated"]


def test_oristano_explicit_dates_require_exact_role_and_human_words():
    target = qa.ORISTANO_ATTACHMENT_ROUTES["listed"]
    raw = f"""<main><p>Elenco delle imprese iscritte aggiornato alla data del 24 novembre 2026.</p>
    <a href="{target}">Elenco imprese iscritte alle white list al 24.11.2026</a>
    <a href="{target}">iscritti-white-list-24.11.2026.ods</a>
    <a href="/sites/default/files/wrong.ods">Elenco imprese richiedenti al 30 novembre 2026</a>
    <script><p>Imprese iscritte aggiornate al 24 novembre 2026</p></script></main>""".encode()
    got = qa.profile_oristano_notice_date(raw, "listed")
    assert got["exact_attachment_anchors"] == 2
    assert got["population_label_matches"] == got["explicit_date_exact_anchor_matches"] == 1
    assert got["explicit_date_main_paragraph_matches"] == 1
    assert got["same_population_anchor_date_evidence"] and not got["date_approved"]
    conflicting = raw + f'<a href="{target}">Elenco richiedenti iscrizione al 30 novembre 2026</a>'.encode()
    assert not qa.profile_oristano_notice_date(conflicting, "listed")["same_population_anchor_date_evidence"]
    assert not qa.profile_oristano_notice_date(raw, "applicant")["same_population_anchor_date_evidence"]
    only_file = f'<a href="{target}">imprese-iscritte-al-24.11.2026.ods</a>'.encode()
    assert not qa.profile_oristano_notice_date(only_file, "listed")["same_population_anchor_date_evidence"]


def test_oristano_notice_does_not_borrow_a_later_unrelated_date():
    target = qa.ORISTANO_ATTACHMENT_ROUTES["listed"]
    text = "Elenco imprese iscritte aggiornato al 23 novembre 2026; avviso del 24 novembre 2026"
    raw = f'<main><p>{text}</p><a href="{target}">{text}</a></main>'.encode()
    got = qa.profile_oristano_notice_date(raw, "listed")
    assert got["population_label_matches"] == 1
    assert got["explicit_date_exact_anchor_matches"] == got["explicit_date_main_paragraph_matches"] == 0
    assert not got["same_population_anchor_date_evidence"]


def test_oristano_notice_rejects_conflicting_cues_but_not_unrelated_trailing_date():
    target = qa.ORISTANO_ATTACHMENT_ROUTES["applicant"]
    text = "Elenco imprese richiedenti iscrizione al 30/11/2026; avviso del 2 dicembre 2026"
    raw = f'<a href="{target}">{text}</a>'.encode()
    assert qa.profile_oristano_notice_date(raw, "applicant")["same_population_anchor_date_evidence"]
    raw = f'<a href="{target}">{text}; aggiornato al 1 dicembre 2026</a>'.encode()
    assert not qa.profile_oristano_notice_date(raw, "applicant")["same_population_anchor_date_evidence"]
