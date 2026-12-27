from hashlib import sha256

from white_list_archive.acquisition.rovigo_current_preflight import audit


def fixture(labels, profiles, changed=None):
    urls = ("https://example.test/one.doc", "https://example.test/two.doc")
    files = (b"listed", b"applicant")
    landing = "".join(f'<a href="{u}">{label}</a>' for u, label in zip(urls, labels)).encode()
    records = {sha256(raw).hexdigest(): raw for raw in (*files, landing)}
    if changed:
        records[sha256(files[changed-1]).hexdigest()] = b"bad"
    class Store:
        def read_digest_verified(self, key):
            return records[key]
    return audit(Store(), landing=("https://example.test/", sha256(landing).hexdigest(), len(landing)),
                 pins=tuple((p, u, sha256(f).hexdigest(), len(f), "2026-12-07")
                            for p, u, f in zip(("listed", "applicant"), urls, files)),
                 scanner=lambda _, p: profiles[p])


def test_official_link_and_document_heading_can_corroborate_without_approval():
    valid = {"authority_heading_cue": True, "population_heading_cue": True,
             "labelled_heading_date_clues": ["2026-12-07"]}
    r = fixture(("Elenco ditte iscritte", "Elenco ditte richiedenti"),
                {"listed": valid, "applicant": valid})
    assert all(x["candidate_edition_source_evidence"] == "2026-12-07" for x in r["results"])
    assert not r["population_complete"] and not r["source_edition_approved"]
    assert not r["public_release_eligible"] and r["public_promotions"] == r["postgresql_writes"] == 0


def test_conflicting_heading_date_or_wrong_pin_fail_closed_independently():
    conflicting = {"authority_heading_cue": True, "population_heading_cue": True,
                   "labelled_heading_date_clues": ["2026-12-04", "2026-12-07"]}
    r = fixture(("Elenco ditte iscritte aggiornato al 7 dicembre 2026", "Elenco ditte richiedenti"),
                {"listed": conflicting}, changed=2)
    a, b = r["results"]
    assert a["attachment_readback_verified"] and not b["attachment_readback_verified"]
    assert "candidate_edition_source_evidence" not in a and "candidate_edition_source_evidence" not in b


def test_filename_and_mismatched_label_do_not_attest_a_role():
    valid = {"authority_heading_cue": True, "population_heading_cue": True,
             "labelled_heading_date_clues": ["2026-12-07"]}
    r = fixture(("elenco-ditte-iscritte.doc", "Elenco ditte iscritte"),
                {"listed": valid, "applicant": valid})
    assert all("candidate_edition_source_evidence" not in x for x in r["results"])
