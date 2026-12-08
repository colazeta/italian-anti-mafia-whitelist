from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition import novara_dec08_local_context as qa

BASE = "https://prefettura.interno.gov.it/"
DOCS = (b"listed-xlsx", b"listed-pdf", b"applicant-xlsx", b"applicant-pdf")
PINS = tuple((role, BASE + name, sha256(data).hexdigest(), len(data), None)
             for (role, name), data in zip(
                 (("listed", "a.xlsx"), ("listed", "a.pdf"),
                  ("applicant", "b.xlsx"), ("applicant", "b.pdf")), DOCS, strict=True))


def test_filename_and_independent_heading_separated():
    html = b"""
      <div><h3>Elenco imprese iscritte</h3>
      <a href="/a.xlsx">imprese-iscritte.xlsx</a><a href="/a.pdf">imprese-iscritte.pdf</a></div>
      <div><h3>Richieste da evadere</h3>
      <a href="/b.xlsx">richieste-da-evadere.xlsx</a><a href="/b.pdf">Richieste da evadere</a></div>
      """
    rows = qa.review_context(html, BASE, PINS)
    assert [r["filename_like_labels"] for r in rows] == [1, 1, 1, 0]
    assert [r["strict_role_labels"] for r in rows] == [0, 0, 0, 0]
    assert [r["human_applicant_wording_labels"] for r in rows] == [0, 0, 0, 1]
    assert [r["independent_local_context_matches"] for r in rows] == [1, 1, 1, 1]
    assert "Elenco imprese" not in json.dumps(rows)


def test_mixed_and_unrelated_anchors_do_not_donate_roles():
    html = b"""
      <div>Elenco iscritte <a href="/a.xlsx">file</a><a href="/b.xlsx">file</a></div>
      <div>Elenco richiedenti <a href="/b.pdf">file</a><a href="/other.pdf">file</a></div>
      <div>Elenco richiedenti <a href="/a.pdf">file</a></div>
    """
    rows = qa.review_context(html, BASE, PINS)
    assert [r["independent_local_context_matches"] for r in rows] == [0, 0, 0, 0]
    assert rows[1]["independent_local_context_conflicts"] == 1
    assert rows[0]["anchors_without_eligible_local_context"] == 1
    assert rows[3]["anchors_without_eligible_local_context"] == 1


def test_hidden_and_other_link_text_are_not_independent_context():
    html = b"""
      <div><h3 hidden>Elenco iscritte</h3>
      <a href="/a.xlsx">Elenco iscritte</a></div>
      <div aria-hidden="true"><a href="/a.pdf">Iscritte</a></div>
      <div>Richieste da evadere
      <a href="/b.xlsx">file</a><a href="/b.xlsx">file</a></div>
      """
    rows = qa.review_context(html, BASE, PINS)
    assert rows[0]["strict_role_labels"] == 1
    assert rows[0]["independent_local_context_matches"] == 0
    assert rows[1]["exact_visible_anchors"] == 0
    assert rows[2]["exact_visible_anchors"] == 2  # no deduplication
    assert rows[2]["independent_local_context_matches"] == 2


def test_contradictory_nested_context_is_not_positive():
    html = b'<div>Elenco richiedenti<p>Elenco iscritte <a href="/a.xlsx">file</a></p></div>'
    row = qa.review_context(html, BASE, PINS)[0]
    assert row["independent_local_context_conflicts"] == 1
    assert row["independent_local_context_matches"] == 0


def test_bounds_and_malformed_anchors():
    with pytest.raises(ValueError):
        qa.review_context(b'<a href="/a.xlsx">unclosed', BASE, PINS)
    with pytest.raises(ValueError):
        qa.review_context(b'x' * (qa.MAX_HTML + 1), BASE, PINS)
    row = qa.review_context(
        b'<div>Elenco iscritte ' + b'x' * qa.MAX_LABEL + b'<a href="/a.xlsx">file</a></div>',
        BASE, PINS,
    )[0]
    assert row["anchors_without_eligible_local_context"] == 1
    assert row["independent_local_context_matches"] == 0


def test_pinned_readbacks_and_nonapproval():
    html = b'<div>Elenco iscritte <a href="/a.xlsx">PRIVATE LABEL</a></div>'
    landing = (BASE, sha256(html).hexdigest(), len(html))
    blobs = {sha256(raw).hexdigest(): raw for raw in (*DOCS, html)}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    report = qa.audit(Store(), landing=landing, pins=PINS)
    assert report["landing_readback_verified"]
    assert report["context_diagnostic_completed"]
    assert report["attachment_readbacks_verified"] == 4
    for flag in ("population_binding_approved", "format_equivalence_approved",
                 "logical_population_approved", "official_edition_date_approved",
                 "privacy_approved", "public_release_eligible"):
        assert not report[flag]
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "PRIVATE LABEL" not in json.dumps(report)
    blobs[PINS[0][2]] = b'x' * len(DOCS[0])
    report = qa.audit(Store(), landing=landing, pins=PINS)
    assert report["attachment_readbacks_verified"] == 3
    assert not report["results"][0]["attachment_readback_verified"]
