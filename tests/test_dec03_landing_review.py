from hashlib import sha256
import json

from white_list_archive.acquisition.dec03_landing_review import audit, review_html

BASE = "https://prefettura.interno.gov.it/it/prefetture/test/white-list"
ATTACHMENTS = (
    ("listed", "https://prefettura.interno.gov.it/a.pdf", "a" * 64, 10, "2026-12-02"),
    ("applicant", "https://prefettura.interno.gov.it/b.pdf", "b" * 64, 12, "2026-12-02"),
)


def test_exact_link_and_explicit_attachment_date_not_page_or_filename():
    raw = b"""<p>Ultimo aggiornamento del 02/12/2026</p>
        <a href="/a.pdf"><span>Elenco imprese iscritte aggiornato al</span> 02/12/2026</a>
        <a href="/b.pdf">richiedenti-02-12-2026.pdf</a>
        <a href="/b-old.pdf">Richiedenti aggiornato al 02/12/2026</a>
        <a href="https://example.org/b.pdf">Richiedenti aggiornato al 02/12/2026</a>"""
    listed, applicant = review_html(raw, BASE, ATTACHMENTS)
    assert listed["matched_exact_attachment_anchors"] == listed["population_label_matches"] == 1
    assert listed["explicit_candidate_date_label_matches"] == 1
    assert applicant["matched_exact_attachment_anchors"] == 1
    assert applicant["explicit_candidate_date_label_matches"] == 0
    assert applicant["population_label_matches"] == 0
    assert "Elenco" not in json.dumps([listed, applicant])


def test_conflicting_population_and_wrong_date_not_approval():
    raw = b"""<a href="/a.pdf">Richiedenti aggiornato al 02/12/2026</a>
        <a href="/b.pdf">Elenco richiedenti aggiornato al 01/12/2026</a>"""
    listed, applicant = review_html(raw, BASE, ATTACHMENTS)
    assert listed["conflicting_population_labels"] == 1
    assert listed["explicit_candidate_date_label_matches"] == 0
    assert applicant["population_label_matches"] == 1
    assert applicant["explicit_candidate_date_label_matches"] == 0


def test_audit_independent_readbacks_and_redaction():
    html = b'<a href="/a.pdf">Iscritte del 2 dicembre 2026 PRIVATE NAME</a><a href="/b.pdf">Richiedenti</a>'
    a, b = b"%PDF-AAA", b"%PDF-BBB"
    digest = lambda x: sha256(x).hexdigest()
    pins = {"test": ((BASE, digest(html), len(html)), (
        ("listed", ATTACHMENTS[0][1], digest(a), len(a), "2026-12-02"),
        ("applicant", ATTACHMENTS[1][1], digest(b), len(b), None),
    ))}
    blobs = {digest(x): x for x in (html, a, b)}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    result = audit(Store(), pins)
    assert result["exact_pairs_linked"] == 1
    assert result["attachment_readbacks_verified"] == 2
    assert result["official_edition_date_approved"] is False
    assert result["privacy_approved"] is False
    assert "PRIVATE NAME" not in json.dumps(result)
    del blobs[digest(html)]
    result = audit(Store(), pins)
    assert result["exact_pairs_linked"] == 0
    assert result["attachment_readbacks_verified"] == 2
    assert not result["results"][0]["landing_readback_verified"]


def test_combined_population_label_conflicts_with_separate_pin():
    html = b'<a href="/a.pdf">Elenco imprese iscritte e richiedenti</a><a href="/b.pdf">Richiedenti</a>'
    a, b = b"%PDF-AAA", b"%PDF-BBB"
    digest = lambda x: sha256(x).hexdigest()
    pins = {"test": ((BASE, digest(html), len(html)), (
        ("listed", ATTACHMENTS[0][1], digest(a), len(a), None),
        ("applicant", ATTACHMENTS[1][1], digest(b), len(b), None),
    ))}
    blobs = {digest(x): x for x in (html, a, b)}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    result = audit(Store(), pins)
    listed = result["results"][0]["results"][0]
    assert listed["matched_exact_attachment_anchors"] == 1
    assert listed["conflicting_population_labels"] == 1
    assert result["exact_pairs_linked"] == 0
    assert not result["public_release_eligible"]


