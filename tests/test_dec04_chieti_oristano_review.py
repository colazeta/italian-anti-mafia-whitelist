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