def test_population_as_at_date_requires_exact_label_not_bare_al_or_filename():
    raw = b'<a href="/a.pdf">Elenco ditte iscritte al 02/12/2026</a><a href="/b.pdf">Elenco ditte richiedenti iscrizione al 2 dicembre 2026</a>'
    rows = review_html(raw, BASE, ATTACHMENTS)
    assert [row["explicit_candidate_date_label_matches"] for row in rows] == [1, 1]
    raw = b'<a href="/a.pdf">Iscritte - file caricato al 02/12/2026</a><a href="/b.pdf">richiedenti-iscrizione-al-02-12-2026.pdf</a>'
    rows = review_html(raw, BASE, ATTACHMENTS)
    assert [row["explicit_candidate_date_label_matches"] for row in rows] == [0, 0]


def test_current_exact_pairs_do_not_replace_prior_pins_or_infer_dates(monkeypatch):
    from white_list_archive.acquisition import dec03_landing_review as qa
    assert set(qa.PINS).isdisjoint(qa.CURRENT_PINS)
    assert set(qa.CURRENT_PINS) == {"cagliari", "vicenza", "rovigo", "genova"}
    assert all({p[0] for p in pair} == {"listed", "applicant"}
               for _, pair in qa.CURRENT_PINS.values())
    assert all(p[-1] is None for authority in ("vicenza", "rovigo")
               for p in qa.CURRENT_PINS[authority][1])
    class Unavailable:
        def read_digest_verified(self, key):
            raise ValueError("PRIVATE")
    report = qa.audit_current(Unavailable())
    assert report["scope"] == "dec04_exact_landing_attachment_pair_provenance"
    assert report["authorities_reviewed"] == 4
    assert report["exact_pairs_linked"] == report["attachment_readbacks_verified"] == 0
    assert not report["official_edition_date_approved"] and not report["privacy_approved"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "PRIVATE" not in json.dumps(report)


def test_genova_white_list_labels_do_not_match_wrong_or_undated_anchors():
    from white_list_archive.acquisition.dec03_landing_review import CURRENT_PINS
    (base, _, _), pins = CURRENT_PINS["genova"]
    listed_href, applicant_href = (pin[1] for pin in pins)
    html = (
        f'<a href="{listed_href}">Elenco imprese iscritte in White List al 03/12/2026</a>'
        f'<a href="{applicant_href}">Elenco imprese richiedenti l’iscrizione in White List al 03/12/2026</a>'
    ).encode()
    assert [r["explicit_candidate_date_label_matches"] for r in review_html(html, base, pins)] == [1, 1]
    stale = (
        f'<p>03/12/2026</p><a href="{applicant_href}">Elenco imprese iscritte in White List al 03/12/2026</a>'
        f'<a href="{listed_href}">Elenco imprese iscritte in White List</a>'
    ).encode()
    rows = review_html(stale, base, pins)
    assert [r["explicit_candidate_date_label_matches"] for r in rows] == [0, 0]
    assert rows[1]["conflicting_population_labels"] == 1


def test_alessandria_separate_editions_readback_and_no_inherited_approval():
    from white_list_archive.acquisition import dec03_landing_review as qa
    seen = []

    class Unavailable:
        def read_digest_verified(self, key):
            seen.append(key)
            raise ValueError("PRIVATE")

    reports = qa.audit_alessandria_landings(Unavailable())
    assert len(reports) == 2
    assert [r["candidate_date_not_approved"] for r in reports] == ["2026-11-30", "2026-12-04"]
    assert len(seen) == len(set(seen)) == 6
    assert len({r["robot_revision"] for r in reports}) == 2
    for report in reports:
        assert report["authorities_reviewed"] == 1
        assert report["positive_population_labels"] == report["explicit_candidate_date_labels"] == 0
        assert report["landing_readbacks_verified"] == report["attachment_readbacks_verified"] == 0
        assert not report["official_edition_date_approved"]
        assert not report["privacy_approved"] and not report["public_release_eligible"]
        assert report["postgresql_writes"] == report["public_promotions"] == 0
        assert "PRIVATE" not in json.dumps(report)


def test_alessandria_landing_pins_distinguish_dates_and_population_urls():
    from white_list_archive.acquisition import dec03_landing_review as qa
    for _, candidate_date, pins in qa.ALESSANDRIA_LANDING_PINS:
        (base, _, _), pair = pins["alessandria"]
        old_date = "30/11/2026" if candidate_date == "2026-12-04" else "04/12/2026"
        html = (f'<a href="{pair[0][1]}">Elenco imprese iscritte aggiornato al {old_date}</a>'
                f'<a href="{pair[1][1]}">Elenco imprese richiedenti aggiornato al {old_date}</a>').encode()
        rows = qa.review_html(html, base, pair)
        assert [r["population_label_matches"] for r in rows] == [1, 1]
        assert [r["explicit_candidate_date_label_matches"] for r in rows] == [0, 0]


def test_novara_four_alternatives_must_not_inherit_population_or_date():
    from white_list_archive.acquisition.dec03_landing_review import audit_novara_alternative_landings
    import pytest
    sh = lambda b: sha256(b).hexdigest()
    docs = (b"%PDF-fixture", b"xlsx-fixture", b"%PDF-other", b"xlsx-other")
    pins = tuple((role, BASE + "/" + name, sh(raw), len(raw), None)
                 for (role, name), raw in zip(
                     (("listed", "a.pdf"), ("listed", "a.xlsx"),
                      ("applicant", "b.pdf"), ("applicant", "b.xlsx")), docs, strict=True))
    html = (
        f'<a href="{pins[0][1]}">Elenco imprese iscritte aggiornato al 07/12/2026</a>'
        f'<a href="{pins[1][1]}">Elenco imprese iscritte</a>'
        f'<a href="{pins[2][1]}">Elenco imprese richiedenti</a>'
        f'<a href="{pins[3][1]}">PRIVATE-NAME</a>'
    ).encode()
    blobs = {sh(raw): raw for raw in (*docs, html)}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    report = audit_novara_alternative_landings(Store(), landing=(BASE, sh(html), len(html)), pins=pins)
    assert report["attachment_readbacks_verified"] == 4
    assert report["positive_exact_population_anchors"] == 3
    assert not report["all_four_population_anchors_verified"]
    assert not report["format_equivalence_approved"] and not report["logical_population_approved"]
    assert not report["official_edition_date_approved"] and not report["privacy_approved"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "PRIVATE-NAME" not in json.dumps(report)
    assert "exact_pairs_linked" not in report
    assert all(not row["date_clue_checked"] for row in report["results"][0]["results"])
    del blobs[sh(docs[0])]
    result = audit_novara_alternative_landings(Store(), landing=(BASE, sh(html), len(html)), pins=pins)
    assert result["attachment_readbacks_verified"] == 3
    assert result["positive_exact_population_anchors"] == 2
    with pytest.raises(ValueError):
        audit_novara_alternative_landings(Store(), landing=(BASE, sh(html), len(html)), pins=pins[:3])


def test_asti_elided_update_label_and_ods_filename_are_not_confused():
    for apostrophe in ("'", "’"):
        raw = (f'<a href="/a.pdf">Elenco imprese iscritte - Aggiornato all{apostrophe}02/12/2026</a>'
               f'<a href="/b.pdf">Elenco imprese richiedenti - Aggiornato all{apostrophe}01/12/2026</a>').encode()
        rows = review_html(raw, BASE, ATTACHMENTS)
        assert [r["explicit_candidate_date_label_matches"] for r in rows] == [1, 0]
    raw = b'<a href="/a.pdf">Elenco imprese iscritte aggiornato all\'02/12/2026.ods</a>'
    assert review_html(raw, BASE, ATTACHMENTS)[0]["population_label_matches"] == 0


def test_supplier_list_label_handles_singular_plural_and_conflicts():
    # The Siena attachment uses the singular. A role clue conveys no date.
    for title in ("Elenco dei fornitori, prestatori di servizi ed esecutori di lavori",
                  "Elenchi dei fornitori"):
        body = f'<a href="/a.pdf">{title}</a>'.encode()
        record = review_html(body, BASE, ATTACHMENTS)[0]
        assert record["population_label_matches"] == 1
        assert record["explicit_candidate_date_label_matches"] == 0
    for noise in ("Elencho dei fornitori", "Elenco dei fornitori.pdf", "Elenco dei fornitori richiedenti",
                  "Elenco dei fornitori e delle imprese richiedenti iscrizione"):
        body = f'<a href="/a.pdf">{noise}</a>'.encode()
        record = review_html(body, BASE, ATTACHMENTS)[0]
        assert record["population_label_matches"] == 0
        assert record["conflicting_population_labels"] == int("richiedenti" in noise)
